
"""V71 consent-based documents and senior-rank faction invitations for mobile quick actions."""
from __future__ import annotations

from sqlalchemy.orm import Mapped, mapped_column


def install(app, ns):
    from datetime import datetime, timezone
    from fastapi import Depends, HTTPException
    from pydantic import BaseModel, Field
    from sqlalchemy import Integer, String, DateTime, ForeignKey, select, text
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

    class RPDocumentSelection(Base):
        __tablename__ = "rp_document_selections_v71"
        request_id: Mapped[int] = mapped_column(ForeignKey("rp_document_requests_v71.id"), primary_key=True)
        document_type: Mapped[str] = mapped_column(String(24))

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

    class DocumentRequestIn(TargetIn):
        document_type: str = Field(pattern="^(identity|driving_license|weapon_permit)$")

    class GangThreatIn(TargetIn):
        reason: str = Field(default="تهديد عصابة", min_length=3, max_length=120)

    class MedicalSaleIn(BaseModel):
        target_account_id: int = Field(gt=0)
        item_id: str = Field(pattern="^(blood_bag|bandage|medical_kit|painkiller|medicine|pills|treatment_bag)$")
        quantity: int = Field(default=1, ge=1, le=5)

    class InviteIn(BaseModel):
        target_account_id: int = Field(gt=0)
        faction_id: str = Field(pattern="^(army|police|republican_guard|ems)$")

    class DecisionIn(BaseModel):
        accepted: bool

    def _nearby(actor_id: int, target_id: int, radius: float = 12.0, db=None):
        if db is None:
            raise HTTPException(500, "تعذر التحقق من خادم اللاعبين")
        actor_account = db.get(Account, actor_id)
        target_account = db.get(Account, target_id)
        if not actor_account or not target_account:
            raise HTTPException(404, "حساب اللاعب غير موجود")
        if actor_account.server_id != target_account.server_id:
            raise HTTPException(409, "يجب أن يكون اللاعبان على نفس خادم اللعب")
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
    async def rp_documents_request(data: DocumentRequestIn, account=Depends(current_account), db=Depends(write_db_dep)):
        member = _official_member(account, db)
        if member.faction_id not in {"army", "police", "republican_guard"}:
            raise HTTPException(403, "طلب الوثائق متاح للشرطة والجيش والحرس الجمهوري")
        if int(member.rank or 0) < 2:
            raise HTTPException(403, "طلب الوثائق متاح من الرتبة الأولى فما فوق")
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "اللاعب غير موجود")
        _nearby(account.id, target.id, db=db)
        now = int(__import__("time").time())
        pending = db.scalar(select(RPDocumentRequest).where(
            RPDocumentRequest.requester_id == account.id,
            RPDocumentRequest.target_id == target.id,
            RPDocumentRequest.status == "pending",
            RPDocumentRequest.expires_at > now).limit(1))
        if pending:
            pending_selection = db.get(RPDocumentSelection, pending.id)
            if pending_selection and pending_selection.document_type == data.document_type:
                return {"success": True, "request_id": pending.id, "status": "pending"}
            raise HTTPException(409, "يوجد طلب وثائق آخر قيد الانتظار لهذا اللاعب")
        row = RPDocumentRequest(requester_id=account.id, target_id=target.id,
                                faction_id=member.faction_id, status="pending",
                                created_at=now, expires_at=now + 60)
        db.add(row)
        db.flush()
        db.add(RPDocumentSelection(request_id=row.id, document_type=data.document_type))
        _log(db, account, member.faction_id, "documents.request", target.id, "document=" + data.document_type)
        db.commit()
        db.refresh(row)
        await live_world.notify_account(target.id, {"type":"rp_document_request_notice","request_id":row.id,"faction_id":member.faction_id,"document_type":data.document_type})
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
            RPDocumentRequest.status == "accepted").order_by(RPDocumentRequest.id.desc()).limit(20)).all()
        accepted = []
        for row in accepted_rows:
            profile = db.scalar(select(Profile).where(Profile.account_id == row.target_id))
            member = db.get(FactionMembership, row.target_id)
            selection = db.get(RPDocumentSelection, row.id)
            document_type = selection.document_type if selection else "identity"
            documents = {}
            if document_type == "identity":
                documents["identity"] = {"display_name": profile.display_name if profile else "لاعب",
                                         "account_id": row.target_id, "level": profile.level if profile else 1}
            elif document_type == "driving_license":
                license_row = db.execute(text("SELECT license_type,status,created_at FROM player_licenses WHERE account_id=:aid ORDER BY id DESC LIMIT 1"), {"aid": row.target_id}).mappings().first()
                documents["driving_license"] = dict(license_row) if license_row else {"status": "لا توجد رخصة قيادة مسجلة"}
            elif document_type == "weapon_permit":
                permit_row = db.execute(text("SELECT license_type,status,created_at FROM player_licenses WHERE account_id=:aid AND license_type='weapon' ORDER BY id DESC LIMIT 1"), {"aid": row.target_id}).mappings().first()
                documents["weapon_permit"] = dict(permit_row) if permit_row else {"status": "لا يوجد ترخيص سلاح مسجل"}
            documents["faction_card"] = {"faction_id": member.faction_id, "rank": member.rank} if member else None
            accepted.append({"id": row.id, "document_type": document_type, "documents": documents})
            row.status = "delivered"
        if accepted_rows:
            db.commit()
        declined_rows = db.scalars(select(RPDocumentRequest).where(
            RPDocumentRequest.requester_id == account.id,
            RPDocumentRequest.status == "declined").order_by(RPDocumentRequest.id.desc()).limit(20)).all()
        declined = [{"id": r.id, "target_id": r.target_id} for r in declined_rows]
        for row in declined_rows:
            row.status = "declined_seen"
        if declined_rows:
            db.commit()
        return {
            "requests": [{"id": r.id, "requester_id": r.requester_id,
                          "faction_id": r.faction_id,
                          "document_type": (db.get(RPDocumentSelection, r.id).document_type if db.get(RPDocumentSelection, r.id) else "identity"),
                          "expires_at": r.expires_at} for r in pending_rows],
            "accepted": accepted,
            "declined": declined
        }

    @app.post("/rp/documents/{request_id}/respond")
    async def rp_documents_respond(request_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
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
        notice_type = "rp_document_accepted" if data.accepted else "rp_document_declined"
        await live_world.notify_account(row.requester_id, {"type":notice_type,"request_id":row.id,"target_id":account.id})
        return {"success": True, "status": row.status}

    @app.post("/rp/faction-invites")
    async def rp_faction_invite(data: InviteIn, account=Depends(current_account), db=Depends(write_db_dep)):
        member = _official_member(account, db, data.faction_id, senior=True)
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "اللاعب غير موجود")
        _nearby(account.id, target.id, db=db)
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
        await live_world.notify_account(target.id, {"type":"rp_faction_invite_notice","invite_id":row.id,"faction_id":member.faction_id})
        return {"success": True, "invite_id": row.id, "status": row.status, "expires_at": row.expires_at}

    MEDICAL_ITEM_PRICES = {"blood_bag": 450, "bandage": 35, "medical_kit": 250, "painkiller": 90, "medicine": 160, "pills": 100, "treatment_bag": 350}

    @app.post("/rp/medical-sales")
    async def rp_medical_sale_create(data: MedicalSaleIn, account=Depends(current_account), db=Depends(write_db_dep)):
        member = _official_member(account, db, "ems")
        public_rank = max(0, int(member.rank or 1) - 1)
        minimum_rank = 0 if data.item_id == "blood_bag" else 4
        if public_rank < minimum_rank:
            raise HTTPException(403, "هذه المستلزمات متاحة من رتبة الإسعاف الرابعة")
        if "ems.treat" not in faction_capabilities(member) and data.item_id != "blood_bag":
            raise HTTPException(403, "رتبتك لا تسمح ببيع المستلزمات الطبية")
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "المشتري غير موجود")
        _nearby(account.id, target.id, db=db)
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
        await live_world.notify_account(target.id, {"type":"rp_medical_sale_notice","sale_id":row.id,"seller_id":account.id,"item_id":row.item_id,"quantity":row.quantity,"total":unit_price * row.quantity})
        return {"success": True, "sale_id": row.id, "item_id": row.item_id,
                "quantity": row.quantity, "total": unit_price * row.quantity, "status": row.status}

    @app.get("/rp/medical-sales/nearby")
    def rp_medical_sales_nearby(account=Depends(current_account), db=Depends(db_dep)):
        _official_member(account, db, "ems")
        actor_session = live_world.by_account.get(account.id)
        actor_pose = live_world.last_pose.get(account.id)
        if not actor_session or not actor_pose or len(actor_pose) < 4:
            raise HTTPException(409, "تعذر التحقق من موقعك الحالي")
        now_mono = __import__("time").monotonic()
        if now_mono - float(actor_pose[3]) > 8.0:
            raise HTTPException(409, "بيانات موقعك قديمة")
        candidates = db.execute(
            select(Account, Profile).join(Profile, Profile.account_id == Account.id).where(
                Account.server_id == account.server_id, Account.id != account.id
            )
        ).all()
        buyers = []
        for target, profile in candidates:
            target_session = live_world.by_account.get(target.id)
            target_pose = live_world.last_pose.get(target.id)
            if not target_session or target_session[0] != actor_session[0]:
                continue
            if not target_pose or len(target_pose) < 4 or now_mono - float(target_pose[3]) > 8.0:
                continue
            distance = sum((float(target_pose[i]) - float(actor_pose[i])) ** 2 for i in range(3)) ** 0.5
            if distance <= 6.0:
                buyers.append({"account_id": target.id, "display_name": profile.display_name, "distance": round(distance, 1)})
        buyers.sort(key=lambda row: (row["distance"], row["display_name"].casefold()))
        return {"buyers": buyers[:20]}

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
    async def rp_medical_sale_respond(sale_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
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
            await live_world.notify_account(row.seller_id, {"type":"rp_medical_sale_response","buyer_id":account.id,"accepted":False,"item_id":row.item_id})
            return {"success": True, "status": row.status}
        seller_member = db.get(FactionMembership, row.seller_id)
        if not seller_member or seller_member.faction_id != "ems" or not seller_member.on_duty:
            raise HTTPException(403, "البائع لم يعد على رأس عمله في الإسعاف")
        _nearby(row.seller_id, account.id, db=db)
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
        await live_world.notify_account(row.seller_id, {"type":"rp_medical_sale_response","buyer_id":account.id,"accepted":True,"item_id":row.item_id,"quantity":row.quantity,"total":total})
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
    async def rp_faction_invite_respond(invite_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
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
            # Acceptance only starts the recruitment path. Membership is granted
            # exclusively by V65 after the physical tour and verified voice interview.
        _log(db, account, row.faction_id, "faction.invite.respond", row.inviter_id, row.status)
        db.commit()
        await live_world.notify_account(row.inviter_id, {"type":"rp_faction_invite_response","target_id":account.id,"faction_id":row.faction_id,"accepted":bool(data.accepted)})
        return {"success": True, "status": row.status,
                "faction_id": row.faction_id if data.accepted else None,
                "requires_recruitment": bool(data.accepted),
                "next_step": "sign_at_recruitment_desk_and_complete_voice_interview" if data.accepted else None}


    @app.post("/rp/gang-invites")
    async def rp_gang_invite(data: TargetIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = db.execute(text(
            "SELECT g.id AS gang_id,g.name AS gang_name,m.rank AS rank "
            "FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id "
            "WHERE m.account_id=:aid AND m.active=1 LIMIT 1"
        ), {"aid": account.id}).mappings().first()
        if not gang:
            raise HTTPException(403, "عضوية عصابة فعالة مطلوبة")
        gang_rank = {"member": 10, "officer": 11, "deputy": 12, "leader": 13}.get(str(gang["rank"]), 0)
        if gang_rank not in {11, 12, 13}:
            raise HTTPException(403, "رتبتك لا تسمح بدعوة أعضاء جدد")
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "اللاعب غير موجود")
        _nearby(account.id, target.id, db=db)
        existing = db.execute(text(
            "SELECT 1 FROM v24_gang_members WHERE account_id=:aid AND active=1 LIMIT 1"
        ), {"aid": target.id}).first()
        if existing:
            raise HTTPException(409, "اللاعب عضو بالفعل في عصابة")
        now = int(__import__("time").time())
        pending = db.execute(text(
            "SELECT id FROM v24_gang_invites WHERE gang_id=:gid AND invitee_id=:tid "
            "AND status='pending' AND expires_at>:now ORDER BY id DESC LIMIT 1"
        ), {"gid": gang["gang_id"], "tid": target.id, "now": now}).mappings().first()
        if pending:
            return {"success": True, "invite_id": int(pending["id"]), "status": "pending"}
        db.execute(text(
            "INSERT INTO v24_gang_invites(gang_id,inviter_id,invitee_id,status,expires_at,created_at) "
            "VALUES(:gid,:iid,:tid,'pending',:expires,:created)"
        ), {"gid": gang["gang_id"], "iid": account.id, "tid": target.id,
            "expires": now + 120, "created": now})
        invite_row = db.execute(text(
            "SELECT id FROM v24_gang_invites WHERE gang_id=:gid AND inviter_id=:iid "
            "AND invitee_id=:tid AND status='pending' ORDER BY id DESC LIMIT 1"
        ), {"gid": gang["gang_id"], "iid": account.id, "tid": target.id}).mappings().first()
        db.commit()
        invite_id = int(invite_row["id"]) if invite_row else 0
        await live_world.notify_account(target.id, {"type":"rp_gang_invite_notice","invite_id":invite_id,"gang_name":str(gang["gang_name"])})
        return {"success": True, "invite_id": invite_id, "status": "pending"}

    @app.get("/rp/gang-invites/pending")
    def rp_gang_invites_pending(account=Depends(current_account), db=Depends(db_dep)):
        now = int(__import__("time").time())
        rows = db.execute(text(
            "SELECT i.id,i.inviter_id,g.name AS gang_name,g.tag AS gang_tag "
            "FROM v24_gang_invites i JOIN v24_gangs g ON g.id=i.gang_id "
            "WHERE i.invitee_id=:aid AND i.status='pending' AND i.expires_at>:now "
            "ORDER BY i.id DESC LIMIT 20"
        ), {"aid": account.id, "now": now}).mappings().all()
        return {"invites": [dict(row) for row in rows]}

    @app.post("/rp/gang-invites/{invite_id}/respond")
    async def rp_gang_invite_respond(invite_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        now = int(__import__("time").time())
        invite = db.execute(text(
            "SELECT * FROM v24_gang_invites WHERE id=:iid AND invitee_id=:aid "
            "AND status='pending' AND expires_at>:now"
        ), {"iid": invite_id, "aid": account.id, "now": now}).mappings().first()
        if not invite:
            raise HTTPException(404, "دعوة العصابة غير موجودة أو انتهت صلاحيتها")
        if data.accepted:
            if db.execute(text("SELECT 1 FROM v24_gang_members WHERE account_id=:aid AND active=1"), {"aid": account.id}).first():
                raise HTTPException(409, "لديك عضوية عصابة بالفعل")
            inviter = db.execute(text(
                "SELECT rank FROM v24_gang_members WHERE account_id=:aid AND gang_id=:gid AND active=1"
            ), {"aid": invite["inviter_id"], "gid": invite["gang_id"]}).mappings().first()
            if not inviter or str(inviter["rank"]) not in {"officer", "deputy", "leader"}:
                raise HTTPException(403, "لم تعد الدعوة صالحة؛ صلاحية الداعي تغيرت")
            inactive_membership = db.execute(text(
                "SELECT account_id FROM v24_gang_members WHERE account_id=:aid LIMIT 1"
            ), {"aid": account.id}).first()
            if inactive_membership:
                db.execute(text(
                    "UPDATE v24_gang_members SET gang_id=:gid,rank='member',joined_at=:now,active=1 WHERE account_id=:aid"
                ), {"gid": invite["gang_id"], "aid": account.id, "now": now})
            else:
                db.execute(text(
                    "INSERT INTO v24_gang_members(gang_id,account_id,rank,joined_at,active) "
                    "VALUES(:gid,:aid,'member',:now,1)"
                ), {"gid": invite["gang_id"], "aid": account.id, "now": now})
            db.execute(text("UPDATE v24_gang_invites SET status='accepted' WHERE id=:iid"), {"iid": invite_id})
        else:
            db.execute(text("UPDATE v24_gang_invites SET status='declined' WHERE id=:iid"), {"iid": invite_id})
        db.commit()
        await live_world.notify_account(int(invite["inviter_id"]), {"type":"rp_gang_invite_response","invitee_id":account.id,"accepted":bool(data.accepted)})
        return {"success": True, "status": "accepted" if data.accepted else "declined"}

    @app.get("/rp/gang-profile")
    def rp_gang_profile(account=Depends(current_account), db=Depends(db_dep)):
        row = db.execute(text(
            "SELECT g.name AS gang_name,m.rank AS rank FROM v24_gang_members m "
            "JOIN v24_gangs g ON g.id=m.gang_id WHERE m.account_id=:aid AND m.active=1 LIMIT 1"
        ), {"aid": account.id}).mappings().first()
        if not row:
            return {"member": False, "faction_id": "civilian", "rank": 1}
        public_rank = {"member": 10, "officer": 11, "deputy": 12, "leader": 13}.get(str(row["rank"]), 10)
        return {"member": True, "faction_id": "gang", "rank": public_rank,
                "gang_name": str(row["gang_name"]), "gang_role": str(row["rank"])}

    @app.post("/rp/gang-threat")
    async def rp_gang_threat(data: GangThreatIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = db.execute(text(
            "SELECT g.id AS gang_id FROM v24_gang_members m "
            "JOIN v24_gangs g ON g.id=m.gang_id "
            "WHERE m.account_id=:aid AND m.active=1 LIMIT 1"
        ), {"aid": account.id}).mappings().first()
        if not gang:
            raise HTTPException(403, "تهديد اللاعبين متاح لأعضاء العصابات فقط")
        target = db.get(Account, data.target_account_id)
        if not target:
            raise HTTPException(404, "اللاعب غير موجود")
        distance = _nearby(account.id, target.id, db=db)
        actor_profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        attacker_name = actor_profile.display_name if actor_profile else "لاعب عصابة"
        db.execute(text(
            "INSERT INTO v24_audit(account_id,operation,entity_id,payload,created_at) "
            "VALUES(:aid,'gang.threat',:target,:payload,:now)"
        ), {"aid": account.id, "target": target.id, "payload": data.reason[:120], "now": int(__import__("time").time())})
        db.commit()
        await live_world.notify_account(target.id, {
            "type": "gang_threat", "attacker_name": attacker_name,
            "duration_seconds": 4, "distance_m": round(distance, 1)
        })
        return {"success": True, "target_account_id": target.id, "duration_seconds": 4}

    ns.update({"RPDocumentRequestV71": RPDocumentRequest, "RPDocumentSelectionV71": RPDocumentSelection, "RPFactionInviteV71": RPFactionInvite, "V71MedicalSale": V71MedicalSale})