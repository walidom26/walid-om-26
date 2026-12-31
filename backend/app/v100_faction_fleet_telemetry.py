"""V100 server-authoritative telemetry for issued faction vehicles."""
from __future__ import annotations

import math
import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, Float, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column


class FleetTelemetryIn(BaseModel):
    lease_token: str = Field(min_length=24, max_length=64)
    x: float = Field(ge=-10000, le=10000)
    y: float = Field(ge=-1000, le=10000)
    z: float = Field(ge=-10000, le=10000)
    heading: float = Field(default=0, ge=-3600, le=3600)
    speed: float = Field(default=0, ge=0, le=100)


class FleetCollisionIn(BaseModel):
    lease_token: str = Field(min_length=24, max_length=64)
    impact_speed: float = Field(ge=8, le=100)
    damage: int = Field(gt=0, le=100)


def register_v100_fleet_telemetry(app, Base, engine, current_account, db_dep,
                                  FactionMembership, FactionVehicleLease,
                                  FactionActionLog, vehicle_catalog):
    class FleetTelemetryState(Base):
        __tablename__ = "v100_faction_fleet_telemetry"
        __table_args__ = (UniqueConstraint("lease_id", name="uq_v100_fleet_telemetry_lease"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        lease_id: Mapped[int] = mapped_column(Integer, index=True)
        account_id: Mapped[int] = mapped_column(Integer, index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        model_id: Mapped[str] = mapped_column(String(48))
        x: Mapped[float] = mapped_column(Float)
        y: Mapped[float] = mapped_column(Float)
        z: Mapped[float] = mapped_column(Float)
        heading: Mapped[float] = mapped_column(Float, default=0)
        speed: Mapped[float] = mapped_column(Float, default=0)
        fuel_percent: Mapped[float] = mapped_column(Float, default=100)
        health: Mapped[int] = mapped_column(Integer, default=1000)
        odometer_m: Mapped[float] = mapped_column(Float, default=0)
        last_state_at: Mapped[int] = mapped_column(Integer, index=True)
        last_damage_at: Mapped[int] = mapped_column(Integer, default=0)

    Base.metadata.create_all(engine, tables=[FleetTelemetryState.__table__])

    def authorized_lease(data, account, db):
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.lease_token == data.lease_token,
            FactionVehicleLease.account_id == account.id,
            FactionVehicleLease.active == True,
        ).with_for_update())
        if not lease or lease.expires_at <= int(time.time()):
            raise HTTPException(409, "Faction vehicle lease is inactive or expired")
        member = db.get(FactionMembership, account.id)
        if not member or member.faction_id != lease.faction_id or not member.on_duty:
            raise HTTPException(403, "Active on-duty faction membership is required")
        catalog = vehicle_catalog.get(lease.model_id)
        if not catalog or catalog.get("faction") != lease.faction_id:
            raise HTTPException(409, "Faction vehicle catalog binding is invalid")
        return lease, catalog

    def state_payload(row):
        return {
            "lease_id": row.lease_id, "model_id": row.model_id,
            "position": {"x": row.x, "y": row.y, "z": row.z, "heading": row.heading},
            "speed": round(row.speed, 2), "fuel_percent": round(row.fuel_percent, 2),
            "health": row.health, "odometer_m": round(row.odometer_m, 2),
            "last_state_at": row.last_state_at,
        }

    @app.post("/v100/fleet/telemetry")
    def v100_fleet_telemetry(data: FleetTelemetryIn, account=Depends(current_account), db=Depends(db_dep)):
        lease, catalog = authorized_lease(data, account, db)
        now = int(time.time())
        max_speed = float(catalog.get("max_speed", 0))
        if max_speed <= 0 or data.speed > min(100.0, max_speed * 1.35):
            raise HTTPException(400, "Reported speed exceeds the faction vehicle limit")
        row = db.scalar(select(FleetTelemetryState).where(
            FleetTelemetryState.lease_id == lease.id
        ).with_for_update())
        if row is None:
            # Preserve this member's assigned model condition across lease renewals.
            previous = db.scalar(select(FleetTelemetryState).where(
                FleetTelemetryState.account_id == account.id,
                FleetTelemetryState.faction_id == lease.faction_id,
                FleetTelemetryState.model_id == lease.model_id,
            ).order_by(FleetTelemetryState.last_state_at.desc()).limit(1))
            row = FleetTelemetryState(
                lease_id=lease.id, account_id=account.id, faction_id=lease.faction_id,
                model_id=lease.model_id, x=data.x, y=data.y, z=data.z,
                heading=data.heading, speed=data.speed,
                fuel_percent=previous.fuel_percent if previous else 100.0,
                health=previous.health if previous else 1000,
                odometer_m=previous.odometer_m if previous else 0.0,
                last_state_at=now,
            )
            db.add(row)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(409, "Telemetry baseline already exists; retry with a fresh state read")
            db.refresh(row)
            return {"success": True, "baseline": True, **state_payload(row)}

        dx, dy, dz = data.x - row.x, data.y - row.y, data.z - row.z
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        # Enforce immobilization before replay and stale-session handling too;
        # otherwise a long disconnect could reset the baseline and move a wreck.
        if row.health <= 0 and distance > 1.0:
            raise HTTPException(409, "Faction vehicle is out of service and must be repaired before driving")
        elapsed = now - row.last_state_at
        if elapsed <= 0:
            if distance > 0.5:
                raise HTTPException(409, "Telemetry timestamp has not advanced; retry the next server interval")
            return {"success": True, "replayed": True, **state_payload(row)}
        if elapsed > 90:
            # Do not award distance across a disconnected interval; establish a fresh baseline.
            row.x, row.y, row.z = data.x, data.y, data.z
            row.heading, row.speed, row.last_state_at = data.heading, data.speed, now
            db.commit()
            db.refresh(row)
            return {"success": True, "baseline_reset": True, "distance_m": 0.0, **state_payload(row)}
        max_distance = min(650.0, max_speed * 1.35 * elapsed + 12.0)
        if distance > max_distance:
            raise HTTPException(409, "Vehicle movement rejected by server validation")
        fuel_rate = max(0.0, float(catalog.get("fuel_rate", 0)))
        fuel_used = (distance / 1000.0) * fuel_rate
        if fuel_used > row.fuel_percent + 0.001:
            raise HTTPException(400, "Faction vehicle has insufficient fuel")
        row.x, row.y, row.z = data.x, data.y, data.z
        row.heading, row.speed = data.heading, data.speed
        row.odometer_m += distance
        row.fuel_percent = max(0.0, row.fuel_percent - fuel_used)
        row.last_state_at = now
        db.commit()
        db.refresh(row)
        return {"success": True, "baseline": False, "distance_m": round(distance, 2),
                **state_payload(row)}

    @app.get("/v100/fleet/state")
    def v100_fleet_state(account=Depends(current_account), db=Depends(db_dep)):
        member = db.get(FactionMembership, account.id)
        if not member or not member.on_duty:
            return {"active": False, "state": None}
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.account_id == account.id,
            FactionVehicleLease.faction_id == member.faction_id,
            FactionVehicleLease.active == True,
            FactionVehicleLease.expires_at > int(time.time()),
        ).order_by(FactionVehicleLease.id.desc()).limit(1))
        if not lease:
            return {"active": False, "state": None}
        row = db.scalar(select(FleetTelemetryState).where(
            FleetTelemetryState.lease_id == lease.id,
            FleetTelemetryState.account_id == account.id,
        ))
        return {"active": True, "state": None if row is None else state_payload(row)}

    @app.post("/v100/fleet/collision")
    def v100_fleet_collision(data: FleetCollisionIn, account=Depends(current_account), db=Depends(db_dep)):
        lease, catalog = authorized_lease(data, account, db)
        if data.impact_speed > min(80.0, float(catalog.get("max_speed", 0)) * 1.1):
            raise HTTPException(400, "Impact speed exceeds the faction vehicle model limit")
        maximum = int(max(1.0, min(100.0, (data.impact_speed - 7.0) * 1.8)))
        if data.damage > maximum + 2:
            raise HTTPException(400, "Reported collision damage exceeds the server limit")
        row = db.scalar(select(FleetTelemetryState).where(
            FleetTelemetryState.lease_id == lease.id
        ).with_for_update())
        if row is None:
            raise HTTPException(409, "Vehicle telemetry baseline is required before collision reports")
        now = int(time.time())
        if now - row.last_damage_at < 2:
            raise HTTPException(429, "Collision damage report is cooling down")
        row.health = max(0, row.health - data.damage * 10)
        row.speed = 0.0
        row.last_damage_at = now
        db.add(FactionActionLog(
            account_id=account.id, faction_id=lease.faction_id,
            action_key="fleet.collision",
            details=f"{lease.model_id}:damage={data.damage};impact_speed={data.impact_speed:.1f};health={row.health}",
        ))
        db.commit()
        return {"success": True, "health": row.health, "damage": data.damage,
                "condition": "out_of_service" if row.health <= 0 else ("major_damage" if row.health < 350 else ("minor_damage" if row.health < 750 else "good"))}
