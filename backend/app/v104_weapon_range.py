"""V104: public non-lethal target range and server-issued civilian weapon permit."""
import json
import math
import secrets
import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text


RANGE_CENTER = {"x": 920.0, "z": -1370.0, "radius": 105.0}
SHOT_COUNT = 8
MIN_SHOT_INTERVAL = 1
MIN_COURSE_SECONDS = 18
PASS_HITS = 6
PASS_SCORE = 30
TARGET_ORDER_LENGTH = SHOT_COUNT
ZONE_POINTS = {"center": 10, "inner": 5, "outer": 2, "miss": 0}
TARGET_CENTERS = {
    1: (908.0, 2.65, -1450.0),
    2: (920.0, 2.65, -1450.0),
    3: (932.0, 2.65, -1450.0),
}
TARGET_FRONT_Z_OFFSET = 0.09
MAX_SHOT_ORIGIN_OFFSET = 2.5
MAX_SHOT_RAY_LENGTH = 115.0


def register_v104(app, engine, current_account, db_dep, serialized_write_db_dep,
                  PlayerState, PlayerLicense, Profile, WalletTransaction, live_world):
    serial = "BIGSERIAL" if engine.dialect.name == "postgresql" else "INTEGER"
    with engine.begin() as conn:
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS v104_weapon_range_sessions (
                id {serial} PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                server_id VARCHAR(40) NOT NULL,
                session_token VARCHAR(64) NOT NULL UNIQUE,
                target_order VARCHAR(80) NOT NULL,
                stage INTEGER NOT NULL DEFAULT 0,
                score INTEGER NOT NULL DEFAULT 0,
                hits INTEGER NOT NULL DEFAULT 0,
                misses INTEGER NOT NULL DEFAULT 0,
                status VARCHAR(24) NOT NULL DEFAULT 'active',
                started_at INTEGER NOT NULL,
                last_shot_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                completed_at INTEGER NOT NULL DEFAULT 0
            )
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_v104_weapon_range_owner
            ON v104_weapon_range_sessions(account_id, server_id, id)
        """))
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS v104_weapon_permits (
                id {serial} PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                server_id VARCHAR(40) NOT NULL,
                session_id INTEGER NOT NULL REFERENCES v104_weapon_range_sessions(id),
                status VARCHAR(16) NOT NULL DEFAULT 'active',
                issued_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                UNIQUE(account_id, server_id)
            )
        """))
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS v104_weapon_range_enrollments (
                id {serial} PRIMARY KEY,
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                server_id VARCHAR(40) NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'enrolled',
                enrolled_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE(account_id, server_id)
            )
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_v104_weapon_enrollment_server_owner
            ON v104_weapon_range_enrollments(server_id, account_id, status)
        """))

    class RangeSessionIn(BaseModel):
        session_id: int = Field(gt=0)
        session_token: str = Field(min_length=32, max_length=64)

    class RangeShotIn(RangeSessionIn):
        shot_index: int = Field(ge=0, lt=SHOT_COUNT)
        ray_origin: tuple[float, float, float]
        ray_direction: tuple[float, float, float]

    def latest_session(db, account):
        return db.execute(text("""
            SELECT * FROM v104_weapon_range_sessions
            WHERE account_id=:account AND server_id=:server
            ORDER BY id DESC LIMIT 1
        """), {"account": account.id, "server": account.server_id}).mappings().first()

    def current_permit(db, account_id, server_id, now):
        return db.execute(text("""
            SELECT * FROM v104_weapon_permits
            WHERE account_id=:account AND server_id=:server
              AND status='active' AND expires_at>:now
            ORDER BY id DESC LIMIT 1
        """), {"account": account_id, "server": server_id, "now": now}).mappings().first()

    def current_enrollment(db, account_id, server_id, lock=False):
        query = """
            SELECT * FROM v104_weapon_range_enrollments
            WHERE account_id=:account AND server_id=:server
            ORDER BY id DESC LIMIT 1
        """
        if lock and engine.dialect.name == "postgresql":
            query += " FOR UPDATE"
        return db.execute(text(query), {
            "account": account_id, "server": server_id,
        }).mappings().first()

    def permit_payload(row):
        if not row:
            return {"active": False, "status": "none", "expires_at": 0, "permit_id": 0}
        return {"active": True, "status": "active", "expires_at": int(row["expires_at"]),
                "issued_at": int(row["issued_at"]), "permit_id": int(row["id"])}

    def session_payload(row):
        order = json.loads(str(row["target_order"]))
        stage = int(row["stage"])
        return {
            "session_id": int(row["id"]),
            "session_token": str(row["session_token"]),
            "status": str(row["status"]),
            "shots_fired": stage,
            "shots_required": SHOT_COUNT,
            "hits": int(row["hits"]),
            "misses": int(row["misses"]),
            "score": int(row["score"]),
            "next_target_index": int(order[stage]) if row["status"] == "active" and stage < SHOT_COUNT else 0,
            "expires_at": int(row["expires_at"]),
            "pass_hits_required": PASS_HITS,
            "pass_score_required": PASS_SCORE,
        }

    def require_range_presence(db, account, max_distance=38.0):
        account_id = int(account.id)
        active = live_world.by_account.get(account_id)
        if not active or len(active) < 2:
            raise HTTPException(409, "يجب الاتصال بعالم المدينة قبل بدء تدريب الرماية")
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
            # Use the last pose accepted by the live-world server, not a client shot origin.
            x, y, z = (float(last_pose[index]) for index in range(3))
        except (TypeError, ValueError, OverflowError, IndexError):
            raise HTTPException(409, "تعذر التحقق من موقع اللاعب الحي")
        if age < 0.0 or age > 8.0 or not all(math.isfinite(value) for value in (x, y, z)):
            raise HTTPException(409, "موقع اللاعب غير محدث؛ تحرك قليلاً ثم أعد المحاولة")
        distance = math.hypot(x - RANGE_CENTER["x"], z - RANGE_CENTER["z"])
        if distance > max_distance:
            raise HTTPException(409, detail={
                "message": "توجه إلى مركز تدريب السلاح للوصول إلى مكتب التسجيل والميدان.",
                "distance_m": round(distance, 1),
                "required_radius_m": max_distance,
                "range_position": {"x": RANGE_CENTER["x"], "z": RANGE_CENTER["z"]},
            })
        return (x, y, z)

    def score_server_ray(player_position, ray_origin, ray_direction, target_index):
        """Compute a score from a ray bound to the accepted player pose."""
        try:
            origin = tuple(float(value) for value in ray_origin)
            direction = tuple(float(value) for value in ray_direction)
        except (TypeError, ValueError, OverflowError):
            raise HTTPException(422, "بيانات التصويب غير صالحة")
        if len(origin) != 3 or len(direction) != 3 or not all(
                math.isfinite(value) for value in origin + direction):
            raise HTTPException(422, "بيانات التصويب غير صالحة")
        px, py, pz = player_position
        if (math.hypot(origin[0] - px, origin[2] - pz) > MAX_SHOT_ORIGIN_OFFSET
                or origin[1] < py + 0.55 or origin[1] > py + 2.8):
            raise HTTPException(403, "مصدر التصويب لا يطابق موقع اللاعب الحي")
        length = math.sqrt(sum(value * value for value in direction))
        if length < 0.95 or length > 1.05:
            raise HTTPException(422, "اتجاه التصويب غير صالح")
        dx, dy, dz = (value / length for value in direction)
        if abs(dz) < 1e-5:
            return "miss"
        center_x, center_y, center_z = TARGET_CENTERS[int(target_index)]
        plane_z = center_z + TARGET_FRONT_Z_OFFSET
        distance = (plane_z - origin[2]) / dz
        if distance <= 0.0 or distance > MAX_SHOT_RAY_LENGTH:
            return "miss"
        impact_x = origin[0] + dx * distance
        impact_y = origin[1] + dy * distance
        radius = math.hypot(impact_x - center_x, impact_y - center_y)
        if radius <= 0.13:
            return "center"
        if radius <= 0.53:
            return "inner"
        if radius <= 0.78:
            return "outer"
        return "miss"

    @app.get("/rp/weapon-range/state")
    def weapon_range_state(account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        permit = current_permit(db, account.id, account.server_id, now)
        row = latest_session(db, account)
        if row and row["status"] == "active" and int(row["expires_at"]) <= now:
            db.execute(text("""
                UPDATE v104_weapon_range_sessions
                SET status='expired', completed_at=:now WHERE id=:id AND status='active'
            """), {"now": now, "id": row["id"]})
            db.commit()
            row = latest_session(db, account)
        enrollment = current_enrollment(db, account.id, account.server_id)
        return {
            "success": True,
            "permit": permit_payload(permit),
            "enrollment": {
                "enrolled": bool(enrollment and enrollment["status"] == "enrolled"),
                "status": str(enrollment["status"]) if enrollment else "missing",
                "enrolled_at": int(enrollment["enrolled_at"]) if enrollment else 0,
            },
            "session": session_payload(row) if row else None,
            "course": {
                "shots_required": SHOT_COUNT,
                "pass_hits_required": PASS_HITS,
                "pass_score_required": PASS_SCORE,
                "target_lanes": 3,
                "session_minutes": 15,
            },
            "range_position": RANGE_CENTER,
        }

    @app.post("/rp/weapon-range/enroll")
    def weapon_range_enroll(account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        now = int(time.time())
        require_range_presence(db, account)
        if current_permit(db, account.id, account.server_id, now):
            raise HTTPException(409, "تصريح حمل السلاح ساري بالفعل")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "ملف المواطن غير موجود")
        latest = latest_session(db, account)
        if latest and latest["status"] == "active" and int(latest["expires_at"]) > now:
            return {"success": True, "enrolled": True, "already_enrolled": True,
                    "session": session_payload(latest), "fee": 0}
        enrollment = current_enrollment(db, account.id, account.server_id, lock=True)
        if enrollment and str(enrollment["status"]) == "enrolled":
            return {"success": True, "enrolled": True, "already_enrolled": True,
                    "fee": 0, "message": "أنت مسجل بالفعل في دورة الرماية على هذا الخادم."}
        fee = 500
        if profile.bank < fee:
            raise HTTPException(400, "رصيد البنك غير كافٍ لرسوم التدريب")
        profile.bank -= fee
        if enrollment:
            db.execute(text("""
                UPDATE v104_weapon_range_enrollments
                SET status='enrolled',enrolled_at=:now,updated_at=:now
                WHERE id=:id AND account_id=:account AND server_id=:server
            """), {"now": now, "id": int(enrollment["id"]),
                    "account": account.id, "server": account.server_id})
        else:
            db.execute(text("""
                INSERT INTO v104_weapon_range_enrollments
                    (account_id,server_id,status,enrolled_at,updated_at)
                VALUES(:account,:server,'enrolled',:now,:now)
            """), {"account": account.id, "server": account.server_id, "now": now})
        # Keep the legacy account-wide row as a display/compatibility mirror only.
        # Course eligibility is always read from the server-scoped table above.
        license_row = db.scalar(select(PlayerLicense).where(
            PlayerLicense.account_id == account.id,
            PlayerLicense.license_type == "weapon",
        ).order_by(PlayerLicense.id.desc()).with_for_update())
        if license_row is None:
            license_row = PlayerLicense(account_id=account.id, license_type="weapon", status="pending")
            db.add(license_row)
        elif license_row.status != "approved":
            license_row.status = "pending"
            license_row.reviewed_by = None
        db.add(WalletTransaction(account_id=account.id, amount=-fee,
            kind="license_fee", reason="v104_weapon_range_enrollment"))
        db.commit()
        return {"success": True, "enrolled": True, "fee": fee, "bank": profile.bank,
                "message": "تم تسجيلك في دورة الرماية المدنية. ابدأ الحصة من الميدان."}

    @app.post("/rp/weapon-range/start")
    def weapon_range_start(account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        now = int(time.time())
        require_range_presence(db, account)
        if current_permit(db, account.id, account.server_id, now):
            raise HTTPException(409, "تصريح حمل السلاح ساري بالفعل")
        enrollment = current_enrollment(db, account.id, account.server_id, lock=True)
        if not enrollment or str(enrollment["status"]) != "enrolled":
            raise HTTPException(409, "سجل أولاً في مركز تدريب السلاح على هذا الخادم")
        current = latest_session(db, account)
        if current and current["status"] == "active" and int(current["expires_at"]) > now:
            return {"success": True, **session_payload(current), "resumed": True}
        if current and current["status"] in ("failed", "cancelled") and now - int(current["completed_at"] or now) < 30:
            raise HTTPException(429, "انتظر قليلاً قبل إعادة المحاولة")
        order = [secrets.randbelow(3) + 1 for _ in range(TARGET_ORDER_LENGTH)]
        token = secrets.token_urlsafe(36)
        result = db.execute(text("""
            INSERT INTO v104_weapon_range_sessions(
                account_id,server_id,session_token,target_order,stage,score,hits,misses,
                status,started_at,last_shot_at,expires_at
            ) VALUES(:account,:server,:token,:order,0,0,0,0,'active',:now,:now,:expires)
            RETURNING id
        """), {"account": account.id, "server": account.server_id,
                "token": token, "order": json.dumps(order), "now": now, "expires": now + 15 * 60}).first()
        db.commit()
        session = db.execute(text("SELECT * FROM v104_weapon_range_sessions WHERE id=:id"),
                             {"id": int(result[0])}).mappings().first()
        return {"success": True, **session_payload(session), "resumed": False}

    @app.post("/rp/weapon-range/shot")
    def weapon_range_shot(data: RangeShotIn, account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        now = int(time.time())
        player = require_range_presence(db, account, max_distance=38.0)
        row = db.execute(text("""
            SELECT * FROM v104_weapon_range_sessions
            WHERE id=:id AND account_id=:account AND server_id=:server
        """ + (" FOR UPDATE" if engine.dialect.name == "postgresql" else "")), {
            "id": data.session_id, "account": account.id, "server": account.server_id,
        }).mappings().first()
        if not row or row["status"] != "active":
            raise HTTPException(404, "جلسة تدريب الرماية غير نشطة")
        if not secrets.compare_digest(str(row["session_token"]), data.session_token):
            raise HTTPException(403, "رمز جلسة التدريب غير صالح")
        if int(row["expires_at"]) <= now:
            db.execute(text("UPDATE v104_weapon_range_sessions SET status='expired',completed_at=:now WHERE id=:id"),
                       {"now": now, "id": data.session_id})
            db.commit()
            raise HTTPException(409, "انتهت مدة جلسة التدريب")
        stage = int(row["stage"])
        if stage >= SHOT_COUNT or data.shot_index != stage:
            raise HTTPException(409, "ترتيب المحاولات غير صحيح")
        elapsed = now - int(row["last_shot_at"])
        if elapsed < MIN_SHOT_INTERVAL:
            raise HTTPException(429, detail={
                "message": "انتظر لحظة بين المحاولات.",
                "retry_after": MIN_SHOT_INTERVAL - elapsed,
            })
        order = json.loads(str(row["target_order"]))
        expected_target = int(order[stage])
        # The client sends a camera ray only. The server binds its origin to the accepted
        # live pose and calculates the target intersection, accuracy zone and score.
        zone = score_server_ray(player, data.ray_origin, data.ray_direction, expected_target)
        valid_hit = zone != "miss"
        points = ZONE_POINTS[zone]
        new_hits = int(row["hits"]) + (1 if valid_hit else 0)
        new_misses = int(row["misses"]) + (0 if valid_hit else 1)
        new_score = int(row["score"]) + points
        new_stage = stage + 1
        passed = False
        permit_expiry = 0
        if new_stage >= SHOT_COUNT:
            total_seconds = now - int(row["started_at"])
            passed = new_hits >= PASS_HITS and new_score >= PASS_SCORE and total_seconds >= MIN_COURSE_SECONDS
            session_status = "passed" if passed else "failed"
            db.execute(text("""
                UPDATE v104_weapon_range_sessions
                SET stage=:stage,score=:score,hits=:hits,misses=:misses,status=:status,
                    last_shot_at=:now,completed_at=:now WHERE id=:id
            """), {"stage": new_stage, "score": new_score, "hits": new_hits,
                    "misses": new_misses, "status": session_status, "now": now, "id": data.session_id})
            if passed:
                permit_expiry = now + 365 * 86400
                if license_row := db.scalar(select(PlayerLicense).where(
                    PlayerLicense.account_id == account.id,
                    PlayerLicense.license_type == "weapon",
                ).order_by(PlayerLicense.id.desc()).with_for_update()):
                    license_row.status = "approved"
                    license_row.reviewed_by = None
                else:
                    license_row = PlayerLicense(account_id=account.id, license_type="weapon", status="approved")
                    db.add(license_row)
                existing_permit = db.execute(text("""
                    SELECT id FROM v104_weapon_permits
                    WHERE account_id=:account AND server_id=:server
                """ + (" FOR UPDATE" if engine.dialect.name == "postgresql" else "")), {
                    "account": account.id, "server": account.server_id,
                }).first()
                if existing_permit:
                    db.execute(text("""
                        UPDATE v104_weapon_permits
                        SET session_id=:session,status='active',issued_at=:now,expires_at=:expires
                        WHERE id=:id
                    """), {"session": data.session_id, "now": now,
                            "expires": permit_expiry, "id": int(existing_permit[0])})
                else:
                    db.execute(text("""
                        INSERT INTO v104_weapon_permits(account_id,server_id,session_id,status,issued_at,expires_at)
                        VALUES(:account,:server,:session,'active',:now,:expires)
                    """), {"account": account.id, "server": account.server_id,
                            "session": data.session_id, "now": now, "expires": permit_expiry})
                db.execute(text("""
                    UPDATE v104_weapon_range_enrollments
                    SET status='completed',updated_at=:now
                    WHERE account_id=:account AND server_id=:server AND status='enrolled'
                """), {"now": now, "account": account.id, "server": account.server_id})
                db.execute(text("""
                    INSERT INTO v28_civic_audit(actor_id,target_id,action,details,created_at)
                    VALUES(:actor,:target,'weapon_range_pass',:details,:now)
                """), {"actor": account.id, "target": account.id,
                        "details": f"session={data.session_id};score={new_score};hits={new_hits}/{SHOT_COUNT}",
                        "now": now})
            else:
                db.execute(text("""
                    INSERT INTO v28_civic_audit(actor_id,target_id,action,details,created_at)
                    VALUES(:actor,:target,'weapon_range_fail',:details,:now)
                """), {"actor": account.id, "target": account.id,
                        "details": f"session={data.session_id};score={new_score};hits={new_hits}/{SHOT_COUNT}",
                        "now": now})
            db.commit()
            return {"success": True, "completed": True, "passed": passed,
                    "status": session_status, "shots_fired": new_stage, "shots_required": SHOT_COUNT,
                    "hits": new_hits, "misses": new_misses, "score": new_score,
                    "pass_hits_required": PASS_HITS, "pass_score_required": PASS_SCORE,
                    "permit_expires_at": permit_expiry, "next_target_index": 0,
                    "last_target_index": expected_target, "last_zone": zone, "last_points": points}
        db.execute(text("""
            UPDATE v104_weapon_range_sessions
            SET stage=:stage,score=:score,hits=:hits,misses=:misses,last_shot_at=:now
            WHERE id=:id
        """), {"stage": new_stage, "score": new_score, "hits": new_hits,
                "misses": new_misses, "now": now, "id": data.session_id})
        db.commit()
        updated = db.execute(text("SELECT * FROM v104_weapon_range_sessions WHERE id=:id"),
                             {"id": data.session_id}).mappings().first()
        return {"success": True, "completed": False, **session_payload(updated),
                "last_target_index": expected_target, "last_zone": zone, "last_points": points}

    @app.post("/rp/weapon-range/cancel")
    def weapon_range_cancel(data: RangeSessionIn, account=Depends(current_account), db=Depends(serialized_write_db_dep)):
        row = db.execute(text("""
            SELECT * FROM v104_weapon_range_sessions
            WHERE id=:id AND account_id=:account AND server_id=:server
        """), {"id": data.session_id, "account": account.id, "server": account.server_id}).mappings().first()
        if not row or row["status"] != "active":
            raise HTTPException(404, "لا توجد جلسة تدريب نشطة لإلغائها")
        if not secrets.compare_digest(str(row["session_token"]), data.session_token):
            raise HTTPException(403, "رمز جلسة التدريب غير صالح")
        now = int(time.time())
        db.execute(text("""
            UPDATE v104_weapon_range_sessions
            SET status='cancelled',completed_at=:now WHERE id=:id
        """), {"now": now, "id": data.session_id})
        db.commit()
        return {"success": True, "status": "cancelled"}
