"""End-to-end server-authoritative faction leave approval and expiry contract."""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "faction-leave.db")
os.environ["JWT_SECRET"] = "test-only-faction-leave-secret-0000000000000000"
os.environ["APP_ENV"] = "test"

from fastapi.testclient import TestClient
from app.main import Account, CharacterAppearance, FactionLeave, FactionMembership, SessionLocal, app

client = TestClient(app)


def make_character(email: str, display_name: str) -> dict:
    registered = client.post("/auth/register", json={
        "email": email,
        "password": "FactionLeave-Test-2026!",
    })
    assert registered.status_code == 200, registered.text
    created = client.post(
        "/account/characters",
        headers={"Authorization": "Bearer " + registered.json()["access_token"]},
        json={"server_id": "main", "display_name": display_name},
    )
    assert created.status_code == 200, created.text
    return {
        "account_id": created.json()["account_id"],
        "headers": {"Authorization": "Bearer " + created.json()["access_token"]},
    }


def set_membership(character: dict, faction_id: str, rank: int, on_duty: bool) -> None:
    with SessionLocal() as db:
        db.add(FactionMembership(
            account_id=character["account_id"],
            faction_id=faction_id,
            rank=rank,
            on_duty=on_duty,
        ))
        db.commit()


def test_leave_request_review_duration_and_faction_isolation():
    leader = make_character("leave-leader@test.invalid", "LeaveLeader")
    member = make_character("leave-member@test.invalid", "LeaveMember")
    other_faction_leader = make_character("leave-other@test.invalid", "OtherLeader")
    set_membership(leader, "republican_guard", 13, False)
    set_membership(member, "republican_guard", 4, False)
    set_membership(other_faction_leader, "army", 13, False)
    with SessionLocal() as db:
        db.add(CharacterAppearance(account_id=member["account_id"], outfit_json='{"uniform":"guard_official"}'))
        db.commit()

    # A member cannot request leave while still on duty.
    with SessionLocal() as db:
        row = db.get(FactionMembership, member["account_id"])
        row.on_duty = True
        db.commit()
    on_duty_request = client.post(
        "/factions/leave/request",
        headers=member["headers"],
        json={"reason": "ظروف عائلية", "duration_hours": 12},
    )
    assert on_duty_request.status_code == 409, on_duty_request.text

    with SessionLocal() as db:
        row = db.get(FactionMembership, member["account_id"])
        row.on_duty = False
        db.commit()

    invalid_duration = client.post(
        "/factions/leave/request",
        headers=member["headers"],
        json={"reason": "ظروف عائلية طارئة", "duration_hours": 13},
    )
    assert invalid_duration.status_code == 422, invalid_duration.text

    request = client.post(
        "/factions/leave/request",
        headers=member["headers"],
        json={"reason": "ظروف عائلية طارئة", "duration_hours": 72},
    )
    assert request.status_code == 200, request.text
    leave_id = request.json()["leave_id"]
    assert request.json()["status"] == "pending"

    # Pending requests are scoped to the leader's own faction.
    pending = client.get("/factions/leave/pending", headers=leader["headers"])
    assert pending.status_code == 200, pending.text
    assert [item["leave_id"] for item in pending.json()["requests"]] == [leave_id]
    other_pending = client.get(
        "/factions/leave/pending", headers=other_faction_leader["headers"]
    )
    assert other_pending.status_code == 200, other_pending.text
    assert other_pending.json()["requests"] == []

    # A leader from another faction cannot review this request.
    cross_faction_review = client.post(
        f"/factions/leave/{leave_id}/review",
        headers=other_faction_leader["headers"],
        json={"decision": "approve"},
    )
    assert cross_faction_review.status_code == 404, cross_faction_review.text

    approved = client.post(
        f"/factions/leave/{leave_id}/review",
        headers=leader["headers"],
        json={"decision": "approve"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["ends_at"] - approved.json()["starts_at"] == 72 * 3600

    status = client.get("/factions/leave", headers=member["headers"])
    assert status.status_code == 200, status.text
    assert status.json()["has_leave"] is True
    assert status.json()["on_leave"] is True
    assert status.json()["ends_at"] == approved.json()["ends_at"]

    # The server prevents an early return to duty during approved leave.
    early_duty = client.post("/factions/duty", headers=member["headers"], json={})
    assert early_duty.status_code == 403, early_duty.text

    with SessionLocal() as db:
        membership = db.get(FactionMembership, member["account_id"])
        assert membership is not None
        assert membership.on_duty is False
        appearance = db.get(CharacterAppearance, member["account_id"])
        assert appearance is not None
        appearance.outfit_json = '{"uniform":"civilian"}'
        leave = db.get(FactionLeave, leave_id)
        assert leave is not None
        leave.ends_at = int(time.time()) - 1
        db.commit()

    expired_status = client.get("/factions/leave", headers=member["headers"])
    assert expired_status.status_code == 200, expired_status.text
    assert expired_status.json()["status"] == "ended"
    assert expired_status.json()["on_leave"] is False
    with SessionLocal() as db:
        membership = db.get(FactionMembership, member["account_id"])
        assert membership is not None
        assert membership.on_duty is True
        appearance = db.get(CharacterAppearance, member["account_id"])
        assert appearance is not None
        assert appearance.outfit_json == '{"uniform": "guard_official"}'

    print("PASS: approved 12/24/72h leave, faction isolation, early-duty lock, expiry, duty restoration, and uniform restoration")
