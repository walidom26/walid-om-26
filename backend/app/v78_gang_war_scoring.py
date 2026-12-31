"""V78: server-verified scoring and final results for formal gang wars.

Only completed V73 field activities can create score events. The client cannot
submit points, choose a winner, or claim a combat result. This intentionally
does not treat attendance/training or elapsed war time as combat evidence.
"""
from __future__ import annotations

import time

from fastapi import Depends, HTTPException
from sqlalchemy import text


POINTS_PER_VERIFIED_ACTIVITY = 100


def record_verified_activity(db, *, activity_id: int, gang_id: int,
                             account_id: int, activity_key: str,
                             completed_at: int) -> dict | None:
    """Record one already-validated V73 activity inside its reward transaction."""
    now = int(completed_at)
    valid_member = db.execute(text("""SELECT 1 FROM v24_gang_members m
        JOIN v24_gangs g ON g.id=m.gang_id
        JOIN accounts member_account ON member_account.id=m.account_id
        JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
        WHERE m.gang_id=:gang AND m.account_id=:account AND m.active=1
          AND member_account.server_id=gang_owner.server_id"""),
        {"gang": int(gang_id), "account": int(account_id)}).first()
    if not valid_member:
        return None
    war = db.execute(text("""SELECT w.id,w.left_gang_id,w.right_gang_id
        FROM v77_gang_wars w
        JOIN v24_gangs left_gang ON left_gang.id=w.left_gang_id
        JOIN v24_gangs right_gang ON right_gang.id=w.right_gang_id
        JOIN accounts left_owner ON left_owner.id=left_gang.owner_account_id
        JOIN accounts right_owner ON right_owner.id=right_gang.owner_account_id
        JOIN v24_gangs current_gang ON current_gang.id=:gang
        JOIN accounts current_owner ON current_owner.id=current_gang.owner_account_id
        WHERE w.status='active' AND w.active_pair_key IS NOT NULL
          AND w.accepted_at<=:now AND w.ends_at>:now
          AND (w.left_gang_id=:gang OR w.right_gang_id=:gang)
          AND left_owner.server_id=current_owner.server_id
          AND right_owner.server_id=current_owner.server_id
        ORDER BY w.accepted_at DESC,w.id DESC LIMIT 1"""),
        {"now": now, "gang": int(gang_id)}).mappings().first()
    if not war:
        return None
    war_id = int(war["id"])
    points = POINTS_PER_VERIFIED_ACTIVITY
    inserted = db.execute(text("""INSERT INTO v78_gang_war_score_events
        (activity_id,war_id,gang_id,account_id,activity_key,points,created_at)
        VALUES(:activity,:war,:gang,:account,:activity_key,:points,:created)
        ON CONFLICT(activity_id) DO NOTHING"""),
        {"activity": int(activity_id), "war": war_id, "gang": int(gang_id),
         "account": int(account_id), "activity_key": str(activity_key),
         "points": points, "created": now})
    if inserted.rowcount != 1:
        return {"war_id": war_id, "points_added": 0, "duplicate": True}
    db.execute(text("""INSERT INTO v78_gang_war_scores
        (war_id,gang_id,points,verified_activities,updated_at)
        VALUES(:war,:gang,:points,1,:now)
        ON CONFLICT(war_id,gang_id) DO UPDATE SET
          points=points+excluded.points,
          verified_activities=verified_activities+1,
          updated_at=excluded.updated_at"""),
        {"war": war_id, "gang": int(gang_id), "points": points, "now": now})
    return {"war_id": war_id, "points_added": points, "duplicate": False}


def register_v78_gang_war_scoring(app, engine, current_account, db_dep):
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v78_gang_war_score_events (
            activity_id INTEGER PRIMARY KEY, war_id INTEGER NOT NULL,
            gang_id INTEGER NOT NULL, account_id INTEGER NOT NULL,
            activity_key VARCHAR(40) NOT NULL, points INTEGER NOT NULL,
            created_at INTEGER NOT NULL)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v78_war_score_events
            ON v78_gang_war_score_events(war_id,gang_id,created_at)"""))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v78_gang_war_scores (
            war_id INTEGER NOT NULL, gang_id INTEGER NOT NULL,
            points INTEGER NOT NULL DEFAULT 0,
            verified_activities INTEGER NOT NULL DEFAULT 0,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY(war_id,gang_id))"""))
        conn.execute(text("""CREATE TABLE IF NOT EXISTS v78_gang_war_results (
            war_id INTEGER PRIMARY KEY, status VARCHAR(16) NOT NULL,
            winner_gang_id INTEGER, left_points INTEGER NOT NULL,
            right_points INTEGER NOT NULL, finalized_by INTEGER NOT NULL,
            finalized_at INTEGER NOT NULL)"""))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def require_gang(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,g.tag,m.rank
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:account AND m.active=1 AND member_account.server_id=gang_owner.server_id""", account=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:account AND gang_id=:gang""",
            account=account_id, gang=row["gang_id"])
        result = dict(row)
        result["rank"] = assigned["rank_key"] if assigned else {
            "officer": "captain", "member": "recruit"
        }.get(row["rank"], row["rank"])
        return result

    def leadership(gang):
        if gang["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Gang leader or deputy required")

    def load_war(db, war_id, gang_id, server_id):
        war = one(db, """SELECT w.*,l.name AS left_name,r.name AS right_name
            FROM v77_gang_wars w
            JOIN v24_gangs l ON l.id=w.left_gang_id
            JOIN v24_gangs r ON r.id=w.right_gang_id
            JOIN accounts left_owner ON left_owner.id=l.owner_account_id
            JOIN accounts right_owner ON right_owner.id=r.owner_account_id
            WHERE w.id=:war AND left_owner.server_id=:server AND right_owner.server_id=:server""",
            war=war_id, server=server_id)
        if not war or int(gang_id) not in (int(war["left_gang_id"]), int(war["right_gang_id"])):
            raise HTTPException(404, "Gang war not found")
        return dict(war)

    def score_payload(db, war):
        rows = {int(row["gang_id"]): dict(row) for row in db.execute(text("""
            SELECT gang_id,points,verified_activities,updated_at
            FROM v78_gang_war_scores WHERE war_id=:war"""),
            {"war": war["id"]}).mappings().all()}
        left = rows.get(int(war["left_gang_id"]), {
            "gang_id": int(war["left_gang_id"]), "points": 0,
            "verified_activities": 0, "updated_at": None})
        right = rows.get(int(war["right_gang_id"]), {
            "gang_id": int(war["right_gang_id"]), "points": 0,
            "verified_activities": 0, "updated_at": None})
        result = one(db, "SELECT * FROM v78_gang_war_results WHERE war_id=:war", war=war["id"])
        return {
            "version": "V78", "war_id": int(war["id"]),
            "status": war["status"], "ends_at": int(war["ends_at"] or 0),
            "left": {"gang_id": left["gang_id"], "gang_name": war["left_name"],
                     "points": int(left["points"]), "verified_activities": int(left["verified_activities"])},
            "right": {"gang_id": right["gang_id"], "gang_name": war["right_name"],
                      "points": int(right["points"]), "verified_activities": int(right["verified_activities"])},
            "scoring_policy": {"source": "server_completed_v73_field_activities",
                "points_per_activity": POINTS_PER_VERIFIED_ACTIVITY,
                "client_submitted_scores": False,
                "training_attendance_counts": False},
            "final_result": dict(result) if result else None,
        }

    @app.get("/v78/gangs/wars/{war_id}/score")
    def v78_war_score(war_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        war = load_war(db, war_id, gang["gang_id"], account.server_id)
        return score_payload(db, war)

    @app.post("/v78/gangs/wars/{war_id}/finalize")
    def v78_war_finalize(war_id: int, account=Depends(current_account), db=Depends(db_dep)):
        gang = require_gang(db, account.id)
        leadership(gang)
        war = load_war(db, war_id, gang["gang_id"], account.server_id)
        existing = one(db, "SELECT * FROM v78_gang_war_results WHERE war_id=:war", war=war_id)
        if existing:
            return {"success": True, "war_id": war_id, "already_finalized": True, "result": dict(existing)}
        now = int(time.time())
        if war["status"] not in ("active", "completed") or int(war["ends_at"] or 0) > now:
            raise HTTPException(409, "War can only be finalized after its scheduled end")
        left = one(db, "SELECT points FROM v78_gang_war_scores WHERE war_id=:war AND gang_id=:gang",
                   war=war_id, gang=war["left_gang_id"])
        right = one(db, "SELECT points FROM v78_gang_war_scores WHERE war_id=:war AND gang_id=:gang",
                    war=war_id, gang=war["right_gang_id"])
        left_points = int(left["points"]) if left else 0
        right_points = int(right["points"]) if right else 0
        winner = (int(war["left_gang_id"]) if left_points > right_points else
                  int(war["right_gang_id"]) if right_points > left_points else None)
        status = "decided" if winner is not None else "draw"
        inserted = db.execute(text("""INSERT INTO v78_gang_war_results
            (war_id,status,winner_gang_id,left_points,right_points,finalized_by,finalized_at)
            VALUES(:war,:status,:winner,:left,:right,:actor,:now)
            ON CONFLICT(war_id) DO NOTHING"""),
            {"war": war_id, "status": status, "winner": winner,
             "left": left_points, "right": right_points,
             "actor": account.id, "now": now})
        created = inserted.rowcount == 1
        db.commit()
        final = one(db, "SELECT * FROM v78_gang_war_results WHERE war_id=:war", war=war_id)
        return {"success": True, "war_id": war_id, "already_finalized": not created, "result": dict(final)}
