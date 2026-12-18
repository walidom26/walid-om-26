"""V85: real gang-owned property titles backed by the existing property model and gang treasury."""
from __future__ import annotations

import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, select, text


POLICY_LEVEL = {"member":0,"coordinator":1,"captain":2,"leadership":3}
RANK_LEVEL = {"leader":4,"deputy":3,"captain":2,"coordinator":1,"warrior":0,"recruit":0}


class GangPropertyAcquireIn(BaseModel):
    property_key: str = Field(min_length=2, max_length=48)


class GangPropertyPolicyIn(BaseModel):
    property_id: int = Field(gt=0)
    access_policy: str = Field(pattern="^(member|coordinator|captain|leadership)$")
    reason: str = Field(min_length=8, max_length=180)


def register_v85_gang_property_ownership(app, engine, SessionLocal, OwnedProperty,
        current_account, db_dep, property_catalog):
    # Safe additive migration: existing personal property records remain personal.
    columns = {item["name"] for item in inspect(engine).get_columns("owned_properties")}
    with engine.begin() as conn:
        if "owner_type" not in columns:
            conn.execute(text("ALTER TABLE owned_properties ADD COLUMN owner_type VARCHAR(12) NOT NULL DEFAULT 'player'"))
        if "owner_gang_id" not in columns:
            conn.execute(text("ALTER TABLE owned_properties ADD COLUMN owner_gang_id INTEGER"))
        id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v85_gang_property_titles (
            property_id INTEGER PRIMARY KEY, gang_id INTEGER NOT NULL,
            acquired_by INTEGER NOT NULL, purchase_price INTEGER NOT NULL,
            access_policy VARCHAR(16) NOT NULL DEFAULT 'member',
            status VARCHAR(16) NOT NULL DEFAULT 'active',
            acquired_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
            UNIQUE(property_id))"""))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v85_property_catalog_claims (
            property_key VARCHAR(48) PRIMARY KEY, property_id INTEGER NOT NULL UNIQUE,
            owner_type VARCHAR(12) NOT NULL, owner_gang_id INTEGER, claimed_at INTEGER NOT NULL)"""))
        existing = conn.execute(text("""SELECT id,property_key,owner_type,owner_gang_id
            FROM owned_properties ORDER BY id""")).mappings().all()
        for row in existing:
            conn.execute(text("""INSERT INTO v85_property_catalog_claims
                (property_key,property_id,owner_type,owner_gang_id,claimed_at)
                VALUES(:key,:property,:owner_type,:gang,:now)
                ON CONFLICT(property_key) DO NOTHING"""),
                {"key":row["property_key"],"property":row["id"],
                 "owner_type":row["owner_type"] or "player","gang":row["owner_gang_id"],
                 "now":int(time.time())})
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v85_gang_property_events (
            id {id_column}, gang_id INTEGER NOT NULL, property_id INTEGER NOT NULL,
            actor_id INTEGER NOT NULL, action VARCHAR(24) NOT NULL,
            amount INTEGER NOT NULL DEFAULT 0, details VARCHAR(180) NOT NULL,
            created_at INTEGER NOT NULL)"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v85_gang_property_titles ON v85_gang_property_titles(gang_id,status,property_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v85_gang_property_events ON v85_gang_property_events(gang_id,property_id,id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_owned_properties_owner_type ON owned_properties(owner_type)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_owned_properties_owner_gang ON owned_properties(owner_gang_id)"))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def gang_for(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,m.rank
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            WHERE m.account_id=:account AND m.active=1""", account=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE gang_id=:gang AND account_id=:account""",
            gang=row["gang_id"],account=account_id)
        rank = str(assigned["rank_key"] if assigned else row["rank"])
        if rank == "officer": rank = "captain"
        if rank == "member": rank = "recruit"
        return {"gang_id":int(row["gang_id"]),"name":row["name"],"rank":rank}

    def require_leadership(gang):
        if gang["rank"] not in ("leader","deputy"):
            raise HTTPException(403, "Gang leadership required")

    def property_for_gang(db, gang_id, property_id):
        row = one(db, """SELECT p.id,p.property_key,p.display_name,p.owner_type,p.owner_gang_id,
            t.access_policy,t.purchase_price,t.acquired_at,t.status
            FROM owned_properties p JOIN v85_gang_property_titles t ON t.property_id=p.id
            WHERE p.id=:property AND p.owner_type='gang' AND p.owner_gang_id=:gang
                AND t.gang_id=:gang AND t.status='active'""",
            property=property_id,gang=gang_id)
        if not row:
            raise HTTPException(404, "Active gang-owned property not found")
        return row

    def record_event(db, gang_id, property_id, actor_id, action, amount, details, now):
        db.execute(text("""INSERT INTO v85_gang_property_events
            (gang_id,property_id,actor_id,action,amount,details,created_at)
            VALUES(:gang,:property,:actor,:action,:amount,:details,:now)"""),
            {"gang":gang_id,"property":property_id,"actor":actor_id,"action":action,
             "amount":amount,"details":details[:180],"now":now})

    @app.post("/v85/gangs/properties/acquire")
    def v85_acquire_property(data: GangPropertyAcquireIn,
            account=Depends(current_account), db=Depends(db_dep)):
        gang = gang_for(db, account.id)
        require_leadership(gang)
        catalog_item = property_catalog.get(data.property_key)
        if not catalog_item:
            raise HTTPException(404, "Property not found in the live property catalog")
        name, price = catalog_item
        if db.scalar(select(OwnedProperty).where(OwnedProperty.property_key == data.property_key)):
            raise HTTPException(409, "Property is already owned")
        now = int(time.time())
        db.execute(text("""INSERT INTO v73_gang_economy
            (gang_id,cash,diamonds,influence,updated_at)
            VALUES(:gang,0,0,0,:now) ON CONFLICT(gang_id) DO NOTHING"""),
            {"gang":gang["gang_id"],"now":now})
        changed = db.execute(text("""UPDATE v73_gang_economy SET cash=cash-:price,updated_at=:now
            WHERE gang_id=:gang AND cash>=:price"""),
            {"price":int(price),"now":now,"gang":gang["gang_id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Gang treasury cash balance is insufficient")
        prop = OwnedProperty(owner_account_id=account.id,owner_type="gang",
            owner_gang_id=gang["gang_id"],property_key=data.property_key,display_name=name)
        db.add(prop)
        db.flush()
        claim = db.execute(text("""INSERT INTO v85_property_catalog_claims
            (property_key,property_id,owner_type,owner_gang_id,claimed_at)
            VALUES(:key,:property,'gang',:gang,:now)
            ON CONFLICT(property_key) DO NOTHING"""),
            {"key":data.property_key,"property":prop.id,"gang":gang["gang_id"],"now":now})
        if claim.rowcount != 1:
            db.rollback()
            raise HTTPException(409,"Property was acquired by another owner")
        db.execute(text("""INSERT INTO v85_gang_property_titles
            (property_id,gang_id,acquired_by,purchase_price,access_policy,status,acquired_at,updated_at)
            VALUES(:property,:gang,:actor,:price,'member','active',:now,:now)"""),
            {"property":prop.id,"gang":gang["gang_id"],"actor":account.id,
             "price":int(price),"now":now})
        record_event(db,gang["gang_id"],prop.id,account.id,"acquired",int(price),
            f"Gang title acquired for {data.property_key}",now)
        treasury = one(db,"SELECT cash,diamonds,influence FROM v73_gang_economy WHERE gang_id=:gang",
            gang=gang["gang_id"])
        db.commit()
        return {"success":True,"property_id":prop.id,"property_key":prop.property_key,
            "display_name":prop.display_name,"owner_type":"gang","gang_id":gang["gang_id"],
            "purchase_price":int(price),"treasury":dict(treasury)}

    @app.get("/v85/gangs/properties")
    def v85_list_properties(account=Depends(current_account), db=Depends(db_dep)):
        gang = gang_for(db,account.id)
        rows = db.execute(text("""SELECT p.id AS property_id,p.property_key,p.display_name,
            t.purchase_price,t.access_policy,t.acquired_at,t.acquired_by
            FROM owned_properties p JOIN v85_gang_property_titles t ON t.property_id=p.id
            WHERE p.owner_type='gang' AND p.owner_gang_id=:gang AND t.status='active'
            ORDER BY p.id"""),{"gang":gang["gang_id"]}).mappings().all()
        result=[]
        for row in rows:
            allowed = RANK_LEVEL.get(gang["rank"],-1) >= POLICY_LEVEL.get(row["access_policy"],99)
            result.append({**dict(row),"can_enter":allowed})
        return {"version":"V85","gang_id":gang["gang_id"],"rank":gang["rank"],
            "properties":result,"count":len(result)}

    @app.post("/v85/gangs/properties/policy")
    def v85_set_policy(data: GangPropertyPolicyIn,
            account=Depends(current_account), db=Depends(db_dep)):
        gang = gang_for(db,account.id)
        require_leadership(gang)
        if len(data.reason.strip()) < 8:
            raise HTTPException(422,"Reason must contain at least 8 non-space characters")
        title = property_for_gang(db,gang["gang_id"],data.property_id)
        if gang["rank"] == "deputy" and POLICY_LEVEL[data.access_policy] < POLICY_LEVEL[title["access_policy"]]:
            raise HTTPException(403,"Deputy may tighten property access; only the leader may loosen it")
        now=int(time.time())
        db.execute(text("""UPDATE v85_gang_property_titles SET access_policy=:policy,updated_at=:now
            WHERE property_id=:property AND gang_id=:gang AND status='active'"""),
            {"policy":data.access_policy,"now":now,"property":data.property_id,"gang":gang["gang_id"]})
        record_event(db,gang["gang_id"],data.property_id,account.id,"policy_changed",0,
            f"{title['access_policy']} -> {data.access_policy}; {data.reason.strip()}",now)
        db.commit()
        return {"success":True,"property_id":data.property_id,"access_policy":data.access_policy}

    @app.get("/v85/gangs/properties/{property_id}/audit")
    def v85_property_audit(property_id:int,limit:int=50,
            account=Depends(current_account),db=Depends(db_dep)):
        gang=gang_for(db,account.id)
        require_leadership(gang)
        property_for_gang(db,gang["gang_id"],property_id)
        if limit < 1 or limit > 100:
            raise HTTPException(422,"Audit limit must be between 1 and 100")
        rows=db.execute(text("""SELECT id,actor_id,action,amount,details,created_at
            FROM v85_gang_property_events WHERE gang_id=:gang AND property_id=:property
            ORDER BY id DESC LIMIT :limit"""),
            {"gang":gang["gang_id"],"property":property_id,"limit":limit}).mappings().all()
        return {"events":[dict(row) for row in rows],"count":len(rows)}
