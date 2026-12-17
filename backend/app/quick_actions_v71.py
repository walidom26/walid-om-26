"""V71 consent-based documents and senior-rank faction invitations for mobile quick actions."""
from __future__ import annotations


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
    current_account = ns["current_account"]
    db_dep = ns["db_dep"]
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
    def rp_documents_request(data: TargetIn, account=Depends(current_account), db=Depends(db_dep)):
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
    def rp_documents_pending(account=Depends(current_account), db=Depends(db_dep)):
        now = int(__import__("time").time())
        rows = db.scalars(select(RPDocumentRequest).where(
            RPDocumentRequest.target_id == account.id,
            RPDocumentRequest.status == "pending",
            RPDocumentRequest.expires_at > now).order_by(RPDocumentRequest.id.desc()).limit(20)).all()
        return {"requests": [{"id": r.id, "requester_id": r.requester_id,
                              "faction_id": r.faction_id, "expires_at": r.expires_at} for r in rows]}

    @app.post("/rp/documents/{request_id}/respond")
    def rp_documents_respond(request_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.get(RPDocumentRequest, request_id)
        now = int(__import__("time").time())
        if not row or row.target_id != account.id:
            raise HTTPException(404, "طلب الوثائق غير موجود")
        if row.status != "pending" or row.expires_at <= now:
            raise HTTPException(409, "انتهت صلاحية طلب الوثائق")
        row.status = "accepted" if data.accepted else "declined"
        row.responded_at = now
        result = {"success": True, "status": row.status}
        if data.accepted:
            profile = db.get(Profile, account.id)
            member = db.get(FactionMembership, account.id)
            result["documents"] = {
                "identity": {"display_name": profile.display_name if profile else "لاعب",
                             "account_id": account.id, "level": profile.level if profile else 1},
                "faction_card": {"faction_id": member.faction_id, "rank": member.rank} if member else None,
                "driving_license": {"status": "غير متوفر في السجل الحالي"},
                "weapon_permit": {"status": "غير متوفر في السجل الحالي"}
            }
        _log(db, account, row.faction_id, "documents.respond", row.requester_id, row.status)
        db.commit()
        return result

    @app.post("/rp/faction-invites")
    def rp_faction_invite(data: InviteIn, account=Depends(current_account), db=Depends(db_dep)):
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

    @app.get("/rp/faction-invites/pending")
    def rp_faction_invites_pending(account=Depends(current_account), db=Depends(db_dep)):
        now = int(__import__("time").time())
        rows = db.scalars(select(RPFactionInvite).where(
            RPFactionInvite.target_id == account.id, RPFactionInvite.status == "pending",
            RPFactionInvite.expires_at > now).order_by(RPFactionInvite.id.desc()).limit(20)).all()
        return {"invites": [{"id": r.id, "inviter_id": r.inviter_id,
                             "faction_id": r.faction_id, "expires_at": r.expires_at} for r in rows]}

    @app.post("/rp/faction-invites/{invite_id}/respond")
    def rp_faction_invite_respond(invite_id: int, data: DecisionIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.get(RPFactionInvite, invite_id)
        now = int(__import__("time").time())
        if not row or row.target_id != account.id:
            raise HTTPException(404, "دعوة الفصيل غير موجودة")
        if row.status != "pending" or row.expires_at <= now:
            raise HTTPException(409, "انتهت صلاحية الدعوة")
        row.status = "accepted" if data.accepted else "declined"
        row.responded_at = now
        if data.accepted:
            if db.get(FactionMembership, account.id):
                raise HTTPException(409, "لديك عضوية فصيل بالفعل")
            db.add(FactionMembership(account_id=account.id, faction_id=row.faction_id, rank=1, on_duty=False))
            profile = db.get(Profile, account.id)
            if profile:
                profile.faction = row.faction_id
        _log(db, account, row.faction_id, "faction.invite.respond", row.inviter_id, row.status)
        db.commit()
        return {"success": True, "status": row.status, "faction_id": row.faction_id if data.accepted else None}

    ns.update({"RPDocumentRequestV71": RPDocumentRequest, "RPFactionInviteV71": RPFactionInvite})
