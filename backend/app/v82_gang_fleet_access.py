"""V82: owner-consented gang fleet access grants and exclusive dispatch reservations.

This layer does not impersonate vehicle ownership or mint the existing vehicle
driving lease. Actual spawn/state/lock authorization remains owner-only until those
core routes are migrated and tested as a separate integration.
"""
from __future__ import annotations
import hashlib
import json
import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

class GrantIn(BaseModel):
    vehicle_id: int = Field(gt=0)
    account_id: int = Field(gt=0)
    note: str = Field(default="", max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class KeyActionIn(BaseModel):
    key_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class BookingIn(BaseModel):
    vehicle_id: int = Field(gt=0)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class BookingActionIn(BaseModel):
    booking_id: int = Field(gt=0)
    reason: str = Field(default="", max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

def register_v82_gang_fleet_access(app, engine, current_account, db_dep, write_db_dep=None):
    write_db_dep = write_db_dep or db_dep
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v82_gang_vehicle_keys (
            id {id_column}, gang_id INTEGER NOT NULL, vehicle_id INTEGER NOT NULL,
            owner_id INTEGER NOT NULL, grantee_id INTEGER NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'active', note VARCHAR(180) NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL, revoked_at INTEGER)"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v82_gang_fleet_bookings (
            id {id_column}, gang_id INTEGER NOT NULL, vehicle_id INTEGER NOT NULL,
            key_id INTEGER NOT NULL, owner_id INTEGER NOT NULL, driver_id INTEGER NOT NULL,
            status VARCHAR(24) NOT NULL DEFAULT 'reserved', expires_at INTEGER NOT NULL,
            created_at INTEGER NOT NULL, confirmed_at INTEGER, released_at INTEGER,
            release_reason VARCHAR(180) NOT NULL DEFAULT '')"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v82_active_vehicle_key
            ON v82_gang_vehicle_keys(vehicle_id,grantee_id) WHERE status='active'"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v82_one_live_booking
            ON v82_gang_fleet_bookings(vehicle_id)
            WHERE status IN ('reserved','handover_confirmed')"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v82_keys_gang ON v82_gang_vehicle_keys(gang_id,status,vehicle_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v82_bookings_gang ON v82_gang_fleet_bookings(gang_id,status,created_at)"))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v82_fleet_requests (
            gang_id INTEGER NOT NULL, actor_id INTEGER NOT NULL, request_id VARCHAR(64) NOT NULL,
            action VARCHAR(32) NOT NULL, payload_hash VARCHAR(64) NOT NULL,
            response_json TEXT, created_at INTEGER NOT NULL,
            PRIMARY KEY(gang_id,actor_id,request_id))"""))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def begin_request(db, gang_id, actor_id, request_id, action, payload):
        key = (request_id or "").strip().lower()
        if not key:
            return None
        if len(key) not in (32, 64) or any(ch not in "0123456789abcdef" for ch in key):
            raise HTTPException(422, "Invalid fleet request_id")
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        inserted = db.execute(text("""INSERT INTO v82_fleet_requests
            (gang_id,actor_id,request_id,action,payload_hash,created_at)
            VALUES(:gang,:actor,:request,:action,:digest,:now)
            ON CONFLICT(gang_id,actor_id,request_id) DO NOTHING RETURNING request_id"""),
            {"gang":gang_id,"actor":actor_id,"request":key,"action":action,
             "digest":digest,"now":int(time.time())}).first()
        if inserted:
            return key
        previous = one(db, """SELECT action,payload_hash,response_json FROM v82_fleet_requests
            WHERE gang_id=:gang AND actor_id=:actor AND request_id=:request""",
            gang=gang_id,actor=actor_id,request=key)
        if not previous or previous["action"] != action or previous["payload_hash"] != digest:
            raise HTTPException(409, "Fleet request_id was already used for a different operation")
        if not previous["response_json"]:
            raise HTTPException(409, "Fleet request is still processing; refresh and retry")
        response = json.loads(previous["response_json"])
        response["duplicate"] = True
        return response

    def finish_request(db, gang_id, actor_id, request_id, response):
        if request_id:
            db.execute(text("""UPDATE v82_fleet_requests SET response_json=:response
                WHERE gang_id=:gang AND actor_id=:actor AND request_id=:request"""),
                {"response":json.dumps(response,ensure_ascii=False,separators=(",",":")),
                 "gang":gang_id,"actor":actor_id,"request":request_id})

    def gang_for(db, account_id, server_id, lock=False):
        lock_clause = " FOR UPDATE OF m,g" if lock and db.get_bind().dialect.name == "postgresql" else ""
        row = one(db, """SELECT g.id AS gang_id,m.rank FROM v24_gang_members m
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts actor_account ON actor_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:actor AND m.active=1
              AND actor_account.server_id=:server AND gang_owner.server_id=:server""" + lock_clause,
            actor=account_id, server=server_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:actor AND gang_id=:gang""", actor=account_id, gang=row["gang_id"])
        rank = str(assigned["rank_key"] if assigned else {"officer":"captain","member":"recruit"}.get(row["rank"], row["rank"]))
        return {"gang_id": int(row["gang_id"]), "rank": rank}

    def active_member(db, gang_id, account_id, server_id):
        return one(db, """SELECT m.account_id FROM v24_gang_members m
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.gang_id=:gang AND m.account_id=:target AND m.active=1
              AND member_account.server_id=:server AND gang_owner.server_id=:server""",
            gang=gang_id, target=account_id, server=server_id) is not None

    def fleet_vehicle(db, gang_id, vehicle_id, server_id, lock=False):
        suffix = " FOR UPDATE OF f,v" if lock and db.get_bind().dialect.name == "postgresql" else ""
        row = one(db, """SELECT f.id AS fleet_id,f.status AS fleet_status,f.contributor_id,
            f.withdrawn_at,v.owner_account_id,v.stored,v.lease_token,v.lease_until,
            v.model_id,v.display_name,v.plate
            FROM v81_gang_fleet f JOIN owned_vehicles v ON v.id=f.vehicle_id
            JOIN accounts vehicle_owner ON vehicle_owner.id=v.owner_account_id
            JOIN v24_gangs g ON g.id=f.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE f.gang_id=:gang AND f.vehicle_id=:vehicle AND f.withdrawn_at IS NULL
              AND vehicle_owner.server_id=:server AND gang_owner.server_id=:server""" + suffix,
            gang=gang_id, vehicle=vehicle_id, server=server_id)
        if not row:
            raise HTTPException(404, "Active contributed gang fleet vehicle not found")
        if int(row["owner_account_id"]) != int(row["contributor_id"]):
            raise HTTPException(409, "Vehicle legal ownership changed; fleet access is suspended")
        return row

    def ensure_dispatchable(row, now):
        if row["fleet_status"] != "available":
            raise HTTPException(409, "Fleet vehicle is not marked available")
        if not bool(row["stored"]):
            raise HTTPException(409, "Vehicle must be stored before dispatch reservation")
        if row["lease_token"] and int(row["lease_until"] or 0) > now:
            raise HTTPException(409, "Vehicle already has an active owner driving lease")

    def expire_bookings(db, now):
        db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='expired'
            WHERE status IN ('reserved','handover_confirmed') AND expires_at<=:now"""), {"now": now})

    def log(db, gang_id, actor_id, action, vehicle_id, reason):
        db.execute(text("""INSERT INTO v81_asset_movements
            (gang_id,actor_id,target_id,action,item_key,quantity,source,destination,reason,created_at)
            VALUES(:gang,:actor,NULL,:action,:item,1,'fleet_access','fleet_access',:reason,:now)"""),
            {"gang":gang_id,"actor":actor_id,"action":action,"item":"vehicle:"+str(vehicle_id),
             "reason":reason[:180],"now":int(time.time())})

    @app.get("/v82/gangs/fleet/access")
    def v82_access(account=Depends(current_account), db=Depends(db_dep)):
        gang = gang_for(db, account.id, account.server_id)
        now = int(time.time())
        expire_bookings(db, now)
        keys = db.execute(text("""SELECT k.id,k.vehicle_id,k.owner_id,k.grantee_id,k.status,k.note,k.created_at,
            v.display_name,v.model_id,v.plate FROM v82_gang_vehicle_keys k
            JOIN owned_vehicles v ON v.id=k.vehicle_id
            JOIN accounts owner_account ON owner_account.id=k.owner_id
            JOIN accounts grantee_account ON grantee_account.id=k.grantee_id
            JOIN v24_gangs g ON g.id=k.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE k.gang_id=:gang AND k.status='active' AND owner_account.server_id=:server AND gang_owner.server_id=:server
              AND (k.owner_id=:actor OR (k.grantee_id=:actor AND grantee_account.server_id=:server))
            ORDER BY k.created_at DESC LIMIT 100"""),
            {"gang":gang["gang_id"],"actor":account.id,"now":now,"server":account.server_id}).mappings().all()
        bookings = db.execute(text("""SELECT b.id,b.vehicle_id,b.key_id,b.owner_id,b.driver_id,b.status,
            b.expires_at,b.created_at,b.confirmed_at,b.released_at FROM v82_gang_fleet_bookings b
            JOIN accounts owner_account ON owner_account.id=b.owner_id
            JOIN accounts driver_account ON driver_account.id=b.driver_id
            JOIN v24_gangs g ON g.id=b.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE b.gang_id=:gang AND owner_account.server_id=:server
              AND gang_owner.server_id=:server
              AND (b.owner_id=:actor OR (b.driver_id=:actor AND driver_account.server_id=:server))
            ORDER BY b.created_at DESC LIMIT 50"""),
            {"gang":gang["gang_id"],"actor":account.id,"server":account.server_id}).mappings().all()
        db.commit()
        return {"version":"V82","keys":[dict(x) for x in keys],"bookings":[dict(x) for x in bookings],
            "vehicle_operation_enabled":False,
            "notice":"Owner-issued access and booking records. Shared driving becomes available only after V83 confirms handover and issues a server-side vehicle lease."}

    @app.post("/v82/gangs/fleet/access/grant")
    def v82_grant(data: GrantIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        request = begin_request(db, gang["gang_id"], account.id, data.request_id, "grant",
            {"vehicle_id":data.vehicle_id,"account_id":data.account_id,"note":data.note.strip()})
        if isinstance(request, dict):
            return request
        row = fleet_vehicle(db, gang["gang_id"], data.vehicle_id, account.server_id, lock=True)
        if int(row["contributor_id"]) != int(account.id) or int(row["owner_account_id"]) != int(account.id):
            raise HTTPException(403, "Only the legal vehicle contributor can grant access")
        if data.account_id == account.id:
            raise HTTPException(400, "Owner already has native vehicle access")
        if not active_member(db, gang["gang_id"], data.account_id, account.server_id):
            raise HTTPException(404, "Access recipient must be an active member of this gang")
        ensure_dispatchable(row, int(time.time()))
        now = int(time.time())
        expire_bookings(db, now)
        try:
            created = db.execute(text("""INSERT INTO v82_gang_vehicle_keys
                (gang_id,vehicle_id,owner_id,grantee_id,status,note,created_at)
                VALUES(:gang,:vehicle,:owner,:grantee,'active',:note,:now) RETURNING id"""),
                {"gang":gang["gang_id"],"vehicle":data.vehicle_id,"owner":account.id,
                 "grantee":data.account_id,"note":data.note.strip(),"now":now}).scalar_one()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "An active access grant already exists for this member")
        log(db, gang["gang_id"], account.id, "fleet_access_granted", data.vehicle_id, "منح تصريح وصول للعصابة")
        response = {"success":True,"key_id":int(created),"vehicle_id":data.vehicle_id,
            "owner_id":account.id,"grantee_id":data.account_id,
            "scope":"gang_dispatch_reservation_only","vehicle_operation_enabled":False,"duplicate":False}
        finish_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v82/gangs/fleet/access/revoke")
    def v82_revoke(data: KeyActionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        request = begin_request(db, gang["gang_id"], account.id, data.request_id, "revoke",
            {"key_id":data.key_id,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        key = one(db, """SELECT * FROM v82_gang_vehicle_keys
            WHERE id=:key AND gang_id=:gang AND status='active'""",
            key=data.key_id, gang=gang["gang_id"])
        if not key:
            raise HTTPException(404, "Active fleet access grant not found")
        if int(key["owner_id"]) != int(account.id):
            raise HTTPException(403, "Only the vehicle owner can revoke this access grant")
        fleet_lock_suffix = " FOR UPDATE OF f,v" if db.get_bind().dialect.name == "postgresql" else ""
        row_lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        cleanup_vehicle = one(db, """SELECT f.contributor_id,v.owner_account_id
            FROM v81_gang_fleet f JOIN owned_vehicles v ON v.id=f.vehicle_id
            JOIN accounts vehicle_owner ON vehicle_owner.id=v.owner_account_id
            JOIN v24_gangs g ON g.id=f.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE f.gang_id=:gang AND f.vehicle_id=:vehicle
              AND vehicle_owner.server_id=:server AND gang_owner.server_id=:server""" + fleet_lock_suffix,
            gang=gang["gang_id"],vehicle=key["vehicle_id"],server=account.server_id)
        if not cleanup_vehicle:
            raise HTTPException(404, "Contributed vehicle not found in this server")
        if int(cleanup_vehicle["owner_account_id"]) != int(account.id) or int(cleanup_vehicle["contributor_id"]) != int(account.id):
            raise HTTPException(403, "Only the legal vehicle contributor can revoke this access grant")
        key = one(db, """SELECT * FROM v82_gang_vehicle_keys
            WHERE id=:key AND gang_id=:gang AND status='active'""" + row_lock_suffix,
            key=data.key_id, gang=gang["gang_id"])
        if not key:
            raise HTTPException(409, "Fleet access grant changed; refresh and retry")
        now = int(time.time())
        active_driver = one(db, """SELECT vehicle_id FROM v83_gang_driver_leases
            WHERE key_id=:key AND status='active' LIMIT 1""" + row_lock_suffix, key=data.key_id)
        active_booking = one(db, """SELECT vehicle_id FROM v82_gang_fleet_bookings
            WHERE key_id=:key AND status='active_driving' LIMIT 1""" + row_lock_suffix, key=data.key_id)
        changed = db.execute(text("""UPDATE v82_gang_vehicle_keys SET status='revoked',revoked_at=:now
            WHERE id=:key AND status='active'"""), {"now":now,"key":data.key_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Fleet access grant changed; refresh and retry")
        lease_changed = db.execute(text("""UPDATE v83_gang_driver_leases SET status='revoked',ended_at=:now,end_reason=:reason
            WHERE key_id=:key AND status='active'"""),
            {"now":now,"reason":data.reason.strip(),"key":data.key_id})
        if active_driver and lease_changed.rowcount != 1:
            raise HTTPException(409, "Delegated driver lease changed during revocation")
        db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='revoked',released_at=:now,
            release_reason=:reason WHERE key_id=:key
            AND status IN ('reserved','handover_confirmed','active_driving')"""),
            {"now":now,"reason":data.reason.strip(),"key":data.key_id})
        vehicle_to_secure = active_driver or active_booking
        if vehicle_to_secure:
            stored = db.execute(text("""UPDATE owned_vehicles SET stored=1,locked=1,lease_token=NULL,
                lease_until=0,last_state_at=0 WHERE id=:vehicle AND owner_account_id=:owner"""),
                {"vehicle":vehicle_to_secure["vehicle_id"],"owner":account.id})
            if stored.rowcount != 1:
                raise HTTPException(409, "Vehicle state changed while revoking shared driving")
        log(db, gang["gang_id"], account.id, "fleet_access_revoked", int(key["vehicle_id"]), data.reason)
        response = {"success":True,"key_id":data.key_id,"status":"revoked","duplicate":False}
        finish_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v82/gangs/fleet/book")
    def v82_book(data: BookingIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        request = begin_request(db, gang["gang_id"], account.id, data.request_id, "book",
            {"vehicle_id":data.vehicle_id})
        if isinstance(request, dict):
            return request
        now = int(time.time())
        expire_bookings(db, now)
        row = fleet_vehicle(db, gang["gang_id"], data.vehicle_id, account.server_id, lock=True)
        ensure_dispatchable(row, now)
        lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        key = one(db, """SELECT * FROM v82_gang_vehicle_keys
            WHERE gang_id=:gang AND vehicle_id=:vehicle AND grantee_id=:actor AND status='active'""" + lock_suffix,
            gang=gang["gang_id"],vehicle=data.vehicle_id,actor=account.id)
        if not key or int(key["owner_id"]) != int(row["owner_account_id"]):
            raise HTTPException(403, "An active owner-issued fleet access grant is required")
        if not active_member(db, gang["gang_id"], account.id, account.server_id):
            raise HTTPException(403, "Gang membership is no longer active")
        try:
            created = db.execute(text("""INSERT INTO v82_gang_fleet_bookings
                (gang_id,vehicle_id,key_id,owner_id,driver_id,status,expires_at,created_at)
                VALUES(:gang,:vehicle,:key,:owner,:driver,'reserved',:expires,:now) RETURNING id"""),
                {"gang":gang["gang_id"],"vehicle":data.vehicle_id,"key":key["id"],
                 "owner":key["owner_id"],"driver":account.id,"expires":now+900,"now":now}).scalar_one()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Another member already holds the active dispatch reservation")
        log(db, gang["gang_id"], account.id, "fleet_dispatch_reserved", data.vehicle_id, "حجز تصريح استلام لمدة 15 دقيقة")
        response = {"success":True,"booking_id":int(created),"vehicle_id":data.vehicle_id,
            "status":"reserved","expires_at":now+900,"vehicle_operation_enabled":False,"duplicate":False}
        finish_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v82/gangs/fleet/handover-confirm")
    def v82_handover_confirm(data: BookingActionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        request = begin_request(db, gang["gang_id"], account.id, data.request_id, "handover_confirm",
            {"booking_id":data.booking_id,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        now = int(time.time())
        booking = one(db, "SELECT * FROM v82_gang_fleet_bookings WHERE id=:booking AND gang_id=:gang",
            booking=data.booking_id,gang=gang["gang_id"])
        if not booking:
            raise HTTPException(404, "Fleet dispatch reservation not found")
        if int(booking["owner_id"]) != int(account.id):
            raise HTTPException(403, "Only the vehicle owner can confirm this authorization handover")
        if booking["status"] != "reserved" or int(booking["expires_at"]) <= now:
            raise HTTPException(409, "Reservation is no longer active")
        current_vehicle = fleet_vehicle(db, gang["gang_id"], int(booking["vehicle_id"]), account.server_id, lock=True)
        lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        booking = one(db, "SELECT * FROM v82_gang_fleet_bookings WHERE id=:booking AND gang_id=:gang" + lock_suffix,
            booking=data.booking_id,gang=gang["gang_id"])
        if not booking or booking["status"] != "reserved" or int(booking["expires_at"]) <= now:
            raise HTTPException(409, "Reservation changed or expired before handover confirmation")
        ensure_dispatchable(current_vehicle, now)
        if int(current_vehicle["owner_account_id"]) != int(booking["owner_id"]):
            raise HTTPException(409, "Vehicle owner changed after reservation")
        if not active_member(db, gang["gang_id"], int(booking["driver_id"]), account.server_id):
            db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='revoked',released_at=:now,
                release_reason='driver membership inactive' WHERE id=:id"""), {"now":now,"id":data.booking_id})
            db.commit()
            raise HTTPException(409, "Driver is no longer an active gang member")
        key = one(db, "SELECT status FROM v82_gang_vehicle_keys WHERE id=:key", key=booking["key_id"])
        if not key or key["status"] != "active":
            raise HTTPException(409, "Owner access grant has been revoked")
        changed = db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='handover_confirmed',
            confirmed_at=:now WHERE id=:id AND status='reserved' AND expires_at>:now"""),
            {"now":now,"id":data.booking_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Reservation changed or expired before handover confirmation")
        log(db, gang["gang_id"], account.id, "fleet_handover_authorized", int(booking["vehicle_id"]),
            data.reason or "تأكيد تصريح استلام المركبة")
        response = {"success":True,"booking_id":data.booking_id,"status":"handover_confirmed",
            "vehicle_operation_enabled":False,
            "notice":"Owner authorization confirmed. The assigned active gang member can now request a server-validated V83 driving lease.",
            "duplicate":False}
        finish_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v82/gangs/fleet/release")
    def v82_release(data: BookingActionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        request = begin_request(db, gang["gang_id"], account.id, data.request_id, "release",
            {"booking_id":data.booking_id,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        booking = one(db, """SELECT * FROM v82_gang_fleet_bookings
            WHERE id=:booking AND gang_id=:gang
            AND status IN ('reserved','handover_confirmed','active_driving')""",
            booking=data.booking_id,gang=gang["gang_id"])
        if not booking:
            raise HTTPException(404, "Active dispatch reservation not found")
        if int(account.id) not in (int(booking["owner_id"]),int(booking["driver_id"])):
            raise HTTPException(403, "Only the owner or assigned driver can release this reservation")
        # Releasing a reservation must remain possible even if the fleet entry
        # was withdrawn after handover. Validate the legal vehicle and server scope
        # directly instead of requiring an active fleet listing.
        vehicle_lock = " FOR UPDATE OF v,f" if db.get_bind().dialect.name == "postgresql" else ""
        vehicle = one(db, """SELECT v.id,v.owner_account_id
            FROM owned_vehicles v
            JOIN accounts vehicle_owner ON vehicle_owner.id=v.owner_account_id
            JOIN v81_gang_fleet f ON f.vehicle_id=v.id AND f.gang_id=:gang
            JOIN v24_gangs g ON g.id=f.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE v.id=:vehicle AND vehicle_owner.server_id=:server
              AND gang_owner.server_id=:server""" + vehicle_lock,
            gang=gang["gang_id"],vehicle=booking["vehicle_id"],server=account.server_id)
        if not vehicle:
            raise HTTPException(404, "Gang vehicle record not found in this server")
        if int(vehicle["owner_account_id"]) != int(booking["owner_id"]):
            raise HTTPException(409, "Vehicle legal ownership changed; release requires owner review")
        lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        now = int(time.time())
        # Keep the same vehicle -> driver lease -> booking lock order as the
        # heartbeat path to avoid a release/heartbeat deadlock on PostgreSQL.
        active_driver = one(db, """SELECT vehicle_id FROM v83_gang_driver_leases
            WHERE booking_id=:booking AND status='active' LIMIT 1""" + lock_suffix, booking=data.booking_id)
        booking = one(db, """SELECT * FROM v82_gang_fleet_bookings
            WHERE id=:booking AND gang_id=:gang
            AND status IN ('reserved','handover_confirmed','active_driving')""" + lock_suffix,
            booking=data.booking_id,gang=gang["gang_id"])
        if not booking:
            raise HTTPException(409, "Dispatch reservation changed; refresh and retry")
        lease_changed = db.execute(text("""UPDATE v83_gang_driver_leases SET status='released',ended_at=:now,end_reason=:reason
            WHERE booking_id=:booking AND status='active'"""),
            {"now":now,"reason":data.reason.strip() or "released","booking":data.booking_id})
        if active_driver and lease_changed.rowcount != 1:
            raise HTTPException(409, "Delegated driver lease changed during release")
        changed = db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='released',
            released_at=:now,release_reason=:reason WHERE id=:id
            AND status IN ('reserved','handover_confirmed','active_driving')"""),
            {"now":now,"reason":data.reason.strip() or "released","id":data.booking_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Dispatch reservation changed; refresh and retry")
        # An active_driving booking must never leave the vehicle unlocked,
        # even if a legacy/corrupt row is missing from the delegated lease table.
        if active_driver or booking["status"] == "active_driving":
            stored = db.execute(text("""UPDATE owned_vehicles SET stored=1,locked=1,lease_token=NULL,
                lease_until=0,last_state_at=0 WHERE id=:vehicle AND owner_account_id=:owner"""),
                {"vehicle":booking["vehicle_id"],"owner":booking["owner_id"]})
            if stored.rowcount != 1:
                raise HTTPException(409, "Vehicle ownership or state changed during release")
        log(db, gang["gang_id"], account.id, "fleet_dispatch_released", int(booking["vehicle_id"]),
            data.reason or "إنهاء تصريح الحجز")
        response = {"success":True,"booking_id":data.booking_id,"status":"released","duplicate":False}
        finish_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    request_id: str | None = Field(default=None, min_length=32, max_length=64)