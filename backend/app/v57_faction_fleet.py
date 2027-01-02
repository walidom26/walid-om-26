"""V57 faction fleet accountability: condition and fuel inspections for issued vehicles."""
from __future__ import annotations
import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column


class FleetInspectionIn(BaseModel):
    lease_token: str = Field(min_length=24, max_length=64)
    fuel_percent: int = Field(ge=0, le=100)
    condition: str = Field(pattern="^(excellent|good|minor_damage|major_damage|out_of_service)$")
    damage_note: str = Field(default="", max_length=300)


def register_v57_fleet(app, Base, engine, current_account, db_dep,
                       FactionMembership, FactionVehicleLease, FactionActionLog):
    class FleetInspection(Base):
        __tablename__ = "v57_fleet_inspections"
        __table_args__ = (UniqueConstraint("lease_id", name="uq_v57_fleet_inspection_lease"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        lease_id: Mapped[int] = mapped_column(Integer, index=True)
        account_id: Mapped[int] = mapped_column(Integer, index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        model_id: Mapped[str] = mapped_column(String(48))
        fuel_percent: Mapped[int] = mapped_column(Integer)
        condition: Mapped[str] = mapped_column(String(24))
        damage_note: Mapped[str] = mapped_column(String(300), default="")
        inspected_at: Mapped[int] = mapped_column(Integer, index=True)

    class FleetReturn(Base):
        __tablename__ = "v57_fleet_returns"
        __table_args__ = (UniqueConstraint("lease_id", name="uq_v57_fleet_return_lease"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        lease_id: Mapped[int] = mapped_column(Integer, index=True)
        account_id: Mapped[int] = mapped_column(Integer, index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        model_id: Mapped[str] = mapped_column(String(48))
        fuel_percent: Mapped[int] = mapped_column(Integer)
        condition: Mapped[str] = mapped_column(String(24))
        damage_note: Mapped[str] = mapped_column(String(300), default="")
        returned_at: Mapped[int] = mapped_column(Integer, index=True)

    Base.metadata.create_all(engine, tables=[FleetInspection.__table__, FleetReturn.__table__])

    @app.get("/v57/fleet/active")
    def v57_active_fleet(account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        member = db.get(FactionMembership, account.id)
        if not member:
            return {"active": False, "vehicle": None}
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.account_id == account.id,
            FactionVehicleLease.faction_id == member.faction_id,
            FactionVehicleLease.active == True,
            FactionVehicleLease.expires_at > now
        ).order_by(FactionVehicleLease.id.desc()).limit(1))
        if not lease:
            return {"active": False, "vehicle": None}
        inspection = db.scalar(select(FleetInspection).where(FleetInspection.lease_id == lease.id))
        return {"active": True, "vehicle": {
            "lease_id": lease.id, "faction_id": lease.faction_id, "model_id": lease.model_id,
            "expires_at": lease.expires_at,
            "inspection": None if not inspection else {
                "fuel_percent": inspection.fuel_percent, "condition": inspection.condition,
                "damage_note": inspection.damage_note, "inspected_at": inspection.inspected_at
            }
        }}

    @app.post("/v57/fleet/return")
    def v57_return_fleet(data: FleetInspectionIn, account=Depends(current_account), db=Depends(db_dep)):
        """Close a vehicle lease while preserving its separate check-out inspection."""
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.lease_token == data.lease_token,
            FactionVehicleLease.account_id == account.id,
            FactionVehicleLease.active == True
        ).with_for_update())
        if not lease:
            raise HTTPException(404, "Active faction vehicle lease not found")
        member = db.get(FactionMembership, account.id)
        if not member or member.faction_id != lease.faction_id:
            raise HTTPException(403, "Faction membership does not match this vehicle lease")
        if data.condition in ("minor_damage", "major_damage", "out_of_service") and len(data.damage_note.strip()) < 8:
            raise HTTPException(422, "Describe the vehicle damage (at least 8 characters)")
        existing = db.scalar(select(FleetReturn.id).where(FleetReturn.lease_id == lease.id))
        if existing:
            raise HTTPException(409, "This vehicle lease has already been returned")
        now = int(time.time())
        row = FleetReturn(lease_id=lease.id, account_id=account.id, faction_id=lease.faction_id,
                          model_id=lease.model_id, fuel_percent=data.fuel_percent,
                          condition=data.condition, damage_note=data.damage_note.strip(),
                          returned_at=now)
        lease.active = False
        db.add(row)
        db.add(FactionActionLog(account_id=account.id, faction_id=lease.faction_id,
                                action_key="fleet.return",
                                details=f"{lease.model_id}:fuel={data.fuel_percent};condition={data.condition};note={data.damage_note.strip()}"))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This vehicle lease has already been returned")
        return {"success": True, "returned": True, "lease_id": lease.id, "model_id": lease.model_id,
                "fuel_percent": row.fuel_percent, "condition": row.condition,
                "return_id": row.id, "returned_at": now}

    @app.get("/v57/fleet/history")
    def v57_fleet_history(limit: int = 50, account=Depends(current_account), db=Depends(db_dep)):
        # This is an account-owned audit trail and remains accessible after faction changes.
        member = db.get(FactionMembership, account.id)
        safe_limit = max(1, min(limit, 100))
        rows = db.scalars(select(FleetReturn).where(
            FleetReturn.account_id == account.id
        ).order_by(FleetReturn.returned_at.desc()).limit(safe_limit)).all()
        return {"current_faction_id": member.faction_id if member else None, "returns": [
            {"lease_id": row.lease_id, "faction_id": row.faction_id, "model_id": row.model_id,
             "fuel_percent": row.fuel_percent, "condition": row.condition,
             "damage_note": row.damage_note, "returned_at": row.returned_at}
            for row in rows
        ]}

    @app.post("/v57/fleet/inspection")
    def v57_inspect_fleet(data: FleetInspectionIn, account=Depends(current_account), db=Depends(db_dep)):
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.lease_token == data.lease_token,
            FactionVehicleLease.account_id == account.id,
            FactionVehicleLease.active == True
        ).with_for_update())
        if not lease:
            raise HTTPException(404, "Active vehicle lease not found")
        member = db.get(FactionMembership, account.id)
        if not member or member.faction_id != lease.faction_id:
            raise HTTPException(403, "Faction membership does not match this vehicle lease")
        if not member.on_duty:
            raise HTTPException(403, "An active faction duty shift is required to inspect a fleet vehicle")
        if lease.expires_at and lease.expires_at <= int(time.time()):
            raise HTTPException(409, "This vehicle lease has expired; return it before requesting an inspection")
        if data.condition in ("minor_damage", "major_damage", "out_of_service") and len(data.damage_note.strip()) < 8:
            raise HTTPException(422, "Describe the vehicle damage (at least 8 characters)")
        existing = db.scalar(select(FleetInspection.id).where(FleetInspection.lease_id == lease.id))
        if existing:
            raise HTTPException(409, "This vehicle lease has already been inspected")
        row = FleetInspection(lease_id=lease.id, account_id=account.id, faction_id=lease.faction_id,
                              model_id=lease.model_id, fuel_percent=data.fuel_percent,
                              condition=data.condition, damage_note=data.damage_note.strip(),
                              inspected_at=int(time.time()))
        db.add(row)
        db.add(FactionActionLog(account_id=account.id, faction_id=lease.faction_id,
                                action_key="fleet.checkout_inspection",
                                details=f"{lease.model_id}:fuel={data.fuel_percent};condition={data.condition};note={data.damage_note.strip()}"))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This vehicle lease has already been inspected")
        return {"success": True, "lease_id": lease.id, "model_id": lease.model_id,
                "fuel_percent": row.fuel_percent, "condition": row.condition,
                "inspection_id": row.id, "recorded_at": row.inspected_at}
