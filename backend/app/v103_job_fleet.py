"""Server-authoritative leases for mission-only bus and truck jobs.

This module deliberately does not create a second driving school or a second
licence system. It binds the existing V22 bus/trucker shifts to temporary
government vehicles and returns those vehicles when the shift closes.
"""
from __future__ import annotations

import json
import secrets
import time
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from sqlalchemy import (
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    insert,
    select,
    update,
)


BUS_JOB = "bus_driver"
TRUCK_JOB = "trucker"
JOB_MODELS = {
    BUS_JOB: "city_bus",
    TRUCK_JOB: "cargo_truck",
}
DEPOTS = {
    BUS_JOB: {"x": -82.0, "z": -18.0, "name": "محطة الحافلات المركزية"},
    TRUCK_JOB: {"x": -4200.0, "z": 0.0, "name": "مستودع الميناء"},
}
DEPOT_RADIUS_M = 45.0
VEHICLE_PRESENCE_RADIUS_M = 35.0
SESSION_TTL_SECONDS = 4 * 60 * 60
POSE_MAX_AGE_SECONDS = 10


def register_v103_job_fleet(app, context):
    Base = context["Base"]
    engine = context["engine"]
    Account = context["Account"]
    Profile = context["Profile"]
    JobRun = context["JobRun"]
    OwnedVehicle = context["OwnedVehicle"]
    PlayerState = context["PlayerState"]
    current_account = context["current_account"]
    serialized_write_db_dep = context["serialized_write_db_dep"]
    current_world_position = context["current_world_position"]
    vehicle_catalog = context["vehicle_catalog"]

    fleet_sessions = Table(
        "v103_job_fleet_sessions",
        Base.metadata,
        Column("id", Integer, primary_key=True, autoincrement=True),
        Column("account_id", Integer, ForeignKey("accounts.id"), nullable=False),
        Column("server_id", String(32), nullable=False),
        Column("job_run_id", Integer, ForeignKey("job_runs.id"), nullable=False),
        Column("job_id", String(32), nullable=False),
        Column("vehicle_id", Integer, ForeignKey("owned_vehicles.id"), nullable=False),
        Column("status", String(16), nullable=False, default="active"),
        Column("issued_at", Integer, nullable=False),
        Column("expires_at", Integer, nullable=False),
        Column("returned_at", Integer, nullable=True),
        Index("ix_v103_job_fleet_owner_status", "account_id", "server_id", "status"),
        Index("ix_v103_job_fleet_run_status", "job_run_id", "status"),
        extend_existing=True,
    )
    Base.metadata.create_all(engine, tables=[fleet_sessions])

    def is_job_fleet_vehicle_model(vehicle) -> bool:
        if str(getattr(vehicle, "model_id", "")) in {"city_bus", "cargo_truck"}:
            return True
        try:
            extras = json.loads(getattr(vehicle, "extras_json", "[]") or "[]")
        except (TypeError, ValueError):
            extras = []
        return isinstance(extras, list) and "job_fleet" in extras

    def _active_session(db, vehicle_id: int, account, now: int):
        return db.execute(
            select(fleet_sessions).where(
                fleet_sessions.c.vehicle_id == int(vehicle_id),
                fleet_sessions.c.account_id == int(account.id),
                fleet_sessions.c.server_id == str(account.server_id),
                fleet_sessions.c.status == "active",
                fleet_sessions.c.expires_at > int(now),
            ).order_by(fleet_sessions.c.id.desc()).limit(1)
        ).mappings().first()

    def authorize_vehicle(db, vehicle, account, now: int) -> bool:
        """Return True for a valid job fleet vehicle; False for ordinary cars.

        Bus/truck model IDs are always protected, including legacy rows without
        the job_fleet marker. The marker alone is also not enough to authorize
        driving: there must be a current shift-specific fleet session.
        """
        model_id = str(getattr(vehicle, "model_id", ""))
        spec = vehicle_catalog.get(model_id, {})
        category = str(spec.get("category", "")).lower()
        marked = is_job_fleet_vehicle_model(vehicle)
        heavy_model = model_id in {"city_bus", "cargo_truck"} or category in {"bus", "truck"}

        if not heavy_model and not marked:
            return False
        if not heavy_model or not marked:
            raise HTTPException(403, "الحافلات والشاحنات الحكومية مخصصة لورديات النقل فقط")
        if int(vehicle.owner_account_id) != int(account.id):
            raise HTTPException(403, "مركبة المهمة ليست بعهدتك")
        expected_job = BUS_JOB if model_id == "city_bus" else TRUCK_JOB
        session = _active_session(db, int(vehicle.id), account, now)
        if not session or str(session["job_id"]) != expected_job:
            raise HTTPException(403, "لا توجد عهدة فعالة لهذه المركبة في وردية النقل الحالية")
        run = db.get(JobRun, int(session["job_run_id"]))
        profile = db.get(Profile, int(account.id))
        if (
            not run
            or int(run.account_id) != int(account.id)
            or str(run.status) != "active"
            or str(run.job_id) != expected_job
            or int(run.id) != int(session["job_run_id"])
            or not profile
            or str(profile.job) != expected_job
        ):
            raise HTTPException(403, "وردية النقل المرتبطة بالمركبة لم تعد فعالة")
        return True

    def require_active_vehicle_for_progress(db, account, run, current_position, now: int):
        session = db.execute(
            select(fleet_sessions).where(
                fleet_sessions.c.account_id == int(account.id),
                fleet_sessions.c.server_id == str(account.server_id),
                fleet_sessions.c.job_run_id == int(run.id),
                fleet_sessions.c.job_id == str(run.job_id),
                fleet_sessions.c.status == "active",
                fleet_sessions.c.expires_at > int(now),
            ).order_by(fleet_sessions.c.id.desc()).limit(1)
        ).mappings().first()
        if not session:
            raise HTTPException(403, "استلم مركبة النقل الحكومية من مستودع المهمة أولاً")
        vehicle = db.scalar(
            select(OwnedVehicle).where(
                OwnedVehicle.id == int(session["vehicle_id"]),
                OwnedVehicle.owner_account_id == int(account.id),
            ).with_for_update()
        )
        if (
            not vehicle
            or vehicle.stored
            or not vehicle.lease_token
            or int(vehicle.lease_until or 0) <= int(now)
        ):
            raise HTTPException(409, "مركبة الوردية غير مستلمة أو انتهت صلاحية قيادتها")
        state_age = int(now) - int(vehicle.last_state_at or 0)
        if state_age < 0 or state_age > POSE_MAX_AGE_SECONDS:
            raise HTTPException(
                409,
                detail={
                    "message": "أرسل حالة مركبة النقل الحالية إلى الخادم قبل تسجيل المرحلة.",
                    "vehicle_state_age": state_age,
                },
            )
        distance = (
            (float(current_position["x"]) - float(vehicle.world_x)) ** 2
            + (float(current_position["z"]) - float(vehicle.world_z)) ** 2
        ) ** 0.5
        if distance > VEHICLE_PRESENCE_RADIUS_M:
            raise HTTPException(
                409,
                detail={
                    "message": "يجب تنفيذ مرحلة النقل بالقرب من الحافلة أو الشاحنة الحكومية.",
                    "distance_m": round(distance, 1),
                    "max_distance_m": VEHICLE_PRESENCE_RADIUS_M,
                },
            )
        return vehicle

    def reconcile_expired_sessions(db, account, now: int):
        """Return all this account's expired government assets on its current server."""
        expired_runs = db.execute(
            select(fleet_sessions.c.job_run_id)
            .where(
                fleet_sessions.c.account_id == int(account.id),
                fleet_sessions.c.server_id == str(account.server_id),
                fleet_sessions.c.status == "active",
                fleet_sessions.c.expires_at <= int(now),
            )
            .distinct()
        ).scalars().all()
        returned = []
        for job_run_id in expired_runs:
            returned.extend(close_for_run(db, int(job_run_id), "expired", int(now)))
        return sorted(set(returned))

    def close_for_run(db, job_run_id: int, final_status: str, now: int):
        if final_status not in {"completed", "cancelled", "expired"}:
            raise ValueError("Unsupported fleet close status")
        rows = db.execute(
            select(fleet_sessions).where(
                fleet_sessions.c.job_run_id == int(job_run_id),
                fleet_sessions.c.status == "active",
            ).order_by(fleet_sessions.c.id.asc())
        ).mappings().all()
        returned_ids = []
        for session in rows:
            vehicle = db.scalar(
                select(OwnedVehicle).where(
                    OwnedVehicle.id == int(session["vehicle_id"])
                ).with_for_update()
            )
            if vehicle:
                vehicle.stored = True
                vehicle.locked = True
                vehicle.lease_token = None
                vehicle.lease_until = 0
                vehicle.last_reported_speed = 0.0
                depot = DEPOTS.get(str(session["job_id"]), DEPOTS[BUS_JOB])
                vehicle.world_x = float(depot["x"])
                vehicle.world_y = 0.55
                vehicle.world_z = float(depot["z"])
                vehicle.last_state_at = int(now)
                returned_ids.append(int(vehicle.id))
        db.execute(
            update(fleet_sessions)
            .where(
                fleet_sessions.c.job_run_id == int(job_run_id),
                fleet_sessions.c.status == "active",
            )
            .values(status=final_status, returned_at=int(now))
        )
        return returned_ids

    @app.post("/rp/job-fleet/dispatch")
    def dispatch_job_fleet(
        account=Depends(current_account),
        db=Depends(serialized_write_db_dep),
    ):
        now = int(time.time())
        profile = db.scalar(
            select(Profile).where(Profile.account_id == int(account.id)).with_for_update()
        )
        if not profile or str(profile.job) not in JOB_MODELS:
            raise HTTPException(403, "اختر مهنة سائق الحافلة أو نقل البضائع أولاً")
        job_id = str(profile.job)
        run = db.scalar(
            select(JobRun).where(
                JobRun.account_id == int(account.id),
                JobRun.job_id == job_id,
                JobRun.status == "active",
            ).with_for_update().order_by(JobRun.id.desc())
        )
        if not run:
            raise HTTPException(409, "ابدأ وردية النقل من لوحة الوظائف قبل استلام المركبة")
        pose = current_world_position(int(account.id))
        if pose is None:
            raise HTTPException(409, detail={
                "message": "اتصل بعالم المدينة وأرسل موقعاً حديثاً قبل استلام مركبة النقل.",
                "reason": "fresh_world_pose_required",
            })
        depot = DEPOTS[job_id]
        depot_distance = (
            (float(pose["x"]) - depot["x"]) ** 2
            + (float(pose["z"]) - depot["z"]) ** 2
        ) ** 0.5
        if depot_distance > DEPOT_RADIUS_M:
            raise HTTPException(
                409,
                detail={
                    "message": "يجب استلام المركبة من مستودع المهنة الصحيح.",
                    "depot": depot["name"],
                    "distance_m": round(depot_distance, 1),
                    "max_distance_m": DEPOT_RADIUS_M,
                },
            )

        active = db.execute(
            select(fleet_sessions).where(
                fleet_sessions.c.account_id == int(account.id),
                fleet_sessions.c.server_id == str(account.server_id),
                fleet_sessions.c.status == "active",
            ).order_by(fleet_sessions.c.id.desc()).limit(1)
        ).mappings().first()
        if active and int(active["expires_at"]) > now:
            if int(active["job_run_id"]) != int(run.id) or str(active["job_id"]) != job_id:
                raise HTTPException(409, "لديك عهدة نقل مرتبطة بورديّة أخرى")
            existing_vehicle = db.get(OwnedVehicle, int(active["vehicle_id"]))
            if not existing_vehicle:
                raise HTTPException(409, "سجل مركبة الوردية غير موجود؛ اطلب مراجعة الإدارة")
            return {
                "success": True,
                "session_id": int(active["id"]),
                "vehicle_id": int(existing_vehicle.id),
                "model_id": str(existing_vehicle.model_id),
                "job_id": job_id,
                "vehicle_is_out": not bool(existing_vehicle.stored)
                    and int(existing_vehicle.lease_until or 0) > now,
                "expires_at": int(active["expires_at"]),
                "already_assigned": True,
            }
        if active:
            close_for_run(db, int(active["job_run_id"]), "expired", now)

        model_id = JOB_MODELS[job_id]
        spec = vehicle_catalog.get(model_id)
        if not spec or int(spec.get("price", 0)) != 0:
            raise HTTPException(500, "Mission-only vehicle catalog is not configured")
        # Reuse one account-owned government asset across shifts; never create
        # unlimited duplicate buses/trucks when a player repeats a job.
        vehicle = db.scalar(
            select(OwnedVehicle).where(
                OwnedVehicle.owner_account_id == int(account.id),
                OwnedVehicle.model_id == model_id,
                OwnedVehicle.extras_json.like("%job_fleet%"),
            ).order_by(OwnedVehicle.id.desc()).limit(1).with_for_update()
        )
        if vehicle:
            vehicle.stored = True
            vehicle.locked = True
            vehicle.lease_token = None
            vehicle.lease_until = 0
            vehicle.last_reported_speed = 0.0
            vehicle.world_x = depot["x"]
            vehicle.world_y = 0.55
            vehicle.world_z = depot["z"]
            vehicle.last_state_at = now
        else:
            vehicle = OwnedVehicle(
                owner_account_id=int(account.id),
                model_id=model_id,
                display_name=str(spec.get("name", model_id)),
                plate=("WCF" if job_id == BUS_JOB else "WCT") + secrets.token_hex(3).upper(),
                extras_json='["job_fleet"]',
                stored=True,
                locked=True,
                world_x=float(depot["x"]),
                world_y=0.55,
                world_z=float(depot["z"]),
                world_heading=0.0,
                last_state_at=now,
            )
            db.add(vehicle)
            db.flush()

        result = db.execute(
            insert(fleet_sessions).values(
                account_id=int(account.id),
                server_id=str(account.server_id),
                job_run_id=int(run.id),
                job_id=job_id,
                vehicle_id=int(vehicle.id),
                status="active",
                issued_at=now,
                expires_at=now + SESSION_TTL_SECONDS,
                returned_at=None,
            )
        )
        session_id = int(result.inserted_primary_key[0])
        player_state = db.get(PlayerState, int(account.id))
        if player_state:
            player_state.x = float(pose["x"])
            player_state.y = 0.15
            player_state.z = float(pose["z"])
            player_state.updated_at = datetime.now(timezone.utc)
        else:
            db.add(PlayerState(
                account_id=int(account.id),
                x=float(pose["x"]),
                y=0.15,
                z=float(pose["z"]),
                heading=0.0,
                updated_at=datetime.now(timezone.utc),
            ))
        db.commit()
        return {
            "success": True,
            "session_id": session_id,
            "vehicle_id": int(vehicle.id),
            "model_id": model_id,
            "job_id": job_id,
            "depot": depot["name"],
            "vehicle_is_out": False,
            "already_assigned": False,
            "expires_at": now + SESSION_TTL_SECONDS,
        }

    return {
        "authorize_vehicle": authorize_vehicle,
        "require_active_vehicle_for_progress": require_active_vehicle_for_progress,
        "close_for_run": close_for_run,
        "reconcile_expired_sessions": reconcile_expired_sessions,
        "is_job_fleet_vehicle_model": is_job_fleet_vehicle_model,
    }
