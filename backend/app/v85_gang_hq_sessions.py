"""V85: server-issued gang HQ entry sessions, heartbeat expiry and audit trail.

V73 continues to own the six headquarters / 36 private-room allocation.
V85 wraps that existing single-door route with a revocable, short-lived session.
"""
from __future__ import annotations

import hashlib
import secrets
import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text


SESSION_TTL_SECONDS = 600
RANK_POWER = {"recruit": 0, "warrior": 1, "coordinator": 2, "captain": 3, "deputy": 4, "leader": 5}


class SessionTokenIn(BaseModel):
    session_token: str = Field(min_length=32, max_length=128)


def _one(db, sql, **params):
    return db.execute(text(sql), params).mappings().first()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def audit_v85_hq_event(db, gang_id: int | None, account_id: int, action: str,
                       hq_no: int = 0, room_no: int = 0, reason: str = "") -> None:
    db.execute(text("""INSERT INTO v85_gang_hq_access_log
        (gang_id,account_id,action,hq_no,room_no,reason,created_at)
        VALUES(:gang,:actor,:action,:hq,:room,:reason,:now)"""),
        {"gang": gang_id, "actor": account_id, "action": action[:24],
         "hq": hq_no, "room": room_no, "reason": reason[:180], "now": int(time.time())})


def issue_v85_hq_session(db, gang: dict, destination: dict, account_id: int) -> dict:
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT id FROM accounts WHERE id=:actor FOR UPDATE"), {"actor": account_id})
    # Lock and validate membership before touching an existing lease. On PostgreSQL
    # this serializes entry against a concurrent kick/leave UPDATE of the same row.
    membership_sql = """SELECT m.membership_generation
        FROM v24_gang_members m
        JOIN v24_gangs g ON g.id=m.gang_id
        JOIN accounts member_account ON member_account.id=m.account_id
        JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
        WHERE m.account_id=:actor AND m.gang_id=:gang AND m.active=1
          AND member_account.server_id=gang_owner.server_id"""
    if db.get_bind().dialect.name == "postgresql":
        membership_sql += " FOR UPDATE"
    membership = _one(db, membership_sql, actor=account_id, gang=int(gang["gang_id"]))
    if not membership:
        raise HTTPException(403, "Active gang membership required to issue an HQ session")

    now = int(time.time())
    # Re-entry replaces any previous lease for this account; no account can hold
    # two active HQ sessions at once, even if two devices race the entrance.
    old = db.execute(text("""SELECT id,hq_no,room_no FROM v85_gang_hq_sessions
        WHERE account_id=:actor AND status='active'"""), {"actor": account_id}).mappings().all()
    db.execute(text("""UPDATE v85_gang_hq_sessions SET status='replaced',ended_at=:now,
        end_reason='reentered' WHERE account_id=:actor AND status='active'"""),
        {"now": now, "actor": account_id})
    for row in old:
        audit_v85_hq_event(db, int(gang["gang_id"]), account_id, "session_replaced",
                           int(row["hq_no"]), int(row["room_no"]), "reentered")
    raw_token = secrets.token_urlsafe(36)
    expires = now + SESSION_TTL_SECONDS
    db.execute(text("""INSERT INTO v85_gang_hq_sessions
        (gang_id,account_id,hq_no,room_no,token_hash,membership_generation,status,issued_at,last_seen_at,expires_at)
        VALUES(:gang,:actor,:hq,:room,:token,:generation,'active',:now,:now,:expires)"""),
        {"gang": int(gang["gang_id"]), "actor": account_id,
         "hq": int(destination["hq_no"]), "room": int(destination["room_no"]),
         "token": _token_hash(raw_token), "generation": int(membership["membership_generation"]),
         "now": now, "expires": expires})
    audit_v85_hq_event(db, int(gang["gang_id"]), account_id, "entry_granted",
                       int(destination["hq_no"]), int(destination["room_no"]), "active_member_single_door")
    return {"session_token": raw_token, "session_expires_at": expires,
            "session_ttl_seconds": SESSION_TTL_SECONDS}


def register_v85_gang_hq_sessions(app, engine, current_account, db_dep):
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v85_gang_hq_sessions (
            id {id_column}, gang_id INTEGER NOT NULL, account_id INTEGER NOT NULL,
            hq_no INTEGER NOT NULL CHECK(hq_no BETWEEN 1 AND 6),
            room_no INTEGER NOT NULL CHECK(room_no BETWEEN 1 AND 6),
            token_hash VARCHAR(64) NOT NULL UNIQUE,
            membership_generation INTEGER NOT NULL DEFAULT 0,
            status VARCHAR(16) NOT NULL DEFAULT 'active',
            issued_at INTEGER NOT NULL, last_seen_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
            ended_at INTEGER, end_reason VARCHAR(180) NOT NULL DEFAULT '')"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v85_gang_hq_access_log (
            id {id_column}, gang_id INTEGER, account_id INTEGER NOT NULL,
            action VARCHAR(24) NOT NULL, hq_no INTEGER NOT NULL DEFAULT 0,
            room_no INTEGER NOT NULL DEFAULT 0, reason VARCHAR(180) NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL)"""))
        # V80 deployments may predate membership generations. Add the column
        # before any session is issued so leave/rejoin always invalidates old tokens.
        # This is deliberately idempotent for existing SQLite and PostgreSQL worlds.
        gang_member_columns = {column["name"] for column in inspect(conn).get_columns("v24_gang_members")}
        if "membership_generation" not in gang_member_columns:
            conn.execute(text("""ALTER TABLE v24_gang_members
                ADD COLUMN membership_generation INTEGER NOT NULL DEFAULT 0"""))
        session_columns = {column["name"] for column in inspect(conn).get_columns("v85_gang_hq_sessions")}
        if "membership_generation" not in session_columns:
            conn.execute(text("""ALTER TABLE v85_gang_hq_sessions
                ADD COLUMN membership_generation INTEGER NOT NULL DEFAULT 0"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v85_active_hq_session_account
            ON v85_gang_hq_sessions(account_id) WHERE status='active'"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v85_hq_sessions_gang_status
            ON v85_gang_hq_sessions(gang_id,status,expires_at)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v85_hq_log_gang_time
            ON v85_gang_hq_access_log(gang_id,created_at,id)"""))

    def membership(db, account_id: int):
        # Membership is valid only inside the same server as the gang's
        # canonical owner. This protects heartbeat/audit paths as well as entry
        # from stale or corrupt cross-server roster rows.
        row = _one(db, """SELECT g.id AS gang_id,m.rank,m.joined_at,m.membership_generation
            FROM v24_gang_members m
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:actor AND m.active=1
              AND member_account.server_id=gang_owner.server_id
            LIMIT 1""", actor=account_id)
        if not row:
            return None
        assigned = _one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:actor AND gang_id=:gang""",
            actor=account_id, gang=int(row["gang_id"]))
        rank = str(assigned["rank_key"] if assigned else row["rank"])
        aliases = {"member": "recruit", "officer": "captain"}
        rank = aliases.get(rank, rank)
        if rank not in RANK_POWER:
            rank = "recruit"
        return {"gang_id": int(row["gang_id"]), "rank": rank,
                "joined_at": int(row["joined_at"]),
                "membership_generation": int(row["membership_generation"])}

    def active_session(db, account_id: int, token: str):
        return _one(db, """SELECT * FROM v85_gang_hq_sessions
            WHERE account_id=:actor AND token_hash=:token AND status='active'""",
            actor=account_id, token=_token_hash(token))

    def expire_session(db, row, reason: str):
        now = int(time.time())
        db.execute(text("""UPDATE v85_gang_hq_sessions SET status=:status,ended_at=:now,
            end_reason=:reason WHERE id=:id AND status='active'"""),
            {"status": "expired" if reason == "expired" else "revoked",
             "now": now, "reason": reason[:180], "id": row["id"]})
        audit_v85_hq_event(db, int(row["gang_id"]), int(row["account_id"]),
                           "session_expired" if reason == "expired" else "session_revoked",
                           int(row["hq_no"]), int(row["room_no"]), reason)

    @app.post("/v85/gangs/hq/exit")
    def v85_exit_hq(data: SessionTokenIn, account=Depends(current_account), db=Depends(db_dep)):
        row = active_session(db, account.id, data.session_token)
        if not row:
            db.commit()
            return {"success": True, "status": "not_active"}
        now = int(time.time())
        db.execute(text("""UPDATE v85_gang_hq_sessions SET status='exited',ended_at=:now,
            end_reason='player_exit' WHERE id=:id AND status='active'"""),
            {"now": now, "id": row["id"]})
        audit_v85_hq_event(db, int(row["gang_id"]), account.id, "exit_completed",
                           int(row["hq_no"]), int(row["room_no"]), "player_exit")
        db.commit()
        return {"success": True, "status": "exited"}

    @app.post("/v85/gangs/hq/heartbeat")
    def v85_hq_heartbeat(data: SessionTokenIn, account=Depends(current_account), db=Depends(db_dep)):
        row = active_session(db, account.id, data.session_token)
        if not row:
            raise HTTPException(404, "Active HQ session not found")
        now = int(time.time())
        if int(row["expires_at"]) <= now:
            expire_session(db, row, "expired")
            db.commit()
            raise HTTPException(409, "HQ session expired; re-enter through the main door")
        member = membership(db, account.id)
        if (not member
                or int(member["gang_id"]) != int(row["gang_id"])
                or int(member["membership_generation"]) != int(row["membership_generation"])):
            # A leave-and-rejoin cycle must not revive a token issued by the
            # previous membership. Require a fresh main-door entry instead.
            reason = "membership_rejoined" if member and int(member["gang_id"]) == int(row["gang_id"]) else "membership_revoked"
            expire_session(db, row, reason)
            db.commit()
            raise HTTPException(403, "A current gang membership and a fresh HQ entry are required")
        security = _one(db, "SELECT lockdown FROM v76_gang_security_state WHERE gang_id=:gang",
                        gang=int(row["gang_id"]))
        if security and int(security["lockdown"]) == 1:
            expire_session(db, row, "security_lockdown")
            db.commit()
            raise HTTPException(423, "Gang HQ security lockdown is active")
        changed = db.execute(text("""UPDATE v85_gang_hq_sessions SET last_seen_at=:now,
            expires_at=:expires WHERE id=:id AND status='active' AND expires_at>:now"""),
            {"now": now, "expires": now + SESSION_TTL_SECONDS, "id": row["id"]})
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "HQ session is no longer active")
        db.commit()
        return {"success": True, "status": "active",
                "expires_at": now + SESSION_TTL_SECONDS,
                "hq_no": int(row["hq_no"]), "room_no": int(row["room_no"])}

    @app.get("/v85/gangs/hq/audit")
    def v85_hq_audit(account=Depends(current_account), db=Depends(db_dep)):
        member = membership(db, account.id)
        if not member:
            raise HTTPException(403, "Active gang membership required")
        if RANK_POWER[member["rank"]] < RANK_POWER["captain"]:
            raise HTTPException(403, "Captain rank or higher required to view HQ access audit")
        rows = db.execute(text("""SELECT id,account_id,action,hq_no,room_no,reason,created_at
            FROM v85_gang_hq_access_log WHERE gang_id=:gang
            ORDER BY created_at DESC,id DESC LIMIT 100"""),
            {"gang": member["gang_id"]}).mappings().all()
        return {"version": "V85", "gang_id": member["gang_id"],
                "events": [dict(row) for row in rows]}
