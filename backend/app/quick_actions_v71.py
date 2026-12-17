"""V71 consent-based documents and senior-rank faction invitations for mobile quick actions."""
from __future__ import annotations

from sqlalchemy.orm import Mapped, mapped_column


def install(app, ns):
    from datetime import datetime, timezone
    from fastapi import Depends, HTTPException
    from pydantic import BaseModel, Field
    from sqlalchemy import Integer, String, DateTime, ForeignKey, select
    from sqlalchemy.orm import Mapped, mapped_column

    Base = ns["Base"]
    Account = ns["Account"]
    Profile = ns["Profile"]
    FactionMembership = ns["FactionMembership"]
    FactionActionLog = ns["FactionActionLog"]
    GuardPermanentExclusion = ns["GuardPermanentExclusion"]
    PlayerItem = ns["PlayerItem"]
    WalletTransaction = ns["WalletTransaction"]
    faction_capabilities = ns["faction_capabilities"]
    current_account = ns["current_account"]
    db_dep = ns["db_dep"]
    write_db_dep = ns["serialized_write_db_dep"]
    live_world = ns["live_world"]

    class RPDocumentRequest(Base):
        __tablename__ = "rp_document_requests_v71"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        requester_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        target_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
        created_at: Mapped[int] = mapped_column(Integer, default=0, index=True)
        expires_at: Mapped[int] = mapped_column(Integer, default=0, index=True)
        responded_at: Mapped[int] = mapped_column(Integer, default=0)

    class V71MedicalSale(Base):
        __tablename__ = "rp_medical_sales_v71"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        seller_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        item_id: Mapped[str] = mapped_column(String(40))
        quantity: Mapped[int] = mapped_column(Integer)
        unit_price: Mapped[int] = mapped_column(Integer)
        status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
        created_at: Mapped[int] = mapped_column(Integer, default=0, index=True)
        expires_at: Mapped[int] = mapped_column(Integer, default=0, index=True)
        responded_at: Mapped[int] = mapped_column(Integer, default=0)

    class RPFactionInvite(Base):
        __tablename__ = "rp_faction_invites_v71"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        inviter_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        target_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
        created_at: Mapped[int] = mapped_column(Integer, default=0, index=True)
        expires_at: Mapped[int] = mapped_column(Integer, default=0, index=True)
        responded_at: Mapped[int] = mapped_column(Integer, default=0)

    class TargetIn(BaseModel):
        target_account_id: int = Field(gt=0)

    class MedicalSaleIn(BaseModel):
        target_account_id: int = Field(gt=0)
        item_id: str = Field(pattern="^(medkit|bandage|medicine|pills)$")
        quantity: int = Field(default=1, ge=1, le=5)

    class InviteIn(BaseModel):
        target_account_id: int = Field(gt=0)
        faction_id: str = Field(pattern="^(army|police|republican_guard|ems)$")

    class DecisionIn(BaseModel):
        accepted: bool

    def _nearby(actor_id: int, target_id: int, radius: float = 12.0):
        actor_session = live_world.by_account.get(actor_id)
        target_session = live_world.by_account.get(target_id)
        actor_pose = live_world.last_pose.get(actor_id)
        target_pose = live_world.last_pose.get(target_id)
        now_mono = __import__("time").monotonic()
        if actor_id == target_id:
            raise HTTPException(400, "لا يمكنك اختيار نفسك")
        if not actor_session or not target_session or actor_session[0] != target_session[0]:
            raise HTTPException(409, "يجب أن يكون اللاعب في نفس الغرفة")
        if not actor_pose or not target_pose or len(actor_pose) < 4 or len(target_pose) < 4:
            raise HTTPException(409, "تعذر التحقق من الموقع الحالي")
        if now_mono - float(actor_pose[3]) > 8.0 or now_mono - float(target_pose[3]) > 8.0:
            raise HTTPException(409, "بيانات الموقع قديمة")
        distance = sum((float(target_pose[i]) - float(actor_pose[i])) ** 2 for i in range(3)) ** 0.5
        if distance > radius:
            raise HTTPException(403, "اللاعب خارج نطاق 12 متراً")
        return distance

    def _official_member(account, db, faction_id=None, senior=False):
        member = db.get(FactionMembership, account.id)
        if not member or not member.on_duty:
            raise HTTPException(403, "يجب أن تكون عضواً وعلى رأس العمل")
        allowed = {"army", "police", "republican_guard", "ems"}
        if member.faction_id not in allowed or (faction_id and member.faction_id != faction_id):
            raise HTTPException(403, "هذه الخدمة غير متاحة لفصيلك")
        # Stored ranks are 1-based; public ranks 10–13 are stored as 11–14.
        if senior and int(member.rank or 0) < 11:
            raise HTTPException(403, "دعوة الفصيل متاحة للرتب 10 إلى 13 فقط")
        return member

    def _log(db, actor, faction_id, key, target_id, details):
        db.add(FactionActionLog(account_id=actor.id, faction_id=faction_id, action_key=key,
                                target_account_id=target_id, details=details[:500]))

    @app.post("/rp/documents/request")
    def rp_documents_request(data: TargetIn, account=Depends(current_account), db=Depends(write_db_dep)):
        member = _official_member(account, db)
        if member.faction_id not in {"army", "police", "republican_guard"}:
            raise HTTPException(403, "طلب الوثائق متاح للشرطة والجيش والحرس الجمهوري")
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "اللاعب غير موجود")
        _nearby(account.id, target.id)
        now = int(__import__("time").time())
        pending = db.scalar(select(RPDocumentRequest).where(
            RPDocumentRequest.requester_id == account.id,
            RPDocumentRequest.target_id == target.id,
            RPDocumentRequest.status == "pending",
            RPDocumentRequest.expires_at > now).limit(1))
        if pending:
            return {"success": True, "request_id": pending.id, "status": "pending"}
        row = RPDocumentRequest(requester_id=account.id, target_id=target.id,
                                faction_id=member.faction_id, status="pending",
                                created_at=now, expires_at=now + 60)
        db.add(row)
        _log(db, account, member.faction_id, "documents.request", target.id, "طلب وثائق بموافقة اللاعب")
        db.commit()
        db.refresh(row)
        return {"success": True, "request_id": row.id, "status": row.status, "expires_at": row.expires_at}

    @app.get("/rp/documents/pending")
    def rp_documents_pending(account=Depends(current_account), db=Depends(write_db_dep)):
        now = int(__import__("time").time())
        pending_rows = db.scalars(select(RPDocumentRequest).where(
            RPDocumentRequest.target_id == account.id,
            RPDocumentRequest.status == "pending",
            RPDocumentRequest.expires_at > now).order_by(RPDocumentRequest.id.desc()).limit(20)).all()
        accepted_rows = db.scalars(select(RPDocumentRequest).where(
            RPDocumentRequest.requester_id == account.id,
            RPDocumentRequest.status == "accepted",
            RPDocumentRequest.responded_at >= now - 60).order_by(RPDocumentRequest.id.desc()).limit(20)).all()
        accepted = []
        for row in accepted_rows:
            profile = db.scalar(select(Profile).where(Profile.account_id == row.target_id))
            member = db.get(FactionMembership, row.target_id)
            accepted.append({
                "id": row.id,
                "documents": {
                    "identity": {"display_name": profile.display_name if profile else "لاعب",
                                 "account_id": row.target_id, "level": profile.level if profile else 1},
                    "faction_card": {"faction_id": member.faction_id, "rank": member.rank} if member else None,
                    "driving_license": {"status": "غير متوفر في السجل الحالي"},
                    "weapon_permit": {"status": "غير متوفر في السجل الحالي"}
                }
            })
            row.status = "delivered"
        if accepted_rows:
            db.commit()
        return {
            "requests": [{"id": r.id, "requester_id": r.requester_id,
                          "faction_id": r.faction_id, "expires_at": r.expires_at} for r in pending_rows],
            "accepted": accepted
        }

    @app.post("/rp/documents/{request_id}/respond")
    def rp_documents_respond(request_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        row = db.get(RPDocumentRequest, request_id)
        now = int(__import__("time").time())
        if not row or row.target_id != account.id:
            raise HTTPException(404, "طلب الوثائق غير موجود")
        if row.status != "pending" or row.expires_at <= now:
            raise HTTPException(409, "انتهت صلاحية طلب الوثائق")
        if data.accepted:
            requester_member = db.get(FactionMembership, row.requester_id)
            if not requester_member or requester_member.faction_id != row.faction_id or not requester_member.on_duty:
                raise HTTPException(403, "انتهت صلاحية طلب الجهة؛ لم يعد صاحبه على رأس العمل")
        row.status = "accepted" if data.accepted else "declined"
        row.responded_at = now
        _log(db, account, row.faction_id, "documents.respond", row.requester_id, row.status)
        db.commit()
        return {"success": True, "status": row.status}

    @app.post("/rp/faction-invites")
    def rp_faction_invite(data: InviteIn, account=Depends(current_account), db=Depends(write_db_dep)):
        member = _official_member(account, db, data.faction_id, senior=True)
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "اللاعب غير موجود")
        _nearby(account.id, target.id)
        existing = db.get(FactionMembership, target.id)
        if existing:
            raise HTTPException(409, "اللاعب عضو بالفعل في فصيل")
        now = int(__import__("time").time())
        duplicate = db.scalar(select(RPFactionInvite).where(
            RPFactionInvite.inviter_id == account.id, RPFactionInvite.target_id == target.id,
            RPFactionInvite.faction_id == member.faction_id, RPFactionInvite.status == "pending",
            RPFactionInvite.expires_at > now).limit(1))
        if duplicate:
            return {"success": True, "invite_id": duplicate.id, "status": "pending"}
        row = RPFactionInvite(inviter_id=account.id, target_id=target.id,
                              faction_id=member.faction_id, status="pending",
                              created_at=now, expires_at=now + 120)
        db.add(row)
        _log(db, account, member.faction_id, "faction.invite", target.id, "دعوة مباشرة تنتظر قبول اللاعب")
        db.commit()
        db.refresh(row)
        return {"success": True, "invite_id": row.id, "status": row.status, "expires_at": row.expires_at}

    MEDICAL_ITEM_PRICES = {"medkit": 180, "bandage": 25, "medicine": 120, "pills": 90}

    @app.post("/rp/medical-sales")
    def rp_medical_sale_create(data: MedicalSaleIn, account=Depends(current_account), db=Depends(write_db_dep)):
        member = _official_member(account, db, "ems")
        if "ems.treat" not in faction_capabilities(member):
            raise HTTPException(403, "رتبتك لا تسمح ببيع المستلزمات الطبية")
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "المشتري غير موجود")
        _nearby(account.id, target.id)
        stock = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id, PlayerItem.item_id == data.item_id).with_for_update())
        if not stock or stock.quantity < data.quantity:
            raise HTTPException(409, "المخزون الطبي غير كافٍ")
        now = int(__import__("time").time())
        unit_price = MEDICAL_ITEM_PRICES[data.item_id]
        row = V71MedicalSale(seller_id=account.id, buyer_id=target.id, item_id=data.item_id,
                             quantity=data.quantity, unit_price=unit_price, status="pending",
                             created_at=now, expires_at=now + 60)
        db.add(row)
        _log(db, account, "ems", "ems.sale.offer", target.id,
             f"item={data.item_id};quantity={data.quantity};total={unit_price * data.quantity}")
        db.commit()
        db.refresh(row)
        return {"success": True, "sale_id": row.id, "item_id": row.item_id,
                "quantity": row.quantity, "total": unit_price * row.quantity, "status": row.status}

    @app.get("/rp/medical-sales/pending")
    def rp_medical_sales_pending(account=Depends(current_account), db=Depends(db_dep)):
        now = int(__import__("time").time())
        rows = db.scalars(select(V71MedicalSale).where(
            V71MedicalSale.buyer_id == account.id, V71MedicalSale.status == "pending",
            V71MedicalSale.expires_at > now).order_by(V71MedicalSale.id.desc()).limit(20)).all()
        return {"sales": [{"id": r.id, "seller_id": r.seller_id, "item_id": r.item_id,
                           "quantity": r.quantity, "total": r.unit_price * r.quantity,
                           "expires_at": r.expires_at} for r in rows]}

    @app.post("/rp/medical-sales/{sale_id}/respond")
    def rp_medical_sale_respond(sale_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        row = db.scalar(select(V71MedicalSale).where(V71MedicalSale.id == sale_id).with_for_update())
        now = int(__import__("time").time())
        if not row or row.buyer_id != account.id:
            raise HTTPException(404, "عرض البيع غير موجود")
        if row.status != "pending" or row.expires_at <= now:
            raise HTTPException(409, "انتهت صلاحية عرض البيع")
        if not data.accepted:
            row.status = "declined"
            row.responded_at = now
            _log(db, account, "ems", "ems.sale.declined", row.seller_id, f"sale_id={row.id}")
            db.commit()
            return {"success": True, "status": row.status}
        seller_member = db.get(FactionMembership, row.seller_id)
        if not seller_member or seller_member.faction_id != "ems" or not seller_member.on_duty:
            raise HTTPException(403, "البائع لم يعد على رأس عمله في الإسعاف")
        _nearby(row.seller_id, account.id)
        seller_stock = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == row.seller_id, PlayerItem.item_id == row.item_id).with_for_update())
        buyer_profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        seller_profile = db.scalar(select(Profile).where(Profile.account_id == row.seller_id).with_for_update())
        total = row.unit_price * row.quantity
        if not seller_stock or seller_stock.quantity < row.quantity:
            raise HTTPException(409, "نفد مخزون البائع")
        if not buyer_profile or buyer_profile.cash < total or not seller_profile:
            raise HTTPException(400, "رصيد المشتري غير كافٍ أو ملف البائع غير متاح")
        buyer_stock = db.scalar(select(PlayerItem).where(
            PlayerItem.account_id == account.id, PlayerItem.item_id == row.item_id).with_for_update())
        if not buyer_stock:
            buyer_stock = PlayerItem(account_id=account.id, item_id=row.item_id, quantity=0)
            db.add(buyer_stock)
        seller_stock.quantity -= row.quantity
        if seller_stock.quantity <= 0:
            db.delete(seller_stock)
        buyer_stock.quantity += row.quantity
        buyer_profile.cash -= total
        seller_profile.cash += total
        row.status = "accepted"
        row.responded_at = now
        db.add(WalletTransaction(account_id=account.id, amount=-total, kind="medical_purchase", reason=row.item_id))
        db.add(WalletTransaction(account_id=row.seller_id, amount=total, kind="medical_sale", reason=row.item_id))
        _log(db, account, "ems", "ems.sale.accepted", row.seller_id,
             f"sale_id={row.id};item={row.item_id};quantity={row.quantity};total={total}")
        db.commit()
        return {"success": True, "status": row.status, "item_id": row.item_id,
                "quantity": row.quantity, "total": total, "cash": buyer_profile.cash}

    @app.get("/rp/faction-invites/pending")
    def rp_faction_invites_pending(account=Depends(current_account), db=Depends(db_dep)):
        now = int(__import__("time").time())
        rows = db.scalars(select(RPFactionInvite).where(
            RPFactionInvite.target_id == account.id, RPFactionInvite.status == "pending",
            RPFactionInvite.expires_at > now).order_by(RPFactionInvite.id.desc()).limit(20)).all()
        return {"invites": [{"id": r.id, "inviter_id": r.inviter_id,
                             "faction_id": r.faction_id, "expires_at": r.expires_at} for r in rows]}

    @app.post("/rp/faction-invites/{invite_id}/respond")
    def rp_faction_invite_respond(invite_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        row = db.get(RPFactionInvite, invite_id)
        now = int(__import__("time").time())
        if not row or row.target_id != account.id:
            raise HTTPException(404, "دعوة الفصيل غير موجودة")
        if row.status != "pending" or row.expires_at <= now:
            raise HTTPException(409, "انتهت صلاحية الدعوة")
        row.status = "accepted" if data.accepted else "declined"
        row.responded_at = now
        if data.accepted:
            inviter_member = db.get(FactionMembership, row.inviter_id)
            if not inviter_member or inviter_member.faction_id != row.faction_id or not inviter_member.on_duty or int(inviter_member.rank or 0) < 11:
                raise HTTPException(403, "لم تعد الدعوة صالحة؛ صلاحية الداعي تغيرت")
            if db.get(FactionMembership, account.id):
                raise HTTPException(409, "لديك عضوية فصيل بالفعل")
            if row.faction_id == "republican_guard" and db.get(GuardPermanentExclusion, account.id):
                raise HTTPException(403, "تم استبعادك نهائياً من الحرس الجمهوري ولا يمكن إعادة قبولك")
            db.add(FactionMembership(account_id=account.id, faction_id=row.faction_id, rank=1, on_duty=False))
            profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
            if profile:
                profile.faction = row.faction_id
        _log(db, account, row.faction_id, "faction.invite.respond", row.inviter_id, row.status)
        db.commit()
        return {"success": True, "status": row.status, "faction_id": row.faction_id if data.accepted else None}

    ns.update({"RPDocumentRequestV71": RPDocumentRequest, "RPFactionInviteV71": RPFactionInvite, "V71MedicalSale": V71MedicalSale})
