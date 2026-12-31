"""V54: escrow-backed player-to-player service contracts."""
from __future__ import annotations
import time
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, DateTime, ForeignKey, Text, select
from sqlalchemy.orm import Mapped, mapped_column

SERVICE_CATALOG = {
    "mechanic": "ميكانيكي سيارات",
    "transport": "نقل وتوصيل",
    "security": "حراسة خاصة",
    "medical": "خدمات إسعاف",
    "construction": "بناء وصيانة",
    "design": "تصميم وديكور",
}

class ContractCreateIn(BaseModel):
    provider_account_id: int = Field(gt=0)
    service_key: str
    description: str = Field(min_length=8, max_length=500)
    amount: int = Field(ge=100, le=250000)

def register_v54_contracts(app, Base, engine, current_account, db_dep, Profile, Account, WalletTransaction):
    class ServiceContract(Base):
        __tablename__ = "v54_service_contracts"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        buyer_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        provider_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        service_key: Mapped[str] = mapped_column(String(24), index=True)
        description: Mapped[str] = mapped_column(Text)
        amount: Mapped[int] = mapped_column(Integer)
        status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
        expires_at: Mapped[int] = mapped_column(Integer)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class ContractEvent(Base):
        __tablename__ = "v54_contract_events"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        contract_id: Mapped[int] = mapped_column(ForeignKey("v54_service_contracts.id"), index=True)
        actor_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        event: Mapped[str] = mapped_column(String(24))
        note: Mapped[str] = mapped_column(String(300), default="")
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    Base.metadata.create_all(engine, tables=[ServiceContract.__table__, ContractEvent.__table__])

    def same_server(db, row, server_id):
        return db.scalar(select(Account.id).where(Account.id.in_([row.buyer_id,row.provider_id]), Account.server_id==server_id).order_by(Account.id).limit(1)) is not None and db.scalar(select(Account.id).where(Account.id==row.buyer_id,Account.server_id==server_id)) is not None and db.scalar(select(Account.id).where(Account.id==row.provider_id,Account.server_id==server_id)) is not None

    def payload(row):
        return {"id": row.id, "buyer_id": row.buyer_id, "provider_id": row.provider_id,
                "service_key": row.service_key, "service_name": SERVICE_CATALOG[row.service_key],
                "description": row.description, "amount": row.amount, "status": row.status,
                "expires_at": row.expires_at}

    def event(db, row, actor, name, note=""):
        db.add(ContractEvent(contract_id=row.id, actor_id=actor.id, event=name, note=note[:300]))

    def refund(db, row, actor, reason):
        buyer = db.scalar(select(Profile).where(Profile.account_id == row.buyer_id).with_for_update())
        if not buyer:
            raise HTTPException(409, "Buyer wallet is unavailable; escrow remains locked")
        buyer.cash += row.amount
        db.add(WalletTransaction(account_id=row.buyer_id, amount=row.amount,
                                 kind="contract_refund", reason=f"V54:{row.id}:{reason}"))
        row.status = "refunded"
        row.updated_at = datetime.now(timezone.utc)
        event(db, row, actor, "refunded", reason)

    @app.get("/v54/contracts/catalog")
    def v54_contract_catalog():
        return [{"id": key, "name_ar": name} for key, name in SERVICE_CATALOG.items()]

    @app.post("/v54/contracts")
    def v54_create_contract(data: ContractCreateIn, account=Depends(current_account), db=Depends(db_dep)):
        if data.service_key not in SERVICE_CATALOG:
            raise HTTPException(404, "Service category not found")
        clean_description = data.description.strip()
        if len(clean_description) < 8:
            raise HTTPException(400, "Description must contain at least 8 non-space characters")
        if data.provider_account_id == account.id:
            raise HTTPException(400, "Buyer and provider must be different players")
        provider = db.get(Account, data.provider_account_id)
        if not provider or provider.server_id != account.server_id:
            raise HTTPException(404, "Provider account not found on this server")
        buyer = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not buyer:
            raise HTTPException(404, "Buyer profile missing")
        if buyer.cash < data.amount:
            raise HTTPException(400, "Insufficient cash for escrow")
        buyer.cash -= data.amount
        row = ServiceContract(buyer_id=account.id, provider_id=data.provider_account_id,
                              service_key=data.service_key, description=clean_description,
                              amount=data.amount, status="pending", expires_at=int(time.time()) + 86400)
        db.add(row)
        db.flush()
        db.add(WalletTransaction(account_id=account.id, amount=-data.amount,
                                 kind="contract_escrow", reason=f"V54:contract:{row.id}"))
        event(db, row, account, "created", "Funds held in server escrow")
        db.commit()
        db.refresh(row)
        return {"success": True, "contract": payload(row), "escrowed": row.amount}

    @app.get("/v54/contracts/mine")
    def v54_my_contracts(account=Depends(current_account), db=Depends(db_dep)):
        rows = db.scalars(select(ServiceContract).where(
            (ServiceContract.buyer_id == account.id) | (ServiceContract.provider_id == account.id)
        ).where(ServiceContract.buyer_id.in_(select(Account.id).where(Account.server_id==account.server_id)), ServiceContract.provider_id.in_(select(Account.id).where(Account.server_id==account.server_id))).order_by(ServiceContract.id.desc()).limit(100)).all()
        # Release stale pending invitations on participant access so escrow cannot
        # remain locked forever when a provider never responds.
        now = int(time.time())
        expired = [row for row in rows if row.status == "pending" and row.expires_at <= now]
        for row in expired:
            refund(db, row, account, "Invitation expired")
        if expired:
            db.commit()
        return [payload(row) for row in rows]

    @app.get("/v54/contracts/{contract_id}")
    def v54_contract_detail(contract_id: int, account=Depends(current_account), db=Depends(db_dep)):
        row = db.get(ServiceContract, contract_id)
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if account.id not in (row.buyer_id, row.provider_id) and account.role not in ("owner", "administrator", "senior_admin"):
            raise HTTPException(403, "Contract is private")
        events = db.scalars(select(ContractEvent).where(ContractEvent.contract_id == row.id).order_by(ContractEvent.id.asc())).all()
        return {"contract": payload(row), "events": [
            {"event": x.event, "actor_id": x.actor_id, "note": x.note, "created_at": x.created_at.isoformat()}
            for x in events
        ]}

    @app.post("/v54/contracts/{contract_id}/accept")
    def v54_accept_contract(contract_id: int, account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(ServiceContract).where(ServiceContract.id == contract_id).with_for_update())
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if account.id != row.provider_id:
            raise HTTPException(403, "Only the invited provider can accept")
        if row.status != "pending":
            raise HTTPException(409, "Contract is not awaiting acceptance")
        if row.expires_at <= int(time.time()):
            refund(db, row, account, "Invitation expired")
            db.commit()
            raise HTTPException(410, "Contract expired and escrow was refunded")
        row.status = "accepted"
        row.updated_at = datetime.now(timezone.utc)
        event(db, row, account, "accepted")
        db.commit()
        return {"success": True, "contract": payload(row)}

    @app.post("/v54/contracts/{contract_id}/decline")
    def v54_decline_contract(contract_id: int, account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(ServiceContract).where(ServiceContract.id == contract_id).with_for_update())
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if account.id != row.provider_id or row.status != "pending":
            raise HTTPException(403, "Only the invited provider can decline a pending contract")
        refund(db, row, account, "Provider declined")
        db.commit()
        return {"success": True, "contract": payload(row)}

    @app.post("/v54/contracts/{contract_id}/cancel")
    def v54_cancel_contract(contract_id: int, account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(ServiceContract).where(ServiceContract.id == contract_id).with_for_update())
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if account.id != row.buyer_id or row.status != "pending":
            raise HTTPException(409, "Only the buyer can cancel a pending contract")
        refund(db, row, account, "Buyer cancelled before acceptance")
        db.commit()
        return {"success": True, "contract": payload(row)}

    @app.post("/v54/contracts/{contract_id}/complete")
    def v54_mark_complete(contract_id: int, account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(ServiceContract).where(ServiceContract.id == contract_id).with_for_update())
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if account.id != row.provider_id:
            raise HTTPException(403, "Only the provider can submit completion")
        if row.status != "accepted":
            raise HTTPException(409, "Only accepted contracts can be completed")
        row.status = "completed"
        row.updated_at = datetime.now(timezone.utc)
        event(db, row, account, "completed", "Provider submitted work for buyer review")
        db.commit()
        return {"success": True, "contract": payload(row)}

    @app.post("/v54/contracts/{contract_id}/release")
    def v54_release_escrow(contract_id: int, account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(ServiceContract).where(ServiceContract.id == contract_id).with_for_update())
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if account.id != row.buyer_id:
            raise HTTPException(403, "Only the buyer can approve payment")
        if row.status != "completed":
            raise HTTPException(409, "Work must be submitted before escrow release")
        provider = db.scalar(select(Profile).where(Profile.account_id == row.provider_id).with_for_update())
        if not provider:
            raise HTTPException(409, "Provider wallet is unavailable; escrow remains locked")
        provider.cash += row.amount
        db.add(WalletTransaction(account_id=row.provider_id, amount=row.amount,
                                 kind="contract_payment", reason=f"V54:contract:{row.id}"))
        row.status = "paid"
        row.updated_at = datetime.now(timezone.utc)
        event(db, row, account, "paid", "Buyer approved release from escrow")
        db.commit()
        return {"success": True, "contract": payload(row), "paid": row.amount}

    @app.post("/v54/contracts/{contract_id}/dispute")
    def v54_dispute_contract(contract_id: int, data: dict, account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(ServiceContract).where(ServiceContract.id == contract_id).with_for_update())
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if account.id not in (row.buyer_id, row.provider_id):
            raise HTTPException(403, "Only contract participants can dispute")
        if row.status not in ("accepted", "completed"):
            raise HTTPException(409, "This contract cannot be disputed in its current state")
        note = str(data.get("reason", "")).strip()
        if len(note) < 8 or len(note) > 300:
            raise HTTPException(400, "A dispute reason of 8-300 characters is required")
        row.status = "disputed"
        row.updated_at = datetime.now(timezone.utc)
        event(db, row, account, "disputed", note)
        db.commit()
        return {"success": True, "contract": payload(row)}

    @app.post("/v54/contracts/{contract_id}/resolve")
    def v54_resolve_dispute(contract_id: int, data: dict, account=Depends(current_account), db=Depends(db_dep)):
        if account.role not in ("owner", "administrator", "senior_admin"):
            raise HTTPException(403, "Administrator permission required")
        decision = data.get("decision")
        if decision not in ("release", "refund"):
            raise HTTPException(400, "Decision must be release or refund")
        row = db.scalar(select(ServiceContract).where(ServiceContract.id == contract_id).with_for_update())
        if not row or not same_server(db,row,account.server_id):
            raise HTTPException(404, "Contract not found on this server")
        if row.status != "disputed":
            raise HTTPException(409, "Contract is not disputed")
        if decision == "refund":
            refund(db, row, account, "Admin resolved dispute in buyer favour")
        else:
            provider = db.scalar(select(Profile).where(Profile.account_id == row.provider_id).with_for_update())
            if not provider:
                raise HTTPException(409, "Provider wallet unavailable; escrow remains locked")
            provider.cash += row.amount
            db.add(WalletTransaction(account_id=row.provider_id, amount=row.amount,
                                     kind="contract_payment", reason=f"V54:contract:{row.id}:admin"))
            row.status = "paid"
            row.updated_at = datetime.now(timezone.utc)
            event(db, row, account, "admin_released", "Administrator resolved dispute in provider favour")
        db.commit()
        return {"success": True, "contract": payload(row)}
