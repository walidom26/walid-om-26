"""Challenge run lifecycle, checkpoint proximity and anti-abuse timing.

Checkpoint advancement requires a fresh pose tied to the account current world
session. The pose protocol still accepts bounded client-reported positions, so
this is not full server-side vehicle physics or production anti-cheat. No cash or
item rewards are issued by this module.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone, timedelta
from sqlalchemy import Integer, String, select, Index, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.exc import IntegrityError
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from app.v50_challenge_league import ChallengeRegistration, ChallengeEvent, ChallengeServerState


ACTIVE_RUN_INDEX_NAME = "uq_v50_challenge_runs_one_active_per_account"


class ChallengeRunBase(DeclarativeBase):
    pass


class ChallengeRun(ChallengeRunBase):
    __tablename__ = "v50_challenge_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    event_id: Mapped[str] = mapped_column(String(32), index=True)
    player_name: Mapped[str] = mapped_column(String(80), default="Player")
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    checkpoint_index: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[int] = mapped_column(Integer, default=0)
    last_checkpoint_at: Mapped[int] = mapped_column(Integer, default=0)
    finished_at: Mapped[int] = mapped_column(Integer, default=0)
    elapsed_ms: Mapped[int] = mapped_column(Integer, default=0)


Index(
    ACTIVE_RUN_INDEX_NAME,
    ChallengeRun.account_id,
    unique=True,
    sqlite_where=(ChallengeRun.status == "running"),
    postgresql_where=(ChallengeRun.status == "running"),
)


class CheckpointInput(BaseModel):
    checkpoint_index: int = Field(ge=1, le=5)


# Five ordered gates for the first playable checkpoint courses. Position is
# intentionally not accepted from the client as proof of location.
EVENT_RULES = {
    "city_sprint": {"checkpoints": 5, "minimum_seconds": 55, "maximum_seconds": 600},
    "desert_drift": {"checkpoints": 5, "minimum_seconds": 45, "maximum_seconds": 600},
    "precision_park": {"checkpoints": 5, "minimum_seconds": 38, "maximum_seconds": 600},
    "rooftop_parkour": {"checkpoints": 5, "minimum_seconds": 65, "maximum_seconds": 900},
    "team_relay": {"checkpoints": 5, "minimum_seconds": 80, "maximum_seconds": 900},
    "stunt_arena": {"checkpoints": 5, "minimum_seconds": 42, "maximum_seconds": 600},
}
GAME_TIMEZONE = timezone(timedelta(hours=1))
MIN_CHECKPOINT_GAP_SECONDS = 1
# Modest, server-paid event prizes. A player can receive at most three paid
# challenge completions per UTC day across the entire league.
CHALLENGE_PRIZES = {
    "city_sprint": 200,
    "desert_drift": 220,
    "precision_park": 180,
    "rooftop_parkour": 150,
    "team_relay": 250,
    "stunt_arena": 220,
}
MAX_PAID_CHALLENGES_PER_UTC_DAY = 3

# Server-side course geometry mirrors the in-game checkpoint course. The client
# never submits a claimed position; the API checks the latest world-gateway pose.
EVENT_CHECKPOINTS = {
    "city_sprint": [(0, -48), (48, -48), (72, 0), (48, 48), (0, 72)],
    "desert_drift": [(335, 270), (424, 218), (470, 300), (393, 354), (350, 325)],
    "precision_park": [(420, -92), (468, -92), (468, -45), (420, -45), (444, 4)],
    "rooftop_parkour": [(-220, 100), (-190, 100), (-175, 125), (-205, 150), (-235, 130)],
    "team_relay": [(-48, 0), (-48, 48), (0, 72), (48, 48), (48, 0)],
    "stunt_arena": [(360, 260), (410, 245), (445, 285), (420, 330), (375, 320)],
}
CHECKPOINT_RADIUS_METERS = 18.0
POSE_MAX_AGE_SECONDS = 3.0

def _player_near_checkpoint(live_world, account_id: int, event_id: str, checkpoint_index: int) -> bool:
    """Require a fresh pose tied to the player's current authenticated world session."""
    if live_world is None:
        return False
    session = getattr(live_world, 'by_account', {}).get(account_id)
    if not session:
        return False
    try:
        room, websocket = session
        entry = live_world.rooms.get(room, {}).get(account_id)
        if not entry or entry.get('ws') is not websocket:
            return False
        state = entry.get('state')
        pose = live_world.last_pose.get(account_id)
        if not isinstance(state, dict) or not pose or len(pose) < 4:
            return False
        x, y, z = (float(state[key]) for key in ('x', 'y', 'z'))
        pose_x, pose_y, pose_z, updated_at = (float(pose[index]) for index in range(4))
        target_x, target_z = EVENT_CHECKPOINTS[event_id][checkpoint_index - 1]
    except (KeyError, IndexError, TypeError, ValueError, OverflowError):
        return False
    if max(abs(x - pose_x), abs(y - pose_y), abs(z - pose_z)) > 0.02:
        return False
    age = time.monotonic() - updated_at
    if age < 0.0 or age > POSE_MAX_AGE_SECONDS:
        return False
    return ((x - target_x) ** 2 + (z - target_z) ** 2 <= CHECKPOINT_RADIUS_METERS ** 2
            and -4.0 <= y <= 12.0)



def _run_payload(run: ChallengeRun) -> dict:
    return {
        "run_id": run.id, "event_id": run.event_id, "status": run.status,
        "checkpoint": run.checkpoint_index, "total_checkpoints": 5,
        "started_at": run.started_at, "elapsed_ms": run.elapsed_ms,
    }


def register_v50_runs(app, engine, SessionLocal, current_account, Profile, live_world=None, money_posting=None):
    # Reuse the single metadata Index object. create_all installs it for a new
    # table; checkfirst also repairs an older table missing the index without
    # constructing a second same-named Index object.
    ChallengeRunBase.metadata.create_all(engine)
    active_run_index = next(
        index for index in ChallengeRun.__table__.indexes
        if index.name == ACTIVE_RUN_INDEX_NAME
    )
    active_run_index.create(engine, checkfirst=True)

    @app.post("/v50/challenges/{event_id}/start")
    def v50_challenge_start(event_id: str, account=Depends(current_account)):
        if event_id not in EVENT_RULES:
            raise HTTPException(404, "الفعالية غير موجودة")
        with SessionLocal() as db:
            event = db.get(ChallengeEvent, event_id)
            state = db.get(ChallengeServerState, (account.server_id, event_id))
            if not event or not state or not state.active:
                raise HTTPException(409, "التسجيل في هذه الفعالية مغلق على هذا السيرفر")
            registration = db.scalar(select(ChallengeRegistration).where(
                ChallengeRegistration.account_id == account.id,
                ChallengeRegistration.event_id == event_id,
                ChallengeRegistration.status == "registered",
            ))
            if not registration:
                raise HTTPException(403, "سجّل في الفعالية أولاً")
            now = int(time.time())
            if event_id == "city_sprint":
                game_now = datetime.fromtimestamp(now, timezone.utc).astimezone(GAME_TIMEZONE)
                if game_now.weekday() not in (1, 4) or not (20 <= game_now.hour < 22):
                    raise HTTPException(409, "سباق المدينة متاح يوم الثلاثاء أو الجمعة من 20:00 إلى 22:00 بتوقيت اللعبة")
            active = db.scalar(select(ChallengeRun).where(
                ChallengeRun.account_id == account.id, ChallengeRun.status == "running"
            ))
            if active and now - active.started_at <= EVENT_RULES[active.event_id]["maximum_seconds"]:
                raise HTTPException(409, "لديك محاولة أخرى قيد التنفيذ")
            if active:
                active.status = "expired"
                active.finished_at = now
                db.commit()
            run = ChallengeRun(
                account_id=account.id, event_id=event_id,
                player_name=(getattr(db.scalar(select(Profile).where(Profile.account_id == account.id)), "display_name", None) or f"Player {account.id}")[:80],
                status="running", checkpoint_index=0, started_at=now,
                last_checkpoint_at=now,
            )
            db.add(run)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(409, "لديك محاولة أخرى قيد التنفيذ")
            db.refresh(run)
            return _run_payload(run)

    @app.post("/v50/challenges/runs/{run_id}/checkpoint")
    def v50_challenge_checkpoint(run_id: int, payload: CheckpointInput,
                                 account=Depends(current_account)):
        with SessionLocal() as db:
            run = db.scalar(select(ChallengeRun).where(ChallengeRun.id == run_id).with_for_update())
            if not run:
                raise HTTPException(404, "المحاولة غير موجودة")
            if run.account_id != account.id:
                raise HTTPException(403, "هذه المحاولة لا تخص حسابك")
            if run.status != "running":
                raise HTTPException(409, "المحاولة ليست قيد التنفيذ")
            registration = db.scalar(select(ChallengeRegistration).where(
                ChallengeRegistration.account_id == account.id,
                ChallengeRegistration.event_id == run.event_id,
                ChallengeRegistration.status == "registered",
            ))
            if not registration:
                run.status = "invalid"
                db.commit()
                raise HTTPException(403, "تم إلغاء تسجيلك؛ أُبطلت المحاولة")
            expected = run.checkpoint_index + 1
            if payload.checkpoint_index != expected:
                raise HTTPException(409, "نقطة التحقق غير صحيحة أو تم تجاوز ترتيبها")
            now = int(time.time())
            rules = EVENT_RULES[run.event_id]
            if now - run.started_at > rules["maximum_seconds"]:
                run.status = "expired"
                run.finished_at = now
                db.commit()
                raise HTTPException(410, "انتهت مهلة المحاولة؛ ابدأ محاولة جديدة")
            # Validate the authoritative live pose before applying timing throttles.
            # A disconnected player or stale cached pose is a state conflict, not a rate-limit hit.
            if not _player_near_checkpoint(live_world, account.id, run.event_id, payload.checkpoint_index):
                raise HTTPException(409, "لم تصل مركبتك إلى نقطة التحقق؛ اقترب من البوابة داخل العالم")
            if now - run.last_checkpoint_at < MIN_CHECKPOINT_GAP_SECONDS:
                raise HTTPException(429, "الوصول بين نقاط التحقق أسرع من الحد المسموح")
            run.checkpoint_index = payload.checkpoint_index
            run.last_checkpoint_at = now
            reward = 0
            xp_awarded = 0
            prize_status = "not_finished"
            if run.checkpoint_index >= rules["checkpoints"]:
                elapsed = now - run.started_at
                if elapsed < rules["minimum_seconds"]:
                    run.status = "invalid"
                    db.commit()
                    raise HTTPException(422, "زمن المحاولة أقل من الحد الواقعي المسموح")
                # City sprint payouts are weekly and require an administrator to
                # verify the provisional finish order; never auto-pay client runs.
                run.status = "provisional" if run.event_id == "city_sprint" else "completed"
                run.finished_at = now
                run.elapsed_ms = elapsed * 1000
                prize_status = "admin_review" if run.event_id == "city_sprint" else "daily_limit"
                if money_posting is not None and run.event_id != "city_sprint":
                    utc_day_start = now - (now % 86400)
                    paid_today = db.scalars(select(ChallengeRun).where(
                        ChallengeRun.account_id == account.id,
                        ChallengeRun.status == "completed",
                        ChallengeRun.finished_at >= utc_day_start,
                        ChallengeRun.id != run.id,
                    )).all()
                    if len(paid_today) < MAX_PAID_CHALLENGES_PER_UTC_DAY:
                        profile = db.scalar(select(Profile).where(
                            Profile.account_id == account.id
                        ).with_for_update())
                        if profile is None:
                            raise HTTPException(404, "ملف اللاعب غير موجود لاستلام الجائزة")
                        reward = CHALLENGE_PRIZES[run.event_id]
                        money_posting(
                            db, profile, "cash", reward, "challenge_prize",
                            f"challenge:{run.event_id}:run:{run.id}", account.id,
                        )
                        xp_awarded = max(5, reward // 25)
                        profile.xp += xp_awarded
                        prize_status = "paid"
            db.commit()
            result = _run_payload(run)
            result.update({
                "reward": reward,
                "xp_awarded": xp_awarded,
                "prize_status": prize_status,
            })
            return result

    @app.get("/v50/challenges/{event_id}/leaderboard")
    def v50_challenge_leaderboard(event_id: str, account=Depends(current_account)):
        if event_id not in EVENT_RULES:
            raise HTTPException(404, "الفعالية غير موجودة")
        with SessionLocal() as db:
            server_account_ids = db.execute(text(
                "SELECT id FROM accounts WHERE server_id=:server"
            ), {"server": account.server_id}).scalars().all()
            rows = db.scalars(select(ChallengeRun).where(
                ChallengeRun.account_id.in_(server_account_ids),
                ChallengeRun.event_id == event_id,
                ChallengeRun.status.in_(
                    ["completed", "provisional", "verified"] if event_id == "city_sprint" else ["completed"]
                ),
            ).order_by(ChallengeRun.elapsed_ms.asc(), ChallengeRun.finished_at.asc()).limit(20)).all()
            return {"event_id": event_id, "results": [
                {"rank": index + 1, "player": row.player_name,
                 "elapsed_ms": row.elapsed_ms, "finished_at": row.finished_at}
                for index, row in enumerate(rows)
            ], "notice": (
                "النتائج مؤقتة حتى اعتماد الإدارة؛ جوائز سباق المدينة تُصرف أسبوعياً بعد مراجعة ترتيب الجمعة."
                if event_id == "city_sprint"
                else "النتائج مرتبة بزمن الخادم ونقاط التحقق؛ تُمنح جوائز محدودة لأول ثلاث محاولات مكتملة يومياً لكل لاعب."
            )}
