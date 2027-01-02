"""WISE CITY RP V24: gangs, crime, combat and justice.
All mutations are account-scoped, transactional and auditable. Raw SQL keeps this additive
module compatible with the V23 SQLAlchemy model registry and both SQLite/PostgreSQL.
"""
import time, secrets, math
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text, inspect


def install(engine):
    statements = [
    """CREATE TABLE IF NOT EXISTS v24_gangs (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR(48) UNIQUE NOT NULL, tag VARCHAR(8) UNIQUE NOT NULL, owner_account_id INTEGER NOT NULL, headquarters_key VARCHAR(48) NOT NULL DEFAULT 'safehouse_1', treasury INTEGER NOT NULL DEFAULT 0, reputation INTEGER NOT NULL DEFAULT 0, level INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_friend_blocks (blocker_id INTEGER NOT NULL, blocked_id INTEGER NOT NULL, created_at INTEGER NOT NULL, PRIMARY KEY(blocker_id, blocked_id), CHECK(blocker_id <> blocked_id))""",
    """CREATE TABLE IF NOT EXISTS v24_gang_members (gang_id INTEGER NOT NULL, account_id INTEGER PRIMARY KEY, rank VARCHAR(24) NOT NULL DEFAULT 'member', joined_at INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1, membership_generation INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS v24_gang_relations (gang_low_id INTEGER NOT NULL, gang_high_id INTEGER NOT NULL, relation VARCHAR(16) NOT NULL CHECK(relation IN ('allied','enemy')), updated_by INTEGER NOT NULL, updated_at INTEGER NOT NULL, PRIMARY KEY(gang_low_id,gang_high_id), CHECK(gang_low_id < gang_high_id))""",
    """CREATE TABLE IF NOT EXISTS v24_gang_invites (id INTEGER PRIMARY KEY AUTOINCREMENT, gang_id INTEGER NOT NULL, inviter_id INTEGER NOT NULL, invitee_id INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'pending', expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_gang_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, gang_id INTEGER NOT NULL, account_id INTEGER NOT NULL, delta INTEGER NOT NULL, reason VARCHAR(180) NOT NULL, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_gang_missions (id INTEGER PRIMARY KEY AUTOINCREMENT, gang_id INTEGER NOT NULL, actor_id INTEGER NOT NULL, mission_key VARCHAR(48) NOT NULL, risk INTEGER NOT NULL, reward INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'completed', created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_gang_wars (id INTEGER PRIMARY KEY AUTOINCREMENT, territory_key VARCHAR(48) NOT NULL, attacker_gang_id INTEGER NOT NULL, defender_gang_id INTEGER, action VARCHAR(16) NOT NULL, result VARCHAR(16) NOT NULL, reward INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_crimes (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL, activity_key VARCHAR(48) NOT NULL, risk INTEGER NOT NULL, reward INTEGER NOT NULL, outcome VARCHAR(16) NOT NULL, wanted_delta INTEGER NOT NULL, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_evidence (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_account_id INTEGER NOT NULL, crime_id INTEGER, evidence_type VARCHAR(32) NOT NULL, hash VARCHAR(128) NOT NULL, description VARCHAR(500) NOT NULL, chain_status VARCHAR(16) NOT NULL DEFAULT 'sealed', created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_reports (id INTEGER PRIMARY KEY AUTOINCREMENT, reporter_id INTEGER NOT NULL, target_id INTEGER, crime_id INTEGER, description VARCHAR(1000) NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'open', investigator_id INTEGER, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_offenses (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL, filed_by INTEGER NOT NULL, category VARCHAR(32) NOT NULL, description VARCHAR(500) NOT NULL, fine INTEGER NOT NULL DEFAULT 0, status VARCHAR(16) NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_confiscations (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL, officer_id INTEGER NOT NULL, item_id VARCHAR(48) NOT NULL, quantity INTEGER NOT NULL, reason VARCHAR(240) NOT NULL, released INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_loadouts (account_id INTEGER PRIMARY KEY, weapon_id VARCHAR(40) NOT NULL DEFAULT 'sidearm', ammo INTEGER NOT NULL DEFAULT 12, reserve_ammo INTEGER NOT NULL DEFAULT 48, attachments_json TEXT NOT NULL DEFAULT '[]', updated_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_combat_events (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id INTEGER NOT NULL, target_id INTEGER, action VARCHAR(32) NOT NULL, amount INTEGER NOT NULL DEFAULT 0, reason VARCHAR(240) NOT NULL, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_court_roles (account_id INTEGER PRIMARY KEY, role VARCHAR(16) NOT NULL, license_no VARCHAR(48) NOT NULL, active INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS v24_hearings (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL, judge_id INTEGER NOT NULL, lawyer_id INTEGER, scheduled_at INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'scheduled', notes VARCHAR(1000) NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS v24_sentences (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL, judge_id INTEGER NOT NULL, verdict VARCHAR(16) NOT NULL, fine INTEGER NOT NULL DEFAULT 0, jail_seconds INTEGER NOT NULL DEFAULT 0, served_seconds INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL, operation VARCHAR(64) NOT NULL, entity_id INTEGER, payload VARCHAR(1000) NOT NULL DEFAULT '', created_at INTEGER NOT NULL)""",
    ]
    with engine.begin() as conn:
        for statement in statements: conn.execute(text(statement))
        member_columns = {column["name"] for column in inspect(conn).get_columns("v24_gang_members")}
        if "membership_generation" not in member_columns:
            conn.execute(text("ALTER TABLE v24_gang_members ADD COLUMN membership_generation INTEGER NOT NULL DEFAULT 1"))


def register_v24(app, engine, SessionLocal, Account, Profile, WalletTransaction, CourtCase, EvidenceRecord, current_account, db_dep, admin_account, serialized_write_db_dep=None):
    install(engine)
    router = APIRouter(prefix="/v24", tags=["V24 Crime and Justice"])
    write_db_dep = serialized_write_db_dep or db_dep
    now = lambda: int(time.time())
    def one(db, sql, **p): return db.execute(text(sql), p).mappings().first()
    def many(db, sql, **p): return db.execute(text(sql), p).mappings().all()
    def audit(db, aid, op, eid=None, payload=""):
        db.execute(text("INSERT INTO v24_audit(account_id,operation,entity_id,payload,created_at) VALUES (:a,:o,:e,:p,:t)"), {"a":aid,"o":op,"e":eid,"p":payload[:1000],"t":now()})
    def profile(db, aid):
        p = db.get(Profile, aid)
        if not p: raise HTTPException(404, "Profile not found")
        return p
    def gang_for(db, aid):
        return one(db, "SELECT g.*,m.rank FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id WHERE m.account_id=:a AND m.active=1", a=aid)
    def require_gang(db, aid, ranks=()):
        g = gang_for(db, aid)
        if not g: raise HTTPException(403, "Gang membership required")
        if ranks and g["rank"] not in ranks: raise HTTPException(403, "Gang rank required")
        return g
    def require_combat_range(account, target_id, weapon_id):
        main_module = __import__('app.main', fromlist=['live_world', '_v22_current_world_position'])
        world = main_module.live_world
        actor_session = world.by_account.get(account.id)
        target_session = world.by_account.get(int(target_id))
        if not actor_session or not target_session or actor_session[0] != target_session[0]:
            raise HTTPException(409, "يجب أن يكون اللاعبان متصلين بالعالم نفسه قبل القتال")
        actor_position = main_module._v22_current_world_position(account.id)
        target_position = main_module._v22_current_world_position(int(target_id))
        if not actor_position or not target_position:
            raise HTTPException(409, "موقع قتالي حديث من خادم العالم مطلوب")
        distance = math.hypot(
            float(actor_position["x"]) - float(target_position["x"]),
            float(actor_position["z"]) - float(target_position["z"]),
        )
        max_range = WEAPON_RANGE[weapon_id]
        if distance > max_range:
            raise HTTPException(409, detail={
                "message": "الهدف خارج مدى السلاح الفعلي.",
                "distance_m": round(distance, 1),
                "max_range_m": max_range,
            })
        return distance

    FACTION_WEAPON_ASSETS = {
        "sidearm": ("pistol_standard", "pistol_ammo"),
        "smg": ("smg_advanced", "smg_ammo"),
        "nonlethal": ("taser", "taser_cartridges"),
        "m4": ("m4", "m4_ammo"),
        "akm": ("akm", "akm_ammo"),
    }
    WEAPON_CAPACITY = {"sidearm": 12, "smg": 30, "nonlethal": 6, "m4": 30, "akm": 30}
    WEAPON_DAMAGE = {"sidearm": 20, "smg": 12, "nonlethal": 5, "m4": 16, "akm": 15}
    WEAPON_RANGE = {"sidearm": 45.0, "smg": 60.0, "nonlethal": 18.0, "m4": 90.0, "akm": 75.0}
    ARMED_FACTIONS = ("police", "army", "republican_guard")

    def require_weapon_authority(db, account, weapon_id):
        membership = one(db, "SELECT faction_id,on_duty FROM faction_memberships WHERE account_id=:a", a=account.id)
        if membership and str(membership["faction_id"]) in ARMED_FACTIONS:
            faction_id = str(membership["faction_id"])
            if not bool(membership["on_duty"]):
                raise HTTPException(403, "يجب أن تكون في الخدمة لاستخدام مستودع عتاد الفصيل")
            weapon_item, ammo_item = FACTION_WEAPON_ASSETS[weapon_id]
            owned_weapon = one(db, """SELECT id FROM faction_armory_assets
                WHERE account_id=:a AND faction_id=:f AND item_id=:item
                  AND asset_kind='weapon' AND quantity>0 LIMIT 1""",
                a=account.id, f=faction_id, item=weapon_item)
            if not owned_weapon:
                raise HTTPException(403, "السلاح غير مستلم أو غير متاح لرتبتك في مستودع الفصيل")
            return {"faction_id": faction_id, "ammo_item": ammo_item, "weapon_item": weapon_item}
        if weapon_id in ("m4", "akm"):
            raise HTTPException(403, "هذا السلاح مخصص للفصائل المؤهلة عبر مستودع العتاد")
        # Civilian non-lethal equipment is available without a lethal weapon permit.
        if weapon_id == "nonlethal":
            return None
        permit = one(db, """SELECT id FROM v104_weapon_permits
            WHERE account_id=:a AND server_id=:s AND status='active' AND expires_at>:n
            ORDER BY id DESC LIMIT 1""", a=account.id, s=account.server_id, n=now())
        if not permit:
            raise HTTPException(403, "رخصة حمل السلاح السارية مطلوبة قبل تجهيز هذا السلاح")
        return None

    def take_faction_ammo(db, account_id, authority, quantity):
        if not authority or quantity <= 0:
            return 0
        row = one(db, """SELECT quantity FROM faction_armory_assets
            WHERE account_id=:a AND faction_id=:f AND item_id=:item
              AND asset_kind='ammunition' LIMIT 1""",
            a=account_id, f=authority["faction_id"], item=authority["ammo_item"])
        available = int(row["quantity"]) if row else 0
        moved = min(max(0, int(quantity)), available)
        if moved <= 0:
            return 0
        updated = db.execute(text("""UPDATE faction_armory_assets
            SET quantity=quantity-:moved
            WHERE account_id=:a AND faction_id=:f AND item_id=:item
              AND asset_kind='ammunition' AND quantity>=:moved
            RETURNING quantity"""),
            {"moved": moved, "a": account_id, "f": authority["faction_id"],
             "item": authority["ammo_item"]}).first()
        return moved if updated else 0
    class GangCreate(BaseModel): name:str=Field(min_length=3,max_length=48); tag:str=Field(min_length=2,max_length=8); headquarters_key:str=Field(default="safehouse_1",max_length=48)
    class InviteIn(BaseModel): account_id:int=Field(gt=0)
    class AcceptIn(BaseModel): invite_id:int=Field(gt=0)
    class TreasuryIn(BaseModel): amount:int=Field(gt=0,le=1000000)
    class MissionIn(BaseModel): mission_key:str=Field(min_length=3,max_length=48); risk:int=Field(default=2,ge=1,le=5)
    class TerritoryIn(BaseModel): territory_key:str=Field(min_length=3,max_length=48); action:str=Field(pattern="^(attack|defend)$")
    class CrimeIn(BaseModel): activity_key:str=Field(min_length=3,max_length=48); risk:int=Field(default=2,ge=1,le=5)
    class EvidenceIn(BaseModel): crime_id:Optional[int]=None; evidence_type:str=Field(min_length=2,max_length=32); description:str=Field(min_length=5,max_length=500)
    class ReportIn(BaseModel): target_id:Optional[int]=Field(default=None,gt=0); crime_id:Optional[int]=Field(default=None,gt=0); description:str=Field(min_length=5,max_length=1000)
    class OffenseIn(BaseModel): target_id:int=Field(gt=0); category:str=Field(min_length=2,max_length=32); description:str=Field(min_length=5,max_length=500); fine:int=Field(default=0,ge=0,le=1000000)
    class ConfiscateIn(BaseModel): target_id:int=Field(gt=0); item_id:str=Field(min_length=2,max_length=48); quantity:int=Field(gt=0,le=1000); reason:str=Field(min_length=5,max_length=240)
    class LoadoutIn(BaseModel): weapon_id:str=Field(pattern="^(sidearm|smg|nonlethal|m4|akm)$"); ammo:Optional[int]=Field(default=None,ge=0,le=30); reserve_ammo:Optional[int]=Field(default=None,ge=0,le=120)
    class AimIn(BaseModel): target_id:int=Field(gt=0); action:str=Field(pattern="^(aim|fire)$")
    class DamageIn(BaseModel): target_id:int=Field(gt=0); amount:int=Field(gt=0,le=200); weapon_id:str=Field(default="sidearm",pattern="^(sidearm|smg|nonlethal|m4|akm)$")
    class ReviveIn(BaseModel): target_id:int=Field(gt=0)
    class RoleIn(BaseModel): account_id:int=Field(gt=0); role:str=Field(pattern="^(judge|lawyer)$"); license_no:str=Field(min_length=3,max_length=48)
    class CourtFileIn(BaseModel): defendant_id:int=Field(gt=0); charge:str=Field(min_length=3,max_length=160); details:str=Field(min_length=5,max_length=2000)
    class HearingIn(BaseModel): judge_id:int=Field(gt=0); lawyer_id:Optional[int]=Field(default=None,gt=0); scheduled_at:int=Field(gt=0); notes:str=Field(default="",max_length=1000)
    class SentenceIn(BaseModel): verdict:str=Field(pattern="^(guilty|not_guilty|dismissed)$"); fine:int=Field(default=0,ge=0,le=1000000); jail_seconds:int=Field(default=0,ge=0,le=2592000)
    def is_staff(db, aid, role): return bool(one(db,"SELECT 1 FROM v24_court_roles WHERE account_id=:a AND role=:r AND active=1",a=aid,r=role))
    @router.get("/catalog")
    def catalog(): return {"version":"V24","gang_ranks":["leader","deputy","officer","member"],"crime_risks":[1,2,3,4,5],"weapons":{"sidearm":{"magazine":12,"damage":20,"range_m":45},"smg":{"magazine":30,"damage":12,"range_m":60},"nonlethal":{"magazine":6,"damage":5,"range_m":18},"m4":{"magazine":30,"damage":16,"range_m":90,"faction_only":True},"akm":{"magazine":30,"damage":15,"range_m":75,"faction_only":True}},"justice_roles":["judge","lawyer"]}
    @router.post("/gangs")
    def create_gang(data:GangCreate, account=Depends(current_account), db=Depends(db_dep)):
        if gang_for(db,account.id): raise HTTPException(409,"Already in a gang")
        try:
            r=db.execute(text("INSERT INTO v24_gangs(name,tag,owner_account_id,headquarters_key,created_at) VALUES(:n,:t,:a,:h,:x) RETURNING id"), {"n":data.name.strip(),"t":data.tag.upper(),"a":account.id,"h":data.headquarters_key,"x":now()}).first()
            gid=r[0] if r else one(db,"SELECT id FROM v24_gangs WHERE owner_account_id=:a ORDER BY id DESC",a=account.id)["id"]
        except Exception: raise HTTPException(409,"Gang name or tag already exists")
        db.execute(text("INSERT INTO v24_gang_members(gang_id,account_id,rank,joined_at) VALUES(:g,:a,'leader',:t)"), {'g': gid, 'a': account.id, 't': now()}); audit(db,account.id,"gang.create",gid,data.name); db.commit()
        return {"gang_id":gid,"name":data.name,"rank":"leader"}
    @router.get("/gangs/me")
    def my_gang(account=Depends(current_account),db=Depends(db_dep)):
        g=require_gang(db,account.id); members=many(db,"SELECT account_id,rank,joined_at FROM v24_gang_members WHERE gang_id=:g AND active=1 ORDER BY CASE rank WHEN 'leader' THEN 0 WHEN 'deputy' THEN 1 ELSE 2 END",g=g["id"])
        return {"gang":dict(g),"members":[dict(x) for x in members],"ledger":[dict(x) for x in many(db,"SELECT delta,reason,created_at FROM v24_gang_ledger WHERE gang_id=:g ORDER BY id DESC LIMIT 50",g=g["id"])]}
    @router.post("/gangs/invites")
    def invite(data:InviteIn,account=Depends(current_account),db=Depends(db_dep)):
        # V80 replaces this legacy route with duplicate-safe, audited invitation handling.
        raise HTTPException(410, "Use the V80 gang invitation endpoint")
    @router.get("/gangs/invites")
    def invites(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v24_gang_invites WHERE invitee_id=:a AND status='pending' AND expires_at>:t",a=account.id,t=now())]
    @router.post("/gangs/invites/accept")
    def accept(data:AcceptIn,account=Depends(current_account),db=Depends(db_dep)):
        # V80 uses conditional invitation claims and membership activation.
        raise HTTPException(410, "Use the V80 gang invitation endpoint")
    @router.post("/gangs/treasury/deposit")
    def deposit(data:TreasuryIn,account=Depends(current_account),db=Depends(db_dep)):
        # Retired legacy mutation route: keep a fail-closed migration response.
        raise HTTPException(410, "Use V73 vault deposits; V79 governs all gang treasury withdrawals.")
    @router.post("/gangs/missions")
    def gang_mission(data:MissionIn,account=Depends(current_account),db=Depends(db_dep)):
        # Retired legacy mutation route: keep a fail-closed migration response.
        raise HTTPException(410, "Use verified V73 gang activities; legacy instant rewards are disabled.")
    @router.post("/gangs/territory")
    def territory(data:TerritoryIn,account=Depends(current_account),db=Depends(db_dep)):
        # Retired legacy mutation route: keep a fail-closed migration response.
        raise HTTPException(410, "Use V77 diplomacy and V78 verified war scoring; legacy territory mutations are disabled.")
    @router.post("/crime/activities")
    def crime(data:CrimeIn,account=Depends(current_account),db=Depends(db_dep)):
        # Bounded RP risk model: outcome is deterministic enough for tests, never real-world guidance.
        outcome="success" if data.risk<=3 else "failed"; reward=(150*data.risk if outcome=="success" else 0); wanted=min(5,data.risk+(1 if outcome=="failed" else 0)); p=profile(db,account.id); p.wanted=min(5,p.wanted+wanted)
        db.execute(text("INSERT INTO v24_crimes(account_id,activity_key,risk,reward,outcome,wanted_delta,created_at) VALUES(:a,:k,:r,:w,:o,:d,:t)"), {'a': account.id, 'k': data.activity_key, 'r': data.risk, 'w': reward, 'o': outcome, 'd': wanted, 't': now()});
        if reward: p.cash+=reward; db.add(WalletTransaction(account_id=account.id,amount=reward,kind="crime_reward",reason=data.activity_key))
        audit(db,account.id,"crime.activity",None,data.activity_key); db.commit(); return {"outcome":outcome,"reward":reward,"wanted":p.wanted,"risk":data.risk}
    @router.get("/crime/wanted")
    def wanted(account=Depends(current_account),db=Depends(db_dep)): p=profile(db,account.id); return {"account_id":account.id,"wanted":p.wanted,"status":"clear" if p.wanted==0 else "wanted"}
    @router.post("/crime/evidence")
    def evidence(data:EvidenceIn,account=Depends(current_account),db=Depends(db_dep)):
        digest=secrets.token_hex(32); r=db.execute(text("INSERT INTO v24_evidence(owner_account_id,crime_id,evidence_type,hash,description,created_at) VALUES(:a,:c,:e,:h,:d,:t) RETURNING id"), {'a': account.id, 'c': data.crime_id, 'e': data.evidence_type, 'h': digest, 'd': data.description, 't': now()}).first(); audit(db,account.id,"crime.evidence",r[0] if r else None,digest); db.commit(); return {"evidence_id":r[0] if r else 0,"hash":digest,"chain_status":"sealed"}
    @router.post("/crime/reports")
    def report(data:ReportIn,account=Depends(current_account),db=Depends(db_dep)):
        r=db.execute(text("INSERT INTO v24_reports(reporter_id,target_id,crime_id,description,created_at) VALUES(:a,:u,:c,:d,:x) RETURNING id"), {'a': account.id, 'u': data.target_id, 'c': data.crime_id, 'd': data.description, 'x': now()}).first(); audit(db,account.id,"crime.report",r[0] if r else None); db.commit(); return {"report_id":r[0] if r else 0,"status":"open"}
    @router.get("/crime/reports")
    def reports(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v24_reports WHERE reporter_id=:a OR target_id=:a ORDER BY id DESC",a=account.id)]
    @router.post("/crime/offenses")
    def offense(data:OffenseIn,account=Depends(current_account),db=Depends(db_dep)):
        g=gang_for(db,account.id); if_staff=account.role in ("owner","administrator","senior_admin") or (g and g["rank"] in ("leader","deputy"))
        if not if_staff: raise HTTPException(403,"Law enforcement or admin required")
        r=db.execute(text("INSERT INTO v24_offenses(account_id,filed_by,category,description,fine,created_at) VALUES(:t,:f,:c,:d,:n,:x) RETURNING id"), {'t': data.target_id, 'f': account.id, 'c': data.category, 'd': data.description, 'n': data.fine, 'x': now()}).first(); audit(db,account.id,"crime.offense",r[0] if r else None); db.commit(); return {"offense_id":r[0] if r else 0,"status":"open"}
    @router.post("/crime/confiscate")
    def confiscate(data:ConfiscateIn,account=Depends(current_account),db=Depends(db_dep)):
        if account.role not in ("owner","administrator","senior_admin") and not gang_for(db,account.id): raise HTTPException(403,"Officer required")
        r=db.execute(text("INSERT INTO v24_confiscations(account_id,officer_id,item_id,quantity,reason,created_at) VALUES(:t,:o,:i,:q,:r,:x) RETURNING id"), {'t': data.target_id, 'o': account.id, 'i': data.item_id, 'q': data.quantity, 'r': data.reason, 'x': now()}).first(); audit(db,account.id,"crime.confiscate",r[0] if r else None,data.item_id); db.commit(); return {"confiscation_id":r[0] if r else 0,"released":False}
    @router.get("/crime/cases")
    def cases(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v24_offenses WHERE account_id=:a OR filed_by=:a ORDER BY id DESC",a=account.id)]
    @router.put("/combat/loadout")
    def loadout(data:LoadoutIn,account=Depends(current_account),db=Depends(write_db_dep)):
        authority = require_weapon_authority(db, account, data.weapon_id)
        magazine_capacity = WEAPON_CAPACITY[data.weapon_id]
        if ((data.ammo is not None and data.ammo > magazine_capacity) or
                (data.reserve_ammo is not None and data.reserve_ammo > magazine_capacity * 4)):
            raise HTTPException(422, "كمية الذخيرة تتجاوز سعة مخزن السلاح")
        existing = one(db, "SELECT * FROM v24_loadouts WHERE account_id=:a", a=account.id)
        if existing:
            if str(existing["weapon_id"]) != data.weapon_id:
                raise HTTPException(409, "أفرغ السلاح الحالي وأعده إلى المستودع قبل اختيار سلاح آخر")
            db.execute(text("UPDATE v24_loadouts SET updated_at=:t WHERE account_id=:a"),
                {"t": now(), "a": account.id})
            ammo = int(existing["ammo"])
            reserve_ammo = int(existing["reserve_ammo"])
        else:
            if authority:
                issued = take_faction_ammo(db, account.id, authority,
                                           magazine_capacity + magazine_capacity * 4)
                if issued <= 0:
                    raise HTTPException(409, "لا توجد ذخيرة في مستودع الفصيل؛ استخدم زر جمع كل الذخيرة")
                ammo = min(magazine_capacity, issued)
                reserve_ammo = max(0, min(magazine_capacity * 4, issued - ammo))
                ammunition_source = "faction_armory"
            else:
                ammo = min(12, magazine_capacity)
                reserve_ammo = min(48, magazine_capacity * 4)
                ammunition_source = "server_issued_initial_loadout"
            db.execute(text("""INSERT INTO v24_loadouts
                (account_id,weapon_id,ammo,reserve_ammo,updated_at)
                VALUES(:a,:w,:m,:r,:t)"""),
                {"a": account.id, "w": data.weapon_id, "m": ammo,
                 "r": reserve_ammo, "t": now()})
        audit(db,account.id,"combat.loadout",None,data.weapon_id)
        db.commit()
        return {"weapon_id":data.weapon_id,"ammo":ammo,"reserve_ammo":reserve_ammo,
                "ammunition_source": ("faction_armory" if authority else "server_issued_initial_loadout")}
    @router.post("/combat/aim")
    def aim(data:AimIn,account=Depends(current_account),db=Depends(db_dep)):
        if data.target_id == account.id:
            raise HTTPException(400,"Invalid target")
        target = one(db, "SELECT id FROM accounts WHERE id=:target AND server_id=:server", target=data.target_id, server=account.server_id)
        if not target:
            raise HTTPException(404,"Target not found on this server")
        loadout_row = one(db, "SELECT * FROM v24_loadouts WHERE account_id=:a", a=account.id)
        if not loadout_row:
            raise HTTPException(409, "No authorized weapon loadout")
        require_weapon_authority(db, account, str(loadout_row["weapon_id"]))
        combat_distance = require_combat_range(account, data.target_id, str(loadout_row["weapon_id"]))
        medical_model = __import__('app.main',fromlist=['MedicalState']).MedicalState
        actor_medical = db.get(medical_model, account.id)
        if actor_medical and actor_medical.is_down:
            raise HTTPException(409, "لا يمكنك التصويب أثناء حالة السقوط الطبي")
        db.add(__import__('app.main',fromlist=['ZoneSecurityLog']).ZoneSecurityLog(actor_account_id=account.id,target_account_id=data.target_id,action="v24_"+data.action,decision="logged",reason="server combat intent"))
        db.commit()
        return {"authorized":True,"action":data.action,"weapon_id":str(loadout_row["weapon_id"]),"distance_m":round(combat_distance,1),"anti_cheat":"server_logged"}
    @router.post("/combat/fire")
    def fire(data:DamageIn,account=Depends(current_account),db=Depends(write_db_dep)):
        require_weapon_authority(db, account, data.weapon_id)
        if data.target_id == account.id:
            raise HTTPException(400,"Invalid target")
        target = one(db, "SELECT id FROM accounts WHERE id=:target AND server_id=:server", target=data.target_id, server=account.server_id)
        if not target:
            raise HTTPException(404,"Target not found on this server")
        loadout_row=one(db,"SELECT * FROM v24_loadouts WHERE account_id=:a",a=account.id)
        if not loadout_row or loadout_row["weapon_id"]!=data.weapon_id or int(loadout_row["ammo"])<1:
            raise HTTPException(409,"No authorized ammo or loadout")
        combat_distance = require_combat_range(account, data.target_id, data.weapon_id)
        medical_model = __import__('app.main',fromlist=['MedicalState']).MedicalState
        actor_medical = db.get(medical_model, account.id)
        if actor_medical and actor_medical.is_down:
            raise HTTPException(409, "لا يمكنك إطلاق النار أثناء حالة السقوط الطبي")
        # Create the target's health row atomically, then lock it before applying damage.
        db.execute(text("""INSERT INTO medical_states(account_id,health,is_down,updated_at)
            VALUES(:account,100,FALSE,:updated_at) ON CONFLICT(account_id) DO NOTHING"""),
            {"account": data.target_id, "updated_at": datetime.now(timezone.utc)})
        target_medical = db.query(medical_model).filter(
            medical_model.account_id == data.target_id
        ).with_for_update().first()
        if not target_medical:
            raise HTTPException(500, "Medical state could not be initialized")
        if target_medical.is_down:
            raise HTTPException(409, "اللاعب في حالة سقوط طبي؛ يجب أن يتولى الإسعاف علاجه")
        max_damage = WEAPON_DAMAGE[data.weapon_id]
        amount = min(data.amount, max_damage)
        consumed = db.execute(text("UPDATE v24_loadouts SET ammo=ammo-1,updated_at=:t WHERE account_id=:a AND weapon_id=:w AND ammo>0 RETURNING ammo"),
            {'t': now(), 'a': account.id, 'w': data.weapon_id}).first()
        if not consumed:
            db.rollback()
            raise HTTPException(409,"No ammunition remains")
        target_medical.health = max(0, int(target_medical.health) - amount)
        target_medical.is_down = target_medical.health == 0
        target_medical.updated_at = datetime.now(timezone.utc)
        if target_medical.is_down:
            main_module = __import__('app.main', fromlist=['MedicalDownTimer'])
            timer_model = main_module.MedicalDownTimer
            now_ts = int(time.time())
            timer = db.get(timer_model, data.target_id)
            if timer is None:
                db.add(timer_model(account_id=data.target_id, downed_at=now_ts,
                    death_at=now_ts + 40, state="waiting"))
            else:
                timer.downed_at = now_ts
                timer.death_at = now_ts + 40
                timer.ems_called_at = None
                timer.state = "waiting"
        db.execute(text("INSERT INTO v24_combat_events(actor_id,target_id,action,amount,reason,created_at) VALUES(:a,:t,'damage',:n,'server_weapon_cap',:x)"),
            {'a': account.id, 't': data.target_id, 'n': amount, 'x': now()})
        audit(db,account.id,"combat.fire",data.target_id,data.weapon_id)
        db.commit()
        return {"damage":amount,"ammo":int(consumed[0]),"target_id":data.target_id,
                "target_health":int(target_medical.health),"target_is_down":bool(target_medical.is_down),
                "distance_m":round(combat_distance,1),"clamped":amount!=data.amount}
    @router.post("/combat/reload")
    def reload(account=Depends(current_account),db=Depends(write_db_dep)):
        loadout_row=one(db,"SELECT * FROM v24_loadouts WHERE account_id=:a",a=account.id)
        if not loadout_row:
            raise HTTPException(404,"Loadout not found")
        weapon_id = str(loadout_row["weapon_id"])
        authority = require_weapon_authority(db, account, weapon_id)
        capacity = WEAPON_CAPACITY[weapon_id]
        if authority:
            reserve_limit = capacity * 4
            reserve_gap = max(0, reserve_limit - int(loadout_row["reserve_ammo"]))
            transferred = take_faction_ammo(db, account.id, authority, reserve_gap)
            if transferred:
                db.execute(text("""UPDATE v24_loadouts
                    SET reserve_ammo=reserve_ammo+:moved,updated_at=:t
                    WHERE account_id=:a AND weapon_id=:w"""),
                    {"moved": transferred, "t": now(), "a": account.id, "w": weapon_id})
        moved_expr = """CASE
            WHEN ammo >= :capacity OR reserve_ammo <= 0 THEN 0
            WHEN reserve_ammo < (:capacity - ammo) THEN reserve_ammo
            ELSE (:capacity - ammo) END"""
        result = db.execute(text(f"""UPDATE v24_loadouts
            SET ammo=ammo+({moved_expr}),
                reserve_ammo=reserve_ammo-({moved_expr}),
                updated_at=:t
            WHERE account_id=:a AND weapon_id=:w
            RETURNING ammo,reserve_ammo"""),
            {"capacity": capacity, "t": now(), "a": account.id, "w": weapon_id}).first()
        if not result:
            db.rollback()
            raise HTTPException(409, "Loadout changed; retry the reload")
        audit(db,account.id,"combat.reload",None,weapon_id)
        db.commit()
        return {"ammo":int(result[0]),"reserve_ammo":int(result[1]),
                "ammunition_source": "faction_armory" if authority else "server_reserve"}
    @router.post("/combat/revive")
    def revive(data:ReviveIn,account=Depends(current_account),db=Depends(db_dep)):
        if not is_staff(db,account.id,"judge") and not gang_for(db,account.id): raise HTTPException(403,"EMS or authorized staff required")
        db.add(__import__('app.main',fromlist=['MedicalState']).MedicalState(account_id=data.target_id,health=50,is_down=False)); audit(db,account.id,"combat.revive",data.target_id); db.commit(); return {"target_id":data.target_id,"health":50,"is_down":False}
    @router.post("/court/roles")
    def role(data:RoleIn,actor=Depends(admin_account),db=Depends(db_dep)):
        if not db.get(Account,data.account_id): raise HTTPException(404,"Account not found")
        db.execute(text("INSERT INTO v24_court_roles(account_id,role,license_no) VALUES(:a,:r,:l) ON CONFLICT(account_id) DO UPDATE SET role=:r,license_no=:l,active=1"), {'a': data.account_id, 'r': data.role, 'l': data.license_no}); audit(db,actor.id,"court.role",data.account_id,data.role); db.commit(); return {"success":True,"account_id":data.account_id,"role":data.role}
    @router.post("/court/cases")
    def file_v24_case(data:CourtFileIn,account=Depends(current_account),db=Depends(db_dep)):
        if not db.get(Account,data.defendant_id): raise HTTPException(404,"Defendant not found")
        if account.role not in ("owner","administrator","senior_admin") and not is_staff(db,account.id,"lawyer") and not gang_for(db,account.id): raise HTTPException(403,"Licensed lawyer, gang officer or admin required")
        row=CourtCase(defendant_id=data.defendant_id,filed_by=account.id,charge=data.charge.strip(),details=data.details.strip()); db.add(row); db.flush(); audit(db,account.id,"court.file",row.id,data.charge); db.commit(); return {"success":True,"case_id":row.id,"status":"pending"}
    @router.post("/court/cases/{case_id}/hearing")
    def hearing(case_id:int,data:HearingIn,account=Depends(current_account),db=Depends(db_dep)):
        if not is_staff(db,account.id,"judge"): raise HTTPException(403,"Judge required")
        if not db.get(CourtCase,case_id): raise HTTPException(404,"Case not found")
        r=db.execute(text("INSERT INTO v24_hearings(case_id,judge_id,lawyer_id,scheduled_at,notes) VALUES(:c,:j,:l,:s,:n) RETURNING id"), {'c': case_id, 'j': data.judge_id, 'l': data.lawyer_id, 's': data.scheduled_at, 'n': data.notes}).first(); audit(db,account.id,"court.hearing",case_id); db.commit(); return {"hearing_id":r[0] if r else 0,"status":"scheduled"}
    @router.post("/court/cases/{case_id}/sentence")
    def sentence(case_id:int,data:SentenceIn,account=Depends(current_account),db=Depends(db_dep)):
        if not is_staff(db,account.id,"judge"): raise HTTPException(403,"Judge required")
        case=db.get(CourtCase,case_id)
        if not case: raise HTTPException(404,"Case not found")
        case.status="closed"; case.fine=data.fine; case.jail_seconds=data.jail_seconds; db.execute(text("INSERT INTO v24_sentences(case_id,judge_id,verdict,fine,jail_seconds,created_at) VALUES(:c,:j,:v,:f,:s,:t)"), {'c': case_id, 'j': account.id, 'v': data.verdict, 'f': data.fine, 's': data.jail_seconds, 't': now()}); p=profile(db,case.defendant_id)
        if data.verdict=="guilty": p.jail_until=max(p.jail_until,now()+data.jail_seconds)
        audit(db,account.id,"court.sentence",case_id,data.verdict); db.commit(); return {"case_id":case_id,"verdict":data.verdict,"fine":data.fine,"jail_seconds":data.jail_seconds}
    @router.get("/court/records")
    def records(account=Depends(current_account),db=Depends(db_dep)):
        return {"cases":[dict(x) for x in many(db,"SELECT * FROM court_cases WHERE defendant_id=:a OR filed_by=:a ORDER BY id DESC",a=account.id)],"hearings":[dict(x) for x in many(db,"SELECT * FROM v24_hearings WHERE judge_id=:a OR lawyer_id=:a ORDER BY id DESC",a=account.id)],"sentences":[dict(x) for x in many(db,"SELECT s.* FROM v24_sentences s JOIN court_cases c ON c.id=s.case_id WHERE c.defendant_id=:a OR c.filed_by=:a",a=account.id)]}
    @router.get("/audit")
    def audit_log(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v24_audit WHERE account_id=:a ORDER BY id DESC LIMIT 200",a=account.id)]
    app.include_router(router)
