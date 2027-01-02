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
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    WEEKLY_RACE_TIMEZONE = ZoneInfo("Africa/Algiers")
except ZoneInfoNotFoundError:
    WEEKLY_RACE_TIMEZONE = timezone(timedelta(hours=1), name="Africa/Algiers")
WEEKLY_RACE_HOUR = 20
WEEKLY_RACE_WEEKDAY = 4


def next_weekly_race_start(now_utc: datetime | None = None) -> datetime:
    current = (now_utc or datetime.now(timezone.utc)).astimezone(WEEKLY_RACE_TIMEZONE)
    days = (WEEKLY_RACE_WEEKDAY - current.weekday()) % 7
    candidate = current.replace(hour=WEEKLY_RACE_HOUR, minute=0, second=0, microsecond=0) + timedelta(days=days)
    if current > candidate:
        candidate += timedelta(days=7)
    return candidate.astimezone(timezone.utc)


def register_v52(app, context: dict[str, Any]) -> None:
    Base = context["Base"]
    engine = context["engine"]
    Account = context["Account"]
    Profile = context["Profile"]
    WalletTransaction = context["WalletTransaction"]
    OwnedVehicle = context["OwnedVehicle"]
    PlayerState = context["PlayerState"]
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
        created_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
        server_id: Mapped[str] = mapped_column(String(40), default="main", index=True)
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
        week_key: Mapped[str] = mapped_column(String(64), primary_key=True)
        race_id: Mapped[int] = mapped_column(ForeignKey("v52_races.id"), unique=True, index=True)
        scheduled_start_at: Mapped[int] = mapped_column(Integer, index=True)
        status: Mapped[str] = mapped_column(String(16), default="scheduled", index=True)
        created_at: Mapped[int] = mapped_column(Integer, default=0)

    Base.metadata.create_all(bind=engine)
    # Upgrade existing V52 databases without dropping race history.
    from sqlalchemy import inspect
    if "server_id" not in {column["name"] for column in inspect(engine).get_columns("v52_races")}:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE v52_races ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main'"))
    with engine.begin() as connection:
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_v52_races_server_id ON v52_races(server_id)"))
        if engine.dialect.name == "postgresql":
            connection.execute(text("ALTER TABLE v52_weekly_race_schedule ALTER COLUMN week_key TYPE VARCHAR(64)"))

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



    def _ensure_weekly_race(db: Session, creator_id: int, server_id: str):
        now = int(datetime.now(timezone.utc).timestamp())
        pending = db.scalars(select(V52WeeklyRaceSchedule).where(
            V52WeeklyRaceSchedule.status.in_(["scheduled", "running"]),
            V52WeeklyRaceSchedule.scheduled_start_at <= now,
            V52WeeklyRaceSchedule.week_key.like(server_id + "|%"),
        ).order_by(V52WeeklyRaceSchedule.scheduled_start_at.asc()).limit(4)).all()
        for previous in pending:
            _advance_weekly_race(db, previous, server_id)
        scheduled_utc = next_weekly_race_start()
        week_key = server_id + "|" + scheduled_utc.astimezone(WEEKLY_RACE_TIMEZONE).strftime("%G-W%V")
        existing = db.get(V52WeeklyRaceSchedule, week_key)
        if existing:
            return existing
        points = [
            {"key": "start", "x": 0.0, "y": 0.0, "z": -48.0, "radius": 14.0},
            {"key": "north_bend", "x": 48.0, "y": 0.0, "z": -48.0, "radius": 14.0},
            {"key": "east_turn", "x": 72.0, "y": 0.0, "z": 0.0, "radius": 14.0},
            {"key": "south_curve", "x": 48.0, "y": 0.0, "z": 48.0, "radius": 14.0},
            {"key": "finish", "x": 0.0, "y": 0.0, "z": 72.0, "radius": 14.0},
        ]
        race = V52Race(title="سباق الجمعة الأسبوعي", status="open", checkpoint_keys_json=json.dumps(points, ensure_ascii=False), max_players=100, created_by=creator_id, server_id=server_id)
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

    def _settle_race(db: Session, race_id: int, server_id: str):
        race = db.scalar(select(V52Race).where(V52Race.id == race_id, V52Race.server_id == server_id).with_for_update())
        if not race or race.status != "running":
            return None
        entries = db.scalars(select(V52RaceEntry).join(Account, Account.id == V52RaceEntry.account_id).where(
            V52RaceEntry.race_id == race_id, Account.server_id == server_id
        ).with_for_update()).all()
        unfinished = [entry for entry in entries if entry.status != "finished"]
        now = int(datetime.now(timezone.utc).timestamp())
        if unfinished and now - race.started_at < 900:
            return None
        for entry in unfinished:
            entry.status = "dnf"
        rows = db.scalars(select(V52RaceEntry).join(Account, Account.id == V52RaceEntry.account_id).where(
            V52RaceEntry.race_id == race_id, V52RaceEntry.status == "finished",
            Account.server_id == server_id
        ).order_by(V52RaceEntry.finished_at.asc(), V52RaceEntry.id.asc()).limit(10).with_for_update()).all()
        rewards = [(1, 1_000_000, 15), (2, 700_000, 10), (3, 400_000, 5), (4, 200_000, 0), (5, 100_000, 0), (6, 50_000, 0), (7, 28_000, 0), (8, 14_000, 0), (9, 7_000, 0), (10, 5_000, 0)]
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

    def _advance_weekly_race(db: Session, schedule, server_id: str):
        schedule = db.scalar(select(V52WeeklyRaceSchedule).where(V52WeeklyRaceSchedule.week_key == schedule.week_key).with_for_update()) or schedule
        race = db.scalar(select(V52Race).where(
            V52Race.id == schedule.race_id, V52Race.server_id == server_id
        ).with_for_update())
        if race is None:
            schedule.status = "invalid"
            db.commit()
            return None
        now = int(datetime.now(timezone.utc).timestamp())
        if schedule.status == "scheduled" and now >= schedule.scheduled_start_at:
            entries = db.scalars(select(V52RaceEntry).join(Account, Account.id == V52RaceEntry.account_id).where(
                V52RaceEntry.race_id == race.id, Account.server_id == server_id
            )).all()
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
            _settle_race(db, race.id, server_id)
        return race

    def _my_race_entry(db: Session, race_id: int, account_id):
        if account_id is None:
            return None
        entry = db.scalar(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id, V52RaceEntry.account_id == account_id))
        if not entry:
            return None
        return {"id": entry.id, "status": entry.status, "next_checkpoint": entry.next_checkpoint, "vehicle_id": entry.vehicle_id}

    def _race_payload(db: Session, race, account_id=None, server_id="main"):
        entries = db.scalars(select(V52RaceEntry).join(Account, Account.id == V52RaceEntry.account_id).where(
            V52RaceEntry.race_id == race.id, Account.server_id == server_id
        )).all()
        return {
            "id": race.id,
            "title": race.title,
            "status": race.status,
            "max_players": race.max_players,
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
        race = V52Race(title=data.title.strip(), checkpoint_keys_json=json.dumps(checkpoints), max_players=data.max_players, created_by=account.id, server_id=account.server_id)
        db.add(race)
        db.commit()
        db.refresh(race)
        return _race_payload(db, race, account.id, account.server_id)

    @app.get("/v52/races/schedule")
    def v52_weekly_race_schedule(account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        schedule = _ensure_weekly_race(db, account.id, account.server_id)
        race = _advance_weekly_race(db, schedule, account.server_id)
        now = int(datetime.now(timezone.utc).timestamp())
        return {"timezone": "Africa/Algiers", "weekday": "Friday", "local_start": "20:00", "week_key": schedule.week_key.split("|", 1)[-1], "race_id": schedule.race_id, "status": schedule.status, "scheduled_start_at": schedule.scheduled_start_at, "seconds_until_start": max(0, schedule.scheduled_start_at - now), "race_status": race.status if race else "invalid", "max_players": 100}

    @app.get("/v52/races")
    def v52_list_races(account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        schedule = _ensure_weekly_race(db, account.id, account.server_id)
        _advance_weekly_race(db, schedule, account.server_id)
        rows = db.scalars(select(V52Race).where(V52Race.server_id == account.server_id).order_by(V52Race.id.desc()).limit(50)).all()
        return [_race_payload(db, race, account.id, account.server_id) for race in rows]

    @app.post("/v52/races/{race_id}/join")
    def v52_join_race(race_id: int, data: RaceJoinIn, account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        race = db.scalar(select(V52Race).where(V52Race.id == race_id, V52Race.server_id == account.server_id).with_for_update())
        if not race or race.status != "open":
            raise HTTPException(404, "السباق غير متاح للتسجيل")
        schedule = db.scalar(select(V52WeeklyRaceSchedule).where(V52WeeklyRaceSchedule.race_id == race_id))
        if schedule and int(datetime.now(timezone.utc).timestamp()) >= schedule.scheduled_start_at:
            raise HTTPException(409, "انتهى التسجيل؛ يبدأ السباق الأسبوعي تلقائياً عند الساعة 20:00")
        existing = db.scalar(select(V52RaceEntry).where(V52RaceEntry.race_id == race_id, V52RaceEntry.account_id == account.id))
        if existing:
            return {"joined": True, "entry_id": existing.id}
        total = len(db.scalars(select(V52RaceEntry.id).join(Account, Account.id == V52RaceEntry.account_id).where(
            V52RaceEntry.race_id == race_id, Account.server_id == account.server_id
        )).all())
        if total >= race.max_players:
            raise HTTPException(409, "اكتمل العدد الأقصى للمتسابقين")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if not profile:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        now = int(datetime.now(timezone.utc).timestamp())
        vehicle = db.scalar(select(OwnedVehicle).where(OwnedVehicle.id == data.vehicle_id, OwnedVehicle.owner_account_id == account.id))
        if not vehicle or vehicle.stored or vehicle.health <= 0 or not vehicle.lease_token or vehicle.lease_until <= now:
            raise HTTPException(409, "يجب إخراج سيارة سليمة تملكها بعهدة قيادة نشطة قبل التسجيل")
        license_row = db.execute(text("SELECT id FROM v28_license_applications WHERE account_id=:a AND license_type='car' AND status='active' AND expires_at>:n ORDER BY id DESC LIMIT 1"), {"a": account.id, "n": now}).first()
        if not license_row:
            raise HTTPException(403, "تحتاج إلى رخصة قيادة سارية للمشاركة في السباق")
        entry = V52RaceEntry(race_id=race_id, account_id=account.id, display_name=profile.display_name, vehicle_id=vehicle.id)
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return {"joined": True, "entry_id": entry.id, "registered_players": total + 1, "max_players": race.max_players}

    @app.post("/v52/races/{race_id}/start")
    def v52_start_race(race_id: int, account=Depends(admin_account), db: Session = Depends(race_write_db_dep)):
        race = db.scalar(select(V52Race).where(
            V52Race.id == race_id, V52Race.server_id == account.server_id
        ).with_for_update())
        if not race or race.status != "open":
            raise HTTPException(409, "لا يمكن بدء هذا السباق")
        if not db.scalar(select(V52RaceEntry.id).join(Account, Account.id == V52RaceEntry.account_id).where(
            V52RaceEntry.race_id == race_id, Account.server_id == account.server_id
        )):
            raise HTTPException(409, "لا يوجد متسابقون مسجلون")
        race.status = "running"
        race.started_at = int(datetime.now(timezone.utc).timestamp())
        entries = db.scalars(select(V52RaceEntry).join(Account, Account.id == V52RaceEntry.account_id).where(
            V52RaceEntry.race_id == race_id, Account.server_id == account.server_id
        )).all()
        for entry in entries:
            entry.status = "registered"
            entry.next_checkpoint = 0
            entry.started_at = race.started_at
            entry.finished_at = 0
            entry.status = "racing"
            entry.last_checkpoint_at = 0
        db.commit()
        return _race_payload(db, race, account.id, account.server_id)

    @app.post("/v52/races/{race_id}/checkpoint")
    def v52_race_checkpoint(race_id: int, data: CheckpointIn, account=Depends(current_account), db: Session = Depends(race_write_db_dep)):
        race = db.scalar(select(V52Race).where(V52Race.id == race_id, V52Race.server_id == account.server_id))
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
        race = db.scalar(select(V52Race).where(V52Race.id == race_id, V52Race.server_id == account.server_id))
        if not race:
            raise HTTPException(404, "السباق غير موجود")
        rows = db.scalars(select(V52RaceEntry).join(Account, Account.id == V52RaceEntry.account_id).where(
            V52RaceEntry.race_id == race_id, V52RaceEntry.status == "finished",
            Account.server_id == account.server_id
        ).order_by(V52RaceEntry.finished_at.asc(), V52RaceEntry.id.asc())).all()
        return [{"place": i + 1, "account_id": row.account_id, "display_name": row.display_name, "elapsed_seconds": row.finished_at - row.started_at} for i, row in enumerate(rows)]

    @app.post("/v52/races/{race_id}/settle")
    def v52_settle_race(race_id: int, account=Depends(admin_account), db: Session = Depends(race_write_db_dep)):
        result = _settle_race(db, race_id, account.server_id)
        if result is None:
            raise HTTPException(409, "السباق غير قابل للتسوية أو لم تنتهِ مهلة المشاركين")
        return result
