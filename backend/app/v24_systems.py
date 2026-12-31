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
    """CREATE TABLE IF NOT EXISTS v24_personal_loadouts (account_id INTEGER NOT NULL, weapon_id VARCHAR(40) NOT NULL, ammo INTEGER NOT NULL DEFAULT 0, reserve_ammo INTEGER NOT NULL DEFAULT 0, is_active INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL, PRIMARY KEY(account_id,weapon_id))""",
    """CREATE TABLE IF NOT EXISTS v24_faction_loadouts (account_id INTEGER NOT NULL, faction_id VARCHAR(32) NOT NULL, weapon_id VARCHAR(40) NOT NULL, ammo INTEGER NOT NULL DEFAULT 0, reserve_ammo INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL, PRIMARY KEY(account_id,faction_id))""",
    """CREATE TABLE IF NOT EXISTS v24_combat_events (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_id INTEGER NOT NULL, target_id INTEGER, action VARCHAR(32) NOT NULL, amount INTEGER NOT NULL DEFAULT 0, reason VARCHAR(240) NOT NULL, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_combat_aims (actor_id INTEGER PRIMARY KEY, target_id INTEGER NOT NULL, action VARCHAR(8) NOT NULL, aimed_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_combat_fire_limits (actor_id INTEGER PRIMARY KEY, next_fire_at REAL NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_armor_state (account_id INTEGER PRIMARY KEY, source_kind VARCHAR(16) NOT NULL, source_faction_id VARCHAR(32), item_id VARCHAR(48) NOT NULL, protection_percent INTEGER NOT NULL, durability INTEGER NOT NULL DEFAULT 100, updated_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_court_roles (account_id INTEGER PRIMARY KEY, role VARCHAR(16) NOT NULL, license_no VARCHAR(48) NOT NULL, active INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS v24_hearings (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL, judge_id INTEGER NOT NULL, lawyer_id INTEGER, scheduled_at INTEGER NOT NULL, status VARCHAR(16) NOT NULL DEFAULT 'scheduled', notes VARCHAR(1000) NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS v24_sentences (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id INTEGER NOT NULL, judge_id INTEGER NOT NULL, verdict VARCHAR(16) NOT NULL, fine INTEGER NOT NULL DEFAULT 0, jail_seconds INTEGER NOT NULL DEFAULT 0, served_seconds INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS v24_audit (id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL, operation VARCHAR(64) NOT NULL, entity_id INTEGER, payload VARCHAR(1000) NOT NULL DEFAULT '', created_at INTEGER NOT NULL)""",
    ]
    with engine.begin() as conn:
        for statement in statements: conn.execute(text(statement))
        aim_columns = {column["name"] for column in inspect(conn).get_columns("v24_combat_aims")}
        if "weapon_id" not in aim_columns:
            conn.execute(text("ALTER TABLE v24_combat_aims ADD COLUMN weapon_id VARCHAR(40) NOT NULL DEFAULT 'sidearm'"))
        member_columns = {column["name"] for column in inspect(conn).get_columns("v24_gang_members")}
        if "membership_generation" not in member_columns:
            conn.execute(text("ALTER TABLE v24_gang_members ADD COLUMN membership_generation INTEGER NOT NULL DEFAULT 1"))


def register_v24(app, engine, SessionLocal, Account, Profile, WalletTransaction, CourtCase, EvidenceRecord, current_account, db_dep, admin_account, serialized_write_db_dep=None):
    install(engine)
    router = APIRouter(prefix="/v24", tags=["V24 Crime and Justice"])
    combat_write_db_dep = serialized_write_db_dep or db_dep
    now = lambda: int(time.time())
    # Faction weapons consume only server-issued armory ammunition.
    FACTION_WEAPON_AMMO = {
        "taser": ("taser_cartridges", 6, 5),
        "pistol_standard": ("pistol_ammo", 12, 20),
        "smg_advanced": ("smg_ammo", 30, 12),
        "m4": ("m4_ammo", 30, 18),
        "akm": ("akm_ammo", 30, 20),
    }
    FACTION_ARMORY_GROUPS = ("police", "army", "republican_guard")
    def one(db, sql, **p): return db.execute(text(sql), p).mappings().first()
    def faction_weapon_access(db, aid, weapon_id):
        member = one(db, "SELECT faction_id,on_duty FROM faction_memberships WHERE account_id=:a", a=aid)
        if not member or member["faction_id"] not in FACTION_ARMORY_GROUPS or not bool(member["on_duty"]):
            raise HTTPException(403, "Active on-duty faction membership required")
        owned = one(db, """SELECT id FROM faction_armory_assets
            WHERE account_id=:a AND faction_id=:f AND item_id=:w AND asset_kind='weapon' AND quantity>0""",
            a=aid, f=member["faction_id"], w=weapon_id)
        if not owned:
            raise HTTPException(403, "This faction weapon has not been issued to your character")
        return member["faction_id"]
    def return_faction_magazine(db, aid, faction_id, weapon_id, amount):
        ammo_item = FACTION_WEAPON_AMMO.get(weapon_id)
        if not ammo_item or amount <= 0:
            return
        item_id = ammo_item[0]
        existing = one(db, """SELECT id FROM faction_armory_assets
            WHERE account_id=:a AND faction_id=:f AND item_id=:i AND asset_kind='ammunition'""",
            a=aid, f=faction_id, i=item_id)
        if existing:
            db.execute(text("UPDATE faction_armory_assets SET quantity=quantity+:q WHERE id=:id"),
                       {"q": amount, "id": existing["id"]})
        else:
            db.execute(text("""INSERT INTO faction_armory_assets
                (account_id,faction_id,item_id,asset_kind,quantity,armor_percent,issued_at)
                VALUES (:a,:f,:i,'ammunition',:q,0,:t)"""),
                {"a": aid, "f": faction_id, "i": item_id, "q": amount, "t": now()})
    COMBAT_RANGE_METERS = {
        "taser": 18.0, "pistol_standard": 35.0, "smg_advanced": 48.0,
        "m4": 95.0, "akm": 80.0, "sidearm": 35.0, "smg": 48.0,
        "nonlethal": 18.0, "pistol_heavy": 35.0, "pistol_compact": 30.0,
        "pistol_tactical": 38.0, "pistol_elite": 40.0, "uzi": 32.0,
    }
    PERSONAL_WEAPON_DAMAGE = {
        "sidearm": 20, "smg": 12, "nonlethal": 5,
        "pistol_standard": 20, "pistol_heavy": 28, "pistol_compact": 16,
        "pistol_tactical": 22, "pistol_elite": 24, "uzi": 10,
        "smg_advanced": 12, "m4": 18, "akm": 20,
    }
    PERSONAL_WEAPON_AMMO = {
        "pistol_standard": ("pistol", 12, (("ammo_pistol_60", 60), ("ammo_pistol_30", 30), ("ammo_pistol_15", 15))),
        "pistol_heavy": ("pistol", 12, (("ammo_pistol_60", 60), ("ammo_pistol_30", 30), ("ammo_pistol_15", 15))),
        "pistol_compact": ("pistol", 12, (("ammo_pistol_60", 60), ("ammo_pistol_30", 30), ("ammo_pistol_15", 15))),
        "pistol_tactical": ("pistol", 15, (("ammo_pistol_60", 60), ("ammo_pistol_30", 30), ("ammo_pistol_15", 15))),
        "pistol_elite": ("pistol", 15, (("ammo_pistol_60", 60), ("ammo_pistol_30", 30), ("ammo_pistol_15", 15))),
        "uzi": ("smg_uzi", 30, (("ammo_smg_120", 120), ("ammo_smg_60", 60), ("ammo_smg_30", 30))),
        "smg": ("smg_uzi", 30, (("ammo_smg_120", 120), ("ammo_smg_60", 60), ("ammo_smg_30", 30))),
        "smg_advanced": ("smg_uzi", 30, (("ammo_smg_120", 120), ("ammo_smg_60", 60), ("ammo_smg_30", 30))),
        "m4": ("akm_m4", 30, (("ammo_heavy_120", 120), ("ammo_heavy_60", 60), ("ammo_heavy_30", 30))),
        "akm": ("akm_m4", 30, (("ammo_heavy_120", 120), ("ammo_heavy_60", 60), ("ammo_heavy_30", 30))),
    }
    COMBAT_FIRE_INTERVAL = {
        "taser": 0.85, "pistol_standard": 0.32, "sidearm": 0.32,
        "pistol_heavy": 0.36, "pistol_compact": 0.28, "pistol_tactical": 0.30,
        "pistol_elite": 0.30, "smg": 0.105, "smg_advanced": 0.105,
        "uzi": 0.09, "m4": 0.115, "akm": 0.14, "nonlethal": 0.85,
    }
    def _position_age_seconds(value):
        if hasattr(value, "timestamp"):
            stamp = value
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            return time.time() - stamp.timestamp()
        try:
            stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            return time.time() - stamp.timestamp()
        except (TypeError, ValueError, OverflowError):
            return float("inf")
    def validate_combat_range(db, actor_id, target_id, weapon_id):
        rows = many(db, "SELECT account_id,x,y,z,updated_at FROM player_states WHERE account_id IN (:a,:t)",
                    a=actor_id, t=target_id)
        positions = {int(row["account_id"]): row for row in rows}
        actor_pos, target_pos = positions.get(actor_id), positions.get(target_id)
        if not actor_pos or not target_pos:
            raise HTTPException(409, "Live player positions are required before combat")
        if _position_age_seconds(actor_pos["updated_at"]) > 8.0 or _position_age_seconds(target_pos["updated_at"]) > 8.0:
            raise HTTPException(409, "Player position is stale; synchronize before firing")
        dx = float(actor_pos["x"]) - float(target_pos["x"])
        dy = float(actor_pos["y"]) - float(target_pos["y"])
        dz = float(actor_pos["z"]) - float(target_pos["z"])
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        limit = COMBAT_RANGE_METERS.get(weapon_id)
        if limit is None:
            raise HTTPException(400, "Unknown combat weapon")
        if distance > limit:
            raise HTTPException(403, "Target is outside this weapon's effective range")
        return round(distance, 2)
    def enforce_combat_fire_rate(db, actor_id, weapon_id):
        current = time.time()
        interval = COMBAT_FIRE_INTERVAL.get(weapon_id)
        if interval is None:
            raise HTTPException(400, "Unknown combat weapon")
        result = db.execute(text("""INSERT INTO v24_combat_fire_limits(actor_id,next_fire_at)
            VALUES(:a,:next)
            ON CONFLICT(actor_id) DO UPDATE SET next_fire_at=:next
            WHERE v24_combat_fire_limits.next_fire_at<=:current"""),
            {"a":actor_id,"next":current+interval,"current":current})
        if result.rowcount != 1:
            raise HTTPException(429, "Weapon fire rate limit reached")
    def apply_combat_damage(db, actor, target_id, amount):
        if target_id == actor.id:
            raise HTTPException(400, "You cannot damage yourself")
        target = db.get(Account, target_id)
        if not target or target.server_id != actor.server_id:
            raise HTTPException(404, "Target is not on your game server")
        state = one(db, "SELECT health,is_down FROM medical_states WHERE account_id=:a", a=target_id)
        health_before = int(state["health"]) if state else 100
        if state and bool(state["is_down"]):
            raise HTTPException(409, "Target is already down")
        armor = one(db, "SELECT * FROM v24_armor_state WHERE account_id=:a", a=target_id)
        armor_absorbed = 0
        armor_remaining = 0
        incoming = int(amount)
        if armor and int(armor["durability"]) > 0:
            requested_absorption = int(math.ceil(incoming * max(0, min(100, int(armor["protection_percent"]))) / 100.0))
            armor_absorbed = min(incoming, requested_absorption, int(armor["durability"]))
            armor_remaining = max(0, int(armor["durability"]) - armor_absorbed)
            if armor_remaining:
                db.execute(text("UPDATE v24_armor_state SET durability=:d,updated_at=:t WHERE account_id=:a"),
                           {"d":armor_remaining,"t":now(),"a":target_id})
            else:
                db.execute(text("DELETE FROM v24_armor_state WHERE account_id=:a"), {"a":target_id})
        health_damage = max(0, incoming - armor_absorbed)
        health_after = max(0, health_before - health_damage)
        is_down = health_after == 0
        if state:
            db.execute(text("""UPDATE medical_states SET health=:h,is_down=:d,updated_at=CURRENT_TIMESTAMP
                WHERE account_id=:a"""), {"h":health_after,"d":is_down,"a":target_id})
        else:
            db.execute(text("""INSERT INTO medical_states(account_id,health,is_down,updated_at)
                VALUES(:a,:h,:d,CURRENT_TIMESTAMP)"""), {"a":target_id,"h":health_after,"d":is_down})
        return {"health":health_after,"is_down":is_down,"damage_applied":health_damage,
                "armor_absorbed":armor_absorbed,"armor_remaining":armor_remaining}
    def many(db, sql, **p): return db.execute(text(sql), p).mappings().all()
    def audit(db, aid, op, eid=None, payload=""):
        db.execute(text("INSERT INTO v24_audit(account_id,operation,entity_id,payload,created_at) VALUES (:a,:o,:e,:p,:t)"), {"a":aid,"o":op,"e":eid,"p":payload[:1000],"t":now()})
    def profile(db, aid):
        p = db.get(Profile, aid)
        if not p: raise HTTPException(404, "Profile not found")
        return p
    def require_same_server_target(db, server_id, target_id):
        target = one(db, "SELECT id FROM accounts WHERE id=:target AND server_id=:server",
                     target=target_id, server=server_id)
        if not target:
            raise HTTPException(404, "Player not found on this server")
        return target
    def gang_for(db, aid):
        return one(db, """SELECT g.*,m.rank FROM v24_gang_members m
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:a AND m.active=1
              AND member_account.server_id=gang_owner.server_id""", a=aid)
    def require_gang(db, aid, ranks=()):
        g = gang_for(db, aid)
        if not g: raise HTTPException(403, "Gang membership required")
        if ranks and g["rank"] not in ranks: raise HTTPException(403, "Gang rank required")
        return g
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
    class LoadoutIn(BaseModel): weapon_id:str=Field(min_length=2,max_length=40); ammo:int=Field(default=12,ge=0,le=200); reserve_ammo:int=Field(default=48,ge=0,le=1000)
    class ArmorEquipIn(BaseModel): item_id:str=Field(min_length=3,max_length=48)
    class AimIn(BaseModel): target_id:int=Field(gt=0); action:str=Field(pattern="^(aim|fire)$"); weapon_id:str=Field(default="sidearm",max_length=40)
    class DamageIn(BaseModel): target_id:int=Field(gt=0); amount:int=Field(gt=0,le=200); weapon_id:str=Field(default="sidearm",max_length=40)
    class ReviveIn(BaseModel): target_id:int=Field(gt=0)
    class RoleIn(BaseModel): account_id:int=Field(gt=0); role:str=Field(pattern="^(judge|lawyer)$"); license_no:str=Field(min_length=3,max_length=48)
    class CourtFileIn(BaseModel): defendant_id:int=Field(gt=0); charge:str=Field(min_length=3,max_length=160); details:str=Field(min_length=5,max_length=2000)
    class HearingIn(BaseModel): judge_id:int=Field(gt=0); lawyer_id:Optional[int]=Field(default=None,gt=0); scheduled_at:int=Field(gt=0); notes:str=Field(default="",max_length=1000)
    class SentenceIn(BaseModel): verdict:str=Field(pattern="^(guilty|not_guilty|dismissed)$"); fine:int=Field(default=0,ge=0,le=1000000); jail_seconds:int=Field(default=0,ge=0,le=2592000)
    def is_staff(db, aid, role): return bool(one(db,"SELECT 1 FROM v24_court_roles WHERE account_id=:a AND role=:r AND active=1",a=aid,r=role))
    @router.get("/catalog")
    def catalog(): return {"version":"V24","gang_ranks":["leader","deputy","officer","member"],"crime_risks":[1,2,3,4,5],"weapons":{"sidearm":{"magazine":12,"damage":20},"smg":{"magazine":30,"damage":12},"nonlethal":{"magazine":6,"damage":5}},"justice_roles":["judge","lawyer"]}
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
        g=require_gang(db,account.id); members=many(db,"""SELECT m.account_id,m.rank,m.joined_at FROM v24_gang_members m
            JOIN accounts member_account ON member_account.id=m.account_id
            WHERE m.gang_id=:g AND m.active=1 AND member_account.server_id=:server
            ORDER BY CASE m.rank WHEN 'leader' THEN 0 WHEN 'deputy' THEN 1 ELSE 2 END""",
            g=g["id"],server=account.server_id)
        return {"gang":dict(g),"members":[dict(x) for x in members],"ledger":[dict(x) for x in many(db,"SELECT delta,reason,created_at FROM v24_gang_ledger WHERE gang_id=:g ORDER BY id DESC LIMIT 50",g=g["id"])]}
    @router.post("/gangs/invites")
    def invite(data:InviteIn,account=Depends(current_account),db=Depends(db_dep)):
        # V80 replaces this legacy route with duplicate-safe, audited invitation handling.
        raise HTTPException(410, "Use the V80 gang invitation endpoint")
    @router.get("/gangs/invites")
    def invites(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"""SELECT i.* FROM v24_gang_invites i
        JOIN v24_gangs g ON g.id=i.gang_id JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
        WHERE i.invitee_id=:a AND i.status='pending' AND i.expires_at>:t
          AND gang_owner.server_id=:server""",a=account.id,t=now(),server=account.server_id)]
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
        if data.crime_id is not None:
            crime = one(db,"SELECT id FROM v24_crimes WHERE id=:crime AND account_id=:actor",
                        crime=data.crime_id,actor=account.id)
            if not crime: raise HTTPException(404,"Crime record not found for this account")
        digest=secrets.token_hex(32); r=db.execute(text("INSERT INTO v24_evidence(owner_account_id,crime_id,evidence_type,hash,description,created_at) VALUES(:a,:c,:e,:h,:d,:t) RETURNING id"), {'a': account.id, 'c': data.crime_id, 'e': data.evidence_type, 'h': digest, 'd': data.description, 't': now()}).first(); audit(db,account.id,"crime.evidence",r[0] if r else None,digest); db.commit(); return {"evidence_id":r[0] if r else 0,"hash":digest,"chain_status":"sealed"}
    @router.post("/crime/reports")
    def report(data:ReportIn,account=Depends(current_account),db=Depends(db_dep)):
        if data.target_id is not None: require_same_server_target(db,account.server_id,data.target_id)
        if data.crime_id is not None and not one(db,"SELECT id FROM v24_crimes WHERE id=:crime AND account_id=:actor",crime=data.crime_id,actor=account.id):
            raise HTTPException(404,"Crime record not found for this account")
        r=db.execute(text("INSERT INTO v24_reports(reporter_id,target_id,crime_id,description,created_at) VALUES(:a,:u,:c,:d,:x) RETURNING id"), {'a': account.id, 'u': data.target_id, 'c': data.crime_id, 'd': data.description, 'x': now()}).first(); audit(db,account.id,"crime.report",r[0] if r else None); db.commit(); return {"report_id":r[0] if r else 0,"status":"open"}
    @router.get("/crime/reports")
    def reports(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"""SELECT r.* FROM v24_reports r
        JOIN accounts reporter ON reporter.id=r.reporter_id
        LEFT JOIN accounts target ON target.id=r.target_id
        WHERE (r.reporter_id=:a OR r.target_id=:a)
          AND reporter.server_id=:server
          AND (target.id IS NULL OR target.server_id=:server)
        ORDER BY r.id DESC""",a=account.id,server=account.server_id)]
    @router.post("/crime/offenses")
    def offense(data:OffenseIn,account=Depends(current_account),db=Depends(db_dep)):
        g=gang_for(db,account.id); if_staff=account.role in ("owner","administrator","senior_admin") or (g and g["rank"] in ("leader","deputy"))
        if not if_staff: raise HTTPException(403,"Law enforcement or admin required")
        require_same_server_target(db,account.server_id,data.target_id)
        r=db.execute(text("INSERT INTO v24_offenses(account_id,filed_by,category,description,fine,created_at) VALUES(:t,:f,:c,:d,:n,:x) RETURNING id"), {'t': data.target_id, 'f': account.id, 'c': data.category, 'd': data.description, 'n': data.fine, 'x': now()}).first(); audit(db,account.id,"crime.offense",r[0] if r else None); db.commit(); return {"offense_id":r[0] if r else 0,"status":"open"}
    @router.post("/crime/confiscate")
    def confiscate(data:ConfiscateIn,account=Depends(current_account),db=Depends(db_dep)):
        if account.role not in ("owner","administrator","senior_admin") and not gang_for(db,account.id): raise HTTPException(403,"Officer required")
        require_same_server_target(db,account.server_id,data.target_id)
        r=db.execute(text("INSERT INTO v24_confiscations(account_id,officer_id,item_id,quantity,reason,created_at) VALUES(:t,:o,:i,:q,:r,:x) RETURNING id"), {'t': data.target_id, 'o': account.id, 'i': data.item_id, 'q': data.quantity, 'r': data.reason, 'x': now()}).first(); audit(db,account.id,"crime.confiscate",r[0] if r else None,data.item_id); db.commit(); return {"confiscation_id":r[0] if r else 0,"released":False}
    @router.get("/crime/cases")
    def cases(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"""SELECT o.* FROM v24_offenses o
        JOIN accounts target ON target.id=o.account_id
        JOIN accounts filer ON filer.id=o.filed_by
        WHERE (o.account_id=:a OR o.filed_by=:a)
          AND target.server_id=:server AND filer.server_id=:server
        ORDER BY o.id DESC""",a=account.id,server=account.server_id)]
    @router.put("/combat/loadout")
    def loadout(data:LoadoutIn,account=Depends(current_account),db=Depends(combat_write_db_dep)):
        faction_id = None
        if data.weapon_id in FACTION_WEAPON_AMMO:
            try:
                faction_id = faction_weapon_access(db, account.id, data.weapon_id)
            except HTTPException:
                faction_id = None
        if faction_id:
            db.execute(text("UPDATE v24_personal_loadouts SET is_active=0 WHERE account_id=:a"), {"a":account.id})
            current = one(db, "SELECT weapon_id,ammo FROM v24_faction_loadouts WHERE account_id=:a AND faction_id=:f", a=account.id, f=faction_id)
            if current and current["weapon_id"] == data.weapon_id:
                reserve = one(db, """SELECT quantity FROM faction_armory_assets
                    WHERE account_id=:a AND faction_id=:f AND item_id=:i AND asset_kind='ammunition'""",
                    a=account.id, f=faction_id, i=FACTION_WEAPON_AMMO[data.weapon_id][0])
                db.commit()
                return {"weapon_id":data.weapon_id,"ammo":int(current["ammo"]),
                        "reserve_ammo":int(reserve["quantity"]) if reserve else 0,"source_kind":"faction"}
            if current and current["weapon_id"] in FACTION_WEAPON_AMMO:
                old_weapon_owned = one(db, """SELECT id FROM faction_armory_assets
                    WHERE account_id=:a AND faction_id=:f AND item_id=:w AND asset_kind='weapon' AND quantity>0""",
                    a=account.id, f=faction_id, w=current["weapon_id"])
                if old_weapon_owned:
                    return_faction_magazine(db, account.id, faction_id, current["weapon_id"], int(current["ammo"]))
            ammo_item, capacity, _damage = FACTION_WEAPON_AMMO[data.weapon_id]
            pool = one(db, """SELECT id,quantity FROM faction_armory_assets
                WHERE account_id=:a AND faction_id=:f AND item_id=:i AND asset_kind='ammunition'""",
                a=account.id, f=faction_id, i=ammo_item)
            available = int(pool["quantity"]) if pool else 0
            loaded = min(capacity, available)
            if loaded:
                changed = db.execute(text("""UPDATE faction_armory_assets SET quantity=quantity-:q
                    WHERE id=:id AND quantity>=:q"""), {"q":loaded,"id":pool["id"]})
                if changed.rowcount != 1:
                    db.rollback()
                    raise HTTPException(409, "Faction ammunition changed; refresh your inventory")
            reserve = available - loaded
            db.execute(text("""INSERT INTO v24_faction_loadouts(account_id,faction_id,weapon_id,ammo,reserve_ammo,updated_at)
                VALUES(:a,:f,:w,:m,:r,:t)
                ON CONFLICT(account_id,faction_id) DO UPDATE SET weapon_id=:w,ammo=:m,reserve_ammo=:r,updated_at=:t"""),
                {"a":account.id,"f":faction_id,"w":data.weapon_id,"m":loaded,"r":reserve,"t":now()})
            audit(db,account.id,"combat.loadout",None,"faction:"+data.weapon_id)
            db.commit()
            return {"weapon_id":data.weapon_id,"ammo":loaded,"reserve_ammo":reserve,"source_kind":"faction"}
        # Personal store weapons are permanent inventory assets; the client cannot choose ammo.
        if data.weapon_id == "sidearm":
            db.execute(text("UPDATE v24_personal_loadouts SET is_active=0 WHERE account_id=:a"), {"a":account.id})
            current = one(db, "SELECT weapon_id,ammo,reserve_ammo FROM v24_loadouts WHERE account_id=:a", a=account.id)
            if current:
                if current["weapon_id"] != data.weapon_id:
                    raise HTTPException(403, "You do not own this personal weapon")
                db.commit()
                return {"weapon_id":current["weapon_id"],"ammo":int(current["ammo"]),
                        "reserve_ammo":int(current["reserve_ammo"]),"source_kind":"personal"}
            starter_ammo, starter_reserve = 12, 48
            db.execute(text("""INSERT INTO v24_loadouts(account_id,weapon_id,ammo,reserve_ammo,updated_at)
                VALUES(:a,'sidearm',:m,:r,:t)"""),
                {"a":account.id,"m":starter_ammo,"r":starter_reserve,"t":now()})
            audit(db,account.id,"combat.loadout",None,"starter:sidearm")
            db.commit()
            return {"weapon_id":"sidearm","ammo":starter_ammo,"reserve_ammo":starter_reserve,"source_kind":"personal"}
        if data.weapon_id not in PERSONAL_WEAPON_AMMO or data.weapon_id not in PERSONAL_WEAPON_DAMAGE:
            raise HTTPException(403, "Personal weapon must be acquired through the verified weapon inventory")
        owned = one(db, """SELECT id FROM player_inventory
            WHERE account_id=:a AND item_id=:w AND quantity>0""", a=account.id, w=data.weapon_id)
        if not owned:
            raise HTTPException(403, "You do not own this personal weapon")
        db.execute(text("UPDATE v24_personal_loadouts SET is_active=0 WHERE account_id=:a"), {"a":account.id})
        current = one(db, "SELECT weapon_id,ammo,reserve_ammo FROM v24_personal_loadouts WHERE account_id=:a AND weapon_id=:w",
                      a=account.id, w=data.weapon_id)
        if current:
            db.execute(text("UPDATE v24_personal_loadouts SET is_active=1,updated_at=:t WHERE account_id=:a AND weapon_id=:w"),
                       {"t":now(),"a":account.id,"w":data.weapon_id})
            ammo, reserve = int(current["ammo"]), int(current["reserve_ammo"])
        else:
            db.execute(text("""INSERT INTO v24_personal_loadouts(account_id,weapon_id,ammo,reserve_ammo,is_active,updated_at)
                VALUES(:a,:w,0,0,1,:t)"""), {"a":account.id,"w":data.weapon_id,"t":now()})
            ammo, reserve = 0, 0
        audit(db,account.id,"combat.loadout",None,"personal:"+data.weapon_id)
        db.commit()
        return {"weapon_id":data.weapon_id,"ammo":ammo,"reserve_ammo":reserve,"source_kind":"personal"}
    @router.post("/combat/armor/equip")
    def equip_armor(data:ArmorEquipIn,account=Depends(current_account),db=Depends(combat_write_db_dep)):
        if one(db, "SELECT account_id FROM v24_armor_state WHERE account_id=:a", a=account.id):
            raise HTTPException(409, "Remove or exhaust your current armor before equipping another")
        faction_member = one(db, "SELECT faction_id,on_duty FROM faction_memberships WHERE account_id=:a", a=account.id)
        faction_asset = None
        if faction_member and faction_member["faction_id"] in FACTION_ARMORY_GROUPS and bool(faction_member["on_duty"]):
            faction_asset = one(db, """SELECT id,quantity,armor_percent FROM faction_armory_assets
                WHERE account_id=:a AND faction_id=:f AND item_id=:i AND asset_kind='armor' AND quantity>0""",
                a=account.id, f=faction_member["faction_id"], i=data.item_id)
        if faction_asset:
            protection = max(1, min(100, int(faction_asset["armor_percent"])))
            changed = db.execute(text("UPDATE faction_armory_assets SET quantity=quantity-1 WHERE id=:id AND quantity>0"),
                                 {"id":faction_asset["id"]})
            if changed.rowcount != 1:
                db.rollback()
                raise HTTPException(409, "Faction armor inventory changed; retry")
            source_kind, faction_id = "faction", faction_member["faction_id"]
        else:
            personal_protection = {"armor_light":50,"armor_medium":75}.get(data.item_id)
            if personal_protection is None:
                raise HTTPException(404, "Armor item is not available in your inventory")
            personal = one(db, "SELECT id,quantity FROM player_inventory WHERE account_id=:a AND item_id=:i AND quantity>0",
                           a=account.id, i=data.item_id)
            if not personal:
                raise HTTPException(403, "You do not own this armor")
            changed = db.execute(text("UPDATE player_inventory SET quantity=quantity-1 WHERE id=:id AND quantity>0"),
                                 {"id":personal["id"]})
            if changed.rowcount != 1:
                db.rollback()
                raise HTTPException(409, "Personal armor inventory changed; retry")
            protection, source_kind, faction_id = personal_protection, "personal", None
        db.execute(text("""INSERT INTO v24_armor_state(account_id,source_kind,source_faction_id,item_id,protection_percent,durability,updated_at)
            VALUES(:a,:s,:f,:i,:p,100,:t)"""),
            {"a":account.id,"s":source_kind,"f":faction_id,"i":data.item_id,"p":protection,"t":now()})
        audit(db,account.id,"combat.armor.equip",None,data.item_id)
        db.commit()
        return {"equipped":True,"item_id":data.item_id,"protection_percent":protection,"durability":100,"source":source_kind}
    @router.get("/combat/armor")
    def armor_status(account=Depends(current_account),db=Depends(db_dep)):
        armor = one(db, "SELECT item_id,protection_percent,durability,source_kind FROM v24_armor_state WHERE account_id=:a", a=account.id)
        return {"equipped":bool(armor),"armor":dict(armor) if armor else None}
    @router.delete("/combat/armor")
    def unequip_armor(account=Depends(current_account),db=Depends(combat_write_db_dep)):
        armor = one(db, "SELECT * FROM v24_armor_state WHERE account_id=:a", a=account.id)
        if not armor:
            raise HTTPException(404, "No armor is equipped")
        returned_to_inventory = False
        if armor["source_kind"] == "personal":
            personal = one(db, "SELECT id FROM player_inventory WHERE account_id=:a AND item_id=:i",
                           a=account.id, i=armor["item_id"])
            if personal:
                db.execute(text("UPDATE player_inventory SET quantity=quantity+1 WHERE id=:id"), {"id":personal["id"]})
            else:
                db.execute(text("INSERT INTO player_inventory(account_id,item_id,quantity) VALUES(:a,:i,1)"),
                           {"a":account.id,"i":armor["item_id"]})
            returned_to_inventory = True
        elif armor["source_kind"] == "faction":
            member = one(db, "SELECT faction_id FROM faction_memberships WHERE account_id=:a", a=account.id)
            if member and member["faction_id"] == armor["source_faction_id"]:
                existing = one(db, """SELECT id FROM faction_armory_assets
                    WHERE account_id=:a AND faction_id=:f AND item_id=:i AND asset_kind='armor'""",
                    a=account.id, f=member["faction_id"], i=armor["item_id"])
                if existing:
                    db.execute(text("UPDATE faction_armory_assets SET quantity=quantity+1 WHERE id=:id"),
                               {"id":existing["id"]})
                else:
                    db.execute(text("""INSERT INTO faction_armory_assets
                        (account_id,faction_id,item_id,asset_kind,quantity,armor_percent,issued_at)
                        VALUES(:a,:f,:i,'armor',1,:p,:t)"""),
                        {"a":account.id,"f":member["faction_id"],"i":armor["item_id"],
                         "p":armor["protection_percent"],"t":now()})
                returned_to_inventory = True
        db.execute(text("DELETE FROM v24_armor_state WHERE account_id=:a"), {"a":account.id})
        audit(db,account.id,"combat.armor.unequip",None,armor["item_id"])
        db.commit()
        return {"equipped":False,"returned_to_inventory":returned_to_inventory,"item_id":armor["item_id"]}
    @router.post("/combat/aim")
    def aim(data:AimIn,account=Depends(current_account),db=Depends(combat_write_db_dep)):
        target = db.get(Account, data.target_id)
        if data.target_id == account.id or not target:
            raise HTTPException(400, "Invalid target")
        if target.server_id != account.server_id:
            raise HTTPException(404, "Target is not on your game server")
        if data.action == "aim":
            validate_combat_range(db, account.id, data.target_id, data.weapon_id)
            db.execute(text("""INSERT INTO v24_combat_aims(actor_id,target_id,action,weapon_id,aimed_at)
                VALUES(:a,:t,'aim',:w,:n)
                ON CONFLICT(actor_id) DO UPDATE SET target_id=:t,action='aim',weapon_id=:w,aimed_at=:n"""),
                {"a":account.id,"t":data.target_id,"w":data.weapon_id,"n":now()})
        else:
            db.execute(text("DELETE FROM v24_combat_aims WHERE actor_id=:a"), {"a":account.id})
        db.add(__import__('app.main',fromlist=['ZoneSecurityLog']).ZoneSecurityLog(actor_account_id=account.id,target_account_id=data.target_id,action="v24_"+data.action,decision="logged",reason="server combat intent"))
        db.commit()
        return {"authorized":True,"action":data.action,"target_id":data.target_id,"anti_cheat":"recent_server_aim_required"}
    @router.post("/combat/fire")
    def fire(data:DamageIn,account=Depends(current_account),db=Depends(combat_write_db_dep)):
        recent_aim = one(db, "SELECT target_id,action,weapon_id,aimed_at FROM v24_combat_aims WHERE actor_id=:a", a=account.id)
        if (not recent_aim or int(recent_aim["target_id"]) != data.target_id
                or str(recent_aim["action"]) != "aim"
                or str(recent_aim["weapon_id"]) != data.weapon_id
                or now() - int(recent_aim["aimed_at"]) > 5):
            raise HTTPException(409, "Aim at the same target with the selected weapon before firing")
        distance = validate_combat_range(db, account.id, data.target_id, data.weapon_id)
        enforce_combat_fire_rate(db, account.id, data.weapon_id)
        personal_current = one(db, """SELECT * FROM v24_personal_loadouts
            WHERE account_id=:a AND weapon_id=:w AND is_active=1""", a=account.id, w=data.weapon_id)
        if personal_current:
            owned_personal = one(db, """SELECT id FROM player_inventory
                WHERE account_id=:a AND item_id=:w AND quantity>0""", a=account.id, w=data.weapon_id)
            if not owned_personal:
                raise HTTPException(403, "Personal weapon is no longer in your inventory")
        faction_id = None
        if data.weapon_id in FACTION_WEAPON_AMMO and not personal_current:
            try:
                faction_id = faction_weapon_access(db, account.id, data.weapon_id)
            except HTTPException:
                faction_id = None
        if faction_id:
            l = one(db, "SELECT * FROM v24_faction_loadouts WHERE account_id=:a AND faction_id=:f", a=account.id, f=faction_id)
            if not l or l["weapon_id"]!=data.weapon_id or l["ammo"]<1:
                raise HTTPException(409,"No authorized faction magazine or loadout")
            amount = FACTION_WEAPON_AMMO[data.weapon_id][2]
            changed = db.execute(text("""UPDATE v24_faction_loadouts SET ammo=ammo-1,updated_at=:t
                WHERE account_id=:a AND faction_id=:f AND weapon_id=:w AND ammo>0"""),
                {"t":now(),"a":account.id,"f":faction_id,"w":data.weapon_id})
            if changed.rowcount != 1:
                db.rollback()
                raise HTTPException(409, "Magazine is empty; reload your weapon")
            ammo_left = int(l["ammo"]) - 1
            clamped = data.amount != amount
        else:
            amount = PERSONAL_WEAPON_DAMAGE.get(data.weapon_id)
            if amount is None:
                raise HTTPException(400, "Unknown or unsupported personal weapon")
            if data.weapon_id == "sidearm":
                l = one(db,"SELECT * FROM v24_loadouts WHERE account_id=:a",a=account.id)
                update_sql = "UPDATE v24_loadouts SET ammo=ammo-1,updated_at=:t WHERE account_id=:a AND weapon_id=:w AND ammo>0"
            else:
                l = personal_current
                update_sql = "UPDATE v24_personal_loadouts SET ammo=ammo-1,updated_at=:t WHERE account_id=:a AND weapon_id=:w AND is_active=1 AND ammo>0"
            if not l or l["weapon_id"]!=data.weapon_id or l["ammo"]<1:
                raise HTTPException(409,"No authorized ammo or loadout")
            changed = db.execute(text(update_sql), {"t":now(),"a":account.id,"w":data.weapon_id})
            if changed.rowcount != 1:
                db.rollback()
                raise HTTPException(409, "Magazine is empty; reload your weapon")
            ammo_left = int(l["ammo"]) - 1
            clamped = amount != data.amount
        target_state = apply_combat_damage(db, account, data.target_id, amount)
        db.execute(text("DELETE FROM v24_combat_aims WHERE actor_id=:a"), {"a":account.id})
        db.execute(text("INSERT INTO v24_combat_events(actor_id,target_id,action,amount,reason,created_at) VALUES(:a,:t,'damage',:n,'server_clamped',:x)"), {'a': account.id, 't': data.target_id, 'n': amount, 'x': now()})
        audit(db,account.id,"combat.fire",data.target_id,data.weapon_id)
        db.commit()
        return {"damage":amount,"health_damage":target_state["damage_applied"],"armor_absorbed":target_state["armor_absorbed"],"armor_remaining":target_state["armor_remaining"],"ammo":ammo_left,"target_id":data.target_id,"target_health":target_state["health"],"target_is_down":target_state["is_down"],"distance_meters":distance,"clamped":clamped}
    @router.post("/combat/reload")
    def reload(account=Depends(current_account),db=Depends(combat_write_db_dep)):
        personal = one(db, """SELECT * FROM v24_personal_loadouts
            WHERE account_id=:a AND is_active=1""", a=account.id)
        if personal:
            weapon_id = str(personal["weapon_id"])
            ammo_config = PERSONAL_WEAPON_AMMO.get(weapon_id)
            if not ammo_config:
                raise HTTPException(409, "Personal weapon ammunition profile is missing")
            _weapon_class, capacity, ammo_packs = ammo_config
            need = max(0, int(capacity) - int(personal["ammo"]))
            if need <= 0:
                raise HTTPException(409, "Personal magazine is already full")
            reserve = int(personal["reserve_ammo"])
            if reserve <= 0:
                for ammo_item, pack_rounds in ammo_packs:
                    pack = one(db, """SELECT id,quantity FROM player_inventory
                        WHERE account_id=:a AND item_id=:i AND quantity>0""", a=account.id, i=ammo_item)
                    if not pack:
                        continue
                    changed = db.execute(text("""UPDATE player_inventory SET quantity=quantity-1
                        WHERE id=:id AND quantity>0"""), {"id":pack["id"]})
                    if changed.rowcount != 1:
                        db.rollback()
                        raise HTTPException(409, "Personal ammunition inventory changed; retry reload")
                    reserve = int(pack_rounds)
                    break
            moved = min(need, reserve)
            if moved <= 0:
                raise HTTPException(409, "No compatible personal ammunition is available")
            remaining = reserve - moved
            db.execute(text("""UPDATE v24_personal_loadouts SET ammo=ammo+:m,reserve_ammo=:r,updated_at=:t
                WHERE account_id=:a AND weapon_id=:w AND is_active=1"""),
                {"m":moved,"r":remaining,"t":now(),"a":account.id,"w":weapon_id})
            audit(db,account.id,"combat.reload",None,"personal:"+weapon_id)
            db.commit()
            return {"ammo":int(personal["ammo"])+moved,"reserve_ammo":remaining,"loaded":moved,"source_kind":"personal"}
        member = one(db, "SELECT faction_id,on_duty FROM faction_memberships WHERE account_id=:a", a=account.id)
        faction_loadout = None
        if member and member["faction_id"] in FACTION_ARMORY_GROUPS and bool(member["on_duty"]):
            faction_loadout = one(db, "SELECT * FROM v24_faction_loadouts WHERE account_id=:a AND faction_id=:f",
                                  a=account.id, f=member["faction_id"])
        if faction_loadout and faction_loadout["weapon_id"] in FACTION_WEAPON_AMMO:
            try:
                faction_id = faction_weapon_access(db, account.id, faction_loadout["weapon_id"])
            except HTTPException:
                faction_id = None
            if faction_id:
                l = faction_loadout
                ammo_item, cap, _damage = FACTION_WEAPON_AMMO[l["weapon_id"]]
                pool = one(db, """SELECT id,quantity FROM faction_armory_assets
                    WHERE account_id=:a AND faction_id=:f AND item_id=:i AND asset_kind='ammunition'""",
                    a=account.id, f=faction_id, i=ammo_item)
                available = int(pool["quantity"]) if pool else 0
                moved = min(max(0, cap-int(l["ammo"])), available)
                if moved:
                    changed = db.execute(text("""UPDATE faction_armory_assets SET quantity=quantity-:q
                        WHERE id=:id AND quantity>=:q"""), {"q":moved,"id":pool["id"]})
                    if changed.rowcount != 1:
                        db.rollback()
                        raise HTTPException(409, "Faction ammunition changed; retry reload")
                remaining = available - moved
                db.execute(text("""UPDATE v24_faction_loadouts SET ammo=ammo+:m,reserve_ammo=:r,updated_at=:t
                    WHERE account_id=:a AND faction_id=:f AND weapon_id=:w"""),
                    {"m":moved,"r":remaining,"t":now(),"a":account.id,"f":faction_id,"w":l["weapon_id"]})
                audit(db,account.id,"combat.reload",None,"faction:"+l["weapon_id"])
                db.commit()
                return {"ammo":int(l["ammo"])+moved,"reserve_ammo":remaining,"loaded":moved,"source_kind":"faction"}
        l=one(db,"SELECT * FROM v24_loadouts WHERE account_id=:a",a=account.id)
        if not l: raise HTTPException(404,"Loadout not found")
        cap=30 if l["weapon_id"] in ("smg", "uzi") else 12
        need=max(0,cap-int(l["ammo"]))
        moved=min(need,int(l["reserve_ammo"]))
        if moved <= 0:
            raise HTTPException(409,"No reserve ammunition available")
        db.execute(text("UPDATE v24_loadouts SET ammo=ammo+:m,reserve_ammo=reserve_ammo-:m,updated_at=:t WHERE account_id=:a"),
                   {'m': moved, 't': now(), 'a': account.id})
        audit(db,account.id,"combat.reload")
        db.commit()
        return {"ammo":int(l["ammo"])+moved,"reserve_ammo":int(l["reserve_ammo"])-moved,"source_kind":"personal"}
    @router.post("/combat/revive")
    def revive(data:ReviveIn,account=Depends(current_account),db=Depends(combat_write_db_dep)):
        # Revival is an EMS duty action; gang membership or a court role never grants medical authority.
        medic = one(db, "SELECT faction_id,rank,on_duty FROM faction_memberships WHERE account_id=:a", a=account.id)
        if not medic or medic["faction_id"] != "ems" or not bool(medic["on_duty"]):
            raise HTTPException(403, "Active EMS duty required")
        if int(medic["rank"] or 1) < 6:
            raise HTTPException(403, "Advanced resuscitation starts at EMS public rank 5")
        if data.target_id == account.id:
            raise HTTPException(400, "A medic cannot revive themselves")
        target = db.get(Account, data.target_id)
        if not target:
            raise HTTPException(404, "Patient not found")
        if getattr(target, "server_id", None) != getattr(account, "server_id", None):
            raise HTTPException(403, "Patient must be on your server")
        # Require fresh server-recorded positions and physical proximity; matching server IDs alone is insufficient.
        live_positions = many(db, "SELECT account_id,x,y,z,updated_at FROM player_states WHERE account_id IN (:a,:t)",
                              a=account.id, t=data.target_id)
        positions = {int(row["account_id"]): row for row in live_positions}
        medic_pos, patient_pos = positions.get(account.id), positions.get(data.target_id)
        if not medic_pos or not patient_pos:
            raise HTTPException(409, "Live medic and patient positions are required")
        if _position_age_seconds(medic_pos["updated_at"]) > 8.0 or _position_age_seconds(patient_pos["updated_at"]) > 8.0:
            raise HTTPException(409, "Medic or patient position is stale")
        dx = float(medic_pos["x"]) - float(patient_pos["x"])
        dy = float(medic_pos["y"]) - float(patient_pos["y"])
        dz = float(medic_pos["z"]) - float(patient_pos["z"])
        if math.sqrt(dx * dx + dy * dy + dz * dz) > 5.0:
            raise HTTPException(403, "Medic must be within 5 metres of the patient")
        medical = one(db, "SELECT health,is_down FROM medical_states WHERE account_id=:a", a=data.target_id)
        if not medical or not bool(medical["is_down"]):
            raise HTTPException(409, "Player is not down and does not need revival")
        blood_bag = one(db, "SELECT id,quantity FROM player_inventory WHERE account_id=:a AND item_id='blood_bag' AND quantity>0", a=account.id)
        if not blood_bag:
            raise HTTPException(409, "A blood bag is required for advanced resuscitation")
        changed = db.execute(text("UPDATE player_inventory SET quantity=quantity-1 WHERE id=:id AND quantity>0"),
                             {"id":blood_bag["id"]})
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "Blood bag stock changed; retry resuscitation")
        db.execute(text("""UPDATE medical_states SET health=50,is_down=0,updated_at=CURRENT_TIMESTAMP
            WHERE account_id=:a AND is_down=1"""), {"a":data.target_id})
        audit(db,account.id,"combat.revive",data.target_id,"ems")
        db.commit()
        return {"target_id":data.target_id,"health":50,"is_down":False}
    @router.post("/court/roles")
    def role(data:RoleIn,actor=Depends(admin_account),db=Depends(db_dep)):
        require_same_server_target(db,actor.server_id,data.account_id)
        db.execute(text("INSERT INTO v24_court_roles(account_id,role,license_no) VALUES(:a,:r,:l) ON CONFLICT(account_id) DO UPDATE SET role=:r,license_no=:l,active=1"), {'a': data.account_id, 'r': data.role, 'l': data.license_no}); audit(db,actor.id,"court.role",data.account_id,data.role); db.commit(); return {"success":True,"account_id":data.account_id,"role":data.role}
    @router.post("/court/cases")
    def file_v24_case(data:CourtFileIn,account=Depends(current_account),db=Depends(db_dep)):
        require_same_server_target(db,account.server_id,data.defendant_id)
        if account.role not in ("owner","administrator","senior_admin") and not is_staff(db,account.id,"lawyer") and not gang_for(db,account.id): raise HTTPException(403,"Licensed lawyer, gang officer or admin required")
        row=CourtCase(defendant_id=data.defendant_id,filed_by=account.id,charge=data.charge.strip(),details=data.details.strip()); db.add(row); db.flush(); audit(db,account.id,"court.file",row.id,data.charge); db.commit(); return {"success":True,"case_id":row.id,"status":"pending"}
    @router.post("/court/cases/{case_id}/hearing")
    def hearing(case_id:int,data:HearingIn,account=Depends(current_account),db=Depends(db_dep)):
        if not is_staff(db,account.id,"judge"): raise HTTPException(403,"Judge required")
        case = db.get(CourtCase,case_id)
        if not case: raise HTTPException(404,"Case not found")
        require_same_server_target(db,account.server_id,case.defendant_id)
        require_same_server_target(db,account.server_id,case.filed_by)
        require_same_server_target(db,account.server_id,data.judge_id)
        if data.lawyer_id is not None: require_same_server_target(db,account.server_id,data.lawyer_id)
        r=db.execute(text("INSERT INTO v24_hearings(case_id,judge_id,lawyer_id,scheduled_at,notes) VALUES(:c,:j,:l,:s,:n) RETURNING id"), {'c': case_id, 'j': data.judge_id, 'l': data.lawyer_id, 's': data.scheduled_at, 'n': data.notes}).first(); audit(db,account.id,"court.hearing",case_id); db.commit(); return {"hearing_id":r[0] if r else 0,"status":"scheduled"}
    @router.post("/court/cases/{case_id}/sentence")
    def sentence(case_id:int,data:SentenceIn,account=Depends(current_account),db=Depends(db_dep)):
        if not is_staff(db,account.id,"judge"): raise HTTPException(403,"Judge required")
        case=db.get(CourtCase,case_id)
        if not case: raise HTTPException(404,"Case not found")
        require_same_server_target(db,account.server_id,case.defendant_id)
        require_same_server_target(db,account.server_id,case.filed_by)
        case.status="closed"; case.fine=data.fine; case.jail_seconds=data.jail_seconds; db.execute(text("INSERT INTO v24_sentences(case_id,judge_id,verdict,fine,jail_seconds,created_at) VALUES(:c,:j,:v,:f,:s,:t)"), {'c': case_id, 'j': account.id, 'v': data.verdict, 'f': data.fine, 's': data.jail_seconds, 't': now()}); p=profile(db,case.defendant_id)
        if data.verdict=="guilty": p.jail_until=max(p.jail_until,now()+data.jail_seconds)
        audit(db,account.id,"court.sentence",case_id,data.verdict); db.commit(); return {"case_id":case_id,"verdict":data.verdict,"fine":data.fine,"jail_seconds":data.jail_seconds}
    @router.get("/court/records")
    def records(account=Depends(current_account),db=Depends(db_dep)):
        return {"cases":[dict(x) for x in many(db,"""SELECT c.* FROM court_cases c
            JOIN accounts defendant ON defendant.id=c.defendant_id
            JOIN accounts filer ON filer.id=c.filed_by
            WHERE (c.defendant_id=:a OR c.filed_by=:a)
              AND defendant.server_id=:server AND filer.server_id=:server ORDER BY c.id DESC""",a=account.id,server=account.server_id)],
            "hearings":[dict(x) for x in many(db,"""SELECT h.* FROM v24_hearings h
            JOIN court_cases c ON c.id=h.case_id
            JOIN accounts defendant ON defendant.id=c.defendant_id
            JOIN accounts filer ON filer.id=c.filed_by
            WHERE (h.judge_id=:a OR h.lawyer_id=:a)
              AND defendant.server_id=:server AND filer.server_id=:server""",a=account.id,server=account.server_id)],
            "sentences":[dict(x) for x in many(db,"""SELECT s.* FROM v24_sentences s JOIN court_cases c ON c.id=s.case_id
            JOIN accounts defendant ON defendant.id=c.defendant_id
            JOIN accounts filer ON filer.id=c.filed_by
            WHERE (c.defendant_id=:a OR c.filed_by=:a)
              AND defendant.server_id=:server AND filer.server_id=:server""",a=account.id,server=account.server_id)]}
    @router.get("/audit")
    def audit_log(account=Depends(current_account),db=Depends(db_dep)): return [dict(x) for x in many(db,"SELECT * FROM v24_audit WHERE account_id=:a ORDER BY id DESC LIMIT 200",a=account.id)]
    app.include_router(router)
