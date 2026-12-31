"""V57 faction fleet accountability: condition and fuel inspections for issued vehicles."""
from __future__ import annotations
import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column


class LeaseTokenOnly(BaseModel):
    lease_token: str = Field(min_length=24, max_length=64)


class FleetInspectionIn(BaseModel):
    lease_token: str = Field(min_length=24, max_length=64)
    fuel_percent: int = Field(ge=0, le=100)
    condition: str = Field(pattern="^(excellent|good|minor_damage|major_damage|out_of_service)$")
    damage_note: str = Field(default="", max_length=300)



def live_vehicle_snapshot(db, metadata, lease):
    """Read the server-owned V100 state and derive a trusted V57 inspection."""
    telemetry = metadata.tables.get("v100_faction_fleet_telemetry")
    if telemetry is None:
        raise HTTPException(503, "Live faction fleet telemetry is not installed")
    state = db.execute(select(telemetry).where(
        telemetry.c.lease_id == lease.id,
        telemetry.c.account_id == lease.account_id,
        telemetry.c.faction_id == lease.faction_id,
        telemetry.c.model_id == lease.model_id,
    )).mappings().first()
    if state is None:
        raise HTTPException(409, "A server telemetry baseline is required before vehicle inspection")
    fuel = max(0, min(100, int(round(float(state["fuel_percent"])))))
    health = max(0, min(1000, int(state["health"])))
    if health <= 0:
        condition = "out_of_service"
    elif health < 350:
        condition = "major_damage"
    elif health < 750:
        condition = "minor_damage"
    elif health >= 950:
        condition = "excellent"
    else:
        condition = "good"
    note = "" if condition in ("excellent", "good") else (
        f"ضرر محسوب تلقائياً من قياسات الخادم؛ صحة المركبة {health}/1000"
    )
    return {"fuel_percent": fuel, "condition": condition, "damage_note": note,
            "health": health, "odometer_m": round(float(state["odometer_m"]), 2),
            "speed": round(float(state["speed"]), 2), "telemetry_at": int(state["last_state_at"])}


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
        # Show only a live lease belonging to the character's current faction.
        # An expired active flag must never make a fleet vehicle look checked out.
        member = db.get(FactionMembership, account.id)
        if not member:
            return {"active": False, "vehicle": None}
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.account_id == account.id,
            FactionVehicleLease.faction_id == member.faction_id,
            FactionVehicleLease.active == True,
            FactionVehicleLease.expires_at > now,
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
        db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.lease_token == data.lease_token,
            FactionVehicleLease.account_id == account.id,
        ).with_for_update())
        if not lease:
            raise HTTPException(404, "Faction vehicle lease not found")
        existing_return = db.scalar(select(FleetReturn).where(FleetReturn.lease_id == lease.id))
        if existing_return:
            same = (
                existing_return.fuel_percent == data.fuel_percent
                and existing_return.condition == data.condition
                and existing_return.damage_note == data.damage_note.strip()
            )
            if not same:
                raise HTTPException(409, "This lease was already returned with different inspection data")
            return {"success": True, "replayed": True, "returned": True,
                    "lease_id": lease.id, "model_id": lease.model_id,
                    "fuel_percent": existing_return.fuel_percent,
                    "condition": existing_return.condition, "return_id": existing_return.id,
                    "returned_at": existing_return.returned_at}
        if not lease.active:
            raise HTTPException(409, "Vehicle lease is closed without a return inspection")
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


    @app.post("/v57/fleet/inspection-live")
    def v57_inspect_fleet_live(data: LeaseTokenOnly, account=Depends(current_account), db=Depends(db_dep)):
        db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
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
        snapshot = live_vehicle_snapshot(db, Base.metadata, lease)
        existing = db.scalar(select(FleetInspection).where(FleetInspection.lease_id == lease.id))
        if existing:
            same = (existing.fuel_percent == snapshot["fuel_percent"]
                    and existing.condition == snapshot["condition"]
                    and existing.damage_note == snapshot["damage_note"])
            if not same:
                raise HTTPException(409, "This lease already has a different check-out inspection")
            return {"success": True, "replayed": True, "lease_id": lease.id,
                    "model_id": lease.model_id, **snapshot, "inspection_id": existing.id,
                    "recorded_at": existing.inspected_at}
        row = FleetInspection(lease_id=lease.id, account_id=account.id, faction_id=lease.faction_id,
                              model_id=lease.model_id, fuel_percent=snapshot["fuel_percent"],
                              condition=snapshot["condition"], damage_note=snapshot["damage_note"],
                              inspected_at=int(time.time()))
        db.add(row)
        db.add(FactionActionLog(account_id=account.id, faction_id=lease.faction_id,
                                action_key="fleet.checkout_inspection",
                                details=f"{lease.model_id}:live fuel={snapshot['fuel_percent']};health={snapshot['health']}"))
        db.commit()
        return {"success": True, "lease_id": lease.id, "model_id": lease.model_id,
                **snapshot, "inspection_id": row.id, "recorded_at": row.inspected_at}

    @app.post("/v57/fleet/return-live")
    def v57_return_fleet_live(data: LeaseTokenOnly, account=Depends(current_account), db=Depends(db_dep)):
        db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.lease_token == data.lease_token,
            FactionVehicleLease.account_id == account.id,
        ).with_for_update())
        if not lease:
            raise HTTPException(404, "Faction vehicle lease not found")
        member = db.get(FactionMembership, account.id)
        if not member or member.faction_id != lease.faction_id:
            raise HTTPException(403, "Faction membership does not match this vehicle lease")
        existing = db.scalar(select(FleetReturn).where(FleetReturn.lease_id == lease.id))
        if existing:
            return {"success": True, "replayed": True, "returned": True,
                    "lease_id": lease.id, "model_id": lease.model_id,
                    "fuel_percent": existing.fuel_percent, "condition": existing.condition,
                    "damage_note": existing.damage_note, "return_id": existing.id,
                    "returned_at": existing.returned_at}
        if not lease.active:
            raise HTTPException(409, "Vehicle lease is closed without a live return inspection")
        snapshot = live_vehicle_snapshot(db, Base.metadata, lease)
        now = int(time.time())
        row = FleetReturn(lease_id=lease.id, account_id=account.id, faction_id=lease.faction_id,
                          model_id=lease.model_id, fuel_percent=snapshot["fuel_percent"],
                          condition=snapshot["condition"], damage_note=snapshot["damage_note"],
                          returned_at=now)
        lease.active = False
        db.add(row)
        db.add(FactionActionLog(account_id=account.id, faction_id=lease.faction_id,
                                action_key="fleet.return",
                                details=f"{lease.model_id}:live fuel={snapshot['fuel_percent']};health={snapshot['health']};odometer={snapshot['odometer_m']}"))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This vehicle lease has already been returned")
        return {"success": True, "returned": True, "lease_id": lease.id, "model_id": lease.model_id,
                **snapshot, "return_id": row.id, "returned_at": now}

    @app.get("/v57/fleet/history")
    def v57_fleet_history(limit: int = 50, account=Depends(current_account), db=Depends(db_dep)):
        member = db.get(FactionMembership, account.id)
        if not member:
            raise HTTPException(403, "Faction membership required")
        safe_limit = max(1, min(limit, 100))
        rows = db.scalars(select(FleetReturn).where(
            FleetReturn.account_id == account.id,
            FleetReturn.faction_id == member.faction_id
        ).order_by(FleetReturn.returned_at.desc()).limit(safe_limit)).all()
        return {"faction_id": member.faction_id, "returns": [
            {"lease_id": row.lease_id, "model_id": row.model_id, "fuel_percent": row.fuel_percent,
             "condition": row.condition, "damage_note": row.damage_note, "returned_at": row.returned_at}
            for row in rows
        ]}

    @app.post("/v57/fleet/inspection")
    def v57_inspect_fleet(data: FleetInspectionIn, account=Depends(current_account), db=Depends(db_dep)):
        db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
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
        if data.condition in ("minor_damage", "major_damage", "out_of_service") and len(data.damage_note.strip()) < 8:
            raise HTTPException(422, "Describe the vehicle damage (at least 8 characters)")
        existing = db.scalar(select(FleetInspection).where(FleetInspection.lease_id == lease.id))
        if existing:
            same = (
                existing.fuel_percent == data.fuel_percent
                and existing.condition == data.condition
                and existing.damage_note == data.damage_note.strip()
            )
            if not same:
                raise HTTPException(409, "This lease was already inspected with different data")
            return {"success": True, "replayed": True, "lease_id": lease.id,
                    "model_id": lease.model_id, "fuel_percent": existing.fuel_percent,
                    "condition": existing.condition, "inspection_id": existing.id,
                    "recorded_at": existing.inspected_at}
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
