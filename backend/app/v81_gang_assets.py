"""V81: gang asset custody, location-aware storage and contributed fleet registry.

Stock purchases debit the existing V73 gang economy atomically. Item custody and
location movements are server-authoritative and append-only audited. Fleet entries
are consent-based contributions: legal vehicle ownership remains with the contributor.
"""
from __future__ import annotations

import hashlib
import json
import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.v73_gang_headquarters import STORE


LOCATIONS = ("vault", "armory", "garage", "field_depot")
LEADERSHIP_RANKS = ("leader", "deputy")
FLEET_MANAGEMENT_RANKS = ("leader", "deputy", "captain")


class PurchaseIn(BaseModel):
    item_key: str = Field(min_length=2, max_length=40)
    quantity: int = Field(default=1, ge=1, le=10)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)


class TransferIn(BaseModel):
    item_key: str = Field(min_length=2, max_length=40)
    quantity: int = Field(ge=1, le=500)
    source: str = Field(pattern="^(vault|armory|garage|field_depot)$")
    destination: str = Field(pattern="^(vault|armory|garage|field_depot)$")
    reason: str = Field(min_length=8, max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class IssueIn(BaseModel):
    item_key: str = Field(min_length=2, max_length=40)
    quantity: int = Field(ge=1, le=100)
    account_id: int = Field(gt=0)
    location: str = Field(pattern="^(vault|armory|garage|field_depot)$")
    reason: str = Field(min_length=8, max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class ReturnIn(BaseModel):
    item_key: str = Field(min_length=2, max_length=40)
    quantity: int = Field(ge=1, le=100)
    reason: str = Field(min_length=8, max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class ReclaimIn(BaseModel):
    account_id: int = Field(gt=0)
    item_key: str = Field(min_length=2, max_length=40)
    quantity: int = Field(ge=1, le=100)
    reason: str = Field(min_length=8, max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class FleetRegisterIn(BaseModel):
    vehicle_id: int = Field(gt=0)
    note: str = Field(default="", max_length=180)

    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class FleetStatusIn(BaseModel):
    vehicle_id: int = Field(gt=0)
    status: str = Field(pattern="^(available|maintenance)$")
    reason: str = Field(min_length=8, max_length=180)

    request_id: str | None = Field(default=None, min_length=32, max_length=64)

class FleetWithdrawIn(BaseModel):
    vehicle_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)


def register_v81_gang_assets(app, engine, current_account, db_dep, write_db_dep=None):
    write_db_dep = write_db_dep or db_dep
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v81_storage_balances (
            id {id_column}, gang_id INTEGER NOT NULL, item_key VARCHAR(40) NOT NULL,
            location VARCHAR(24) NOT NULL, quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity>=0),
            updated_at INTEGER NOT NULL, UNIQUE(gang_id,item_key,location))"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v81_storage_custody (
            id {id_column}, gang_id INTEGER NOT NULL, account_id INTEGER NOT NULL,
            item_key VARCHAR(40) NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0),
            issued_by INTEGER NOT NULL, issued_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
            UNIQUE(gang_id,account_id,item_key))"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v81_asset_movements (
            id {id_column}, gang_id INTEGER NOT NULL, actor_id INTEGER NOT NULL,
            target_id INTEGER, action VARCHAR(32) NOT NULL, item_key VARCHAR(40) NOT NULL,
            quantity INTEGER NOT NULL, source VARCHAR(24) NOT NULL DEFAULT '',
            destination VARCHAR(24) NOT NULL DEFAULT '', reason VARCHAR(180) NOT NULL,
            created_at INTEGER NOT NULL)"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v81_gang_fleet (
            id {id_column}, gang_id INTEGER NOT NULL, vehicle_id INTEGER NOT NULL UNIQUE,
            contributor_id INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'available',
            note VARCHAR(180) NOT NULL DEFAULT '', registered_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL, withdrawn_at INTEGER)"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v81_purchase_requests (
            id {id_column}, gang_id INTEGER NOT NULL, actor_id INTEGER NOT NULL,
            request_id VARCHAR(64) NOT NULL, item_key VARCHAR(40) NOT NULL,
            quantity INTEGER NOT NULL, response_json TEXT, created_at INTEGER NOT NULL,
            UNIQUE(gang_id,actor_id,request_id))"""))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v81_asset_requests (
            gang_id INTEGER NOT NULL, actor_id INTEGER NOT NULL, request_id VARCHAR(64) NOT NULL,
            action VARCHAR(32) NOT NULL, payload_hash VARCHAR(64) NOT NULL,
            response_json TEXT, created_at INTEGER NOT NULL,
            PRIMARY KEY(gang_id,actor_id,request_id))"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v81_storage_gang_location ON v81_storage_balances(gang_id,location,item_key)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v81_movements_gang_time ON v81_asset_movements(gang_id,created_at,id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v81_fleet_gang_status ON v81_gang_fleet(gang_id,status,vehicle_id)"))
        now = int(time.time())
        # Import any pre-existing V73 store stock once into the central vault.
        conn.execute(text("""INSERT INTO v81_storage_balances(gang_id,item_key,location,quantity,updated_at)
            SELECT i.gang_id,i.item_key,'vault',i.quantity,:now FROM v73_gang_inventory i
            WHERE NOT EXISTS (SELECT 1 FROM v81_storage_balances b
                WHERE b.gang_id=i.gang_id AND b.item_key=i.item_key AND b.location='vault')"""),
            {"now": now})

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def begin_asset_request(db, gang_id, actor_id, request_id, action, payload):
        key = (request_id or "").strip().lower()
        if not key:
            return None
        if len(key) not in (32, 64) or any(ch not in "0123456789abcdef" for ch in key):
            raise HTTPException(422, "Invalid asset request_id")
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        inserted = db.execute(text("""INSERT INTO v81_asset_requests
            (gang_id,actor_id,request_id,action,payload_hash,created_at)
            VALUES(:gang,:actor,:request,:action,:digest,:now)
            ON CONFLICT(gang_id,actor_id,request_id) DO NOTHING RETURNING request_id"""),
            {"gang": gang_id, "actor": actor_id, "request": key, "action": action,
             "digest": digest, "now": int(time.time())}).first()
        if inserted:
            return key
        previous = one(db, """SELECT action,payload_hash,response_json FROM v81_asset_requests
            WHERE gang_id=:gang AND actor_id=:actor AND request_id=:request""",
            gang=gang_id, actor=actor_id, request=key)
        if not previous or previous["action"] != action or previous["payload_hash"] != digest:
            raise HTTPException(409, "Asset request_id was already used for a different operation")
        if not previous["response_json"]:
            raise HTTPException(409, "Asset request is still processing; refresh and retry")
        response = json.loads(previous["response_json"])
        response["duplicate"] = True
        return response

    def finish_asset_request(db, gang_id, actor_id, request_id, response):
        if request_id:
            db.execute(text("""UPDATE v81_asset_requests SET response_json=:response
                WHERE gang_id=:gang AND actor_id=:actor AND request_id=:request"""),
                {"response": json.dumps(response, ensure_ascii=False, separators=(",", ":")),
                 "gang": gang_id, "actor": actor_id, "request": request_id})

    def gang_for(db, account_id, server_id, lock=False, allow_inactive=False):
        # Lock authority and membership for the full asset transaction so a
        # concurrent leave, removal or leadership transfer cannot race it.
        # Inactive membership is permitted only for the dedicated legal-vehicle
        # reclaim path; that endpoint separately verifies contributor and title.
        lock_clause = " FOR UPDATE OF m,g" if lock and db.get_bind().dialect.name == "postgresql" else ""
        membership_clause = "" if allow_inactive else " AND m.active=1"
        row = one(db, f"""SELECT g.id AS gang_id,g.name,m.rank FROM v24_gang_members m
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts actor_account ON actor_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:actor{membership_clause}
              AND actor_account.server_id=:server AND gang_owner.server_id=:server{lock_clause}""", actor=account_id, server=server_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:actor AND gang_id=:gang""",
            actor=account_id, gang=row["gang_id"])
        rank = str(assigned["rank_key"] if assigned else {
            "officer": "captain", "member": "recruit"}.get(row["rank"], row["rank"]))
        return {"gang_id": int(row["gang_id"]), "name": row["name"], "rank": rank}

    def require_rank(gang, ranks):
        if gang["rank"] not in ranks:
            raise HTTPException(403, "Your gang rank cannot perform this asset operation")

    def active_target(db, gang_id, account_id, server_id):
        row = one(db, """SELECT m.account_id FROM v24_gang_members m
            JOIN accounts target_account ON target_account.id=m.account_id
            JOIN v24_gangs target_gang ON target_gang.id=m.gang_id
            JOIN accounts gang_owner ON gang_owner.id=target_gang.owner_account_id
            WHERE m.gang_id=:gang AND m.account_id=:target AND m.active=1
              AND target_account.server_id=:server AND gang_owner.server_id=:server""",
            gang=gang_id, target=account_id, server=server_id)
        if not row:
            raise HTTPException(404, "Active gang member not found")
        return int(row["account_id"])

    def known_custody_target(db, gang_id, account_id, server_id):
        # Reclaim must also work after a member is removed from the gang.
        # Their outstanding custody remains gang property and must not become
        # permanently stranded; retain strict gang/server identity checks.
        row = one(db, """SELECT m.account_id FROM v24_gang_members m
            JOIN accounts target_account ON target_account.id=m.account_id
            JOIN v24_gangs target_gang ON target_gang.id=m.gang_id
            JOIN accounts gang_owner ON gang_owner.id=target_gang.owner_account_id
            WHERE m.gang_id=:gang AND m.account_id=:target
              AND target_account.server_id=:server AND gang_owner.server_id=:server""",
            gang=gang_id, target=account_id, server=server_id)
        if not row:
            raise HTTPException(404, "Custody holder not found in this gang and server")
        return int(row["account_id"])

    def log(db, gang_id, actor_id, action, item_key, quantity, reason,
            target_id=None, source="", destination=""):
        db.execute(text("""INSERT INTO v81_asset_movements
            (gang_id,actor_id,target_id,action,item_key,quantity,source,destination,reason,created_at)
            VALUES(:gang,:actor,:target,:action,:item,:qty,:source,:destination,:reason,:now)"""),
            {"gang": gang_id, "actor": actor_id, "target": target_id, "action": action,
             "item": item_key, "qty": quantity, "source": source, "destination": destination,
             "reason": reason.strip()[:180], "now": int(time.time())})

    def sync_legacy_inventory(db, gang_id, item_key):
        total = one(db, """SELECT COALESCE(SUM(quantity),0) AS quantity
            FROM v81_storage_balances WHERE gang_id=:gang AND item_key=:item""",
            gang=gang_id, item=item_key)["quantity"]
        db.execute(text("""INSERT INTO v73_gang_inventory(gang_id,item_key,quantity)
            VALUES(:gang,:item,:qty) ON CONFLICT(gang_id,item_key) DO UPDATE SET quantity=:qty"""),
            {"gang": gang_id, "item": item_key, "qty": int(total)})

    def change_stock(db, gang_id, item_key, location, delta):
        if delta < 0:
            changed = db.execute(text("""UPDATE v81_storage_balances SET quantity=quantity+:delta,updated_at=:now
                WHERE gang_id=:gang AND item_key=:item AND location=:location AND quantity>=:need"""),
                {"delta": delta, "need": -delta, "gang": gang_id, "item": item_key,
                 "location": location, "now": int(time.time())})
            if changed.rowcount != 1:
                raise HTTPException(409, "Insufficient stock in the selected storage location")
        else:
            db.execute(text("""INSERT INTO v81_storage_balances
                (gang_id,item_key,location,quantity,updated_at)
                VALUES(:gang,:item,:location,:qty,:now)
                ON CONFLICT(gang_id,item_key,location) DO UPDATE SET
                quantity=quantity+:qty,updated_at=:now"""),
                {"gang": gang_id, "item": item_key, "location": location,
                 "qty": delta, "now": int(time.time())})

    @app.get("/v81/gangs/assets")
    def v81_assets(account=Depends(current_account), db=Depends(db_dep)):
        gang = gang_for(db, account.id, account.server_id)
        stock = db.execute(text("""SELECT item_key,location,quantity FROM v81_storage_balances
            WHERE gang_id=:gang AND quantity>0 ORDER BY item_key,location"""),
            {"gang": gang["gang_id"]}).mappings().all()
        fleet = db.execute(text("""SELECT f.vehicle_id,f.contributor_id,f.status,f.note,
            v.model_id,v.display_name,v.plate,v.health,v.fuel,v.stored,
            CASE WHEN v.stored THEN f.status ELSE 'in_use_by_owner' END AS display_status
            FROM v81_gang_fleet f JOIN owned_vehicles v ON v.id=f.vehicle_id
            JOIN accounts vehicle_owner ON vehicle_owner.id=v.owner_account_id
                AND vehicle_owner.server_id=:server
            WHERE f.gang_id=:gang AND f.withdrawn_at IS NULL
            ORDER BY f.status,f.vehicle_id"""), {"gang": gang["gang_id"], "server": account.server_id}).mappings().all()
        custody = db.execute(text("""SELECT c.account_id,c.item_key,c.quantity,c.issued_by,c.issued_at,c.updated_at
            FROM v81_storage_custody c
            JOIN accounts custody_account ON custody_account.id=c.account_id
                AND custody_account.server_id=:server
            WHERE c.gang_id=:gang AND c.quantity>0
            ORDER BY c.account_id,c.item_key"""), {"gang": gang["gang_id"], "server": account.server_id}).mappings().all()
        economy = one(db, "SELECT cash,diamonds,influence FROM v73_gang_economy WHERE gang_id=:gang",
                      gang=gang["gang_id"])
        return {"version": "V81", "gang_id": gang["gang_id"], "rank": gang["rank"],
            "treasury": dict(economy) if economy else {"cash": 0, "diamonds": 0, "influence": 0},
            "storage": [dict(x) for x in stock], "custody": [dict(x) for x in custody],
            "fleet": [dict(x) for x in fleet],
            "locations": list(LOCATIONS), "catalog": {k: {"name": v["name"], "cash": v["cash"],
                "diamonds": v["diamonds"], "influence": v["influence"]} for k,v in STORE.items()}}

    @app.post("/v81/gangs/store/purchase")
    def v81_purchase(data: PurchaseIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        require_rank(gang, LEADERSHIP_RANKS)
        item = STORE.get(data.item_key)
        if not item:
            raise HTTPException(404, "Unknown gang store item")
        request_id = (data.request_id or "").strip().lower()
        if request_id and (len(request_id) not in (32, 64) or
                any(ch not in "0123456789abcdef" for ch in request_id)):
            raise HTTPException(422, "Invalid purchase request_id")
        if request_id:
            reserved = db.execute(text("""INSERT INTO v81_purchase_requests
                (gang_id,actor_id,request_id,item_key,quantity,created_at)
                VALUES(:gang,:actor,:request,:item,:qty,:now)
                ON CONFLICT(gang_id,actor_id,request_id) DO NOTHING RETURNING id"""),
                {"gang": gang["gang_id"], "actor": account.id, "request": request_id,
                 "item": data.item_key, "qty": data.quantity, "now": int(time.time())}).first()
            if not reserved:
                previous = one(db, """SELECT item_key,quantity,response_json FROM v81_purchase_requests
                    WHERE gang_id=:gang AND actor_id=:actor AND request_id=:request""",
                    gang=gang["gang_id"], actor=account.id, request=request_id)
                if not previous or previous["item_key"] != data.item_key or int(previous["quantity"]) != data.quantity:
                    raise HTTPException(409, "Purchase request_id was already used for a different purchase")
                if not previous["response_json"]:
                    raise HTTPException(409, "Purchase request is still processing; refresh the store")
                import json
                response = json.loads(previous["response_json"])
                response["duplicate"] = True
                return response
        db.execute(text("""INSERT INTO v73_gang_economy
            (gang_id,cash,diamonds,influence,updated_at)
            VALUES(:gang,0,0,0,:now) ON CONFLICT(gang_id) DO NOTHING"""),
            {"gang": gang["gang_id"], "now": int(time.time())})
        cost = {key: int(item[key]) * data.quantity for key in ("cash","diamonds","influence")}
        changed = db.execute(text("""UPDATE v73_gang_economy SET cash=cash-:cash,
            diamonds=diamonds-:diamonds,influence=influence-:influence,updated_at=:now
            WHERE gang_id=:gang AND cash>=:cash AND diamonds>=:diamonds AND influence>=:influence"""),
            {"cash": cost["cash"], "diamonds": cost["diamonds"], "influence": cost["influence"],
             "now": int(time.time()), "gang": gang["gang_id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Gang treasury balance is insufficient")
        change_stock(db, gang["gang_id"], data.item_key, "vault", data.quantity)
        sync_legacy_inventory(db, gang["gang_id"], data.item_key)
        for currency, amount in cost.items():
            if amount:
                db.execute(text("""INSERT INTO v73_gang_ledger
                    (gang_id,account_id,currency,delta,reason,created_at)
                    VALUES(:gang,:actor,:currency,:delta,:reason,:now)"""),
                    {"gang": gang["gang_id"], "actor": account.id, "currency": currency,
                     "delta": -amount, "reason": "V81 store:" + data.item_key,
                     "now": int(time.time())})
        log(db, gang["gang_id"], account.id, "purchase", data.item_key, data.quantity,
            "شراء من متجر العصابة")
        response = {"success": True, "item_key": data.item_key, "quantity": data.quantity,
            "charged": cost, "destination": "vault", "duplicate": False}
        if request_id:
            import json
            db.execute(text("""UPDATE v81_purchase_requests SET response_json=:response
                WHERE gang_id=:gang AND actor_id=:actor AND request_id=:request"""),
                {"response": json.dumps(response, ensure_ascii=False, separators=(",", ":")),
                 "gang": gang["gang_id"], "actor": account.id, "request": request_id})
        db.commit()
        return response

    @app.post("/v81/gangs/storage/transfer")
    def v81_transfer(data: TransferIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        require_rank(gang, LEADERSHIP_RANKS)
        request = begin_asset_request(db, gang["gang_id"], account.id, data.request_id, "transfer",
            {"item_key":data.item_key,"quantity":data.quantity,"source":data.source,
             "destination":data.destination,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        if data.source == data.destination:
            raise HTTPException(400, "Source and destination must differ")
        if data.item_key not in STORE:
            raise HTTPException(404, "Unknown gang asset type")
        change_stock(db, gang["gang_id"], data.item_key, data.source, -data.quantity)
        change_stock(db, gang["gang_id"], data.item_key, data.destination, data.quantity)
        log(db, gang["gang_id"], account.id, "location_transfer", data.item_key,
            data.quantity, data.reason, source=data.source, destination=data.destination)
        response = {"success": True, "item_key": data.item_key, "quantity": data.quantity,
            "source": data.source, "destination": data.destination, "duplicate": False}
        finish_asset_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v81/gangs/storage/issue")
    def v81_issue(data: IssueIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        require_rank(gang, LEADERSHIP_RANKS)
        request = begin_asset_request(db, gang["gang_id"], account.id, data.request_id, "issue",
            {"item_key":data.item_key,"quantity":data.quantity,"account_id":data.account_id,
             "location":data.location,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        target = active_target(db, gang["gang_id"], data.account_id, account.server_id)
        if data.item_key not in STORE:
            raise HTTPException(404, "Unknown gang asset type")
        change_stock(db, gang["gang_id"], data.item_key, data.location, -data.quantity)
        db.execute(text("""INSERT INTO v81_storage_custody
            (gang_id,account_id,item_key,quantity,issued_by,issued_at,updated_at)
            VALUES(:gang,:target,:item,:qty,:actor,:now,:now)
            ON CONFLICT(gang_id,account_id,item_key) DO UPDATE SET
            quantity=quantity+:qty,issued_by=:actor,updated_at=:now"""),
            {"gang": gang["gang_id"], "target": target, "item": data.item_key,
             "qty": data.quantity, "actor": account.id, "now": int(time.time())})
        sync_legacy_inventory(db, gang["gang_id"], data.item_key)
        log(db, gang["gang_id"], account.id, "issued_to_member", data.item_key,
            data.quantity, data.reason, target_id=target, source=data.location, destination="member_custody")
        response = {"success": True, "account_id": target, "item_key": data.item_key,
            "quantity_issued": data.quantity, "duplicate": False}
        finish_asset_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v81/gangs/storage/return")
    def v81_return(data: ReturnIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        request = begin_asset_request(db, gang["gang_id"], account.id, data.request_id, "return",
            {"item_key":data.item_key,"quantity":data.quantity,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        row = one(db, """SELECT quantity FROM v81_storage_custody
            WHERE gang_id=:gang AND account_id=:actor AND item_key=:item""",
            gang=gang["gang_id"], actor=account.id, item=data.item_key)
        if not row or int(row["quantity"]) < data.quantity:
            raise HTTPException(409, "You do not hold that quantity in gang custody")
        changed = db.execute(text("""UPDATE v81_storage_custody SET quantity=quantity-:qty,updated_at=:now
            WHERE gang_id=:gang AND account_id=:actor AND item_key=:item AND quantity>:qty"""),
            {"qty": data.quantity, "now": int(time.time()), "gang": gang["gang_id"],
             "actor": account.id, "item": data.item_key})
        if changed.rowcount != 1:
            deleted = db.execute(text("""DELETE FROM v81_storage_custody
                WHERE gang_id=:gang AND account_id=:actor AND item_key=:item AND quantity=:qty"""),
                {"qty": data.quantity, "gang": gang["gang_id"], "actor": account.id, "item": data.item_key})
            if deleted.rowcount != 1:
                raise HTTPException(409, "Custody changed; refresh and retry")
        change_stock(db, gang["gang_id"], data.item_key, "vault", data.quantity)
        sync_legacy_inventory(db, gang["gang_id"], data.item_key)
        log(db, gang["gang_id"], account.id, "returned_by_member", data.item_key,
            data.quantity, data.reason, target_id=account.id, source="member_custody", destination="vault")
        response = {"success": True, "item_key": data.item_key,
            "quantity_returned": data.quantity, "duplicate": False}
        finish_asset_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v81/gangs/storage/reclaim")
    def v81_reclaim(data: ReclaimIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        require_rank(gang, ("leader", "deputy"))
        request = begin_asset_request(db, gang["gang_id"], account.id, data.request_id, "reclaim",
            {"account_id":data.account_id,"item_key":data.item_key,"quantity":data.quantity,
             "reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        if data.item_key not in STORE:
            raise HTTPException(404, "Unknown gang asset type")
        known_custody_target(db, gang["gang_id"], data.account_id, account.server_id)
        row = one(db, """SELECT quantity FROM v81_storage_custody
            WHERE gang_id=:gang AND account_id=:target AND item_key=:item""",
            gang=gang["gang_id"], target=data.account_id, item=data.item_key)
        if not row or int(row["quantity"]) < data.quantity:
            raise HTTPException(409, "Member custody does not contain the requested quantity")
        changed = db.execute(text("""UPDATE v81_storage_custody SET quantity=quantity-:qty,updated_at=:now
            WHERE gang_id=:gang AND account_id=:target AND item_key=:item AND quantity>:qty"""),
            {"qty": data.quantity, "now": int(time.time()), "gang": gang["gang_id"],
             "target": data.account_id, "item": data.item_key})
        if changed.rowcount != 1:
            deleted = db.execute(text("""DELETE FROM v81_storage_custody
                WHERE gang_id=:gang AND account_id=:target AND item_key=:item AND quantity=:qty"""),
                {"qty": data.quantity, "gang": gang["gang_id"], "target": data.account_id, "item": data.item_key})
            if deleted.rowcount != 1:
                raise HTTPException(409, "Custody changed; refresh and retry")
        change_stock(db, gang["gang_id"], data.item_key, "vault", data.quantity)
        sync_legacy_inventory(db, gang["gang_id"], data.item_key)
        log(db, gang["gang_id"], account.id, "custody_reclaimed", data.item_key,
            data.quantity, data.reason, target_id=data.account_id,
            source="member_custody", destination="vault")
        response = {"success": True, "account_id": data.account_id,
            "item_key": data.item_key, "quantity_reclaimed": data.quantity, "duplicate": False}
        finish_asset_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.get("/v81/gangs/assets/movements")
    def v81_movements(limit: int = 50, account=Depends(current_account), db=Depends(db_dep)):
        gang = gang_for(db, account.id, account.server_id)
        rows = db.execute(text("""SELECT id,actor_id,target_id,action,item_key,quantity,
            source,destination,reason,created_at FROM v81_asset_movements
            WHERE gang_id=:gang ORDER BY id DESC LIMIT :limit"""),
            {"gang": gang["gang_id"], "limit": max(1, min(int(limit), 100))}).mappings().all()
        return {"version": "V81", "events": [dict(x) for x in rows]}

    @app.post("/v81/gangs/fleet/register")
    def v81_fleet_register(data: FleetRegisterIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        request = begin_asset_request(db, gang["gang_id"], account.id, data.request_id, "fleet_register",
            {"vehicle_id":data.vehicle_id,"note":data.note.strip()})
        if isinstance(request, dict):
            return request
        vehicle_lock = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        vehicle = one(db, """SELECT id,owner_account_id,model_id,display_name,plate,stored,
            lease_token,lease_until FROM owned_vehicles WHERE id=:vehicle""" + vehicle_lock,
            vehicle=data.vehicle_id)
        if not vehicle or int(vehicle["owner_account_id"]) != int(account.id):
            raise HTTPException(404, "Only the registered vehicle owner can contribute it")
        if not one(db, "SELECT account_id FROM v24_gang_members WHERE account_id=:actor AND gang_id=:gang AND active=1",
                   actor=account.id, gang=gang["gang_id"]):
            raise HTTPException(403, "Active gang membership required")
        now = int(time.time())
        if not bool(vehicle["stored"]) or (vehicle["lease_token"] and int(vehicle["lease_until"] or 0) > now):
            raise HTTPException(409, "Vehicle must be stored and not leased before fleet contribution")
        try:
            created = db.execute(text("""INSERT INTO v81_gang_fleet
                (gang_id,vehicle_id,contributor_id,status,note,registered_at,updated_at)
                VALUES(:gang,:vehicle,:actor,'available',:note,:now,:now) RETURNING id"""),
                {"gang": gang["gang_id"], "vehicle": data.vehicle_id, "actor": account.id,
                 "note": data.note.strip(), "now": now}).scalar_one()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Vehicle is already registered in a gang fleet")
        log(db, gang["gang_id"], account.id, "fleet_contribution", "vehicle:" + str(data.vehicle_id),
            1, data.note or "إضافة مركبة إلى أسطول العصابة")
        response = {"success": True, "fleet_asset_id": int(created), "vehicle_id": data.vehicle_id,
            "status": "available", "legal_owner_id": account.id,
            "ownership_note": "Vehicle legal ownership remains with its contributor", "duplicate": False}
        finish_asset_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v81/gangs/fleet/status")
    def v81_fleet_status(data: FleetStatusIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = gang_for(db, account.id, account.server_id, lock=True)
        require_rank(gang, FLEET_MANAGEMENT_RANKS)
        request = begin_asset_request(db, gang["gang_id"], account.id, data.request_id, "fleet_status",
            {"vehicle_id":data.vehicle_id,"status":data.status,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        lock_suffix = " FOR UPDATE OF f,v" if db.get_bind().dialect.name == "postgresql" else ""
        row = one(db, """SELECT f.*,v.stored,v.lease_token,v.lease_until FROM v81_gang_fleet f
            JOIN owned_vehicles v ON v.id=f.vehicle_id
            JOIN accounts vehicle_owner ON vehicle_owner.id=v.owner_account_id
                AND vehicle_owner.server_id=:server
            WHERE f.gang_id=:gang AND f.vehicle_id=:vehicle AND f.withdrawn_at IS NULL""" + lock_suffix,
            gang=gang["gang_id"], vehicle=data.vehicle_id, server=account.server_id)
        if not row:
            raise HTTPException(404, "Fleet asset not found")
        now = int(time.time())
        if data.status == "available" and (not bool(row["stored"]) or
            (row["lease_token"] and int(row["lease_until"] or 0) > now)):
            raise HTTPException(409, "Vehicle must be stored and lease-free before becoming available")
        if data.status == "maintenance":
            active_key = one(db, """SELECT id FROM v82_gang_vehicle_keys
                WHERE vehicle_id=:vehicle AND status='active' LIMIT 1""", vehicle=data.vehicle_id)
            active_booking = one(db, """SELECT id FROM v82_gang_fleet_bookings
                WHERE vehicle_id=:vehicle AND status IN ('reserved','handover_confirmed','active_driving')
                LIMIT 1""", vehicle=data.vehicle_id)
            if active_key or active_booking:
                raise HTTPException(409, "Revoke active fleet access and release bookings before maintenance")
        changed = db.execute(text("""UPDATE v81_gang_fleet SET status=:status,updated_at=:now
            WHERE id=:id AND withdrawn_at IS NULL"""),
            {"status": data.status, "now": now, "id": row["id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Fleet status changed; refresh and retry")
        log(db, gang["gang_id"], account.id, "fleet_status", "vehicle:" + str(data.vehicle_id),
            1, data.reason, source=str(row["status"]), destination=data.status)
        response = {"success": True, "vehicle_id": data.vehicle_id, "status": data.status, "duplicate": False}
        finish_asset_request(db, gang["gang_id"], account.id, request, response)
        db.commit()
        return response

    @app.post("/v81/gangs/fleet/withdraw")
    def v81_fleet_withdraw(data: FleetWithdrawIn, account=Depends(current_account), db=Depends(write_db_dep)):
        # A contributed vehicle remains the contributor's legal property.
        # Let its owner reclaim it after leaving the gang, while requiring the
        # vehicle owner and gang owner to remain on the same game server.
        # Lock current membership when present. Former members retain a narrow
        # right to reclaim only their own legally owned contributed vehicle.
        gang = gang_for(db, account.id, account.server_id, lock=True, allow_inactive=True)
        fleet_owner = one(db, """SELECT f.gang_id,f.contributor_id,v.owner_account_id
            FROM v81_gang_fleet f
            JOIN owned_vehicles v ON v.id=f.vehicle_id
            JOIN accounts vehicle_owner ON vehicle_owner.id=v.owner_account_id
            JOIN v24_gangs g ON g.id=f.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE f.vehicle_id=:vehicle AND f.contributor_id=:actor
              AND v.owner_account_id=:actor
              AND vehicle_owner.server_id=:server
              AND gang_owner.server_id=:server""" +
            (" FOR UPDATE OF f,v,g" if db.get_bind().dialect.name == "postgresql" else ""),
            vehicle=data.vehicle_id, actor=account.id, server=account.server_id)
        if not fleet_owner:
            raise HTTPException(404, "Your contributed fleet vehicle was not found on this server")
        gang_id = int(fleet_owner["gang_id"])
        request = begin_asset_request(db, gang_id, account.id, data.request_id, "fleet_withdraw",
            {"vehicle_id":data.vehicle_id,"reason":data.reason.strip()})
        if isinstance(request, dict):
            return request
        lock_suffix = " FOR UPDATE OF f,v" if db.get_bind().dialect.name == "postgresql" else ""
        row = one(db, """SELECT f.*,v.owner_account_id,v.stored,v.lease_token,v.lease_until
            FROM v81_gang_fleet f JOIN owned_vehicles v ON v.id=f.vehicle_id
            JOIN accounts vehicle_owner ON vehicle_owner.id=v.owner_account_id
                AND vehicle_owner.server_id=:server
            WHERE f.gang_id=:gang AND f.vehicle_id=:vehicle AND f.withdrawn_at IS NULL""" + lock_suffix,
            gang=gang_id, vehicle=data.vehicle_id, server=account.server_id)
        if not row:
            raise HTTPException(404, "Fleet asset not found")
        if int(row["contributor_id"]) != int(account.id) or int(row["owner_account_id"]) != int(account.id):
            raise HTTPException(409, "Only the legal contributor can withdraw this fleet vehicle")
        now = int(time.time())
        if not bool(row["stored"]) or (row["lease_token"] and int(row["lease_until"] or 0) > now):
            raise HTTPException(409, "Vehicle must be returned to storage and lease-free before withdrawal")
        active_key = one(db, """SELECT id FROM v82_gang_vehicle_keys
            WHERE vehicle_id=:vehicle AND status='active' LIMIT 1""", vehicle=data.vehicle_id)
        active_booking = one(db, """SELECT id FROM v82_gang_fleet_bookings
            WHERE vehicle_id=:vehicle AND status IN ('reserved','handover_confirmed','active_driving')
            LIMIT 1""", vehicle=data.vehicle_id)
        if active_key or active_booking:
            raise HTTPException(409, "Revoke all fleet access and release active bookings before withdrawal")
        changed = db.execute(text("""UPDATE v81_gang_fleet SET status='withdrawn',withdrawn_at=:now,updated_at=:now
            WHERE id=:id AND withdrawn_at IS NULL"""), {"now": now, "id": row["id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Fleet withdrawal already processed; refresh and retry")
        log(db, gang_id, account.id, "fleet_withdrawal", "vehicle:" + str(data.vehicle_id),
            1, data.reason, source=str(row["status"]), destination="withdrawn")
        response = {"success": True, "vehicle_id": data.vehicle_id, "status": "withdrawn",
            "legal_owner_id": account.id, "duplicate": False}
        finish_asset_request(db, gang_id, account.id, request, response)
        db.commit()
        return response
