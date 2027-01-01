"""Persistent V57 twice-weekly six-round city championship.

The service uses server-observed world positions for every checkpoint. The
client can request the next checkpoint, but cannot submit a finish time,
finish order, qualifier list or prize recipient.
"""
from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import (
    Boolean, ForeignKey, Integer, String, Text, UniqueConstraint, select, text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.v56_weekly_race_schedule import GAME_TIMEZONE, next_race_start
from app.v57_friday_championship import (
    ENTRY_FEE_CASH, ROUND_BREAK_SECONDS, ROUND_RULES,
    evaluate_round, final_prizes,
)

# Same signed course used by the V52 city race until the authored championship
# route asset is delivered. Checkpoint order and coordinates stay server-owned.
CHAMPIONSHIP_CHECKPOINTS = (
    {"key": "start", "x": 0.0, "z": -48.0, "radius": 14.0},
    {"key": "north_bend", "x": 48.0, "z": -48.0, "radius": 14.0},
    {"key": "east_turn", "x": 72.0, "z": 0.0, "radius": 14.0},
    {"key": "south_curve", "x": 48.0, "z": 48.0, "radius": 14.0},
    {"key": "finish", "x": 0.0, "z": 72.0, "radius": 14.0},
)
ROUND_DEADLINE_SECONDS = 15 * 60
MAX_POSE_AGE_SECONDS = 5.0


def _epoch() -> int:
    return int(time.time())


def _epoch_ms() -> int:
    return int(time.time() * 1000)


def _aware_now() -> datetime:
    return datetime.now(timezone.utc)


def register_v57_championship(app: FastAPI, context: dict[str, Any]) -> None:
    Base = context["Base"]
    engine = context["engine"]
    Account = context["Account"]
    Profile = context["Profile"]
    WalletTransaction = context["WalletTransaction"]
    OwnedVehicle = context["OwnedVehicle"]
    current_account = context["current_account"]
    admin_account = context["admin_account"]
    db_dep = context["db_dep"]
    write_db_dep = context.get("serialized_write_db_dep") or db_dep
    server_position = context["server_position"]
    vehicle_catalog = context.get("vehicle_catalog", {})

    class Championship(Base):
        __tablename__ = "v57_championships"
        __table_args__ = (
            UniqueConstraint("server_id", "schedule_key", name="uq_v57_server_schedule"),
        )
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        server_id: Mapped[str] = mapped_column(String(40), index=True)
        schedule_key: Mapped[str] = mapped_column(String(24))
        scheduled_start_at: Mapped[int] = mapped_column(Integer, index=True)
        registration_open_at: Mapped[int] = mapped_column(Integer)
        status: Mapped[str] = mapped_column(String(24), default="registration", index=True)
        current_round: Mapped[int] = mapped_column(Integer, default=0)
        capacity: Mapped[int] = mapped_column(Integer, default=100)
        entry_fee: Mapped[int] = mapped_column(Integer, default=ENTRY_FEE_CASH)
        created_at: Mapped[int] = mapped_column(Integer)
        settled_at: Mapped[int] = mapped_column(Integer, default=0)
        verification_reason: Mapped[str] = mapped_column(String(500), default="")
        result_json: Mapped[str] = mapped_column(Text, default="{}")

    class ChampionshipEntry(Base):
        __tablename__ = "v57_championship_entries"
        __table_args__ = (
            UniqueConstraint("championship_id", "account_id", name="uq_v57_championship_account"),
        )
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        championship_id: Mapped[int] = mapped_column(ForeignKey("v57_championships.id"), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        server_id: Mapped[str] = mapped_column(String(40), index=True)
        display_name: Mapped[str] = mapped_column(String(24))
        vehicle_id: Mapped[int] = mapped_column(ForeignKey("owned_vehicles.id"))
        status: Mapped[str] = mapped_column(String(20), default="registered", index=True)
        paid_cash: Mapped[int] = mapped_column(Integer, default=ENTRY_FEE_CASH)
        created_at: Mapped[int] = mapped_column(Integer)

    class ChampionshipRound(Base):
        __tablename__ = "v57_championship_rounds"
        __table_args__ = (
            UniqueConstraint("championship_id", "round_number", name="uq_v57_championship_round"),
        )
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        championship_id: Mapped[int] = mapped_column(ForeignKey("v57_championships.id"), index=True)
        round_number: Mapped[int] = mapped_column(Integer)
        status: Mapped[str] = mapped_column(String(20), default="running", index=True)
        entrants_count: Mapped[int] = mapped_column(Integer)
        qualifiers_needed: Mapped[int] = mapped_column(Integer)
        started_at: Mapped[int] = mapped_column(Integer)
        deadline_at: Mapped[int] = mapped_column(Integer)
        next_round_at: Mapped[int] = mapped_column(Integer, default=0)
        finish_order_json: Mapped[str] = mapped_column(Text, default="[]")
        qualified_ids_json: Mapped[str] = mapped_column(Text, default="[]")

    class ChampionshipRoundEntry(Base):
        __tablename__ = "v57_championship_round_entries"
        __table_args__ = (
            UniqueConstraint("round_id", "account_id", name="uq_v57_round_account"),
        )
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        round_id: Mapped[int] = mapped_column(ForeignKey("v57_championship_rounds.id"), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        vehicle_id: Mapped[int] = mapped_column(ForeignKey("owned_vehicles.id"))
        status: Mapped[str] = mapped_column(String(20), default="racing", index=True)
        next_checkpoint: Mapped[int] = mapped_column(Integer, default=0)
        started_at_ms: Mapped[int] = mapped_column(Integer)
        finished_at_ms: Mapped[int] = mapped_column(Integer, default=0)
        last_checkpoint_at: Mapped[int] = mapped_column(Integer, default=0)

    class ChampionshipRefund(Base):
        __tablename__ = "v57_championship_refunds"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        entry_id: Mapped[int] = mapped_column(ForeignKey("v57_championship_entries.id"), unique=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        amount: Mapped[int] = mapped_column(Integer)
        reference: Mapped[str] = mapped_column(String(100), unique=True)
        created_at: Mapped[int] = mapped_column(Integer)

    class ChampionshipGoldLedger(Base):
        __tablename__ = "v57_championship_gold_ledger"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        championship_id: Mapped[int] = mapped_column(ForeignKey("v57_championships.id"), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        amount: Mapped[int] = mapped_column(Integer)
        reference: Mapped[str] = mapped_column(String(120), unique=True)
        created_at: Mapped[int] = mapped_column(Integer)

    class ChampionshipPrize(Base):
        __tablename__ = "v57_championship_prizes"
        __table_args__ = (
            UniqueConstraint("championship_id", "account_id", name="uq_v57_championship_prize"),
        )
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        championship_id: Mapped[int] = mapped_column(ForeignKey("v57_championships.id"), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        place: Mapped[int] = mapped_column(Integer)
        cash: Mapped[int] = mapped_column(Integer)
        gold: Mapped[int] = mapped_column(Integer)
        created_at: Mapped[int] = mapped_column(Integer)

    Base.metadata.create_all(bind=engine, tables=[
        Championship.__table__, ChampionshipEntry.__table__,
        ChampionshipRound.__table__, ChampionshipRoundEntry.__table__,
        ChampionshipRefund.__table__, ChampionshipPrize.__table__,
        ChampionshipGoldLedger.__table__,
    ])

    class JoinInput(BaseModel):
        vehicle_id: int = Field(gt=0)

    class CheckpointInput(BaseModel):
        checkpoint_key: str = Field(min_length=2, max_length=64)

    class VerifyInput(BaseModel):
        reason: str = Field(min_length=8, max_length=500)

    def _round_rule(number: int) -> dict:
        return dict(ROUND_RULES[number - 1])

    def _championship_for_server(db: Session, server_id: str, create: bool = True):
        now = _epoch()
        active = db.scalar(select(Championship).where(
            Championship.server_id == server_id,
            Championship.status.in_((
                "registration", "running", "intermission", "awaiting_verification",
            )),
            Championship.scheduled_start_at >= now - 6 * 60 * 60,
        ).order_by(Championship.scheduled_start_at.desc()).limit(1))
        if active or not create:
            return active
        start = next_race_start(_aware_now())
        local_start = start.astimezone(GAME_TIMEZONE)
        schedule_key = local_start.strftime("%Y%m%d-%H%M")
        existing = db.scalar(select(Championship).where(
            Championship.server_id == server_id,
            Championship.schedule_key == schedule_key,
        ))
        if existing:
            return existing
        start_at = int(start.timestamp())
        championship = Championship(
            server_id=server_id,
            schedule_key=schedule_key,
            scheduled_start_at=start_at,
            registration_open_at=start_at - 15 * 60,
            status="registration",
            current_round=0,
            capacity=100,
            entry_fee=ENTRY_FEE_CASH,
            created_at=now,
        )
        db.add(championship)
        db.flush()
        return championship

    def _refund_all(db: Session, championship: Championship, reason: str, now: int) -> list[int]:
        # Cancellation refunds every paid entrant, including players who
        # qualified or were eliminated in an earlier round. The unique refund
        # row makes retries idempotent.
        rows = db.scalars(select(ChampionshipEntry).where(
            ChampionshipEntry.championship_id == championship.id,
            ChampionshipEntry.status != "refunded",
        ).with_for_update()).all()
        refunded: list[int] = []
        for entry in rows:
            already = db.scalar(select(ChampionshipRefund.id).where(
                ChampionshipRefund.entry_id == entry.id,
            ))
            if already:
                continue
            profile = db.scalar(select(Profile).where(
                Profile.account_id == entry.account_id,
            ).with_for_update())
            if profile is None:
                continue
            profile.cash = int(profile.cash) + int(entry.paid_cash)
            reference = f"v57:championship:{championship.id}:entry:{entry.id}:refund"
            db.add(ChampionshipRefund(
                entry_id=entry.id, account_id=entry.account_id,
                amount=entry.paid_cash, reference=reference, created_at=now,
            ))
            db.add(WalletTransaction(
                account_id=entry.account_id, amount=entry.paid_cash,
                kind="championship_refund", reason=reason[:120],
            ))
            entry.status = "refunded"
            refunded.append(int(entry.account_id))
        championship.status = "cancelled"
        championship.result_json = json.dumps({
            "reason": reason, "refunded_account_ids": refunded,
        }, ensure_ascii=False)
        return refunded

    def _create_round(db: Session, championship: Championship, number: int,
                      account_vehicle_pairs: list[tuple[int, int]], now: int):
        rule = _round_rule(number)
        if len(account_vehicle_pairs) != int(rule["entrants"]):
            raise HTTPException(409, "عدد المتأهلين لا يطابق قواعد الجولة التالية")
        round_row = ChampionshipRound(
            championship_id=championship.id,
            round_number=number,
            status="running",
            entrants_count=len(account_vehicle_pairs),
            qualifiers_needed=int(rule["advance"]),
            started_at=now,
            deadline_at=now + ROUND_DEADLINE_SECONDS,
            next_round_at=0,
        )
        db.add(round_row)
        db.flush()
        start_ms = now * 1000
        for account_id, vehicle_id in account_vehicle_pairs:
            db.add(ChampionshipRoundEntry(
                round_id=round_row.id, account_id=account_id, vehicle_id=vehicle_id,
                status="racing", next_checkpoint=0,
                started_at_ms=start_ms, finished_at_ms=0, last_checkpoint_at=0,
            ))
        championship.current_round = number
        championship.status = "running"
        return round_row

    def _close_round(db: Session, championship: Championship,
                     round_row: ChampionshipRound, now: int):
        rule = _round_rule(int(round_row.round_number))
        entries = db.scalars(select(ChampionshipRoundEntry).where(
            ChampionshipRoundEntry.round_id == round_row.id,
        ).with_for_update()).all()
        finishers = sorted(
            (row for row in entries if row.finished_at_ms > 0),
            key=lambda row: (row.finished_at_ms, row.id),
        )
        result = evaluate_round(
            int(round_row.round_number),
            [row.account_id for row in entries],
            [row.account_id for row in finishers],
            _aware_now(),
        )
        if not result["closed"]:
            return False
        qualified = set(result["qualified_ids"])
        for row in entries:
            row.status = "qualified" if row.account_id in qualified else "eliminated"
            championship_entry = db.scalar(select(ChampionshipEntry).where(
                ChampionshipEntry.championship_id == championship.id,
                ChampionshipEntry.account_id == row.account_id,
            ).with_for_update())
            if championship_entry:
                championship_entry.status = "qualified" if row.account_id in qualified else "eliminated"
        round_row.status = "completed"
        round_row.finish_order_json = json.dumps(
            [row.account_id for row in finishers], separators=(",", ":"),
        )
        round_row.qualified_ids_json = json.dumps(
            result["qualified_ids"], separators=(",", ":"),
        )
        if int(round_row.round_number) == 6:
            championship.status = "awaiting_verification"
            championship.result_json = json.dumps({
                "final_round": result,
                "podium_order": result["qualified_ids"],
                "verification_required": True,
            }, ensure_ascii=False)
        else:
            round_row.next_round_at = now + ROUND_BREAK_SECONDS
            championship.status = "intermission"
        return True

    def _advance(db: Session, championship: Championship, now: int) -> None:
        if championship.status == "registration" and now >= int(championship.scheduled_start_at):
            entries = db.scalars(select(ChampionshipEntry).where(
                ChampionshipEntry.championship_id == championship.id,
                ChampionshipEntry.status == "registered",
            ).order_by(ChampionshipEntry.id.asc()).with_for_update()).all()
            if len(entries) != 100:
                _refund_all(db, championship,
                            "لم يكتمل العدد المطلوب للبطولة؛ تمت إعادة رسوم الاشتراك.", now)
                return
            pairs = [(int(row.account_id), int(row.vehicle_id)) for row in entries]
            _create_round(db, championship, 1, pairs, now)

        if championship.status == "running":
            round_row = db.scalar(select(ChampionshipRound).where(
                ChampionshipRound.championship_id == championship.id,
                ChampionshipRound.round_number == championship.current_round,
            ).with_for_update())
            if round_row is None:
                championship.status = "cancelled"
                championship.result_json = json.dumps({"reason": "missing_round_record"})
                return
            entries = db.scalars(select(ChampionshipRoundEntry).where(
                ChampionshipRoundEntry.round_id == round_row.id,
            )).all()
            finished_count = sum(1 for row in entries if row.finished_at_ms > 0)
            if finished_count >= int(round_row.qualifiers_needed):
                _close_round(db, championship, round_row, now)
            elif now >= int(round_row.deadline_at):
                _refund_all(db, championship,
                            "انتهت مهلة الجولة قبل اكتمال عدد المتأهلين؛ تمت إعادة رسوم الاشتراك.", now)

        if championship.status == "intermission":
            previous = db.scalar(select(ChampionshipRound).where(
                ChampionshipRound.championship_id == championship.id,
                ChampionshipRound.round_number == championship.current_round,
            ))
            if previous and now >= int(previous.next_round_at):
                ids = json.loads(previous.qualified_ids_json or "[]")
                prior_entries = db.scalars(select(ChampionshipRoundEntry).where(
                    ChampionshipRoundEntry.round_id == previous.id,
                    ChampionshipRoundEntry.account_id.in_(ids or [-1]),
                )).all()
                by_id = {int(row.account_id): int(row.vehicle_id) for row in prior_entries}
                pairs = [(int(account_id), by_id[int(account_id)]) for account_id in ids if int(account_id) in by_id]
                _create_round(db, championship, int(championship.current_round) + 1, pairs, now)

    def _payload(db: Session, championship: Championship, account_id: int | None = None) -> dict:
        entries = db.scalars(select(ChampionshipEntry).where(
            ChampionshipEntry.championship_id == championship.id,
        ).order_by(ChampionshipEntry.id.asc())).all()
        round_row = db.scalar(select(ChampionshipRound).where(
            ChampionshipRound.championship_id == championship.id,
            ChampionshipRound.round_number == championship.current_round,
        )) if championship.current_round else None
        mine = next((row for row in entries if account_id and row.account_id == account_id), None)
        round_entries = db.scalars(select(ChampionshipRoundEntry).where(
            ChampionshipRoundEntry.round_id == round_row.id,
        )).all() if round_row else []
        my_round = next((row for row in round_entries if account_id and row.account_id == account_id), None)
        leaderboard = sorted(
            (row for row in round_entries if row.finished_at_ms > 0),
            key=lambda row: (row.finished_at_ms, row.id),
        )
        return {
            "id": championship.id,
            "server_id": championship.server_id,
            "schedule_key": championship.schedule_key,
            "scheduled_start_at": championship.scheduled_start_at,
            "registration_open_at": championship.registration_open_at,
            "registration_open": (
                championship.status == "registration"
                and _epoch() >= championship.registration_open_at
                and _epoch() < championship.scheduled_start_at
            ),
            "status": championship.status,
            "capacity": championship.capacity,
            "registered_players": sum(1 for row in entries if row.status == "registered"),
            "entry_fee": championship.entry_fee,
            "current_round": championship.current_round,
            "round_name": _round_rule(championship.current_round)["name"] if championship.current_round else None,
            "round_deadline_at": round_row.deadline_at if round_row else None,
            "round_entrants": round_row.entrants_count if round_row else 0,
            "qualified_required": round_row.qualifiers_needed if round_row else 0,
            "finished_players": len(leaderboard),
            "my_entry": ({
                "status": mine.status, "vehicle_id": mine.vehicle_id,
                "paid_cash": mine.paid_cash,
            } if mine else None),
            "my_round_entry": ({
                "status": my_round.status,
                "next_checkpoint": my_round.next_checkpoint,
                "checkpoint_count": len(CHAMPIONSHIP_CHECKPOINTS),
                "finished": my_round.finished_at_ms > 0,
                "started_at_ms": my_round.started_at_ms,
            } if my_round else None),
            "leaderboard": [{
                "place": index + 1,
                "account_id": row.account_id,
                "finished_at_ms": row.finished_at_ms,
                "elapsed_ms": max(0, row.finished_at_ms - row.started_at_ms),
            } for index, row in enumerate(leaderboard)],
            "result": json.loads(championship.result_json or "{}"),
            "checkpoint_count": len(CHAMPIONSHIP_CHECKPOINTS),
            "round_break_seconds": ROUND_BREAK_SECONDS,
            "round_rules": list(ROUND_RULES),
            "clock_label": "توقيت اللعبة",
        }

    @app.get("/v57/championship/current")
    def v57_championship_current(account=Depends(current_account), db: Session = Depends(write_db_dep)):
        championship = _championship_for_server(db, account.server_id)
        _advance(db, championship, _epoch())
        db.commit()
        return _payload(db, championship, account.id)

    @app.post("/v57/championships/{championship_id}/join")
    def v57_championship_join(championship_id: int, data: JoinInput,
                              account=Depends(current_account), db: Session = Depends(write_db_dep)):
        championship = db.scalar(select(Championship).where(
            Championship.id == championship_id,
            Championship.server_id == account.server_id,
        ).with_for_update())
        if not championship:
            raise HTTPException(404, "البطولة غير موجودة على هذا الخادم")
        _advance(db, championship, _epoch())
        # Persist schedule start/cancellation transitions even though this
        # request must be rejected once registration has closed.
        db.commit()
        if championship.status != "registration":
            raise HTTPException(409, "التسجيل في البطولة مغلق")
        now = _epoch()
        if now < championship.registration_open_at or now >= championship.scheduled_start_at:
            raise HTTPException(409, "يفتح التسجيل قبل الانطلاق بـ15 دقيقة ويغلق عند 20:00 بتوقيت اللعبة")
        existing = db.scalar(select(ChampionshipEntry).where(
            ChampionshipEntry.championship_id == championship.id,
            ChampionshipEntry.account_id == account.id,
        ))
        if existing:
            if existing.status == "registered":
                db.commit()
                return {"joined": True, "entry_id": existing.id,
                        "already_registered": True, "status": existing.status}
            raise HTTPException(409, "سبق أن شاركت في هذا الحدث أو انسحبت منه؛ لا يمكن إنشاء تسجيل ثانٍ للحساب نفسه")
        registered = db.scalars(select(ChampionshipEntry.id).where(
            ChampionshipEntry.championship_id == championship.id,
            ChampionshipEntry.status == "registered",
        )).all()
        if len(registered) >= int(championship.capacity):
            raise HTTPException(409, "اكتمل العدد الأقصى للمشاركين")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if profile is None:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        if int(profile.cash) < int(championship.entry_fee):
            raise HTTPException(409, "رصيدك النقدي لا يكفي رسوم البطولة")
        vehicle = db.scalar(select(OwnedVehicle).where(
            OwnedVehicle.id == data.vehicle_id,
            OwnedVehicle.owner_account_id == account.id,
        ).with_for_update())
        extras = (vehicle.extras_json or "") if vehicle else ""
        catalog_item = vehicle_catalog.get(vehicle.model_id, {}) if vehicle else {}
        vehicle_class = ""
        if isinstance(catalog_item, dict):
            vehicle_class = str(catalog_item.get("class", catalog_item.get("category", catalog_item.get("type", "")))).lower()
        vehicle_identity = f"{getattr(vehicle, 'model_id', '')} {vehicle_class}".lower()
        is_motorcycle = any(token in vehicle_identity for token in ("motorcycle", "motorbike", "scooter", "sport_bike"))
        if (not vehicle or is_motorcycle or vehicle.stored or int(vehicle.health) <= 0
                or not vehicle.lease_token or int(vehicle.lease_until) <= now
                or vehicle.model_id in {"city_bus", "cargo_truck"}
                or '"job_fleet"' in extras or '"driving_school"' in extras):
            raise HTTPException(409, "أخرج مركبتك المدنية السليمة من المرآب قبل التسجيل؛ مركبات الوظائف والتدريب غير مقبولة")
        license_row = db.execute(text("""SELECT id FROM v28_license_applications
            WHERE account_id=:account AND license_type IN ('car','driving_license')
              AND status IN ('active','issued','approved')
              AND (expires_at=0 OR expires_at>:now)
            ORDER BY id DESC LIMIT 1"""),
            {"account": account.id, "now": now}).first()
        if not license_row:
            raise HTTPException(403, "تحتاج إلى رخصة سيارة سارية للمشاركة في البطولة")
        profile.cash = int(profile.cash) - int(championship.entry_fee)
        reference = f"v57:championship:{championship.id}:entry:{account.id}"
        db.add(WalletTransaction(
            account_id=account.id, amount=-int(championship.entry_fee),
            kind="championship_entry_fee", reason=reference,
        ))
        entry = ChampionshipEntry(
            championship_id=championship.id, account_id=account.id,
            server_id=account.server_id, display_name=str(getattr(profile, "display_name", account.email))[:24],
            vehicle_id=vehicle.id, status="registered",
            paid_cash=int(championship.entry_fee), created_at=now,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return {"joined": True, "entry_id": entry.id,
                "registered_players": len(registered) + 1,
                "capacity": championship.capacity, "paid_cash": championship.entry_fee}

    @app.post("/v57/championships/{championship_id}/leave")
    def v57_championship_leave(championship_id: int, account=Depends(current_account),
                               db: Session = Depends(write_db_dep)):
        championship = db.scalar(select(Championship).where(
            Championship.id == championship_id,
            Championship.server_id == account.server_id,
        ).with_for_update())
        if not championship:
            raise HTTPException(404, "البطولة غير موجودة على هذا الخادم")
        now = _epoch()
        _advance(db, championship, now)
        db.commit()
        if championship.status != "registration" or now >= int(championship.scheduled_start_at):
            raise HTTPException(409, "انتهت فترة الانسحاب من البطولة")
        entry = db.scalar(select(ChampionshipEntry).where(
            ChampionshipEntry.championship_id == championship.id,
            ChampionshipEntry.account_id == account.id,
        ).with_for_update())
        if not entry:
            raise HTTPException(404, "لا يوجد تسجيل باسمك في هذه البطولة")
        if entry.status == "refunded":
            db.commit()
            return {"left": True, "already_refunded": True, "refund": int(entry.paid_cash)}
        if entry.status != "registered":
            raise HTTPException(409, "لا يمكن الانسحاب بعد بدء الجولات أو التأهل")
        existing_refund = db.scalar(select(ChampionshipRefund.id).where(
            ChampionshipRefund.entry_id == entry.id,
        ))
        if existing_refund:
            entry.status = "refunded"
            db.commit()
            return {"left": True, "already_refunded": True, "refund": int(entry.paid_cash)}
        profile = db.scalar(select(Profile).where(
            Profile.account_id == account.id,
        ).with_for_update())
        if profile is None:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        profile.cash = int(profile.cash) + int(entry.paid_cash)
        reference = f"v57:championship:{championship.id}:entry:{entry.id}:refund"
        db.add(ChampionshipRefund(
            entry_id=entry.id, account_id=account.id,
            amount=entry.paid_cash, reference=reference, created_at=now,
        ))
        db.add(WalletTransaction(
            account_id=account.id, amount=entry.paid_cash,
            kind="championship_refund", reason=reference,
        ))
        entry.status = "refunded"
        db.commit()
        return {"left": True, "already_refunded": False, "refund": int(entry.paid_cash)}

    @app.post("/v57/championships/{championship_id}/checkpoint")
    def v57_championship_checkpoint(championship_id: int, data: CheckpointInput,
                                    account=Depends(current_account), db: Session = Depends(write_db_dep)):
        championship = db.scalar(select(Championship).where(
            Championship.id == championship_id,
            Championship.server_id == account.server_id,
        ).with_for_update())
        if not championship:
            raise HTTPException(404, "البطولة غير موجودة على هذا الخادم")
        now = _epoch()
        _advance(db, championship, now)
        # Round transitions and deadline refunds must survive a stale or
        # out-of-range checkpoint request.
        db.commit()
        if championship.status != "running":
            raise HTTPException(409, "لا توجد جولة نشطة الآن")
        round_row = db.scalar(select(ChampionshipRound).where(
            ChampionshipRound.championship_id == championship.id,
            ChampionshipRound.round_number == championship.current_round,
        ).with_for_update())
        round_entry = db.scalar(select(ChampionshipRoundEntry).where(
            ChampionshipRoundEntry.round_id == round_row.id,
            ChampionshipRoundEntry.account_id == account.id,
        ).with_for_update())
        if not round_entry or round_entry.status != "racing":
            raise HTTPException(403, "لست مشاركًا نشطًا في هذه الجولة")
        expected = int(round_entry.next_checkpoint)
        if expected > 0 and data.checkpoint_key == CHAMPIONSHIP_CHECKPOINTS[expected - 1]["key"]:
            db.commit()
            return {"accepted": True, "idempotent": True, "next_checkpoint": expected,
                    "finished": int(round_entry.finished_at_ms) > 0}
        if expected >= len(CHAMPIONSHIP_CHECKPOINTS) or data.checkpoint_key != CHAMPIONSHIP_CHECKPOINTS[expected]["key"]:
            raise HTTPException(409, "اجتز نقاط مسار البطولة بالترتيب")
        vehicle = db.scalar(select(OwnedVehicle).where(
            OwnedVehicle.id == round_entry.vehicle_id,
            OwnedVehicle.owner_account_id == account.id,
        ).with_for_update())
        if (not vehicle or vehicle.stored or int(vehicle.health) <= 0
                or not vehicle.lease_token or int(vehicle.lease_until) <= now
                or '"job_fleet"' in (vehicle.extras_json or "")
                or '"driving_school"' in (vehicle.extras_json or "")):
            raise HTTPException(409, "انتهت عهدة قيادة مركبة السباق؛ أعد إخراج سيارتك")
        # _v22_current_world_position returns None for absent or stale
        # authenticated world poses; it does not expose a client-controlled age.
        position = server_position(account.id)
        if not position:
            raise HTTPException(409, "موقعك المباشر غير متاح أو قديم؛ اتصل بعالم المدينة وأعد المحاولة")
        point = CHAMPIONSHIP_CHECKPOINTS[expected]
        distance = math.hypot(float(position["x"]) - point["x"], float(position["z"]) - point["z"])
        if distance > float(point["radius"]):
            raise HTTPException(409, detail={
                "message": "لم تصل إلى نقطة المسار بعد.",
                "distance_m": round(distance, 1),
                "radius_m": point["radius"],
            })
        now_ms = _epoch_ms()
        if expected == 0 and now_ms - int(round_entry.started_at_ms) < 3000:
            raise HTTPException(429, "انتظر إشارة الانطلاق قبل اجتياز خط البداية")
        if round_entry.last_checkpoint_at and now - int(round_entry.last_checkpoint_at) < 2:
            raise HTTPException(429, "اجتز نقطة المسار بسرعة غير طبيعية")
        round_entry.last_checkpoint_at = now
        round_entry.next_checkpoint += 1
        finished = False
        if round_entry.next_checkpoint == len(CHAMPIONSHIP_CHECKPOINTS):
            elapsed_ms = now_ms - int(round_entry.started_at_ms)
            if elapsed_ms < 15_000:
                round_entry.next_checkpoint -= 1
                round_entry.last_checkpoint_at = 0
                raise HTTPException(409, "زمن اللفة أقل من الحد الأدنى المقبول؛ أعد اجتياز نقطة النهاية")
            round_entry.finished_at_ms = now_ms
            round_entry.status = "finished"
            finished = True
        _advance(db, championship, now)
        db.commit()
        return {
            "accepted": True, "idempotent": False,
            "next_checkpoint": round_entry.next_checkpoint,
            "checkpoint_count": len(CHAMPIONSHIP_CHECKPOINTS),
            "finished": finished,
            "round_status": championship.status,
            "current_round": championship.current_round,
            "distance_m": round(distance, 1),
        }

    @app.get("/v57/championships/{championship_id}/leaderboard")
    def v57_championship_leaderboard(championship_id: int, account=Depends(current_account),
                                     db: Session = Depends(write_db_dep)):
        championship = db.scalar(select(Championship).where(
            Championship.id == championship_id,
            Championship.server_id == account.server_id,
        ).with_for_update())
        if not championship:
            raise HTTPException(404, "البطولة غير موجودة")
        _advance(db, championship, _epoch())
        db.commit()
        payload = _payload(db, championship, account.id)
        return {
            "championship_id": championship.id,
            "status": championship.status,
            "current_round": championship.current_round,
            "leaderboard": payload["leaderboard"],
            "finished_players": payload["finished_players"],
            "qualified_required": payload["qualified_required"],
        }

    @app.post("/v57/admin/championships/{championship_id}/verify")
    def v57_admin_verify(championship_id: int, data: VerifyInput,
                         actor=Depends(admin_account), db: Session = Depends(write_db_dep)):
        championship = db.scalar(select(Championship).where(
            Championship.id == championship_id,
        ).with_for_update())
        if not championship:
            raise HTTPException(404, "البطولة غير موجودة")
        if championship.status == "completed":
            prizes = db.scalars(select(ChampionshipPrize).where(
                ChampionshipPrize.championship_id == championship.id,
            ).order_by(ChampionshipPrize.place.asc())).all()
            db.commit()
            return {"success": True, "already_verified": True, "prizes": [
                {"account_id": row.account_id, "place": row.place, "cash": row.cash, "gold": row.gold}
                for row in prizes
            ]}
        if championship.status != "awaiting_verification" or championship.current_round != 6:
            raise HTTPException(409, "لا يمكن اعتماد جوائز البطولة قبل اكتمال النهائي")
        final_round = db.scalar(select(ChampionshipRound).where(
            ChampionshipRound.championship_id == championship.id,
            ChampionshipRound.round_number == 6,
        ).with_for_update())
        finalists = db.scalars(select(ChampionshipRoundEntry).where(
            ChampionshipRoundEntry.round_id == final_round.id,
        ).order_by(ChampionshipRoundEntry.id.asc())).all()
        finishers = sorted(
            (row for row in finalists if row.finished_at_ms > 0),
            key=lambda row: (row.finished_at_ms, row.id),
        )
        podium_order = [int(row.account_id) for row in finishers[:3]]
        if len(finalists) != 10 or len(podium_order) != 3:
            raise HTTPException(409, "سجل النهائي غير مكتمل؛ لا يمكن صرف الجوائز")
        result_rows = final_prizes([int(row.account_id) for row in finalists], podium_order)
        result_by_account = {int(row["account_id"]): row for row in result_rows}
        podium_places = {account_id: place for place, account_id in enumerate(podium_order, start=1)}
        finalist_order = [int(row.account_id) for row in finalists]
        remaining_finalists = [account_id for account_id in finalist_order if account_id not in podium_places]
        all_places = dict(podium_places)
        all_places.update({account_id: place for place, account_id in enumerate(remaining_finalists, start=4)})
        for account_id in finalist_order:
            prize = result_by_account[account_id]
            place = all_places[account_id]
            profile = db.scalar(select(Profile).where(
                Profile.account_id == account_id,
            ).with_for_update())
            if profile is None:
                raise HTTPException(404, "ملف أحد المتأهلين غير موجود")
            profile.cash = int(profile.cash) + int(prize["cash"])
            championship_entry = db.scalar(select(ChampionshipEntry).where(
                ChampionshipEntry.championship_id == championship.id,
                ChampionshipEntry.account_id == account_id,
            ).with_for_update())
            if championship_entry:
                championship_entry.status = "champion" if place == 1 else "podium" if place <= 3 else "finalist"
            db.add(WalletTransaction(
                account_id=account_id, amount=int(prize["cash"]),
                kind="championship_prize",
                reason=f"v57:championship:{championship.id}:place:{place}",
            ))
            gold_amount = int(prize["gold"])
            if gold_amount:
                from app.v57_economy_and_race_prizes import GoldWallet, EconomyLedger
                wallet = db.scalar(select(GoldWallet).where(
                    GoldWallet.account_id == account_id,
                ).with_for_update())
                if wallet is None:
                    wallet = GoldWallet(account_id=account_id, gold=0)
                    db.add(wallet)
                    db.flush()
                wallet.gold = int(wallet.gold) + gold_amount
                gold_reference = f"v57:championship:{championship.id}:account:{account_id}:gold"
                db.add(EconomyLedger(
                    account_id=account_id,
                    currency="GOLD",
                    amount=gold_amount,
                    reason=f"v57_championship_place_{place}",
                    reference=gold_reference,
                    created_at=_epoch(),
                ))
                db.add(ChampionshipGoldLedger(
                    championship_id=championship.id,
                    account_id=account_id,
                    amount=gold_amount,
                    reference=gold_reference,
                    created_at=_epoch(),
                ))
            db.add(ChampionshipPrize(
                championship_id=championship.id, account_id=account_id,
                place=place, cash=int(prize["cash"]), gold=gold_amount,
                created_at=_epoch(),
            ))
        championship.status = "completed"
        championship.settled_at = _epoch()
        championship.verification_reason = data.reason.strip()
        championship.result_json = json.dumps({
            "verified_by": int(actor.id),
            "verification_reason": data.reason.strip(),
            "podium_order": podium_order,
            "prize_count": len(finalist_order),
        }, ensure_ascii=False)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "تعارض تسوية الجوائز؛ لم يتم اعتماد دفعة مكررة")
        prizes = db.scalars(select(ChampionshipPrize).where(
            ChampionshipPrize.championship_id == championship.id,
        ).order_by(ChampionshipPrize.place.asc())).all()
        return {"success": True, "already_verified": False, "championship_id": championship.id,
                "prizes": [{"account_id": row.account_id, "place": row.place,
                            "cash": row.cash, "gold": row.gold} for row in prizes],
                "notice": "تم اعتماد الترتيب المسجل من الخادم وصرف الجوائز بعد المراجعة."}
