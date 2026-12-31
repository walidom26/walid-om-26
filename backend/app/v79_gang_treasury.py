"""V79: auditable gang treasury withdrawal requests and leader approval."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text


class TreasuryRequestIn(BaseModel):
    amount: int = Field(gt=0, le=1_000_000)
    reason: str = Field(min_length=8, max_length=180)


class TreasuryDecisionIn(BaseModel):
    request_id: int = Field(gt=0)


def register_v79_gang_treasury(app, engine, current_account, db_dep):
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v79_gang_treasury_requests (
            id {id_column}, gang_id INTEGER NOT NULL, requester_id INTEGER NOT NULL,
            amount INTEGER NOT NULL CHECK(amount>0), reason VARCHAR(180) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'pending',
            decided_by INTEGER, created_at INTEGER NOT NULL, decided_at INTEGER)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v79_treasury_gang_status
            ON v79_gang_treasury_requests(gang_id,status,created_at)"""))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def member(db, account_id):
        row = one(db, """SELECT g.id AS gang_id,g.name,m.rank,m.account_id,actor.server_id
            FROM v24_gang_members m JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts actor ON actor.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:a AND m.active=1
              AND actor.server_id=gang_owner.server_id""", a=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:a AND gang_id=:g""", a=account_id, g=row["gang_id"])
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
            account=Depends(current_account), db=Depends(db_dep)):
        gang = member(db, account.id)
        reason = data.reason.strip()
        if len(reason) < 8:
            raise HTTPException(422, "Withdrawal reason must contain at least 8 non-space characters")
        now = int(time.time())
        created = db.execute(text("""INSERT INTO v79_gang_treasury_requests
            (gang_id,requester_id,amount,reason,status,created_at)
            VALUES(:gang,:actor,:amount,:reason,'pending',:now) RETURNING id"""),
            {"gang": gang["gang_id"], "actor": account.id,
             "amount": data.amount, "reason": reason, "now": now}).scalar_one()
        db.commit()
        return {"success": True, "request_id": int(created), "status": "pending",
                "amount": data.amount, "reason": reason,
                "approval_policy": "leader_or_deputy_other_than_requester"}

    @app.get("/v79/gangs/treasury/requests")
    def v79_list_treasury_requests(account=Depends(current_account), db=Depends(db_dep)):
        gang = member(db, account.id)
        rows = db.execute(text("""SELECT id,requester_id,amount,reason,status,
            decided_by,created_at,decided_at FROM v79_gang_treasury_requests
            WHERE gang_id=:gang AND requester_id IN (
                SELECT id FROM accounts WHERE server_id=:server
            ) ORDER BY created_at DESC,id DESC LIMIT 50"""),
            {"gang": gang["gang_id"],"server": account.server_id}).mappings().all()
        balance = one(db, "SELECT cash FROM v73_gang_economy WHERE gang_id=:g",
                      g=gang["gang_id"])
        db.commit()
        return {"version": "V79", "gang_id": int(gang["gang_id"]),
                "treasury_cash": int(balance["cash"]) if balance else 0,
                "requests": [dict(row) for row in rows]}

    @app.post("/v79/gangs/treasury/approve")
    def v79_approve_treasury_request(data: TreasuryDecisionIn,
            account=Depends(current_account), db=Depends(db_dep)):
        gang = member(db, account.id)
        approver(gang)
        request = one(db, """SELECT r.* FROM v79_gang_treasury_requests r
            JOIN accounts requester ON requester.id=r.requester_id
            WHERE r.id=:id AND r.gang_id=:gang AND requester.server_id=:server""",
            id=data.request_id, gang=gang["gang_id"], server=account.server_id)
        if not request:
            raise HTTPException(404, "Treasury request not found")
        if int(request["requester_id"]) == int(account.id):
            raise HTTPException(403, "A requester cannot approve their own withdrawal")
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
            WHERE account_id=:requester AND account_id IN (
                SELECT id FROM accounts WHERE server_id=:server
            )"""),
            {"amount": request["amount"], "requester": request["requester_id"],
             "server": account.server_id})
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
            account=Depends(current_account), db=Depends(db_dep)):
        gang = member(db, account.id)
        approver(gang)
        request = one(db, """SELECT r.* FROM v79_gang_treasury_requests r
            JOIN accounts requester ON requester.id=r.requester_id
            WHERE r.id=:id AND r.gang_id=:gang AND requester.server_id=:server""", id=data.request_id, gang=gang["gang_id"], server=account.server_id)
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
            account=Depends(current_account), db=Depends(db_dep)):
        gang = member(db, account.id)
        changed = db.execute(text("""UPDATE v79_gang_treasury_requests
            SET status='cancelled',decided_by=:actor,decided_at=:now
            WHERE id=:id AND gang_id=:gang AND requester_id=:actor AND status='pending'"""),
            {"id": data.request_id, "gang": gang["gang_id"],
             "actor": account.id, "now": int(time.time())})
        if changed.rowcount != 1:
            raise HTTPException(409, "Only the requester can cancel a pending request")
        db.commit()
        return {"success": True, "request_id": data.request_id, "status": "cancelled"}
