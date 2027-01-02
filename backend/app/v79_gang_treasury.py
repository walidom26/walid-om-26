"""V79: auditable gang treasury withdrawal requests and leader approval."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text


class TreasuryRequestIn(BaseModel):
    amount: int = Field(gt=0, le=1_000_000)
    reason: str = Field(min_length=8, max_length=180)
    request_key: str | None = Field(default=None, min_length=32, max_length=64)


class TreasuryDecisionIn(BaseModel):
    request_id: int = Field(gt=0)


def register_v79_gang_treasury(app, engine, current_account, db_dep, write_db_dep=None):
    write_db_dep = write_db_dep or db_dep
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v79_gang_treasury_requests (
            id {id_column}, gang_id INTEGER NOT NULL, requester_id INTEGER NOT NULL,
            amount INTEGER NOT NULL CHECK(amount>0), reason VARCHAR(180) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'pending',
            decided_by INTEGER, created_at INTEGER NOT NULL, decided_at INTEGER)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v79_treasury_gang_status
            ON v79_gang_treasury_requests(gang_id,status,created_at)"""))
        columns = {column["name"] for column in inspect(conn).get_columns("v79_gang_treasury_requests")}
        if "requester_membership_generation" not in columns:
            conn.execute(text("""ALTER TABLE v79_gang_treasury_requests
                ADD COLUMN requester_membership_generation INTEGER NOT NULL DEFAULT 0"""))
        if "request_key" not in columns:
            conn.execute(text("""ALTER TABLE v79_gang_treasury_requests
                ADD COLUMN request_key VARCHAR(64)"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS
            ux_v79_treasury_requester_key
            ON v79_gang_treasury_requests(requester_id,request_key)
            WHERE request_key IS NOT NULL"""))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def member(db, account_id, lock=False):
        # SQLite writers are serialized by write_db_dep (BEGIN IMMEDIATE).
        # PostgreSQL additionally locks membership + gang leadership rows so
        # a concurrent rank/leadership transfer cannot race a treasury decision.
        lock_clause = " FOR UPDATE OF m,g" if lock and engine.dialect.name == "postgresql" else ""
        row = one(db, f"""SELECT g.id AS gang_id,g.name,m.rank,m.account_id,
            m.membership_generation,member_account.server_id AS server_id
            FROM v24_gang_members m
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:a AND m.active=1
              AND member_account.server_id=gang_owner.server_id{lock_clause}""", a=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, f"""SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:a AND gang_id=:g{(" FOR UPDATE" if lock and engine.dialect.name == "postgresql" else "")}""",
            a=account_id, g=row["gang_id"])
        result = dict(row)
        result["rank"] = assigned["rank_key"] if assigned else {
            "officer": "captain", "member": "recruit"
        }.get(row["rank"], row["rank"])
        return result

    def approver(gang):
        if gang["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Only the gang leader or deputy can approve treasury requests")

    @app.post("/v79/gangs/treasury/requests")
    def v79_create_treasury_request(data: TreasuryRequestIn,
            account=Depends(current_account), db=Depends(write_db_dep)):
        gang = member(db, account.id, lock=True)
        reason = data.reason.strip()
        if len(reason) < 8:
            raise HTTPException(422, "Withdrawal reason must contain at least 8 non-space characters")
        request_key = (data.request_key or "").strip().lower()
        if request_key and (len(request_key) not in (32, 64) or
                any(ch not in "0123456789abcdef" for ch in request_key)):
            raise HTTPException(422, "Invalid treasury request_key")
        now = int(time.time())
        if request_key:
            created = db.execute(text("""INSERT INTO v79_gang_treasury_requests
                (gang_id,requester_id,requester_membership_generation,amount,reason,status,created_at,request_key)
                VALUES(:gang,:actor,:generation,:amount,:reason,'pending',:now,:key)
                ON CONFLICT(requester_id,request_key) WHERE request_key IS NOT NULL DO NOTHING RETURNING id"""),
                {"gang": gang["gang_id"], "actor": account.id,
                 "generation": gang["membership_generation"],
                 "amount": data.amount, "reason": reason, "now": now, "key": request_key}).scalar_one_or_none()
            if created is None:
                previous = one(db, """SELECT id,gang_id,amount,reason,status,
                    requester_membership_generation
                    FROM v79_gang_treasury_requests
                    WHERE requester_id=:actor AND request_key=:key""",
                    actor=account.id, key=request_key)
                if (not previous or int(previous["gang_id"]) != int(gang["gang_id"]) or
                        int(previous["requester_membership_generation"]) != int(gang["membership_generation"]) or
                        int(previous["amount"]) != data.amount or previous["reason"] != reason):
                    raise HTTPException(409, "Treasury request key was already used for a different request")
                db.commit()
                return {"success": True, "request_id": int(previous["id"]),
                        "status": previous["status"], "amount": int(previous["amount"]),
                        "reason": previous["reason"], "duplicate": True,
                        "approval_policy": "leader_or_deputy_other_than_requester"}
        else:
            created = db.execute(text("""INSERT INTO v79_gang_treasury_requests
                (gang_id,requester_id,requester_membership_generation,amount,reason,status,created_at)
                VALUES(:gang,:actor,:generation,:amount,:reason,'pending',:now) RETURNING id"""),
                {"gang": gang["gang_id"], "actor": account.id,
                 "generation": gang["membership_generation"],
                 "amount": data.amount, "reason": reason, "now": now}).scalar_one()
        db.commit()
        return {"success": True, "request_id": int(created), "status": "pending",
                "amount": data.amount, "reason": reason, "duplicate": False,
                "approval_policy": "leader_or_deputy_other_than_requester"}

    @app.get("/v79/gangs/treasury/requests")
    def v79_list_treasury_requests(account=Depends(current_account), db=Depends(db_dep)):
        gang = member(db, account.id)
        rows = db.execute(text("""SELECT id,requester_id,amount,reason,status,
            decided_by,created_at,decided_at FROM v79_gang_treasury_requests
            WHERE gang_id=:gang ORDER BY created_at DESC,id DESC LIMIT 50"""),
            {"gang": gang["gang_id"]}).mappings().all()
        balance = one(db, "SELECT cash FROM v73_gang_economy WHERE gang_id=:g",
                      g=gang["gang_id"])
        db.commit()
        return {"version": "V79", "gang_id": int(gang["gang_id"]),
                "treasury_cash": int(balance["cash"]) if balance else 0,
                "requests": [dict(row) for row in rows]}

    @app.post("/v79/gangs/treasury/approve")
    def v79_approve_treasury_request(data: TreasuryDecisionIn,
            account=Depends(current_account), db=Depends(write_db_dep)):
        gang = member(db, account.id, lock=True)
        approver(gang)
        request = one(db, """SELECT * FROM v79_gang_treasury_requests
            WHERE id=:id AND gang_id=:gang""", id=data.request_id, gang=gang["gang_id"])
        if not request:
            raise HTTPException(404, "Treasury request not found")
        if int(request["requester_id"]) == int(account.id):
            raise HTTPException(403, "A requester cannot approve their own withdrawal")
        requester_membership = one(db, f"""SELECT m.membership_generation
            FROM v24_gang_members m
            JOIN accounts requester_account ON requester_account.id=m.account_id
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:requester AND m.gang_id=:gang AND m.active=1
              AND requester_account.server_id=gang_owner.server_id
            {(" FOR UPDATE OF m" if engine.dialect.name == "postgresql" else "")}""",
            requester=int(request["requester_id"]), gang=gang["gang_id"])
        if (not requester_membership or
                int(requester_membership["membership_generation"]) !=
                int(request["requester_membership_generation"])):
            raise HTTPException(409, "Requester is no longer an eligible member; cancel and submit a new request")
        if request["status"] != "pending":
            raise HTTPException(409, "Treasury request is no longer pending")
        now = int(time.time())
        claimed = db.execute(text("""UPDATE v79_gang_treasury_requests
            SET status='processing' WHERE id=:id AND gang_id=:gang AND status='pending'"""),
            {"id": data.request_id, "gang": gang["gang_id"]})
        if claimed.rowcount != 1:
            raise HTTPException(409, "Treasury request was already decided")
        changed = db.execute(text("""UPDATE v73_gang_economy
            SET cash=cash-:amount,updated_at=:now
            WHERE gang_id=:gang AND cash>=:amount"""),
            {"amount": request["amount"], "now": now, "gang": gang["gang_id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Insufficient gang treasury balance")
        credited = db.execute(text("""UPDATE profiles SET cash=cash+:amount
            WHERE account_id=:requester"""),
            {"amount": request["amount"], "requester": request["requester_id"]})
        if credited.rowcount != 1:
            raise HTTPException(404, "Requester's player profile is missing")
        # Keep the player's wallet history in sync with the profile cash credit.
        db.execute(text("""INSERT INTO wallet_transactions
            (account_id,amount,kind,reason,created_at)
            VALUES(:account,:amount,'gang_treasury_withdrawal',:reason,:created_at)"""),
            {"account": int(request["requester_id"]),
             "amount": int(request["amount"]),
             "reason": f"V79 gang treasury withdrawal request #{data.request_id}",
             "created_at": datetime.now(timezone.utc)})
        db.execute(text("""INSERT INTO v73_gang_ledger
            (gang_id,account_id,currency,delta,reason,created_at)
            VALUES(:gang,:actor,'cash',:delta,'approved_treasury_withdrawal',:now)"""),
            {"gang": gang["gang_id"], "actor": request["requester_id"],
             "delta": -int(request["amount"]), "now": now})
        db.execute(text("""INSERT INTO v73_gang_ledger
            (gang_id,account_id,currency,delta,reason,created_at)
            VALUES(:gang,:actor,'cash',:delta,'treasury_withdrawal_approval',:now)"""),
            {"gang": gang["gang_id"], "actor": account.id,
             "delta": 0, "now": now})
        db.execute(text("""UPDATE v79_gang_treasury_requests
            SET status='approved',decided_by=:actor,decided_at=:now
            WHERE id=:id"""),
            {"actor": account.id, "now": now, "id": data.request_id})
        db.commit()
        remaining = one(db, "SELECT cash FROM v73_gang_economy WHERE gang_id=:g",
                        g=gang["gang_id"])["cash"]
        return {"success": True, "request_id": data.request_id,
                "status": "approved", "paid_to_account": int(request["requester_id"]),
                "amount": int(request["amount"]), "treasury_cash": int(remaining)}

    @app.post("/v79/gangs/treasury/reject")
    def v79_reject_treasury_request(data: TreasuryDecisionIn,
            account=Depends(current_account), db=Depends(write_db_dep)):
        gang = member(db, account.id, lock=True)
        approver(gang)
        request = one(db, """SELECT * FROM v79_gang_treasury_requests
            WHERE id=:id AND gang_id=:gang""", id=data.request_id, gang=gang["gang_id"])
        if not request:
            raise HTTPException(404, "Treasury request not found")
        if int(request["requester_id"]) == int(account.id):
            raise HTTPException(403, "A requester cannot reject their own withdrawal")
        now = int(time.time())
        changed = db.execute(text("""UPDATE v79_gang_treasury_requests
            SET status='rejected',decided_by=:actor,decided_at=:now
            WHERE id=:id AND gang_id=:gang AND status='pending'"""),
            {"actor": account.id, "now": now, "id": data.request_id, "gang": gang["gang_id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Treasury request is no longer pending")
        db.execute(text("""INSERT INTO v73_gang_ledger
            (gang_id,account_id,currency,delta,reason,created_at)
            VALUES(:gang,:actor,'cash',0,'treasury_withdrawal_rejected',:now)"""),
            {"gang": gang["gang_id"], "actor": account.id, "now": now})
        db.commit()
        return {"success": True, "request_id": data.request_id, "status": "rejected"}

    @app.post("/v79/gangs/treasury/cancel")
    def v79_cancel_treasury_request(data: TreasuryDecisionIn,
            account=Depends(current_account), db=Depends(write_db_dep)):
        gang = member(db, account.id, lock=True)
        changed = db.execute(text("""UPDATE v79_gang_treasury_requests
            SET status='cancelled',decided_by=:actor,decided_at=:now
            WHERE id=:id AND gang_id=:gang AND requester_id=:actor AND status='pending'"""),
            {"id": data.request_id, "gang": gang["gang_id"],
             "actor": account.id, "now": int(time.time())})
        if changed.rowcount != 1:
            raise HTTPException(409, "Only the requester can cancel a pending request")
        db.commit()
        return {"success": True, "request_id": data.request_id, "status": "cancelled"}
