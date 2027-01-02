"""V77 gang diplomacy: bilateral alliances and formal, time-bounded war declarations.

Weekly gang seasons are already implemented by app.v77_gang_seasons and remain
owned by that module. This module deliberately does not create or modify its
season tables, routes, scoring or reward ledger.
"""
from __future__ import annotations

import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


ALLIANCE_LIMIT = 3
ALLIANCE_REQUEST_TTL = 7 * 86400
WAR_REQUEST_TTL = 24 * 3600
WAR_DURATION = 48 * 3600


class GangTargetIn(BaseModel):
    target_gang_id: int = Field(gt=0)


def register_v77_gang_diplomacy(app, engine, current_account, db_dep):
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    statements = [
        f"""CREATE TABLE IF NOT EXISTS v77_gang_alliances (
            id {id_column}, left_gang_id INTEGER NOT NULL, right_gang_id INTEGER NOT NULL,
            active_pair_key VARCHAR(48), status VARCHAR(16) NOT NULL,
            proposed_by INTEGER NOT NULL, created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL, accepted_at INTEGER, ended_at INTEGER)""",
        f"""CREATE TABLE IF NOT EXISTS v77_gang_wars (
            id {id_column}, left_gang_id INTEGER NOT NULL, right_gang_id INTEGER NOT NULL,
            active_pair_key VARCHAR(48), status VARCHAR(16) NOT NULL,
            proposed_by INTEGER NOT NULL, created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL, accepted_at INTEGER, ends_at INTEGER,
            closed_at INTEGER, closed_reason VARCHAR(32) NOT NULL DEFAULT '')""",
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
        row = one(db, """SELECT g.id AS gang_id,g.name,g.tag,m.rank,member_account.server_id AS server_id
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:a AND m.active=1 AND member_account.server_id=gang_owner.server_id""", a=account_id)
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

    def require_pair_server(db, gang, other_gang_id):
        other = one(db, """SELECT g.id FROM v24_gangs g
            JOIN accounts owner ON owner.id=g.owner_account_id
            WHERE g.id=:gang AND owner.server_id=:server""",
            gang=other_gang_id, server=gang["server_id"])
        if not other:
            raise HTTPException(404, "Diplomatic agreement not found on this server")

    def pair_ids(first, second):
        left, right = sorted((int(first), int(second)))
        return left, right, f"{left}:{right}"

    def active_alliance_count(db, gang_id, server_id, now):
        row = one(db, """SELECT COUNT(*) AS n FROM v77_gang_alliances a
            WHERE (a.status='active' OR (a.status='pending' AND a.expires_at>:now))
              AND (a.left_gang_id=:gang OR a.right_gang_id=:gang)
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN a.left_gang_id=:gang
                    THEN a.right_gang_id ELSE a.left_gang_id END
                  AND owner.server_id=:server)""",
            gang=gang_id, server=server_id, now=now)
        return int(row["n"] if row else 0)

    def target_gang(db, source_id, target_id):
        if int(source_id) == int(target_id):
            raise HTTPException(400, "A gang cannot target itself")
        row = one(db, """SELECT target.id,target.name,target.tag
            FROM v24_gangs source
            JOIN accounts source_owner ON source_owner.id=source.owner_account_id
            JOIN v24_gangs target ON target.id=:target
            JOIN accounts target_owner ON target_owner.id=target.owner_account_id
            WHERE source.id=:source AND source_owner.server_id=target_owner.server_id""",
            source=source_id,target=target_id)
        if not row:
            raise HTTPException(404, "Target gang not found on this server")
        return dict(row)

    def diplomacy_payload(db, gang):
        now = int(time.time())
        db.execute(text("""UPDATE v77_gang_alliances SET status='expired',active_pair_key=NULL,ended_at=:n
            WHERE status='pending' AND expires_at<=:n AND (left_gang_id=:g OR right_gang_id=:g)
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN left_gang_id=:g THEN right_gang_id ELSE left_gang_id END
                  AND owner.server_id=:server)"""),
            {"n": now, "g": gang["gang_id"], "server": gang["server_id"]})
        db.execute(text("""UPDATE v77_gang_wars SET status='completed',active_pair_key=NULL,
            closed_at=:n,closed_reason='term_elapsed'
            WHERE status='active' AND ends_at<=:n AND (left_gang_id=:g OR right_gang_id=:g)
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN left_gang_id=:g THEN right_gang_id ELSE left_gang_id END
                  AND owner.server_id=:server)"""),
            {"n": now, "g": gang["gang_id"], "server": gang["server_id"]})
        db.execute(text("""UPDATE v77_gang_wars SET status='expired',active_pair_key=NULL,
            closed_at=:n,closed_reason='request_expired'
            WHERE status='pending' AND expires_at<=:n AND (left_gang_id=:g OR right_gang_id=:g)
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN left_gang_id=:g THEN right_gang_id ELSE left_gang_id END
                  AND owner.server_id=:server)"""),
            {"n": now, "g": gang["gang_id"], "server": gang["server_id"]})
        alliances = [dict(x) for x in db.execute(text("""SELECT a.id,a.left_gang_id,a.right_gang_id,
            a.status,a.proposed_by,a.created_at,a.expires_at,a.accepted_at,
            l.name AS left_name,r.name AS right_name
            FROM v77_gang_alliances a JOIN v24_gangs l ON l.id=a.left_gang_id
            JOIN v24_gangs r ON r.id=a.right_gang_id
            JOIN accounts left_owner ON left_owner.id=l.owner_account_id
            JOIN accounts right_owner ON right_owner.id=r.owner_account_id
            WHERE (a.left_gang_id=:g OR a.right_gang_id=:g)
              AND left_owner.server_id=:server AND right_owner.server_id=:server
            ORDER BY a.id DESC LIMIT 30"""), {"g": gang["gang_id"], "server": gang["server_id"]}).mappings().all()]
        wars = [dict(x) for x in db.execute(text("""SELECT w.id,w.left_gang_id,w.right_gang_id,
            w.status,w.proposed_by,w.created_at,w.expires_at,w.accepted_at,w.ends_at,w.closed_reason,
            l.name AS left_name,r.name AS right_name
            FROM v77_gang_wars w JOIN v24_gangs l ON l.id=w.left_gang_id
            JOIN v24_gangs r ON r.id=w.right_gang_id
            JOIN accounts left_owner ON left_owner.id=l.owner_account_id
            JOIN accounts right_owner ON right_owner.id=r.owner_account_id
            WHERE (w.left_gang_id=:g OR w.right_gang_id=:g)
              AND left_owner.server_id=:server AND right_owner.server_id=:server
            ORDER BY w.id DESC LIMIT 30"""), {"g": gang["gang_id"], "server": gang["server_id"]}).mappings().all()]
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
        conflicting_war = one(db, """SELECT id FROM v77_gang_wars
            WHERE left_gang_id=:l AND right_gang_id=:r
              AND ((status='pending' AND expires_at>:now) OR (status='active' AND ends_at>:now))""",
            l=left, r=right, now=int(time.time()))
        if conflicting_war:
            raise HTTPException(409, "Resolve the pending or active war before proposing an alliance")
        now = int(time.time())
        db.execute(text("""UPDATE v77_gang_alliances SET status='expired',active_pair_key=NULL,ended_at=:n
            WHERE status='pending' AND expires_at<=:n AND
            ((left_gang_id=:l AND right_gang_id=:r) OR (left_gang_id=:r AND right_gang_id=:l))"""),
            {"n": now, "l": left, "r": right})
        db.execute(text("""UPDATE v77_gang_wars SET status='expired',active_pair_key=NULL,
            closed_at=:n,closed_reason='request_expired'
            WHERE status='pending' AND expires_at<=:n AND left_gang_id=:l AND right_gang_id=:r"""),
            {"n": now, "l": left, "r": right})
        db.execute(text("""UPDATE v77_gang_wars SET status='completed',active_pair_key=NULL,
            closed_at=:n,closed_reason='term_elapsed'
            WHERE status='active' AND ends_at<=:n AND left_gang_id=:l AND right_gang_id=:r"""),
            {"n": now, "l": left, "r": right})
        active_count = active_alliance_count(db, gang["gang_id"], gang["server_id"], now)
        target_active_count = active_alliance_count(db, target["id"], gang["server_id"], now)
        if active_count >= ALLIANCE_LIMIT or target_active_count >= ALLIANCE_LIMIT:
            raise HTTPException(409, "Either gang has reached its three-alliance limit")
        existing = one(db, """SELECT id,status FROM v77_gang_alliances
            WHERE left_gang_id=:l AND right_gang_id=:r AND status IN ('pending','active')""",
            l=left, r=right)
        if existing:
            raise HTTPException(409, "An alliance proposal or active pact already exists")
        try:
            inserted = db.execute(text("""INSERT INTO v77_gang_alliances
                (left_gang_id,right_gang_id,active_pair_key,status,proposed_by,created_at,expires_at)
                VALUES(:l,:r,:p,'pending',:a,:n,:e) RETURNING id"""),
                {"l": left, "r": right, "p": pair_key, "a": account.id,
                 "n": now, "e": now + ALLIANCE_REQUEST_TTL}).first()
            db.commit()
        except IntegrityError:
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
        other_gang_id = int(pact["right_gang_id"] if int(pact["left_gang_id"]) == int(gang["gang_id"])
            else pact["left_gang_id"])
        require_pair_server(db, gang, other_gang_id)
        now = int(time.time())
        counts = active_alliance_count(db, gang["gang_id"], gang["server_id"], now)
        other_counts = active_alliance_count(db, other_gang_id, gang["server_id"], now)
        if counts > ALLIANCE_LIMIT or other_counts > ALLIANCE_LIMIT:
            raise HTTPException(409, "Either gang has reached its three-alliance limit")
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
        other_gang_id = int(pact["right_gang_id"] if int(pact["left_gang_id"]) == int(gang["gang_id"])
            else pact["left_gang_id"])
        require_pair_server(db, gang, other_gang_id)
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
            WHERE left_gang_id=:l AND right_gang_id=:r
              AND (status='active' OR (status='pending' AND expires_at>:now))""",
            l=left, r=right, now=int(time.time()))
        if allied:
            raise HTTPException(409, "An active alliance must be ended before declaring war")
        now = int(time.time())
        db.execute(text("""UPDATE v77_gang_wars SET status='expired',active_pair_key=NULL,
            closed_at=:n,closed_reason='request_expired'
            WHERE status='pending' AND expires_at<=:n
              AND (left_gang_id IN (:source,:target) OR right_gang_id IN (:source,:target))
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN left_gang_id=:source OR left_gang_id=:target
                    THEN right_gang_id ELSE left_gang_id END
                  AND owner.server_id=:server)"""),
            {"n": now, "source": gang["gang_id"], "target": target["id"],
             "server": gang["server_id"]})
        db.execute(text("""UPDATE v77_gang_alliances SET status='expired',active_pair_key=NULL,ended_at=:n
            WHERE status='pending' AND expires_at<=:n
              AND (left_gang_id IN (:source,:target) OR right_gang_id IN (:source,:target))
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN left_gang_id=:source OR left_gang_id=:target
                    THEN right_gang_id ELSE left_gang_id END
                  AND owner.server_id=:server)"""),
            {"n": now, "source": gang["gang_id"], "target": target["id"],
             "server": gang["server_id"]})
        db.execute(text("""UPDATE v77_gang_wars SET status='completed',active_pair_key=NULL,
            closed_at=:n,closed_reason='term_elapsed'
            WHERE status='active' AND ends_at<=:n
              AND (left_gang_id IN (:source,:target) OR right_gang_id IN (:source,:target))
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN left_gang_id=:source OR left_gang_id=:target
                    THEN right_gang_id ELSE left_gang_id END
                  AND owner.server_id=:server)"""),
            {"n": now, "source": gang["gang_id"], "target": target["id"],
             "server": gang["server_id"]})
        existing = one(db, """SELECT id,status FROM v77_gang_wars
            WHERE active_pair_key IS NOT NULL
              AND (left_gang_id IN (:source,:target) OR right_gang_id IN (:source,:target))
              AND EXISTS (SELECT 1 FROM v24_gangs other
                JOIN accounts owner ON owner.id=other.owner_account_id
                WHERE other.id=CASE WHEN left_gang_id=:source OR left_gang_id=:target
                    THEN right_gang_id ELSE left_gang_id END
                  AND owner.server_id=:server)
            ORDER BY id DESC LIMIT 1""",
            source=gang["gang_id"], target=target["id"], server=gang["server_id"])
        if existing:
            raise HTTPException(409, "Each gang may participate in only one pending or active war at a time")
        try:
            inserted = db.execute(text("""INSERT INTO v77_gang_wars
                (left_gang_id,right_gang_id,active_pair_key,status,proposed_by,created_at,expires_at)
                VALUES(:l,:r,:p,'pending',:a,:n,:e) RETURNING id"""),
                {"l": left, "r": right, "p": pair_key, "a": account.id,
                 "n": now, "e": now + WAR_REQUEST_TTL}).first()
            db.commit()
        except IntegrityError:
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
        other_gang_id = int(war["right_gang_id"] if int(war["left_gang_id"]) == int(gang["gang_id"])
            else war["left_gang_id"])
        require_pair_server(db, gang, other_gang_id)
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
        other_gang_id = int(war["right_gang_id"] if int(war["left_gang_id"]) == int(gang["gang_id"])
            else war["left_gang_id"])
        require_pair_server(db, gang, other_gang_id)
        if int(war["proposed_by"]) == int(account.id):
            raise HTTPException(403, "The proposing leader cannot reject their own declaration")
        if war["status"] != "pending":
            raise HTTPException(409, "War proposal is no longer pending")
        db.execute(text("""UPDATE v77_gang_wars SET status='rejected',
            active_pair_key=NULL,closed_at=:n,closed_reason='rejected'
            WHERE id=:i AND status='pending'"""), {"n": int(time.time()), "i": war_id})
        db.commit()
        return {"success": True, "war_id": war_id, "status": "rejected"}

    return None
