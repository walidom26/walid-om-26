"""V86: server-authoritative private phone-call signaling for accepted friends.

This module owns call invitations and LiveKit room authorization. It deliberately
does not pretend that signaling alone proves Android microphone/audio playback.
"""
from __future__ import annotations

import time
import uuid

from fastapi import BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text


CALL_RING_SECONDS = 45
CALL_MAX_SECONDS = 60 * 60


class PhoneCallInviteIn(BaseModel):
    recipient_account_id: int = Field(gt=0)


class PhoneCallDecisionIn(BaseModel):
    decision: str = Field(pattern="^(accept|decline)$")


def _room_name(call_id: int, nonce: str) -> str:
    return f"wise-phone-call-{call_id}-{nonce[:16]}"


def register_v86_phone_calls(app, engine, current_account, db_dep,
                             friend_is_accepted, friend_is_blocked,
                             live_world, livekit_access_token,
                             configured_livekit_public_url):
    id_column = ("BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql"
                 else "INTEGER PRIMARY KEY AUTOINCREMENT")
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v86_phone_calls (
            id {id_column},
            caller_id INTEGER NOT NULL,
            recipient_id INTEGER NOT NULL,
            server_id VARCHAR(64) NOT NULL,
            status VARCHAR(16) NOT NULL DEFAULT 'ringing',
            room_nonce VARCHAR(40) NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            accepted_at INTEGER,
            ended_at INTEGER,
            ended_by INTEGER,
            end_reason VARCHAR(32) NOT NULL DEFAULT '')"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v86_phone_calls_caller_status
            ON v86_phone_calls(caller_id,status,created_at)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v86_phone_calls_recipient_status
            ON v86_phone_calls(recipient_id,status,created_at)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v86_phone_calls_status_expiry
            ON v86_phone_calls(status,expires_at,accepted_at)"""))

    def expire_pending(db, account_id: int, now: int) -> None:
        db.execute(text("""UPDATE v86_phone_calls SET status='missed',ended_at=:now,
            end_reason='ring_timeout'
            WHERE status='ringing' AND expires_at<=:now
              AND (caller_id=:account OR recipient_id=:account)"""),
            {"now": now, "account": account_id})
        db.execute(text("""UPDATE v86_phone_calls SET status='ended',ended_at=:now,
            end_reason='maximum_duration'
            WHERE status='accepted' AND accepted_at<=:cutoff
              AND (caller_id=:account OR recipient_id=:account)"""),
            {"now": now, "cutoff": now - CALL_MAX_SECONDS, "account": account_id})

    def expire_stale_calls(db, now: int) -> None:
        """Release expired ringing/accepted calls for every participant.

        Expiring only the current caller leaves another player's stale ringing
        row active forever if that player never polls the phone-call list.
        """
        db.execute(text("""UPDATE v86_phone_calls SET status='missed',ended_at=:now,
            end_reason='ring_timeout'
            WHERE status='ringing' AND expires_at<=:now"""), {"now": now})
        db.execute(text("""UPDATE v86_phone_calls SET status='ended',ended_at=:now,
            end_reason='maximum_duration'
            WHERE status='accepted' AND accepted_at<=:cutoff"""),
            {"now": now, "cutoff": now - CALL_MAX_SECONDS})

    def get_call(db, call_id: int, lock: bool = False):
        suffix = " FOR UPDATE" if lock and db.get_bind().dialect.name == "postgresql" else ""
        return db.execute(text("SELECT * FROM v86_phone_calls WHERE id=:id" + suffix),
                          {"id": call_id}).mappings().first()

    def participant(row, account_id: int) -> bool:
        return int(account_id) in (int(row["caller_id"]), int(row["recipient_id"]))

    def serialize(row, account_id: int, peer_display_name: str = "") -> dict:
        peer_id = int(row["recipient_id"] if int(row["caller_id"]) == int(account_id)
                      else row["caller_id"])
        return {
            "call_id": int(row["id"]),
            "direction": "outgoing" if int(row["caller_id"]) == int(account_id) else "incoming",
            "peer_account_id": peer_id,
            "peer_display_name": str(row.get("peer_display_name") or peer_display_name or f"Player {peer_id}"),
            "status": str(row["status"]),
            "created_at": int(row["created_at"]),
            "expires_at": int(row["expires_at"]),
            "accepted_at": int(row["accepted_at"] or 0),
            "can_join_audio": row["status"] == "accepted",
        }

    @app.post("/v86/phone-calls")
    def v86_create_phone_call(data: PhoneCallInviteIn, background_tasks: BackgroundTasks,
                              account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        expire_stale_calls(db, now)
        expire_pending(db, account.id, now)
        if int(data.recipient_account_id) == int(account.id):
            raise HTTPException(400, "You cannot call your own account")
        low_id, high_id = sorted((int(account.id), int(data.recipient_account_id)))
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
                       {"key": f"wise_city_phone_call:{account.server_id}:{low_id}:{high_id}"})
            db.execute(text("SELECT id FROM accounts WHERE id IN (:a,:b) ORDER BY id FOR UPDATE"),
                       {"a": low_id, "b": high_id}).all()
        peer = db.execute(text("""SELECT a.id,a.server_id,p.display_name
            FROM accounts a LEFT JOIN profiles p ON p.account_id=a.id WHERE a.id=:id"""),
                          {"id": data.recipient_account_id}).mappings().first()
        if not peer or str(peer["server_id"]) != str(account.server_id):
            raise HTTPException(404, "Friend is not on this character server")
        if friend_is_blocked(db, account.id, data.recipient_account_id):
            raise HTTPException(403, "Calls are blocked between these accounts")
        if not friend_is_accepted(db, account.id, data.recipient_account_id):
            raise HTTPException(403, "Phone calls are available to accepted friends only")
        if not live_world.is_online(data.recipient_account_id):
            raise HTTPException(409, "Friend is currently offline")
        recent_invites = int(db.execute(text("""SELECT COUNT(*) FROM v86_phone_calls
            WHERE caller_id=:caller AND created_at>=:since"""),
            {"caller": account.id, "since": now - 600}).scalar() or 0)
        if recent_invites >= 10:
            raise HTTPException(429, "Too many call invitations. Try again later.")
        recent_pair = db.execute(text("""SELECT created_at FROM v86_phone_calls
            WHERE caller_id=:caller AND recipient_id=:recipient
              AND created_at>=:since
            ORDER BY id DESC LIMIT 1"""),
            {"caller": account.id, "recipient": data.recipient_account_id,
             "since": now - 30}).first()
        if recent_pair:
            raise HTTPException(429, "Wait before calling this friend again.")
        active = db.execute(text("""SELECT id FROM v86_phone_calls
            WHERE status IN ('ringing','accepted')
              AND (caller_id=:a OR recipient_id=:a OR caller_id=:b OR recipient_id=:b)
            ORDER BY id DESC LIMIT 1"""),
            {"a": account.id, "b": data.recipient_account_id}).first()
        if active:
            raise HTTPException(409, "One of these players is already in a call")
        nonce = uuid.uuid4().hex
        call_id = db.execute(text("""INSERT INTO v86_phone_calls
            (caller_id,recipient_id,server_id,status,room_nonce,created_at,expires_at)
            VALUES(:caller,:recipient,:server,'ringing',:nonce,:now,:expires)
            RETURNING id"""),
            {"caller": account.id, "recipient": data.recipient_account_id,
             "server": str(account.server_id), "nonce": nonce,
             "now": now, "expires": now + CALL_RING_SECONDS}).scalar_one()
        db.commit()
        row = get_call(db, int(call_id))
        background_tasks.add_task(live_world.notify_account, int(data.recipient_account_id), {
            "type": "phone_call_invite",
            "call_id": int(call_id),
            "caller_account_id": int(account.id),
            "expires_at": int(row["expires_at"]),
        })
        return {"success": True, **serialize(row, account.id, str(peer["display_name"] or ""))}

    @app.get("/v86/phone-calls")
    def v86_phone_calls(account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        expire_pending(db, account.id, now)
        rows = db.execute(text("""SELECT c.*,p.display_name AS peer_display_name
            FROM v86_phone_calls c
            LEFT JOIN profiles p ON p.account_id=CASE
                WHEN c.caller_id=:account THEN c.recipient_id ELSE c.caller_id END
            WHERE (c.caller_id=:account OR c.recipient_id=:account)
              AND c.created_at>=:since
            ORDER BY c.id DESC LIMIT 50"""),
            {"account": account.id, "since": now - 7 * 86400}).mappings().all()
        db.commit()
        return {"calls": [serialize(row, account.id) for row in rows]}

    @app.post("/v86/phone-calls/{call_id}/decision")
    def v86_decide_phone_call(call_id: int, data: PhoneCallDecisionIn,
                              background_tasks: BackgroundTasks,
                              account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        row = get_call(db, call_id, lock=True)
        if not row or not participant(row, account.id):
            raise HTTPException(404, "Phone call not found")
        if int(row["recipient_id"]) != int(account.id) or row["status"] != "ringing":
            raise HTTPException(409, "Only the invited friend can answer a ringing call")
        if int(row["expires_at"]) <= now:
            db.execute(text("""UPDATE v86_phone_calls SET status='missed',ended_at=:now,
                end_reason='ring_timeout' WHERE id=:id AND status='ringing'"""),
                {"now": now, "id": call_id})
            db.commit()
            raise HTTPException(409, "Phone call invitation has expired")
        if data.decision == "accept":
            caller_id = int(row["caller_id"])
            if friend_is_blocked(db, account.id, caller_id) or not friend_is_accepted(
                    db, account.id, caller_id):
                raise HTTPException(403, "Friendship is no longer eligible for calls")
            if not live_world.is_online(caller_id):
                db.execute(text("""UPDATE v86_phone_calls SET status='missed',ended_at=:now,
                    ended_by=:actor,end_reason='caller_offline'
                    WHERE id=:id AND status='ringing'"""),
                    {"now": now, "actor": account.id, "id": call_id})
                db.commit()
                raise HTTPException(409, "Caller disconnected before the call was answered")
            db.execute(text("""UPDATE v86_phone_calls SET status='accepted',accepted_at=:now
                WHERE id=:id AND status='ringing'"""), {"now": now, "id": call_id})
            result_status = "accepted"
        else:
            db.execute(text("""UPDATE v86_phone_calls SET status='declined',ended_at=:now,
                ended_by=:actor,end_reason='declined'
                WHERE id=:id AND status='ringing'"""),
                {"now": now, "actor": account.id, "id": call_id})
            result_status = "declined"
        db.commit()
        background_tasks.add_task(live_world.notify_account, int(row["caller_id"]), {
            "type": "phone_call_status", "call_id": int(call_id),
            "status": result_status, "actor_account_id": int(account.id),
        })
        return {"success": True, "call_id": call_id, "status": result_status}

    @app.post("/v86/phone-calls/{call_id}/end")
    def v86_end_phone_call(call_id: int, background_tasks: BackgroundTasks,
                           account=Depends(current_account), db=Depends(db_dep)):
        now = int(time.time())
        row = get_call(db, call_id, lock=True)
        if not row or not participant(row, account.id):
            raise HTTPException(404, "Phone call not found")
        if row["status"] not in ("ringing", "accepted"):
            return {"success": True, "call_id": call_id, "status": row["status"]}
        db.execute(text("""UPDATE v86_phone_calls SET status='ended',ended_at=:now,
            ended_by=:actor,end_reason='participant_hangup' WHERE id=:id
            AND status IN ('ringing','accepted')"""),
            {"now": now, "actor": account.id, "id": call_id})
        db.commit()
        peer_id = int(row["recipient_id"] if int(row["caller_id"]) == int(account.id) else row["caller_id"])
        background_tasks.add_task(live_world.notify_account, peer_id, {
            "type": "phone_call_status", "call_id": int(call_id),
            "status": "ended", "actor_account_id": int(account.id),
        })
        return {"success": True, "call_id": call_id, "status": "ended"}

    @app.post("/v86/phone-calls/{call_id}/audio-token")
    def v86_phone_call_audio_token(call_id: int, account=Depends(current_account),
                                   db=Depends(db_dep)):
        row = get_call(db, call_id, lock=True)
        if not row or not participant(row, account.id):
            raise HTTPException(404, "Phone call not found")
        now = int(time.time())
        if row["status"] != "accepted" or not row["accepted_at"]:
            raise HTTPException(409, "Both friends must accept the call before joining audio")
        if now - int(row["accepted_at"]) > CALL_MAX_SECONDS:
            raise HTTPException(409, "Phone call session has expired")
        if str(row["server_id"]) != str(account.server_id):
            raise HTTPException(404, "Phone call belongs to another character server")
        peer_id = int(row["recipient_id"] if int(row["caller_id"]) == int(account.id)
                      else row["caller_id"])
        if friend_is_blocked(db, account.id, peer_id) or not friend_is_accepted(
                db, account.id, peer_id):
            raise HTTPException(403, "Friendship or call permission is no longer valid")
        public_url = configured_livekit_public_url()
        if not public_url:
            raise HTTPException(503, "Private phone audio service is not configured")
        room = _room_name(int(row["id"]), str(row["room_nonce"]))
        token = livekit_access_token(account.id, room)
        return {"success": True, "url": public_url, "room": room, "token": token,
                "call_id": call_id, "mode": "private_friend_call"}
