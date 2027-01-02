"""V97: practical driving school and civilian firearm-permit training.

Progress is tied to live, server-observed player positions. The client can request
an action, but it cannot submit arbitrary coordinates or skip course stages.
"""
from __future__ import annotations

import math
import time

from fastapi import Body, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


DRIVING_SCHOOL = (-820.0, 0.0, 620.0)
DRIVING_CHECKPOINTS = [
    (-1000.0, 0.0, 500.0),
    (-250.0, 0.0, 0.0),
    (750.0, 0.0, 1000.0),
    (1500.0, 0.0, -750.0),
    (-750.0, 0.0, 750.0),
]
DRIVING_CHECKPOINT_TITLES = [
    "الحي الغربي",
    "وسط المدينة",
    "تقاطع الأحياء الشرقية",
    "المحور التجاري",
    "العودة إلى المدرسة",
]
FIRING_LINE = (3450.0, 0.0, 2980.0)
RANGE_TARGETS = [
    (3420.0, 1.6, 3045.0),
    (3435.0, 1.6, 3045.0),
    (3450.0, 1.6, 3045.0),
    (3465.0, 1.6, 3045.0),
    (3480.0, 1.6, 3045.0),
]


def _distance(a, b) -> float:
    return math.sqrt(sum((float(a[i]) - float(b[i])) ** 2 for i in range(3)))


def _live_pose(live_world, account):
    active = live_world.by_account.get(int(account.id))
    pose = live_world.last_pose.get(int(account.id))
    if not active or not pose or len(pose) < 4:
        raise HTTPException(409, "يجب أن تكون متصلاً بعالم اللعب قبل بدء التدريب")
    room_name = str(active[0]) if isinstance(active, (tuple, list)) and active else ""
    if not room_name.startswith(str(account.server_id) + ":"):
        raise HTTPException(403, "جلسة اللعب لا تطابق الخادم المحدد للشخصية")
    age = time.monotonic() - float(pose[3])
    if age > 8.0:
        raise HTTPException(409, "موقع اللاعب غير محدث؛ تحرك قليلاً ثم أعد المحاولة")
    return (float(pose[0]), float(pose[1]), float(pose[2]))


def register_v97(app, engine, current_account, db_dep, Profile, OwnedVehicle, live_world, authorize_vehicle_lease, vehicle_catalog):
    serial = "SERIAL" if engine.dialect.name == "postgresql" else "INTEGER"
    ddl = [
        f"""CREATE TABLE IF NOT EXISTS v97_training_sessions (
            id {serial} PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            server_id VARCHAR(40) NOT NULL,
            course_id VARCHAR(20) NOT NULL,
            vehicle_id INTEGER NULL REFERENCES owned_vehicles(id),
            status VARCHAR(16) NOT NULL DEFAULT 'active',
            step_index INTEGER NOT NULL DEFAULT 0,
            hit_targets VARCHAR(80) NOT NULL DEFAULT '',
            started_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            last_action_at INTEGER NOT NULL DEFAULT 0,
            expires_at INTEGER NOT NULL
        )""",
        """CREATE INDEX IF NOT EXISTS ix_v97_training_owner
            ON v97_training_sessions(account_id, server_id, status, id)""",
        """CREATE UNIQUE INDEX IF NOT EXISTS uq_v97_active_training
            ON v97_training_sessions(account_id, server_id) WHERE status='active'""",
        f"""CREATE TABLE IF NOT EXISTS v97_weapon_permits (
            id {serial} PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            server_id VARCHAR(40) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'active',
            issued_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            training_session_id INTEGER NOT NULL REFERENCES v97_training_sessions(id)
        )""",
        """CREATE INDEX IF NOT EXISTS ix_v97_weapon_permit_owner
            ON v97_weapon_permits(account_id, server_id, id)""",
    ]
    with engine.begin() as conn:
        for statement in ddl:
            conn.execute(text(statement))

    class TrainingStartIn(BaseModel):
        course_id: str = Field(pattern="^(driving|weapon)$")

    class TrainingCheckpointIn(BaseModel):
        session_id: int = Field(gt=0)
        checkpoint_index: int = Field(ge=0, le=4)

    class TrainingShotIn(BaseModel):
        session_id: int = Field(gt=0)
        target_index: int = Field(ge=0, le=4)

    def _active_vehicle(db, account, now):
        vehicle = db.query(OwnedVehicle).filter(
            OwnedVehicle.owner_account_id == account.id,
            OwnedVehicle.stored == False,
            OwnedVehicle.lease_token.isnot(None),
            OwnedVehicle.lease_until > now,
            OwnedVehicle.last_state_at >= now - 25,
        ).order_by(OwnedVehicle.last_state_at.desc()).first()
        if not vehicle:
            raise HTTPException(409, "استدعِ مركبتك أولاً وانتظر مزامنة حالتها مع الخادم")
        model = vehicle_catalog.get(str(vehicle.model_id), {})
        allowed_categories = {"economy", "family", "sports", "luxury", "suv", "offroad", "pickup", "electric", "legendary"}
        if model.get("faction") or int(model.get("price", 0)) <= 0 or model.get("category") not in allowed_categories:
            raise HTTPException(403, "اختبار مدرسة السياقة يتطلب سيارة مدنية عادية؛ الدراجات والمركبات المهنية تحتاج مسارات ترخيص منفصلة")
        authority = authorize_vehicle_lease(db, vehicle, account.id, str(vehicle.lease_token), now, account.server_id)
        if authority != "owner":
            raise HTTPException(403, "عهدة هذه المركبة غير صالحة لاختبار القيادة")
        return vehicle

    def _session(db, account, session_id, course_id):
        row = db.execute(text("""SELECT * FROM v97_training_sessions
            WHERE id=:id AND account_id=:account AND server_id=:server
              AND course_id=:course AND status='active'"""),
            {"id": session_id, "account": account.id, "server": account.server_id,
             "course": course_id}).mappings().first()
        if not row:
            raise HTTPException(404, "جلسة التدريب غير موجودة أو انتهت")
        now = int(time.time())
        if int(row["expires_at"]) <= now:
            db.execute(text("UPDATE v97_training_sessions SET status='expired',updated_at=:now WHERE id=:id"),
                       {"now": now, "id": session_id})
            db.commit()
            raise HTTPException(409, "انتهت مهلة التدريب؛ ابدأ جلسة جديدة")
        return row

    def _issue_driving_license(db, account, session_id, now):
        existing = db.execute(text("""SELECT id FROM v28_license_applications
            WHERE account_id=:account AND server_id=:server AND license_type='car'
            ORDER BY id DESC LIMIT 1"""), {"account": account.id, "server": account.server_id}).first()
        expires = now + 365 * 86400
        reason = "اجتياز مدرسة تعليم السياقة العملية V97"
        if existing:
            db.execute(text("""UPDATE v28_license_applications
                SET status='active',exam_score=5,exam_attempts=0,examiner_id=NULL,
                    decision_reason=:reason,decided_at=:now,expires_at=:expires
                WHERE id=:id AND server_id=:server"""),
                {"reason": reason, "now": now, "expires": expires, "id": existing[0], "server": account.server_id})
            application_id = int(existing[0])
        else:
            result = db.execute(text("""INSERT INTO v28_license_applications
                (account_id,server_id,license_type,status,exam_attempts,exam_score,decision_reason,
                 applied_at,decided_at,expires_at)
                VALUES(:account,:server,'car','active',0,5,:reason,:now,:now,:expires)
                RETURNING id"""),
                {"account": account.id, "server": account.server_id, "reason": reason, "now": now, "expires": expires}).first()
            application_id = int(result[0])
        return {"license_type": "car", "application_id": application_id,
                "status": "active", "expires_at": expires}

    def _issue_weapon_permit(db, account, session_id, now):
        db.execute(text("""UPDATE v97_weapon_permits SET status='expired'
            WHERE account_id=:account AND server_id=:server
              AND status='active' AND expires_at<=:now"""),
            {"account": account.id, "server": account.server_id, "now": now})
        result = db.execute(text("""INSERT INTO v97_weapon_permits
            (account_id,server_id,status,issued_at,expires_at,training_session_id)
            VALUES(:account,:server,'active',:now,:expires,:session)
            RETURNING id"""),
            {"account": account.id, "server": account.server_id, "now": now,
             "expires": now + 365 * 86400, "session": session_id}).first()
        return {"permit_id": int(result[0]), "license_type": "weapon_permit",
                "status": "active", "expires_at": now + 365 * 86400}

    @app.get("/v97/training/me")
    def v97_training_me(account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        expired_sessions = db.execute(text("""UPDATE v97_training_sessions
            SET status='expired',updated_at=:now
            WHERE account_id=:account AND server_id=:server
              AND status='active' AND expires_at<=:now"""),
            {"now": now, "account": account.id, "server": account.server_id})
        if expired_sessions.rowcount:
            db.commit()
        sessions = db.execute(text("""SELECT id,course_id,status,step_index,hit_targets,
            started_at,expires_at FROM v97_training_sessions
            WHERE account_id=:account AND server_id=:server
            ORDER BY id DESC LIMIT 10"""),
            {"account": account.id, "server": account.server_id}).mappings().all()
        car = db.execute(text("""SELECT status,expires_at FROM v28_license_applications
            WHERE account_id=:account AND server_id=:server AND license_type='car'
            ORDER BY id DESC LIMIT 1"""), {"account": account.id, "server": account.server_id}).mappings().first()
        weapon = db.execute(text("""SELECT id,status,issued_at,expires_at
            FROM v97_weapon_permits WHERE account_id=:account AND server_id=:server
            ORDER BY id DESC LIMIT 1"""),
            {"account": account.id, "server": account.server_id}).mappings().first()
        car_payload = dict(car) if car else None
        if car_payload and int(car_payload.get("expires_at") or 0) > 0 and int(car_payload["expires_at"]) <= now:
            car_payload["status"] = "expired"
        weapon_payload = dict(weapon) if weapon else None
        if weapon_payload and int(weapon_payload.get("expires_at") or 0) <= now:
            weapon_payload["status"] = "expired"
        session_payloads = []
        for session in sessions:
            item = dict(session)
            step = int(item.get("step_index", 0))
            if item.get("course_id") == "driving" and item.get("status") == "active" and 0 <= step < len(DRIVING_CHECKPOINTS):
                item["next_checkpoint"] = {
                    "index": step,
                    "position": DRIVING_CHECKPOINTS[step],
                    "title_ar": DRIVING_CHECKPOINT_TITLES[step],
                }
            session_payloads.append(item)
        return {
            "success": True,
            "sessions": session_payloads,
            "driving_license": car_payload,
            "weapon_permit": weapon_payload,
        }

    @app.post("/v97/training/start")
    def v97_training_start(data: dict = Body(...), account=Depends(current_account), db=Depends(db_dep)):
        data = TrainingStartIn.model_validate(data)
        now = int(time.time())
        pose = _live_pose(live_world, account)
        if data.course_id == "driving":
            if _distance(pose, DRIVING_SCHOOL) > 28.0:
                raise HTTPException(403, "ابدأ من بوابة مدرسة تعليم السياقة")
            vehicle = _active_vehicle(db, account, now)
            vehicle_id = int(vehicle.id)
            expires = now + 30 * 60
        else:
            if _distance(pose, FIRING_LINE) > 22.0:
                raise HTTPException(403, "ابدأ من خط الرماية داخل الميدان المدني")
            vehicle_id = None
            expires = now + 15 * 60
            permit = db.execute(text("""SELECT id FROM v97_weapon_permits
                WHERE account_id=:account AND server_id=:server
                  AND status='active' AND expires_at>:now ORDER BY id DESC LIMIT 1"""),
                {"account": account.id, "server": account.server_id, "now": now}).first()
            if permit:
                raise HTTPException(409, "لديك رخصة سلاح سارية بالفعل")
        active = db.execute(text("""SELECT id,course_id,expires_at FROM v97_training_sessions
            WHERE account_id=:account AND server_id=:server AND status='active'"""),
            {"account": account.id, "server": account.server_id}).mappings().first()
        if active and int(active["expires_at"]) > now:
            active_course = "القيادة" if active["course_id"] == "driving" else "الرماية"
            raise HTTPException(409, f"لديك جلسة {active_course} نشطة؛ أكملها قبل بدء دورة أخرى")
        if active:
            db.execute(text("""UPDATE v97_training_sessions
                SET status='expired',updated_at=:now WHERE id=:id AND status='active'"""),
                {"now": now, "id": active["id"]})
            db.commit()
        try:
            result = db.execute(text("""INSERT INTO v97_training_sessions
                (account_id,server_id,course_id,vehicle_id,status,step_index,hit_targets,
                 started_at,updated_at,last_action_at,expires_at)
                VALUES(:account,:server,:course,:vehicle,'active',0,'',:now,:now,0,:expires)
                RETURNING id"""),
                {"account": account.id, "server": account.server_id, "course": data.course_id,
                 "vehicle": vehicle_id, "now": now, "expires": expires}).first()
            session_id = int(result[0])
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "لديك جلسة تدريب أخرى بدأت بالتزامن؛ حدّث الأكاديمية ثم تابع")
        if data.course_id == "driving":
            return {"success": True, "session_id": session_id, "course_id": "driving",
                    "step_index": 0, "checkpoint_count": len(DRIVING_CHECKPOINTS),
                    "next_checkpoint": {"index": 0, "position": DRIVING_CHECKPOINTS[0],
                                         "title_ar": DRIVING_CHECKPOINT_TITLES[0]},
                    "vehicle_id": vehicle_id, "expires_at": expires}
        return {"success": True, "session_id": session_id, "course_id": "weapon",
                "step_index": 0, "target_count": len(RANGE_TARGETS),
                "firing_line": FIRING_LINE, "next_target": 0, "expires_at": expires}

    @app.post("/v97/training/checkpoint")
    def v97_training_checkpoint(data: dict = Body(...), account=Depends(current_account), db=Depends(db_dep)):
        data = TrainingCheckpointIn.model_validate(data)
        row = _session(db, account, data.session_id, "driving")
        if data.checkpoint_index != int(row["step_index"]):
            raise HTTPException(409, "يجب اجتياز نقاط المسار بالترتيب")
        now = int(time.time())
        pose = _live_pose(live_world, account)
        if _distance(pose, DRIVING_CHECKPOINTS[data.checkpoint_index]) > 12.0:
            raise HTTPException(403, "لم تصل إلى نقطة التدريب المحددة بعد")
        previous_checkpoint = DRIVING_SCHOOL if data.checkpoint_index == 0 else DRIVING_CHECKPOINTS[data.checkpoint_index - 1]
        expected_leg_seconds = max(8, int(_distance(previous_checkpoint, DRIVING_CHECKPOINTS[data.checkpoint_index]) / 24.0))
        leg_started_at = int(row["started_at"]) if data.checkpoint_index == 0 else int(row["last_action_at"])
        if now - leg_started_at < expected_leg_seconds:
            raise HTTPException(429, "لم تقطع مسافة هذا الجزء من الجولة بالوقت الكافي؛ تابع القيادة بشكل طبيعي")
        if int(row["last_action_at"]) and now - int(row["last_action_at"]) < 4:
            raise HTTPException(429, "تم تسجيل نقطة قبل لحظات؛ تابع القيادة")
        vehicle = db.get(OwnedVehicle, int(row["vehicle_id"] or 0))
        if not vehicle or vehicle.owner_account_id != account.id or vehicle.stored \
                or not vehicle.lease_token or vehicle.lease_until <= now \
                or vehicle.last_state_at < now - 25:
            raise HTTPException(409, "انتهت مزامنة مركبة التدريب؛ أعد استدعاء مركبتك")
        authority = authorize_vehicle_lease(db, vehicle, account.id, str(vehicle.lease_token), now, account.server_id)
        if authority != "owner":
            raise HTTPException(403, "انتهت صلاحية عهدة المركبة أو أُلغيت")
        vehicle_position = (vehicle.world_x, vehicle.world_y, vehicle.world_z)
        checkpoint_position = DRIVING_CHECKPOINTS[data.checkpoint_index]
        if _distance(vehicle_position, checkpoint_position) > 16.0:
            raise HTTPException(403, "يجب أن تصل بمركبتك إلى نقطة المسار؛ وجود اللاعب وحده لا يكفي")
        if _distance(pose, vehicle_position) > 8.0:
            raise HTTPException(403, "يجب أن تكون داخل المركبة أو بمحاذاتها عند اعتماد نقطة القيادة")
        next_index = data.checkpoint_index + 1
        completed = next_index >= len(DRIVING_CHECKPOINTS)
        changed = db.execute(text("""UPDATE v97_training_sessions SET step_index=:step,status=:status,
            updated_at=:now,last_action_at=:now
            WHERE id=:id AND status='active' AND step_index=:previous"""),
            {"step": next_index, "status": "completed" if completed else "active",
             "now": now, "id": data.session_id, "previous": data.checkpoint_index})
        if changed.rowcount != 1:
            raise HTTPException(409, "تم تسجيل هذه النقطة مسبقاً أو تغيرت الجلسة")
        license_payload = _issue_driving_license(db, account, data.session_id, now) if completed else None
        db.commit()
        next_checkpoint = None if completed else {
            "index": next_index, "position": DRIVING_CHECKPOINTS[next_index],
            "title_ar": DRIVING_CHECKPOINT_TITLES[next_index],
        }
        return {"success": True, "session_id": data.session_id, "step_index": next_index,
                "completed": completed, "next_checkpoint": next_checkpoint,
                "license": license_payload}

    @app.post("/v97/training/target-hit")
    def v97_training_target_hit(data: dict = Body(...), account=Depends(current_account), db=Depends(db_dep)):
        data = TrainingShotIn.model_validate(data)
        row = _session(db, account, data.session_id, "weapon")
        now = int(time.time())
        pose = _live_pose(live_world, account)
        if _distance(pose, FIRING_LINE) > 14.0:
            raise HTTPException(403, "عد إلى خط الرماية قبل تسجيل الإصابة")
        if now - int(row["started_at"]) < 8:
            raise HTTPException(429, "أكمل الاستعداد الآمن قبل بدء الرماية")
        if int(row["last_action_at"]) and now - int(row["last_action_at"]) < 1:
            raise HTTPException(429, "انتظر لحظة بين الطلقات")
        hit_set = {int(value) for value in str(row["hit_targets"]).split(",") if value.strip().isdigit()}
        if data.target_index in hit_set:
            raise HTTPException(409, "هذا الهدف مسجل بالفعل؛ انتقل إلى هدف آخر")
        if data.target_index >= len(RANGE_TARGETS):
            raise HTTPException(422, "الهدف غير صالح")
        target = RANGE_TARGETS[data.target_index]
        if _distance(pose, FIRING_LINE) > 14.0 or _distance(target, FIRING_LINE) > 76.0:
            raise HTTPException(403, "موقع الرماية غير صالح")
        hit_set.add(data.target_index)
        encoded = ",".join(str(value) for value in sorted(hit_set))
        completed = len(hit_set) >= len(RANGE_TARGETS)
        changed = db.execute(text("""UPDATE v97_training_sessions SET hit_targets=:hits,
            step_index=:step,status=:status,updated_at=:now,last_action_at=:now
            WHERE id=:id AND status='active' AND step_index=:previous AND hit_targets=:previous_hits"""),
            {"hits": encoded, "step": len(hit_set), "status": "completed" if completed else "active",
             "now": now, "id": data.session_id, "previous": int(row["step_index"]),
             "previous_hits": str(row["hit_targets"])})
        if changed.rowcount != 1:
            raise HTTPException(409, "تم تحديث سجل الأهداف بالتزامن؛ حدّث الجلسة")
        permit_payload = _issue_weapon_permit(db, account, data.session_id, now) if completed else None
        db.commit()
        return {"success": True, "session_id": data.session_id, "hits": len(hit_set),
                "target_count": len(RANGE_TARGETS), "completed": completed,
                "weapon_permit": permit_payload}

