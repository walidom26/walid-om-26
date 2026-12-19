"""V64 authoritative gang foundation: 36 private rooms, shared balances, rank capabilities and idempotent purchases.

This module is additive. It deliberately keeps V24 reputation semantics untouched.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, UniqueConstraint, select, func, inspect, update, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

GAME_TZ = timezone(timedelta(hours=1))
HQ_COUNT = 6
ROOMS_PER_HQ = 6
HQ_WORLD_POSITIONS = {
    1: (-3200.0, 1250.0), 2: (-2320.0, -1070.0),
    3: (-1070.0, 180.0), 4: (180.0, 2680.0),
    5: (2680.0, 2680.0), 6: (-2320.0, -2320.0),
}
HQ_ENTRY_RADIUS_M = 35.0
ROOM_FEATURES = [
    "leader_office", "secure_treasury", "operations_board", "gang_shop",
    "weapon_storage", "wardrobe", "training_room", "leaderboards", "trophy_gallery",
]
HEADQUARTERS_LAYOUT = [
    {"hq_id": hq, "name": f"Gang Headquarters {hq:02d}",
     "entrance": "single_public_main_entrance",
     "rooms": [{"room_no": room, "access": "assigned_gang_members_only",
                "features": ROOM_FEATURES} for room in range(1, ROOMS_PER_HQ + 1)]}
    for hq in range(1, HQ_COUNT + 1)
]
RANKS = ("leader", "deputy", "commander", "coordinator", "fighter", "recruit")
CAPABILITIES = {
    "leader": {"members.manage", "members.invite", "treasury.manage", "shop.purchase", "wars.manage", "training.manage", "training.participate", "rooms.manage", "stock.withdraw"},
    "deputy": {"members.manage", "members.invite", "treasury.manage", "shop.purchase", "wars.manage", "training.manage", "training.participate", "stock.withdraw"},
    "commander": {"members.invite", "shop.purchase", "wars.manage", "training.manage", "training.participate", "stock.withdraw"},
    "coordinator": {"training.manage", "training.participate", "wars.participate", "stock.withdraw"},
    "fighter": {"wars.participate", "training.participate", "stock.withdraw"},
    "recruit": {"training.participate"},
}
SHOP = {
    "room_security_upgrade": {"currency": "influence", "cost": 40, "category": "room"},
    "room_training_upgrade": {"currency": "influence", "cost": 35, "category": "room"},
    "diamond_crate_small": {"currency": "diamonds", "cost": 10, "category": "supply", "stock_item": "diamond_crate", "stock_quantity": 1},
    "smg_ammo_box": {"currency": "treasury", "cost": 4000, "category": "supply", "stock_item": "smg_ammo", "stock_quantity": 120},
    "rifle_ammo_box": {"currency": "treasury", "cost": 6500, "category": "supply", "stock_item": "rifle_ammo", "stock_quantity": 120},
    "medical_kit_crate": {"currency": "treasury", "cost": 2500, "category": "supply", "stock_item": "medical_kit", "stock_quantity": 5},
    "armor_vest_crate": {"currency": "treasury", "cost": 8000, "category": "supply", "stock_item": "armor_vest", "stock_quantity": 2},
    "weapon_attachment_slot": {"currency": "diamonds", "cost": 25, "category": "weapon", "stock_item": "weapon_attachment_slot_token", "stock_quantity": 1},
    "gang_uniform_pack": {"currency": "treasury", "cost": 15000, "category": "clothing", "stock_item": "gang_uniform_token", "stock_quantity": 6},
    "vehicle_livery_pack": {"currency": "treasury", "cost": 30000, "category": "vehicle", "stock_item": "vehicle_livery_token", "stock_quantity": 1},
}
ACTIVITY_SITES = {
    "industrial_complex": {"difficulty": "hard", "npc_profile": "armed_guards", "influence_band": "high",
        "world_position": [-2600.0, 900.0], "npc_count": 6, "minimum_seconds": 90},
    "smuggling_route": {"difficulty": "dangerous", "npc_profile": "rival_npc_gangs", "influence_band": "medium",
        "world_position": [-3400.0, 2400.0], "npc_count": 8, "minimum_seconds": 120},
    "resource_yard": {"difficulty": "easy", "npc_profile": "security_patrol", "influence_band": "low",
        "world_position": [1800.0, -1800.0], "npc_count": 4, "minimum_seconds": 60},
}
DIAMOND_BUYER_POSITION = ACTIVITY_SITES["smuggling_route"]["world_position"]


class GangBase(DeclarativeBase):
    pass


class GangRoom(GangBase):
    __tablename__ = "v64_gang_rooms"
    __table_args__ = (UniqueConstraint("hq_id", "room_no", name="uq_v64_hq_room"), UniqueConstraint("gang_id", name="uq_v64_gang_room"))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hq_id: Mapped[int] = mapped_column(Integer, nullable=False)
    room_no: Mapped[int] = mapped_column(Integer, nullable=False)
    gang_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    assigned_at: Mapped[int] = mapped_column(Integer, default=0)


class GangWallet(GangBase):
    __tablename__ = "v64_gang_wallets"
    gang_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    treasury: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    diamonds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    influence: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class GangLedger(GangBase):
    __tablename__ = "v64_gang_ledger"
    __table_args__ = (UniqueConstraint("reference", name="uq_v64_gang_ledger_reference"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    actor_account_id: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(12))
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(120))
    reference: Mapped[str] = mapped_column(String(160), unique=True)
    created_at: Mapped[int] = mapped_column(Integer)


class GangAudit(GangBase):
    __tablename__ = "v64_gang_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    actor_account_id: Mapped[int] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[int] = mapped_column(Integer)


class GangUnlock(GangBase):
    __tablename__ = "v64_gang_unlocks"
    __table_args__ = (UniqueConstraint("gang_id", "item_key", name="uq_v64_gang_unlock"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    item_key: Mapped[str] = mapped_column(String(64))
    purchased_by: Mapped[int] = mapped_column(Integer)
    purchased_at: Mapped[int] = mapped_column(Integer)


class GangStock(GangBase):
    __tablename__ = "v64_gang_stock"
    __table_args__ = (UniqueConstraint("gang_id", "item_key", name="uq_v64_gang_stock_item"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    item_key: Mapped[str] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[int] = mapped_column(Integer, default=0)


class GangStockWithdrawal(GangBase):
    __tablename__ = "v64_gang_stock_withdrawals"
    __table_args__ = (UniqueConstraint("reference", name="uq_v64_stock_withdraw_reference"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(160))
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    item_key: Mapped[str] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(Integer)


class GangCrateEvent(GangBase):
    __tablename__ = "v64_gang_crate_events"
    __table_args__ = (UniqueConstraint("reference", name="uq_v64_gang_crate_reference"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(160), unique=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    reward_item: Mapped[str] = mapped_column(String(40))
    quantity: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[int] = mapped_column(Integer)


class GangTraining(GangBase):
    __tablename__ = "v64_gang_training"
    __table_args__ = (UniqueConstraint("account_id", "day_key", name="uq_v64_training_daily"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    day_key: Mapped[str] = mapped_column(String(10), index=True)
    seconds: Mapped[int] = mapped_column(Integer, default=0)
    points: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[int] = mapped_column(Integer)


class GangTrainingSession(GangBase):
    __tablename__ = "v64_gang_training_sessions"
    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    gang_id: Mapped[int] = mapped_column(Integer, index=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    started_at: Mapped[int] = mapped_column(Integer)
    finished_at: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")


class GangTrainingActive(GangBase):
    __tablename__ = "v64_gang_training_active"
    account_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True)
    started_at: Mapped[int] = mapped_column(Integer)


class RankChange(BaseModel):
    target_account_id: int = Field(gt=0)
    rank: str
    reason: str = Field(min_length=5, max_length=300)


class MemberInviteInput(BaseModel):
    account_id: int = Field(gt=0)


class LeadershipTransferInput(BaseModel):
    target_account_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=300)


class MemberRemoveInput(BaseModel):
    target_account_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=300)


class LeaderTransferInput(BaseModel):
    target_account_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=300)


class DepositInput(BaseModel):
    amount: int = Field(gt=0, le=1_000_000)
    reference: str = Field(min_length=12, max_length=160)


class PurchaseInput(BaseModel):
    item_key: str = Field(min_length=3, max_length=64)
    reference: str = Field(min_length=12, max_length=160)


class TrainingFinishInput(BaseModel):
    session_id: str = Field(min_length=12, max_length=64)


class StockWithdrawInput(BaseModel):
    item_key: str = Field(min_length=2, max_length=64)
    quantity: int = Field(gt=0, le=100)
    reference: str = Field(min_length=12, max_length=160)

class DiamondSaleInput(BaseModel):
    reference: str = Field(min_length=12, max_length=160)


class CrateOpenInput(BaseModel):
    reference: str = Field(min_length=12, max_length=160)


def assign_room_and_wallet(db, gang_id: int) -> tuple[int, int]:
    """Allocate one unique private room and initialize its shared wallet.

    SQLite claims the first free room with one conditional UPDATE ... RETURNING
    statement. The NOT EXISTS guard makes repeated/concurrent requests for the
    same gang idempotent without mutating ORM room instances. PostgreSQL keeps
    row-level locking with SKIP LOCKED.
    """
    if gang_id <= 0:
        raise HTTPException(422, "Gang ID must be positive")

    _debug_alloc = gang_id <= 3 or 1001 <= gang_id <= 1003
    if _debug_alloc:
        print(f"[V64_ALLOC] pre-detach identity={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.identity_map.values()]} new={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.new]} dirty={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.dirty]}")
    # Detach preloaded GangRoom entities before any later wallet flush.
    # Expiring them is insufficient: a stale ORM snapshot can still be flushed
    # over the Core allocation update and restore NULL ownership.
    for loaded_room in tuple(db.identity_map.values()):
        if isinstance(loaded_room, GangRoom):
            db.expunge(loaded_room)
    if _debug_alloc:
        print(f"[V64_ALLOC] post-detach identity={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.identity_map.values()]} new={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.new]} dirty={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.dirty]}")
    db.flush()
    room = db.execute(
        text("SELECT hq_id, room_no FROM v64_gang_rooms WHERE gang_id=:g"),
        {"g": gang_id},
    ).first()
    room_coordinates = (int(room[0]), int(room[1])) if room is not None else None
    if _debug_alloc: print(f"[V64_ALLOC] start gang={gang_id} existing={room_coordinates}")

    if room_coordinates is None:
        dialect = db.get_bind().dialect.name
        if dialect == "sqlite":
            # Use scalar/Core SQL only. A GangRoom ORM instance retained in the
            # session identity map can later flush stale NULL ownership over a
            # successful allocation when the wallet row is flushed.
            rooms_table = GangRoom.__table__
            for _attempt in range(36):
                candidate_id = db.scalar(
                    select(rooms_table.c.id)
                    .where(rooms_table.c.gang_id.is_(None))
                    .order_by(rooms_table.c.hq_id, rooms_table.c.room_no)
                    .limit(1)
                )
                if candidate_id is None:
                    if _debug_alloc: print(f"[V64_ALLOC] gang={gang_id} no free candidate")
                    break
                if _debug_alloc: print(f"[V64_ALLOC] gang={gang_id} candidate_id={candidate_id}")
                claim = db.execute(
                    rooms_table.update()
                    .where(
                        rooms_table.c.id == candidate_id,
                        rooms_table.c.gang_id.is_(None),
                    )
                    .values(gang_id=gang_id, assigned_at=int(time.time()))
                )
                if _debug_alloc: print(f"[V64_ALLOC] gang={gang_id} rowcount={claim.rowcount}")
                if claim.rowcount == 1:
                    db.expire_all()
                    coordinates = db.execute(
                        select(rooms_table.c.hq_id, rooms_table.c.room_no)
                        .where(
                            rooms_table.c.id == candidate_id,
                            rooms_table.c.gang_id == gang_id,
                        )
                    ).first()
                    if _debug_alloc: print(f"[V64_ALLOC] gang={gang_id} readback={coordinates}")
                    if coordinates is not None:
                        room_coordinates = (int(coordinates[0]), int(coordinates[1]))
                        break
                else:
                    # Another allocator may have claimed this candidate. First
                    # recover this gang's existing assignment (idempotency), then
                    # retry the next free row if it belongs to another gang.
                    existing = db.execute(
                        select(rooms_table.c.hq_id, rooms_table.c.room_no)
                        .where(rooms_table.c.gang_id == gang_id)
                    ).first()
                    if existing is not None:
                        room_coordinates = (int(existing[0]), int(existing[1]))
                        break

            if room_coordinates is None:
                existing = db.execute(
                    select(rooms_table.c.hq_id, rooms_table.c.room_no)
                    .where(rooms_table.c.gang_id == gang_id)
                ).first()
                if existing is not None:
                    room_coordinates = (int(existing[0]), int(existing[1]))
                else:
                    raise HTTPException(409, "All 36 gang rooms are occupied; no duplicate room can be assigned")

        elif dialect == "postgresql":
            candidate = db.scalar(
                select(GangRoom)
                .where(GangRoom.gang_id.is_(None))
                .order_by(GangRoom.hq_id, GangRoom.room_no)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if candidate is not None:
                candidate.gang_id = gang_id
                candidate.assigned_at = int(time.time())
                db.flush()
                room_coordinates = (int(candidate.hq_id), int(candidate.room_no))
            else:
                db.expire_all()
                room = db.scalar(select(GangRoom).where(GangRoom.gang_id == gang_id))
                if room is not None:
                    room_coordinates = (int(room.hq_id), int(room.room_no))
                else:
                    raise HTTPException(409, "All 36 gang rooms are occupied; no duplicate room can be assigned")
        else:
            raise RuntimeError(f"Unsupported gang room allocation dialect: {dialect}")

    wallet = db.get(GangWallet, gang_id)
    if wallet is None:
        legacy = None
        if inspect(db.get_bind()).has_table("v24_gangs"):
            legacy = db.execute(
                text("SELECT treasury FROM v24_gangs WHERE id=:g"),
                {"g": gang_id},
            ).first()
        opening = max(0, int(legacy[0])) if legacy else 0
        wallet = GangWallet(gang_id=gang_id, treasury=opening, diamonds=0, influence=0)
        db.add(wallet)
        if opening:
            db.add(GangLedger(
                gang_id=gang_id,
                actor_account_id=0,
                currency="treasury",
                amount=opening,
                reason="legacy_opening_balance",
                reference=f"legacy-opening:{gang_id}",
                created_at=int(time.time()),
            ))

    if _debug_alloc:
        print(f"[V64_ALLOC] pre-wallet-flush identity={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.identity_map.values()]} new={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.new]} dirty={[(type(obj).__name__, getattr(obj, 'gang_id', None)) for obj in db.dirty]}")
    db.flush()
    if _debug_alloc:
        rows = db.execute(text("SELECT id, hq_id, room_no, gang_id FROM v64_gang_rooms ORDER BY id LIMIT 4")).all()
        print(f"[V64_ALLOC] gang={gang_id} final={room_coordinates} rows={rows}")
    return room_coordinates

def register_v64_gangs(app: FastAPI, engine, SessionLocal, current_account, db_dep, Profile, WalletTransaction) -> None:
    GangBase.metadata.create_all(engine)
    now = lambda: int(time.time())

    def one(db, sql, **params):
        return db.execute(__import__("sqlalchemy").text(sql), params).mappings().first()

    def audit(db, gang_id: int, actor_id: int, action: str, details: str = ""):
        db.add(GangAudit(gang_id=gang_id, actor_account_id=actor_id, action=action,
                         details=details[:500], created_at=now()))

    def membership(db, account_id: int):
        return one(db, """SELECT g.id AS gang_id,g.name,g.tag,g.headquarters_key,m.rank,m.joined_at
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            WHERE m.account_id=:a AND m.active=1""", a=account_id)

    def require_member(db, account_id: int, capability: str | None = None):
        m = membership(db, account_id)
        if not m:
            raise HTTPException(403, "Gang membership required")
        rank = str(m["rank"])
        # Normalize legacy ranks without changing the stored V24 reputation or member data.
        rank = {"officer": "commander", "member": "fighter"}.get(rank, rank)
        if rank not in RANKS:
            rank = "recruit"
        if capability and capability not in CAPABILITIES[rank]:
            raise HTTPException(403, "Gang rank does not grant this capability")
        return m, rank

    def require_hq_location(db, account_id: int, gang_id: int) -> int:
        room = db.scalar(select(GangRoom).where(GangRoom.gang_id == gang_id))
        if room is None:
            raise HTTPException(409, "Gang has no assigned headquarters room")
        position = db.execute(__import__("sqlalchemy").text(
            "SELECT last_x,last_y,last_z FROM profiles WHERE account_id=:a"
        ), {"a": account_id}).mappings().first()
        if position is None:
            raise HTTPException(409, "Authoritative player position is unavailable")
        expected_y = -3150.0 - float(room.hq_id - 1) * 110.0
        if (abs(float(position["last_y"]) - expected_y) > 12.0
                or abs(float(position["last_x"])) > 29.0
                or abs(float(position["last_z"])) > 34.0):
            raise HTTPException(403, "This action is only available inside your assigned gang headquarters")
        return int(room.hq_id)

    def require_training_station(db, account_id: int, gang_id: int):
        room = db.scalar(select(GangRoom).where(GangRoom.gang_id == gang_id))
        if room is None:
            raise HTTPException(409, "Gang has no assigned headquarters room")
        position = db.execute(__import__("sqlalchemy").text(
            "SELECT last_x,last_y,last_z FROM profiles WHERE account_id=:a"
        ), {"a": account_id}).mappings().first()
        if position is None:
            raise HTTPException(409, "Authoritative player position is unavailable")
        room_index = int(room.room_no) - 1
        side = -1.0 if room_index < 3 else 1.0
        row = room_index % 3
        expected_x = side * 14.0
        expected_y = -3150.0 - float(int(room.hq_id) - 1) * 110.0
        expected_z = -15.0 + float(row) * 15.0 + 2.0
        distance_sq = ((float(position["last_x"]) - expected_x) ** 2
                       + (float(position["last_y"]) - expected_y) ** 2
                       + (float(position["last_z"]) - expected_z) ** 2)
        if distance_sq > 6.0 ** 2:
            raise HTTPException(403, "Training is only available at your assigned room's training station")
        return room


    def ensure_wallet(db, gang_id: int):
        if gang_id <= 0:
            raise HTTPException(422, "Gang ID must be positive")
        wallet = db.get(GangWallet, gang_id)
        if wallet is not None:
            return wallet

        # First-time wallet creation can be reached by multiple requests at
        # once. Keep the wallet and its legacy opening ledger entry in one
        # savepoint; the primary/unique constraints elect a single winner.
        try:
            with db.begin_nested():
                wallet = db.get(GangWallet, gang_id)
                if wallet is None:
                    legacy = db.execute(__import__("sqlalchemy").text(
                        "SELECT treasury FROM v24_gangs WHERE id=:g"
                    ), {"g": gang_id}).first()
                    opening = max(0, int(legacy[0])) if legacy else 0
                    wallet = GangWallet(gang_id=gang_id, treasury=opening, diamonds=0, influence=0)
                    db.add(wallet)
                    if opening:
                        db.add(GangLedger(gang_id=gang_id, actor_account_id=0, currency="treasury",
                            amount=opening, reason="legacy_opening_balance",
                            reference=f"legacy-opening:{gang_id}", created_at=now()))
                    db.flush()
        except IntegrityError:
            db.expire_all()
            wallet = db.get(GangWallet, gang_id)
            if wallet is None:
                raise
        return wallet

    def sync_legacy_treasury_once(db, gang_id: int):
        wallet = ensure_wallet(db, gang_id)
        marker_ref = f"legacy-sync:{gang_id}"
        if db.scalar(select(GangLedger.id).where(GangLedger.reference == marker_ref)):
            return wallet
        legacy = db.execute(__import__("sqlalchemy").text(
            "SELECT treasury FROM v24_gangs WHERE id=:g"
        ), {"g": gang_id}).first()
        legacy_balance = max(0, int(legacy[0])) if legacy else 0
        delta = legacy_balance - int(wallet.treasury)
        if delta:
            wallet.treasury = legacy_balance
        db.add(GangLedger(gang_id=gang_id, actor_account_id=0, currency="treasury",
            amount=delta, reason="legacy_treasury_reconciliation",
            reference=marker_ref, created_at=now()))
        return wallet

    def ensure_room(db, gang_id: int):
        # Keep legacy bootstrap and live API allocation on the same atomic path.
        assign_room_and_wallet(db, gang_id)
        room = db.scalar(select(GangRoom).where(GangRoom.gang_id == gang_id))
        if room is None:
            raise HTTPException(409, "Gang room allocation did not persist")
        return room

    with SessionLocal() as seed:
        for hq in range(1, HQ_COUNT + 1):
            for room_no in range(1, ROOMS_PER_HQ + 1):
                if seed.scalar(select(GangRoom.id).where(GangRoom.hq_id == hq, GangRoom.room_no == room_no)) is None:
                    seed.add(GangRoom(hq_id=hq, room_no=room_no, gang_id=None, assigned_at=0))
        seed.commit()
        legacy_ids = seed.execute(__import__("sqlalchemy").text("SELECT id FROM v24_gangs ORDER BY id")).scalars().all()
        for gid in legacy_ids:
            try:
                ensure_room(seed, int(gid))
                sync_legacy_treasury_once(seed, int(gid))
            except HTTPException:
                break
        seed.commit()

    @app.get("/v64/gangs/catalog")
    def gang_catalog():
        return {"ranks": list(RANKS), "capabilities": {k: sorted(v) for k, v in CAPABILITIES.items()},
                "headquarters": HQ_COUNT, "rooms_per_headquarters": ROOMS_PER_HQ,
                "headquarters_layout": HEADQUARTERS_LAYOUT,
                "room_features": ROOM_FEATURES,
                "activity_sites": ACTIVITY_SITES, "shop": SHOP}

    @app.get("/v64/gangs/me")
    def gang_me(account=Depends(current_account), db=Depends(db_dep)):
        m, rank = require_member(db, account.id)
        room = ensure_room(db, int(m["gang_id"]))
        wallet = ensure_wallet(db, int(m["gang_id"]))
        db.commit()
        members = db.execute(__import__("sqlalchemy").text(
            "SELECT account_id,rank,joined_at FROM v24_gang_members WHERE gang_id=:g AND active=1 ORDER BY joined_at"),
            {"g": m["gang_id"]}).mappings().all()
        unlocks = db.scalars(select(GangUnlock.item_key).where(GangUnlock.gang_id == m["gang_id"])).all()
        return {"account_id": account.id, "gang": dict(m), "rank": rank, "capabilities": sorted(CAPABILITIES[rank]),
                "unlocks": list(unlocks),
                "headquarters": room.hq_id, "room": room.room_no,
                "wallet": {"treasury": wallet.treasury, "diamonds": wallet.diamonds, "influence": wallet.influence},
                "members": [dict(x) for x in members]}

    @app.post("/v64/gangs/entry")
    def gang_entry(account=Depends(current_account), db=Depends(db_dep)):
        m, rank = require_member(db, account.id)
        room = ensure_room(db, int(m["gang_id"]))
        pose = db.execute(__import__("sqlalchemy").text(
            "SELECT x,z FROM player_states WHERE account_id=:a"), {"a": account.id}).first()
        if pose is None:
            pose = db.execute(__import__("sqlalchemy").text(
                "SELECT last_x,last_z FROM profiles WHERE account_id=:a"), {"a": account.id}).first()
        if pose is None:
            raise HTTPException(409, "Authoritative player position is unavailable")
        px, pz = float(pose[0]), float(pose[1])
        entrance = HQ_WORLD_POSITIONS.get(int(room.hq_id))
        near_main_entrance = entrance is not None and (
            (px - entrance[0]) ** 2 + (pz - entrance[1]) ** 2 <= HQ_ENTRY_RADIUS_M ** 2
        )
        if not near_main_entrance:
            raise HTTPException(403, "Gang room entry requires proximity to your assigned headquarters entrance")
        # The player is still outside at this point. The client teleports only after this
        # authorization; private-room actions then verify the remote interior coordinates.
        audit(db, int(m["gang_id"]), account.id, "room.entry", f"hq={room.hq_id};room={room.room_no}")
        db.commit()
        # No client-supplied gang id, room number or teleport destination is accepted.
        return {"allowed": True, "gang_id": int(m["gang_id"]), "headquarters": room.hq_id,
                "room": room.room_no, "rank": rank, "safe_zone": True,
                "room_features": ROOM_FEATURES, "entry_point": "main_entrance_only"}

    @app.get("/v64/gangs/top")
    def gang_top(limit: int = 50, db=Depends(db_dep)):
        rows = db.execute(__import__("sqlalchemy").text("""SELECT g.id,g.name,g.tag,w.influence,w.treasury,w.diamonds
            FROM v24_gangs g JOIN v64_gang_wallets w ON w.gang_id=g.id
            ORDER BY w.influence DESC,g.id ASC LIMIT :n"""), {"n": max(1, min(limit, 100))}).mappings().all()
        return {"ranking": [dict(x, position=i + 1) for i, x in enumerate(rows)],
                "ranking_currency": "gang_influence", "reputation_is_not_used": True}

    @app.get("/v64/gangs/boards")
    def gang_boards(limit: int = 20, db=Depends(db_dep)):
        n = max(1, min(limit, 100))
        gang_rows = db.execute(__import__("sqlalchemy").text("""SELECT g.id,g.name,g.tag,w.influence
            FROM v24_gangs g JOIN v64_gang_wallets w ON w.gang_id=g.id
            ORDER BY w.influence DESC,g.id LIMIT :n"""), {"n": n}).mappings().all()
        individual = db.execute(__import__("sqlalchemy").text("""SELECT t.account_id,SUM(t.points) points
            FROM v64_gang_training t GROUP BY t.account_id ORDER BY points DESC,t.account_id LIMIT :n"""), {"n": n}).mappings().all()
        return {"boards": {
            "gangs": [dict(x) for x in gang_rows],
            "individuals": [dict(x) for x in individual],
            "training": [dict(x) for x in individual],
            "money": [dict(x) for x in db.execute(__import__("sqlalchemy").text("SELECT gang_id,treasury AS value FROM v64_gang_wallets ORDER BY treasury DESC LIMIT :n"), {"n": n}).mappings().all()],
            "diamonds": [dict(x) for x in db.execute(__import__("sqlalchemy").text("SELECT gang_id,diamonds AS value FROM v64_gang_wallets ORDER BY diamonds DESC LIMIT :n"), {"n": n}).mappings().all()],
            "smuggling": [], "captures": []},
            "unavailable_sources": ["smuggling telemetry", "public capture event integration"]}

    @app.post("/v64/gangs/treasury/deposit")
    def gang_deposit(data: DepositInput, account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id)
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if profile is None:
            raise HTTPException(404, "Player profile not found")
        existing = db.scalar(select(GangLedger).where(GangLedger.reference == data.reference))
        if existing:
            if (existing.gang_id == int(m["gang_id"]) and existing.actor_account_id == account.id
                    and existing.currency == "treasury" and existing.amount == data.amount
                    and existing.reason == "member_deposit"):
                return {"success": True, "duplicate": True}
            raise HTTPException(409, "Idempotency reference was already used for another transaction")
        require_hq_location(db, account.id, int(m["gang_id"]))
        if int(profile.cash) < data.amount:
            raise HTTPException(400, "Insufficient cash")
        wallet = ensure_wallet(db, int(m["gang_id"]))
        wallet = db.scalar(select(GangWallet).where(GangWallet.gang_id == int(m["gang_id"])).with_for_update())
        profile.cash -= data.amount
        wallet.treasury += data.amount
        db.execute(__import__("sqlalchemy").text(
            "UPDATE v24_gangs SET treasury=treasury+:n WHERE id=:g"
        ), {"n": data.amount, "g": int(m["gang_id"])})
        db.execute(__import__("sqlalchemy").text(
            "INSERT INTO v24_gang_ledger(gang_id,account_id,delta,reason,created_at) "
            "VALUES(:g,:a,:d,'V64 member deposit',:t)"
        ), {"g": int(m["gang_id"]), "a": account.id, "d": data.amount, "t": now()})
        db.add(GangLedger(gang_id=int(m["gang_id"]), actor_account_id=account.id, currency="treasury",
                          amount=data.amount, reason="member_deposit", reference=data.reference, created_at=now()))
        db.add(WalletTransaction(account_id=account.id, amount=-data.amount, kind="gang_treasury", reason="V64 gang deposit"))
        audit(db, int(m["gang_id"]), account.id, "treasury.deposit", str(data.amount))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate deposit reference; transaction was not repeated")
        return {"success": True, "treasury": wallet.treasury}

    @app.post("/v64/gangs/members/invite")
    def gang_member_invite(data: MemberInviteInput, account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id, "members.invite")
        require_hq_location(db, account.id, int(m["gang_id"]))
        if data.account_id == account.id:
            raise HTTPException(400, "You are already a member of this gang")
        target = one(db, "SELECT id FROM accounts WHERE id=:a", a=data.account_id)
        if target is None:
            raise HTTPException(404, "Player account not found")
        if membership(db, data.account_id):
            raise HTTPException(409, "Player already belongs to a gang")
        pending = one(db, """SELECT id FROM v24_gang_invites
            WHERE gang_id=:g AND invitee_id=:a AND status='pending' AND expires_at>:t""",
            g=m["gang_id"], a=data.account_id, t=now())
        if pending:
            raise HTTPException(409, "A valid invitation already exists")
        db.execute(__import__("sqlalchemy").text("""INSERT INTO v24_gang_invites
            (gang_id,inviter_id,invitee_id,expires_at,created_at)
            VALUES(:g,:i,:e,:x,:t)"""),
            {"g":m["gang_id"],"i":account.id,"e":data.account_id,"x":now()+86400,"t":now()})
        audit(db, int(m["gang_id"]), account.id, "member.invite", str(data.account_id))
        db.commit()
        return {"success": True, "invitee_account_id": data.account_id, "expires_in": 86400}

    @app.post("/v64/gangs/leader/transfer")
    def gang_leadership_transfer(data: LeadershipTransferInput, account=Depends(current_account), db=Depends(db_dep)):
        m, actor_rank = require_member(db, account.id, "members.manage")
        require_hq_location(db, account.id, int(m["gang_id"]))
        if actor_rank != "leader" or data.target_account_id == account.id:
            raise HTTPException(403, "Only the current gang leader can transfer leadership to another member")
        target = one(db, """SELECT rank FROM v24_gang_members
            WHERE gang_id=:g AND account_id=:a AND active=1""",
            g=m["gang_id"], a=data.target_account_id)
        if target is None:
            raise HTTPException(404, "Target must be an active member of this gang")
        db.execute(__import__("sqlalchemy").text("""UPDATE v24_gang_members SET rank='deputy'
            WHERE gang_id=:g AND account_id=:a AND active=1"""),
            {"g":m["gang_id"],"a":account.id})
        db.execute(__import__("sqlalchemy").text("""UPDATE v24_gang_members SET rank='leader'
            WHERE gang_id=:g AND account_id=:a AND active=1"""),
            {"g":m["gang_id"],"a":data.target_account_id})
        db.execute(__import__("sqlalchemy").text(
            "UPDATE v24_gangs SET owner_account_id=:a WHERE id=:g"),
            {"a":data.target_account_id,"g":m["gang_id"]})
        audit(db, int(m["gang_id"]), account.id, "leadership.transfer",
              f"{account.id}->{data.target_account_id};{data.reason}")
        db.commit()
        return {"success": True, "previous_leader": account.id,
                "new_leader": data.target_account_id}

    @app.post("/v64/gangs/members/rank")
    def gang_rank_change(data: RankChange, account=Depends(current_account), db=Depends(db_dep)):
        m, actor_rank = require_member(db, account.id, "members.manage")
        if data.rank not in RANKS or data.target_account_id == account.id:
            raise HTTPException(400, "Invalid rank change")
        target = one(db, "SELECT rank FROM v24_gang_members WHERE gang_id=:g AND account_id=:a AND active=1",
                     g=m["gang_id"], a=data.target_account_id)
        if not target:
            raise HTTPException(404, "Gang member not found")
        old_rank = {"officer": "commander", "member": "fighter"}.get(str(target["rank"]), str(target["rank"]))
        if RANKS.index(actor_rank) >= RANKS.index(old_rank):
            raise HTTPException(403, "You cannot change an equal- or higher-ranked member")
        if RANKS.index(data.rank) <= RANKS.index(actor_rank):
            raise HTTPException(403, "You cannot grant your own or higher authority")
        if data.rank == "leader":
            raise HTTPException(403, "Leader ownership transfer requires a separate audited workflow")
        require_hq_location(db, account.id, int(m["gang_id"]))
        db.execute(__import__("sqlalchemy").text("UPDATE v24_gang_members SET rank=:r WHERE gang_id=:g AND account_id=:a"),
                   {"r": data.rank, "g": m["gang_id"], "a": data.target_account_id})
        audit(db, int(m["gang_id"]), account.id, "member.rank_change", f"{data.target_account_id}:{old_rank}->{data.rank};{data.reason}")
        db.commit()
        return {"success": True, "account_id": data.target_account_id, "rank": data.rank}

    @app.post("/v64/gangs/members/remove")
    def gang_member_remove(data: MemberRemoveInput, account=Depends(current_account), db=Depends(db_dep)):
        m, actor_rank = require_member(db, account.id, "members.manage")
        require_hq_location(db, account.id, int(m["gang_id"]))
        if data.target_account_id == account.id:
            raise HTTPException(400, "You cannot remove yourself through this action")
        target = one(db, "SELECT rank FROM v24_gang_members WHERE gang_id=:g AND account_id=:a AND active=1",
                     g=m["gang_id"], a=data.target_account_id)
        if target is None:
            raise HTTPException(404, "Active gang member not found")
        old_rank = {"officer": "commander", "member": "fighter"}.get(str(target["rank"]), str(target["rank"]))
        if old_rank not in RANKS or RANKS.index(actor_rank) >= RANKS.index(old_rank):
            raise HTTPException(403, "You cannot remove an equal- or higher-ranked member")
        db.execute(__import__("sqlalchemy").text(
            "UPDATE v24_gang_members SET active=0 WHERE gang_id=:g AND account_id=:a AND active=1"),
            {"g": m["gang_id"], "a": data.target_account_id})
        audit(db, int(m["gang_id"]), account.id, "member.remove",
              f"{data.target_account_id}:{old_rank};{data.reason}")
        db.commit()
        return {"success": True, "removed_account_id": data.target_account_id}

    @app.get("/v64/gangs/shop")
    def gang_shop(account=Depends(current_account), db=Depends(db_dep)):
        m, rank = require_member(db, account.id)
        wallet = ensure_wallet(db, int(m["gang_id"]))
        unlocked = db.scalars(select(GangUnlock.item_key).where(GangUnlock.gang_id == m["gang_id"])).all()
        db.commit()
        return {"items": [{**{"item_key": k}, **v, "unlocked": k in unlocked} for k, v in SHOP.items()],
                "balances": {"treasury": wallet.treasury, "diamonds": wallet.diamonds, "influence": wallet.influence},
                "can_purchase": "shop.purchase" in CAPABILITIES[rank]}

    @app.post("/v64/gangs/shop/purchase")
    def gang_purchase(data: PurchaseInput, account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id, "shop.purchase")
        item = SHOP.get(data.item_key)
        if item is None:
            raise HTTPException(404, "Unknown gang shop item")
        existing = db.scalar(select(GangLedger).where(GangLedger.reference == data.reference))
        if existing:
            if (existing.gang_id == int(m["gang_id"]) and existing.actor_account_id == account.id
                    and existing.reason == "shop_purchase:" + data.item_key):
                return {"success": True, "duplicate": True, "item_key": data.item_key}
            raise HTTPException(409, "Idempotency reference was already used for another purchase")
        require_hq_location(db, account.id, int(m["gang_id"]))
        wallet = ensure_wallet(db, int(m["gang_id"]))
        wallet = db.scalar(select(GangWallet).where(GangWallet.gang_id == int(m["gang_id"])).with_for_update())
        is_stock_item = "stock_item" in item
        prior = db.scalar(select(GangUnlock.id).where(GangUnlock.gang_id == m["gang_id"], GangUnlock.item_key == data.item_key))
        if prior and not is_stock_item:
            raise HTTPException(409, "Item already unlocked")
        field = item["currency"]
        balance_field = "treasury" if field == "treasury" else field
        if getattr(wallet, balance_field) < item["cost"]:
            raise HTTPException(400, "Insufficient gang balance")
        setattr(wallet, balance_field, getattr(wallet, balance_field) - item["cost"])
        if field == "treasury":
            mirrored = db.execute(__import__("sqlalchemy").text(
                "UPDATE v24_gangs SET treasury=treasury-:n WHERE id=:g AND treasury>=:n"
            ), {"n": item["cost"], "g": int(m["gang_id"])})
            if mirrored.rowcount != 1:
                db.rollback()
                raise HTTPException(409, "Legacy treasury mirror is out of sync; purchase cancelled")
            db.execute(__import__("sqlalchemy").text(
                "INSERT INTO v24_gang_ledger(gang_id,account_id,delta,reason,created_at) "
                "VALUES(:g,:a,:d,:r,:t)"
            ), {"g": int(m["gang_id"]), "a": account.id, "d": -item["cost"],
                "r": "V64 gang shop:" + data.item_key, "t": now()})
        if is_stock_item:
            stock_key = str(item["stock_item"])
            stock = db.scalar(select(GangStock).where(
                GangStock.gang_id == int(m["gang_id"]), GangStock.item_key == stock_key
            ).with_for_update())
            if stock is None:
                stock = GangStock(gang_id=int(m["gang_id"]), item_key=stock_key, quantity=0, updated_at=now())
                db.add(stock)
            stock.quantity += int(item.get("stock_quantity", 1))
            stock.updated_at = now()
        else:
            db.add(GangUnlock(gang_id=int(m["gang_id"]), item_key=data.item_key, purchased_by=account.id, purchased_at=now()))
        db.add(GangLedger(gang_id=int(m["gang_id"]), actor_account_id=account.id, currency=field,
                          amount=-item["cost"], reason="shop_purchase:" + data.item_key,
                          reference=data.reference, created_at=now()))
        audit(db, int(m["gang_id"]), account.id, "shop.purchase", data.item_key)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate purchase reference; transaction was not repeated")
        return {"success": True, "item_key": data.item_key, "currency": field, "spent": item["cost"]}

    @app.get("/v64/gangs/stock")
    def gang_stock(account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id)
        rows = db.scalars(select(GangStock).where(GangStock.gang_id == int(m["gang_id"]))
                          .order_by(GangStock.item_key)).all()
        return {"stock": [{"item_key": row.item_key, "quantity": row.quantity,
                           "updated_at": row.updated_at} for row in rows]}

    @app.post("/v64/gangs/stock/withdraw")
    def gang_stock_withdraw(data: StockWithdrawInput, account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id, "stock.withdraw")
        gang_id = int(m["gang_id"])
        existing = db.scalar(select(GangStockWithdrawal).where(
            GangStockWithdrawal.reference == data.reference))
        if existing:
            if (existing.gang_id == gang_id and existing.account_id == account.id
                    and existing.item_key == data.item_key and existing.quantity == data.quantity):
                return {"success": True, "duplicate": True, "item_key": data.item_key,
                        "quantity": data.quantity}
            raise HTTPException(409, "Idempotency reference was already used for another withdrawal")
        require_hq_location(db, account.id, gang_id)
        # A conditional SQL update prevents two different concurrent requests from
        # withdrawing the same final stock units, including on SQLite deployments.
        changed = db.execute(__import__("sqlalchemy").text(
            """UPDATE v64_gang_stock SET quantity=quantity-:q,updated_at=:t
               WHERE gang_id=:g AND item_key=:i AND quantity>=:q"""
        ), {"q": data.quantity, "t": now(), "g": gang_id, "i": data.item_key})
        if changed.rowcount != 1:
            raise HTTPException(409, "Insufficient gang stock")
        if data.item_key in ("smg_ammo", "rifle_ammo"):
            weapon_id = "smg" if data.item_key == "smg_ammo" else "rifle"
            loadout = db.execute(__import__("sqlalchemy").text(
                "SELECT reserve_ammo FROM v24_loadouts WHERE account_id=:a AND weapon_id=:w"
            ), {"a": account.id, "w": weapon_id}).first()
            if loadout is None:
                raise HTTPException(409, "Equip the matching weapon before withdrawing its ammunition")
            if int(loadout[0]) + data.quantity > 1000:
                raise HTTPException(409, "Weapon reserve ammunition capacity would be exceeded")
            db.execute(__import__("sqlalchemy").text(
                "UPDATE v24_loadouts SET reserve_ammo=reserve_ammo+:q,updated_at=:t WHERE account_id=:a AND weapon_id=:w"
            ), {"q": data.quantity, "t": now(), "a": account.id, "w": weapon_id})
        else:
            row = db.execute(__import__("sqlalchemy").text(
                "SELECT id FROM player_inventory WHERE account_id=:a AND item_id=:i LIMIT 1"
            ), {"a": account.id, "i": data.item_key}).first()
            if row:
                db.execute(__import__("sqlalchemy").text(
                    "UPDATE player_inventory SET quantity=quantity+:q WHERE id=:id"
                ), {"q": data.quantity, "id": row[0]})
            else:
                db.execute(__import__("sqlalchemy").text(
                    "INSERT INTO player_inventory(account_id,item_id,quantity) VALUES(:a,:i,:q)"
                ), {"a": account.id, "i": data.item_key, "q": data.quantity})
        db.add(GangStockWithdrawal(reference=data.reference, gang_id=gang_id,
            account_id=account.id, item_key=data.item_key, quantity=data.quantity, created_at=now()))
        db.add(GangLedger(gang_id=gang_id, actor_account_id=account.id,
            currency="stock", amount=-data.quantity, reason="stock_withdraw:" + data.item_key,
            reference="stock-withdraw:" + data.reference, created_at=now()))
        audit(db, gang_id, account.id, "stock.withdraw",
              f"{data.item_key}:{data.quantity};ref={data.reference}")
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate withdrawal reference; stock was not withdrawn twice")
        remaining = db.execute(__import__("sqlalchemy").text(
            "SELECT quantity FROM v64_gang_stock WHERE gang_id=:g AND item_key=:i"
        ), {"g": gang_id, "i": data.item_key}).scalar_one()
        return {"success": True, "item_key": data.item_key, "quantity": data.quantity,
                "remaining_stock": int(remaining)}

    @app.post("/v64/gangs/crates/diamond/open")
    def gang_open_diamond_crate(data: CrateOpenInput, account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id)
        gang_id = int(m["gang_id"])
        existing = db.scalar(select(GangCrateEvent).where(GangCrateEvent.reference == data.reference))
        if existing:
            if existing.gang_id == gang_id and existing.account_id == account.id:
                return {"success": True, "duplicate": True,
                        "reward_item": existing.reward_item, "quantity": existing.quantity}
            raise HTTPException(409, "Crate reference was already used by another transaction")
        require_hq_location(db, account.id, gang_id)
        changed = db.execute(__import__("sqlalchemy").text(
            "UPDATE v64_gang_stock SET quantity=quantity-1,updated_at=:t "
            "WHERE gang_id=:g AND item_key='diamond_crate' AND quantity>=1"
        ), {"t": now(), "g": gang_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "No diamond crate is available in the gang stock")
        # Secret server-side loot roll: 60% four, 30% six, 10% ten raw diamonds.
        roll = secrets.randbelow(100)
        amount = 4 if roll < 60 else (6 if roll < 90 else 10)
        raw = db.execute(__import__("sqlalchemy").text(
            "SELECT id FROM player_inventory WHERE account_id=:a AND item_id='raw_diamond' LIMIT 1"
        ), {"a": account.id}).first()
        if raw:
            db.execute(__import__("sqlalchemy").text(
                "UPDATE player_inventory SET quantity=quantity+:q WHERE id=:id"
            ), {"q": amount, "id": raw[0]})
        else:
            db.execute(__import__("sqlalchemy").text(
                "INSERT INTO player_inventory(account_id,item_id,quantity) VALUES(:a,'raw_diamond',:q)"
            ), {"a": account.id, "q": amount})
        db.add(GangCrateEvent(reference=data.reference, gang_id=gang_id, account_id=account.id,
                              reward_item="raw_diamond", quantity=amount, created_at=now()))
        audit(db, gang_id, account.id, "diamond_crate.open", f"raw_diamond:{amount}")
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate crate opening; reward was not granted twice")
        return {"success": True, "reward_item": "raw_diamond", "quantity": amount,
                "sale_location": "smuggling_route_buyer"}

    @app.post("/v64/gangs/diamonds/sell")
    def gang_sell_raw_diamonds(data: DiamondSaleInput, account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id)
        gang_id = int(m["gang_id"])
        existing = db.scalar(select(GangLedger).where(GangLedger.reference == data.reference))
        if existing:
            if (existing.gang_id == gang_id and existing.actor_account_id == account.id
                    and existing.currency == "diamonds" and existing.reason == "raw_diamond_sale"):
                return {"success": True, "duplicate": True, "raw_diamonds_sold": abs(existing.amount) // 2,
                        "diamonds_earned": abs(existing.amount)}
            raise HTTPException(409, "Idempotency reference was already used for another transaction")
        # The dangerous smuggling NPC is fixed at the server-owned site coordinates.
        position = db.execute(__import__("sqlalchemy").text(
            "SELECT x,z FROM player_states WHERE account_id=:a"
        ), {"a": account.id}).first()
        if position is None:
            raise HTTPException(409, "Current authoritative player position is unavailable")
        buyer_x, buyer_z = DIAMOND_BUYER_POSITION
        distance_sq = (float(position[0]) - buyer_x) ** 2 + (float(position[1]) - buyer_z) ** 2
        if distance_sq > 15.0 ** 2:
            raise HTTPException(403, "Raw diamonds can only be sold to the smuggling-route buyer")
        raw = db.execute(__import__("sqlalchemy").text(
            "SELECT id,quantity FROM player_inventory WHERE account_id=:a AND item_id='raw_diamond' LIMIT 1"
        ), {"a": account.id}).first()
        if raw is None or int(raw[1]) <= 0:
            raise HTTPException(409, "No raw diamonds are available to sell")
        sold = min(50, int(raw[1]))
        earned = sold * 2
        consumed = db.execute(__import__("sqlalchemy").text(
            "UPDATE player_inventory SET quantity=quantity-:q WHERE id=:id AND quantity>=:q"
        ), {"q": sold, "id": raw[0]})
        if consumed.rowcount != 1:
            raise HTTPException(409, "Raw diamond inventory changed; refresh and retry")
        db.execute(__import__("sqlalchemy").text(
            "DELETE FROM player_inventory WHERE id=:id AND quantity<=0"
        ), {"id": raw[0]})
        wallet = ensure_wallet(db, gang_id)
        wallet = db.scalar(select(GangWallet).where(GangWallet.gang_id == gang_id).with_for_update())
        wallet.diamonds += earned
        db.add(GangLedger(gang_id=gang_id, actor_account_id=account.id, currency="diamonds",
            amount=earned, reason="raw_diamond_sale", reference=data.reference, created_at=now()))
        audit(db, gang_id, account.id, "diamonds.raw_sale", f"raw={sold};diamonds={earned}")
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate diamond sale reference; sale was not repeated")
        return {"success": True, "raw_diamonds_sold": sold, "diamonds_earned": earned,
                "gang_diamonds": wallet.diamonds}

    @app.get("/v64/gangs/ledger")
    def gang_ledger(account=Depends(current_account), db=Depends(db_dep), limit: int = 50):
        m, _ = require_member(db, account.id)
        rows = db.scalars(select(GangLedger).where(GangLedger.gang_id == m["gang_id"])
                          .order_by(GangLedger.id.desc()).limit(max(1, min(limit, 100)))).all()
        return [{"currency": x.currency, "amount": x.amount, "reason": x.reason, "reference": x.reference,
                 "actor_account_id": x.actor_account_id, "created_at": x.created_at} for x in rows]

    @app.post("/v64/gangs/training/start")
    def gang_training_start(account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id, "training.participate")
        require_training_station(db, account.id, int(m["gang_id"]))
        active = db.get(GangTrainingActive, account.id)
        if active:
            old_session = db.get(GangTrainingSession, active.session_id)
            if old_session and old_session.status == "active" and now() - old_session.started_at <= 3600:
                raise HTTPException(409, "A training session is already active")
            if old_session and old_session.status == "active":
                old_session.status = "expired"
                old_session.finished_at = now()
            db.delete(active)
            db.flush()
        session_id = secrets_token()
        started_at = now()
        db.add(GangTrainingActive(account_id=account.id, session_id=session_id, started_at=started_at))
        db.add(GangTrainingSession(session_id=session_id, gang_id=int(m["gang_id"]),
                                   account_id=account.id, started_at=started_at, status="active"))
        audit(db, int(m["gang_id"]), account.id, "training.start", session_id)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "A training session is already active")
        return {"success": True, "session_id": session_id, "started_at": started_at,
                "minimum_seconds": 30, "daily_points_cap": 20}

    @app.post("/v64/gangs/training/finish")
    def gang_training_finish(data: TrainingFinishInput, account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id, "training.participate")
        session = db.scalar(select(GangTrainingSession).where(
            GangTrainingSession.session_id == data.session_id,
            GangTrainingSession.account_id == account.id,
            GangTrainingSession.gang_id == m["gang_id"]
        ).with_for_update())
        if session is None:
            raise HTTPException(404, "Training session not found")
        if session.status == "completed":
            return {"success": True, "duplicate": True}
        require_training_station(db, account.id, int(m["gang_id"]))
        elapsed = max(0, now() - session.started_at)
        if elapsed < 30:
            raise HTTPException(409, "Complete at least 30 seconds of server-timed training")
        if elapsed > 3600:
            session.status = "expired"
            session.finished_at = now()
            active = db.get(GangTrainingActive, account.id)
            if active and active.session_id == session.session_id:
                db.delete(active)
            db.commit()
            raise HTTPException(409, "Training session expired")

        # Claim the session with a conditional database write. FOR UPDATE is
        # ignored by SQLite, so it cannot by itself prevent two finish requests
        # from awarding the same session concurrently.
        claimed = db.execute(
            update(GangTrainingSession)
            .where(
                GangTrainingSession.session_id == data.session_id,
                GangTrainingSession.account_id == account.id,
                GangTrainingSession.gang_id == int(m["gang_id"]),
                GangTrainingSession.status == "active",
            )
            .values(status="processing")
            .execution_options(synchronize_session=False)
        )
        if claimed.rowcount != 1:
            db.expire_all()
            latest = db.get(GangTrainingSession, data.session_id)
            if latest is not None and latest.account_id == account.id and latest.gang_id == int(m["gang_id"]) and latest.status == "completed":
                return {"success": True, "duplicate": True}
            raise HTTPException(409, "Training session is already being completed or is no longer active")

        db.expire(session)
        day_key = datetime.fromtimestamp(now(), timezone.utc).astimezone(GAME_TZ).date().isoformat()
        daily = db.scalar(select(GangTraining).where(
            GangTraining.account_id == account.id, GangTraining.day_key == day_key
        ).with_for_update())
        if daily is None:
            daily = GangTraining(gang_id=int(m["gang_id"]), account_id=account.id,
                                 day_key=day_key, seconds=0, points=0, created_at=now())
            db.add(daily)
            db.flush()
        if daily.gang_id != int(m["gang_id"]):
            raise HTTPException(409, "Daily training record belongs to a previous gang")
        try:
            points, influence = calculate_training_award(elapsed, daily.points)
        except ValueError:
            raise HTTPException(409, "Training session is too short")
        daily.seconds += min(elapsed, 900)
        daily.points += points
        session.status = "completed"
        session.finished_at = now()
        active = db.get(GangTrainingActive, account.id)
        if active and active.session_id == session.session_id:
            db.delete(active)
        wallet = ensure_wallet(db, int(m["gang_id"]))
        wallet = db.scalar(select(GangWallet).where(GangWallet.gang_id == int(m["gang_id"])).with_for_update())
        if influence:
            wallet.influence += influence
            reference = "training:" + session.session_id
            db.add(GangLedger(gang_id=int(m["gang_id"]), actor_account_id=account.id,
                currency="influence", amount=influence, reason="training_threshold",
                reference=reference, created_at=now()))
        audit(db, int(m["gang_id"]), account.id, "training.finish",
              f"session={session.session_id};seconds={elapsed};points={points};influence={influence}")
        db.commit()
        return {"success": True, "seconds": elapsed, "points_earned": points,
                "daily_points": daily.points, "daily_points_remaining": max(0, 20 - daily.points),
                "gang_influence_earned": influence, "gang_influence": wallet.influence}

    @app.get("/v64/gangs/training/me")
    def gang_training_me(account=Depends(current_account), db=Depends(db_dep)):
        m, _ = require_member(db, account.id)
        day_key = datetime.fromtimestamp(now(), timezone.utc).astimezone(GAME_TZ).date().isoformat()
        daily = db.scalar(select(GangTraining).where(
            GangTraining.account_id == account.id, GangTraining.day_key == day_key
        ))
        return {"day": day_key, "seconds": daily.seconds if daily else 0,
                "points": daily.points if daily else 0,
                "points_remaining": max(0, 20 - (daily.points if daily else 0)),
                "activity_sites": ACTIVITY_SITES}

    @app.get("/v64/gangs/activity-sites")
    def gang_activity_sites(account=Depends(current_account), db=Depends(db_dep)):
        require_member(db, account.id)
        # These PvE sites are separate keys and never alias the three public capture areas.
        return {"sites": ACTIVITY_SITES, "public_capture_keys": ["mountain", "city", "port"],
                "independent_from_public_capture": True}


def calculate_training_award(elapsed_seconds: int, previous_daily_points: int) -> tuple[int, int]:
    """Bound a timed training session and award influence only on each 5-point threshold."""
    if elapsed_seconds < 30:
        raise ValueError("Training session is too short")
    raw_points = min(15, max(1, int(elapsed_seconds) // 60))
    earned_points = min(raw_points, max(0, 20 - int(previous_daily_points)))
    influence = ((int(previous_daily_points) + earned_points) // 5) - (int(previous_daily_points) // 5)
    return earned_points, influence


def secrets_token() -> str:
    import secrets
    return secrets.token_hex(16)
