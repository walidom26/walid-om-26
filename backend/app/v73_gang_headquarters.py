"""V73 luxury gang headquarters: six HQs, six private rooms each, and server-owned gang progression."""
from __future__ import annotations

import time
import math
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from app.v78_gang_war_scoring import record_verified_activity


HQ_COUNT = 6
ROOMS_PER_HQ = 6
RANKS = ("leader", "deputy", "captain", "coordinator", "warrior", "recruit")
RANK_POWER = {name: index for index, name in enumerate(RANKS)}
LEGACY_RANK = {"leader": "leader", "deputy": "deputy", "captain": "officer", "coordinator": "officer", "warrior": "member", "recruit": "member"}
DISPLAY_RANK = {"leader": "leader", "deputy": "deputy", "officer": "captain", "member": "recruit"}
ACTIVITY_POSITION_MAX_AGE_SECONDS = 15
ACTIVITY_FIRST_OBJECTIVE_MIN_SECONDS = 8
ACTIVITY_MAX_TRAVEL_SPEED_MPS = 9.0
ACTIVITY_OBJECTIVE_INTERACTION_SECONDS = 4
ACTIVITIES = {
    "industrial": {"name": "المنطقة الصناعية", "risk": "high", "seconds": 180, "influence": 180, "cash": 900, "diamonds": 3},
    "smuggling": {"name": "منطقة التهريب", "risk": "medium", "seconds": 120, "influence": 110, "cash": 600, "diamonds": 2},
    "resources": {"name": "منطقة الموارد", "risk": "low", "seconds": 60, "influence": 55, "cash": 300, "diamonds": 1},
}
ACTIVITY_OBJECTIVES = {
    "industrial": [
        {"key":"secure_perimeter","title":"تأمين محيط المصنع","x":-4250.0,"z":-420.0,"radius":18.0},
        {"key":"disable_signal","title":"تعطيل جهاز الإشارة","x":-4250.0,"z":-150.0,"radius":18.0},
        {"key":"secure_crates","title":"تأمين شحنة المستودع","x":-4250.0,"z":150.0,"radius":18.0},
    ],
    "smuggling": [
        {"key":"meet_contact","title":"مقابلة جهة الاتصال عند الشاحنات","x":-4380.0,"z":-280.0,"radius":18.0},
        {"key":"collect_package","title":"استلام الطرد من الرصيف","x":-4380.0,"z":280.0,"radius":18.0},
        {"key":"deliver_package","title":"تسليم الطرد إلى مرآب الميناء","x":-4050.0,"z":600.0,"radius":18.0},
    ],
    "resources": [
        {"key":"search_site","title":"تفتيش موقع الموارد","x":1800.0,"z":3000.0,"radius":18.0},
        {"key":"collect_cache","title":"جمع صندوق الموارد","x":1980.0,"z":3160.0,"radius":18.0},
        {"key":"return_cache","title":"إيداع الموارد في نقطة التجميع","x":1620.0,"z":3260.0,"radius":18.0},
    ],
}
STORE = {
    "gang_outfit": {"name": "زي العصابة الرسمي", "cash": 1200, "diamonds": 0, "influence": 0, "category": "clothing"},
    "ammo_bundle": {"name": "حزمة ذخيرة تدريبية", "cash": 500, "diamonds": 0, "influence": 0, "category": "ammo"},
    "weapon_attachment": {"name": "إضافة سلاح", "cash": 0, "diamonds": 3, "influence": 0, "category": "weapon"},
    "room_upgrade": {"name": "ترقية الغرفة", "cash": 0, "diamonds": 0, "influence": 500, "category": "upgrade"},
    "vehicle_unlock": {"name": "فتح مركبة عصابة", "cash": 0, "diamonds": 8, "influence": 250, "category": "vehicle"},
}


class PurchaseIn(BaseModel):
    item_key: str = Field(min_length=2, max_length=40)
    quantity: int = Field(default=1, ge=1, le=10)


class AmountIn(BaseModel):
    amount: int = Field(gt=0, le=1_000_000)
    request_id: str | None = Field(default=None, min_length=32, max_length=64)


class ActivityIn(BaseModel):
    activity_key: str = Field(min_length=3, max_length=24)


class RankIn(BaseModel):
    account_id: int = Field(gt=0)
    rank: str = Field(min_length=3, max_length=24)


def register_v73_gang_hq(app, engine, current_account, db_dep, Profile, WalletTransaction, write_db_dep=None):
    write_db_dep = write_db_dep or db_dep
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    statements = [
        """CREATE TABLE IF NOT EXISTS v73_gang_hq_slots (
            gang_id INTEGER PRIMARY KEY, hq_no INTEGER NOT NULL, room_no INTEGER NOT NULL,
            assigned_at INTEGER NOT NULL, UNIQUE(hq_no, room_no))""",
        """CREATE TABLE IF NOT EXISTS v73_gang_hq_slots_v2 (
            gang_id INTEGER PRIMARY KEY, server_id VARCHAR(40) NOT NULL,
            hq_no INTEGER NOT NULL, room_no INTEGER NOT NULL, assigned_at INTEGER NOT NULL,
            UNIQUE(server_id,hq_no,room_no))""",
        """CREATE TABLE IF NOT EXISTS v73_gang_economy (
            gang_id INTEGER PRIMARY KEY, cash INTEGER NOT NULL DEFAULT 0,
            diamonds INTEGER NOT NULL DEFAULT 0, influence INTEGER NOT NULL DEFAULT 0,
            room_level INTEGER NOT NULL DEFAULT 1, store_level INTEGER NOT NULL DEFAULT 1,
            vault_level INTEGER NOT NULL DEFAULT 1, updated_at INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS v73_gang_rank_assignments (
            account_id INTEGER PRIMARY KEY, gang_id INTEGER NOT NULL,
            rank_key VARCHAR(24) NOT NULL, updated_at INTEGER NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS v73_gang_ledger (
            id {id_column}, gang_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL, currency VARCHAR(16) NOT NULL,
            delta INTEGER NOT NULL, reason VARCHAR(100) NOT NULL, created_at INTEGER NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS v73_gang_inventory (
            id {id_column}, gang_id INTEGER NOT NULL,
            item_key VARCHAR(40) NOT NULL, quantity INTEGER NOT NULL DEFAULT 0,
            UNIQUE(gang_id, item_key))""",
        f"""CREATE TABLE IF NOT EXISTS v73_gang_training (
            id {id_column}, gang_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL, started_at INTEGER NOT NULL,
            hq_session_id INTEGER NOT NULL DEFAULT 0,
            completed_at INTEGER, score INTEGER NOT NULL DEFAULT 0,
            reward_claimed INTEGER NOT NULL DEFAULT 0)""",
        f"""CREATE TABLE IF NOT EXISTS v73_gang_activities (
            id {id_column}, gang_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL, activity_key VARCHAR(24) NOT NULL,
            started_at INTEGER NOT NULL, completed_at INTEGER,
            status VARCHAR(16) NOT NULL DEFAULT 'active',
            influence_reward INTEGER NOT NULL DEFAULT 0,
            cash_reward INTEGER NOT NULL DEFAULT 0,
            diamond_reward INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS v73_gang_daily_claims (
            gang_id INTEGER PRIMARY KEY, claimed_at INTEGER NOT NULL,
            cash INTEGER NOT NULL, diamonds INTEGER NOT NULL, influence INTEGER NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS v73_gang_vault_deposit_requests (
            id {id_column}, account_id INTEGER NOT NULL, gang_id INTEGER NOT NULL,
            request_id VARCHAR(64) NOT NULL, amount INTEGER NOT NULL,
            personal_cash INTEGER, gang_cash INTEGER, created_at INTEGER NOT NULL,
            UNIQUE(account_id, request_id))""",
        """CREATE TABLE IF NOT EXISTS v75_gang_objective_snapshots (
            objective_id INTEGER PRIMARY KEY, activity_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL, x FLOAT NOT NULL, z FLOAT NOT NULL,
            recorded_at INTEGER NOT NULL)""",
        f"""CREATE TABLE IF NOT EXISTS v73_gang_activity_objectives (
            id {id_column}, activity_id INTEGER NOT NULL,
            objective_key VARCHAR(40) NOT NULL, title VARCHAR(120) NOT NULL,
            order_index INTEGER NOT NULL, target_x FLOAT NOT NULL, target_z FLOAT NOT NULL,
            radius FLOAT NOT NULL DEFAULT 18, completed_at INTEGER,
            UNIQUE(activity_id, objective_key), UNIQUE(activity_id, order_index))""",
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
    with engine.begin() as conn:
        training_columns = {column["name"] for column in inspect(conn).get_columns("v73_gang_training")}
        if "hq_session_id" not in training_columns:
            conn.execute(text("""ALTER TABLE v73_gang_training
                ADD COLUMN hq_session_id INTEGER NOT NULL DEFAULT 0"""))
    with engine.begin() as conn:
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v73_active_training
            ON v73_gang_training(account_id) WHERE completed_at IS NULL"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v73_active_activity
            ON v73_gang_activities(account_id) WHERE status='active'"""))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def require_gang(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,g.tag,m.rank,m.account_id,
            m.membership_generation,member_account.server_id AS server_id
            FROM v24_gang_members m
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:a AND m.active=1
              AND member_account.server_id=gang_owner.server_id""", a=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        result = dict(row)
        assigned = one(db, "SELECT rank_key FROM v73_gang_rank_assignments WHERE account_id=:a AND gang_id=:g",
                       a=account_id, g=result["gang_id"])
        result["rank"] = assigned["rank_key"] if assigned else DISPLAY_RANK.get(result["rank"], result["rank"])
        return result

    def require_hq_training_session(db, gang, account_id):
        # Training is an in-HQ activity, not a remote API reward. The session
        # must still be active, unexpired and tied to the current membership
        # generation (leave/rejoin invalidates the previous visit).
        session = one(db, """SELECT s.id,s.issued_at,s.expires_at,s.hq_no,s.room_no
            FROM v85_gang_hq_sessions s
            JOIN v24_gang_members m ON m.account_id=s.account_id AND m.gang_id=s.gang_id
            WHERE s.account_id=:a AND s.gang_id=:g AND s.status='active'
              AND s.expires_at>:now AND m.active=1
              AND s.membership_generation=m.membership_generation
            ORDER BY s.issued_at DESC LIMIT 1""",
            a=account_id, g=gang["gang_id"], now=int(time.time()))
        if not session:
            raise HTTPException(403, "An active, current gang HQ session is required for training")
        return dict(session)

    def ensure_economy(db, gang_id):
        db.execute(text("""INSERT INTO v73_gang_economy(gang_id,updated_at)
            VALUES(:g,:t) ON CONFLICT(gang_id) DO NOTHING"""), {"g": gang_id, "t": int(time.time())})

    def ensure_slot(db, gang_id, server_id):
        slot = one(db, "SELECT hq_no,room_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang_id, server=server_id)
        if slot:
            return dict(slot)
        # Migrate all legacy slots for this server before allocating a new room;
        # V24 gang tables are available by the time this request is served.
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
        slot = one(db, "SELECT hq_no,room_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server",
                   g=gang_id, server=server_id)
        if slot:
            return dict(slot)
        # Atomic insert avoids two simultaneous first-time entrants claiming the same slot.
        for hq in range(1, HQ_COUNT + 1):
            for room in range(1, ROOMS_PER_HQ + 1):
                inserted = db.execute(text("""INSERT INTO v73_gang_hq_slots_v2(gang_id,server_id,hq_no,room_no,assigned_at)
                    VALUES(:g,:server,:h,:r,:t) ON CONFLICT DO NOTHING RETURNING hq_no,room_no"""),
                    {"g": gang_id, "server": server_id, "h": hq, "r": room, "t": int(time.time())}).mappings().first()
                if inserted:
                    ensure_economy(db, gang_id)
                    return dict(inserted)
                # Another transaction may have assigned this gang while we were scanning.
                slot = one(db, "SELECT hq_no,room_no FROM v73_gang_hq_slots_v2 WHERE gang_id=:g AND server_id=:server", g=gang_id, server=server_id)
                if slot:
                    return dict(slot)
        raise HTTPException(409, "All 36 private gang rooms are assigned")

    def payload(db, gang):
        slot = ensure_slot(db, gang["gang_id"], gang["server_id"])
        ensure_economy(db, gang["gang_id"])
        economy = one(db, "SELECT * FROM v73_gang_economy WHERE gang_id=:g", g=gang["gang_id"])
        return {
            "gang_id": gang["gang_id"], "gang_name": gang["name"], "tag": gang["tag"],
            "hq_no": slot["hq_no"], "room_no": slot["room_no"],
            "entry": "single_door_auto_route", "interior_scene": f"gang_hq_{slot['hq_no']}_room_{slot['room_no']}",
            "safe_zone": True, "combat_enabled": False,
            "facilities": ["leader_office", "vault", "control_board", "gang_store",
                           "armory", "wardrobe", "training_hall", "leaderboard", "rewards"],
            "economy": dict(economy), "rank": DISPLAY_RANK.get(gang["rank"], gang["rank"]),
        }

    @app.get("/v73/gangs/catalog")
    def v73_catalog():
        return {"version": "V73", "headquarters_count": HQ_COUNT, "rooms_per_headquarters": ROOMS_PER_HQ,
                "total_private_rooms": HQ_COUNT * ROOMS_PER_HQ, "ranks": list(RANKS),
                "activities": ACTIVITIES, "store": STORE,
                "activity_integrity": {"position_max_age_seconds": ACTIVITY_POSITION_MAX_AGE_SECONDS,
                    "first_objective_min_seconds": ACTIVITY_FIRST_OBJECTIVE_MIN_SECONDS,
                    "max_travel_speed_mps": ACTIVITY_MAX_TRAVEL_SPEED_MPS,
                    "interaction_seconds": ACTIVITY_OBJECTIVE_INTERACTION_SECONDS,
                    "ordered_objectives": True},
                "entry_policy": "one_main_entrance_routes_active_member_to_private_gang_room"}

    @app.post("/v73/gangs/hq/enter")
    def v73_enter_hq(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        # V76 lockdown is authoritative: the client cannot bypass this entrance gate.
        security = one(db, "SELECT lockdown FROM v76_gang_security_state WHERE gang_id=:g",
                       g=gang["gang_id"])
        if security and int(security["lockdown"]) == 1:
            raise HTTPException(423, "Gang headquarters is under security lockdown")
        result = payload(db, gang)
        from app.v85_gang_hq_sessions import issue_v85_hq_session
        session_payload = issue_v85_hq_session(db, gang, result, account.id)
        db.commit()
        return {"success": True, "destination": result, **session_payload}

    @app.get("/v73/gangs/hq")
    def v73_hq_state(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        result = payload(db, gang)
        result["members"] = [dict(x) for x in db.execute(text("""SELECT m.account_id,
            COALESCE(r.rank_key, CASE m.rank WHEN 'officer' THEN 'captain' WHEN 'member' THEN 'recruit' ELSE m.rank END) AS rank,
            m.joined_at FROM v24_gang_members m
            JOIN accounts member_account ON member_account.id=m.account_id
            LEFT JOIN v73_gang_rank_assignments r ON r.account_id=m.account_id AND r.gang_id=m.gang_id
            WHERE m.gang_id=:g AND m.active=1 AND member_account.server_id=:server
            ORDER BY CASE m.rank WHEN 'leader' THEN 0 WHEN 'deputy' THEN 1 WHEN 'officer' THEN 2 ELSE 3 END"""),
            {"g": gang["gang_id"], "server": gang["server_id"]}).mappings().all()]
        db.commit()
        return result

    @app.post("/v73/gangs/vault/deposit")
    def v73_vault_deposit(data: AmountIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = require_gang(db, account.id)
        request_id = (data.request_id or "").strip().lower()
        if request_id:
            if len(request_id) not in (32, 64) or any(ch not in "0123456789abcdef" for ch in request_id):
                raise HTTPException(422, "Invalid deposit request_id")
            inserted = db.execute(text("""INSERT INTO v73_gang_vault_deposit_requests
                (account_id,gang_id,request_id,amount,created_at)
                VALUES(:a,:g,:r,:n,:t) ON CONFLICT(account_id,request_id) DO NOTHING
                RETURNING id"""),
                {"a": account.id, "g": gang["gang_id"], "r": request_id,
                 "n": data.amount, "t": int(time.time())}).first()
            if not inserted:
                previous = one(db, """SELECT gang_id,amount,personal_cash,gang_cash
                    FROM v73_gang_vault_deposit_requests
                    WHERE account_id=:a AND request_id=:r""", a=account.id, r=request_id)
                if not previous or int(previous["gang_id"]) != int(gang["gang_id"]) or int(previous["amount"]) != data.amount:
                    raise HTTPException(409, "Deposit request_id was already used for a different operation")
                if previous["personal_cash"] is None or previous["gang_cash"] is None:
                    raise HTTPException(409, "Deposit request is still processing; refresh the vault")
                return {"success": True, "personal_cash": int(previous["personal_cash"]),
                        "gang_cash": int(previous["gang_cash"]), "duplicate": True}
        profile = db.scalar(__import__("sqlalchemy").select(Profile).where(Profile.account_id == account.id))
        if not profile or profile.cash < data.amount:
            raise HTTPException(409, "Insufficient personal cash")
        ensure_economy(db, gang["gang_id"])
        deducted = db.execute(text("UPDATE profiles SET cash=cash-:n WHERE account_id=:a AND cash>=:n"),
                              {"n": data.amount, "a": account.id})
        if deducted.rowcount != 1:
            raise HTTPException(409, "Personal cash balance changed; refresh and retry")
        db.execute(text("UPDATE v73_gang_economy SET cash=cash+:n,updated_at=:t WHERE gang_id=:g"),
                   {"n": data.amount, "t": int(time.time()), "g": gang["gang_id"]})
        db.execute(text("""INSERT INTO v73_gang_ledger(gang_id,account_id,currency,delta,reason,created_at)
            VALUES(:g,:a,'cash',:d,'vault_deposit',:t)"""),
            {"g": gang["gang_id"], "a": account.id, "d": data.amount, "t": int(time.time())})
        db.add(WalletTransaction(account_id=account.id, amount=-data.amount, kind="gang_vault_deposit", reason="V73 gang vault"))
        personal_cash = int(one(db, "SELECT cash FROM profiles WHERE account_id=:a", a=account.id)["cash"])
        gang_cash = int(one(db, "SELECT cash FROM v73_gang_economy WHERE gang_id=:g", g=gang["gang_id"])["cash"])
        if request_id:
            db.execute(text("""UPDATE v73_gang_vault_deposit_requests
                SET personal_cash=:p,gang_cash=:g WHERE account_id=:a AND request_id=:r"""),
                {"p": personal_cash, "g": gang_cash, "a": account.id, "r": request_id})
        db.commit()
        return {"success": True, "personal_cash": personal_cash, "gang_cash": gang_cash, "duplicate": False}

    @app.post("/v73/gangs/vault/withdraw")
    def v73_vault_withdraw(_data: AmountIn, account=Depends(current_account), db=Depends(db_dep)):
        require_gang(db, account.id)
        raise HTTPException(410, "Direct withdrawals are disabled; submit a V79 treasury request for leadership approval")

    @app.post("/v73/gangs/store/purchase")
    def v73_store_purchase(_data: PurchaseIn, account=Depends(current_account), db=Depends(db_dep)):
        require_gang(db, account.id)
        raise HTTPException(410, "Use V81 store purchase; all stock enters the audited storage ledger")
    @app.post("/v73/gangs/training/start")
    def v73_training_start(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        hq_session = require_hq_training_session(db, gang, account.id)
        active = one(db, "SELECT id,started_at,hq_session_id FROM v73_gang_training WHERE account_id=:a AND completed_at IS NULL", a=account.id)
        if active and int(active["hq_session_id"]) != int(hq_session["id"]):
            # A training run cannot be carried across HQ visits. Mark the
            # abandoned run as zero-score so it cannot block a fresh attempt.
            db.execute(text("""UPDATE v73_gang_training
                SET completed_at=:now,score=0,reward_claimed=1
                WHERE id=:id AND completed_at IS NULL AND reward_claimed=0"""),
                {"now": int(time.time()), "id": int(active["id"])})
            active = None
        if active:
            raise HTTPException(409, "Training session already active")
        try:
            result = db.execute(text("""INSERT INTO v73_gang_training(gang_id,account_id,started_at,hq_session_id)
                VALUES(:g,:a,:t,:session) RETURNING id"""),
                {"g": gang["gang_id"], "a": account.id, "t": int(time.time()),
                 "session": int(hq_session["id"])}).first()
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Training session already active")
        return {"success": True, "training_id": int(result[0]) if result else 0,
                "minimum_seconds": 30, "hq_no": int(hq_session["hq_no"]),
                "room_no": int(hq_session["room_no"])}

    @app.post("/v73/gangs/training/{training_id}/complete")
    def v73_training_complete(training_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        hq_session = require_hq_training_session(db, gang, account.id)
        run = one(db, "SELECT * FROM v73_gang_training WHERE id=:i AND gang_id=:g AND account_id=:a",
                  i=training_id, g=gang["gang_id"], a=account.id)
        if not run:
            raise HTTPException(404, "Training session not found")
        if int(run["hq_session_id"]) != int(hq_session["id"]):
            raise HTTPException(409, "Training belongs to an earlier HQ visit; start a new session")
        if run["completed_at"] is not None:
            raise HTTPException(409, "Training reward already processed")
        now = int(time.time())
        if now - int(run["started_at"]) < 30:
            raise HTTPException(409, "Training minimum duration not reached")
        # Attendance only: elapsed time is not a weapon-hit or skill score.
        # Engine-verified target events are a separate pending integration.
        score = 10
        changed = db.execute(text("""UPDATE v73_gang_training SET completed_at=:t,score=:s,reward_claimed=1
            WHERE id=:i AND completed_at IS NULL AND reward_claimed=0"""),
            {"t": now, "s": score, "i": training_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Training reward already processed")
        ensure_economy(db, gang["gang_id"])
        db.execute(text("UPDATE v73_gang_economy SET influence=influence+:s,updated_at=:t WHERE gang_id=:g"),
                   {"s": score, "t": now, "g": gang["gang_id"]})
        db.execute(text("""INSERT INTO v73_gang_ledger
            (gang_id,account_id,currency,delta,reason,created_at)
            VALUES(:g,:a,'influence',:d,:r,:t)"""),
            {"g": gang["gang_id"], "a": account.id, "d": score,
             "r": f"training_attendance:{training_id}", "t": now})
        db.commit()
        return {"success": True, "score": score, "score_type": "attendance",
                "score_basis": "fixed_session_completion_pending_engine_verified_hits",
                "influence_earned": score}

    @app.post("/v73/gangs/activities/start")
    def v73_activity_start(data: ActivityIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        activity = ACTIVITIES.get(data.activity_key)
        if not activity:
            raise HTTPException(404, "Gang activity not found")
        active = one(db, "SELECT id FROM v73_gang_activities WHERE account_id=:a AND status='active'", a=account.id)
        if active:
            raise HTTPException(409, "Another gang activity is already active")
        try:
            result = db.execute(text("""INSERT INTO v73_gang_activities(gang_id,account_id,activity_key,started_at)
                VALUES(:g,:a,:k,:t) RETURNING id"""),
                {"g": gang["gang_id"], "a": account.id, "k": data.activity_key, "t": int(time.time())}).first()
            activity_id = int(result[0]) if result else 0
            for order_index, objective in enumerate(ACTIVITY_OBJECTIVES[data.activity_key], start=1):
                db.execute(text("""INSERT INTO v73_gang_activity_objectives
                    (activity_id,objective_key,title,order_index,target_x,target_z,radius)
                    VALUES(:a,:k,:title,:o,:x,:z,:r)"""),
                    {"a": activity_id, "k": objective["key"], "title": objective["title"],
                     "o": order_index, "x": objective["x"], "z": objective["z"], "r": objective["radius"]})
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Another gang activity is already active")
        objectives = [dict(x) for x in db.execute(text("""SELECT objective_key AS key,title,order_index,
            target_x,target_z,radius FROM v73_gang_activity_objectives WHERE activity_id=:a ORDER BY order_index"""),
            {"a": activity_id}).mappings().all()]
        return {"success": True, "activity_id": activity_id,
                "activity": activity, "minimum_seconds": activity["seconds"], "objectives": objectives}

    @app.post("/v73/gangs/activities/{activity_id}/objectives/{objective_key}/complete")
    def v73_activity_objective_complete(activity_id: int, objective_key: str,
                                         account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        run = one(db, """SELECT * FROM v73_gang_activities WHERE id=:i AND gang_id=:g
            AND account_id=:a AND status='active'""", i=activity_id, g=gang["gang_id"], a=account.id)
        if not run:
            raise HTTPException(404, "Active gang activity not found")
        objective = one(db, """SELECT * FROM v73_gang_activity_objectives
            WHERE activity_id=:i AND objective_key=:k""", i=activity_id, k=objective_key)
        if not objective:
            raise HTTPException(404, "Activity objective not found")
        if objective["completed_at"] is not None:
            raise HTTPException(409, "Objective already completed")
        previous = one(db, """SELECT COUNT(*) AS n FROM v73_gang_activity_objectives
            WHERE activity_id=:i AND order_index<:o AND completed_at IS NULL""",
            i=activity_id, o=objective["order_index"])
        if int(previous["n"]) > 0:
            raise HTTPException(409, "Complete the previous objective first")
        now = int(time.time())
        state = one(db, "SELECT x,y,z,updated_at FROM player_states WHERE account_id=:a", a=account.id)
        if not state:
            raise HTTPException(409, "Live world position is required for activity objectives")
        updated_at = state["updated_at"]
        if isinstance(updated_at, str):
            updated_at = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        position_age = (datetime.now(timezone.utc) - updated_at).total_seconds()
        if position_age < -5 or position_age > ACTIVITY_POSITION_MAX_AGE_SECONDS:
            raise HTTPException(409, "Your live world position is stale or has an invalid timestamp; reconnect and retry")
        player_x, player_y, player_z = float(state["x"]), float(state["y"]), float(state["z"])
        if not all(math.isfinite(value) for value in (player_x, player_y, player_z)):
            raise HTTPException(403, "Invalid world position cannot confirm an activity objective")
        distance = math.hypot(player_x - float(objective["target_x"]), player_z - float(objective["target_z"]))
        if distance > float(objective["radius"]):
            raise HTTPException(403, "Move to the objective marker before confirming it")

        # Use the server-observed position at the previous objective completion,
        # not only the configured marker, as the origin of the next travel interval.
        previous_objective = one(db, """SELECT o.completed_at,o.target_x,o.target_z,
                s.x AS completed_x,s.z AS completed_z
            FROM v73_gang_activity_objectives o
            LEFT JOIN v75_gang_objective_snapshots s ON s.objective_id=o.id
            WHERE o.activity_id=:i AND o.order_index<:o AND o.completed_at IS NOT NULL
            ORDER BY o.order_index DESC LIMIT 1""", i=activity_id, o=objective["order_index"])
        if previous_objective:
            anchor_at = int(previous_objective["completed_at"])
            origin_x = previous_objective["completed_x"]
            origin_z = previous_objective["completed_z"]
            if origin_x is None or origin_z is None:
                origin_x, origin_z = previous_objective["target_x"], previous_objective["target_z"]
            route_distance = math.hypot(player_x - float(origin_x), player_z - float(origin_z))
            required_gap = max(ACTIVITY_OBJECTIVE_INTERACTION_SECONDS + 2,
                int(math.ceil(route_distance / ACTIVITY_MAX_TRAVEL_SPEED_MPS)) + ACTIVITY_OBJECTIVE_INTERACTION_SECONDS)
        else:
            anchor_at = int(run["started_at"])
            required_gap = ACTIVITY_FIRST_OBJECTIVE_MIN_SECONDS
        elapsed_since_anchor = now - anchor_at
        if elapsed_since_anchor < required_gap:
            wait_seconds = required_gap - elapsed_since_anchor
            raise HTTPException(409, f"Objective pacing limit: wait {wait_seconds} more seconds before confirming")

        changed = db.execute(text("""UPDATE v73_gang_activity_objectives SET completed_at=:t
            WHERE id=:id AND completed_at IS NULL"""), {"t": now, "id": objective["id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Objective already processed")
        db.execute(text("""INSERT INTO v75_gang_objective_snapshots
            (objective_id,activity_id,account_id,x,z,recorded_at)
            VALUES(:o,:i,:a,:x,:z,:t) ON CONFLICT(objective_id) DO NOTHING"""),
            {"o": objective["id"], "i": activity_id, "a": account.id,
             "x": player_x, "z": player_z, "t": now})
        remaining = one(db, """SELECT COUNT(*) AS n FROM v73_gang_activity_objectives
            WHERE activity_id=:i AND completed_at IS NULL""", i=activity_id)
        next_objective = one(db, """SELECT objective_key AS key,title,order_index,target_x,target_z,radius
            FROM v73_gang_activity_objectives WHERE activity_id=:i AND completed_at IS NULL
            ORDER BY order_index LIMIT 1""", i=activity_id)
        db.commit()
        return {"success": True, "completed_objective": objective_key,
                "minimum_gap_seconds": required_gap,
                "position_max_age_seconds": ACTIVITY_POSITION_MAX_AGE_SECONDS,
                "remaining_objectives": int(remaining["n"]),
                "next_objective": dict(next_objective) if next_objective else None}


    @app.post("/v73/gangs/activities/{activity_id}/complete")
    def v73_activity_complete(activity_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        run = one(db, "SELECT * FROM v73_gang_activities WHERE id=:i AND gang_id=:g AND account_id=:a AND status='active'",
                  i=activity_id, g=gang["gang_id"], a=account.id)
        if not run:
            raise HTTPException(404, "Active gang activity not found")
        reward = ACTIVITIES[run["activity_key"]]
        now = int(time.time())
        if now - int(run["started_at"]) < reward["seconds"]:
            raise HTTPException(409, "Activity minimum duration not reached")
        objective_counts = one(db, """SELECT COUNT(*) AS total,
            SUM(CASE WHEN completed_at IS NULL THEN 1 ELSE 0 END) AS remaining
            FROM v73_gang_activity_objectives WHERE activity_id=:i""", i=activity_id)
        expected_objectives = len(ACTIVITY_OBJECTIVES[run["activity_key"]])
        if int(objective_counts["total"] or 0) != expected_objectives or int(objective_counts["remaining"] or 0) > 0:
            raise HTTPException(409, "Complete all field objectives before claiming activity rewards")
        ensure_economy(db, gang["gang_id"])
        changed = db.execute(text("""UPDATE v73_gang_activities SET status='completed',completed_at=:t,
            influence_reward=:i,cash_reward=:c,diamond_reward=:d WHERE id=:id AND status='active'"""),
            {"t": now, "i": reward["influence"], "c": reward["cash"], "d": reward["diamonds"], "id": activity_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Activity reward already processed")
        db.execute(text("""UPDATE v73_gang_economy SET influence=influence+:i,cash=cash+:c,
            diamonds=diamonds+:d,updated_at=:t WHERE gang_id=:g"""),
            {"i": reward["influence"], "c": reward["cash"], "d": reward["diamonds"], "t": now, "g": gang["gang_id"]})
        for currency, amount in (("influence", reward["influence"]),
                                 ("cash", reward["cash"]),
                                 ("diamonds", reward["diamonds"])):
            if amount:
                db.execute(text("""INSERT INTO v73_gang_ledger
                    (gang_id,account_id,currency,delta,reason,created_at)
                    VALUES(:g,:a,:c,:d,:r,:t)"""),
                    {"g": gang["gang_id"], "a": account.id, "c": currency,
                     "d": amount, "r": f"activity:{run['activity_key']}:{activity_id}", "t": now})
        # V78: only this server-validated completed activity can award formal war points.
        war_score = record_verified_activity(db, activity_id=activity_id,
            gang_id=gang["gang_id"], account_id=account.id,
            activity_key=run["activity_key"], completed_at=now)
        db.commit()
        return {"success": True, "activity_key": run["activity_key"],
                "rewards": {"influence": reward["influence"], "cash": reward["cash"], "diamonds": reward["diamonds"]},
                "war_score": war_score}

    @app.post("/v73/gangs/daily/claim")
    def v73_daily_claim(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        now = int(time.time())
        previous = one(db, "SELECT * FROM v73_gang_daily_claims WHERE gang_id=:g", g=gang["gang_id"])
        if previous and now - int(previous["claimed_at"]) < 86400:
            raise HTTPException(409, "Daily gang reward is available every 24 hours")
        activity_count = one(db, """SELECT COUNT(*) AS n FROM v73_gang_activities
            WHERE gang_id=:g AND status='completed' AND completed_at>:since""",
            g=gang["gang_id"], since=now - 86400)["n"]
        factor = min(1.5, 1.0 + int(activity_count) * 0.1)
        cash, diamonds, influence = int(300 * factor), max(1, int(activity_count >= 3)), int(50 * factor)
        reservation = db.execute(text("""INSERT INTO v73_gang_daily_claims(gang_id,claimed_at,cash,diamonds,influence)
            VALUES(:g,:t,:c,:d,:i) ON CONFLICT(gang_id) DO UPDATE SET
            claimed_at=:t,cash=:c,diamonds=:d,influence=:i
            WHERE v73_gang_daily_claims.claimed_at<=:cutoff RETURNING gang_id"""),
            {"g": gang["gang_id"], "t": now, "c": cash, "d": diamonds, "i": influence, "cutoff": now - 86400}).first()
        if not reservation:
            raise HTTPException(409, "Daily gang reward is available every 24 hours")
        ensure_economy(db, gang["gang_id"])
        db.execute(text("""UPDATE v73_gang_economy SET cash=cash+:c,diamonds=diamonds+:d,
            influence=influence+:i,updated_at=:t WHERE gang_id=:g"""),
            {"c": cash, "d": diamonds, "i": influence, "t": now, "g": gang["gang_id"]})
        for currency, amount in (("cash", cash), ("diamonds", diamonds), ("influence", influence)):
            if amount:
                db.execute(text("""INSERT INTO v73_gang_ledger
                    (gang_id,account_id,currency,delta,reason,created_at)
                    VALUES(:g,:a,:c,:d,'daily_gang_claim',:t)"""),
                    {"g": gang["gang_id"], "a": account.id, "c": currency,
                     "d": amount, "t": now})
        db.commit()
        return {"success": True, "activity_count": int(activity_count),
                "rewards": {"cash": cash, "diamonds": diamonds, "influence": influence}}

    @app.get("/v73/gangs/leaderboards")
    def v73_leaderboards(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        rows = db.execute(text("""SELECT g.id,g.name,g.tag,e.cash,e.diamonds,e.influence,
            (SELECT COUNT(*) FROM v24_gang_members m
                JOIN accounts member_account ON member_account.id=m.account_id
                WHERE m.gang_id=g.id AND m.active=1 AND member_account.server_id=:server) AS members
            FROM v24_gangs g
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            LEFT JOIN v73_gang_economy e ON e.gang_id=g.id
            WHERE gang_owner.server_id=:server"""), {"server": gang["server_id"]}).mappings().all()
        data = [dict(x) for x in rows]
        return {"gangs_by_influence": sorted(data, key=lambda x: x["influence"] or 0, reverse=True)[:50],
                "gangs_by_cash": sorted(data, key=lambda x: x["cash"] or 0, reverse=True)[:50],
                "gangs_by_diamonds": sorted(data, key=lambda x: x["diamonds"] or 0, reverse=True)[:50],
                "gangs_by_members": sorted(data, key=lambda x: x["members"], reverse=True)[:50]}

    @app.get("/v73/gangs/leaderboards/individuals")
    def v73_individual_leaderboards(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        activity = db.execute(text("""SELECT a.account_id,p.display_name,
            COUNT(*) AS completed_activities,COALESCE(SUM(a.influence_reward),0) AS influence,
            COALESCE(SUM(a.diamond_reward),0) AS diamonds
            FROM v73_gang_activities a
            JOIN accounts member_account ON member_account.id=a.account_id
            JOIN profiles p ON p.account_id=a.account_id
            WHERE a.status='completed' AND member_account.server_id=:server
            GROUP BY a.account_id,p.display_name"""), {"server": gang["server_id"]}).mappings().all()
        training = db.execute(text("""SELECT t.account_id,p.display_name,
            COUNT(*) AS sessions,COALESCE(SUM(t.score),0) AS attendance_points
            FROM v73_gang_training t
            JOIN accounts member_account ON member_account.id=t.account_id
            JOIN profiles p ON p.account_id=t.account_id
            WHERE t.completed_at IS NOT NULL AND member_account.server_id=:server
            GROUP BY t.account_id,p.display_name"""), {"server": gang["server_id"]}).mappings().all()
        return {"top_activity": sorted([dict(x) for x in activity], key=lambda x:x["completed_activities"], reverse=True)[:50],
                "top_diamonds": sorted([dict(x) for x in activity], key=lambda x:x["diamonds"], reverse=True)[:50],
                "top_training": sorted([dict(x) for x in training], key=lambda x:x["attendance_points"], reverse=True)[:50]}

    @app.get("/v73/gangs/activities/active")
    def v73_active_activity(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        run = one(db, """SELECT id,activity_key,started_at FROM v73_gang_activities
            WHERE gang_id=:g AND account_id=:a AND status='active' ORDER BY id DESC LIMIT 1""",
            g=gang["gang_id"], a=account.id)
        if not run:
            return {"active": False}
        objectives = [dict(x) for x in db.execute(text("""SELECT objective_key AS key,title,order_index,
            target_x,target_z,radius,completed_at FROM v73_gang_activity_objectives
            WHERE activity_id=:i ORDER BY order_index"""), {"i": run["id"]}).mappings().all()]
        next_objective = next((x for x in objectives if x["completed_at"] is None), None)
        return {"active": True, "activity_id": run["id"], "activity_key": run["activity_key"],
                "started_at": run["started_at"], "objectives": objectives,
                "next_objective": next_objective}


    @app.get("/v73/gangs/activities/history")
    def v73_activity_history(account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        rows = db.execute(text("""SELECT account_id,activity_key,started_at,completed_at,status,
            influence_reward,cash_reward,diamond_reward FROM v73_gang_activities
            WHERE gang_id=:g ORDER BY id DESC LIMIT 100"""), {"g": gang["gang_id"]}).mappings().all()
        return {"activities": [dict(x) for x in rows]}

    @app.post("/v73/gangs/members/rank")
    def v73_change_rank(data: RankIn, account=Depends(current_account), db=Depends(db_dep)):
        # V80 is the single audited rank-governance path.
        raise HTTPException(410, "Use the V80 gang membership rank endpoint")
