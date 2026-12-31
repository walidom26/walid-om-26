"""V76 gang HQ security: server-owned CCTV access, patrol assignments, lockdown and intrusion audit."""
from __future__ import annotations

import math
import time
from threading import Lock

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text


CAMERAS = ("gate_west", "gate_east", "perimeter_north", "garage")
GUARDS = ("gate", "perimeter")
PATROL_ROUTES = ("entrance", "perimeter", "garage", "stationary")
# HQ entry Area3D is a child of a uniformly 0.56-scaled building; its local z=20
# therefore places the real entrance center 11.2 world metres from the HQ origin.
HQ_ENTRANCES = {
    1: (-3200.0, 1261.2),
    2: (-2320.0, -1058.8),
    3: (-1070.0, 191.2),
    4: (180.0, 2691.2),
    5: (2680.0, 2691.2),
    6: (-2320.0, -2308.8),
}
INTRUSION_RADIUS_METERS = 5.5
INTRUSION_VERTICAL_TOLERANCE_METERS = 2.5
INTRUSION_ENTRY_CENTER_Y = 0.8
INTRUSION_COOLDOWN_SECONDS = 30


class CameraControlIn(BaseModel):
    enabled: bool | None = None
    pan: float | None = Field(default=None, ge=-180.0, le=180.0)
    tilt: float | None = Field(default=None, ge=-35.0, le=35.0)
    fov: float | None = Field(default=None, ge=35.0, le=90.0)


class PatrolControlIn(BaseModel):
    route_key: str = Field(min_length=4, max_length=16)
    status: str = Field(default="active", min_length=4, max_length=8)


class LockdownIn(BaseModel):
    enabled: bool


def register_v76_gang_security(app, engine, current_account, db_dep):
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    statements = [
        """CREATE TABLE IF NOT EXISTS v76_gang_security_state (
            gang_id INTEGER PRIMARY KEY, lockdown INTEGER NOT NULL DEFAULT 0,
            updated_by INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS v76_gang_security_cameras (
            id {id_column}, gang_id INTEGER NOT NULL, camera_key VARCHAR(32) NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1, pan FLOAT NOT NULL DEFAULT 0,
            tilt FLOAT NOT NULL DEFAULT 0, fov FLOAT NOT NULL DEFAULT 70,
            updated_by INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL,
            UNIQUE(gang_id,camera_key))""",
        f"""CREATE TABLE IF NOT EXISTS v76_gang_hq_patrols (
            id {id_column}, hq_no INTEGER NOT NULL, guard_key VARCHAR(24) NOT NULL,
            route_key VARCHAR(16) NOT NULL DEFAULT 'perimeter',
            status VARCHAR(12) NOT NULL DEFAULT 'active',
            updated_by INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL,
            UNIQUE(hq_no,guard_key))""",
        f"""CREATE TABLE IF NOT EXISTS v76_gang_hq_patrols_v2 (
            id {id_column}, server_id VARCHAR(40) NOT NULL, hq_no INTEGER NOT NULL,
            guard_key VARCHAR(24) NOT NULL, route_key VARCHAR(16) NOT NULL DEFAULT 'perimeter',
            status VARCHAR(12) NOT NULL DEFAULT 'active',
            updated_by INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL,
            UNIQUE(server_id,hq_no,guard_key))""",
        f"""CREATE TABLE IF NOT EXISTS v76_gang_security_events (
            id {id_column}, gang_id INTEGER NOT NULL, actor_account_id INTEGER NOT NULL,
            event_type VARCHAR(32) NOT NULL, subject_key VARCHAR(40) NOT NULL,
            details VARCHAR(240) NOT NULL DEFAULT '', created_at INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS v76_gang_security_alert_cooldowns (
            gang_id INTEGER NOT NULL, account_id INTEGER NOT NULL,
            last_alert_at INTEGER NOT NULL, PRIMARY KEY(gang_id,account_id))""",
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
        conn.execute(text("""INSERT INTO v76_gang_hq_patrols_v2
            (server_id,hq_no,guard_key,route_key,status,updated_by,updated_at)
            SELECT DISTINCT slots.server_id,legacy.hq_no,legacy.guard_key,legacy.route_key,
                legacy.status,legacy.updated_by,legacy.updated_at
            FROM v76_gang_hq_patrols legacy
            JOIN v73_gang_hq_slots_v2 slots ON slots.hq_no=legacy.hq_no
            ON CONFLICT(server_id,hq_no,guard_key) DO NOTHING"""))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def require_gang(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,g.tag,m.rank,m.account_id,
            member_account.server_id AS server_id
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:a AND m.active=1
              AND member_account.server_id=gang_owner.server_id""", a=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        rank = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:a AND gang_id=:g""", a=account_id, g=row["gang_id"])
        legacy = {"officer": "captain", "member": "recruit"}
        result = dict(row)
        result["rank"] = rank["rank_key"] if rank else legacy.get(row["rank"], row["rank"])
        return result

    def require_control(gang):
        if gang["rank"] not in ("leader", "deputy", "captain"):
            raise HTTPException(403, "Gang captain or higher is required for security controls")

    def require_command(gang):
        if gang["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Gang leader or deputy is required for lockdown control")

    def log_event(db, gang_id, actor_id, event_type, subject_key, details=""):
        db.execute(text("""INSERT INTO v76_gang_security_events
            (gang_id,actor_account_id,event_type,subject_key,details,created_at)
            VALUES(:g,:a,:e,:s,:d,:t)"""),
            {"g": gang_id, "a": actor_id, "e": event_type, "s": subject_key,
             "d": str(details)[:240], "t": int(time.time())})

    def ensure_security(db, gang_id, server_id):
        now = int(time.time())
        legacy_rows = db.execute(text("""SELECT legacy.gang_id,legacy.hq_no,legacy.room_no,legacy.assigned_at
            FROM v73_gang_hq_slots legacy
            JOIN v24_gangs g ON g.id=legacy.gang_id
            JOIN accounts owner ON owner.id=g.owner_account_id
            WHERE owner.server_id=:server"""), {"server": server_id}).mappings().all()
        for legacy in legacy_rows:
            db.execute(text("""INSERT INTO v73_gang_hq_slots_v2
                (gang_id,server_id,hq_no,room_no,assigned_at)
                VALUES(:g,:server,:h,:r,:t) ON CONFLICT(gang_id) DO NOTHING"""),
                {"g": legacy["gang_id"], "server": server_id, "h": legacy["hq_no"],
                 "r": legacy["room_no"], "t": legacy["assigned_at"]})
        slot = one(db, "SELECT hq_no,room_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang_id, server=server_id)
        if not slot:
            for hq_no in range(1, 7):
                for room_no in range(1, 7):
                    inserted = db.execute(text("""INSERT INTO v73_gang_hq_slots_v2
                        (gang_id,server_id,hq_no,room_no,assigned_at)
                        VALUES(:g,:server,:h,:r,:t)
                        ON CONFLICT DO NOTHING RETURNING hq_no,room_no"""),
                        {"g": gang_id, "server": server_id, "h": hq_no, "r": room_no, "t": now}).mappings().first()
                    if inserted:
                        slot = inserted
                        break
                    slot = one(db, "SELECT hq_no,room_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang_id, server=server_id)
                    if slot:
                        break
                if slot:
                    break
        if not slot:
            raise HTTPException(409, "All 36 private gang rooms are assigned")
        db.execute(text("""INSERT INTO v76_gang_security_state(gang_id,updated_at)
            VALUES(:g,:t) ON CONFLICT(gang_id) DO NOTHING"""), {"g": gang_id, "t": now})
        for camera_key in CAMERAS:
            db.execute(text("""INSERT INTO v76_gang_security_cameras
                (gang_id,camera_key,updated_at) VALUES(:g,:k,:t)
                ON CONFLICT(gang_id,camera_key) DO NOTHING"""),
                {"g": gang_id, "k": camera_key, "t": now})
        slot = one(db, "SELECT hq_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang_id, server=server_id)
        if slot:
            defaults = {"gate": "entrance", "perimeter": "perimeter"}
            for guard_key, default_route in defaults.items():
                legacy = one(db, """SELECT route_key,status,updated_by,updated_at
                    FROM v76_gang_hq_patrols WHERE hq_no=:h AND guard_key=:k""",
                    h=int(slot["hq_no"]), k=guard_key)
                db.execute(text("""INSERT INTO v76_gang_hq_patrols_v2
                    (server_id,hq_no,guard_key,route_key,status,updated_by,updated_at)
                    VALUES(:server,:h,:k,:route,:status,:actor,:updated)
                    ON CONFLICT(server_id,hq_no,guard_key) DO NOTHING"""),
                    {"server": server_id, "h": int(slot["hq_no"]), "k": guard_key,
                     "route": legacy["route_key"] if legacy else default_route,
                     "status": legacy["status"] if legacy else "active",
                     "actor": int(legacy["updated_by"] or 0) if legacy else 0,
                     "updated": int(legacy["updated_at"] or now) if legacy else now})

    def overview(db, gang):
        ensure_security(db, gang["gang_id"], gang["server_id"])
        slot = one(db, "SELECT hq_no,room_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang["gang_id"], server=gang["server_id"])
        state = one(db, "SELECT lockdown,updated_by,updated_at FROM v76_gang_security_state WHERE gang_id=:g",
                    g=gang["gang_id"])
        cameras = [dict(x) for x in db.execute(text("""SELECT camera_key,enabled,pan,tilt,fov,updated_at
            FROM v76_gang_security_cameras WHERE gang_id=:g ORDER BY id"""),
            {"g": gang["gang_id"]}).mappings().all()]
        guards = [dict(x) for x in db.execute(text("""SELECT guard_key,route_key,status,updated_at
            FROM v76_gang_hq_patrols_v2 WHERE server_id=:server AND hq_no=:h ORDER BY id"""),
            {"server": gang["server_id"], "h": int(slot["hq_no"]) if slot else 0}).mappings().all()]
        events = [dict(x) for x in db.execute(text("""SELECT id,actor_account_id,event_type,
            subject_key,details,created_at FROM v76_gang_security_events
            WHERE gang_id=:g ORDER BY id DESC LIMIT 20"""),
            {"g": gang["gang_id"]}).mappings().all()]
        return {"version": "V76", "gang_id": gang["gang_id"],
            "hq_no": int(slot["hq_no"]) if slot else 0,
            "lockdown": bool(state["lockdown"]), "cameras": cameras, "guards": guards,
            "recent_events": events,
            "permissions": {"view_cameras": True,
                "control_cameras": gang["rank"] in ("leader", "deputy", "captain"),
                "assign_patrols": gang["rank"] in ("leader", "deputy", "captain"),
                "lockdown": gang["rank"] in ("leader", "deputy")}}

    @app.get("/v76/gangs/security")
    def v76_security_overview(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        result = overview(db, gang)
        db.commit()
        return result

    @app.post("/v76/gangs/security/cameras/{camera_key}/view")
    def v76_camera_view(camera_key: str, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        if camera_key not in CAMERAS:
            raise HTTPException(404, "Security camera not found")
        ensure_security(db, gang["gang_id"], gang["server_id"])
        camera = one(db, """SELECT * FROM v76_gang_security_cameras
            WHERE gang_id=:g AND camera_key=:k""", g=gang["gang_id"], k=camera_key)
        if not camera or not camera["enabled"]:
            raise HTTPException(409, "This security camera is offline")
        slot = one(db, "SELECT hq_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang["gang_id"], server=gang["server_id"])
        log_event(db, gang["gang_id"], account.id, "camera_view", camera_key, "live_view_opened")
        db.commit()
        return {"success": True, "camera_key": camera_key, "hq_no": int(slot["hq_no"]),
                "pan": float(camera["pan"]), "tilt": float(camera["tilt"]), "fov": float(camera["fov"]),
                "live": True, "recording": False}

    @app.patch("/v76/gangs/security/cameras/{camera_key}")
    def v76_camera_control(camera_key: str, data: CameraControlIn,
                           account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        require_control(gang)
        if camera_key not in CAMERAS:
            raise HTTPException(404, "Security camera not found")
        if data.enabled is None and data.pan is None and data.tilt is None and data.fov is None:
            raise HTTPException(400, "At least one camera setting is required")
        ensure_security(db, gang["gang_id"], gang["server_id"])
        camera = one(db, """SELECT * FROM v76_gang_security_cameras
            WHERE gang_id=:g AND camera_key=:k""", g=gang["gang_id"], k=camera_key)
        enabled = int(data.enabled) if data.enabled is not None else int(camera["enabled"])
        pan = float(data.pan) if data.pan is not None else float(camera["pan"])
        tilt = float(data.tilt) if data.tilt is not None else float(camera["tilt"])
        fov = float(data.fov) if data.fov is not None else float(camera["fov"])
        db.execute(text("""UPDATE v76_gang_security_cameras SET enabled=:e,pan=:p,tilt=:t,
            fov=:f,updated_by=:a,updated_at=:n WHERE gang_id=:g AND camera_key=:k"""),
            {"e": enabled, "p": pan, "t": tilt, "f": fov, "a": account.id,
             "n": int(time.time()), "g": gang["gang_id"], "k": camera_key})
        log_event(db, gang["gang_id"], account.id, "camera_config", camera_key,
                  f"enabled={enabled};pan={pan:.1f};tilt={tilt:.1f};fov={fov:.1f}")
        db.commit()
        return {"success": True, "camera_key": camera_key, "enabled": bool(enabled),
                "pan": pan, "tilt": tilt, "fov": fov}

    @app.patch("/v76/gangs/security/guards/{guard_key}/patrol")
    def v76_guard_patrol(guard_key: str, data: PatrolControlIn,
                          account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        require_control(gang)
        if guard_key not in GUARDS:
            raise HTTPException(404, "Guard post not found")
        if data.route_key not in PATROL_ROUTES or data.status not in ("active", "paused"):
            raise HTTPException(400, "Invalid patrol route or status")
        ensure_security(db, gang["gang_id"], gang["server_id"])
        slot = one(db, "SELECT hq_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang["gang_id"], server=gang["server_id"])
        if not slot:
            raise HTTPException(409, "Gang HQ room has not been assigned")
        hq_no = int(slot["hq_no"])
        changed = db.execute(text("""UPDATE v76_gang_hq_patrols_v2 SET route_key=:r,status=:s,
            updated_by=:a,updated_at=:t WHERE server_id=:server AND hq_no=:h AND guard_key=:k"""),
            {"r": data.route_key, "s": data.status, "a": account.id, "t": int(time.time()),
             "server": account.server_id, "h": hq_no, "k": guard_key})
        if changed.rowcount != 1:
            raise HTTPException(404, "HQ patrol post not found")
        log_event(db, gang["gang_id"], account.id, "patrol_assignment", guard_key,
                  f"hq={hq_no};route={data.route_key};status={data.status}")
        db.commit()
        return {"success": True, "hq_no": hq_no, "guard_key": guard_key,
                "route_key": data.route_key, "status": data.status}

    @app.post("/v76/gangs/security/lockdown")
    def v76_security_lockdown(data: LockdownIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        require_command(gang)
        ensure_security(db, gang["gang_id"], gang["server_id"])
        db.execute(text("""UPDATE v76_gang_security_state SET lockdown=:v,
            updated_by=:a,updated_at=:t WHERE gang_id=:g"""),
            {"v": int(data.enabled), "a": account.id, "t": int(time.time()), "g": gang["gang_id"]})
        log_event(db, gang["gang_id"], account.id, "lockdown", "headquarters",
                  "enabled" if data.enabled else "disabled")
        db.commit()
        return {"success": True, "lockdown": data.enabled}

    @app.get("/v76/gangs/security/events")
    def v76_security_events(limit: int = 50, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        safe_limit = max(1, min(100, int(limit)))
        rows = db.execute(text("""SELECT id,actor_account_id,event_type,subject_key,details,created_at
            FROM v76_gang_security_events WHERE gang_id=:g ORDER BY id DESC LIMIT :n"""),
            {"g": gang["gang_id"], "n": safe_limit}).mappings().all()
        return {"events": [dict(x) for x in rows]}

    last_presence_check: dict[int, float] = {}
    presence_lock = Lock()

    def record_presence(account_id: int, x: float, y: float, z: float):
        """Called only with server-accepted WebSocket positions; returns a newly logged intrusion or None."""
        if not all(math.isfinite(float(v)) for v in (x, y, z)):
            return None
        if abs(float(y) - INTRUSION_ENTRY_CENTER_Y) > INTRUSION_VERTICAL_TOLERANCE_METERS:
            return None
        candidate_hq = None
        for hq_no, target in HQ_ENTRANCES.items():
            distance_sq = (float(x) - target[0]) ** 2 + (float(z) - target[1]) ** 2
            if distance_sq <= INTRUSION_RADIUS_METERS ** 2:
                candidate_hq = hq_no
                break
        # Most world movement never comes near an HQ entrance; avoid touching the DB for it.
        if candidate_hq is None:
            return None
        now_mono = time.monotonic()
        with presence_lock:
            if now_mono - last_presence_check.get(account_id, 0.0) < 1.0:
                return None
            last_presence_check[account_id] = now_mono
        now = int(time.time())
        with engine.begin() as conn:
            account_server = conn.execute(text("SELECT server_id FROM accounts WHERE id=:a"),
                {"a": account_id}).scalar_one_or_none()
            if not account_server:
                return None
            server_id = str(account_server)
            conn.execute(text("""INSERT INTO v73_gang_hq_slots_v2
                (gang_id,server_id,hq_no,room_no,assigned_at)
                SELECT legacy.gang_id,owner.server_id,legacy.hq_no,legacy.room_no,legacy.assigned_at
                FROM v73_gang_hq_slots legacy
                JOIN v24_gangs g ON g.id=legacy.gang_id
                JOIN accounts owner ON owner.id=g.owner_account_id
                WHERE owner.server_id=:server
                ON CONFLICT(gang_id) DO NOTHING"""), {"server": server_id})
            slots = conn.execute(text("""SELECT gang_id FROM v73_gang_hq_slots_v2
                WHERE hq_no=:h AND server_id=:server"""),
                {"h": candidate_hq, "server": server_id}).scalars().all()
            if not slots:
                return None
            # Six private gang rooms share one physical HQ entrance. Any member
            # assigned to this same building is authorized to pass its outer gate.
            own_hq_membership = conn.execute(text("""SELECT 1 FROM v24_gang_members m
                JOIN v73_gang_hq_slots_v2 s ON s.gang_id=m.gang_id
                JOIN accounts member_account ON member_account.id=m.account_id
                WHERE m.account_id=:a AND m.active=1 AND s.hq_no=:h
                  AND s.server_id=:server AND member_account.server_id=:server LIMIT 1"""),
                {"a": account_id, "h": candidate_hq, "server": server_id}).first()
            if own_hq_membership:
                return None
            alerts = []
            for gang_value in slots:
                gang_id = int(gang_value)
                inserted = conn.execute(text("""INSERT INTO v76_gang_security_alert_cooldowns
                    (gang_id,account_id,last_alert_at) VALUES(:g,:a,:t)
                    ON CONFLICT(gang_id,account_id) DO UPDATE SET last_alert_at=:t
                    WHERE v76_gang_security_alert_cooldowns.last_alert_at<=:cutoff
                    RETURNING gang_id"""),
                    {"g": gang_id, "a": account_id, "t": now,
                     "cutoff": now - INTRUSION_COOLDOWN_SECONDS}).first()
                if not inserted:
                    continue
                result = conn.execute(text("""INSERT INTO v76_gang_security_events
                    (gang_id,actor_account_id,event_type,subject_key,details,created_at)
                    VALUES(:g,:a,'intrusion','main_entrance',:d,:t) RETURNING id"""),
                    {"g": gang_id, "a": account_id,
                     "d": f"server_position_x={float(x):.1f};server_position_z={float(z):.1f}",
                     "t": now}).first()
                members = conn.execute(text("""SELECT m.account_id FROM v24_gang_members m
                    JOIN accounts member_account ON member_account.id=m.account_id
                    WHERE m.gang_id=:g AND m.active=1 AND member_account.server_id=:server"""),
                    {"g": gang_id, "server": server_id}).scalars().all()
                alerts.append({"gang_id": gang_id,
                    "event_id": int(result[0]) if result else 0,
                    "member_account_ids": [int(member_id) for member_id in members]})
            if not alerts:
                return None
            actor = conn.execute(text("SELECT display_name FROM profiles WHERE account_id=:a"),
                {"a": account_id}).scalar_one_or_none()
            return {"hq_no": candidate_hq,
                "actor_name": str(actor or f"Player {account_id}"),
                "alerts": alerts}

    return record_presence
