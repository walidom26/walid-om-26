"""V77 gang diplomacy and weekly season settlement.

All diplomacy transitions and season rewards are server-owned. War scoring/combat
rewards are intentionally not inferred from client claims; this module records
only proposals, acceptance, expiry and participation already persisted by V73.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text


ALLIANCE_LIMIT = 3
ALLIANCE_REQUEST_TTL = 7 * 86400
WAR_REQUEST_TTL = 24 * 3600
WAR_DURATION = 48 * 3600
SEASON_REWARDS = {
    1: {"cash": 2500, "diamonds": 30, "influence": 1000},
    2: {"cash": 1800, "diamonds": 20, "influence": 700},
    3: {"cash": 1200, "diamonds": 10, "influence": 400},
}
PARTICIPATION_REWARD = {"cash": 200, "diamonds": 0, "influence": 50}


class GangTargetIn(BaseModel):
    target_gang_id: int = Field(gt=0)


def register_v77_gang_diplomacy(app, engine, current_account, db_dep):
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    statements = [
        f"""CREATE TABLE IF NOT EXISTS v77_gang_alliances (
            id {id_column}, left_gang_id INTEGER NOT NULL, right_gang_id INTEGER NOT NULL,
            active_pair_key VARCHAR(48), status VARCHAR(16) NOT NULL,
            proposed_by INTEGER NOT NULL, created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL, accepted_at INTEGER, ended_at INTEGER,
            UNIQUE(left_gang_id,right_gang_id,status))""",
        f"""CREATE TABLE IF NOT EXISTS v77_gang_wars (
            id {id_column}, left_gang_id INTEGER NOT NULL, right_gang_id INTEGER NOT NULL,
            active_pair_key VARCHAR(48), status VARCHAR(16) NOT NULL,
            proposed_by INTEGER NOT NULL, created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL, accepted_at INTEGER, ends_at INTEGER,
            closed_at INTEGER, closed_reason VARCHAR(32) NOT NULL DEFAULT '')""",
        f"""CREATE TABLE IF NOT EXISTS v77_gang_season_claims (
            id {id_column}, gang_id INTEGER NOT NULL, season_key VARCHAR(12) NOT NULL,
            rank INTEGER NOT NULL, score INTEGER NOT NULL, cash INTEGER NOT NULL,
            diamonds INTEGER NOT NULL, influence INTEGER NOT NULL,
            claimed_by INTEGER NOT NULL, claimed_at INTEGER NOT NULL,
            UNIQUE(gang_id,season_key))""",
        """CREATE UNIQUE INDEX IF NOT EXISTS uq_v77_alliance_active_pair
            ON v77_gang_alliances(active_pair_key) WHERE active_pair_key IS NOT NULL""",
        """CREATE UNIQUE INDEX IF NOT EXISTS uq_v77_war_active_pair
            ON v77_gang_wars(active_pair_key) WHERE active_pair_key IS NOT NULL""",
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def membership(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,g.tag,m.rank
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            WHERE m.account_id=:a AND m.active=1""", a=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        rank_row = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:a AND gang_id=:g""", a=account_id, g=row["gang_id"])
        legacy = {"officer": "captain", "member": "recruit"}
        result = dict(row)
        result["rank"] = rank_row["rank_key"] if rank_row else legacy.get(row["rank"], row["rank"])
        return result

    def require_leadership(gang):
        if gang["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Gang leader or deputy required")

    def pair_ids(first, second):
        left, right = sorted((int(first), int(second)))
        return left, right, f"{left}:{right}"

    def target_gang(db, source_id, target_id):
        if int(source_id) == int(target_id):
            raise HTTPException(400, "A gang cannot target itself")
        row = one(db, "SELECT id,name,tag FROM v24_gangs WHERE id=:g", g=target_id)
        if not row:
            raise HTTPException(404, "Target gang not found")
        return dict(row)

    def utc_week(now=None):
        current = now or datetime.now(timezone.utc)
        current = current.astimezone(timezone.utc)
        start = (current - timedelta(days=current.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=7)
        key = f"{start.isocalendar().year}-W{start.isocalendar().week:02d}"
        return key, int(start.timestamp()), int(end.timestamp())

    def season_rows(db, start_at, end_at):
        rows = db.execute(text("""WITH activity_totals AS (
                SELECT gang_id,COUNT(*) AS activities,
                    COALESCE(SUM(influence_reward),0) AS activity_influence,
                    COALESCE(SUM(diamond_reward),0) AS activity_diamonds
                FROM v73_gang_activities
                WHERE status='completed' AND completed_at>=:s AND completed_at<:e
                GROUP BY gang_id
            ), training_totals AS (
                SELECT gang_id,COUNT(*) AS training_sessions
                FROM v73_gang_training
                WHERE completed_at>=:s AND completed_at<:e
                GROUP BY gang_id
            )
            SELECT g.id AS gang_id,g.name,g.tag,
                COALESCE(a.activities,0) AS activities,
                COALESCE(a.activity_influence,0) AS activity_influence,
                COALESCE(a.activity_diamonds,0) AS activity_diamonds,
                COALESCE(t.training_sessions,0) AS training_sessions
            FROM v24_gangs g
            LEFT JOIN activity_totals a ON a.gang_id=g.id
            LEFT JOIN training_totals t ON t.gang_id=g.id"""), {"s": start_at, "e": end_at}).mappings().all()
        result = []
        for row in rows:
            activities = int(row["activities"] or 0)
            training = int(row["training_sessions"] or 0)
            influence = int(row["activity_influence"] or 0)
            diamonds = int(row["activity_diamonds"] or 0)
            score = activities * 100 + influence + diamonds * 50 + training * 2
            if score > 0:
                result.append({
                    "gang_id": int(row["gang_id"]), "name": row["name"], "tag": row["tag"],
                    "activities": activities, "training_sessions": training,
                    "influence_earned": influence, "diamonds_earned": diamonds, "score": score,
                })
        result.sort(key=lambda item: (-item["score"], item["gang_id"]))
        for index, item in enumerate(result, start=1):
            item["rank"] = index
        return result

    def diplomacy_payload(db, gang):
        now = int(time.time())
        # Expire unanswered proposals and close wars whose fixed term elapsed.
        db.execute(text("""UPDATE v77_gang_alliances SET status='expired',active_pair_key=NULL,ended_at=:n
            WHERE status='pending' AND expires_at<=:n AND (left_gang_id=:g OR right_gang_id=:g)"""),
            {"n": now, "g": gang["gang_id"]})
        db.execute(text("""UPDATE v77_gang_wars SET status='completed',active_pair_key=NULL,
            closed_at=:n,closed_reason='term_elapsed'
            WHERE status='active' AND ends_at<=:n AND (left_gang_id=:g OR right_gang_id=:g)"""),
            {"n": now, "g": gang["gang_id"]})
        alliances = [dict(x) for x in db.execute(text("""SELECT a.id,a.left_gang_id,a.right_gang_id,
            a.status,a.proposed_by,a.created_at,a.expires_at,a.accepted_at,
            l.name AS left_name,r.name AS right_name
            FROM v77_gang_alliances a JOIN v24_gangs l ON l.id=a.left_gang_id
            JOIN v24_gangs r ON r.id=a.right_gang_id
            WHERE a.left_gang_id=:g OR a.right_gang_id=:g
            ORDER BY a.id DESC LIMIT 30"""), {"g": gang["gang_id"]}).mappings().all()]
        wars = [dict(x) for x in db.execute(text("""SELECT w.id,w.left_gang_id,w.right_gang_id,
            w.status,w.proposed_by,w.created_at,w.expires_at,w.accepted_at,w.ends_at,w.closed_reason,
            l.name AS left_name,r.name AS right_name
            FROM v77_gang_wars w JOIN v24_gangs l ON l.id=w.left_gang_id
            JOIN v24_gangs r ON r.id=w.right_gang_id
            WHERE w.left_gang_id=:g OR w.right_gang_id=:g
            ORDER BY w.id DESC LIMIT 30"""), {"g": gang["gang_id"]}).mappings().all()]
        active_alliances = sum(1 for item in alliances if item["status"] == "active")
        return {
            "version": "V77", "gang_id": gang["gang_id"], "rank": gang["rank"],
            "alliances": alliances, "wars": wars,
            "active_alliance_count": active_alliances, "alliance_limit": ALLIANCE_LIMIT,
            "permissions": {"propose": gang["rank"] in ("leader", "deputy"),
                "accept": gang["rank"] in ("leader", "deputy"),
                "end": gang["rank"] in ("leader", "deputy")},
        }

    @app.get("/v77/gangs/diplomacy")
    def v77_diplomacy(account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        result = diplomacy_payload(db, gang)
        db.commit()
        return result

    @app.post("/v77/gangs/alliances/propose")
    def v77_alliance_propose(data: GangTargetIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        require_leadership(gang)
        target = target_gang(db, gang["gang_id"], data.target_gang_id)
        left, right, pair_key = pair_ids(gang["gang_id"], target["id"])
        active_count = one(db, """SELECT COUNT(*) AS n FROM v77_gang_alliances
            WHERE status IN ('pending','active') AND (left_gang_id=:g OR right_gang_id=:g)""",
            g=gang["gang_id"])["n"]
        target_active_count = one(db, """SELECT COUNT(*) AS n FROM v77_gang_alliances
            WHERE status IN ('pending','active') AND (left_gang_id=:g OR right_gang_id=:g)""",
            g=target["id"])["n"]
        if int(active_count) >= ALLIANCE_LIMIT or int(target_active_count) >= ALLIANCE_LIMIT:
            raise HTTPException(409, "Either gang has reached its three-alliance limit")
        existing = one(db, """SELECT id,status FROM v77_gang_alliances
            WHERE left_gang_id=:l AND right_gang_id=:r AND status IN ('pending','active')""",
            l=left, r=right)
        if existing:
            raise HTTPException(409, "An alliance proposal or active pact already exists")
        now = int(time.time())
        try:
            inserted = db.execute(text("""INSERT INTO v77_gang_alliances
                (left_gang_id,right_gang_id,active_pair_key,status,proposed_by,created_at,expires_at)
                VALUES(:l,:r,:p,'pending',:a,:n,:e) RETURNING id"""),
                {"l": left, "r": right, "p": pair_key, "a": account.id,
                 "n": now, "e": now + ALLIANCE_REQUEST_TTL}).first()
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(409, "Alliance request conflicts with an existing diplomatic agreement")
        return {"success": True, "alliance_id": int(inserted[0]), "status": "pending",
                "target_gang": target, "expires_at": now + ALLIANCE_REQUEST_TTL}

    @app.post("/v77/gangs/alliances/{alliance_id}/accept")
    def v77_alliance_accept(alliance_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        require_leadership(gang)
        pact = one(db, "SELECT * FROM v77_gang_alliances WHERE id=:i", i=alliance_id)
        if not pact or gang["gang_id"] not in (pact["left_gang_id"], pact["right_gang_id"]):
            raise HTTPException(404, "Alliance request not found")
        if int(pact["proposed_by"]) == int(account.id):
            raise HTTPException(403, "The proposing leader cannot accept their own request")
        if pact["status"] != "pending" or int(pact["expires_at"]) <= int(time.time()):
            raise HTTPException(409, "Alliance request is no longer pending")
        now = int(time.time())
        changed = db.execute(text("""UPDATE v77_gang_alliances SET status='active',accepted_at=:n
            WHERE id=:i AND status='pending' AND expires_at>:n"""), {"n": now, "i": alliance_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Alliance request was already processed")
        db.commit()
        return {"success": True, "alliance_id": alliance_id, "status": "active"}

    @app.post("/v77/gangs/alliances/{alliance_id}/end")
    def v77_alliance_end(alliance_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        require_leadership(gang)
        pact = one(db, "SELECT * FROM v77_gang_alliances WHERE id=:i", i=alliance_id)
        if not pact or gang["gang_id"] not in (pact["left_gang_id"], pact["right_gang_id"]):
            raise HTTPException(404, "Alliance not found")
        if pact["status"] != "active":
            raise HTTPException(409, "Only an active alliance can be ended")
        now = int(time.time())
        db.execute(text("""UPDATE v77_gang_alliances SET status='ended',
            active_pair_key=NULL,ended_at=:n WHERE id=:i AND status='active'"""),
            {"n": now, "i": alliance_id})
        db.commit()
        return {"success": True, "alliance_id": alliance_id, "status": "ended"}

    @app.post("/v77/gangs/wars/propose")
    def v77_war_propose(data: GangTargetIn, account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        require_leadership(gang)
        target = target_gang(db, gang["gang_id"], data.target_gang_id)
        left, right, pair_key = pair_ids(gang["gang_id"], target["id"])
        allied = one(db, """SELECT id FROM v77_gang_alliances
            WHERE left_gang_id=:l AND right_gang_id=:r AND status='active'""", l=left, r=right)
        if allied:
            raise HTTPException(409, "An active alliance must be ended before declaring war")
        existing = one(db, """SELECT id,status FROM v77_gang_wars
            WHERE left_gang_id=:l AND right_gang_id=:r AND active_pair_key IS NOT NULL""",
            l=left, r=right)
        if existing:
            raise HTTPException(409, "A war request or active war already exists")
        now = int(time.time())
        try:
            inserted = db.execute(text("""INSERT INTO v77_gang_wars
                (left_gang_id,right_gang_id,active_pair_key,status,proposed_by,created_at,expires_at)
                VALUES(:l,:r,:p,'pending',:a,:n,:e) RETURNING id"""),
                {"l": left, "r": right, "p": pair_key, "a": account.id,
                 "n": now, "e": now + WAR_REQUEST_TTL}).first()
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(409, "War proposal conflicts with an existing request")
        return {"success": True, "war_id": int(inserted[0]), "status": "pending",
                "target_gang": target, "expires_at": now + WAR_REQUEST_TTL,
                "response_window_seconds": WAR_REQUEST_TTL}

    @app.post("/v77/gangs/wars/{war_id}/accept")
    def v77_war_accept(war_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        require_leadership(gang)
        war = one(db, "SELECT * FROM v77_gang_wars WHERE id=:i", i=war_id)
        if not war or gang["gang_id"] not in (war["left_gang_id"], war["right_gang_id"]):
            raise HTTPException(404, "War proposal not found")
        if int(war["proposed_by"]) == int(account.id):
            raise HTTPException(403, "The proposing leader cannot accept their own declaration")
        if war["status"] != "pending" or int(war["expires_at"]) <= int(time.time()):
            raise HTTPException(409, "War proposal is no longer pending")
        now = int(time.time())
        changed = db.execute(text("""UPDATE v77_gang_wars SET status='active',accepted_at=:n,ends_at=:e
            WHERE id=:i AND status='pending' AND expires_at>:n"""),
            {"n": now, "e": now + WAR_DURATION, "i": war_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "War proposal was already processed")
        db.commit()
        return {"success": True, "war_id": war_id, "status": "active",
                "starts_at": now, "ends_at": now + WAR_DURATION,
                "duration_seconds": WAR_DURATION,
                "scoring": "disabled_until_server_verified_combat_objectives_are_integrated"}

    @app.post("/v77/gangs/wars/{war_id}/reject")
    def v77_war_reject(war_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        require_leadership(gang)
        war = one(db, "SELECT * FROM v77_gang_wars WHERE id=:i", i=war_id)
        if not war or gang["gang_id"] not in (war["left_gang_id"], war["right_gang_id"]):
            raise HTTPException(404, "War proposal not found")
        if int(war["proposed_by"]) == int(account.id):
            raise HTTPException(403, "The proposing leader cannot reject their own declaration")
        if war["status"] != "pending":
            raise HTTPException(409, "War proposal is no longer pending")
        db.execute(text("""UPDATE v77_gang_wars SET status='rejected',
            active_pair_key=NULL,closed_at=:n,closed_reason='rejected'
            WHERE id=:i AND status='pending'"""), {"n": int(time.time()), "i": war_id})
        db.commit()
        return {"success": True, "war_id": war_id, "status": "rejected"}

    @app.get("/v77/gangs/seasons/current")
    def v77_season_current(account=Depends(current_account), db=Depends(db_dep)):
        membership(db, account.id)
        key, start_at, end_at = utc_week()
        standings = season_rows(db, start_at, end_at)
        return {"season_key": key, "starts_at": start_at, "ends_at": end_at,
                "state": "live", "scoring": "completed V73 activities plus completed training attendance",
                "standings": standings[:50], "reward_preview": SEASON_REWARDS}

    @app.get("/v77/gangs/seasons/history")
    def v77_season_history(account=Depends(current_account), db=Depends(db_dep)):
        membership(db, account.id)
        now = datetime.now(timezone.utc)
        _, current_start, _ = utc_week(now)
        history = []
        for weeks_ago in range(1, 9):
            start_at = current_start - weeks_ago * 7 * 86400
            end_at = start_at + 7 * 86400
            start_dt = datetime.fromtimestamp(start_at, timezone.utc)
            iso = start_dt.isocalendar()
            standings = season_rows(db, start_at, end_at)
            history.append({"season_key": f"{iso.year}-W{iso.week:02d}",
                "starts_at": start_at, "ends_at": end_at, "standings": standings[:10]})
        return {"seasons": history}

    @app.post("/v77/gangs/seasons/previous/claim")
    def v77_season_claim(account=Depends(current_account), db=Depends(db_dep)):
        gang = membership(db, account.id)
        require_leadership(gang)
        now_dt = datetime.now(timezone.utc)
        current_key, current_start, _ = utc_week(now_dt)
        previous_start = current_start - 7 * 86400
        previous_end = current_start
        previous_dt = datetime.fromtimestamp(previous_start, timezone.utc)
        iso = previous_dt.isocalendar()
        season_key = f"{iso.year}-W{iso.week:02d}"
        standings = season_rows(db, previous_start, previous_end)
        placement = next((row for row in standings if row["gang_id"] == gang["gang_id"]), None)
        if not placement:
            raise HTTPException(409, "This gang did not earn a reward in the previous season")
        rank = int(placement["rank"])
        if rank <= 3:
            reward = dict(SEASON_REWARDS[rank])
        elif rank <= 10:
            reward = dict(PARTICIPATION_REWARD)
        else:
            raise HTTPException(409, "Only the top ten gangs qualify for the season reward")
        try:
            inserted = db.execute(text("""INSERT INTO v77_gang_season_claims
                (gang_id,season_key,rank,score,cash,diamonds,influence,claimed_by,claimed_at)
                VALUES(:g,:k,:r,:s,:c,:d,:i,:a,:n)
                ON CONFLICT(gang_id,season_key) DO NOTHING RETURNING id"""),
                {"g": gang["gang_id"], "k": season_key, "r": rank, "s": placement["score"],
                 "c": reward["cash"], "d": reward["diamonds"], "i": reward["influence"],
                 "a": account.id, "n": int(time.time())}).first()
            if not inserted:
                raise HTTPException(409, "Season reward has already been claimed by this gang")
            db.execute(text("""INSERT INTO v73_gang_economy
                (gang_id,cash,diamonds,influence,updated_at)
                VALUES(:g,:c,:d,:i,:n)
                ON CONFLICT(gang_id) DO UPDATE SET cash=v73_gang_economy.cash+:c,
                    diamonds=v73_gang_economy.diamonds+:d,
                    influence=v73_gang_economy.influence+:i,updated_at=:n"""),
                {"g": gang["gang_id"], "c": reward["cash"], "d": reward["diamonds"],
                 "i": reward["influence"], "n": int(time.time())})
            for currency, amount in reward.items():
                if amount:
                    db.execute(text("""INSERT INTO v73_gang_ledger
                        (gang_id,account_id,currency,delta,reason,created_at)
                        VALUES(:g,:a,:c,:d,:r,:n)"""),
                        {"g": gang["gang_id"], "a": account.id, "c": currency,
                         "d": amount, "r": "season:" + season_key, "n": int(time.time())})
            db.commit()
        except HTTPException:
            db.rollback()
            raise
        except Exception:
            db.rollback()
            raise HTTPException(409, "Season settlement conflicted; refresh and retry")
        return {"success": True, "season_key": season_key, "rank": rank,
                "score": placement["score"], "rewards": reward, "claimed_once": True}
