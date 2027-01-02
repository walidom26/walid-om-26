"""V52 server-recorded street racing championships and premium Gold wallet."""
from __future__ import annotations

import json
import math
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, inspect as sa_inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from .vehicle_rules import vehicle_class

try:
    WEEKLY_RACE_TIMEZONE = ZoneInfo("Africa/Algiers")
except ZoneInfoNotFoundError:
    WEEKLY_RACE_TIMEZONE = timezone(timedelta(hours=1), name="Africa/Algiers")
WEEKLY_RACE_HOUR = 20
WEEKLY_RACE_WEEKDAYS = (1, 4)  # Tuesday and Friday, Africa/Algiers
WEEKLY_RACE_ENTRY_FEE = 30_000


def next_weekly_race_start(now_utc: datetime | None = None) -> datetime:
    """Return the next Tuesday/Friday 20:00 slot in Algeria local time."""
    current = (now_utc or datetime.now(timezone.utc)).astimezone(WEEKLY_RACE_TIMEZONE)
    candidates = []
    for weekday in WEEKLY_RACE_WEEKDAYS:
        days = (weekday - current.weekday()) % 7
        candidate = current.replace(hour=WEEKLY_RACE_HOUR, minute=0, second=0, microsecond=0) + timedelta(days=days)
        if current > candidate:
            candidate += timedelta(days=7)
        candidates.append(candidate)
    return min(candidates).astimezone(timezone.utc)


def register_v52(app, context: dict[str, Any]) -> None:
    Base = context["Base"]
    engine = context["engine"]
    Account = context["Account"]
    Profile = context["Profile"]
    WalletTransaction = context["WalletTransaction"]
    OwnedVehicle = context["OwnedVehicle"]
    PlayerState = context["PlayerState"]
    vehicle_catalog = context["vehicle_catalog"]
    current_account = context["current_account"]
    admin_account = context["admin_account"]
    db_dep = context["db_dep"]

    def race_write_db_dep():
        """Serialize race/economy writes on SQLite; retain row locks on PostgreSQL."""
        db_generator = db_dep()
        db = next(db_generator)
        try:
            if db.get_bind().dialect.name == "sqlite":
                # Prevent two concurrent joins from both observing a free final slot.
                db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            yield db
        finally:
            try:
                next(db_generator)
            except StopIteration:
                pass

    class V52GoldWallet(Base):
        __tablename__ = "v52_gold_wallets"
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
        balance: Mapped[int] = mapped_column(Integer, default=0)

    class V52GoldLedger(Base):
        __tablename__ = "v52_gold_ledger"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        reference: Mapped[str] = mapped_column(String(64), unique=True, index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        delta: Mapped[int] = mapped_column(Integer)
        before_balance: Mapped[int] = mapped_column(Integer)
        after_balance: Mapped[int] = mapped_column(Integer)
        kind: Mapped[str] = mapped_column(String(32))
        memo: Mapped[str] = mapped_column(String(180))
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class V52Race(Base):
        __tablename__ = "v52_races"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        title: Mapped[str] = mapped_column(String(80))
        status: Mapped[str] = mapped_column(String(16), default="open", index=True)
        checkpoint_keys_json: Mapped[str] = mapped_column(Text)
        max_players: Mapped[int] = mapped_column(Integer, default=100)
        entry_fee: Mapped[int] = mapped_column(Integer, default=WEEKLY_RACE_ENTRY_FEE, nullable=False)
        created_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
        started_at: Mapped[int] = mapped_column(Integer, default=0)
        settled_at: Mapped[int] = mapped_column(Integer, default=0)

    class V52RaceEntry(Base):
        __tablename__ = "v52_race_entries"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        race_id: Mapped[int] = mapped_column(ForeignKey("v52_races.id"), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        display_name: Mapped[str] = mapped_column(String(24))
        vehicle_id: Mapped[int] = mapped_column(ForeignKey("owned_vehicles.id"))
        status: Mapped[str] = mapped_column(String(16), default="registered")
        next_checkpoint: Mapped[int] = mapped_column(Integer, default=0)
        started_at: Mapped[int] = mapped_column(Integer, default=0)
        finished_at: Mapped[int] = mapped_column(Integer, default=0)
        last_checkpoint_at: Mapped[int] = mapped_column(Integer, default=0)
        __table_args__ = (UniqueConstraint("race_id", "account_id", name="uq_v52_race_account"),)

    class V52RacePrize(Base):
        __tablename__ = "v52_race_prizes"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        race_id: Mapped[int] = mapped_column(ForeignKey("v52_races.id"), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        place: Mapped[int] = mapped_column(Integer)
        cash: Mapped[int] = mapped_column(Integer)
        gold: Mapped[int] = mapped_column(Integer)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
        __table_args__ = (UniqueConstraint("race_id", "account_id", name="uq_v52_race_prize"),)



    class V52WeeklyRaceSchedule(Base):
        __tablename__ = "v52_weekly_race_schedule"
        week_key: Mapped[str] = mapped_column(String(12), primary_key=True)
        race_id: Mapped[int] = mapped_column(ForeignKey("v52_races.id"), unique=True, index=True)
        scheduled_start_at: Mapped[int] = mapped_column(Integer, index=True)
        status: Mapped[str] = mapped_column(String(16), default="scheduled", index=True)
        created_at: Mapped[int] = mapped_column(Integer, default=0)

    Base.metadata.create_all(bind=engine)
    # Base.metadata.create_all does not add columns to existing production tables.
    # Apply this additive migration for existing SQLite/PostgreSQL installations.
    race_columns = {column["name"] for column in sa_inspect(engine).get_columns("v52_races")}
    if "entry_fee" not in race_columns:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE v52_races ADD COLUMN entry_fee INTEGER NOT NULL DEFAULT 30000"
            )

    class CheckpointDefinition(BaseModel):
        key: str = Field(min_length=1, max_length=64)
        x: float = Field(ge=-10000, le=10000)
        y: float = Field(ge=-1000, le=10000)
        z: float = Field(ge=-10000, le=10000)
        radius: float = Field(default=12.0, ge=3.0, le=40.0)

    class RaceCreateIn(BaseModel):
        title: str = Field(min_length=3, max_length=80)
        checkpoints: list[CheckpointDefinition] = Field(min_length=2, max_length=50)
        max_players: int = Field(default=100, ge=2, le=100)
        entry_fee: int = Field(default=WEEKLY_RACE_ENTRY_FEE, ge=0, le=1_000_000)

    class RaceJoinIn(BaseModel):
        vehicle_id: int = Field(gt=0)

    class CheckpointIn(BaseModel):
        checkpoint_key: str = Field(min_length=1, max_length=64)

    def _gold_wallet(db: Session, account_id: int):
        wallet = db.scalar(select(V52GoldWallet).where(V52GoldWallet.account_id == account_id).with_for_update())
        if wallet is None:
            wallet = V52GoldWallet(account_id=account_id, balance=0)
            db.add(wallet)
            db.flush()
        return wallet



    def _ensure_weekly_race(db: Session, creator_id: int):
        now = int(datetime.now(timezone.utc).timestamp())
        pending = db.scalars(select(V52WeeklyRaceSchedule).where(
            V52WeeklyRaceSchedule.status.in_(["scheduled", "running"]),
            V52WeeklyRaceSchedule.scheduled_start_at <= now,
        ).order_by(V52WeeklyRaceSchedule.scheduled_start_at.asc()).limit(4)).all()
        for previous in pending:
            _advance_weekly_race(db, previous)
        scheduled_utc = next_weekly_race_start()
        scheduled_local = scheduled_utc.astimezone(WEEKLY_RACE_TIMEZONE)
        # A date key allows two independent championships in the same ISO week.
        week_key = scheduled_local.strftime("%Y%m%d")
        existing = db.get(V52WeeklyRaceSchedule, week_key)
        if existing:
            return existing
        # Reuse a still-future schedule created by the previous ISO-week scheme.
        # This prevents a deployment from leaving an old Friday event beside the
        # newly-created Tuesday/Friday calendar entry.
        local_day_start = scheduled_local.replace(hour=0, minute=0, second=0, microsecond=0)
        local_day_end = local_day_start + timedelta(days=1)
        existing_legacy = db.scalar(select(V52WeeklyRaceSchedule).where(
            V52WeeklyRaceSchedule.scheduled_start_at >= int(local_day_start.timestamp()),
            V52WeeklyRaceSchedule.scheduled_start_at < int(local_day_end.timestamp()),
            V52WeeklyRaceSchedule.status.in_(["scheduled", "running"]),
        ).order_by(V52WeeklyRaceSchedule.scheduled_start_at.asc()).limit(1))
        if existing_legacy:
            existing_legacy.week_key = week_key
            db.commit()
            db.refresh(existing_legacy)
            return existing_legacy
        weekday_name = "الثلاثاء" if scheduled_local.weekday() == 1 else "الجمعة"
        points = [
            {"key": "start", "x": 0.0, "y": 0.0, "z": -48.0, "radius": 14.0},
            {"key": "north_bend", "x": 48.0, "y": 0.0, "z": -48.0, "radius": 14.0},
            {"key": "east_turn", "x": 72.0, "y": 0.0, "z": 0.0, "radius": 14.0},
            {"key": "south_curve", "x": 48.0, "y": 0.0, "z": 48.0, "radius": 14.0},
            {"key": "finish", "x": 0.0, "y": 0.0, "z": 72.0, "radius": 14.0},
        ]
        race = V52Race(title=f"سباق {weekday_name} الأسبوعي", status="open", checkpoint_keys_json=json.dumps(points, ensure_ascii=False), max_players=100, entry_fee=WEEKLY_RACE_ENTRY_FEE, created_by=creator_id)
        db.add(race)
        db.flush()
        schedule = V52WeeklyRaceSchedule(week_key=week_key, race_id=race.id, scheduled_start_at=int(scheduled_utc.timestamp()), status="scheduled", created_at=now)
        db.add(schedule)
        try:
            db.commit()
            db.refresh(schedule)
            return schedule
        except IntegrityError:
            db.rollback()
            winner = db.get(V52WeeklyRaceSchedule, week_key)
            if winner is None:
                raise
            return winner

    def _settle_race(db: Session, race_id: int):
        race = db.scalar(select(V52Race).where(V52Race.id == race_id).with_for_update())
        if not race or race.status != "running":
            return None
        entries = db.scalars(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id).with_for_update()).all()
        unfinished = [entry for entry in entries if entry.status != "finished"]
        now = int(datetime.now(timezone.utc).timestamp())
        if unfinished and now - race.started_at < 900:
            return None
        for entry in unfinished:
            entry.status = "dnf"
        rows = db.scalars(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id, V52RaceEntry.status == "finished").order_by(V52RaceEntry.finished_at.asc(), V52RaceEntry.id.asc()).limit(10).with_for_update()).all()
        rewards = [(1, 800_000, 30), (2, 500_000, 20), (3, 300_000, 10), (4, 180_000, 5), (5, 120_000, 0), (6, 90_000, 0), (7, 65_000, 0), (8, 45_000, 0), (9, 30_000, 0), (10, 20_000, 0)]
        results = []
        for row, (place, cash, gold) in zip(rows, rewards):
            existing = db.scalar(select(V52RacePrize.id).where(V52RacePrize.race_id == race_id, V52RacePrize.account_id == row.account_id))
            if existing:
                continue
            profile = db.scalar(select(Profile).where(Profile.account_id == row.account_id).with_for_update())
            if not profile:
                continue
            profile.cash = int(profile.cash) + cash
            db.add(WalletTransaction(account_id=row.account_id, amount=cash, kind="race_prize", reason=f"Race #{race_id} place {place}"))
            wallet = _gold_wallet(db, row.account_id)
            before = int(wallet.balance)
            wallet.balance = before + gold
            db.add(V52GoldLedger(reference="V52-GOLD-" + uuid.uuid4().hex, account_id=row.account_id, delta=gold, before_balance=before, after_balance=wallet.balance, kind="race_prize", memo=f"Race #{race_id} place {place}"))
            db.add(V52RacePrize(race_id=race_id, account_id=row.account_id, place=place, cash=cash, gold=gold))
            results.append({"place": place, "account_id": row.account_id, "cash": cash, "gold": gold})
        race.status = "finished"
        race.settled_at = now
        schedule = db.scalar(select(V52WeeklyRaceSchedule).where(V52WeeklyRaceSchedule.race_id == race_id))
        if schedule:
            schedule.status = "finished"
        db.commit()
        return {"race_id": race_id, "status": "finished", "prizes": results}

    def _advance_weekly_race(db: Session, schedule):
        schedule = db.scalar(select(V52WeeklyRaceSchedule).where(V52WeeklyRaceSchedule.week_key == schedule.week_key).with_for_update()) or schedule
        race = db.scalar(select(V52Race).where(V52Race.id == schedule.race_id).with_for_update())
        if race is None:
            schedule.status = "invalid"
            db.commit()
            return None
        now = int(datetime.now(timezone.utc).timestamp())
        if schedule.status == "scheduled" and now >= schedule.scheduled_start_at:
            entries = db.scalars(select(V52RaceEntry).where(V52RaceEntry.race_id == race.id)).all()
            if entries:
                race.status = "running"
                race.started_at = now
                schedule.status = "running"
                for entry in entries:
                    entry.status = "racing"
                    entry.next_checkpoint = 0
                    entry.started_at = now
                    entry.finished_at = 0
                    entry.last_checkpoint_at = 0
            else:
                race.status = "cancelled"
                schedule.status = "missed"
            db.commit()
        elif schedule.status == "running" and race.status == "running" and now - race.started_at >= 900:
            _settle_race(db, race.id)
        return race

    def _my_race_entry(db: Session, race_id: int, account_id):
        if account_id is None:
            return None
        entry = db.scalar(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id, V52RaceEntry.account_id == account_id))
        if not entry:
            return None
        return {"id": entry.id, "status": entry.status, "next_checkpoint": entry.next_checkpoint, "vehicle_id": entry.vehicle_id}

    def _race_payload(db: Session, race, account_id=None):
        entries = db.scalars(select(V52RaceEntry).where(V52RaceEntry.race_id == race.id)).all()
        return {
            "id": race.id,
            "title": race.title,
            "status": race.status,
            "max_players": race.max_players,
            "entry_fee": int(race.entry_fee),
            "checkpoint_count": len(json.loads(race.checkpoint_keys_json)),
            "checkpoints": json.loads(race.checkpoint_keys_json),
            "my_entry": _my_race_entry(db, race.id, account_id),
            "registered_players": len(entries),
            "finished_players": sum(1 for e in entries if e.status == "finished"),
        }

    @app.get("/v52/wallet/gold")
    def v52_gold_balance(account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        wallet = _gold_wallet(db, account.id)
        db.commit()
        return {"currency": "GOLD", "balance": wallet.balance}

    @app.get("/v52/wallet/gold/ledger")
    def v52_gold_ledger(limit: int = 100, account=Depends(current_account), db: Session = Depends(db_dep)):
        rows = db.scalars(select(V52GoldLedger).where(V52GoldLedger.account_id == account.id).order_by(V52GoldLedger.id.desc()).limit(max(1, min(limit, 200)))).all()
        return [{"reference": r.reference, "delta": r.delta, "before": r.before_balance, "after": r.after_balance, "kind": r.kind, "memo": r.memo, "created_at": r.created_at.isoformat()} for r in rows]

    @app.post("/v52/races")
    def v52_create_race(data: RaceCreateIn, account=Depends(admin_account), db: Session = Depends(race_write_db_dep)):
        checkpoints = [item.model_dump() for item in data.checkpoints]
        keys = [item["key"].strip() for item in checkpoints]
        if any(not k or len(k) > 64 for k in keys) or len(set(keys)) != len(keys):
            raise HTTPException(400, "نقاط المسار غير صالحة أو مكررة")
        race = V52Race(title=data.title.strip(), checkpoint_keys_json=json.dumps(checkpoints), max_players=data.max_players, entry_fee=data.entry_fee, created_by=account.id)
        db.add(race)
        db.commit()
        db.refresh(race)
        return _race_payload(db, race, account.id)

    @app.get("/v52/races/schedule")
    def v52_weekly_race_schedule(account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        schedule = _ensure_weekly_race(db, account.id)
        race = _advance_weekly_race(db, schedule)
        now = int(datetime.now(timezone.utc).timestamp())
        scheduled_local = datetime.fromtimestamp(schedule.scheduled_start_at, timezone.utc).astimezone(WEEKLY_RACE_TIMEZONE)
        return {"timezone": "Africa/Algiers", "weekday": "Tuesday" if scheduled_local.weekday() == 1 else "Friday", "local_start": "20:00", "week_key": schedule.week_key, "race_id": schedule.race_id, "status": schedule.status, "scheduled_start_at": schedule.scheduled_start_at, "seconds_until_start": max(0, schedule.scheduled_start_at - now), "race_status": race.status if race else "invalid", "max_players": 100, "entry_fee": WEEKLY_RACE_ENTRY_FEE}

    @app.get("/v52/races")
    def v52_list_races(account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        schedule = _ensure_weekly_race(db, account.id)
        _advance_weekly_race(db, schedule)
        rows = db.scalars(select(V52Race).order_by(V52Race.id.desc()).limit(50)).all()
        return [_race_payload(db, race, account.id) for race in rows]

    @app.post("/v52/races/{race_id}/join")
    def v52_join_race(race_id: int, data: RaceJoinIn, account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        race = db.scalar(select(V52Race).where(V52Race.id == race_id).with_for_update())
        if not race or race.status != "open":
            raise HTTPException(404, "السباق غير متاح للتسجيل")
        schedule = db.scalar(select(V52WeeklyRaceSchedule).where(V52WeeklyRaceSchedule.race_id == race_id))
        if schedule and int(datetime.now(timezone.utc).timestamp()) >= schedule.scheduled_start_at:
            raise HTTPException(409, "انتهى التسجيل؛ يبدأ السباق الأسبوعي تلقائياً عند الساعة 20:00")
        existing = db.scalar(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id, V52RaceEntry.account_id == account.id))
        if existing:
            # Duplicate requests are idempotent: acknowledge the existing entry
            # and explicitly report that no second participation fee was charged.
            return {"joined": True, "already_joined": True, "entry_id": existing.id, "entry_fee_paid": 0}
        total = len(db.scalars(select(V52RaceEntry.id).where(V52RaceEntry.race_id == race_id)).all())
        if total >= race.max_players:
            raise HTTPException(409, "اكتمل العدد الأقصى للمتسابقين")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        entry_fee = max(0, int(race.entry_fee))
        if int(profile.cash) < entry_fee:
            raise HTTPException(409, f"تحتاج إلى {entry_fee:,}$ نقداً للتسجيل في السباق")
        now = int(datetime.now(timezone.utc).timestamp())
        vehicle = db.scalar(select(OwnedVehicle).where(OwnedVehicle.id == data.vehicle_id, OwnedVehicle.owner_account_id == account.id))
        if not vehicle or vehicle.stored or vehicle.health <= 0 or not vehicle.lease_token or vehicle.lease_until <= now:
            raise HTTPException(409, "يجب إخراج مركبة مدنية سليمة تملكها بعهدة قيادة نشطة قبل التسجيل")
        vehicle_spec = vehicle_catalog.get(str(vehicle.model_id), {})
        vehicle_category = vehicle_class(vehicle_spec)
        vehicle_extras = vehicle.extras_json or ""
        if (vehicle_category in {"bus", "truck"} or vehicle.model_id in {"city_bus", "cargo_truck"}
                or vehicle_spec.get("faction")
                or '"job_fleet"' in vehicle_extras or '"driving_school"' in vehicle_extras):
            raise HTTPException(403, "مركبات الوظائف والتدريب والفصائل غير مؤهلة لسباقات المواطنين")
        # Motorcycles have a separate licence class and are explicitly exempt
        # from the civilian car-driving licence requirement.
        if vehicle_category != "motorcycle":
            license_row = db.execute(text("""
                SELECT id FROM v28_license_applications
                WHERE account_id=:a AND server_id=:server AND license_type='car'
                  AND status='active' AND expires_at>:n
                ORDER BY id DESC LIMIT 1
            """), {"a": account.id, "server": account.server_id, "n": now}).first()
            if not license_row:
                raise HTTPException(403, "تحتاج إلى رخصة قيادة سيارة سارية للمشاركة بهذا النوع من المركبات")
        # Charge only after every eligibility check, in the same serialized
        # transaction as the unique race entry (duplicate retries above are free).
        profile.cash = int(profile.cash) - entry_fee
        db.add(WalletTransaction(account_id=account.id, amount=-entry_fee, kind="race_entry", reason=f"Race #{race_id} entry fee"))
        entry = V52RaceEntry(race_id=race_id, account_id=account.id, display_name=profile.display_name, vehicle_id=vehicle.id)
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return {"joined": True, "entry_id": entry.id, "registered_players": total + 1, "max_players": race.max_players, "entry_fee_paid": entry_fee, "cash_balance": int(profile.cash)}

    @app.post("/v52/races/{race_id}/start")
    def v52_start_race(race_id: int, account=Depends(admin_account), db: Session = Depends(race_write_db_dep)):
        race = db.scalar(select(V52Race).where(V52Race.id == race_id).with_for_update())
        if not race or race.status != "open":
            raise HTTPException(409, "لا يمكن بدء هذا السباق")
        if not db.scalar(select(V52RaceEntry.id).where(V52RaceEntry.race_id == race_id)):
            raise HTTPException(409, "لا يوجد متسابقون مسجلون")
        race.status = "running"
        race.started_at = int(datetime.now(timezone.utc).timestamp())
        entries = db.scalars(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id)).all()
        for entry in entries:
            entry.status = "registered"
            entry.next_checkpoint = 0
            entry.started_at = race.started_at
            entry.finished_at = 0
            entry.status = "racing"
            entry.last_checkpoint_at = 0
        db.commit()
        return _race_payload(db, race)

    @app.post("/v52/races/{race_id}/checkpoint")
    def v52_race_checkpoint(race_id: int, data: CheckpointIn, account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        race = db.get(V52Race, race_id)
        if not race or race.status != "running":
            raise HTTPException(409, "السباق غير نشط")
        entry = db.scalar(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id, V52RaceEntry.account_id == account.id).with_for_update())
        if not entry or entry.status not in ("registered", "racing"):
            raise HTTPException(403, "لست مسجلاً في هذا السباق")
        checkpoints = json.loads(race.checkpoint_keys_json)
        expected_index = entry.next_checkpoint
        if expected_index >= len(checkpoints) or data.checkpoint_key != checkpoints[expected_index]["key"]:
            raise HTTPException(409, "يجب اجتياز نقاط المسار بالترتيب")
        now = int(datetime.now(timezone.utc).timestamp())
        vehicle = db.get(OwnedVehicle, entry.vehicle_id)
        if not vehicle or vehicle.owner_account_id != account.id or vehicle.stored or vehicle.health <= 0 or not vehicle.lease_token or vehicle.lease_until <= now:
            raise HTTPException(409, "انتهت عهدة قيادة سيارة السباق؛ أعد إخراج السيارة")
        state = db.get(PlayerState, account.id)
        if not state or (now - int(state.updated_at.timestamp())) > 5:
            raise HTTPException(409, "يجب تحديث موقعك المباشر قبل تسجيل نقطة السباق")
        point = checkpoints[expected_index]
        distance = math.sqrt((state.x - point["x"]) ** 2 + (state.y - point["y"]) ** 2 + (state.z - point["z"]) ** 2)
        if distance > float(point.get("radius", 12.0)):
            raise HTTPException(409, "لم تصل إلى منطقة نقطة التفتيش بعد")
        if expected_index == 0 and now - race.started_at < 3:
            raise HTTPException(429, "انتظر اكتمال انطلاق السباق")
        if entry.last_checkpoint_at and now - entry.last_checkpoint_at < 2:
            raise HTTPException(429, "اجتز نقطة المسار بسرعة غير طبيعية")
        entry.last_checkpoint_at = now
        entry.next_checkpoint += 1
        if entry.next_checkpoint == len(checkpoints):
            entry.status = "finished"
            entry.finished_at = now
        db.commit()
        return {"accepted": True, "next_checkpoint": entry.next_checkpoint, "checkpoint_count": len(checkpoints), "finished": entry.status == "finished", "elapsed_seconds": max(0, now - entry.started_at), "distance_to_checkpoint": round(distance, 2)}

    @app.get("/v52/races/{race_id}/leaderboard")
    def v52_race_leaderboard(race_id: int, account=Depends(current_account), db: Session = Depends(db_dep)):
        race = db.get(V52Race, race_id)
        if not race:
            raise HTTPException(404, "السباق غير موجود")
        rows = db.scalars(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id, V52RaceEntry.status == "finished").order_by(V52RaceEntry.finished_at.asc(), V52RaceEntry.id.asc())).all()
        return [{"place": i + 1, "account_id": row.account_id, "display_name": row.display_name, "elapsed_seconds": row.finished_at - row.started_at} for i, row in enumerate(rows)]

    @app.post("/v52/races/{race_id}/settle")
    def v52_settle_race(race_id: int, account=Depends(admin_account), db: Session = Depends(race_write_db_dep)):
        result = _settle_race(db, race_id)
        if result is None:
            raise HTTPException(409, "السباق غير قابل للتسوية أو لم تنتهِ مهلة المشاركين")
        return result
