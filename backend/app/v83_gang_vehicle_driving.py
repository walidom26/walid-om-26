"""V83: server-authoritative delegated driving leases for owner-consented gang vehicles.

The legal owner remains unchanged. Delegated drivers receive the same short-lived
vehicle lease token used by the existing spawn/state/damage/store endpoints, but
every request is bound to an active V82 owner-confirmed booking and gang membership.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


class DriverRevokeIn(BaseModel):
    vehicle_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)


def _one(db, sql, **params):
    return db.execute(text(sql), params).mappings().first()


def find_handover_booking(db, vehicle_id: int, driver_id: int, owner_id: int, now: int, server_id: str):
    return _one(db, """SELECT b.id AS booking_id,b.gang_id,b.key_id,b.vehicle_id,b.owner_id,b.driver_id,
        b.status,b.expires_at,k.status AS key_status,k.owner_id AS key_owner
        FROM v82_gang_fleet_bookings b
        JOIN v82_gang_vehicle_keys k ON k.id=b.key_id
        JOIN v24_gang_members m ON m.gang_id=b.gang_id AND m.account_id=b.driver_id AND m.active=1
        JOIN v81_gang_fleet f ON f.gang_id=b.gang_id AND f.vehicle_id=b.vehicle_id
            AND f.withdrawn_at IS NULL AND f.status='available'
        JOIN owned_vehicles vehicle ON vehicle.id=b.vehicle_id
        JOIN accounts driver_account ON driver_account.id=b.driver_id
        JOIN accounts owner_account ON owner_account.id=b.owner_id
        JOIN v24_gangs g ON g.id=b.gang_id
        JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
        WHERE b.vehicle_id=:vehicle AND b.driver_id=:driver AND b.owner_id=:owner
            AND b.status='handover_confirmed' AND b.expires_at>:now
            AND k.status='active' AND k.grantee_id=b.driver_id AND k.owner_id=b.owner_id
            AND vehicle.server_id=:server AND driver_account.server_id=:server AND owner_account.server_id=:server
            AND gang_owner.server_id=:server
        ORDER BY b.id DESC LIMIT 1""",
        vehicle=vehicle_id, driver=driver_id, owner=owner_id, now=now, server=server_id)


def activate_shared_vehicle_lease(db, booking, row, driver_id: int, lease_token: str, now: int, server_id: str):
    current = find_handover_booking(db, int(row.id), int(driver_id), int(row.owner_account_id), now, server_id)
    if not current or int(current["booking_id"]) != int(booking["booking_id"]):
        raise HTTPException(409, "Owner-confirmed dispatch authorization changed before vehicle spawn")
    db.execute(text("""UPDATE v83_gang_driver_leases SET status='expired',ended_at=:now,
        end_reason='lease expired before new dispatch'
        WHERE vehicle_id=:vehicle AND status='active' AND expires_at<=:now"""),
        {"vehicle":row.id,"now":now})
    token_hash = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
    try:
        db.execute(text("""INSERT INTO v83_gang_driver_leases
            (booking_id,key_id,gang_id,vehicle_id,owner_id,driver_id,lease_token_hash,
             status,expires_at,started_at)
            VALUES(:booking,:key,:gang,:vehicle,:owner,:driver,:token,'active',:expires,:now)"""),
            {"booking":booking["booking_id"],"key":booking["key_id"],"gang":booking["gang_id"],
             "vehicle":row.id,"owner":row.owner_account_id,"driver":driver_id,
             "token":token_hash,"expires":now+90,"now":now})
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another delegated driver already holds this vehicle lease")
    changed = db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='active_driving',
        expires_at=:expires WHERE id=:booking AND status='handover_confirmed' AND expires_at>:now"""),
        {"expires":now+90,"now":now,"booking":current["booking_id"]})
    if changed.rowcount != 1:
        raise HTTPException(409, "Dispatch reservation changed before lease activation")


def has_delegated_vehicle_history(db, row, account_id: int, server_id: str) -> bool:
    return _one(db, """SELECT l.id FROM v83_gang_driver_leases l
        JOIN owned_vehicles vehicle ON vehicle.id=l.vehicle_id
        JOIN v24_gangs g ON g.id=l.gang_id
        JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
        JOIN accounts driver_account ON driver_account.id=l.driver_id
        WHERE l.vehicle_id=:vehicle AND l.driver_id=:driver
          AND vehicle.server_id=:server AND gang_owner.server_id=:server AND driver_account.server_id=:server LIMIT 1""",
        vehicle=row.id,driver=account_id,server=server_id) is not None


def authorize_vehicle_lease(db, row, account_id: int, lease_token: str, now: int, server_id: str):
    if row is None or str(getattr(row,"server_id","")) != str(server_id) or row.stored or not row.lease_token:
        return None
    if not hmac.compare_digest(str(row.lease_token), str(lease_token)):
        return None
    if int(row.owner_account_id) == int(account_id):
        if row.lease_until > now:
            return "owner"
        row.stored = True
        row.locked = True
        row.lease_token = None
        row.lease_until = 0
        row.last_state_at = 0
        db.commit()
        return None
    token_hash = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
    lease = _one(db, """SELECT l.*,b.status AS booking_status,b.expires_at AS booking_expires,
        b.driver_id AS booking_driver,b.owner_id AS booking_owner,b.key_id AS booking_key,
        k.status AS key_status,k.owner_id AS key_owner,k.grantee_id AS key_driver,
        f.status AS fleet_status,f.withdrawn_at,m.active AS member_active,
        v.owner_account_id AS current_owner,
        driver_account.server_id AS driver_server,owner_account.server_id AS owner_server,
        gang_owner.server_id AS gang_server
        FROM v83_gang_driver_leases l
        JOIN v82_gang_fleet_bookings b ON b.id=l.booking_id
        LEFT JOIN v82_gang_vehicle_keys k ON k.id=l.key_id
        LEFT JOIN v81_gang_fleet f ON f.gang_id=l.gang_id AND f.vehicle_id=l.vehicle_id
        LEFT JOIN v24_gang_members m ON m.gang_id=l.gang_id AND m.account_id=l.driver_id
        JOIN owned_vehicles v ON v.id=l.vehicle_id
        JOIN accounts driver_account ON driver_account.id=l.driver_id
        JOIN accounts owner_account ON owner_account.id=l.owner_id
        JOIN v24_gangs g ON g.id=l.gang_id
        JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
        WHERE l.vehicle_id=:vehicle AND l.driver_id=:driver AND l.lease_token_hash=:token
            AND l.status='active'""",
        vehicle=row.id, driver=account_id, token=token_hash)
    if not lease:
        row.stored = True
        row.locked = True
        row.lease_token = None
        row.lease_until = 0
        row.last_state_at = 0
        db.commit()
        return None
    # A driver moved to another selected server is no longer authorized to
    # drive this vehicle, but that mismatch must not destroy the live lease.
    # Keep the lease visible to its legal owner so the owner can explicitly
    # revoke it; otherwise a stale/cross-server request could revoke ownership
    # state as a side effect and prevent the owner from auditing the handover.
    server_scope_valid = (
        str(getattr(row,"server_id","")) == str(server_id)
        and str(lease["driver_server"]) == str(server_id)
        and str(lease["owner_server"]) == str(server_id)
        and str(lease["gang_server"]) == str(server_id)
    )
    if not server_scope_valid:
        return None

    valid = (
        row.lease_until > now
        and int(lease["expires_at"]) > now
        and lease["booking_status"] == "active_driving"
        and int(lease["booking_driver"]) == int(account_id)
        and int(lease["booking_owner"]) == int(row.owner_account_id)
        and int(lease["booking_key"]) == int(lease["key_id"])
        and int(lease["booking_expires"]) > now
        and lease["key_status"] == "active"
        and int(lease["key_owner"]) == int(lease["owner_id"])
        and int(lease["key_driver"]) == int(account_id)
        and lease["fleet_status"] == "available"
        and lease["withdrawn_at"] is None
        and int(lease["member_active"] or 0) == 1
        and int(lease["current_owner"]) == int(row.owner_account_id)
        and int(lease["owner_id"]) == int(row.owner_account_id)
        and str(lease["driver_server"]) == str(server_id)
        and str(lease["owner_server"]) == str(server_id)
        and str(lease["gang_server"]) == str(server_id)
    )
    if not valid:
        expired = (
            row.lease_until <= now
            or int(lease["expires_at"]) <= now
            or int(lease["booking_expires"]) <= now
        )
        close_shared_vehicle_lease(
            db, row, int(lease["booking_id"]),
            "expired" if expired else "revoked",
            "delegated driving authorization expired or no longer matches membership/server/fleet state",
            now,
        )
        db.commit()
        return None
    return "driver"



def refresh_shared_vehicle_lease(db, row, lease_token: str, now: int):
    token_hash = hashlib.sha256(lease_token.encode("utf-8")).hexdigest()
    lease = _one(db, """SELECT * FROM v83_gang_driver_leases
        WHERE vehicle_id=:vehicle AND lease_token_hash=:token
          AND status='active' AND expires_at>:now""",
        vehicle=row.id, token=token_hash, now=now)
    if not lease:
        raise HTTPException(409, "Delegated driving lease expired or was revoked")
    expires = now + 90
    changed = db.execute(text("""UPDATE v83_gang_driver_leases SET expires_at=:expires
        WHERE id=:id AND status='active' AND expires_at>:now"""),
        {"expires":expires,"id":lease["id"],"now":now})
    if changed.rowcount != 1:
        raise HTTPException(409, "Delegated driving lease changed during heartbeat")
    booking_changed = db.execute(text("""UPDATE v82_gang_fleet_bookings SET expires_at=:expires
        WHERE id=:booking AND status='active_driving' AND driver_id=:driver"""),
        {"expires":expires,"booking":lease["booking_id"],"driver":lease["driver_id"]})
    if booking_changed.rowcount != 1:
        raise HTTPException(409, "Delegated dispatch booking is no longer active")
    row.lease_until = expires


def close_shared_vehicle_lease(db, row, booking_id: int, status: str, reason: str, now: int):
    lease_changed = db.execute(text("""UPDATE v83_gang_driver_leases SET status=:status,ended_at=:now,end_reason=:reason
        WHERE booking_id=:booking AND status='active'"""),
        {"status":status,"now":now,"reason":reason[:180],"booking":booking_id})
    if lease_changed.rowcount != 1:
        raise HTTPException(409, "Delegated lease was already closed or changed concurrently")
    db.execute(text("""UPDATE v82_gang_fleet_bookings SET status=:booking_status,
        released_at=:now,release_reason=:reason WHERE id=:booking AND status='active_driving'"""),
        {"booking_status":"revoked" if status=="revoked" else ("expired" if status=="expired" else "released"),
         "now":now,"reason":reason[:180],"booking":booking_id})
    if row is not None:
        # Persist cleanup even when callers pass a lightweight row projection
        # rather than an ORM instance (active-driver expiry recovery).
        db.execute(text("""UPDATE owned_vehicles SET stored=1,locked=1,
            lease_token=NULL,lease_until=0,last_state_at=0 WHERE id=:vehicle"""),
            {"vehicle": int(row.id)})
        # Keep an ORM instance synchronized for callers that continue using it.
        row.stored = True
        row.locked = True
        row.lease_token = None
        row.lease_until = 0
        row.last_state_at = 0


def register_v83_gang_vehicle_driving(app, engine, current_account, db_dep, write_db_dep=None):
    write_db_dep = write_db_dep or db_dep
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v83_gang_driver_leases (
            id {id_column}, booking_id INTEGER NOT NULL, key_id INTEGER NOT NULL,
            gang_id INTEGER NOT NULL, vehicle_id INTEGER NOT NULL, owner_id INTEGER NOT NULL,
            driver_id INTEGER NOT NULL, lease_token_hash VARCHAR(64) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'active', expires_at INTEGER NOT NULL,
            started_at INTEGER NOT NULL, ended_at INTEGER,
            end_reason VARCHAR(180) NOT NULL DEFAULT '')"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v83_active_vehicle_driver
            ON v83_gang_driver_leases(vehicle_id) WHERE status='active'"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v83_driver_account
            ON v83_gang_driver_leases(driver_id,status,expires_at)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v83_gang_member_revocation
            ON v83_gang_driver_leases(gang_id,driver_id,status,id)"""))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v83_driver_revoke_requests (
            actor_id INTEGER NOT NULL, request_id VARCHAR(64) NOT NULL,
            payload_hash VARCHAR(64) NOT NULL, response_json TEXT,
            created_at INTEGER NOT NULL, PRIMARY KEY(actor_id,request_id))"""))

    def begin_revoke_request(db, actor_id, request_id, payload):
        key = (request_id or "").strip().lower()
        if not key:
            return None
        if len(key) not in (32,64) or any(ch not in "0123456789abcdef" for ch in key):
            raise HTTPException(422, "Invalid revoke request_id")
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        inserted = db.execute(text("""INSERT INTO v83_driver_revoke_requests
            (actor_id,request_id,payload_hash,created_at)
            VALUES(:actor,:request,:digest,:now)
            ON CONFLICT(actor_id,request_id) DO NOTHING RETURNING request_id"""),
            {"actor":actor_id,"request":key,"digest":digest,"now":int(time.time())}).first()
        if inserted:
            return key
        previous = _one(db, """SELECT payload_hash,response_json FROM v83_driver_revoke_requests
            WHERE actor_id=:actor AND request_id=:request""",actor=actor_id,request=key)
        if not previous or previous["payload_hash"] != digest:
            raise HTTPException(409, "Revoke request_id was already used for different data")
        if not previous["response_json"]:
            raise HTTPException(409, "Revoke request is still processing; refresh and retry")
        response = json.loads(previous["response_json"])
        response["duplicate"] = True
        return response

    def finish_revoke_request(db, actor_id, request_id, response):
        if request_id:
            db.execute(text("""UPDATE v83_driver_revoke_requests SET response_json=:response
                WHERE actor_id=:actor AND request_id=:request"""),
                {"response":json.dumps(response,ensure_ascii=False,separators=(",",":")),
                 "actor":actor_id,"request":request_id})

    @app.post("/v83/gangs/fleet/driver/revoke")
    def v83_revoke_driver(data: DriverRevokeIn, account=Depends(current_account), db=Depends(write_db_dep)):
        request = begin_revoke_request(db, account.id, data.request_id,
            {"vehicle_id":data.vehicle_id,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        now = int(time.time())
        lock_suffix = " FOR UPDATE OF v,f" if db.get_bind().dialect.name == "postgresql" else ""
        row = db.execute(text("""SELECT v.*,f.gang_id FROM owned_vehicles v
            JOIN v81_gang_fleet f ON f.vehicle_id=v.id
            JOIN accounts owner_account ON owner_account.id=v.owner_account_id
            JOIN v24_gangs g ON g.id=f.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE v.id=:vehicle AND v.server_id=:server AND owner_account.server_id=:server
              AND gang_owner.server_id=:server""" + lock_suffix),
            {"vehicle":data.vehicle_id,"server":account.server_id}).mappings().first()
        if not row:
            raise HTTPException(404, "Active contributed gang vehicle not found")
        if int(row["owner_account_id"]) != int(account.id):
            raise HTTPException(403, "Only the legal vehicle owner can revoke the delegated driver")
        lease_lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        lease = _one(db, """SELECT * FROM v83_gang_driver_leases
            WHERE vehicle_id=:vehicle AND status='active' ORDER BY id DESC LIMIT 1""" + lease_lock_suffix,
            vehicle=data.vehicle_id)
        if not lease:
            raise HTTPException(404, "No active delegated driver lease")
        from types import SimpleNamespace
        vehicle = SimpleNamespace(id=data.vehicle_id, stored=bool(row["stored"]),
            locked=bool(row["locked"]), lease_token=row["lease_token"],
            lease_until=row["lease_until"], last_state_at=row["last_state_at"])
        close_shared_vehicle_lease(db, vehicle, int(lease["booking_id"]), "revoked",
            data.reason, now)
        vehicle_changed = db.execute(text("""UPDATE owned_vehicles SET stored=1,locked=1,lease_token=NULL,
            lease_until=0,last_state_at=0 WHERE id=:vehicle AND owner_account_id=:owner"""),
            {"vehicle":data.vehicle_id,"owner":account.id})
        if vehicle_changed.rowcount != 1:
            raise HTTPException(409, "Vehicle ownership or lease state changed during driver revocation")
        db.execute(text("""INSERT INTO v81_asset_movements
            (gang_id,actor_id,target_id,action,item_key,quantity,source,destination,reason,created_at)
            VALUES(:gang,:actor,:target,'fleet_driver_revoked',:item,1,'fleet','garage',:reason,:now)"""),
            {"gang":lease["gang_id"],"actor":account.id,"target":lease["driver_id"],
             "item":"vehicle:"+str(data.vehicle_id),"reason":data.reason,"now":now})
        response = {"success":True,"vehicle_id":data.vehicle_id,"driver_id":lease["driver_id"],
            "status":"revoked","vehicle_stored":True,"duplicate":False}
        finish_revoke_request(db, account.id, request, response)
        db.commit()
        return response

    @app.get("/v83/gangs/fleet/driver/active")
    def v83_active_driver(vehicle_id: int, account=Depends(current_account), db=Depends(write_db_dep)):
        lock_suffix = " FOR UPDATE OF l,v" if db.get_bind().dialect.name == "postgresql" else ""
        row = _one(db, """SELECT l.vehicle_id,l.driver_id,l.owner_id,l.started_at,l.expires_at,
            l.booking_id,l.status,b.status AS booking_status,
            v.stored,v.locked,v.lease_token,v.lease_until,v.last_state_at
            FROM v83_gang_driver_leases l
            JOIN v82_gang_fleet_bookings b ON b.id=l.booking_id
            JOIN owned_vehicles v ON v.id=l.vehicle_id
            LEFT JOIN v24_gang_members m ON m.gang_id=l.gang_id AND m.account_id=l.driver_id
            JOIN accounts owner_account ON owner_account.id=l.owner_id
            JOIN accounts driver_account ON driver_account.id=l.driver_id
            JOIN v24_gangs g ON g.id=l.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE l.vehicle_id=:vehicle AND l.status='active'
                AND (l.owner_id=:actor OR l.driver_id=:actor)
                AND v.server_id=:server AND owner_account.server_id=:server AND gang_owner.server_id=:server
                AND (l.owner_id=:actor OR (l.driver_id=:actor AND m.active=1
                    AND driver_account.server_id=:server))""" + lock_suffix,
            vehicle=vehicle_id,actor=account.id,server=account.server_id)
        if not row:
            raise HTTPException(404, "No active delegated driver lease")
        now = int(time.time())
        if int(row["expires_at"]) <= now or int(row["lease_until"]) <= now:
            from types import SimpleNamespace
            vehicle = SimpleNamespace(id=vehicle_id,stored=bool(row["stored"]),
                locked=bool(row["locked"]),lease_token=row["lease_token"],
                lease_until=row["lease_until"],last_state_at=row["last_state_at"])
            close_shared_vehicle_lease(db,vehicle,int(row["booking_id"]),"expired",
                "delegated driving lease expired during active-status check",now)
            db.commit()
            raise HTTPException(409, "Delegated driving lease expired; vehicle secured automatically")
        return {key:value for key,value in dict(row).items()
            if key not in ("stored","locked","lease_token","lease_until","last_state_at","booking_id")}
