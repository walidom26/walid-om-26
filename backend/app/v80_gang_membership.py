"""V80: server-authoritative gang membership, rank governance and discipline.

Membership changes are scoped to the actor's active gang, use conditional writes
for invite acceptance and warning thresholds, and leave an immutable audit trail.
"""
from __future__ import annotations

import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError


RANKS = ("leader", "deputy", "captain", "coordinator", "warrior", "recruit")
V24_RANK = {"leader": "leader", "deputy": "member", "captain": "officer",
            "coordinator": "officer", "warrior": "member", "recruit": "member"}


class InviteIn(BaseModel):
    account_id: int = Field(gt=0)


class InviteDecisionIn(BaseModel):
    invite_id: int = Field(gt=0)


class RankIn(BaseModel):
    account_id: int = Field(gt=0)
    rank: str = Field(pattern="^(deputy|captain|coordinator|warrior|recruit)$")


class MemberActionIn(BaseModel):
    account_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)


class WarningClearIn(BaseModel):
    warning_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)


class LeaveIn(BaseModel):
    reason: str = Field(min_length=8, max_length=180)


class LeadershipTransferIn(BaseModel):
    account_id: int = Field(gt=0)
    reason: str = Field(min_length=8, max_length=180)


def register_v80_gang_membership(app, engine, current_account, db_dep, write_db_dep=None):
    write_db_dep = write_db_dep or db_dep
    id_column = "BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v80_gang_member_actions (
            id {id_column}, gang_id INTEGER NOT NULL, actor_id INTEGER NOT NULL,
            target_id INTEGER NOT NULL, action VARCHAR(32) NOT NULL,
            previous_rank VARCHAR(24), new_rank VARCHAR(24),
            reason VARCHAR(180) NOT NULL DEFAULT '', created_at INTEGER NOT NULL)"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v80_gang_member_warnings (
            id {id_column}, gang_id INTEGER NOT NULL, target_id INTEGER NOT NULL,
            issued_by INTEGER NOT NULL, reason VARCHAR(180) NOT NULL,
            severity VARCHAR(12) NOT NULL DEFAULT 'normal',
            status VARCHAR(12) NOT NULL DEFAULT 'active',
            created_at INTEGER NOT NULL, resolved_at INTEGER,
            membership_generation INTEGER NOT NULL DEFAULT 0)"""))
        warning_columns = {column["name"] for column in inspect(conn).get_columns("v80_gang_member_warnings")}
        if "membership_generation" not in warning_columns:
            conn.execute(text("""ALTER TABLE v80_gang_member_warnings
                ADD COLUMN membership_generation INTEGER NOT NULL DEFAULT 0"""))
        # Attach legacy warnings only to the currently active membership.
        # Warnings belonging to departed members are archived outside any
        # future membership generation and can never auto-remove a rejoiner.
        conn.execute(text("""UPDATE v80_gang_member_warnings
            SET membership_generation=COALESCE((
                SELECT m.membership_generation FROM v24_gang_members m
                WHERE m.gang_id=v80_gang_member_warnings.gang_id
                  AND m.account_id=v80_gang_member_warnings.target_id
                  AND m.active=1
            ),-1)
            WHERE membership_generation=0"""))
        now = int(time.time())
        conn.execute(text("""UPDATE v24_gang_invites SET status='expired'
            WHERE status='pending' AND expires_at<=:now"""), {"now": now})
        conn.execute(text("""UPDATE v24_gang_invites SET status='cancelled'
            WHERE status='pending' AND id NOT IN (
                SELECT MAX(id) FROM v24_gang_invites
                WHERE status='pending' GROUP BY gang_id,invitee_id)"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v80_pending_gang_invite
            ON v24_gang_invites(gang_id,invitee_id) WHERE status='pending'"""))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v80_gang_actions ON v80_gang_member_actions(gang_id,created_at,id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_v80_gang_warnings_generation ON v80_gang_member_warnings(gang_id,target_id,membership_generation,status,id)"))

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def revoke_hq_sessions(db, gang_id: int, account_id: int, reason: str) -> None:
        # V85 is installed during application startup. Keep the check so this
        # governance module remains safe in migration/test environments that
        # have not installed the optional session tables yet.
        if not inspect(db.get_bind()).has_table("v85_gang_hq_sessions"):
            return
        active = db.execute(text("""SELECT id,hq_no,room_no FROM v85_gang_hq_sessions
            WHERE gang_id=:gang AND account_id=:target AND status='active'"""),
            {"gang": gang_id, "target": account_id}).mappings().all()
        if not active:
            return
        now = int(time.time())
        db.execute(text("""UPDATE v85_gang_hq_sessions SET status='revoked',
            ended_at=:now,end_reason=:reason
            WHERE gang_id=:gang AND account_id=:target AND status='active'"""),
            {"now": now, "reason": reason[:180], "gang": gang_id, "target": account_id})
        for session in active:
            db.execute(text("""INSERT INTO v85_gang_hq_access_log
                (gang_id,account_id,action,hq_no,room_no,reason,created_at)
                VALUES(:gang,:target,'session_revoked',:hq,:room,:reason,:now)"""),
                {"gang": gang_id, "target": account_id, "hq": int(session["hq_no"]),
                 "room": int(session["room_no"]), "reason": reason[:180], "now": now})

    def revoke_active_driver_leases(db, gang_id: int, account_id: int, reason: str) -> int:
        # A member removal/leave must revoke delegated vehicle control in the
        # same transaction as membership deactivation. Guard optional tables
        # for migration/test installations where V82/V83 are not registered.
        if not (inspect(db.get_bind()).has_table("v83_gang_driver_leases")
                and inspect(db.get_bind()).has_table("v82_gang_fleet_bookings")):
            return 0
        now = int(time.time())
        lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        leases = db.execute(text("""SELECT id,booking_id,vehicle_id,owner_id
            FROM v83_gang_driver_leases
            WHERE gang_id=:gang AND driver_id=:target AND status='active'
            ORDER BY id""" + lock_suffix),
            {"gang": gang_id, "target": account_id}).mappings().all()
        for lease in leases:
            db.execute(text("""UPDATE v83_gang_driver_leases
                SET status='revoked',ended_at=:now,end_reason=:reason
                WHERE id=:id AND status='active'"""),
                {"now": now, "reason": reason[:180], "id": lease["id"]})
            db.execute(text("""UPDATE owned_vehicles SET stored=1,locked=1,
                lease_token=NULL,lease_until=0,last_state_at=0
                WHERE id=:vehicle AND owner_account_id=:owner"""),
                {"vehicle": lease["vehicle_id"], "owner": lease["owner_id"]})
        # A legacy or partially migrated active booking may have lost its
        # lease row. Secure its vehicle before revoking the booking anyway.
        active_bookings = db.execute(text("""SELECT id,vehicle_id,owner_id
            FROM v82_gang_fleet_bookings
            WHERE gang_id=:gang AND driver_id=:target AND status='active_driving'
            ORDER BY id""" + lock_suffix),
            {"gang": gang_id, "target": account_id}).mappings().all()
        for booking in active_bookings:
            db.execute(text("""UPDATE owned_vehicles SET stored=1,locked=1,
                lease_token=NULL,lease_until=0,last_state_at=0
                WHERE id=:vehicle AND owner_account_id=:owner"""),
                {"vehicle": booking["vehicle_id"], "owner": booking["owner_id"]})
        # Revoke every grant, not only a currently driven lease. Otherwise a
        # removed member could rejoin later and reuse an old owner-issued key.
        db.execute(text("""UPDATE v82_gang_vehicle_keys
            SET status='revoked',revoked_at=:now
            WHERE gang_id=:gang AND grantee_id=:target AND status='active'"""),
            {"now": now, "gang": gang_id, "target": account_id})
        # Invalidate pending reservations and handovers as well as active
        # driving bookings, including legacy rows without a matching lease.
        db.execute(text("""UPDATE v82_gang_fleet_bookings
            SET status='revoked',released_at=:now,release_reason=:reason
            WHERE gang_id=:gang AND driver_id=:target
              AND status IN ('reserved','handover_confirmed','active_driving')"""),
            {"now": now, "reason": reason[:180], "gang": gang_id, "target": account_id})
        return len(leases)

    def normalize_rank(rank):
        value = str(rank or "member")
        if value in ("leader", "deputy"):
            return value
        if value in ("captain", "officer"):
            return "captain"
        if value == "coordinator":
            return "coordinator"
        if value == "warrior":
            return "warrior"
        return "recruit"

    def actor_gang(db, account_id, lock=False):
        # Serialize every administrative decision against leadership transfers.
        # SQLite write_db_dep already holds BEGIN IMMEDIATE; PostgreSQL locks
        # the canonical gang row and actor membership before reading authority.
        lock_clause = " FOR UPDATE OF m,g" if lock and db.get_bind().dialect.name == "postgresql" else ""
        row = one(db, f"""SELECT g.id AS gang_id,g.name,g.tag,m.rank,m.account_id
            FROM v24_gang_members m
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts actor ON actor.id=m.account_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:account AND m.active=1
              AND actor.server_id=gang_owner.server_id{lock_clause}""", account=account_id)
        if not row:
            raise HTTPException(403, "Active gang membership required")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:account AND gang_id=:gang""",
            account=account_id, gang=row["gang_id"])
        rank = normalize_rank(assigned["rank_key"] if assigned else row["rank"])
        result = dict(row)
        result["rank"] = rank
        return result

    def target_member(db, gang_id, account_id, server_id):
        lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        row = one(db, """SELECT m.account_id,m.rank,m.membership_generation FROM v24_gang_members m
            JOIN accounts target_account ON target_account.id=m.account_id
            WHERE m.gang_id=:gang AND m.account_id=:target AND m.active=1
              AND target_account.server_id=:server""" + lock_suffix,
            gang=gang_id, target=account_id, server=server_id)
        if not row:
            raise HTTPException(404, "Active gang member not found")
        assigned = one(db, """SELECT rank_key FROM v73_gang_rank_assignments
            WHERE account_id=:target AND gang_id=:gang""",
            target=account_id, gang=gang_id)
        rank = normalize_rank(assigned["rank_key"] if assigned else row["rank"])
        return {"account_id": int(row["account_id"]), "rank": rank, "membership_generation": int(row["membership_generation"] or 0)}

    def can_manage(actor, target_rank):
        if actor["rank"] == "leader":
            return target_rank != "leader"
        if actor["rank"] == "deputy":
            return target_rank in ("captain", "coordinator", "warrior", "recruit")
        return False

    def leadership(actor):
        if actor["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Gang leadership required")

    def active_member_count(db, gang_id, server_id):
        # Serialize admission per gang on PostgreSQL so simultaneous invite
        # acceptances cannot push the active roster above the hard limit.
        if db.get_bind().dialect.name == "postgresql":
            one(db, "SELECT id FROM v24_gangs WHERE id=:gang FOR UPDATE", gang=gang_id)
        row = one(db, """SELECT COUNT(*) AS total FROM v24_gang_members m
            JOIN accounts a ON a.id=m.account_id
            WHERE m.gang_id=:gang AND m.active=1 AND a.server_id=:server""",
            gang=gang_id, server=server_id)
        return int(row["total"] if row else 0)

    def log_action(db, gang_id, actor_id, target_id, action, reason="", previous=None, new=None):
        db.execute(text("""INSERT INTO v80_gang_member_actions
            (gang_id,actor_id,target_id,action,previous_rank,new_rank,reason,created_at)
            VALUES(:gang,:actor,:target,:action,:previous,:new,:reason,:now)"""),
            {"gang": gang_id, "actor": actor_id, "target": target_id,
             "action": action, "previous": previous, "new": new,
             "reason": reason[:180], "now": int(time.time())})

    @app.get("/v80/gangs/members")
    def v80_members(account=Depends(current_account), db=Depends(db_dep)):
        gang = actor_gang(db, account.id)
        rows = db.execute(text("""SELECT m.account_id,m.rank,m.joined_at,p.display_name,
            COALESCE((SELECT rank_key FROM v73_gang_rank_assignments a
                WHERE a.account_id=m.account_id AND a.gang_id=m.gang_id),m.rank) AS effective_rank,
            (SELECT COUNT(*) FROM v80_gang_member_warnings w
                WHERE w.gang_id=m.gang_id AND w.target_id=m.account_id
                  AND w.membership_generation=m.membership_generation
                  AND w.status='active') AS active_warnings
            FROM v24_gang_members m
            JOIN accounts member_account ON member_account.id=m.account_id
            LEFT JOIN profiles p ON p.account_id=m.account_id
            WHERE m.gang_id=:gang AND m.active=1 AND member_account.server_id=:server
            ORDER BY CASE COALESCE((SELECT rank_key FROM v73_gang_rank_assignments a
                WHERE a.account_id=m.account_id AND a.gang_id=m.gang_id),m.rank)
                WHEN 'leader' THEN 0 WHEN 'deputy' THEN 1 WHEN 'captain' THEN 2
                WHEN 'officer' THEN 2 WHEN 'coordinator' THEN 3
                WHEN 'warrior' THEN 4 WHEN 'member' THEN 4 ELSE 5 END,
                m.joined_at ASC,m.account_id ASC"""), {"gang": gang["gang_id"], "server": account.server_id}).mappings().all()
        member_rows = [dict(row) for row in rows]
        for item in member_rows:
            item["effective_rank"] = normalize_rank(item["effective_rank"])
        return {"version": "V80", "gang_id": int(gang["gang_id"]),
                "member_count": len(rows), "member_limit": 25, "members": member_rows,
                "rank_policy": {"leader": "full_control_except_self",
                    "deputy": "officer_and_member_only", "officer": "no_membership_admin",
                    "three_active_warnings": "automatic_removal"}}

    @app.post("/v80/gangs/invites")
    def v80_invite(data: InviteIn, account=Depends(current_account), db=Depends(write_db_dep)):
        gang = actor_gang(db, account.id, lock=True)
        leadership(gang)
        if active_member_count(db, gang["gang_id"], account.server_id) >= 25:
            raise HTTPException(409, "Gang is full (maximum 25 active members)")
        if data.account_id == account.id:
            raise HTTPException(400, "You cannot invite yourself")
        target = one(db, "SELECT id,server_id FROM accounts WHERE id=:target", target=data.account_id)
        if not target or str(target["server_id"]) != str(account.server_id):
            raise HTTPException(404, "Account not found on this server")
        active = one(db, "SELECT gang_id FROM v24_gang_members WHERE account_id=:target AND active=1",
                     target=data.account_id)
        if active:
            raise HTTPException(409, "Target already belongs to a gang")
        now = int(time.time())
        db.execute(text("""UPDATE v24_gang_invites SET status='expired'
            WHERE gang_id=:gang AND invitee_id=:target AND status='pending' AND expires_at<=:now"""),
            {"gang": gang["gang_id"], "target": data.account_id, "now": now})
        pending = one(db, """SELECT id FROM v24_gang_invites
            WHERE gang_id=:gang AND invitee_id=:target AND status='pending'
            ORDER BY id DESC LIMIT 1""", gang=gang["gang_id"], target=data.account_id)
        if pending:
            raise HTTPException(409, "A pending invitation already exists")
        try:
            created = db.execute(text("""INSERT INTO v24_gang_invites
                (gang_id,inviter_id,invitee_id,status,expires_at,created_at)
                VALUES(:gang,:actor,:target,'pending',:expires,:now) RETURNING id"""),
                {"gang": gang["gang_id"], "actor": account.id, "target": data.account_id,
                 "expires": now + 86400, "now": now}).scalar_one()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "A pending invitation already exists")
        log_action(db, gang["gang_id"], account.id, data.account_id, "invite_sent")
        db.commit()
        return {"success": True, "invite_id": int(created), "expires_at": now + 86400}

    @app.get("/v80/gangs/invites")
    def v80_invites(account=Depends(current_account), db=Depends(db_dep)):
        rows = db.execute(text("""SELECT i.id,i.gang_id,g.name AS gang_name,i.inviter_id,
            i.expires_at,i.created_at FROM v24_gang_invites i
            JOIN v24_gangs g ON g.id=i.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE i.invitee_id=:actor AND i.status='pending' AND i.expires_at>:now
              AND gang_owner.server_id=:server
            ORDER BY i.created_at DESC,i.id DESC LIMIT 30"""),
            {"actor": account.id, "now": int(time.time()), "server": account.server_id}).mappings().all()
        return {"version": "V80", "invites": [dict(row) for row in rows]}

    @app.post("/v80/gangs/invites/accept")
    def v80_accept_invite(data: InviteDecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        if one(db, "SELECT 1 FROM v24_gang_members WHERE account_id=:actor AND active=1", actor=account.id):
            raise HTTPException(409, "Already in a gang")
        now = int(time.time())
        invite = one(db, """SELECT i.* FROM v24_gang_invites i
            JOIN v24_gangs g ON g.id=i.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE i.id=:id AND i.invitee_id=:actor AND i.status='pending'
              AND i.expires_at>:now AND gang_owner.server_id=:server""",
            id=data.invite_id, actor=account.id, now=now, server=account.server_id)
        if not invite:
            raise HTTPException(404, "Pending invitation not found")
        member_count = active_member_count(db, int(invite["gang_id"]), account.server_id)
        if member_count >= 25:
            raise HTTPException(409, "Gang is full (maximum 25 active members)")
        claimed = db.execute(text("""UPDATE v24_gang_invites SET status='accepted'
            WHERE id=:id AND invitee_id=:actor AND status='pending' AND expires_at>:now
              AND gang_id IN (
                  SELECT g.id FROM v24_gangs g
                  JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
                  WHERE gang_owner.server_id=:server
              )"""),
            {"id": data.invite_id, "actor": account.id, "now": now,
             "server": account.server_id})
        if claimed.rowcount != 1:
            raise HTTPException(409, "Invitation was already processed")
        membership = db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active,membership_generation)
            VALUES(:gang,:actor,'member',:now,1,1)
            ON CONFLICT(account_id) DO UPDATE SET gang_id=excluded.gang_id,
                rank='member',joined_at=excluded.joined_at,active=1,
                membership_generation=v24_gang_members.membership_generation+1
            WHERE v24_gang_members.active=0"""),
            {"gang": invite["gang_id"], "actor": account.id, "now": now})
        if membership.rowcount != 1:
            raise HTTPException(409, "Account membership changed; invitation cannot be accepted")
        db.execute(text("""UPDATE v24_gang_invites SET status='cancelled'
            WHERE invitee_id=:actor AND status='pending' AND id<>:id
              AND gang_id IN (
                  SELECT g.id FROM v24_gangs g
                  JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
                  WHERE gang_owner.server_id=:server
              )"""),
            {"actor": account.id, "id": data.invite_id, "server": account.server_id})
        log_action(db, int(invite["gang_id"]), account.id, account.id, "invite_accepted")
        db.commit()
        return {"success": True, "gang_id": int(invite["gang_id"]), "rank": "member",
                "member_count": member_count + 1, "member_limit": 25}

    @app.post("/v80/gangs/invites/decline")
    def v80_decline_invite(data: InviteDecisionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        changed = db.execute(text("""UPDATE v24_gang_invites SET status='declined'
            WHERE id=:id AND invitee_id=:actor AND status='pending' AND expires_at>:now
              AND gang_id IN (
                  SELECT g.id FROM v24_gangs g
                  JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
                  WHERE gang_owner.server_id=:server
              )"""),
            {"id": data.invite_id, "actor": account.id, "now": int(time.time()),
             "server": account.server_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Invitation is unavailable or already processed")
        invite = one(db, "SELECT gang_id FROM v24_gang_invites WHERE id=:id", id=data.invite_id)
        if invite:
            log_action(db, int(invite["gang_id"]), account.id, account.id, "invite_declined")
        db.commit()
        return {"success": True, "status": "declined"}

    @app.post("/v80/gangs/members/rank")
    def v80_change_rank(data: RankIn, account=Depends(current_account), db=Depends(write_db_dep)):
        actor = actor_gang(db, account.id, lock=True)
        leadership(actor)
        if data.account_id == account.id:
            raise HTTPException(403, "You cannot change your own rank")
        target = target_member(db, actor["gang_id"], data.account_id, account.server_id)
        if not can_manage(actor, target["rank"]):
            raise HTTPException(403, "Your rank cannot manage this member")
        if data.rank == "leader":
            raise HTTPException(400, "Leadership transfer must use a dedicated transfer process")
        if actor["rank"] == "deputy" and data.rank == "deputy":
            raise HTTPException(403, "Only the gang leader can appoint a deputy")
        now = int(time.time())
        db.execute(text("UPDATE v24_gang_members SET rank=:legacy WHERE gang_id=:gang AND account_id=:target"),
            {"legacy": V24_RANK[data.rank],
             "gang": actor["gang_id"], "target": data.account_id})
        db.execute(text("""INSERT INTO v73_gang_rank_assignments(account_id,gang_id,rank_key,updated_at)
            VALUES(:target,:gang,:rank,:now) ON CONFLICT(account_id) DO UPDATE SET
            gang_id=:gang,rank_key=:rank,updated_at=:now"""),
            {"target": data.account_id, "gang": actor["gang_id"], "rank": data.rank, "now": now})
        log_action(db, actor["gang_id"], account.id, data.account_id, "rank_changed",
                   previous=target["rank"], new=data.rank)
        db.commit()
        return {"success": True, "account_id": data.account_id, "previous_rank": target["rank"],
                "rank": data.rank}

    @app.post("/v80/gangs/members/remove")
    def v80_remove_member(data: MemberActionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        actor = actor_gang(db, account.id, lock=True)
        leadership(actor)
        if data.account_id == account.id:
            raise HTTPException(403, "Use the leave endpoint to leave your gang")
        target = target_member(db, actor["gang_id"], data.account_id, account.server_id)
        if not can_manage(actor, target["rank"]):
            raise HTTPException(403, "Your rank cannot remove this member")
        changed = db.execute(text("""UPDATE v24_gang_members SET active=0,membership_generation=membership_generation+1
            WHERE gang_id=:gang AND account_id=:target AND active=1"""),
            {"gang": actor["gang_id"], "target": data.account_id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Membership changed; retry")
        revoke_hq_sessions(db, int(actor["gang_id"]), int(data.account_id), "membership_removed")
        revoked_leases = revoke_active_driver_leases(db, int(actor["gang_id"]), int(data.account_id), "gang membership removed")
        db.execute(text("DELETE FROM v73_gang_rank_assignments WHERE account_id=:target AND gang_id=:gang"),
                   {"target": data.account_id, "gang": actor["gang_id"]})
        db.execute(text("""UPDATE v24_gang_invites SET status='cancelled'
            WHERE invitee_id=:target AND gang_id=:gang AND status='pending'"""),
            {"target": data.account_id, "gang": actor["gang_id"]})
        log_action(db, actor["gang_id"], account.id, data.account_id, "member_removed", data.reason,
                   previous=target["rank"])
        db.commit()
        return {"success": True, "account_id": data.account_id, "status": "removed", "revoked_driver_leases": revoked_leases}

    @app.post("/v80/gangs/leadership/transfer")
    def v80_transfer_leadership(data: LeadershipTransferIn,
            account=Depends(current_account), db=Depends(write_db_dep)):
        actor = actor_gang(db, account.id, lock=True)
        if actor["rank"] != "leader":
            raise HTTPException(403, "Only the current gang leader can transfer leadership")
        if data.account_id == account.id:
            raise HTTPException(400, "Choose another active gang member")
        # Lock and re-check the canonical gang owner so concurrent transfers
        # cannot both succeed or leave the owner pointer behind the rank table.
        lock_suffix = " FOR UPDATE" if db.get_bind().dialect.name == "postgresql" else ""
        gang_row = one(db, """SELECT id,owner_account_id FROM v24_gangs
            WHERE id=:gang""" + lock_suffix, gang=actor["gang_id"])
        if not gang_row or int(gang_row["owner_account_id"]) != int(account.id):
            raise HTTPException(409, "Gang leadership changed; refresh and retry")
        target = target_member(db, actor["gang_id"], data.account_id, account.server_id)
        if target["rank"] == "leader":
            raise HTTPException(409, "Target already has a leader assignment; reconcile gang leadership first")
        now = int(time.time())
        changed = db.execute(text("""UPDATE v24_gangs SET owner_account_id=:new_owner
            WHERE id=:gang AND owner_account_id=:old_owner"""),
            {"new_owner": data.account_id, "gang": actor["gang_id"],
             "old_owner": account.id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Leadership transfer was already processed")
        # Enforce one canonical leader even if a legacy import left stale
        # leader labels on other active roster rows.
        db.execute(text("""UPDATE v24_gang_members SET rank='member'
            WHERE gang_id=:gang AND active=1 AND account_id<>:new_owner AND rank='leader'"""),
            {"gang": actor["gang_id"], "new_owner": data.account_id})
        db.execute(text("""UPDATE v73_gang_rank_assignments SET rank_key='member',updated_at=:now
            WHERE gang_id=:gang AND rank_key='leader' AND account_id<>:new_owner"""),
            {"gang": actor["gang_id"], "new_owner": data.account_id, "now": now})
        db.execute(text("""UPDATE v24_gang_members SET rank='member'
            WHERE gang_id=:gang AND account_id=:old_owner AND active=1"""),
            {"gang": actor["gang_id"], "old_owner": account.id})
        db.execute(text("""UPDATE v24_gang_members SET rank='leader'
            WHERE gang_id=:gang AND account_id=:new_owner AND active=1"""),
            {"gang": actor["gang_id"], "new_owner": data.account_id})
        db.execute(text("""INSERT INTO v73_gang_rank_assignments
            (account_id,gang_id,rank_key,updated_at)
            VALUES(:old_owner,:gang,'deputy',:now)
            ON CONFLICT(account_id) DO UPDATE SET gang_id=:gang,
                rank_key='deputy',updated_at=:now"""),
            {"old_owner": account.id, "gang": actor["gang_id"], "now": now})
        db.execute(text("""INSERT INTO v73_gang_rank_assignments
            (account_id,gang_id,rank_key,updated_at)
            VALUES(:new_owner,:gang,'leader',:now)
            ON CONFLICT(account_id) DO UPDATE SET gang_id=:gang,
                rank_key='leader',updated_at=:now"""),
            {"new_owner": data.account_id, "gang": actor["gang_id"], "now": now})
        log_action(db, actor["gang_id"], account.id, data.account_id,
                   "leadership_transferred", data.reason, previous="leader", new="leader")
        log_action(db, actor["gang_id"], account.id, account.id,
                   "former_leader_demoted", data.reason, previous="leader", new="deputy")
        db.commit()
        return {"success": True, "gang_id": int(actor["gang_id"]),
                "previous_leader": int(account.id), "new_leader": int(data.account_id),
                "previous_leader_rank": "deputy", "new_leader_rank": "leader"}

    @app.post("/v80/gangs/leave")
    def v80_leave_gang(data: LeaveIn, account=Depends(current_account), db=Depends(write_db_dep)):
        actor = actor_gang(db, account.id, lock=True)
        if actor["rank"] == "leader":
            raise HTTPException(409, "Gang leader must transfer leadership before leaving")
        changed = db.execute(text("""UPDATE v24_gang_members SET active=0,membership_generation=membership_generation+1
            WHERE gang_id=:gang AND account_id=:actor AND active=1"""),
            {"gang": actor["gang_id"], "actor": account.id})
        if changed.rowcount != 1:
            raise HTTPException(409, "Membership changed; retry")
        revoke_hq_sessions(db, int(actor["gang_id"]), int(account.id), "membership_left")
        revoked_leases = revoke_active_driver_leases(db, int(actor["gang_id"]), int(account.id), "gang membership left")
        db.execute(text("DELETE FROM v73_gang_rank_assignments WHERE account_id=:actor AND gang_id=:gang"),
                   {"actor": account.id, "gang": actor["gang_id"]})
        log_action(db, actor["gang_id"], account.id, account.id, "member_left", data.reason,
                   previous=actor["rank"])
        db.commit()
        return {"success": True, "status": "left", "revoked_driver_leases": revoked_leases}

    @app.post("/v80/gangs/members/warnings")
    def v80_issue_warning(data: MemberActionIn, account=Depends(current_account), db=Depends(write_db_dep)):
        actor = actor_gang(db, account.id, lock=True)
        leadership(actor)
        if data.account_id == account.id:
            raise HTTPException(403, "You cannot issue a warning to yourself")
        target = target_member(db, actor["gang_id"], data.account_id, account.server_id)
        if not can_manage(actor, target["rank"]):
            raise HTTPException(403, "Your rank cannot discipline this member")
        now = int(time.time())
        warning_id = db.execute(text("""INSERT INTO v80_gang_member_warnings
            (gang_id,target_id,issued_by,reason,severity,status,created_at,membership_generation)
            VALUES(:gang,:target,:actor,:reason,'normal','active',:now,:generation) RETURNING id"""),
            {"gang": actor["gang_id"], "target": data.account_id, "actor": account.id,
             "reason": data.reason.strip(), "now": now,
             "generation": target["membership_generation"]}).scalar_one()
        count = int(one(db, """SELECT COUNT(*) AS n FROM v80_gang_member_warnings
            WHERE gang_id=:gang AND target_id=:target
              AND membership_generation=:generation AND status='active'""",
            gang=actor["gang_id"], target=data.account_id,
            generation=target["membership_generation"])["n"])
        removed = False
        if count >= 3:
            changed = db.execute(text("""UPDATE v24_gang_members SET active=0,membership_generation=membership_generation+1
                WHERE gang_id=:gang AND account_id=:target AND active=1"""),
                {"gang": actor["gang_id"], "target": data.account_id})
            removed = changed.rowcount == 1
            if removed:
                revoke_hq_sessions(db, int(actor["gang_id"]), int(data.account_id), "three_active_warnings")
                db.execute(text("DELETE FROM v73_gang_rank_assignments WHERE account_id=:target AND gang_id=:gang"),
                           {"target": data.account_id, "gang": actor["gang_id"]})
                revoked_leases = revoke_active_driver_leases(db, int(actor["gang_id"]), int(data.account_id), "three active gang warnings")
            else:
                revoked_leases = 0
        log_action(db, actor["gang_id"], account.id, data.account_id,
                   "member_removed_three_warnings" if removed else "warning_issued",
                   data.reason, previous=target["rank"])
        db.commit()
        return {"success": True, "warning_id": int(warning_id), "active_warnings": count,
                "member_removed": removed, "revoked_driver_leases": revoked_leases if removed else 0}

    @app.post("/v80/gangs/members/warnings/clear")
    def v80_clear_warning(data: WarningClearIn, account=Depends(current_account), db=Depends(write_db_dep)):
        actor = actor_gang(db, account.id, lock=True)
        if actor["rank"] != "leader":
            raise HTTPException(403, "Only the gang leader can clear a disciplinary warning")
        warning = one(db, """SELECT * FROM v80_gang_member_warnings
            WHERE id=:id AND gang_id=:gang AND status='active'""",
            id=data.warning_id, gang=actor["gang_id"])
        if not warning:
            raise HTTPException(404, "Active warning not found")
        # A warning is actionable only inside the exact membership generation
        # in which it was issued. Old warnings remain visible in history but
        # cannot be edited after the member leaves or rejoins.
        current_membership = one(db, """SELECT membership_generation FROM v24_gang_members
            WHERE gang_id=:gang AND account_id=:target AND active=1""",
            gang=actor["gang_id"], target=warning["target_id"])
        if (not current_membership
                or int(current_membership["membership_generation"]) != int(warning["membership_generation"])):
            raise HTTPException(409, "Archived warning cannot be cleared; membership has changed")
        changed = db.execute(text("""UPDATE v80_gang_member_warnings
            SET status='cleared',resolved_at=:now
            WHERE id=:id AND gang_id=:gang AND status='active'
              AND membership_generation=:generation
              AND EXISTS (SELECT 1 FROM v24_gang_members m
                  WHERE m.gang_id=:gang AND m.account_id=:target AND m.active=1
                    AND m.membership_generation=:generation)"""),
            {"now": int(time.time()), "id": data.warning_id, "gang": actor["gang_id"],
             "generation": warning["membership_generation"], "target": warning["target_id"]})
        if changed.rowcount != 1:
            raise HTTPException(409, "Warning or membership changed; refresh and retry")
        log_action(db, actor["gang_id"], account.id, int(warning["target_id"]),
                   "warning_cleared", data.reason)
        db.commit()
        return {"success": True, "warning_id": data.warning_id, "status": "cleared"}

    @app.get("/v80/gangs/warnings")
    def v80_warning_history(limit: int = 50, offset: int = 0,
            account=Depends(current_account), db=Depends(db_dep)):
        actor = actor_gang(db, account.id)
        safe_limit = max(1, min(100, int(limit)))
        safe_offset = max(0, min(100000, int(offset)))
        rows = db.execute(text("""SELECT w.id,w.target_id,w.issued_by,w.reason,w.severity,
                w.status,w.membership_generation,w.created_at,w.resolved_at,
                COALESCE(target_profile.display_name,'لاعب') AS target_name,
                COALESCE(issuer_profile.display_name,'إدارة العصابة') AS issuer_name,
                CASE WHEN current_member.active=1
                           AND current_member.membership_generation=w.membership_generation
                     THEN 1 ELSE 0 END AS belongs_to_current_membership
            FROM v80_gang_member_warnings w
            LEFT JOIN profiles target_profile ON target_profile.account_id=w.target_id
            LEFT JOIN profiles issuer_profile ON issuer_profile.account_id=w.issued_by
            LEFT JOIN v24_gang_members current_member
                ON current_member.gang_id=w.gang_id AND current_member.account_id=w.target_id
            WHERE w.gang_id=:gang
            ORDER BY w.created_at DESC,w.id DESC
            LIMIT :limit OFFSET :offset"""),
            {"gang": actor["gang_id"], "limit": safe_limit, "offset": safe_offset}).mappings().all()
        total = int(one(db, "SELECT COUNT(*) AS n FROM v80_gang_member_warnings WHERE gang_id=:gang",
            gang=actor["gang_id"])["n"])
        events = []
        for row in rows:
            item = dict(row)
            item["belongs_to_current_membership"] = bool(item["belongs_to_current_membership"])
            item["effective_status"] = (item["status"] if item["belongs_to_current_membership"]
                else "archived")
            events.append(item)
        return {"version": "V80", "gang_id": int(actor["gang_id"]),
                "total": total, "limit": safe_limit, "offset": safe_offset,
                "warnings": events}

    @app.get("/v80/gangs/audit")
    def v80_audit(limit: int = 50, account=Depends(current_account), db=Depends(db_dep)):
        actor = actor_gang(db, account.id)
        rows = db.execute(text("""SELECT id,actor_id,target_id,action,previous_rank,new_rank,reason,created_at
            FROM v80_gang_member_actions WHERE gang_id=:gang
            ORDER BY created_at DESC,id DESC LIMIT :limit"""),
            {"gang": actor["gang_id"], "limit": max(1, min(100, int(limit)))}).mappings().all()
        return {"version": "V80", "events": [dict(row) for row in rows]}
