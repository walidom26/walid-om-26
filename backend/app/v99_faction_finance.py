"""V99 faction treasury, procurement and stock custody.

All mutations are server-authoritative, scoped to the active game server and
written to an append-only ledger. No faction receives free starting money.
"""
from __future__ import annotations

import time
import secrets
from datetime import datetime, timezone
from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import (
    Column, Integer, String, Table, UniqueConstraint, and_, select, update,
    func, text,
)
from sqlalchemy.exc import IntegrityError


CORE_FACTIONS = {"police", "army", "republican_guard", "ems"}
ADMIN_ROLES = {"owner", "administrator", "senior_admin"}
ITEM_CATALOG = {
    "medical_kit": {"name_ar": "حقيبة إسعاف", "min_rank": 1, "max_issue": 2},
    "bandage": {"name_ar": "ضماد طبي", "min_rank": 1, "max_issue": 5},
    "medicine": {"name_ar": "أدوية", "min_rank": 4, "max_issue": 3},
    "radio_battery": {"name_ar": "بطارية لاسلكي", "min_rank": 1, "max_issue": 2},
    "uniform_kit": {"name_ar": "مستلزمات الزي", "min_rank": 1, "max_issue": 1},
    "vehicle_repair_kit": {"name_ar": "عدة صيانة مركبة", "min_rank": 3, "max_issue": 1},
    "training_supply": {"name_ar": "مستلزمات تدريب", "min_rank": 1, "max_issue": 3},
}
MAX_UNIT_PRICE = 5_000_000
MAX_REQUEST_QUANTITY = 100


class ProcurementIn(BaseModel):
    item_key: str = Field(min_length=3, max_length=48)
    quantity: int = Field(ge=1, le=MAX_REQUEST_QUANTITY)
    unit_price: int = Field(ge=1, le=MAX_UNIT_PRICE)
    reason: str = Field(min_length=8, max_length=300)
    idempotency_key: str = Field(min_length=16, max_length=96)


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(min_length=8, max_length=300)


class IssueIn(BaseModel):
    item_key: str = Field(min_length=3, max_length=48)
    quantity: int = Field(ge=1, le=10)
    reason: str = Field(min_length=5, max_length=200)
    idempotency_key: str = Field(min_length=16, max_length=96)


class FundIn(BaseModel):
    faction_id: str = Field(pattern="^(police|army|republican_guard|ems)$")
    amount: int = Field(gt=0, le=100_000_000)
    reason: str = Field(min_length=12, max_length=300)
    reference: str = Field(min_length=6, max_length=80)


class FleetExpenseIn(BaseModel):
    action: str = Field(pattern="^(refuel|repair)$")
    lease_id: int = Field(gt=0)
    idempotency_key: str = Field(min_length=16, max_length=96)
    reason: str = Field(min_length=8, max_length=200)


class BusinessContractOfferIn(BaseModel):
    business_id: int = Field(gt=0)
    faction_id: str = Field(pattern="^(police|army|republican_guard|ems)$")
    amount: int = Field(gt=0, le=20_000_000)
    title: str = Field(min_length=5, max_length=100)
    details: str = Field(min_length=12, max_length=500)
    idempotency_key: str = Field(min_length=16, max_length=96)


class BusinessContractDecisionIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = Field(min_length=8, max_length=300)


def register_v99_faction_finance(app, ns):
    Account = ns["Account"]
    FactionMembership = ns["FactionMembership"]
    PlayerItem = ns["PlayerItem"]
    WalletTransaction = ns["WalletTransaction"]
    current_account = ns["current_account"]
    db_dep = ns["db_dep"]
    write_db_dep = ns.get("serialized_write_db_dep", db_dep)
    engine = ns["engine"]
    metadata = Account.metadata

    treasury = Table(
        "v99_faction_treasury", metadata,
        Column("id", Integer, primary_key=True),
        Column("server_id", String(40), nullable=False),
        Column("faction_id", String(32), nullable=False),
        Column("balance", Integer, nullable=False, default=0),
        Column("updated_at", Integer, nullable=False),
        UniqueConstraint("server_id", "faction_id", name="uq_v99_treasury_server_faction"),
    )
    inventory = Table(
        "v99_faction_inventory", metadata,
        Column("id", Integer, primary_key=True),
        Column("server_id", String(40), nullable=False),
        Column("faction_id", String(32), nullable=False),
        Column("item_key", String(48), nullable=False),
        Column("quantity", Integer, nullable=False, default=0),
        Column("updated_at", Integer, nullable=False),
        UniqueConstraint("server_id", "faction_id", "item_key", name="uq_v99_stock_item"),
    )
    requests = Table(
        "v99_procurement_requests", metadata,
        Column("id", Integer, primary_key=True),
        Column("server_id", String(40), nullable=False),
        Column("faction_id", String(32), nullable=False),
        Column("requester_id", Integer, nullable=False),
        Column("approver_id", Integer, nullable=True),
        Column("item_key", String(48), nullable=False),
        Column("quantity", Integer, nullable=False),
        Column("unit_price", Integer, nullable=False),
        Column("total_price", Integer, nullable=False),
        Column("reason", String(300), nullable=False),
        Column("status", String(16), nullable=False, default="pending"),
        Column("idempotency_key", String(96), nullable=False),
        Column("created_at", Integer, nullable=False),
        Column("decided_at", Integer, nullable=False, default=0),
        UniqueConstraint("server_id", "faction_id", "requester_id", "idempotency_key", name="uq_v99_procurement_idempotency"),
    )
    ledger = Table(
        "v99_faction_finance_ledger", metadata,
        Column("id", Integer, primary_key=True),
        Column("server_id", String(40), nullable=False, index=True),
        Column("faction_id", String(32), nullable=False, index=True),
        Column("actor_id", Integer, nullable=False, index=True),
        Column("event_key", String(32), nullable=False),
        Column("amount", Integer, nullable=False, default=0),
        Column("item_key", String(48), nullable=False, default=""),
        Column("quantity", Integer, nullable=False, default=0),
        Column("reference", String(96), nullable=False, unique=True),
        Column("reason", String(300), nullable=False),
        Column("created_at", Integer, nullable=False),
    )

    contracts = Table(
        "v99_business_faction_contracts", metadata,
        Column("id", Integer, primary_key=True),
        Column("server_id", String(40), nullable=False),
        Column("faction_id", String(32), nullable=False),
        Column("business_id", Integer, nullable=False),
        Column("business_owner_id", Integer, nullable=False),
        Column("requester_id", Integer, nullable=False),
        Column("approver_id", Integer, nullable=True),
        Column("confirmer_id", Integer, nullable=True),
        Column("amount", Integer, nullable=False),
        Column("title", String(100), nullable=False),
        Column("details", String(500), nullable=False),
        Column("reason", String(300), nullable=False, default=""),
        Column("status", String(16), nullable=False, default="pending"),
        Column("idempotency_key", String(96), nullable=False),
        Column("created_at", Integer, nullable=False),
        Column("updated_at", Integer, nullable=False),
        UniqueConstraint("server_id", "faction_id", "business_id", "idempotency_key",
                         name="uq_v99_business_contract_idempotency"),
    )

    metadata.create_all(engine, tables=[treasury, inventory, requests, ledger, contracts])

    def member_context(account, db, *, duty=False, minimum_rank=0):
        member = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        if not member or member.faction_id not in CORE_FACTIONS:
            raise HTTPException(403, "عضوية أحد الفصائل الأربعة مطلوبة")
        if member.rank - 1 < minimum_rank:
            raise HTTPException(403, "رتبتك لا تسمح بهذه العملية")
        if duty and not member.on_duty:
            raise HTTPException(403, "يجب تسجيل الحضور قبل تنفيذ العملية")
        return member

    def lock_actor(db, account):
        # Serialize duplicate submissions by the same account on PostgreSQL as well as SQLite.
        db.execute(select(Account.id).where(Account.id == account.id).with_for_update()).first()

    def get_treasury(db, account, faction_id):
        row = db.execute(select(treasury).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == faction_id,
        ).with_for_update()).mappings().first()
        if row:
            return row
        now = int(time.time())
        # The unique (server_id, faction_id) key serializes first-use creation.
        # SQLite and PostgreSQL both support this targeted conflict-safe insert.
        db.execute(text("""INSERT INTO v99_faction_treasury
            (server_id,faction_id,balance,updated_at)
            VALUES(:server,:faction,0,:now)
            ON CONFLICT(server_id,faction_id) DO NOTHING"""), {
                "server": account.server_id, "faction": faction_id, "now": now,
            })
        return db.execute(select(treasury).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == faction_id,
        ).with_for_update()).mappings().one()

    def add_ledger(db, account, faction_id, event_key, amount, item_key, quantity, reference, reason):
        db.execute(ledger.insert().values(
            server_id=account.server_id, faction_id=faction_id,
            actor_id=account.id, event_key=event_key, amount=amount,
            item_key=item_key or "", quantity=quantity,
            reference=reference, reason=reason.strip()[:300], created_at=int(time.time()),
        ))

    def charge_faction_payroll(db, account, faction_id, amount, reference, reason):
        """Debit salary from the faction treasury in the caller's payroll transaction."""
        wallet = get_treasury(db, account, faction_id)
        if int(wallet["balance"]) < int(amount):
            return False
        now = int(time.time())
        changed = db.execute(update(treasury).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == faction_id,
            treasury.c.balance >= int(amount),
        ).values(balance=treasury.c.balance - int(amount), updated_at=now))
        if changed.rowcount != 1:
            return False
        add_ledger(db, account, faction_id, "faction_salary", -int(amount),
                   "", 1, reference, reason)
        return True

    # main.py calls this inside its existing atomic salary + XP transaction.
    ns["v99_charge_faction_payroll"] = charge_faction_payroll

    @app.get("/v99/factions/finance/overview")
    def v99_finance_overview(account=Depends(current_account), db=Depends(db_dep)):
        member = member_context(account, db)
        treasury_row = db.execute(select(treasury.c.balance).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == member.faction_id,
        )).first()
        balance = int(treasury_row.balance) if treasury_row else 0
        stock = db.execute(select(inventory).where(
            inventory.c.server_id == account.server_id,
            inventory.c.faction_id == member.faction_id,
            inventory.c.quantity > 0,
        ).order_by(inventory.c.item_key.asc())).mappings().all()
        pending = db.execute(select(func.count()).select_from(requests).where(
            requests.c.server_id == account.server_id,
            requests.c.faction_id == member.faction_id,
            requests.c.status == "pending",
        )).scalar_one()
        payroll_since = datetime.fromtimestamp(time.time() - 30 * 86400, timezone.utc)
        payroll_row = db.execute(select(
            func.coalesce(func.sum(WalletTransaction.amount), 0),
            func.count(WalletTransaction.id),
        ).join(Account, Account.id == WalletTransaction.account_id).where(
            Account.server_id == account.server_id,
            WalletTransaction.kind == "faction_salary",
            WalletTransaction.reason.like(f"{member.faction_id}:rank_%"),
            WalletTransaction.created_at >= payroll_since,
        )).one()
        fleet_since = int(time.time()) - 30 * 86400
        fleet_row = db.execute(select(
            func.coalesce(func.sum(ledger.c.amount), 0),
            func.count(ledger.c.id),
        ).where(
            ledger.c.server_id == account.server_id,
            ledger.c.faction_id == member.faction_id,
            ledger.c.event_key.in_(("fleet_refuel", "fleet_repair")),
            ledger.c.created_at >= fleet_since,
        )).one()
        return {
            "version": "V99", "faction_id": member.faction_id,
            "balance": int(balance), "pending_requests": int(pending),
            "payroll_expense_30d": int(payroll_row[0] or 0),
            "payroll_payments_30d": int(payroll_row[1] or 0),
            "fleet_expense_30d": abs(int(fleet_row[0] or 0)),
            "fleet_service_events_30d": int(fleet_row[1] or 0),
            "can_request": bool(member.on_duty and int(member.rank) - 1 >= 2),
            "can_issue": bool(member.on_duty),
            "inventory": [{
                "item_key": row["item_key"],
                "name_ar": ITEM_CATALOG.get(row["item_key"], {}).get("name_ar", row["item_key"]),
                "quantity": int(row["quantity"]),
            } for row in stock],
            "catalog": [{"key": key, **value} for key, value in ITEM_CATALOG.items()],
        }

    @app.post("/v99/factions/fleet/expense")
    def v99_faction_fleet_expense(data: FleetExpenseIn, account=Depends(current_account),
                                  db=Depends(write_db_dep)):
        lock_actor(db, account)
        member = member_context(account, db, duty=True)
        FactionVehicleLease = ns["FactionVehicleLease"]
        now = int(time.time())
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.id == data.lease_id,
            FactionVehicleLease.account_id == account.id,
            FactionVehicleLease.faction_id == member.faction_id,
        ).with_for_update())
        if not lease:
            raise HTTPException(404, "لا توجد إعارة مركبة مرتبطة بحسابك وفصيلك")
        action_rates = {
            "police": {"refuel": 1800, "repair": 4500},
            "army": {"refuel": 2400, "repair": 6200},
            "republican_guard": {"refuel": 2600, "repair": 7000},
            "ems": {"refuel": 1500, "repair": 3800},
        }
        amount = action_rates[member.faction_id][data.action]
        if lease.model_id in ("guard_armored", "army_supply_truck"):
            amount = int(amount * 1.5)
        reference = f"fleet-expense:{account.server_id}:{lease.id}:{data.action}:{data.idempotency_key}"
        previous = db.execute(select(ledger).where(
            ledger.c.reference == reference
        )).mappings().first()
        if previous:
            if previous["event_key"] != f"fleet_{data.action}" or int(previous["amount"]) != -amount:
                raise HTTPException(409, "مفتاح العملية مستخدم مع بيانات مختلفة")
            return {"success": True, "replayed": True, "action": data.action,
                    "charged": amount, "balance": int(get_treasury(db, account, member.faction_id)["balance"])}
        if not lease.active or int(lease.expires_at) <= now:
            raise HTTPException(409, "انتهت صلاحية إعارة المركبة؛ أعد إخراج مركبة من المرآب")
        # Never charge the faction unless the authoritative vehicle state exists.
        # A missing telemetry row must not turn a paid repair/refuel into a no-op.
        telemetry = metadata.tables.get("v100_faction_fleet_telemetry")
        if telemetry is None:
            raise HTTPException(503, "نظام حالة مركبات الفصيل غير متاح؛ لم يتم خصم أي مبلغ")
        vehicle_state = db.execute(select(telemetry.c.lease_id).where(
            telemetry.c.lease_id == lease.id,
            telemetry.c.account_id == account.id,
            telemetry.c.faction_id == member.faction_id,
        ).with_for_update()).first()
        if vehicle_state is None:
            raise HTTPException(409, "لا توجد حالة مركبة موثوقة؛ أخرج المركبة مجدداً قبل طلب الصيانة")
        wallet = get_treasury(db, account, member.faction_id)
        if int(wallet["balance"]) < amount:
            raise HTTPException(409, "رصيد خزينة الفصيل لا يكفي لمصاريف المركبة")
        changed = db.execute(update(treasury).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == member.faction_id,
            treasury.c.balance >= amount,
        ).values(balance=treasury.c.balance - amount, updated_at=now))
        if changed.rowcount != 1:
            raise HTTPException(409, "تغير رصيد الخزينة؛ تعذر اعتماد المصروف، حدّث البيانات وحاول مجدداً")
        add_ledger(db, account, member.faction_id, f"fleet_{data.action}", -amount,
                   lease.model_id, 1, reference, data.reason)
        # Apply the paid service to the authoritative V100 vehicle condition in
        # the same transaction as the treasury debit and immutable ledger entry.
        service_values = (
            {"health": 1000} if data.action == "repair"
            else {"fuel_percent": 100.0}
        )
        changed_vehicle = db.execute(update(telemetry).where(
            telemetry.c.lease_id == lease.id,
            telemetry.c.account_id == account.id,
            telemetry.c.faction_id == member.faction_id,
        ).values(**service_values))
        if changed_vehicle.rowcount != 1:
            raise HTTPException(409, "تعذر تحديث حالة المركبة؛ ألغيت العملية دون اعتمادها")
        db.add(ns["FactionActionLog"](
            account_id=account.id, faction_id=member.faction_id,
            action_key=f"fleet.{data.action}", details=f"{lease.model_id}:{amount}",
        ))
        db.commit()
        remaining = int(wallet["balance"]) - amount
        return {"success": True, "replayed": False, "action": data.action,
                "charged": amount, "balance": remaining, "lease_id": lease.id}

    @app.get("/v99/factions/fleet/history")
    def v99_faction_fleet_history(
        limit: int = Query(default=50, ge=1, le=100),
        account=Depends(current_account), db=Depends(db_dep),
    ):
        member = member_context(account, db)
        FactionActionLog = ns["FactionActionLog"]
        Profile = ns["Profile"]
        since = datetime.fromtimestamp(time.time() - 30 * 86400, timezone.utc)
        # Rank 9+ can review the whole faction fleet; other members see only their own activity.
        action_query = select(
            FactionActionLog.id, FactionActionLog.account_id,
            Profile.display_name, FactionActionLog.action_key,
            FactionActionLog.details, FactionActionLog.created_at,
        ).join(Account, Account.id == FactionActionLog.account_id).join(
            Profile, Profile.account_id == FactionActionLog.account_id
        ).where(
            FactionActionLog.faction_id == member.faction_id,
            Account.server_id == account.server_id,
            FactionActionLog.action_key.in_(("vehicle.dispatch", "vehicle.return", "fleet.return", "fleet.checkout_inspection")),
            FactionActionLog.created_at >= since,
        )
        if int(member.rank) - 1 < 9:
            action_query = action_query.where(FactionActionLog.account_id == account.id)
        action_rows = db.execute(
            action_query.order_by(FactionActionLog.created_at.desc()).limit(limit)
        ).all()
        expense_query = select(
            ledger.c.id, ledger.c.actor_id, Profile.display_name,
            ledger.c.event_key, ledger.c.item_key, ledger.c.amount,
            ledger.c.reason, ledger.c.created_at,
        ).select_from(
            ledger.join(Account, Account.id == ledger.c.actor_id).outerjoin(
                Profile, Profile.account_id == ledger.c.actor_id
            )
        ).where(
            ledger.c.server_id == account.server_id,
            ledger.c.faction_id == member.faction_id,
            ledger.c.event_key.in_(("fleet_refuel", "fleet_repair")),
            ledger.c.created_at >= int(since.timestamp()),
        )
        if int(member.rank) - 1 < 9:
            expense_query = expense_query.where(ledger.c.actor_id == account.id)
        expense_rows = db.execute(expense_query.order_by(ledger.c.created_at.desc()).limit(limit)).all()
        events = []
        for row in action_rows:
            events.append({
                "id": f"action:{row.id}", "account_id": int(row.account_id),
                "driver": row.display_name, "event": row.action_key,
                "vehicle": row.details, "amount": 0,
                "created_at": row.created_at.isoformat() if row.created_at else "",
            })
        for row in expense_rows:
            events.append({
                "id": f"expense:{row.id}", "account_id": int(row.actor_id),
                "driver": row.display_name or "عضو الفصيل", "event": row.event_key,
                "vehicle": row.item_key, "amount": abs(int(row.amount)),
                "reason": row.reason,
                "created_at": datetime.fromtimestamp(int(row.created_at), timezone.utc).isoformat(),
            })
        events.sort(key=lambda item: item["created_at"], reverse=True)
        events = events[:limit]
        return {
            "version": "V99", "faction_id": member.faction_id,
            "scope": "faction" if int(member.rank) - 1 >= 9 else "personal",
            "period_days": 30, "events": events,
            "event_count": len(events),
        }

    @app.get("/v99/factions/finance/ledger")
    def v99_finance_ledger(
        limit: int = Query(default=30, ge=1, le=100),
        before_id: int = Query(default=0, ge=0),
        account=Depends(current_account), db=Depends(db_dep),
    ):
        member = member_context(account, db)
        query = select(ledger).where(
            ledger.c.server_id == account.server_id,
            ledger.c.faction_id == member.faction_id,
        )
        if before_id:
            query = query.where(ledger.c.id < before_id)
        rows = db.execute(query.order_by(ledger.c.id.desc()).limit(limit)).mappings().all()
        return {"entries": [dict(row) for row in rows]}

    @app.get("/v99/factions/finance/summary")
    def v99_finance_summary(
        days: int = Query(default=30, ge=7, le=90),
        account=Depends(current_account), db=Depends(db_dep),
    ):
        """Rank-aware budget report; lower ranks see only their own ledger activity."""
        member = member_context(account, db)
        since = int(time.time()) - int(days) * 86400
        query = select(
            ledger.c.event_key,
            func.coalesce(func.sum(ledger.c.amount), 0).label("net_amount"),
            func.count(ledger.c.id).label("event_count"),
        ).where(
            ledger.c.server_id == account.server_id,
            ledger.c.faction_id == member.faction_id,
            ledger.c.created_at >= since,
        )
        faction_scope = int(member.rank) - 1 >= 9
        if not faction_scope:
            query = query.where(ledger.c.actor_id == account.id)
        rows = db.execute(query.group_by(ledger.c.event_key).order_by(ledger.c.event_key.asc())).all()
        categories = [{
            "event": str(row.event_key),
            "net_amount": int(row.net_amount or 0),
            "event_count": int(row.event_count or 0),
        } for row in rows]
        income = sum(max(0, item["net_amount"]) for item in categories)
        expenses = sum(abs(min(0, item["net_amount"])) for item in categories)
        balance_row = db.execute(select(treasury.c.balance).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == member.faction_id,
        )).first() if faction_scope else None
        return {
            "faction_id": member.faction_id,
            "scope": "faction" if faction_scope else "personal",
            "period_days": int(days),
            "current_balance": int(balance_row.balance) if balance_row else None,
            "income": income, "expenses": expenses, "net": income - expenses,
            "categories": categories,
        }

    @app.get("/v99/factions/procurement")
    def v99_procurement_list(account=Depends(current_account), db=Depends(db_dep)):
        member = member_context(account, db)
        query = select(requests).where(
            requests.c.server_id == account.server_id,
            requests.c.faction_id == member.faction_id,
        )
        if int(member.rank) - 1 < 7:
            query = query.where(requests.c.requester_id == account.id)
        rows = db.execute(query.order_by(requests.c.id.desc()).limit(50)).mappings().all()
        return {
            "requests": [dict(row) for row in rows],
            "can_decide": bool(member.on_duty and int(member.rank) - 1 >= 9),
        }

    @app.post("/v99/factions/procurement")
    def v99_procurement_create(data: ProcurementIn, account=Depends(current_account), db=Depends(write_db_dep)):
        lock_actor(db, account)
        member = member_context(account, db, duty=True, minimum_rank=2)
        if data.item_key not in ITEM_CATALOG:
            raise HTTPException(400, "عنصر غير موجود في كتالوج المستودع")
        total = data.quantity * data.unit_price
        if total > 100_000_000:
            raise HTTPException(400, "قيمة الطلب تتجاوز الحد المسموح")
        existing = db.execute(select(requests).where(
            requests.c.server_id == account.server_id,
            requests.c.faction_id == member.faction_id,
            requests.c.requester_id == account.id,
            requests.c.idempotency_key == data.idempotency_key,
        )).mappings().first()
        if existing:
            same_payload = (
                existing["item_key"] == data.item_key
                and int(existing["quantity"]) == data.quantity
                and int(existing["unit_price"]) == data.unit_price
                and existing["reason"] == data.reason.strip()
            )
            if not same_payload:
                raise HTTPException(409, "مفتاح الطلب مستخدم مع بيانات مختلفة")
            return {"success": True, "request": dict(existing), "replayed": True}
        row = {
            "server_id": account.server_id, "faction_id": member.faction_id,
            "requester_id": account.id, "approver_id": None,
            "item_key": data.item_key, "quantity": data.quantity,
            "unit_price": data.unit_price, "total_price": total,
            "reason": data.reason.strip(), "status": "pending",
            "idempotency_key": data.idempotency_key,
            "created_at": int(time.time()), "decided_at": 0,
        }
        result = db.execute(requests.insert().values(**row))
        db.commit()
        row["id"] = result.inserted_primary_key[0]
        return {"success": True, "request": row, "replayed": False}

    @app.post("/v99/factions/procurement/{request_id}/decision")
    def v99_procurement_decide(request_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        lock_actor(db, account)
        member = member_context(account, db, duty=True, minimum_rank=9)
        row = db.execute(select(requests).where(
            requests.c.id == request_id,
            requests.c.server_id == account.server_id,
            requests.c.faction_id == member.faction_id,
        ).with_for_update()).mappings().first()
        if not row:
            raise HTTPException(404, "طلب الشراء غير موجود")
        if row["requester_id"] == account.id:
            raise HTTPException(403, "لا يمكن اعتماد طلب الشراء الذي أنشأته")
        if row["status"] != "pending":
            raise HTTPException(409, "تمت معالجة هذا الطلب مسبقاً")
        now = int(time.time())
        if data.decision == "reject":
            db.execute(update(requests).where(
                requests.c.id == request_id, requests.c.status == "pending"
            ).values(status="rejected", approver_id=account.id, decided_at=now))
            add_ledger(db, account, member.faction_id, "procurement_rejected", 0,
                       row["item_key"], row["quantity"], f"procurement:{request_id}:reject", data.reason)
            db.commit()
            return {"success": True, "status": "rejected"}
        account_row = db.get(Account, row["requester_id"])
        if not account_row or account_row.server_id != account.server_id:
            raise HTTPException(404, "صاحب الطلب غير موجود في هذا الخادم")
        wallet = get_treasury(db, account, member.faction_id)
        if int(wallet["balance"]) < int(row["total_price"]):
            raise HTTPException(409, "ميزانية الفصيل لا تكفي لهذا الطلب")
        debited = db.execute(update(treasury).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == member.faction_id,
            treasury.c.balance >= row["total_price"],
        ).values(balance=treasury.c.balance - row["total_price"], updated_at=now))
        if debited.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "تغير رصيد الخزينة؛ أعد تحميل الميزانية")
        changed = db.execute(update(requests).where(
            requests.c.id == request_id, requests.c.status == "pending"
        ).values(status="approved", approver_id=account.id, decided_at=now))
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "تمت معالجة الطلب من مسؤول آخر")
        stock = db.execute(select(inventory).where(
            inventory.c.server_id == account.server_id,
            inventory.c.faction_id == member.faction_id,
            inventory.c.item_key == row["item_key"],
        ).with_for_update()).mappings().first()
        if stock:
            db.execute(update(inventory).where(inventory.c.id == stock["id"]).values(
                quantity=inventory.c.quantity + row["quantity"], updated_at=now
            ))
        else:
            db.execute(inventory.insert().values(
                server_id=account.server_id, faction_id=member.faction_id,
                item_key=row["item_key"], quantity=row["quantity"], updated_at=now,
            ))
        add_ledger(db, account, member.faction_id, "procurement_approved",
                   -int(row["total_price"]), row["item_key"], int(row["quantity"]),
                   f"procurement:{request_id}:approve", data.reason)
        db.commit()
        return {"success": True, "status": "approved", "spent": int(row["total_price"])}

    @app.post("/v99/factions/stock/issue")
    def v99_stock_issue(data: IssueIn, account=Depends(current_account), db=Depends(write_db_dep)):
        lock_actor(db, account)
        member = member_context(account, db, duty=True)
        item = ITEM_CATALOG.get(data.item_key)
        if not item:
            raise HTTPException(404, "عنصر غير موجود")
        public_rank = int(member.rank) - 1
        if public_rank < int(item["min_rank"]):
            raise HTTPException(403, "رتبتك لا تسمح باستلام هذا العنصر")
        if data.quantity > int(item["max_issue"]):
            raise HTTPException(400, "الكمية تتجاوز الحد المسموح لكل عملية")
        reference = f"issue:{account.server_id}:{account.id}:{data.idempotency_key}"
        previous_issue = db.execute(select(ledger.c.item_key, ledger.c.quantity).where(
            ledger.c.reference == reference
        )).first()
        if previous_issue:
            if previous_issue.item_key != data.item_key or int(previous_issue.quantity) != data.quantity:
                raise HTTPException(409, "مفتاح الصرف مستخدم مع بيانات مختلفة")
            return {"success": True, "item_key": data.item_key, "issued": data.quantity, "replayed": True}
        stock = db.execute(select(inventory).where(
            inventory.c.server_id == account.server_id,
            inventory.c.faction_id == member.faction_id,
            inventory.c.item_key == data.item_key,
        ).with_for_update()).mappings().first()
        if not stock or int(stock["quantity"]) < data.quantity:
            raise HTTPException(409, "المخزون غير كافٍ")
        now = int(time.time())
        changed = db.execute(update(inventory).where(
            inventory.c.id == stock["id"], inventory.c.quantity >= data.quantity
        ).values(quantity=inventory.c.quantity - data.quantity, updated_at=now))
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "تم سحب الكمية من عضو آخر")
        # Deliver the issued stock into the player's real inventory in the same transaction.
        player_item = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id,
            PlayerItem.item_id == data.item_key,
        ).with_for_update())
        if player_item:
            player_item.quantity += data.quantity
        else:
            db.add(PlayerItem(
                account_id=account.id,
                item_id=data.item_key,
                quantity=data.quantity,
            ))
        add_ledger(db, account, member.faction_id, "stock_issued", 0, data.item_key,
                   -data.quantity, reference, data.reason)
        db.commit()
        return {"success": True, "item_key": data.item_key, "issued": data.quantity,
                "inventory_quantity": int(player_item.quantity) if player_item else data.quantity,
                "remaining": int(stock["quantity"]) - data.quantity}

    @app.post("/v99/admin/factions/treasury/fund")
    def v99_treasury_fund(data: FundIn, account=Depends(current_account), db=Depends(write_db_dep)):
        lock_actor(db, account)
        if account.role not in ADMIN_ROLES:
            raise HTTPException(403, "تمويل خزائن الفصائل متاح للإدارة العليا فقط")
        reference = f"admin-fund:{account.server_id}:{data.reference.strip()}"
        duplicate = db.execute(select(ledger.c.id).where(ledger.c.reference == reference)).first()
        if duplicate:
            raise HTTPException(409, "مرجع التمويل مستخدم مسبقاً")
        now = int(time.time())
        row = db.execute(select(treasury).where(
            treasury.c.server_id == account.server_id,
            treasury.c.faction_id == data.faction_id,
        ).with_for_update()).mappings().first()
        if row:
            db.execute(update(treasury).where(treasury.c.id == row["id"]).values(
                balance=treasury.c.balance + data.amount, updated_at=now
            ))
        else:
            db.execute(treasury.insert().values(
                server_id=account.server_id, faction_id=data.faction_id,
                balance=data.amount, updated_at=now,
            ))
        add_ledger(db, account, data.faction_id, "budget_funded", data.amount,
                   "", 0, reference, data.reason)
        try:
            db.commit()
        except IntegrityError:
            # Two administrators may submit the same unique reference at once.
            # Roll back the balance update with the ledger conflict, then report
            # a safe duplicate instead of surfacing a 500 or retaining the credit.
            db.rollback()
            raise HTTPException(409, "مرجع التمويل مستخدم مسبقاً")
        return {"success": True, "faction_id": data.faction_id, "credited": data.amount}

    def business_models():
        models = getattr(app.state, "v53_business_models", None)
        if not models:
            raise HTTPException(503, "Business economy is not initialized")
        return models["PlayerBusiness"], models["BusinessLedger"]

    @app.post("/v99/business-contracts")
    def v99_business_contract_offer(data: BusinessContractOfferIn,
                                    account=Depends(current_account),
                                    db=Depends(write_db_dep)):
        lock_actor(db, account)
        PlayerBusiness, _ = business_models()
        business = db.scalar(select(PlayerBusiness).where(
            PlayerBusiness.id == data.business_id
        ).with_for_update())
        if not business:
            raise HTTPException(404, "Business not found")
        if business.owner_account_id != account.id:
            raise HTTPException(403, "Only the business owner can submit a supply offer")
        previous = db.execute(select(contracts).where(
            contracts.c.server_id == account.server_id,
            contracts.c.faction_id == data.faction_id,
            contracts.c.business_id == data.business_id,
            contracts.c.business_owner_id == account.id,
            contracts.c.idempotency_key == data.idempotency_key,
        ).with_for_update()).mappings().first()
        if previous:
            same_payload = (
                int(previous["amount"]) == int(data.amount)
                and str(previous["title"]) == data.title.strip()
                and str(previous["details"]) == data.details.strip()
            )
            if not same_payload:
                raise HTTPException(409, "مفتاح العرض مستخدم مع بيانات مختلفة")
            return {"success": True, "contract_id": int(previous["id"]),
                    "faction_id": previous["faction_id"],
                    "status": previous["status"], "replayed": True}
        now = int(time.time())
        result = db.execute(contracts.insert().values(
            server_id=account.server_id, faction_id=data.faction_id,
            business_id=business.id, business_owner_id=account.id,
            requester_id=account.id, approver_id=None, confirmer_id=None,
            amount=data.amount, title=data.title.strip(),
            details=data.details.strip(), reason="", status="pending",
            idempotency_key=data.idempotency_key, created_at=now, updated_at=now,
        ))
        contract_id = result.inserted_primary_key[0]
        db.commit()
        return {"success": True, "contract_id": int(contract_id),
                "faction_id": data.faction_id, "status": "pending"}

    @app.get("/v99/business-contracts/mine")
    def v99_business_contract_mine(account=Depends(current_account),
                                   db=Depends(db_dep)):
        rows = db.execute(select(contracts).where(
            contracts.c.server_id == account.server_id,
            contracts.c.business_owner_id == account.id,
        ).order_by(contracts.c.id.desc()).limit(100)).mappings().all()
        return {"contracts": [
            {key: row[key] for key in ("id", "faction_id", "business_id",
             "amount", "title", "details", "reason", "status", "created_at",
             "updated_at", "approver_id", "confirmer_id")} for row in rows
        ]}

    @app.get("/v99/factions/business-contracts")
    def v99_business_contract_list(account=Depends(current_account),
                                   db=Depends(db_dep)):
        member = member_context(account, db)
        rows = db.execute(select(contracts).where(
            contracts.c.server_id == account.server_id,
            contracts.c.faction_id == member.faction_id,
        ).order_by(contracts.c.id.desc()).limit(100)).mappings().all()
        return {"faction_id": member.faction_id,
                "can_decide": bool(member.on_duty and int(member.rank) - 1 >= 9),
                "contracts": [
            {key: row[key] for key in ("id", "business_id", "business_owner_id",
             "amount", "title", "details", "reason", "status", "created_at",
             "updated_at", "approver_id", "confirmer_id")} for row in rows
        ]}

    @app.post("/v99/factions/business-contracts/{contract_id}/decide")
    def v99_business_contract_decide(contract_id: int, data: BusinessContractDecisionIn,
                                     account=Depends(current_account),
                                     db=Depends(write_db_dep)):
        lock_actor(db, account)
        member = member_context(account, db, duty=True, minimum_rank=9)
        row = db.execute(select(contracts).where(
            contracts.c.id == contract_id,
            contracts.c.server_id == account.server_id,
            contracts.c.faction_id == member.faction_id,
        ).with_for_update()).mappings().first()
        if not row:
            raise HTTPException(404, "Contract not found")
        if row["status"] != "pending":
            raise HTTPException(409, "Contract is no longer pending")
        if row["business_owner_id"] == account.id:
            raise HTTPException(403, "Business owner cannot approve their own contract")
        if data.decision == "reject":
            db.execute(update(contracts).where(contracts.c.id == contract_id).values(
                status="rejected", approver_id=account.id, reason=data.reason,
                updated_at=int(time.time())))
            db.commit()
            return {"success": True, "status": "rejected"}
        treasury_row = get_treasury(db, account, member.faction_id)
        if int(treasury_row["balance"]) < int(row["amount"]):
            raise HTTPException(409, "Insufficient faction treasury funds")
        db.execute(update(treasury).where(treasury.c.id == treasury_row["id"]).values(
            balance=treasury.c.balance - row["amount"], updated_at=int(time.time())))
        db.execute(update(contracts).where(contracts.c.id == contract_id).values(
            status="approved", approver_id=account.id, reason=data.reason,
            updated_at=int(time.time())))
        add_ledger(db, account, member.faction_id, "contract_escrow", -int(row["amount"]),
                   "", 0, f"contract-escrow:{contract_id}", data.reason)
        db.commit()
        return {"success": True, "status": "approved", "escrowed": int(row["amount"])}

    @app.post("/v99/business-contracts/{contract_id}/deliver")
    def v99_business_contract_deliver(contract_id: int, account=Depends(current_account),
                                      db=Depends(write_db_dep)):
        lock_actor(db, account)
        row = db.execute(select(contracts).where(
            contracts.c.id == contract_id,
            contracts.c.server_id == account.server_id,
            contracts.c.business_owner_id == account.id,
        ).with_for_update()).mappings().first()
        if not row:
            raise HTTPException(404, "Contract not found")
        if row["status"] != "approved":
            raise HTTPException(409, "Only an approved contract can be marked delivered")
        db.execute(update(contracts).where(contracts.c.id == contract_id).values(
            status="delivered", updated_at=int(time.time())))
        db.commit()
        return {"success": True, "status": "delivered"}

    @app.post("/v99/factions/business-contracts/{contract_id}/confirm")
    def v99_business_contract_confirm(contract_id: int, account=Depends(current_account),
                                      db=Depends(write_db_dep)):
        lock_actor(db, account)
        member = member_context(account, db, duty=True, minimum_rank=9)
        PlayerBusiness, BusinessLedger = business_models()
        row = db.execute(select(contracts).where(
            contracts.c.id == contract_id,
            contracts.c.server_id == account.server_id,
            contracts.c.faction_id == member.faction_id,
        ).with_for_update()).mappings().first()
        if not row:
            raise HTTPException(404, "Contract not found")
        if row["status"] != "delivered":
            raise HTTPException(409, "Contract must be marked delivered before payment")
        if row["approver_id"] == account.id or row["business_owner_id"] == account.id:
            raise HTTPException(403, "A different faction officer must confirm delivery")
        business = db.scalar(select(PlayerBusiness).where(
            PlayerBusiness.id == row["business_id"],
            PlayerBusiness.owner_account_id == row["business_owner_id"],
        ).with_for_update())
        if not business:
            raise HTTPException(409, "Contract business no longer exists")
        business.balance += int(row["amount"])
        db.add(BusinessLedger(
            business_id=business.id, actor_account_id=account.id,
            entry_type="contract", amount=int(row["amount"]),
            note=f"Faction contract #{contract_id}: {row['title']}"[:180],
        ))
        db.execute(update(contracts).where(contracts.c.id == contract_id).values(
            status="paid", confirmer_id=account.id, updated_at=int(time.time())))
        add_ledger(db, account, member.faction_id, "contract_paid", 0, "", 0,
                   f"contract-paid:{contract_id}", f"Paid business #{business.id}")
        db.commit()
        return {"success": True, "status": "paid", "business_balance": business.balance,
                "paid": int(row["amount"])}

