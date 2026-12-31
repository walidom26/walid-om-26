"""Server-authoritative EMS stockroom with independent manual refill cooldowns."""
from __future__ import annotations

import time
from sqlalchemy import Column, Integer, String, ForeignKey, UniqueConstraint, select
from fastapi import Depends, HTTPException
from sqlalchemy.exc import IntegrityError

ITEMS = (
    # Stored rank 1 = public rank 0. New EMS recruits can collect blood bags.
    {"id": "blood_bag", "qty": 1, "seconds": 900, "rank": 1, "label": "كيس دم"},
    # Public rank 2 starts basic patient care.
    {"id": "bandage", "qty": 5, "seconds": 240, "rank": 3, "label": "ضمادات"},
    {"id": "medical_kit", "qty": 1, "seconds": 600, "rank": 3, "label": "حقيبة إسعاف"},
    # Public rank 4 unlocks pharmacy sales stock.
    {"id": "painkiller", "qty": 3, "seconds": 300, "rank": 5, "label": "مسكنات"},
    {"id": "medicine", "qty": 2, "seconds": 420, "rank": 5, "label": "دواء"},
    {"id": "pills", "qty": 2, "seconds": 480, "rank": 5, "label": "حبوب علاج"},
    {"id": "treatment_bag", "qty": 1, "seconds": 1200, "rank": 5, "label": "حقيبة علاج"},
)


def register_medical_stockroom(app, Base, engine, current_account, db_dep, FactionMembership, PlayerItem, FactionActionLog, serialized_write_db_dep=None):
    write_db_dep = serialized_write_db_dep or db_dep
    class MedicalStockroomCooldown(Base):
        __tablename__ = "medical_stockroom_cooldowns"
        __table_args__ = (UniqueConstraint("account_id", "item_id", name="uq_medical_stockroom_account_item"),)
        id = Column(Integer, primary_key=True)
        account_id = Column(Integer, ForeignKey("accounts.id"), index=True, nullable=False)
        item_id = Column(String(40), nullable=False)
        ready_at = Column(Integer, nullable=False, default=0)

    MedicalStockroomCooldown.__table__.create(bind=engine, checkfirst=True)

    def eligible(db, account_id, lock=False):
        member_query = select(FactionMembership).where(FactionMembership.account_id == account_id)
        if lock:
            member_query = member_query.with_for_update()
        member = db.scalar(member_query)
        if not member or member.faction_id != "ems":
            raise HTTPException(403, "هذا المستودع مخصص لأعضاء هيئة الإسعاف فقط.")
        if not member.on_duty:
            raise HTTPException(403, "يجب أن تكون على رأس الخدمة لاستخدام المستودع الطبي.")
        return member

    def snapshot(db, account_id, rank):
        now = int(time.time())
        cooldowns = db.scalars(select(MedicalStockroomCooldown).where(
            MedicalStockroomCooldown.account_id == account_id
        )).all()
        ready_map = {row.item_id: row.ready_at for row in cooldowns}
        inventory = db.scalars(select(PlayerItem).where(PlayerItem.account_id == account_id)).all()
        quantities = {row.item_id: int(row.quantity) for row in inventory}
        return {
            "faction": "ems", "rank": rank,
            "items": [{
                "item_id": item["id"], "label": item["label"], "required_rank": item["rank"], "quantity_per_claim": item["qty"],
                "inventory_quantity": quantities.get(item["id"], 0),
                "unlocked": rank >= item["rank"], "ready_at": ready_map.get(item["id"], 0),
                "cooldown_remaining": max(0, ready_map.get(item["id"], 0) - now),
                "ready": now >= ready_map.get(item["id"], 0),
                "cooldown_seconds": item["seconds"],
            } for item in ITEMS],
            "manual_collection": True, "independent_cooldowns": True,
        }

    @app.get("/medical/stockroom")
    def medical_stockroom_inventory(account=Depends(current_account), db=Depends(db_dep)):
        member = eligible(db, account.id)
        return snapshot(db, account.id, member.rank)

    @app.post("/medical/stockroom/collect/{item_id}")
    def medical_stockroom_collect(item_id: str, account=Depends(current_account), db=Depends(write_db_dep)):
        # Serialize claims per account before checking cooldowns or creating first-time rows.
        member = eligible(db, account.id, lock=True)
        item = next((entry for entry in ITEMS if entry["id"] == item_id), None)
        if item is None or member.rank < item["rank"]:
            raise HTTPException(403, "هذا الصنف غير متاح لرتبتك.")
        now = int(time.time())
        cooldown = db.scalar(select(MedicalStockroomCooldown).where(
            MedicalStockroomCooldown.account_id == account.id,
            MedicalStockroomCooldown.item_id == item_id
        ).with_for_update())
        if cooldown is not None and cooldown.ready_at > now:
            raise HTTPException(429, "لم ينته وقت إعادة صرف هذا الصنف.",
                headers={"Retry-After": str(cooldown.ready_at - now)})
        stock = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id, PlayerItem.item_id == item_id
        ).with_for_update())
        if stock is None:
            stock = PlayerItem(account_id=account.id, item_id=item_id, quantity=0)
            db.add(stock)
        stock.quantity += item["qty"]
        if cooldown is None:
            db.add(MedicalStockroomCooldown(account_id=account.id, item_id=item_id,
                ready_at=now + item["seconds"]))
        else:
            cooldown.ready_at = now + item["seconds"]
        db.add(FactionActionLog(account_id=account.id, faction_id="ems",
            action_key="ems.stockroom.collect", details=f"{item_id};quantity_added={item['qty']}"))
        try:
            db.commit()
        except IntegrityError:
            # A simultaneous claim for the same item must never duplicate stock.
            db.rollback()
            raise HTTPException(409, "تم صرف هذا الصنف في طلب متزامن؛ حدّث المستودع وحاول مجدداً.")
        return {"success": True, "item_id": item_id, "quantity_added": item["qty"],
            "inventory": snapshot(db, account.id, member.rank)}
