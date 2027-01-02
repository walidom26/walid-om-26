"""V103: practical civilian driving school and job-only public transport fleet.

All training progress is checked against the server's current vehicle lease and
server-saved vehicle position. Temporary school cars and job-fleet vehicles are
never returned as civilian garage inventory and cannot be traded.
"""
import json
import math
import secrets
import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text


DRIVING_ROUTE = [
    {
        "id": "hospital_stop_line",
        "name": "إشارة التوقف قرب المستشفى",
        "x": 0.0,
        "z": -1354.0,
        "radius": 22.0,
        "min_seconds": 12,
        "max_speed": 1.5,
        "rule": "توقف تماماً قبل خط الوقوف ثم تابع بأمان.",
    },
    {
        "id": "downtown_pedestrian_crossing",
        "name": "ممر المشاة وسط المدينة",
        "x": 62.0,
        "z": 14.0,
        "radius": 24.0,
        "min_seconds": 18,
        "max_speed": 8.0,
        "rule": "خفف السرعة واحترم أولوية المشاة.",
    },
    {
        "id": "dealership_roundabout",
        "name": "تقاطع ومعبر المعارض",
        "x": 112.0,
        "z": 30.0,
        "radius": 22.0,
        "min_seconds": 18,
        "max_speed": 22.0,
        "rule": "ادخل التقاطع بهدوء وحافظ على المسار.",
    },
    {
        "id": "driving_school_parking",
        "name": "موقف مدرسة القيادة",
        "x": 320.0,
        "z": -1428.0,
        "radius": 20.0,
        "min_seconds": 18,
        "max_speed": 1.5,
        "rule": "أوقف المركبة داخل الموقف وأنهِ الركن بأمان.",
    },
]


def register_v103(
    app,
    engine,
    current_account,
    db_dep,
    serialized_write_db_dep,
    Profile,
    WalletTransaction,
    OwnedVehicle,
    PlayerState,
    JobRun,
    vehicle_catalog,
    live_world,
):
    serial = "BIGSERIAL" if engine.dialect.name == "postgresql" else "INTEGER"
    def live_position(account):
        account_id = int(account.id)
        active = live_world.by_account.get(account_id)
        if not active or len(active) < 2:
            raise HTTPException(409, "يجب الاتصال بعالم المدينة قبل بدء التدريب أو استلام مركبة الوردية")
        room, websocket = active
        if not str(room).startswith(str(account.server_id) + ":"):
            raise HTTPException(403, "جلسة اللعب لا تطابق خادم الشخصية")
        current = live_world.rooms.get(room, {}).get(account_id)
        if not current or current.get("ws") is not websocket:
            raise HTTPException(409, "جلسة العالم الحي غير صالحة؛ أعد الاتصال وحاول مجدداً")
        state = current.get("state")
        last_pose = live_world.last_pose.get(account_id)
        if not isinstance(state, dict) or not last_pose or len(last_pose) < 4:
            raise HTTPException(409, "موقع اللاعب الحي غير متاح؛ تحرك قليلاً ثم أعد المحاولة")
        try:
            age = time.monotonic() - float(last_pose[3])
            position = (
                float(state.get("x", 0.0)),
                float(state.get("y", 0.15)),
                float(state.get("z", 0.0)),
            )
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(409, "تعذر التحقق من موقع اللاعب الحي")
        if age < 0.0 or age > 8.0 or not all(math.isfinite(value) for value in position):
            raise HTTPException(409, "موقع اللاعب غير محدث؛ تحرك قليلاً ثم أعد المحاولة")
        return position

    with engine.begin() as conn:
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS v103_driving_school_sessions (
                id {serial} PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                server_id VARCHAR(40) NOT NULL,
                application_id INTEGER NOT NULL REFERENCES v28_license_applications(id),
                vehicle_id INTEGER NOT NULL REFERENCES owned_vehicles(id),
                session_token VARCHAR(64) NOT NULL UNIQUE,
                stage INTEGER NOT NULL DEFAULT 0,
                status VARCHAR(16) NOT NULL DEFAULT 'active',
                started_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                completed_at INTEGER NOT NULL DEFAULT 0
            )
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_v103_driving_school_owner
            ON v103_driving_school_sessions(account_id, server_id, id)
        """))
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS v103_job_fleet_sessions (
                id {serial} PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                server_id VARCHAR(40) NOT NULL,
                job_run_id INTEGER NOT NULL REFERENCES job_runs(id),
                job_id VARCHAR(32) NOT NULL,
                vehicle_id INTEGER NOT NULL REFERENCES owned_vehicles(id),
                status VARCHAR(16) NOT NULL DEFAULT 'active',
                issued_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                returned_at INTEGER NOT NULL DEFAULT 0
            )
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_v103_job_fleet_owner_status
            ON v103_job_fleet_sessions(account_id, server_id, status, id)
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_v103_job_fleet_run
            ON v103_job_fleet_sessions(job_run_id, status)
        """))

    class DrivingSchoolSessionIn(BaseModel):
        session_id: int = Field(gt=0)
        session_token: str = Field(min_length=32, max_length=64)

    def session_payload(row):
        stage = int(row["stage"])
        next_checkpoint = DRIVING_ROUTE[stage] if row["status"] == "active" and stage < len(DRIVING_ROUTE) else None
        return {
            "session_id": int(row["id"]),
            "session_token": str(row["session_token"]),
            "status": str(row["status"]),
            "completed_stages": stage,
            "required_stages": len(DRIVING_ROUTE),
            "training_vehicle_id": int(row["vehicle_id"]),
            "expires_at": int(row["expires_at"]),
            "next_checkpoint": next_checkpoint,
        }

    def active_license(db, account_id, server_id, now):
        return db.execute(text("""
            SELECT id, expires_at FROM v28_license_applications
            WHERE account_id=:account AND server_id=:server AND license_type='car'
              AND status='active' AND expires_at>:now
            ORDER BY id DESC LIMIT 1
        """), {"account": account_id, "server": server_id, "now": now}).mappings().first()

    def store_training_vehicle(db, vehicle_id, account_id):
        vehicle = db.scalar(select(OwnedVehicle).where(
            OwnedVehicle.id == vehicle_id,
            OwnedVehicle.owner_account_id == account_id,
        ).with_for_update())
        if vehicle and '"driving_school"' in (vehicle.extras_json or ""):
            vehicle.stored = True
            vehicle.locked = True
            vehicle.lease_token = None
            vehicle.lease_until = 0
            vehicle.last_reported_speed = 0.0
        return vehicle

    def latest_session(db, account):
        return db.execute(text("""
            SELECT * FROM v103_driving_school_sessions
            WHERE account_id=:account AND server_id=:server
            ORDER BY id DESC LIMIT 1
        """), {"account": account.id, "server": account.server_id}).mappings().first()

    @app.get("/rp/driving-school/state")
    def driving_school_state(account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        row = latest_session(db, account)
        if row and row["status"] == "active" and int(row["expires_at"]) <= now:
            db.execute(text("""
                UPDATE v103_driving_school_sessions
                SET status='expired', updated_at=:now
                WHERE id=:id AND status='active'
            """), {"now": now, "id": row["id"]})
            store_training_vehicle(db, int(row["vehicle_id"]), account.id)
            db.commit()
            row = latest_session(db, account)
        license_row = db.execute(text("""
            SELECT id, status, expires_at FROM v28_license_applications
            WHERE account_id=:account AND server_id=:server AND license_type='car'
            ORDER BY id DESC LIMIT 1
        """), {"account": account.id, "server": account.server_id}).mappings().first()
        return {
            "success": True,
            "license": None if not license_row else {
                "application_id": int(license_row["id"]),
                "status": str(license_row["status"]),
                "expires_at": int(license_row["expires_at"]),
                "active": str(license_row["status"]) == "active" and int(license_row["expires_at"]) > now,
            },
            "session": session_payload(row) if row else None,
            "course": [
                {"stage": i + 1, "name": item["name"], "rule": item["rule"]}
                for i, item in enumerate(DRIVING_ROUTE)
            ],
            "motorcycle_license_required": False,
            "car_license_required": True,
            "car_driving_course_optional": False,
        }

    @app.post("/rp/driving-school/enroll")
    def driving_school_enroll(account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        now = int(time.time())
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "Citizen profile not found")
        if active_license(db, account.id, account.server_id, now):
            raise HTTPException(409, "Your car driving licence is already active")
        latest = db.execute(text("""
            SELECT * FROM v28_license_applications
            WHERE account_id=:account AND server_id=:server AND license_type='car'
            ORDER BY id DESC LIMIT 1
        """), {"account": account.id, "server": account.server_id}).mappings().first()
        if latest and latest["status"] in ("applied", "written_passed"):
            return {"success": True, "application_id": int(latest["id"]),
                    "status": str(latest["status"]), "fee": 0, "already_enrolled": True}
        fee = 500
        if profile.bank < fee:
            raise HTTPException(400, "Insufficient bank balance for driving school enrollment")
        profile.bank -= fee
        application = db.execute(text("""
            INSERT INTO v28_license_applications(account_id,server_id,license_type,status,applied_at)
            VALUES(:account,:server,'car','applied',:now) RETURNING id
        """), {"account": account.id, "server": account.server_id, "now": now}).first()
        db.add(WalletTransaction(
            account_id=account.id, amount=-fee, kind="license_fee",
            reason="driving_school:car_practical_course",
        ))
        db.execute(text("""
            INSERT INTO v28_civic_audit(actor_id,target_id,action,details,created_at)
            VALUES(:actor,:target,'driving_school_enroll','car practical course',:now)
        """), {"actor": account.id, "target": account.id, "now": now})
        db.commit()
        return {"success": True, "application_id": int(application[0]),
                "status": "applied", "fee": fee, "bank": profile.bank}

    @app.post("/rp/driving-school/start")
    def driving_school_start(account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        now = int(time.time())
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "Citizen profile not found")
        if active_license(db, account.id, account.server_id, now):
            raise HTTPException(409, "Your car driving licence is already active")
        current = latest_session(db, account)
        if current and current["status"] == "active" and int(current["expires_at"]) > now:
            current_vehicle = db.get(OwnedVehicle, int(current["vehicle_id"]))
            vehicle_is_out = bool(current_vehicle and not current_vehicle.stored and int(current_vehicle.lease_until) > now)
            return {"success": True, **session_payload(current), "resumed": True, "vehicle_is_out": vehicle_is_out}
        live_x, live_y, live_z = live_position(account)
        school_distance = ((live_x - 320.0) ** 2 + (live_z + 1350.0) ** 2) ** 0.5
        if school_distance > 55.0:
            raise HTTPException(409, detail={
                "message": "توجه إلى مدخل مدرسة تعليم السياقة لبدء الحصة العملية.",
                "school_position": {"x": 320.0, "z": -1350.0},
                "distance_m": round(school_distance, 1),
            })
        application = db.execute(text("""
            SELECT * FROM v28_license_applications
            WHERE account_id=:account AND server_id=:server AND license_type='car'
              AND status IN ('applied','written_passed')
            ORDER BY id DESC LIMIT 1
        """), {"account": account.id, "server": account.server_id}).mappings().first()
        if not application:
            raise HTTPException(409, "Enroll in the driving school before starting the practical course")
        vehicle = db.scalars(select(OwnedVehicle).where(
            OwnedVehicle.owner_account_id == account.id,
            OwnedVehicle.model_id == "compact_sedan",
            OwnedVehicle.extras_json.like('%driving_school%'),
        ).order_by(OwnedVehicle.id.desc())).first()
        if vehicle is None:
            plate = "WCD" + secrets.token_hex(3).upper()
            vehicle = OwnedVehicle(
                owner_account_id=account.id,
                model_id="compact_sedan",
                display_name="سيارة تدريب مدرسة القيادة",
                plate=plate,
                color="#F2F2EE",
                health=1000,
                fuel=100.0,
                stored=True,
                locked=True,
                extras_json='["driving_school"]',
                world_x=320.0,
                world_y=0.55,
                world_z=-1350.0,
            )
            db.add(vehicle)
            db.flush()
        else:
            vehicle.stored = True
            vehicle.locked = True
            vehicle.lease_token = None
            vehicle.lease_until = 0
            vehicle.fuel = 100.0
            vehicle.health = 1000
            vehicle.world_x = 320.0
            vehicle.world_y = 0.55
            vehicle.world_z = -1350.0
        token = secrets.token_urlsafe(36)
        expires = now + 45 * 60
        result = db.execute(text("""
            INSERT INTO v103_driving_school_sessions(
                account_id,server_id,application_id,vehicle_id,session_token,
                stage,status,started_at,updated_at,expires_at
            ) VALUES(:account,:server,:application,:vehicle,:token,0,'active',:now,:now,:expires)
            RETURNING id
        """), {
            "account": account.id, "server": account.server_id,
            "application": int(application["id"]), "vehicle": int(vehicle.id),
            "token": token, "now": now, "expires": expires,
        }).first()
        db.commit()
        session = db.execute(text("""
            SELECT * FROM v103_driving_school_sessions WHERE id=:id
        """), {"id": int(result[0])}).mappings().first()
        return {"success": True, **session_payload(session), "resumed": False,
                "vehicle_is_out": False, "vehicle_plate": vehicle.plate,
                "spawn_position": {"x": 320.0, "y": 0.55, "z": -1370.0}}

    @app.post("/rp/driving-school/checkpoint")
    def driving_school_checkpoint(data: DrivingSchoolSessionIn, account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        now = int(time.time())
        session = db.execute(text("""
            SELECT * FROM v103_driving_school_sessions
            WHERE id=:id AND account_id=:account AND server_id=:server
            FOR UPDATE
        """ if engine.dialect.name == "postgresql" else """
            SELECT * FROM v103_driving_school_sessions
            WHERE id=:id AND account_id=:account AND server_id=:server
        """), {"id": data.session_id, "account": account.id, "server": account.server_id}).mappings().first()
        if not session or session["status"] != "active":
            raise HTTPException(404, "Active driving school session not found")
        if not secrets.compare_digest(str(session["session_token"]), data.session_token):
            raise HTTPException(403, "Invalid driving school session token")
        if int(session["expires_at"]) <= now:
            db.execute(text("UPDATE v103_driving_school_sessions SET status='expired',updated_at=:now WHERE id=:id"),
                       {"now": now, "id": data.session_id})
            store_training_vehicle(db, int(session["vehicle_id"]), account.id)
            db.commit()
            raise HTTPException(409, "Driving school session expired")
        vehicle = db.scalar(select(OwnedVehicle).where(
            OwnedVehicle.id == int(session["vehicle_id"]),
            OwnedVehicle.owner_account_id == account.id,
        ).with_for_update())
        if not vehicle or '"driving_school"' not in (vehicle.extras_json or ""):
            raise HTTPException(409, "Training vehicle is unavailable")
        if vehicle.stored or not vehicle.lease_token or int(vehicle.lease_until) <= now:
            raise HTTPException(409, "Take the school car out of the garage before submitting a checkpoint")
        vehicle_state_age = now - int(vehicle.last_state_at or 0)
        if vehicle_state_age < 0 or vehicle_state_age > 10:
            raise HTTPException(409, detail={
                "message": "حالة سيارة التدريب قديمة؛ أعد الاتصال وأرسل موقع المركبة الحالي.",
                "vehicle_state_age": vehicle_state_age,
            })
        stage = int(session["stage"])
        if stage >= len(DRIVING_ROUTE):
            raise HTTPException(409, "Driving course is already complete")
        checkpoint = DRIVING_ROUTE[stage]
        elapsed = now - int(session["updated_at"])
        if elapsed < int(checkpoint["min_seconds"]):
            raise HTTPException(429, detail={
                "message": "أكمل وقت التدريب الميداني قبل تسجيل هذه النقطة.",
                "retry_after": int(checkpoint["min_seconds"]) - elapsed,
            })
        distance = ((float(vehicle.world_x) - float(checkpoint["x"])) ** 2
                    + (float(vehicle.world_z) - float(checkpoint["z"])) ** 2) ** 0.5
        if distance > float(checkpoint["radius"]):
            raise HTTPException(409, detail={
                "message": "قد سيارتك إلى نقطة التدريب المحددة على الخريطة.",
                "distance_m": round(distance, 1),
                "required_radius_m": float(checkpoint["radius"]),
                "checkpoint": checkpoint["name"],
            })
        speed = float(vehicle.last_reported_speed or 0.0)
        if speed > float(checkpoint["max_speed"]):
            raise HTTPException(409, detail={
                "message": "خفف السرعة وأعد المحاولة عند نقطة التدريب.",
                "reported_speed": round(speed, 1),
                "maximum_speed": float(checkpoint["max_speed"]),
            })
        next_stage = stage + 1
        db.execute(text("""
            UPDATE v103_driving_school_sessions SET stage=:stage,updated_at=:now WHERE id=:id
        """), {"stage": next_stage, "now": now, "id": data.session_id})
        if next_stage >= len(DRIVING_ROUTE):
            expires = now + 365 * 86400
            db.execute(text("""
                UPDATE v28_license_applications
                SET status='active',exam_score=0,exam_attempts=0,
                    examiner_id=NULL,decision_reason='V103 practical driving course completed; written exam not required',
                    decided_at=:now,expires_at=:expires
                WHERE id=:application AND account_id=:account AND server_id=:server AND license_type='car'
            """), {"now": now, "expires": expires, "application": int(session["application_id"]), "account": account.id, "server": account.server_id})
            db.execute(text("""
                UPDATE v103_driving_school_sessions
                SET status='completed',completed_at=:now,updated_at=:now WHERE id=:id
            """), {"now": now, "id": data.session_id})
            store_training_vehicle(db, int(vehicle.id), account.id)
            db.execute(text("""
                INSERT INTO v28_civic_audit(actor_id,target_id,action,details,created_at)
                VALUES(:actor,:target,'driving_school_pass',:details,:now)
            """), {"actor": account.id, "target": account.id,
                    "details": f"session={data.session_id};stages={next_stage}/{len(DRIVING_ROUTE)}",
                    "now": now})
            db.commit()
            return {"success": True, "completed": True, "status": "active",
                    "expires_at": expires, "completed_stages": next_stage,
                    "required_stages": len(DRIVING_ROUTE), "next_checkpoint": None,
                    "training_vehicle_id": int(vehicle.id)}
        db.commit()
        updated = db.execute(text("""
            SELECT * FROM v103_driving_school_sessions WHERE id=:id
        """), {"id": data.session_id}).mappings().first()
        return {"success": True, "completed": False, **session_payload(updated),
                "last_checkpoint": checkpoint["name"]}

    @app.post("/rp/driving-school/cancel")
    def driving_school_cancel(data: DrivingSchoolSessionIn, account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        session = db.execute(text("""
            SELECT * FROM v103_driving_school_sessions
            WHERE id=:id AND account_id=:account AND server_id=:server
        """), {"id": data.session_id, "account": account.id, "server": account.server_id}).mappings().first()
        if not session or session["status"] != "active":
            raise HTTPException(404, "Active driving school session not found")
        if not secrets.compare_digest(str(session["session_token"]), data.session_token):
            raise HTTPException(403, "Invalid driving school session token")
        now = int(time.time())
        db.execute(text("""
            UPDATE v103_driving_school_sessions SET status='cancelled',updated_at=:now WHERE id=:id
        """), {"now": now, "id": data.session_id})
        store_training_vehicle(db, int(session["vehicle_id"]), account.id)
        db.commit()
        return {"success": True, "status": "cancelled", "vehicle_id": int(session["vehicle_id"]), "next_checkpoint": None}

    @app.post("/rp/job-fleet/dispatch")
    def dispatch_job_fleet(account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile or profile.job not in ("bus_driver", "trucker"):
            raise HTTPException(403, "Select the bus-driver or trucker career first")
        job_id = str(profile.job)
        run = db.scalar(select(JobRun).where(
            JobRun.account_id == account.id,
            JobRun.job_id == job_id,
            JobRun.status == "active",
        ).with_for_update())
        if not run:
            raise HTTPException(409, "Start your transport shift before collecting its vehicle")
        live_x, live_y, live_z = live_position(account)
        depot = {"bus_driver": {"x": -82.0, "z": -18.0, "name": "محطة الحافلات المركزية"},
                 "trucker": {"x": -4200.0, "z": 0.0, "name": "مستودع الميناء"}}[job_id]
        depot_distance = ((live_x - depot["x"]) ** 2
                          + (live_z - depot["z"]) ** 2) ** 0.5
        if depot_distance > 45.0:
            raise HTTPException(409, detail={
                "message": f"توجه إلى {depot['name']} لاستلام مركبة الوردية.",
                "depot": depot,
                "distance_m": round(depot_distance, 1),
                "required_radius_m": 45.0,
            })
        model_id = "city_bus" if job_id == "bus_driver" else "cargo_truck"
        now = int(time.time())
        existing_session = db.execute(text("""
            SELECT * FROM v103_job_fleet_sessions
            WHERE account_id=:account AND server_id=:server AND status='active'
            ORDER BY id DESC LIMIT 1
        """), {"account": account.id, "server": account.server_id}).mappings().first()
        if existing_session and int(existing_session["expires_at"]) > now:
            if int(existing_session["job_run_id"]) == int(run.id) and str(existing_session["job_id"]) == job_id:
                existing_vehicle = db.get(OwnedVehicle, int(existing_session["vehicle_id"]))
                vehicle_is_out = bool(
                    existing_vehicle and not existing_vehicle.stored
                    and int(existing_vehicle.lease_until or 0) > now
                )
                return {"success": True, "session_id": int(existing_session["id"]),
                        "vehicle_id": int(existing_session["vehicle_id"]), "job_id": job_id,
                        "already_dispatched": True, "vehicle_is_out": vehicle_is_out,
                        "message": "مركبة الوردية مخصصة بالفعل؛ استلمها من مستودع الوظيفة."}
            raise HTTPException(409, "أعد مركبة الوردية السابقة أو أنهِها قبل استلام مركبة أخرى.")
        if existing_session:
            db.execute(text("""
                UPDATE v103_job_fleet_sessions SET status='expired',returned_at=:now
                WHERE id=:id AND status='active'
            """), {"now": now, "id": int(existing_session["id"])})
            # An expired four-hour fleet lease must not strand its vehicle outside
            # the depot. Revoke the old key and persist the return before a fresh
            # session can reuse the same government-owned work asset.
            expired_vehicle = db.scalar(select(OwnedVehicle).where(
                OwnedVehicle.id == int(existing_session["vehicle_id"]),
                OwnedVehicle.owner_account_id == account.id,
            ).with_for_update())
            if expired_vehicle and '"job_fleet"' in (expired_vehicle.extras_json or ""):
                expired_vehicle.stored = True
                expired_vehicle.locked = True
                expired_vehicle.lease_token = None
                expired_vehicle.lease_until = 0
                expired_vehicle.last_reported_speed = 0.0
        vehicle = db.scalars(select(OwnedVehicle).where(
            OwnedVehicle.owner_account_id == account.id,
            OwnedVehicle.model_id == model_id,
            OwnedVehicle.extras_json.like('%job_fleet%'),
        ).order_by(OwnedVehicle.id.desc())).first()
        if vehicle and not vehicle.stored and int(vehicle.lease_until) > now:
            raise HTTPException(409, "Your transport vehicle is already active")
        if vehicle is None:
            label = "حافلة مهام المدينة" if model_id == "city_bus" else "شاحنة مهام البضائع"
            plate = ("WCB" if model_id == "city_bus" else "WCT") + secrets.token_hex(3).upper()
            vehicle = OwnedVehicle(
                owner_account_id=account.id, model_id=model_id, display_name=label,
                plate=plate, color="#D6D9DC", health=1000, fuel=100.0,
                stored=True, locked=True, extras_json='["job_fleet"]',
                world_x=0.0, world_y=0.55, world_z=-104.0,
            )
            db.add(vehicle)
            db.flush()
        else:
            vehicle.stored = True
            vehicle.locked = True
            vehicle.lease_token = None
            vehicle.lease_until = 0
            vehicle.fuel = 100.0
            vehicle.health = 1000
            vehicle.world_x = 0.0
            vehicle.world_y = 0.55
            vehicle.world_z = -104.0
        expires = now + 4 * 60 * 60
        fleet_session = db.execute(text("""
            INSERT INTO v103_job_fleet_sessions
                (account_id,server_id,job_run_id,job_id,vehicle_id,status,issued_at,expires_at)
            VALUES(:account,:server,:run,:job,:vehicle,'active',:now,:expires)
            RETURNING id
        """), {"account": account.id, "server": account.server_id, "run": run.id,
               "job": job_id, "vehicle": vehicle.id, "now": now, "expires": expires}).first()
        db.commit()
        return {"success": True, "session_id": int(fleet_session[0]),
                "vehicle_id": int(vehicle.id), "model_id": model_id,
                "plate": vehicle.plate, "job_id": job_id,
                "expires_at": expires, "already_dispatched": False,
                "message": "مركبة حكومية بعهدة هذه الوردية فقط؛ لا تُضاف إلى ملكيتك ولا يمكن بيعها."}
