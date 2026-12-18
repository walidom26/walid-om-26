"""V65 authoritative public-capture rewards and durable gang reward scheduler.

All rewards are computed from server-owned constants and persisted with unique references.
The game server must call the internal endpoints with WISE_CITY_GAME_SERVER_TOKEN.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
import threading
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, UniqueConstraint, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Fixed public capture circles: (world_x, world_z, radius_m). These are not gang activity nodes.
PUBLIC_CAPTURE_POINTS = {
    "mountain": (-3500.0, -2700.0, 45.0),
    "city": (0.0, 0.0, 37.5),
    "port": (-4200.0, 0.0, 50.0),
}
PUBLIC_CAPTURE_REWARDS = {
    "mountain": {"cash": 15000, "influence": 5, "periodic_cash": 1500},
    "city": {"cash": 10000, "influence": 3, "periodic_cash": 1000},
    "port": {"cash": 20000, "influence": 7, "periodic_cash": 2000},
}
GOVERNMENT_FACTIONS = {"police", "army", "republican_guard", "ems"}
ACTIVITY_SITE_REWARDS = {
    "industrial_complex": {"cash": 12000, "influence": 8, "diamonds": 3},
    "smuggling_route": {"cash": 7000, "influence": 5, "diamonds": 0},
    "resource_yard": {"cash": 2500, "influence": 2, "diamonds": 1},
}
SURPRISE_TYPES = ("double", "special", "gold")
GAME_TZ = timezone(timedelta(hours=1))


class RewardBase(DeclarativeBase):
    pass


class RewardWorkerLease(RewardBase):
    __tablename__ = "v65_reward_worker_lease"
    worker_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    lease_until: Mapped[int] = mapped_column(Integer, default=0)


class CaptureEvent(RewardBase):
    __tablename__ = "v65_capture_events"
    event_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    zone_id: Mapped[str] = mapped_column(String(24), index=True)
    owner_kind: Mapped[str] = mapped_column(String(16))
    owner_key: Mapped[str] = mapped_column(String(64))
    gang_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    captured_at: Mapped[int] = mapped_column(Integer)


class CaptureState(RewardBase):
    __tablename__ = "v65_capture_state"
    zone_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    owner_kind: Mapped[str] = mapped_column(String(16), default="neutral")
    owner_key: Mapped[str] = mapped_column(String(64), default="")
    gang_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    captured_at: Mapped[int] = mapped_column(Integer, default=0)
    last_periodic_at: Mapped[int] = mapped_column(Integer, default=0)
    capture_count: Mapped[int] = mapped_column(Integer, default=0)


class RewardClaim(RewardBase):
    __tablename__ = "v65_reward_claims"
    __table_args__ = (UniqueConstraint("reference", name="uq_v65_reward_reference"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(200), unique=True)
    zone_id: Mapped[str] = mapped_column(String(24), index=True)
    gang_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    currency: Mapped[str] = mapped_column(String(12))
    amount: Mapped[int] = mapped_column(Integer)
    reward_kind: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[int] = mapped_column(Integer)


class DailySurprise(RewardBase):
    __tablename__ = "v65_daily_surprises"
    __table_args__ = (UniqueConstraint("zone_id", "day_key", "surprise_type", name="uq_v65_zone_daily_surprise"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    zone_id: Mapped[str] = mapped_column(String(24), index=True)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    surprise_type: Mapped[str] = mapped_column(String(16))
    due_at: Mapped[int] = mapped_column(Integer, index=True)
    fired_at: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="pending")


class GangDailyActivityClaim(RewardBase):
    __tablename__ = "v65_gang_daily_activity_claims"
    __table_args__ = (UniqueConstraint("account_id", "day_key", name="uq_v65_daily_activity_member"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    created_at: Mapped[int] = mapped_column(Integer)


class GangActivityEvent(RewardBase):
    __tablename__ = "v65_gang_activity_events"
    __table_args__ = (UniqueConstraint("event_id", name="uq_v65_activity_event"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(160), unique=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    actor_account_id: Mapped[int] = mapped_column(Integer, index=True)
    site_key: Mapped[str] = mapped_column(String(32), index=True)
    outcome: Mapped[str] = mapped_column(String(16))
    influence: Mapped[int] = mapped_column(Integer, default=0)
    diamonds: Mapped[int] = mapped_column(Integer, default=0)
    cash: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[int] = mapped_column(Integer)


class CaptureInput(BaseModel):
    event_id: str = Field(min_length=12, max_length=96)
    zone_id: str
    owner_kind: str
    owner_key: str
    gang_id: int | None = Field(default=None, gt=0)
    participant_account_ids: list[int] = Field(default_factory=list, max_length=1000)


class ActivityInput(BaseModel):
    event_id: str = Field(min_length=12, max_length=100)
    gang_id: int = Field(gt=0)
    actor_account_id: int = Field(gt=0)
    site_key: str
    outcome: str
    duration_seconds: int = Field(ge=0, le=3600)




def is_valid_government_capture_participant(membership, faction_id: str) -> bool:
    """Participation is proven by the trusted capture event plus current faction membership.
    Duty status is intentionally not a reward gate: the user requirement is actual participation.
    """
    return membership is not None and str(membership.faction_id).strip().lower() == faction_id.strip().lower()


def calculate_public_surprise_reward(zone_id: str, surprise_type: str) -> dict[str, int]:
    """Return the exact per-member and shared-gang reward for a scheduled surprise."""
    if zone_id not in PUBLIC_CAPTURE_REWARDS or surprise_type not in SURPRISE_TYPES:
        raise ValueError("Unknown public capture surprise")
    base = PUBLIC_CAPTURE_REWARDS[zone_id]
    if surprise_type == "double":
        return {"cash": base["cash"] * 2, "gold": 0, "influence": base["influence"] * 2}
    if surprise_type == "special":
        return {"cash": base["cash"], "gold": 5, "influence": base["influence"]}
    return {"cash": 0, "gold": 20, "influence": 0}

def register_v65_gang_rewards(app: FastAPI, engine, SessionLocal, Profile, WalletTransaction,
                              GoldWallet, EconomyLedger, FactionMembership) -> None:
    # Fail closed rather than silently disabling the trusted reward bridge in production.
    configured_game_token = os.getenv("WISE_CITY_GAME_SERVER_TOKEN", "").strip()
    if os.getenv("APP_ENV", "development").strip().lower() == "production" and len(configured_game_token) < 32:
        raise RuntimeError("Production requires WISE_CITY_GAME_SERVER_TOKEN with at least 32 characters")
    RewardBase.metadata.create_all(engine)

    def clock() -> int:
        return int(time.time())

    def require_game_server(token: str | None) -> None:
        expected = os.getenv("WISE_CITY_GAME_SERVER_TOKEN", "").strip()
        if len(expected) < 32 or not token or not hmac.compare_digest(token, expected):
            raise HTTPException(503 if len(expected) < 32 else 403,
                                "Trusted game-server authentication is not configured or invalid")

    def ensure_surprises(db, day_key: str, day_start: int) -> None:
        for zone_id in PUBLIC_CAPTURE_REWARDS:
            for surprise_type in SURPRISE_TYPES:
                row = db.scalar(select(DailySurprise).where(
                    DailySurprise.zone_id == zone_id,
                    DailySurprise.day_key == day_key,
                    DailySurprise.surprise_type == surprise_type,
                ).with_for_update())
                if row is None:
                    # Independent secret offsets allow two surprises to coincide naturally.
                    due_at = day_start + secrets.randbelow(86400)
                    db.add(DailySurprise(zone_id=zone_id, day_key=day_key,
                        surprise_type=surprise_type, due_at=due_at, fired_at=0, status="pending"))

    def pay_cash(db, account_id: int, amount: int, reference: str, reason: str,
                 zone_id: str, gang_id: int | None, reward_kind: str) -> bool:
        if amount <= 0:
            return False
        if db.scalar(select(RewardClaim.id).where(RewardClaim.reference == reference)):
            return False
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id).with_for_update())
        if profile is None:
            return False
        profile.cash += amount
        db.add(WalletTransaction(account_id=account_id, amount=amount,
            kind="gang_capture_reward", reason=reason))
        db.add(RewardClaim(reference=reference, zone_id=zone_id, gang_id=gang_id,
            account_id=account_id, currency="cash", amount=amount,
            reward_kind=reward_kind, created_at=clock()))
        return True

    def pay_gold(db, account_id: int, amount: int, reference: str, zone_id: str,
                 gang_id: int | None, reward_kind: str) -> bool:
        if amount <= 0 or db.scalar(select(RewardClaim.id).where(RewardClaim.reference == reference)):
            return False
        wallet = db.scalar(select(GoldWallet).where(GoldWallet.account_id == account_id).with_for_update())
        if wallet is None:
            wallet = GoldWallet(account_id=account_id, gold=0)
            db.add(wallet)
            db.flush()
        wallet.gold += amount
        db.add(EconomyLedger(account_id=account_id, currency="GOLD", amount=amount,
            reason="gang_capture_" + reward_kind, reference=reference, created_at=clock()))
        db.add(RewardClaim(reference=reference, zone_id=zone_id, gang_id=gang_id,
            account_id=account_id, currency="gold", amount=amount,
            reward_kind=reward_kind, created_at=clock()))
        return True

    def add_gang_influence(db, gang_id: int, amount: int, reference: str, reason: str) -> bool:
        if amount <= 0:
            return False
        from app.v64_gang_system import GangLedger, GangWallet
        existing = db.scalar(select(GangLedger.id).where(GangLedger.reference == reference))
        if existing:
            return False
        wallet = db.scalar(select(GangWallet).where(GangWallet.gang_id == gang_id).with_for_update())
        if wallet is None:
            wallet = GangWallet(gang_id=gang_id, treasury=0, diamonds=0, influence=0)
            db.add(wallet)
            db.flush()
        wallet.influence += amount
        db.add(GangLedger(gang_id=gang_id, actor_account_id=0, currency="influence",
            amount=amount, reason=reason, reference=reference, created_at=clock()))
        return True

    def active_gang_members(db, gang_id: int) -> list[int]:
        return list(db.execute(text(
            "SELECT account_id FROM v24_gang_members WHERE gang_id=:g AND active=1 ORDER BY account_id"),
            {"g": gang_id}).scalars().all())

    def pay_periodic_due(db, state, current_time: int) -> int:
        if state is None or state.owner_kind != "gang" or state.gang_id is None:
            return 0
        reward = PUBLIC_CAPTURE_REWARDS.get(state.zone_id)
        if reward is None:
            return 0
        due_count = min(48, max(0, (current_time - int(state.last_periodic_at)) // 1800))
        paid = 0
        for offset in range(1, due_count + 1):
            cycle_at = int(state.last_periodic_at) + offset * 1800
            cycle_key = int(cycle_at // 1800)
            for account_id in active_gang_members(db, int(state.gang_id)):
                if pay_cash(db, int(account_id), reward["periodic_cash"],
                    f"periodic:{state.zone_id}:{cycle_key}:{account_id}",
                    "gang_control_periodic:" + state.zone_id, state.zone_id,
                    int(state.gang_id), "periodic"):
                    paid += 1
        if due_count:
            state.last_periodic_at += due_count * 1800
        return paid

    @app.post("/internal/v65/capture/complete")
    def v65_capture_complete(data: CaptureInput,
                             x_wise_game_server_token: str | None = Header(default=None)):
        require_game_server(x_wise_game_server_token)
        zone_id = data.zone_id.strip().lower()
        if zone_id not in PUBLIC_CAPTURE_POINTS or zone_id not in PUBLIC_CAPTURE_REWARDS:
            raise HTTPException(400, "Unknown public capture zone")
        if data.owner_kind not in ("gang", "government"):
            raise HTTPException(400, "Invalid capture owner kind")
        if data.owner_kind == "gang":
            if data.gang_id is None or data.owner_key != "gang:" + str(data.gang_id):
                raise HTTPException(400, "Gang owner identity mismatch")
        else:
            if data.gang_id is not None or data.owner_key not in GOVERNMENT_FACTIONS:
                raise HTTPException(400, "Invalid government owner identity")
        with SessionLocal() as db:
            if db.get(CaptureEvent, data.event_id):
                return {"success": True, "duplicate": True}
            # Settle any 30-minute cycles earned by the previous owner before replacing ownership.
            previous_state = db.get(CaptureState, zone_id)
            pay_periodic_due(db, previous_state, clock())
            paid_count = 0
            if data.owner_kind == "gang":
                gang = db.execute(text("SELECT id FROM v24_gangs WHERE id=:g"), {"g": data.gang_id}).first()
                if not gang:
                    raise HTTPException(404, "Gang not found")
                members = active_gang_members(db, int(data.gang_id))
                if not members:
                    raise HTTPException(409, "Gang has no active members")
                reward = PUBLIC_CAPTURE_REWARDS[zone_id]
                for account_id in members:
                    if pay_cash(db, int(account_id), reward["cash"],
                        f"capture:{data.event_id}:cash:{account_id}", "public_capture:" + zone_id,
                        zone_id, int(data.gang_id), "capture"):
                        paid_count += 1
                add_gang_influence(db, int(data.gang_id), reward["influence"],
                    "capture:" + data.event_id + ":influence", "public_capture:" + zone_id)
                state = db.get(CaptureState, zone_id)
                if state is None:
                    state = CaptureState(zone_id=zone_id, owner_kind="neutral", owner_key="", gang_id=None, captured_at=0, last_periodic_at=0, capture_count=0)
                    db.add(state)
                state.owner_kind = "gang"
                state.owner_key = data.owner_key
                state.gang_id = int(data.gang_id)
                state.captured_at = clock()
                state.last_periodic_at = clock()
                state.capture_count += 1
            else:
                reward = PUBLIC_CAPTURE_REWARDS[zone_id]
                participant_ids = sorted(set(data.participant_account_ids))
                if not participant_ids:
                    raise HTTPException(409, "Government capture requires verified participants")
                for account_id in participant_ids:
                    membership = db.get(FactionMembership, account_id)
                    if not is_valid_government_capture_participant(membership, data.owner_key):
                        continue
                    if pay_cash(db, account_id, reward["cash"],
                        f"capture:{data.event_id}:cash:{account_id}", "public_capture:" + zone_id,
                        zone_id, None, "capture"):
                        paid_count += 1
                if paid_count <= 0:
                    raise HTTPException(409, "No verified participants from the capturing faction")
                state = db.get(CaptureState, zone_id)
                if state is None:
                    state = CaptureState(zone_id=zone_id, owner_kind="neutral", owner_key="", gang_id=None, captured_at=0, last_periodic_at=0, capture_count=0)
                    db.add(state)
                state.owner_kind = "government"
                state.owner_key = data.owner_key
                state.gang_id = None
                state.captured_at = clock()
                state.last_periodic_at = clock()
                state.capture_count += 1
            db.add(CaptureEvent(event_id=data.event_id, zone_id=zone_id,
                owner_kind=data.owner_kind, owner_key=data.owner_key,
                gang_id=int(data.gang_id) if data.owner_kind == "gang" else None,
                captured_at=clock()))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                return {"success": True, "duplicate": True}
            return {"success": True, "zone_id": zone_id, "owner_kind": data.owner_kind,
                    "paid_members_or_participants": paid_count,
                    "base_cash_per_recipient": reward["cash"],
                    "gang_influence_awarded": reward["influence"] if data.owner_kind == "gang" else 0}

    @app.get("/internal/v65/capture/state")
    def internal_capture_state(x_wise_game_server_token: str | None = Header(default=None)):
        require_game_server(x_wise_game_server_token)
        with SessionLocal() as db:
            states = db.scalars(select(CaptureState).order_by(CaptureState.zone_id)).all()
            zones = []
            for state in states:
                metadata = {}
                if state.owner_kind == "government":
                    metadata = {"faction_id": state.owner_key}
                elif state.owner_kind == "gang" and state.gang_id is not None:
                    gang = db.execute(text(
                        "SELECT name,tag,color,logo FROM v24_gangs WHERE id=:g"),
                        {"g": state.gang_id}).mappings().first()
                    if gang:
                        metadata = {"gang_id": int(state.gang_id), "gang_name": str(gang["name"]),
                                    "gang_tag": str(gang["tag"] or ""),
                                    "gang_color": str(gang["color"] or ""),
                                    "gang_logo": str(gang["logo"] or "")}
                zones.append({"zone_id": state.zone_id, "owner_kind": state.owner_kind,
                              "owner_key": state.owner_key, "gang_id": state.gang_id,
                              "last_periodic_at": int(state.last_periodic_at),
                              "owner_metadata": metadata})
            return {"success": True, "zones": zones}

    @app.post("/internal/v65/rewards/tick")
    def internal_rewards_tick(x_wise_game_server_token: str | None = Header(default=None)):
        require_game_server(x_wise_game_server_token)
        now = clock()
        local_now = datetime.fromtimestamp(now, GAME_TZ)
        day_key = local_now.strftime("%Y-%m-%d")
        day_start = int(local_now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        paid_periods = 0
        fired_surprises = 0
        daily_activity_rewards = 0
        with SessionLocal() as db:
            ensure_surprises(db, day_key, day_start)
            db.flush()
            due = db.scalars(select(DailySurprise).where(
                DailySurprise.day_key == day_key,
                DailySurprise.status == "pending",
                DailySurprise.due_at <= now
            ).order_by(DailySurprise.due_at, DailySurprise.zone_id, DailySurprise.surprise_type)
             .with_for_update()).all()
            for surprise in due:
                owner_event = db.scalar(select(CaptureEvent).where(
                    CaptureEvent.zone_id == surprise.zone_id,
                    CaptureEvent.captured_at <= surprise.due_at
                ).order_by(CaptureEvent.captured_at.desc(), CaptureEvent.event_id.desc()).limit(1))
                if owner_event is not None:
                    if owner_event.owner_kind != "gang" or owner_event.gang_id is None:
                        surprise.status = "skipped"
                        surprise.fired_at = now
                        continue
                    gang_id = int(owner_event.gang_id)
                else:
                    legacy_state = db.get(CaptureState, surprise.zone_id)
                    if (legacy_state is None or legacy_state.owner_kind != "gang"
                            or legacy_state.gang_id is None or int(legacy_state.captured_at) > surprise.due_at):
                        surprise.status = "skipped"
                        surprise.fired_at = now
                        continue
                    gang_id = int(legacy_state.gang_id)
                members = active_gang_members(db, gang_id)
                if not members:
                    surprise.status = "skipped"
                    surprise.fired_at = now
                    continue
                reward = calculate_public_surprise_reward(surprise.zone_id, surprise.surprise_type)
                for account_id in members:
                    pay_cash(db, account_id, int(reward["cash"]),
                        f"surprise:{surprise.zone_id}:{day_key}:{surprise.surprise_type}:cash:{account_id}",
                        "public_capture_surprise:" + surprise.surprise_type,
                        surprise.zone_id, gang_id, "surprise")
                    pay_gold(db, account_id, int(reward["gold"]),
                        f"surprise:{surprise.zone_id}:{day_key}:{surprise.surprise_type}:gold:{account_id}",
                        surprise.zone_id, gang_id, "surprise")
                add_gang_influence(db, gang_id, int(reward["influence"]),
                    f"surprise:{surprise.zone_id}:{day_key}:{surprise.surprise_type}:influence",
                    "public_capture_surprise:" + surprise.surprise_type)
                surprise.status = "fired"
                surprise.fired_at = now
                fired_surprises += 1

            states = db.scalars(select(CaptureState).where(
                CaptureState.owner_kind == "gang", CaptureState.gang_id.is_not(None)
            ).order_by(CaptureState.zone_id).with_for_update()).all()
            for state in states:
                paid_periods += pay_periodic_due(db, state, now)

            # Daily activity award: 5 server-timed training points or one successful
            # server-authenticated PvE event. The current membership at payout time wins.
            qualifying = db.execute(text("""SELECT account_id FROM v64_gang_training
                WHERE day_key=:d AND points>=5
                UNION SELECT actor_account_id AS account_id FROM v65_gang_activity_events
                WHERE created_at>=:start AND outcome='success'"""),
                {"d": day_key, "start": day_start}).scalars().all()
            per_gang_daily_count = {
                int(row[0]): int(row[1]) for row in db.execute(text(
                    "SELECT gang_id,COUNT(*) FROM v65_gang_daily_activity_claims WHERE day_key=:d GROUP BY gang_id"),
                    {"d": day_key}).all()
            }
            from app.v64_gang_system import GangLedger, GangWallet
            for account_id in sorted(set(int(value) for value in qualifying)):
                membership = db.execute(text(
                    "SELECT gang_id FROM v24_gang_members WHERE account_id=:a AND active=1"),
                    {"a": account_id}).first()
                if membership is None:
                    continue
                gang_id = int(membership[0])
                if per_gang_daily_count.get(gang_id, 0) >= 20:
                    continue
                existing_claim = db.scalar(select(GangDailyActivityClaim.id).where(
                    GangDailyActivityClaim.account_id == account_id,
                    GangDailyActivityClaim.day_key == day_key))
                if existing_claim:
                    continue
                if not pay_cash(db, account_id, 2500,
                    f"daily-activity:{day_key}:{account_id}", "gang_daily_activity",
                    "daily", gang_id, "daily_activity"):
                    continue
                wallet = db.scalar(select(GangWallet).where(
                    GangWallet.gang_id == gang_id).with_for_update())
                if wallet is None:
                    wallet = GangWallet(gang_id=gang_id, treasury=0, diamonds=0, influence=0)
                    db.add(wallet)
                    db.flush()
                wallet.diamonds += 1
                wallet.influence += 1
                db.add(GangLedger(gang_id=gang_id, actor_account_id=account_id,
                    currency="diamonds", amount=1, reason="daily_activity",
                    reference=f"daily-activity:{day_key}:{account_id}:diamond", created_at=now))
                db.add(GangLedger(gang_id=gang_id, actor_account_id=account_id,
                    currency="influence", amount=1, reason="daily_activity",
                    reference=f"daily-activity:{day_key}:{account_id}:influence", created_at=now))
                db.add(GangDailyActivityClaim(account_id=account_id, gang_id=gang_id,
                    day_key=day_key, created_at=now))
                per_gang_daily_count[gang_id] = per_gang_daily_count.get(gang_id, 0) + 1
                daily_activity_rewards += 1
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                return {"success": True, "duplicate_race": True,
                        "periodic_member_payments": 0, "daily_surprises_fired": 0,
                        "daily_activity_rewards": 0}
        return {"success": True, "periodic_member_payments": paid_periods,
                "daily_surprises_fired": fired_surprises,
                "daily_activity_rewards": daily_activity_rewards, "day": day_key}

    @app.post("/internal/v65/gangs/activity/complete")
    def v65_activity_complete(data: ActivityInput,
                              x_wise_game_server_token: str | None = Header(default=None)):
        require_game_server(x_wise_game_server_token)
        site_key = data.site_key.strip().lower()
        rewards = ACTIVITY_SITE_REWARDS
        from app.v64_gang_system import ACTIVITY_SITES, GangLedger, GangWallet
        if site_key not in rewards or data.outcome != "success":
            raise HTTPException(400, "Unsupported activity outcome")
        if data.duration_seconds < int(ACTIVITY_SITES[site_key]["minimum_seconds"]):
            raise HTTPException(409, "The server-timed activity duration is below the site's minimum")
        with SessionLocal() as db:
            if db.scalar(select(GangActivityEvent.id).where(GangActivityEvent.event_id == data.event_id)):
                return {"success": True, "duplicate": True}
            member = db.execute(text(
                "SELECT 1 FROM v24_gang_members WHERE gang_id=:g AND account_id=:a AND active=1"),
                {"g": data.gang_id, "a": data.actor_account_id}).first()
            if not member:
                raise HTTPException(403, "Activity actor is not an active member of this gang")
            reward = rewards[site_key]
            # Smuggling yields raw diamonds in the actor's real inventory; they must be
            # carried to the dangerous buyer and sold for the gang's shared diamond balance.
            if site_key == "smuggling_route":
                raw_row = db.execute(text(
                    "SELECT id FROM player_inventory WHERE account_id=:a AND item_id='raw_diamond' LIMIT 1"
                ), {"a": data.actor_account_id}).first()
                if raw_row:
                    db.execute(text(
                        "UPDATE player_inventory SET quantity=quantity+3 WHERE id=:id"
                    ), {"id": raw_row[0]})
                else:
                    db.execute(text(
                        "INSERT INTO player_inventory(account_id,item_id,quantity) VALUES(:a,'raw_diamond',3)"
                    ), {"a": data.actor_account_id})
            wallet = db.scalar(select(GangWallet).where(GangWallet.gang_id == data.gang_id).with_for_update())
            if wallet is None:
                wallet = GangWallet(gang_id=data.gang_id, treasury=0, diamonds=0, influence=0)
                db.add(wallet)
                db.flush()
            mirrored = db.execute(text(
                "UPDATE v24_gangs SET treasury=treasury+:n WHERE id=:g"
            ), {"n": reward["cash"], "g": data.gang_id})
            if mirrored.rowcount != 1:
                raise HTTPException(409, "Gang treasury mirror could not be updated")
            db.execute(text(
                "INSERT INTO v24_gang_ledger(gang_id,account_id,delta,reason,created_at) "
                "VALUES(:g,:a,:d,:r,:t)"
            ), {"g": data.gang_id, "a": data.actor_account_id,
                "d": reward["cash"], "r": "V65 gang activity:" + site_key, "t": clock()})
            wallet.treasury += reward["cash"]
            wallet.influence += reward["influence"]
            wallet.diamonds += reward["diamonds"]
            db.add(GangLedger(gang_id=data.gang_id, actor_account_id=data.actor_account_id,
                currency="treasury", amount=reward["cash"], reason="activity:" + site_key,
                reference="activity:" + data.event_id + ":cash", created_at=clock()))
            db.add(GangLedger(gang_id=data.gang_id, actor_account_id=data.actor_account_id,
                currency="influence", amount=reward["influence"], reason="activity:" + site_key,
                reference="activity:" + data.event_id + ":influence", created_at=clock()))
            db.add(GangLedger(gang_id=data.gang_id, actor_account_id=data.actor_account_id,
                currency="diamonds", amount=reward["diamonds"], reason="activity:" + site_key,
                reference="activity:" + data.event_id + ":diamonds", created_at=clock()))
            db.add(GangActivityEvent(event_id=data.event_id, gang_id=data.gang_id,
                actor_account_id=data.actor_account_id, site_key=site_key, outcome="success",
                influence=reward["influence"], diamonds=reward["diamonds"], cash=reward["cash"],
                created_at=clock()))
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                return {"success": True, "duplicate": True}
            return {"success": True, "gang_wallet": {"cash": wallet.treasury,
                "influence": wallet.influence, "diamonds": wallet.diamonds}, "reward": reward}

    # A database lease elects one reward worker across all API processes.
    with SessionLocal() as lease_db:
        if lease_db.get(RewardWorkerLease, "gang-rewards") is None:
            lease_db.add(RewardWorkerLease(worker_key="gang-rewards", lease_until=0))
            try:
                lease_db.commit()
            except IntegrityError:
                lease_db.rollback()

    def acquire_reward_worker_lease() -> bool:
        current = clock()
        with SessionLocal() as lease_db:
            changed = lease_db.execute(text(
                "UPDATE v65_reward_worker_lease SET lease_until=:until "
                "WHERE worker_key='gang-rewards' AND lease_until<=:now"
            ), {"until": current + 55, "now": current})
            lease_db.commit()
            return changed.rowcount == 1

    def run_rewards_tick():
        if not acquire_reward_worker_lease():
            return {"success": True, "worker_lease_busy": True,
                    "periodic_member_payments": 0, "daily_surprises_fired": 0,
                    "daily_activity_rewards": 0}
        now = clock()
        local_now = datetime.fromtimestamp(now, timezone.utc).astimezone(GAME_TZ)
        day_key = local_now.strftime("%Y-%m-%d")
        day_start = int(local_now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        paid_periods = 0
        fired_surprises = 0
        with SessionLocal() as db:
            try:
                ensure_surprises(db, day_key, day_start)
                db.flush()
            except IntegrityError:
                # Multiple dedicated-server workers may create the same daily
                # schedule concurrently. The unique key elects one winner.
                db.rollback()
                return {"success": True, "duplicate_schedule_race": True,
                        "periodic_member_payments": 0, "daily_surprises_fired": 0}
            states = db.scalars(select(CaptureState).where(
                CaptureState.owner_kind == "gang", CaptureState.gang_id.is_not(None)
            ).with_for_update()).all()
            for state in states:
                paid_periods += pay_periodic_due(db, state, now)
            due = db.scalars(select(DailySurprise).where(
                DailySurprise.day_key == day_key, DailySurprise.status == "pending",
                DailySurprise.due_at <= now
            ).with_for_update()).all()
            for surprise in due:
                # Resolve the owner at the secret scheduled time, not at a delayed worker tick.
                owner_event = db.scalar(select(CaptureEvent).where(
                    CaptureEvent.zone_id == surprise.zone_id,
                    CaptureEvent.captured_at <= surprise.due_at
                ).order_by(CaptureEvent.captured_at.desc(), CaptureEvent.event_id.desc()).limit(1))
                if owner_event is None or owner_event.owner_kind != "gang" or owner_event.gang_id is None:
                    surprise.status = "skipped"
                    surprise.fired_at = now
                    continue
                gang_id = int(owner_event.gang_id)
                members = active_gang_members(db, gang_id)
                surprise_reward = calculate_public_surprise_reward(surprise.zone_id, surprise.surprise_type)
                for account_id in members:
                    if surprise_reward["cash"]:
                        pay_cash(db, account_id, surprise_reward["cash"],
                            f"surprise:{surprise.zone_id}:{day_key}:{surprise.surprise_type}:cash:{account_id}",
                            "gang_surprise_" + surprise.surprise_type + ":" + surprise.zone_id,
                            surprise.zone_id, gang_id, "surprise_" + surprise.surprise_type)
                    if surprise_reward["gold"]:
                        pay_gold(db, account_id, surprise_reward["gold"],
                            f"surprise:{surprise.zone_id}:{day_key}:{surprise.surprise_type}:gold:{account_id}",
                            surprise.zone_id, gang_id, "surprise_" + surprise.surprise_type)
                if surprise_reward["influence"]:
                    add_gang_influence(db, gang_id, surprise_reward["influence"],
                        f"surprise:{surprise.zone_id}:{day_key}:{surprise.surprise_type}:influence",
                        "daily_surprise_" + surprise.surprise_type + ":" + surprise.zone_id)
                surprise.status = "fired"
                surprise.fired_at = now
                fired_surprises += 1
            # One daily activity reward per account, based only on server-timed training
            # or successful server-authenticated PvE activity. Offline cash is credited to Profile.
            qualifying = db.execute(text("""SELECT account_id FROM v64_gang_training
                WHERE day_key=:d AND points>=5
                UNION SELECT actor_account_id AS account_id FROM v65_gang_activity_events
                WHERE created_at>=:start AND outcome='success'"""),
                {"d": day_key, "start": day_start}).scalars().all()
            daily_paid = 0
            per_gang_daily_count: dict[int, int] = {
                int(row[0]): int(row[1]) for row in db.execute(text(
                    "SELECT gang_id,COUNT(*) FROM v65_gang_daily_activity_claims WHERE day_key=:d GROUP BY gang_id"),
                    {"d": day_key}).all()
            }
            for account_id in sorted(set(int(x) for x in qualifying)):
                membership = db.execute(text(
                    "SELECT gang_id FROM v24_gang_members WHERE account_id=:a AND active=1"),
                    {"a": account_id}).first()
                if membership is None:
                    continue
                gang_id = int(membership[0])
                if per_gang_daily_count.get(gang_id, 0) >= 20:
                    continue
                claim = db.scalar(select(GangDailyActivityClaim.id).where(
                    GangDailyActivityClaim.account_id == account_id,
                    GangDailyActivityClaim.day_key == day_key))
                if claim:
                    continue
                if not pay_cash(db, account_id, 2500,
                    f"daily-activity:{day_key}:{account_id}", "gang_daily_activity",
                    "daily", gang_id, "daily_activity"):
                    continue
                from app.v64_gang_system import GangLedger, GangStock, GangWallet
                wallet = db.scalar(select(GangWallet).where(GangWallet.gang_id == gang_id).with_for_update())
                if wallet is None:
                    wallet = GangWallet(gang_id=gang_id, treasury=0, diamonds=0, influence=0)
                    db.add(wallet)
                    db.flush()
                wallet.diamonds += 1
                wallet.influence += 1
                db.add(GangLedger(gang_id=gang_id, actor_account_id=account_id,
                    currency="diamonds", amount=1, reason="daily_activity",
                    reference=f"daily-activity:{day_key}:{account_id}:diamond", created_at=now))
                db.add(GangLedger(gang_id=gang_id, actor_account_id=account_id,
                    currency="influence", amount=1, reason="daily_activity",
                    reference=f"daily-activity:{day_key}:{account_id}:influence", created_at=now))
                # Daily active members also replenish shared operational stock.
                ammo = db.scalar(select(GangStock).where(
                    GangStock.gang_id == gang_id, GangStock.item_key == "smg_ammo"
                ).with_for_update())
                if ammo is None:
                    ammo = GangStock(gang_id=gang_id, item_key="smg_ammo", quantity=0, updated_at=now)
                    db.add(ammo)
                    db.flush()
                ammo.quantity += 5
                ammo.updated_at = now
                next_member_count = per_gang_daily_count.get(gang_id, 0) + 1
                if next_member_count % 5 == 0:
                    attachment = db.scalar(select(GangStock).where(
                        GangStock.gang_id == gang_id,
                        GangStock.item_key == "weapon_attachment_slot_token"
                    ).with_for_update())
                    if attachment is None:
                        attachment = GangStock(gang_id=gang_id,
                            item_key="weapon_attachment_slot_token", quantity=0, updated_at=now)
                        db.add(attachment)
                        db.flush()
                    attachment.quantity += 1
                    attachment.updated_at = now
                db.add(GangDailyActivityClaim(account_id=account_id, gang_id=gang_id,
                    day_key=day_key, created_at=now))
                per_gang_daily_count[gang_id] = next_member_count
                daily_paid += 1
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                return {"success": True, "duplicate_race": True,
                        "periodic_member_payments": 0, "daily_surprises_fired": 0,
                        "daily_activity_rewards": 0}
        return {"success": True, "periodic_member_payments": paid_periods,
                "daily_surprises_fired": fired_surprises, "daily_activity_rewards": daily_paid,
                "day": day_key}

    def v65_rewards_tick(x_wise_game_server_token: str | None = Header(default=None)):
        require_game_server(x_wise_game_server_token)
        return run_rewards_tick()

    worker_stop = threading.Event()
    worker_thread: threading.Thread | None = None

    def reward_worker_loop() -> None:
        while not worker_stop.is_set():
            try:
                run_rewards_tick()
            except Exception:
                logging.getLogger("wise_city.gang_rewards").exception("Gang reward worker tick failed")
            if worker_stop.wait(60.0):
                break

    def start_reward_worker() -> None:
        nonlocal worker_thread
        if worker_thread is not None and worker_thread.is_alive():
            return
        worker_stop.clear()
        worker_thread = threading.Thread(
            target=reward_worker_loop, name="wise-city-gang-reward-worker", daemon=True)
        worker_thread.start()

    def stop_reward_worker() -> None:
        worker_stop.set()
        if worker_thread is not None and worker_thread.is_alive():
            worker_thread.join(timeout=3.0)

    app.add_event_handler("startup", start_reward_worker)
    app.add_event_handler("shutdown", stop_reward_worker)

    @app.get("/v65/gangs/boards")
    def v65_gang_boards(limit: int = 20, period: str = "all_time"):
        n = max(1, min(limit, 100))
        if period not in ("daily", "weekly", "seasonal", "all_time"):
            raise HTTPException(400, "Unsupported leaderboard period")
        window_seconds = {"daily": 86400, "weekly": 7 * 86400, "seasonal": 90 * 86400, "all_time": 0}[period]
        after = max(0, clock() - window_seconds) if window_seconds else 0
        with SessionLocal() as db:
            if period == "all_time":
                gangs = db.execute(text("""SELECT g.id,g.name,g.tag,w.influence value
                    FROM v24_gangs g JOIN v64_gang_wallets w ON w.gang_id=g.id
                    ORDER BY w.influence DESC,g.id LIMIT :n"""), {"n": n}).mappings().all()
                money = db.execute(text("SELECT gang_id,treasury value FROM v64_gang_wallets ORDER BY treasury DESC LIMIT :n"), {"n": n}).mappings().all()
                diamonds = db.execute(text("SELECT gang_id,diamonds value FROM v64_gang_wallets ORDER BY diamonds DESC LIMIT :n"), {"n": n}).mappings().all()
            else:
                gangs = db.execute(text("""SELECT g.id,g.name,g.tag,COALESCE(SUM(l.amount),0) value
                    FROM v24_gangs g LEFT JOIN v64_gang_ledger l
                    ON l.gang_id=g.id AND l.currency='influence' AND l.created_at>=:after
                    GROUP BY g.id,g.name,g.tag ORDER BY value DESC,g.id LIMIT :n"""),
                    {"n": n, "after": after}).mappings().all()
                money = db.execute(text("""SELECT gang_id,SUM(amount) value FROM v64_gang_ledger
                    WHERE currency='treasury' AND created_at>=:after GROUP BY gang_id
                    ORDER BY value DESC,gang_id LIMIT :n"""), {"n": n, "after": after}).mappings().all()
                diamonds = db.execute(text("""SELECT gang_id,SUM(amount) value FROM v64_gang_ledger
                    WHERE currency='diamonds' AND created_at>=:after GROUP BY gang_id
                    ORDER BY value DESC,gang_id LIMIT :n"""), {"n": n, "after": after}).mappings().all()
            individuals = db.execute(text("""SELECT account_id,SUM(points) value
                FROM v64_gang_training WHERE created_at>=:after GROUP BY account_id ORDER BY value DESC,account_id LIMIT :n"""),
                {"n": n, "after": after}).mappings().all()
            smuggling = db.execute(text("""SELECT gang_id,COUNT(*) runs,SUM(influence) influence
                FROM v65_gang_activity_events WHERE site_key='smuggling_route' AND outcome='success' AND created_at>=:after
                GROUP BY gang_id ORDER BY runs DESC,influence DESC LIMIT :n"""), {"n": n, "after": after}).mappings().all()
            captures = db.execute(text("""SELECT gang_id,COUNT(*) captures
                FROM v65_capture_events WHERE owner_kind='gang' AND gang_id IS NOT NULL AND captured_at>=:after
                GROUP BY gang_id ORDER BY captures DESC,gang_id LIMIT :n"""), {"n": n, "after": after}).mappings().all()
            training = db.execute(text("""SELECT gang_id,SUM(points) value
                FROM v64_gang_training WHERE created_at>=:after
                GROUP BY gang_id ORDER BY value DESC,gang_id LIMIT :n"""), {"n": n, "after": after}).mappings().all()
            return {"boards": {"gangs": [dict(x) for x in gangs],
                "individuals": [dict(x) for x in individuals], "smuggling": [dict(x) for x in smuggling],
                "training": [dict(x) for x in training], "captures": [dict(x) for x in captures],
                "money": [dict(x) for x in money], "diamonds": [dict(x) for x in diamonds]},
                "board_count": 7, "period": period}
