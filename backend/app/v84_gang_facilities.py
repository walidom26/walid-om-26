
"""V84: owner-consented gang facilities, rank-controlled doors and access audit.

A facility is a designation over an existing legally owned property. It does not
transfer property title or bypass the existing property-sale/ownership system.
"""
from __future__ import annotations

import time

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text


class FacilityRegisterIn(BaseModel):
    property_id: int = Field(gt=0)


class FacilityActionIn(BaseModel):
    property_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)


class FacilityAccessIn(BaseModel):
    property_id: int = Field(gt=0)
    door_key: str = Field(min_length=2, max_length=48)
    action: str = Field(default="enter", pattern="^(enter|exit|interact)$")


class FacilityDoorIn(BaseModel):
    property_id: int = Field(gt=0)
    door_key: str = Field(min_length=2, max_length=48)
    locked: bool
    reason: str = Field(min_length=8, max_length=180)


def register_v84_property_gang_facilities(app, engine, current_account, db_dep):
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v84_property_gang_facilities (
            id {id_column}, gang_id INTEGER NOT NULL, property_id INTEGER NOT NULL UNIQUE,
            owner_id INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'pending',
            requested_at INTEGER NOT NULL, approved_by INTEGER, approved_at INTEGER,
            retired_by INTEGER, retired_at INTEGER, retire_reason VARCHAR(180) NOT NULL DEFAULT '')"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v84_facility_access_log (
            id {id_column}, facility_id INTEGER NOT NULL, gang_id INTEGER NOT NULL,
            property_id INTEGER NOT NULL, account_id INTEGER NOT NULL,
            action VARCHAR(16) NOT NULL, door_key VARCHAR(48) NOT NULL,
            allowed INTEGER NOT NULL, reason VARCHAR(180) NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL)"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v84_facility_gang_status ON v84_property_gang_facilities(gang_id,status,property_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v84_facility_log_property_time ON v84_facility_access_log(property_id,created_at,id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v84_facility_log_actor_time ON v84_facility_access_log(account_id,created_at,id)"))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def member(db, gang_id, account_id, server_id, lock=False):
        suffix = " FOR UPDATE OF m,a" if lock and db.get_bind().dialect.name == "postgresql" else ""
        row = one(db, """SELECT m.rank FROM v24_gang_members m
            JOIN accounts a ON a.id=m.account_id
            WHERE m.gang_id=:gang AND m.account_id=:actor AND m.active=1
              AND a.server_id=:server""" + suffix,
            gang=gang_id, actor=account_id, server=server_id)
        if not row:
            return None
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE gang_id=:gang AND account_id=:actor""",
            gang=gang_id, actor=account_id)
        rank = str(assigned["rank_key"] if assigned else row["rank"])
        aliases = {"officer": "captain", "member": "recruit"}
        rank = aliases.get(rank, rank)
        if rank not in ("leader", "deputy", "captain", "coordinator", "warrior", "recruit"):
            rank = "recruit"
        return rank

    def gang_context(db, account_id, server_id):
        row = one(db, """SELECT m.gang_id FROM v24_gang_members m
            JOIN accounts actor_account ON actor_account.id=m.account_id
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:actor AND m.active=1
              AND actor_account.server_id=:server AND gang_owner.server_id=:server""",
            actor=account_id, server=server_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        return int(row["gang_id"])

    def facility(db, property_id, lock=False):
        suffix = " FOR UPDATE" if lock and db.get_bind().dialect.name == "postgresql" else ""
        return one(db, "SELECT * FROM v84_property_gang_facilities WHERE property_id=:property" + suffix,
                   property=property_id)

    def log(db, row, account_id, action, door_key, allowed, reason=""):
        db.execute(text("""INSERT INTO v84_facility_access_log
            (facility_id,gang_id,property_id,account_id,action,door_key,allowed,reason,created_at)
            VALUES(:facility,:gang,:property,:actor,:action,:door,:allowed,:reason,:now)"""),
            {"facility": row["id"], "gang": row["gang_id"], "property": row["property_id"],
             "actor": account_id, "action": action, "door": door_key,
             "allowed": 1 if allowed else 0, "reason": reason[:180], "now": int(time.time())})

    def owner_still_valid(db, row, server_id):
        suffix = " FOR UPDATE OF p,a" if db.get_bind().dialect.name == "postgresql" else ""
        prop = one(db, """SELECT p.owner_account_id FROM owned_properties p
            JOIN accounts a ON a.id=p.owner_account_id
            WHERE p.id=:id AND a.server_id=:server""" + suffix,
            id=row["property_id"], server=server_id)
        return bool(prop and int(prop["owner_account_id"]) == int(row["owner_id"])
                    and member(db, row["gang_id"], row["owner_id"], server_id, lock=True))

    @app.get("/v84/gangs/property-facilities")
    def v84_list_facilities(account=Depends(current_account), db=Depends(db_dep)):
        gang_id = gang_context(db, account.id, account.server_id)
        rows = db.execute(text("""SELECT f.id,f.property_id,f.owner_id,f.status,f.requested_at,
            f.approved_by,f.approved_at,p.property_key,p.display_name
            FROM v84_property_gang_facilities f JOIN owned_properties p ON p.id=f.property_id
            WHERE f.gang_id=:gang ORDER BY f.status,f.property_id"""),
            {"gang": gang_id}).mappings().all()
        result = []
        for raw in rows:
            item = dict(raw)
            if item["status"] == "active":
                current = facility(db, item["property_id"])
                if current and not owner_still_valid(db, current, account.server_id):
                    db.execute(text("""UPDATE v84_property_gang_facilities SET status='suspended'
                        WHERE id=:id AND status='active'"""), {"id": item["id"]})
                    item["status"] = "suspended"
            result.append(item)
        db.commit()
        return {"version": "V84", "gang_id": gang_id, "facilities": result}

    @app.post("/v84/gangs/property-facilities/register")
    def v84_register_facility(data: FacilityRegisterIn, account=Depends(current_account), db=Depends(db_dep)):
        gang_id = gang_context(db, account.id, account.server_id)
        prop = one(db, """SELECT p.id,p.owner_account_id FROM owned_properties p
            JOIN accounts owner_account ON owner_account.id=p.owner_account_id
            WHERE p.id=:id AND owner_account.server_id=:server""",
            id=data.property_id, server=account.server_id)
        if not prop or int(prop["owner_account_id"]) != int(account.id):
            raise HTTPException(404, "Property must be legally owned by the requesting account")
        existing = facility(db, data.property_id, lock=True)
        if existing:
            if existing["status"] == "retired":
                db.execute(text("""UPDATE v84_property_gang_facilities SET gang_id=:gang,owner_id=:owner,
                    status='pending',requested_at=:now,approved_by=NULL,approved_at=NULL,
                    retired_by=NULL,retired_at=NULL,retire_reason='' WHERE id=:id"""),
                    {"gang": gang_id, "owner": account.id, "now": int(time.time()), "id": existing["id"]})
                db.commit()
                return {"success": True, "facility_id": int(existing["id"]), "status": "pending"}
            raise HTTPException(409, "Property already has a gang facility record")
        created = db.execute(text("""INSERT INTO v84_property_gang_facilities
            (gang_id,property_id,owner_id,status,requested_at)
            VALUES(:gang,:property,:owner,'pending',:now) RETURNING id"""),
            {"gang": gang_id, "property": data.property_id, "owner": account.id,
             "now": int(time.time())}).scalar_one()
        db.commit()
        return {"success": True, "facility_id": int(created), "status": "pending",
                "notice": "Property title remains with its legal owner; gang designation awaits leadership approval."}

    @app.post("/v84/gangs/property-facilities/approve")
    def v84_approve_facility(data: FacilityActionIn, account=Depends(current_account), db=Depends(db_dep)):
        gang_id = gang_context(db, account.id, account.server_id)
        actor_rank = member(db, gang_id, account.id, account.server_id, lock=True)
        if actor_rank not in ("leader", "deputy"):
            raise HTTPException(403, "Only gang leader or deputy may approve a facility")
        row = facility(db, data.property_id, lock=True)
        if not row or int(row["gang_id"]) != gang_id or row["status"] != "pending":
            raise HTTPException(404, "Pending facility request not found")
        if not owner_still_valid(db, row, account.server_id):
            db.execute(text("UPDATE v84_property_gang_facilities SET status='suspended' WHERE id=:id"),
                       {"id": row["id"]})
            db.commit()
            raise HTTPException(409, "Property owner must remain an active member of this gang")
        db.execute(text("""UPDATE v84_property_gang_facilities SET status='active',approved_by=:actor,
            approved_at=:now WHERE id=:id AND status='pending'"""),
            {"actor": account.id, "now": int(time.time()), "id": row["id"]})
        db.commit()
        return {"success": True, "property_id": data.property_id, "status": "active"}

    @app.post("/v84/gangs/property-facilities/retire")
    def v84_retire_facility(data: FacilityActionIn, account=Depends(current_account), db=Depends(db_dep)):
        gang_id = gang_context(db, account.id, account.server_id)
        row = facility(db, data.property_id, lock=True)
        if not row or int(row["gang_id"]) != gang_id or row["status"] not in ("pending", "active", "suspended"):
            raise HTTPException(404, "Gang facility not found")
        actor_rank = member(db, gang_id, account.id, account.server_id, lock=True)
        if int(row["owner_id"]) != int(account.id) and actor_rank not in ("leader", "deputy"):
            raise HTTPException(403, "Facility owner or gang leadership required")
        db.execute(text("""UPDATE v84_property_gang_facilities SET status='retired',retired_by=:actor,
            retired_at=:now,retire_reason=:reason WHERE id=:id"""),
            {"actor": account.id, "now": int(time.time()), "reason": data.reason.strip(), "id": row["id"]})
        log(db, row, account.id, "retire", "", True, data.reason)
        db.commit()
        return {"success": True, "property_id": data.property_id, "status": "retired"}

    @app.post("/v84/gangs/property-facilities/access")
    def v84_facility_access(data: FacilityAccessIn, account=Depends(current_account), db=Depends(db_dep)):
        row = facility(db, data.property_id, lock=True)
        if not row:
            raise HTTPException(404, "Gang facility not found")
        reason = ""
        facility_server = one(db, """SELECT owner_account.server_id AS server_id
            FROM v24_gangs g JOIN accounts owner_account ON owner_account.id=g.owner_account_id
            WHERE g.id=:gang""", gang=row["gang_id"])
        # Cross-server requests are denied without suspending a healthy facility.
        # Only the facility's own server may evaluate its owner's membership.
        if not facility_server or str(facility_server["server_id"]) != str(account.server_id):
            allowed = False
            reason = "Facility belongs to another server"
            log(db, row, account.id, data.action, data.door_key, allowed, reason)
            db.commit()
            return {"allowed": False, "property_id": data.property_id,
                    "door_key": data.door_key, "reason": reason, "logged": True}
        if data.action == "exit":
            # Exiting remains possible after membership revocation or lockdown,
            # but an arbitrary caller must not use the exit action as an entry bypass.
            previous = one(db, """SELECT action FROM v84_facility_access_log
                WHERE property_id=:property AND account_id=:actor AND door_key=:door
                    AND allowed=1 AND action IN ('enter','exit')
                ORDER BY created_at DESC,id DESC LIMIT 1""",
                property=data.property_id, actor=account.id, door=data.door_key)
            # A denied re-entry attempt must not overwrite an earlier successful
            # entry: only the latest successful enter/exit transition determines
            # whether this account still has a door session to close.
            allowed = bool(previous and previous["action"] == "enter")
            reason = "Safe exit" if allowed else "No active recorded entry for this door"
        elif row["status"] != "active":
            allowed = False
            reason = "Facility is not active"
        elif not owner_still_valid(db, row, account.server_id):
            db.execute(text("""UPDATE v84_property_gang_facilities SET status='suspended'
                WHERE id=:id AND status='active'"""), {"id": row["id"]})
            allowed = False
            reason = "Facility owner is no longer an active gang member or legal owner"
        else:
            rank = member(db, row["gang_id"], account.id, account.server_id, lock=True)
            if rank is None:
                allowed = False
                reason = "Active gang membership required"
            else:
                door = one(db, """SELECT locked FROM v22_property_doors
                    WHERE property_id=:property AND door_key=:door""",
                    property=data.property_id, door=data.door_key)
                if door and bool(door["locked"]):
                    allowed = False
                    reason = "Door is locked"
                else:
                    allowed = True
                    reason = "Active gang member"
        log(db, row, account.id, data.action, data.door_key, allowed, reason)
        db.commit()
        return {"allowed": bool(allowed), "property_id": data.property_id,
                "door_key": data.door_key, "reason": reason, "logged": True}

    @app.post("/v84/gangs/property-facilities/door")
    def v84_facility_door(data: FacilityDoorIn, account=Depends(current_account), db=Depends(db_dep)):
        gang_id = gang_context(db, account.id, account.server_id)
        row = facility(db, data.property_id, lock=True)
        if not row or int(row["gang_id"]) != gang_id or row["status"] != "active":
            raise HTTPException(404, "Active gang facility not found")
        rank = member(db, gang_id, account.id, account.server_id)
        if rank not in ("leader", "deputy", "captain"):
            raise HTTPException(403, "Facility door management requires captain rank or higher")
        if not owner_still_valid(db, row, account.server_id):
            db.execute(text("UPDATE v84_property_gang_facilities SET status='suspended' WHERE id=:id"),
                       {"id": row["id"]})
            db.commit()
            raise HTTPException(409, "Facility owner is no longer an active gang member")
        db.execute(text("""INSERT INTO v22_property_doors(property_id,door_key,locked)
            VALUES(:property,:door,:locked)
            ON CONFLICT(property_id,door_key) DO UPDATE SET locked=excluded.locked"""),
            {"property": data.property_id, "door": data.door_key, "locked": data.locked})
        log(db, row, account.id, "lock" if data.locked else "unlock",
            data.door_key, True, data.reason)
        db.commit()
        return {"success": True, "property_id": data.property_id,
                "door_key": data.door_key, "locked": data.locked}

    @app.get("/v84/gangs/property-facilities/logs")
    def v84_facility_logs(property_id: int = Query(gt=0), account=Depends(current_account), db=Depends(db_dep)):
        gang_id = gang_context(db, account.id, account.server_id)
        rank = member(db, gang_id, account.id, account.server_id)
        if rank not in ("leader", "deputy", "captain"):
            raise HTTPException(403, "Facility audit access requires captain rank or higher")
        row = facility(db, property_id)
        if not row or int(row["gang_id"]) != gang_id:
            raise HTTPException(404, "Gang facility not found")
        logs = db.execute(text("""SELECT id,account_id,action,door_key,allowed,reason,created_at
            FROM v84_facility_access_log WHERE property_id=:property
            ORDER BY created_at DESC,id DESC LIMIT 100"""),
            {"property": property_id}).mappings().all()
        return {"property_id": property_id, "events": [dict(item) for item in logs]}