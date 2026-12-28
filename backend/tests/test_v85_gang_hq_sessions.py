import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v85_gang_hq.db")
os.environ["JWT_SECRET"] = "test-only-v85-gang-hq-session-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, _AUTH_HITS, _AUTH_LOCK
from app.v85_gang_hq_sessions import issue_v85_hq_session
from fastapi import HTTPException

client = TestClient(app)


def register(email, name):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    return response.json()["account_id"], {"Authorization": "Bearer " + response.json()["access_token"]}


def create_gang(suffix):
    account_id, headers = register(f"v85-{suffix}@test.invalid", "V85 member")
    response = client.post("/v24/gangs", headers=headers, json={
        "name": f"V85 Gang {suffix}", "tag": ("V" + suffix.upper())[:8]
    })
    assert response.status_code == 200, response.text
    return account_id, headers


def test_entry_issues_hashed_session_and_preserves_v73_private_room_routing():
    account_id, headers = create_gang("one")
    entered = client.post("/v73/gangs/hq/enter", headers=headers)
    assert entered.status_code == 200, entered.text
    payload = entered.json()
    destination = payload["destination"]
    assert 1 <= destination["hq_no"] <= 6 and 1 <= destination["room_no"] <= 6
    assert len(payload["session_token"]) >= 32
    with SessionLocal() as db:
        row = db.execute(text("SELECT * FROM v85_gang_hq_sessions WHERE account_id=:a"),
                         {"a": account_id}).mappings().one()
        assert row["status"] == "active"
        assert row["token_hash"] != payload["session_token"]
        assert len(row["token_hash"]) == 64
        assert row["expires_at"] > row["issued_at"]
        log = db.execute(text("SELECT action FROM v85_gang_hq_access_log WHERE account_id=:a"),
                         {"a": account_id}).scalars().all()
        assert "entry_granted" in log


def test_reentry_replaces_previous_session_without_changing_private_room():
    _, headers = create_gang("two")
    first = client.post("/v73/gangs/hq/enter", headers=headers).json()
    second = client.post("/v73/gangs/hq/enter", headers=headers).json()
    assert first["destination"]["interior_scene"] == second["destination"]["interior_scene"]
    assert first["session_token"] != second["session_token"]
    old_heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers,
                                json={"session_token": first["session_token"]})
    assert old_heartbeat.status_code == 404
    new_heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers,
                                json={"session_token": second["session_token"]})
    assert new_heartbeat.status_code == 200


def test_exit_revokes_session_and_is_audited():
    account_id, headers = create_gang("three")
    entered = client.post("/v73/gangs/hq/enter", headers=headers).json()
    token = entered["session_token"]
    exited = client.post("/v85/gangs/hq/exit", headers=headers, json={"session_token": token})
    assert exited.status_code == 200 and exited.json()["status"] == "exited"
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers, json={"session_token": token})
    assert heartbeat.status_code == 404
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v85_gang_hq_sessions WHERE account_id=:a"),
                            {"a": account_id}).scalar_one()
        events = db.execute(text("SELECT action FROM v85_gang_hq_access_log WHERE account_id=:a"),
                            {"a": account_id}).scalars().all()
    assert status == "exited" and "exit_completed" in events


def test_membership_removal_revokes_active_session_on_heartbeat():
    account_id, headers = create_gang("four")
    token = client.post("/v73/gangs/hq/enter", headers=headers).json()["session_token"]
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:a"), {"a": account_id})
        db.commit()
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers, json={"session_token": token})
    assert heartbeat.status_code == 403
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v85_gang_hq_sessions WHERE account_id=:a"),
                            {"a": account_id}).scalar_one()
    assert status == "revoked"


def test_lockdown_blocks_entry_and_revokes_existing_session():
    account_id, headers = create_gang("five")
    entered = client.post("/v73/gangs/hq/enter", headers=headers).json()
    token = entered["session_token"]
    with SessionLocal() as db:
        gang_id = db.execute(text("SELECT gang_id FROM v24_gang_members WHERE account_id=:a"),
                             {"a": account_id}).scalar_one()
        db.execute(text("""INSERT INTO v76_gang_security_state
            (gang_id,lockdown,updated_by,updated_at) VALUES(:g,1,:a,100)
            ON CONFLICT(gang_id) DO UPDATE SET lockdown=1,updated_by=:a,updated_at=100"""),
            {"g": gang_id, "a": account_id})
        db.commit()
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers, json={"session_token": token})
    assert heartbeat.status_code == 423
    blocked = client.post("/v73/gangs/hq/enter", headers=headers)
    assert blocked.status_code == 423


def test_expired_session_cannot_be_renewed_and_is_audited():
    account_id, headers = create_gang("expired")
    token = client.post("/v73/gangs/hq/enter", headers=headers).json()["session_token"]
    with SessionLocal() as db:
        db.execute(text("""UPDATE v85_gang_hq_sessions SET expires_at=1
            WHERE account_id=:a AND status='active'"""), {"a": account_id})
        db.commit()
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers, json={"session_token": token})
    assert heartbeat.status_code == 409
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v85_gang_hq_sessions WHERE account_id=:a"),
                            {"a": account_id}).scalar_one()
        events = db.execute(text("SELECT action FROM v85_gang_hq_access_log WHERE account_id=:a"),
                            {"a": account_id}).scalars().all()
    assert status == "expired" and "session_expired" in events


def test_audit_requires_captain_and_returns_recent_events():
    leader_id, leader_headers = create_gang("six")
    entered = client.post("/v73/gangs/hq/enter", headers=leader_headers)
    assert entered.status_code == 200
    leader_audit = client.get("/v85/gangs/hq/audit", headers=leader_headers)
    assert leader_audit.status_code == 200
    assert any(event["action"] == "entry_granted" for event in leader_audit.json()["events"])
    member_id, member_headers = register("v85-recruit@test.invalid", "V85 recruit")
    with SessionLocal() as db:
        gang_id = db.execute(text("SELECT gang_id FROM v24_gang_members WHERE account_id=:a"),
                             {"a": leader_id}).scalar_one()
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active) VALUES(:g,:a,'member',:now,1)"""),
            {"g": gang_id, "a": member_id, "now": 100})
        db.commit()
    denied = client.get("/v85/gangs/hq/audit", headers=member_headers)
    assert denied.status_code == 403


def test_another_account_cannot_heartbeat_or_exit_a_session():
    _, owner_headers = create_gang("seven")
    _, outsider_headers = register("v85-outsider@test.invalid", "V85 outsider")
    token = client.post("/v73/gangs/hq/enter", headers=owner_headers).json()["session_token"]
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=outsider_headers,
                            json={"session_token": token})
    assert heartbeat.status_code == 404
    exit_result = client.post("/v85/gangs/hq/exit", headers=outsider_headers,
                              json={"session_token": token})
    assert exit_result.status_code == 200 and exit_result.json()["status"] == "not_active"
    valid = client.post("/v85/gangs/hq/heartbeat", headers=owner_headers,
                        json={"session_token": token})
    assert valid.status_code == 200


def test_leave_and_rejoin_does_not_revive_previous_hq_session():
    account_id, headers = create_gang("rejoin")
    token = client.post("/v73/gangs/hq/enter", headers=headers).json()["session_token"]
    with SessionLocal() as db:
        session = db.execute(text(
            "SELECT issued_at,membership_generation FROM v85_gang_hq_sessions WHERE account_id=:a AND status='active'"
        ), {"a": account_id}).mappings().one()
        assert int(session["membership_generation"]) == 1
        # Simulate removal followed by a new membership in the same gang.
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:a"), {"a": account_id})
        db.execute(text("""UPDATE v24_gang_members
            SET active=1,joined_at=:joined,
                membership_generation=membership_generation+1
            WHERE account_id=:a"""),
            {"a": account_id, "joined": int(session["issued_at"])})
        db.commit()
    heartbeat = client.post(
        "/v85/gangs/hq/heartbeat", headers=headers, json={"session_token": token}
    )
    assert heartbeat.status_code == 403
    with SessionLocal() as db:
        row = db.execute(text(
            "SELECT status,end_reason FROM v85_gang_hq_sessions WHERE account_id=:a"
        ), {"a": account_id}).mappings().one()
    assert row["status"] == "revoked"
    assert row["end_reason"] == "membership_rejoined"



def test_invalid_membership_cannot_replace_an_existing_hq_session():
    account_id, headers = create_gang("invalid-reentry")
    entered = client.post("/v73/gangs/hq/enter", headers=headers)
    assert entered.status_code == 200, entered.text
    token = entered.json()["session_token"]
    destination = entered.json()["destination"]
    with SessionLocal() as db:
        gang = {"gang_id": int(db.execute(text(
            "SELECT gang_id FROM v24_gang_members WHERE account_id=:a"
        ), {"a": account_id}).scalar_one())}
        db.execute(text(
            "UPDATE v24_gang_members SET active=0 WHERE account_id=:a"
        ), {"a": account_id})
        db.commit()
        try:
            issue_v85_hq_session(db, gang, destination, account_id)
            assert False, "An inactive member must not receive an HQ session"
        except HTTPException as exc:
            assert exc.status_code == 403
        status = db.execute(text(
            "SELECT status FROM v85_gang_hq_sessions WHERE account_id=:a AND status='active'"
        ), {"a": account_id}).scalar_one()
        assert status == "active"
        # The original bearer token remains usable only until heartbeat detects
        # the revoked membership; failed re-entry itself must not replace it.
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers,
                            json={"session_token": token})
    assert heartbeat.status_code == 403



def test_hq_session_membership_rejects_cross_server_gang_owner():
    account_id, headers = create_gang("server-isolation")
    token = client.post("/v73/gangs/hq/enter", headers=headers).json()["session_token"]
    # This module intentionally exercises the public registration throttle;
    # clear only its test-client bucket so this isolation test remains independent
    # of how many earlier tests registered accounts.
    with _AUTH_LOCK:
        _AUTH_HITS.pop(("/auth/register", "testclient"), None)
    foreign_owner_id, _ = register("v85-foreign-owner@test.invalid", "Foreign server owner")
    with SessionLocal() as db:
        gang_id = db.execute(text(
            "SELECT gang_id FROM v24_gang_members WHERE account_id=:a"
        ), {"a": account_id}).scalar_one()
        db.execute(text("UPDATE accounts SET server_id=server_id+1 WHERE id=:a"),
                   {"a": foreign_owner_id})
        db.execute(text("UPDATE v24_gangs SET owner_account_id=:owner WHERE id=:g"),
                   {"owner": foreign_owner_id, "g": gang_id})
        db.commit()

    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=headers,
                            json={"session_token": token})
    assert heartbeat.status_code == 403
    audit = client.get("/v85/gangs/hq/audit", headers=headers)
    assert audit.status_code == 403
    with SessionLocal() as db:
        row = db.execute(text(
            "SELECT status,end_reason FROM v85_gang_hq_sessions WHERE account_id=:a"
        ), {"a": account_id}).mappings().one()
    assert row["status"] == "revoked"
    assert row["end_reason"] == "membership_revoked"



def test_cross_server_gang_member_cannot_enter_hq():
    account_id, headers = create_gang("entry-server-isolation")
    with _AUTH_LOCK:
        _AUTH_HITS.pop(("/auth/register", "testclient"), None)
    foreign_owner_id, _ = register(
        "v85-entry-foreign-owner@test.invalid", "Foreign server owner"
    )
    with SessionLocal() as db:
        gang_id = db.execute(text(
            "SELECT gang_id FROM v24_gang_members WHERE account_id=:a"
        ), {"a": account_id}).scalar_one()
        db.execute(text("UPDATE accounts SET server_id=server_id+1 WHERE id=:a"),
                   {"a": foreign_owner_id})
        db.execute(text("UPDATE v24_gangs SET owner_account_id=:owner WHERE id=:g"),
                   {"owner": foreign_owner_id, "g": gang_id})
        db.commit()

    entered = client.post("/v73/gangs/hq/enter", headers=headers)
    assert entered.status_code == 403
    with SessionLocal() as db:
        active = db.execute(text(
            "SELECT COUNT(*) FROM v85_gang_hq_sessions WHERE account_id=:a AND status='active'"
        ), {"a": account_id}).scalar_one()
    assert active == 0
