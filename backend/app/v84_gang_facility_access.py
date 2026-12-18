"""V84 gang facility registry and server-authoritative door access decisions.

This layer governs access to the gang's existing V73 private HQ room and its
logical secured facilities. It does not transfer real-estate title or create
3D meshes/door colliders; the game client must open a door only after the
server authorization response.
"""
from __future__ import annotations

import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text


POLICIES = ("member", "coordinator", "captain", "leadership")
POLICY_LEVEL = {name: index for index, name in enumerate(POLICIES)}
DOOR_FACILITY_MAP = {
    "door_hq_entry": "hq_entry",
    "door_briefing": "briefing",
    "door_garage": "garage",
    "door_armory": "armory",
    "door_vault": "vault",
    "door_command_room": "command_room",
}
FACILITIES = (
    ("hq_entry", "ممر ومداخل المقر", "member"),
    ("briefing", "قاعة الاجتماعات", "member"),
    ("garage", "مرآب العصابة", "coordinator"),
    ("armory", "مستودع العتاد", "captain"),
    ("vault", "الخزينة", "leadership"),
    ("command_room", "غرفة القيادة الخاصة", "leadership"),
)
RANK_LEVEL = {
    "leader": 4, "deputy": 3, "captain": 2,
    "coordinator": 1, "warrior": 0, "recruit": 0,
    "officer": 2, "member": 0,
}


class DoorAuthorizeIn(BaseModel):
    facility_key: str = Field(min_length=3, max_length=40, pattern="^[a-z0-9_]+$")
    door_key: str = Field(min_length=3, max_length=64, pattern="^[a-zA-Z0-9_:-]+$")


class FacilityPolicyIn(BaseModel):
    facility_key: str = Field(min_length=3, max_length=40, pattern="^[a-z0-9_]+$")
    access_policy: str = Field(pattern="^(member|coordinator|captain|leadership)$")
    reason: str = Field(min_length=8, max_length=180)


class FacilityGrantIn(BaseModel):
    facility_key: str = Field(min_length=3, max_length=40, pattern="^[a-z0-9_]+$")
    account_id: int = Field(gt=0)
    duration_hours: int = Field(default=24, ge=1, le=720)
    reason: str = Field(min_length=8, max_length=180)


class FacilityRevokeIn(BaseModel):
    grant_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)



def authorize_facility_access(db, gang_id: int, account_id: int,
                              facility_key: str, door_key: str) -> dict:
    """Shared authorization primitive used by both V84 doors and the real V73 HQ entry."""
    now = int(time.time())
    member = db.execute(text("""SELECT m.rank FROM v24_gang_members m
        WHERE m.gang_id=:gang AND m.account_id=:account AND m.active=1"""),
        {"gang":gang_id,"account":account_id}).mappings().first()
    if not member:
        raise HTTPException(403, "Active gang membership required")
    assigned = db.execute(text("""SELECT rank_key FROM v73_gang_rank_assignments
        WHERE gang_id=:gang AND account_id=:account"""),
        {"gang":gang_id,"account":account_id}).mappings().first()
    rank = str(assigned["rank_key"] if assigned else member["rank"])
    rank = "captain" if rank == "officer" else "recruit" if rank == "member" else rank
    slot = db.execute(text("SELECT hq_no,room_no FROM v73_gang_hq_slots WHERE gang_id=:gang"),
        {"gang":gang_id}).mappings().first()
    if not slot:
        raise HTTPException(409, "Gang HQ private room is not initialized")
    for key, label, policy in FACILITIES:
        db.execute(text("""INSERT INTO v84_gang_facilities
            (gang_id,hq_no,room_no,facility_key,display_name,access_policy,active,created_at,updated_at)
            VALUES(:gang,:hq,:room,:key,:label,:policy,1,:now,:now)
            ON CONFLICT(gang_id,facility_key) DO NOTHING"""),
            {"gang":gang_id,"hq":slot["hq_no"],"room":slot["room_no"],
             "key":key,"label":label,"policy":policy,"now":now})
    facility = db.execute(text("""SELECT * FROM v84_gang_facilities
        WHERE gang_id=:gang AND facility_key=:facility AND active=1"""),
        {"gang":gang_id,"facility":facility_key}).mappings().first()
    if not facility:
        raise HTTPException(404, "Active gang facility not found")
    expected = DOOR_FACILITY_MAP.get(door_key)
    grant = db.execute(text("""SELECT g.id FROM v84_gang_facility_grants g
        JOIN v24_gang_members m ON m.gang_id=g.gang_id AND m.account_id=g.account_id
            AND m.active=1 AND g.membership_generation=m.membership_generation
        WHERE g.gang_id=:gang AND g.facility_key=:facility AND g.account_id=:account
            AND g.status='active' AND g.expires_at>:now
        ORDER BY g.expires_at DESC,g.id DESC LIMIT 1"""),
        {"gang":gang_id,"facility":facility_key,"account":account_id,"now":now}).mappings().first()
    policy_ok = RANK_LEVEL.get(rank, -1) >= POLICY_LEVEL[facility["access_policy"]]
    door_matches = expected == facility_key
    allowed = bool(door_matches and (policy_ok or grant))
    reason = ("door_facility_mismatch" if not door_matches else
              "rank_policy" if policy_ok else
              "temporary_member_grant" if grant else "rank_below_required")
    db.execute(text("""INSERT INTO v84_gang_door_events
        (gang_id,facility_key,door_key,actor_id,actor_rank,decision,reason,created_at)
        VALUES(:gang,:facility,:door,:actor,:rank,:decision,:reason,:now)"""),
        {"gang":gang_id,"facility":facility_key,"door":door_key,"actor":account_id,
         "rank":rank,"decision":"allowed" if allowed else "denied",
         "reason":reason,"now":now})
    db.commit()
    return {"allowed":allowed,"decision":reason,"facility_key":facility_key,
            "door_key":door_key,"hq_no":int(facility["hq_no"]),
            "room_no":int(facility["room_no"]),"authorized_at":now}


def register_v84_gang_facility_access(app, engine, current_account, db_dep):
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v84_gang_facilities (
            id {id_column}, gang_id INTEGER NOT NULL, hq_no INTEGER NOT NULL,
            room_no INTEGER NOT NULL, facility_key VARCHAR(40) NOT NULL,
            display_name VARCHAR(100) NOT NULL, access_policy VARCHAR(16) NOT NULL,
            active INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL, UNIQUE(gang_id,facility_key))"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v84_gang_facility_grants (
            id {id_column}, gang_id INTEGER NOT NULL, facility_key VARCHAR(40) NOT NULL,
            account_id INTEGER NOT NULL, membership_generation INTEGER NOT NULL DEFAULT 0,
            granted_by INTEGER NOT NULL, reason VARCHAR(180) NOT NULL, expires_at INTEGER NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'active', created_at INTEGER NOT NULL,
            revoked_at INTEGER, revoke_reason VARCHAR(180) NOT NULL DEFAULT '')"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v84_gang_door_events (
            id {id_column}, gang_id INTEGER NOT NULL, facility_key VARCHAR(40) NOT NULL,
            door_key VARCHAR(64) NOT NULL, actor_id INTEGER NOT NULL,
            actor_rank VARCHAR(24) NOT NULL, decision VARCHAR(12) NOT NULL,
            reason VARCHAR(180) NOT NULL, created_at INTEGER NOT NULL)"""))
        grant_columns = {column["name"] for column in inspect(conn).get_columns("v84_gang_facility_grants")}
        if "membership_generation" not in grant_columns:
            conn.execute(text("""ALTER TABLE v84_gang_facility_grants
                ADD COLUMN membership_generation INTEGER NOT NULL DEFAULT 0"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v84_facilities_gang ON v84_gang_facilities(gang_id,active,facility_key)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v84_grants_account ON v84_gang_facility_grants(gang_id,account_id,status,expires_at)"))
        conn.execute(text("""UPDATE v84_gang_facility_grants SET status='replaced'
            WHERE status='active' AND id NOT IN (
                SELECT MAX(id) FROM v84_gang_facility_grants
                WHERE status='active' GROUP BY gang_id,facility_key,account_id)"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v84_active_grant
            ON v84_gang_facility_grants(gang_id,facility_key,account_id) WHERE status='active'"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v84_door_audit ON v84_gang_door_events(gang_id,created_at,id)"))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def actor_gang(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,g.tag,m.rank
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            WHERE m.account_id=:actor AND m.active=1""", actor=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:actor AND gang_id=:gang""",
            actor=account_id, gang=row["gang_id"])
        rank = str(assigned["rank_key"] if assigned else row["rank"])
        if rank == "officer":
            rank = "captain"
        elif rank == "member":
            rank = "recruit"
        return {"gang_id": int(row["gang_id"]), "gang_name": row["name"],
                "tag": row["tag"], "rank": rank}

    def target_rank(db, gang_id, account_id):
        row = one(db, """SELECT m.rank FROM v24_gang_members m
            WHERE m.gang_id=:gang AND m.account_id=:target AND m.active=1""",
            gang=gang_id, target=account_id)
        if not row:
            raise HTTPException(404, "Active gang member not found")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:target AND gang_id=:gang""",
            target=account_id, gang=gang_id)
        rank = str(assigned["rank_key"] if assigned else row["rank"])
        return "captain" if rank == "officer" else "recruit" if rank == "member" else rank

    def require_leadership(gang):
        if gang["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Gang leadership required")

    def ensure_facilities(db, gang_id):
        slot = one(db, "SELECT hq_no,room_no FROM v73_gang_hq_slots WHERE gang_id=:gang",
                   gang=gang_id)
        if not slot:
            raise HTTPException(409, "Enter the gang HQ once to initialize its assigned private room")
        now = int(time.time())
        for key, label, policy in FACILITIES:
            db.execute(text("""INSERT INTO v84_gang_facilities
                (gang_id,hq_no,room_no,facility_key,display_name,access_policy,active,created_at,updated_at)
                VALUES(:gang,:hq,:room,:key,:label,:policy,1,:now,:now)
                ON CONFLICT(gang_id,facility_key) DO NOTHING"""),
                {"gang":gang_id,"hq":slot["hq_no"],"room":slot["room_no"],
                 "key":key,"label":label,"policy":policy,"now":now})
        return dict(slot)

    def facility_row(db, gang_id, facility_key):
        row = one(db, """SELECT * FROM v84_gang_facilities
            WHERE gang_id=:gang AND facility_key=:key AND active=1""",
            gang=gang_id, key=facility_key)
        if not row:
            raise HTTPException(404, "Active gang facility not found")
        return row

    def has_grant(db, gang_id, facility_key, account_id, now):
        grant = one(db, """SELECT g.id,g.expires_at FROM v84_gang_facility_grants g
            JOIN v24_gang_members m ON m.gang_id=g.gang_id AND m.account_id=g.account_id
                AND m.active=1 AND g.membership_generation=m.membership_generation
            WHERE g.gang_id=:gang AND g.facility_key=:facility AND g.account_id=:account
            AND g.status='active' AND g.expires_at>:now
            ORDER BY g.expires_at DESC,g.id DESC LIMIT 1""",
            gang=gang_id, facility=facility_key, account=account_id, now=now)
        return grant

    def log_event(db, gang_id, facility_key, door_key, account_id, rank, decision, reason, now):
        db.execute(text("""INSERT INTO v84_gang_door_events
            (gang_id,facility_key,door_key,actor_id,actor_rank,decision,reason,created_at)
            VALUES(:gang,:facility,:door,:actor,:rank,:decision,:reason,:now)"""),
            {"gang":gang_id,"facility":facility_key,"door":door_key,
             "actor":account_id,"rank":rank,"decision":decision,
             "reason":reason[:180],"now":now})

    @app.get("/v84/gangs/facilities")
    def v84_facilities(account=Depends(current_account), db=Depends(db_dep)):
        gang = actor_gang(db, account.id)
        slot = ensure_facilities(db, gang["gang_id"])
        now = int(time.time())
        rows = db.execute(text("""SELECT * FROM v84_gang_facilities
            WHERE gang_id=:gang AND active=1 ORDER BY id"""), {"gang":gang["gang_id"]}).mappings().all()
        result = []
        for row in rows:
            grant = has_grant(db, gang["gang_id"], row["facility_key"], account.id, now)
            allowed = (RANK_LEVEL.get(gang["rank"], -1) >= POLICY_LEVEL[row["access_policy"]]
                       or grant is not None)
            result.append({"facility_key":row["facility_key"],"display_name":row["display_name"],
                "access_policy":row["access_policy"],"allowed":allowed,
                "grant_expires_at":int(grant["expires_at"]) if grant else 0})
        db.commit()
        return {"version":"V84","gang_id":gang["gang_id"],"gang_name":gang["gang_name"],
            "hq_no":slot["hq_no"],"room_no":slot["room_no"],
            "facilities":result,"access_is_server_authorized":True,
            "property_title_transferred":False}

    @app.post("/v84/gangs/facilities/authorize-door")
    def v84_authorize_door(data: DoorAuthorizeIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = actor_gang(db, account.id)
        ensure_facilities(db, gang["gang_id"])
        facility = facility_row(db, gang["gang_id"], data.facility_key)
        now = int(time.time())
        decision = authorize_facility_access(db, gang["gang_id"], account.id,
            data.facility_key, data.door_key)
        return {"success":True,**decision,
            "client_must_open_door_only_when_allowed":True}

    @app.post("/v84/gangs/facilities/policy")
    def v84_set_policy(data: FacilityPolicyIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = actor_gang(db, account.id)
        require_leadership(gang)
        if len(data.reason.strip()) < 8:
            raise HTTPException(422, "Reason must contain at least 8 non-space characters")
        ensure_facilities(db, gang["gang_id"])
        facility = facility_row(db, gang["gang_id"], data.facility_key)
        if gang["rank"] == "deputy" and POLICY_LEVEL[data.access_policy] < POLICY_LEVEL[facility["access_policy"]]:
            raise HTTPException(403, "Deputy may tighten facility access but only the leader may loosen it")
        now = int(time.time())
        db.execute(text("""UPDATE v84_gang_facilities SET access_policy=:policy,updated_at=:now
            WHERE id=:id AND gang_id=:gang AND active=1"""),
            {"policy":data.access_policy,"now":now,"id":facility["id"],"gang":gang["gang_id"]})
        log_event(db, gang["gang_id"], data.facility_key, "policy_change", account.id,
                  gang["rank"], "updated", data.reason.strip(), now)
        db.commit()
        return {"success":True,"facility_key":data.facility_key,
            "access_policy":data.access_policy,"updated_at":now}

    @app.post("/v84/gangs/facilities/grant")
    def v84_grant(data: FacilityGrantIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = actor_gang(db, account.id)
        require_leadership(gang)
        if len(data.reason.strip()) < 8:
            raise HTTPException(422, "Reason must contain at least 8 non-space characters")
        ensure_facilities(db, gang["gang_id"])
        facility_row(db, gang["gang_id"], data.facility_key)
        target_rank_value = target_rank(db, gang["gang_id"], data.account_id)
        target_membership = one(db, """SELECT membership_generation FROM v24_gang_members
            WHERE gang_id=:gang AND account_id=:target AND active=1""",
            gang=gang["gang_id"], target=data.account_id)
        if not target_membership:
            raise HTTPException(404, "Active gang member not found")
        if gang["rank"] == "deputy" and target_rank_value in ("leader", "deputy"):
            raise HTTPException(403, "Deputy cannot grant facility access to gang leadership")
        now = int(time.time())
        expires = now + data.duration_hours * 3600
        db.execute(text("""UPDATE v84_gang_facility_grants SET status='revoked',revoked_at=:now,
            revoke_reason='replaced by a newer grant'
            WHERE gang_id=:gang AND facility_key=:facility AND account_id=:target AND status='active'"""),
            {"now":now,"gang":gang["gang_id"],"facility":data.facility_key,"target":data.account_id})
        inserted = db.execute(text("""INSERT INTO v84_gang_facility_grants
            (gang_id,facility_key,account_id,membership_generation,granted_by,reason,expires_at,status,created_at)
            VALUES(:gang,:facility,:target,:generation,:actor,:reason,:expires,'active',:now)
            RETURNING id"""),
            {"gang":gang["gang_id"],"facility":data.facility_key,"target":data.account_id,
             "generation":int(target_membership["membership_generation"]),
             "actor":account.id,"reason":data.reason.strip(),"expires":expires,"now":now}).scalar_one()
        log_event(db, gang["gang_id"], data.facility_key, "access_grant", account.id,
                  gang["rank"], "granted", f"target={data.account_id}; {data.reason.strip()}", now)
        db.commit()
        return {"success":True,"grant_id":int(inserted),"account_id":data.account_id,
            "facility_key":data.facility_key,"expires_at":expires}

    @app.post("/v84/gangs/facilities/revoke")
    def v84_revoke(data: FacilityRevokeIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = actor_gang(db, account.id)
        require_leadership(gang)
        if len(data.reason.strip()) < 8:
            raise HTTPException(422, "Reason must contain at least 8 non-space characters")
        row = one(db, """SELECT * FROM v84_gang_facility_grants
            WHERE id=:id AND gang_id=:gang AND status='active'""",
            id=data.grant_id, gang=gang["gang_id"])
        if not row:
            raise HTTPException(404, "Active facility grant not found")
        if gang["rank"] == "deputy" and int(row["granted_by"]) != int(account.id):
            raise HTTPException(403, "Deputy may revoke only grants they issued")
        now = int(time.time())
        db.execute(text("""UPDATE v84_gang_facility_grants SET status='revoked',revoked_at=:now,
            revoke_reason=:reason WHERE id=:id AND gang_id=:gang AND status='active'"""),
            {"now":now,"reason":data.reason.strip(),"id":data.grant_id,"gang":gang["gang_id"]})
        log_event(db, gang["gang_id"], row["facility_key"], "access_revoke", account.id,
                  gang["rank"], "revoked", f"grant={data.grant_id}; {data.reason.strip()}", now)
        db.commit()
        return {"success":True,"grant_id":data.grant_id,"revoked_at":now}

    @app.get("/v84/gangs/facilities/audit")
    def v84_audit(limit: int = 50, account=Depends(current_account), db=Depends(db_dep)):
        gang = actor_gang(db, account.id)
        require_leadership(gang)
        if limit < 1 or limit > 100:
            raise HTTPException(422, "Audit limit must be between 1 and 100")
        rows = db.execute(text("""SELECT id,facility_key,door_key,actor_id,actor_rank,
            decision,reason,created_at FROM v84_gang_door_events
            WHERE gang_id=:gang ORDER BY id DESC LIMIT :limit"""),
            {"gang":gang["gang_id"],"limit":limit}).mappings().all()
        return {"events":[dict(row) for row in rows],"count":len(rows)}
