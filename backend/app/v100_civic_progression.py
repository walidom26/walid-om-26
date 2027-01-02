"""V100 civic identity, practical licensing, server-verified training and balanced missions."""
from __future__ import annotations

import json
import math
import secrets
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, HTTPException
from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column

try:
    GAME_TZ = ZoneInfo("Africa/Algiers")
except ZoneInfoNotFoundError:
    GAME_TZ = ZoneInfo("Etc/GMT-1")

DRIVING_SCHOOL = (-675.0, -820.0)
WEAPON_RANGE = (1825.0, -820.0)

DRIVING_STEPS = [
    {"key": "school_exit", "title": "الخروج الآمن من المدرسة", "x": -750.0, "z": -610.0, "radius": 48.0, "max_speed": 55.0},
    {"key": "city_lane", "title": "اتباع المسار الحضري", "x": -500.0, "z": -500.0, "radius": 48.0, "max_speed": 75.0},
    {"key": "junction", "title": "اجتياز التقاطع بأمان", "x": -250.0, "z": -500.0, "radius": 48.0, "max_speed": 45.0},
    {"key": "boulevard", "title": "القيادة في الشارع الرئيسي", "x": -250.0, "z": -100.0, "radius": 48.0, "max_speed": 80.0},
    {"key": "turn", "title": "الانعطاف والعودة", "x": -500.0, "z": -100.0, "radius": 48.0, "max_speed": 35.0},
    {"key": "parking", "title": "الاصطفاف أمام مدرسة السياقة", "x": -675.0, "z": -820.0, "radius": 38.0, "max_speed": 3.5},
]

DAILY_MISSIONS = {
    "daily_job_1": {"title_ar": "بداية يوم منتج", "description_ar": "أكمل وظيفة مدنية واحدة اليوم.", "event": "job_completed", "target": 1, "cash": 180, "xp": 35},
    "daily_job_3": {"title_ar": "نشاط المدينة", "description_ar": "أكمل ثلاث وظائف مدنية اليوم.", "event": "job_completed", "target": 3, "cash": 420, "xp": 70},
    "daily_drive_2km": {"title_ar": "جولة في وايز", "description_ar": "قد مركبة قانونية لمسافة كيلومترين اليوم.", "event": "driving_meters", "target": 2000, "cash": 260, "xp": 45},
}
WEEKLY_MISSIONS = {
    "weekly_job_8": {"title_ar": "محترف الخدمات", "description_ar": "أكمل ثماني وظائف مدنية هذا الأسبوع.", "event": "job_completed", "target": 8, "cash": 1500, "xp": 220},
    "weekly_drive_10km": {"title_ar": "خبير طرق المدينة", "description_ar": "قد مركبة قانونية لمسافة 10 كيلومترات هذا الأسبوع.", "event": "driving_meters", "target": 10000, "cash": 1200, "xp": 180},
    "weekly_daily_4": {"title_ar": "ملتزم بالتحديات", "description_ar": "احصل على مكافأة أربع مهام يومية هذا الأسبوع.", "event": "daily_claims", "target": 4, "cash": 900, "xp": 150},
}


def _period(now: int, weekly: bool = False) -> tuple[str, int]:
    local = datetime.fromtimestamp(now, GAME_TZ)
    if weekly:
        start = (local - timedelta(days=local.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        return start.strftime("%Y-%m-%d"), int(start.timestamp())
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start.strftime("%Y-%m-%d"), int(start.timestamp())


def _reward_for_level(level: int) -> tuple[int, str]:
    if level <= 5:
        return 150 + level * 60, "هدية انطلاقة المدينة"
    if level <= 10:
        return 300 + level * 75, "صندوق تقدم المواطن"
    if level <= 20:
        return 600 + level * 85, "حزمة المحترف"
    return 1000 + min(level, 50) * 75, "مكافأة النخبة"


def register_v100_civic(app, context: dict):
    Base = context["Base"]
    engine = context["engine"]
    Account = context["Account"]
    Profile = context["Profile"]
    WalletTransaction = context["WalletTransaction"]
    OwnedVehicle = context["OwnedVehicle"]
    PlayerState = context["PlayerState"]
    VEHICLE_CATALOG = context["VEHICLE_CATALOG"]
    live_world = context["live_world"]
    current_account = context["current_account"]
    db_dep = context["db_dep"]
    write_db_dep = context.get("write_db_dep", db_dep)

    class CivicIdentityCard(Base):
        __tablename__ = "v100_civic_identity_cards"
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
        card_number: Mapped[str] = mapped_column(String(24), unique=True, index=True)
        display_name: Mapped[str] = mapped_column(String(48))
        signature: Mapped[str] = mapped_column(String(64))
        issued_at: Mapped[int] = mapped_column(Integer)

    class CivicLicense(Base):
        __tablename__ = "v100_civic_licenses"
        __table_args__ = (UniqueConstraint("account_id", "license_type", name="uq_v100_civic_license"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        license_type: Mapped[str] = mapped_column(String(24), index=True)
        issued_at: Mapped[int] = mapped_column(Integer)
        training_session_id: Mapped[int] = mapped_column(Integer)

    class TrainingSession(Base):
        __tablename__ = "v100_training_sessions"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        course: Mapped[str] = mapped_column(String(24), index=True)
        status: Mapped[str] = mapped_column(String(16), default="active", index=True)
        current_step: Mapped[int] = mapped_column(Integer, default=0)
        score: Mapped[int] = mapped_column(Integer, default=0)
        attempts: Mapped[int] = mapped_column(Integer, default=0)
        target_solution_json: Mapped[str] = mapped_column(Text, default="[]")
        started_at: Mapped[int] = mapped_column(Integer)
        last_action_at: Mapped[int] = mapped_column(Integer, default=0)
        vehicle_id: Mapped[int] = mapped_column(Integer, default=0)
        ended_at: Mapped[int] = mapped_column(Integer, default=0)

    class TrainingVehicle(Base):
        __tablename__ = "v100_training_vehicles"
        vehicle_id: Mapped[int] = mapped_column(ForeignKey("owned_vehicles.id"), primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        session_id: Mapped[int] = mapped_column(ForeignKey("v100_training_sessions.id"), unique=True, index=True)
        created_at: Mapped[int] = mapped_column(Integer)

    class ActivityEvent(Base):
        __tablename__ = "v100_activity_events"
        __table_args__ = (UniqueConstraint("account_id", "event_key", "source_key", name="uq_v100_activity_source"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        event_key: Mapped[str] = mapped_column(String(40), index=True)
        source_key: Mapped[str] = mapped_column(String(80))
        amount: Mapped[int] = mapped_column(Integer, default=1)
        created_at: Mapped[int] = mapped_column(Integer, index=True)

    class MissionClaim(Base):
        __tablename__ = "v100_mission_claims"
        __table_args__ = (UniqueConstraint("account_id", "period_type", "period_key", "mission_key", name="uq_v100_mission_claim"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        period_type: Mapped[str] = mapped_column(String(12))
        period_key: Mapped[str] = mapped_column(String(10))
        mission_key: Mapped[str] = mapped_column(String(48))
        reward_cash: Mapped[int] = mapped_column(Integer)
        reward_xp: Mapped[int] = mapped_column(Integer)
        claimed_at: Mapped[int] = mapped_column(Integer)

    class LevelReward(Base):
        __tablename__ = "v100_level_rewards"
        __table_args__ = (UniqueConstraint("account_id", "level", name="uq_v100_level_reward"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        level: Mapped[int] = mapped_column(Integer)
        reward_cash: Mapped[int] = mapped_column(Integer)
        reward_title: Mapped[str] = mapped_column(String(64))
        granted_at: Mapped[int] = mapped_column(Integer)

    Base.metadata.create_all(engine, tables=[
        CivicIdentityCard.__table__, CivicLicense.__table__, TrainingSession.__table__,
        TrainingVehicle.__table__, ActivityEvent.__table__, MissionClaim.__table__, LevelReward.__table__,
    ])

    def has_identity(db, account_id: int) -> bool:
        return db.get(CivicIdentityCard, account_id) is not None

    def has_license(db, account_id: int, license_type: str) -> bool:
        return db.scalar(select(CivicLicense.id).where(
            CivicLicense.account_id == account_id, CivicLicense.license_type == license_type
        )) is not None

    def eligibility(db, account_id: int, category: str, level: int | None = None) -> dict:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        required_level = 8 if category == "gang" else 10
        actual_level = int(level if level is not None else (profile.level if profile else 1))
        required = ["identity", "driving"]
        if category in ("police", "army", "republican_guard", "gang"):
            required.append("weapon")
        missing = []
        if not profile:
            missing.append("profile")
        if actual_level < required_level:
            missing.append(f"level_{required_level}")
        if not has_identity(db, account_id):
            missing.append("identity")
        if not has_license(db, account_id, "driving"):
            missing.append("driving")
        if "weapon" in required and not has_license(db, account_id, "weapon"):
            missing.append("weapon")
        return {"eligible": not missing, "required_level": required_level, "missing": missing}

    def require_license(db, account_id: int, license_type: str) -> None:
        if not has_license(db, account_id, license_type):
            label = "رخصة القيادة" if license_type == "driving" else "رخصة حمل السلاح"
            raise HTTPException(403, f"يلزم الحصول على {label} من مركز التدريب أولاً.")

    def is_training_vehicle(db, account_id: int, vehicle_id: int) -> bool:
        row = db.get(TrainingVehicle, vehicle_id)
        if not row or row.account_id != account_id:
            return False
        session = db.get(TrainingSession, row.session_id)
        return bool(session and session.course == "driving" and session.status == "active" and session.vehicle_id == vehicle_id)

    def record_activity(db, account_id: int, event_key: str, amount: int, source_key: str, created_at: int | None = None) -> None:
        if amount <= 0 or not source_key:
            return
        existing = db.scalar(select(ActivityEvent.id).where(
            ActivityEvent.account_id == account_id,
            ActivityEvent.event_key == event_key,
            ActivityEvent.source_key == source_key,
        ))
        if existing:
            return
        db.add(ActivityEvent(account_id=account_id, event_key=event_key, source_key=source_key[:80],
                             amount=int(amount), created_at=int(created_at or time.time())))

    def award_xp(db, profile, amount: int, reason: str = "progression") -> list[dict]:
        amount = max(0, min(100000, int(amount)))
        if amount > 0:
            profile.xp = int(profile.xp or 0) + amount
        # Also consume XP bonuses written by legacy progression in the same transaction.
        level_ups = []
        while int(profile.level or 1) < 100 and profile.xp >= max(1000, int(profile.level or 1) * 1000):
            profile.xp -= max(1000, int(profile.level or 1) * 1000)
            profile.level = int(profile.level or 1) + 1
            level = int(profile.level)
            reward = db.scalar(select(LevelReward).where(
                LevelReward.account_id == profile.account_id, LevelReward.level == level
            ))
            cash, title = _reward_for_level(level)
            reward_granted = reward is None
            if reward_granted:
                reward = LevelReward(account_id=profile.account_id, level=level, reward_cash=cash,
                                     reward_title=title, granted_at=int(time.time()))
                db.add(reward)
                profile.cash += cash
                db.add(WalletTransaction(account_id=profile.account_id, amount=cash,
                                         kind="level_reward", reason=f"V100 level {level}: {title}"))
            level_ups.append({"level": level, "cash_reward": cash if reward_granted else 0,
                              "gift": title if reward_granted else ""})
        return level_ups

    def _local_start(period_key: str) -> int:
        return int(datetime.strptime(period_key, "%Y-%m-%d").replace(tzinfo=GAME_TZ).timestamp())

    def _mission_progress(db, account_id: int, spec: dict, since: int, period_type: str, period_key: str) -> int:
        if spec["event"] == "daily_claims":
            return int(db.scalar(select(text("COALESCE(SUM(amount),0)")).select_from(ActivityEvent).where(
                ActivityEvent.account_id == account_id,
                ActivityEvent.event_key == "daily_claims",
                ActivityEvent.created_at >= since,
            )) or 0)
        return int(db.scalar(select(text("COALESCE(SUM(amount),0)")).select_from(ActivityEvent).where(
            ActivityEvent.account_id == account_id,
            ActivityEvent.event_key == spec["event"],
            ActivityEvent.created_at >= since,
        )) or 0)

    def _mission_payload(db, account_id: int, period_type: str, now: int) -> dict:
        is_weekly = period_type == "weekly"
        missions = WEEKLY_MISSIONS if is_weekly else DAILY_MISSIONS
        period_key, since = _period(now, is_weekly)
        rows = []
        for key, spec in missions.items():
            progress = _mission_progress(db, account_id, spec, since, period_type, period_key)
            claimed = db.scalar(select(MissionClaim.id).where(
                MissionClaim.account_id == account_id,
                MissionClaim.period_type == period_type,
                MissionClaim.period_key == period_key,
                MissionClaim.mission_key == key,
            )) is not None
            rows.append({
                "id": key, "title_ar": spec["title_ar"], "description_ar": spec["description_ar"],
                "progress": min(progress, spec["target"]), "raw_progress": progress,
                "target": spec["target"], "reward": {"cash": spec["cash"], "xp": spec["xp"]},
                "completed": progress >= spec["target"], "claimed": claimed,
            })
        return {"period": period_type, "period_key": period_key, "reset_at": since + (7 * 86400 if is_weekly else 86400), "missions": rows}

    def _position(db, account_id: int):
        return db.get(PlayerState, account_id)

    def _current_live_pose(db, account_id: int) -> dict | None:
        # A persisted PlayerState is only a resume point. Spawn and training
        # decisions must use the current socket-owned pose from the right server.
        binding = live_world.by_account.get(int(account_id))
        if not binding or len(binding) != 2:
            return None
        room, websocket = binding
        account = db.get(Account, int(account_id))
        if not account:
            return None
        room_server = str(room).split(":", 1)[0] if ":" in str(room) else "main"
        if room_server != str(account.server_id or "main"):
            return None
        entry = live_world.rooms.get(room, {}).get(int(account_id))
        if not entry or entry.get("ws") is not websocket:
            return None
        state = entry.get("state")
        if not isinstance(state, dict):
            return None
        # On foot, the server advances authoritative position from input packets;
        # vehicle occupants send pose packets. Accept the freshest of both clocks.
        pose_at = max(
            float(entry.get("last_pose_at") or 0.0),
            float(entry.get("last_input_at") or 0.0),
        )
        age = time.monotonic() - pose_at
        if pose_at <= 0.0 or age < 0.0 or age > 10.0:
            return None
        try:
            pose = {
                "x": float(state.get("x")),
                "y": float(state.get("y", 0.15)),
                "z": float(state.get("z")),
                "heading": float(state.get("heading", 0.0)),
            }
        except (TypeError, ValueError, OverflowError):
            return None
        if not all(math.isfinite(value) for value in pose.values()):
            return None
        return pose

    def _near_training_site(db, account_id: int, course: str) -> dict | None:
        pose = _current_live_pose(db, account_id)
        if pose is None:
            return None
        center = DRIVING_SCHOOL if course == "driving" else WEAPON_RANGE
        return pose if math.hypot(pose["x"] - center[0], pose["z"] - center[1]) <= 65.0 else None

    def _license_payload(db, account_id: int) -> list[dict]:
        rows = db.scalars(select(CivicLicense).where(CivicLicense.account_id == account_id).order_by(CivicLicense.issued_at.asc())).all()
        return [{"type": row.license_type, "status": "active", "issued_at": row.issued_at, "permanent": True} for row in rows]

    def _issue_license(db, account_id: int, license_type: str, session_id: int, now: int) -> bool:
        existing = db.scalar(select(CivicLicense).where(
            CivicLicense.account_id == account_id, CivicLicense.license_type == license_type
        ).with_for_update())
        if existing:
            return False
        db.add(CivicLicense(account_id=account_id, license_type=license_type,
                            issued_at=now, training_session_id=session_id))
        return True

    @app.get("/v100/civic/dashboard")
    def civic_dashboard(account=Depends(current_account), db=Depends(db_dep)):
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        card = db.get(CivicIdentityCard, account.id)
        active = db.scalars(select(TrainingSession).where(
            TrainingSession.account_id == account.id, TrainingSession.status == "active"
        ).order_by(TrainingSession.id.desc())).all()
        active_payload = []
        for training in active:
            item = {"id": training.id, "course": training.course, "step": training.current_step,
                    "score": training.score, "attempts": training.attempts}
            if training.course == "weapon":
                target_layout = json.loads(training.target_solution_json or "[]")
                item["target_lane"] = int(target_layout[training.current_step]) if training.current_step < len(target_layout) else -1
            elif training.course == "driving":
                item["next_checkpoint"] = DRIVING_STEPS[training.current_step] if training.current_step < len(DRIVING_STEPS) else None
                lesson_vehicle = db.scalar(select(OwnedVehicle).where(
                    OwnedVehicle.id == training.vehicle_id, OwnedVehicle.owner_account_id == account.id
                ))
                if lesson_vehicle and is_training_vehicle(db, account.id, lesson_vehicle.id):
                    item["vehicle"] = {
                        "id": lesson_vehicle.id, "model_id": lesson_vehicle.model_id,
                        "plate": lesson_vehicle.plate, "color": lesson_vehicle.color,
                        "health": lesson_vehicle.health, "fuel": lesson_vehicle.fuel,
                        "position": {"x": lesson_vehicle.world_x, "y": lesson_vehicle.world_y,
                                     "z": lesson_vehicle.world_z, "heading": lesson_vehicle.world_heading},
                        "lease_token": lesson_vehicle.lease_token,
                        "model": VEHICLE_CATALOG.get(lesson_vehicle.model_id, {}),
                    }
            active_payload.append(item)
        level_rewards = db.scalars(select(LevelReward).where(
            LevelReward.account_id == account.id
        ).order_by(LevelReward.level.desc()).limit(12)).all()
        return {
            "version": "V100", "level": int(profile.level) if profile else 1,
            "xp": int(profile.xp or 0) if profile else 0,
            "cash": int(profile.cash or 0) if profile else 0,
            "display_name": profile.display_name if profile else "",
            "identity_card": ({"number": card.card_number, "display_name": card.display_name,
                               "signature": card.signature, "issued_at": card.issued_at, "permanent": True}
                              if card else None),
            "licenses": _license_payload(db, account.id),
            "level_rewards": [{"level": r.level, "cash_reward": r.reward_cash,
                               "gift": r.reward_title, "granted_at": r.granted_at}
                              for r in level_rewards],
            "active_training": active_payload,
            "eligibility": {
                "police": eligibility(db, account.id, "police", int(profile.level) if profile else 1),
                "army": eligibility(db, account.id, "army", int(profile.level) if profile else 1),
                "republican_guard": eligibility(db, account.id, "republican_guard", int(profile.level) if profile else 1),
                "ems": eligibility(db, account.id, "ems", int(profile.level) if profile else 1),
                "gang": eligibility(db, account.id, "gang", int(profile.level) if profile else 1),
            }
        }

    @app.post("/v100/civic/identity/issue")
    def issue_identity(data: dict, account=Depends(current_account), db=Depends(write_db_dep)):
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "ملف الشخصية غير موجود.")
        if int(profile.level or 1) < 5:
            raise HTTPException(403, "يمكن استخراج بطاقة التعريف ابتداءً من المستوى 5.")
        existing = db.get(CivicIdentityCard, account.id)
        if existing:
            raise HTTPException(409, "بطاقة التعريف صادرة بالفعل وهي دائمة ولا يمكن إصدار نسخة ثانية.")
        signature = " ".join(str(data.get("signature", "")).strip().split())
        display_name = " ".join(str(profile.display_name or "").strip().split())
        if not signature or signature.casefold() != display_name.casefold():
            raise HTTPException(422, "يجب أن يطابق التوقيع اسم شخصيتك المسجل.")
        now = int(time.time())
        card_number = f"WC-ID-{account.id:08d}"
        db.add(CivicIdentityCard(account_id=account.id, card_number=card_number,
                                 display_name=display_name, signature=signature, issued_at=now))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "بطاقة التعريف موجودة بالفعل.")
        return {"success": True, "identity_card": {"number": card_number, "display_name": display_name,
                "signature": signature, "issued_at": now, "permanent": True}}

    @app.post("/v100/training/{course}/start")
    def start_training(course: str, account=Depends(current_account), db=Depends(write_db_dep)):
        course = str(course).strip().lower()
        if course not in ("driving", "weapon"):
            raise HTTPException(404, "نوع التدريب غير معروف.")
        if not has_identity(db, account.id):
            raise HTTPException(403, "استخرج بطاقة التعريف من البلدية أولاً.")
        license_type = "driving" if course == "driving" else "weapon"
        if has_license(db, account.id, license_type):
            raise HTTPException(409, "الرخصة صادرة بالفعل وهي دائمة.")
        training_pose = _near_training_site(db, account.id, course)
        if training_pose is None:
            raise HTTPException(409, "اقترب من باب مركز التدريب المحدد وحرّك شخصيتك حتى يثبت موقعك المباشر.")
        previous = db.scalar(select(TrainingSession).where(
            TrainingSession.account_id == account.id,
            TrainingSession.course == course,
            TrainingSession.status == "active",
        ).with_for_update())
        if previous:
            raise HTTPException(409, "لديك تدريب نشط بالفعل؛ أكمله أو أعد فتح لوحة المركز.")
        now = int(time.time())
        target_layout = [secrets.randbelow(3) for _ in range(10)] if course == "weapon" else []
        session = TrainingSession(account_id=account.id, course=course, status="active",
                                  current_step=0, score=0, attempts=0,
                                  target_solution_json=json.dumps(target_layout),
                                  started_at=now, last_action_at=0)
        db.add(session)
        db.flush()
        if course == "driving":
            model_id = "compact_sedan"
            if model_id not in VEHICLE_CATALOG:
                raise HTTPException(503, "سيارة التدريب غير متاحة حالياً.")
            plate = "WCT" + secrets.token_hex(3).upper()
            token = secrets.token_hex(24)
            vehicle = OwnedVehicle(
                owner_account_id=account.id, model_id=model_id, display_name="سيارة تعليم وايز",
                plate=plate, color="#E7E9E9", health=1000, fuel=100.0, odometer=0.0,
                stored=False, locked=False, world_x=float(training_pose["x"]) + 3.0,
                world_y=float(training_pose["y"]) + 0.4, world_z=float(training_pose["z"]),
                world_heading=float(training_pose["heading"]), lease_token=token,
                lease_until=now + 1800, last_state_at=now,
            )
            db.add(vehicle)
            db.flush()
            session.vehicle_id = vehicle.id
            db.add(TrainingVehicle(vehicle_id=vehicle.id, account_id=account.id,
                                   session_id=session.id, created_at=now))
            db.commit()
            db.refresh(vehicle)
            vehicle_data = {
                "id": vehicle.id, "model_id": vehicle.model_id, "plate": vehicle.plate,
                "color": vehicle.color, "health": vehicle.health, "fuel": vehicle.fuel,
                "position": {"x": vehicle.world_x, "y": vehicle.world_y, "z": vehicle.world_z,
                             "heading": vehicle.world_heading},
                "locked": False,
            }
            return {"success": True, "session_id": session.id, "course": "driving", "step": 0,
                    "steps": DRIVING_STEPS, "next_checkpoint": DRIVING_STEPS[0],
                    "vehicle": vehicle_data, "lease_token": token, "model": VEHICLE_CATALOG[model_id]}
        db.commit()
        return {"success": True, "session_id": session.id, "course": "weapon",
                "targets": 10, "required_hits": 8, "score": 0, "attempts": 0,
                "target": 1, "target_lane": target_layout[0],
                "message_ar": "صوّب على الموضع الذي يظهر فيه الهدف. تحتاج إلى 8 إصابات على الأقل من أصل 10."}

    @app.post("/v100/training/driving/checkpoint")
    def driving_checkpoint(data: dict, account=Depends(current_account), db=Depends(write_db_dep)):
        session_id = int(data.get("session_id", 0))
        row = db.scalar(select(TrainingSession).where(
            TrainingSession.id == session_id, TrainingSession.account_id == account.id,
            TrainingSession.course == "driving", TrainingSession.status == "active",
        ).with_for_update())
        if not row:
            raise HTTPException(404, "جلسة تدريب السياقة غير موجودة أو انتهت.")
        expected = int(row.current_step)
        if int(data.get("checkpoint", -1)) != expected or expected >= len(DRIVING_STEPS):
            raise HTTPException(409, "نقطة التدريب ليست التالية في المسار.")
        vehicle = db.scalar(select(OwnedVehicle).where(
            OwnedVehicle.id == row.vehicle_id, OwnedVehicle.owner_account_id == account.id
        ).with_for_update())
        if not vehicle or vehicle.stored or not is_training_vehicle(db, account.id, vehicle.id):
            raise HTTPException(409, "سيارة التدريب غير متاحة.")
        step = DRIVING_STEPS[expected]
        distance = math.hypot(float(vehicle.world_x) - step["x"], float(vehicle.world_z) - step["z"])
        if distance > step["radius"]:
            raise HTTPException(409, "اقترب بالمركبة من نقطة المسار المحددة.")
        speed = abs(float(vehicle.last_reported_speed or 0.0))
        if speed > step["max_speed"]:
            raise HTTPException(409, "خفف السرعة وأعد اجتياز نقطة التدريب.")
        now = int(time.time())
        minimum_gap = 7 if expected == 0 else 4
        if row.last_action_at and now - row.last_action_at < minimum_gap:
            raise HTTPException(429, "تمهل قليلاً قبل تسجيل نقطة التدريب التالية.")
        row.current_step += 1
        row.last_action_at = now
        if row.current_step < len(DRIVING_STEPS):
            db.commit()
            return {"success": True, "completed": False, "session_id": row.id,
                    "step": row.current_step, "steps_total": len(DRIVING_STEPS),
                    "next_checkpoint": DRIVING_STEPS[row.current_step]}
        row.status = "completed"
        row.ended_at = now
        _issue_license(db, account.id, "driving", row.id, now)
        record_activity(db, account.id, "training_completed", 1, f"driving:{row.id}", now)
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        level_ups = award_xp(db, profile, 100, "driving_training") if profile else []
        tv = db.get(TrainingVehicle, row.vehicle_id)
        if tv:
            db.delete(tv)
        db.delete(vehicle)
        db.commit()
        return {"success": True, "completed": True, "session_id": row.id,
                "license": "driving", "level_ups": level_ups,
                "message_ar": "نجحت في اختبار السياقة وحصلت على رخصة قيادة دائمة."}

    @app.post("/v100/training/weapon/target")
    def weapon_target(data: dict, account=Depends(current_account), db=Depends(write_db_dep)):
        session_id = int(data.get("session_id", 0))
        row = db.scalar(select(TrainingSession).where(
            TrainingSession.id == session_id, TrainingSession.account_id == account.id,
            TrainingSession.course == "weapon", TrainingSession.status == "active",
        ).with_for_update())
        if not row:
            raise HTTPException(404, "جلسة ميدان الرمي غير موجودة أو انتهت.")
        if not _near_training_site(db, account.id, "weapon"):
            raise HTTPException(409, "يجب أن تبقى داخل ميدان التدريب أثناء الاختبار.")
        target = int(data.get("target", 0))
        if target != row.current_step + 1 or target < 1 or target > 10:
            raise HTTPException(409, "استهدف اللوحة التالية بالترتيب.")
        now = int(time.time())
        if row.last_action_at and now - row.last_action_at < 1:
            raise HTTPException(429, "انتظر لحظة بين المحاولات.")
        # The server owns the training outcome; clients submit only a target attempt.
        target_layout = json.loads(row.target_solution_json or "[]")
        if len(target_layout) != 10:
            raise HTTPException(500, "تعذر تحميل نمط أهداف التدريب.")
        aim_lane = int(data.get("aim_lane", -1))
        if aim_lane < 0 or aim_lane > 2:
            raise HTTPException(422, "اختر موضع التصويب المعروض.")
        target_lane = int(target_layout[row.current_step])
        hit = aim_lane == target_lane
        row.attempts += 1
        row.current_step += 1
        row.score += 1 if hit else 0
        row.last_action_at = now
        finished = row.current_step >= 10
        passed = finished and row.score >= 8
        level_ups = []
        if finished:
            row.status = "completed" if passed else "failed"
            row.ended_at = now
            if passed:
                _issue_license(db, account.id, "weapon", row.id, now)
                record_activity(db, account.id, "training_completed", 1, f"weapon:{row.id}", now)
                profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
                level_ups = award_xp(db, profile, 90, "weapon_training") if profile else []
        db.commit()
        return {"success": True, "finished": finished, "passed": passed,
                "target": row.current_step + 1 if not finished else row.current_step,
                "target_lane": int(target_layout[row.current_step]) if not finished else -1,
                "completed_targets": row.current_step, "targets_total": 10, "hits": row.score,
                "attempts": row.attempts, "required_hits": 8, "hit": hit,
                "license": "weapon" if passed else "",
                "level_ups": level_ups,
                "message_ar": ("اجتزت التدريب وحصلت على رخصة حمل السلاح الدائمة." if passed else
                               ("لم تحقق 8 إصابات. يمكنك إعادة التدريب من المركز." if finished else "تم تسجيل نتيجة الهدف."))}

    @app.post("/v100/training/{course}/cancel")
    def cancel_training(course: str, data: dict, account=Depends(current_account), db=Depends(write_db_dep)):
        session_id = int(data.get("session_id", 0))
        row = db.scalar(select(TrainingSession).where(
            TrainingSession.id == session_id, TrainingSession.account_id == account.id,
            TrainingSession.course == course, TrainingSession.status == "active",
        ).with_for_update())
        if not row:
            raise HTTPException(404, "جلسة التدريب غير موجودة.")
        if course == "driving" and row.vehicle_id:
            tv = db.get(TrainingVehicle, row.vehicle_id)
            if tv:
                db.delete(tv)
            vehicle = db.get(OwnedVehicle, row.vehicle_id)
            if vehicle:
                vehicle.stored = True
                vehicle.locked = True
                vehicle.lease_token = None
                vehicle.lease_until = 0
                vehicle.last_state_at = 0
                db.delete(vehicle)
        row.status = "cancelled"
        row.ended_at = int(time.time())
        db.commit()
        return {"success": True, "cancelled": True, "course": course}

    @app.get("/v100/missions")
    def missions_dashboard(account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        return {"version": "V100", "timezone": "Africa/Algiers",
                "daily": _mission_payload(db, account.id, "daily", now),
                "weekly": _mission_payload(db, account.id, "weekly", now)}

    @app.post("/v100/missions/{period_type}/{mission_key}/claim")
    def claim_mission(period_type: str, mission_key: str, account=Depends(current_account), db=Depends(write_db_dep)):
        if period_type not in ("daily", "weekly"):
            raise HTTPException(404, "فترة المهمة غير معروفة.")
        mission_map = DAILY_MISSIONS if period_type == "daily" else WEEKLY_MISSIONS
        spec = mission_map.get(mission_key)
        if not spec:
            raise HTTPException(404, "المهمة غير موجودة.")
        now = int(time.time())
        period_key, since = _period(now, period_type == "weekly")
        progress = _mission_progress(db, account.id, spec, since, period_type, period_key)
        if progress < spec["target"]:
            raise HTTPException(409, "لم تكتمل شروط المهمة بعد.")
        existing = db.scalar(select(MissionClaim).where(
            MissionClaim.account_id == account.id, MissionClaim.period_type == period_type,
            MissionClaim.period_key == period_key, MissionClaim.mission_key == mission_key,
        ).with_for_update())
        if existing:
            raise HTTPException(409, "مكافأة هذه المهمة استُلمت بالفعل خلال الفترة الحالية.")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "ملف الشخصية غير موجود.")
        claim = MissionClaim(account_id=account.id, period_type=period_type, period_key=period_key,
                             mission_key=mission_key, reward_cash=spec["cash"], reward_xp=spec["xp"],
                             claimed_at=now)
        db.add(claim)
        if period_type == "daily":
            record_activity(db, account.id, "daily_claims", 1,
                f"v100_daily:{period_key}:{mission_key}", now)
        profile.cash += spec["cash"]
        level_ups = award_xp(db, profile, spec["xp"], f"mission:{mission_key}")
        db.add(WalletTransaction(account_id=account.id, amount=spec["cash"], kind="mission_reward",
                                 reason=f"V100 {period_type}: {mission_key}"))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "المكافأة استُلمت بالفعل.")
        return {"success": True, "period": period_type, "mission_id": mission_key,
                "reward": {"cash": spec["cash"], "xp": spec["xp"]},
                "level": profile.level, "xp": profile.xp, "level_ups": level_ups,
                "cash": profile.cash}

    return {
        "CivicIdentityCard": CivicIdentityCard, "CivicLicense": CivicLicense,
        "TrainingSession": TrainingSession, "TrainingVehicle": TrainingVehicle,
        "ActivityEvent": ActivityEvent, "MissionClaim": MissionClaim, "LevelReward": LevelReward,
        "has_identity": has_identity, "has_license": has_license,
        "require_license": require_license, "eligibility": eligibility,
        "is_training_vehicle": is_training_vehicle, "record_activity": record_activity,
        "award_xp": award_xp, "driving_steps": DRIVING_STEPS,
    }
