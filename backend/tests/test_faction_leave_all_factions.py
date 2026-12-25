"""Regression coverage for the shared leave lifecycle across all four official factions."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "all-faction-leave.db")
os.environ["JWT_SECRET"] = "test-only-all-faction-leave-secret-000000000000"
os.environ["APP_ENV"] = "test"

from fastapi.testclient import TestClient
from app.main import FactionMembership, SessionLocal, app

client = TestClient(app)


def make_character(email: str, name: str) -> dict:
    registered = client.post("/auth/register", json={
        "email": email,
        "password": "FactionLeave-Test-2026!",
    })
    assert registered.status_code == 200, registered.text
    created = client.post(
        "/account/characters",
        headers={"Authorization": "Bearer " + registered.json()["access_token"]},
        json={"server_id": "main", "display_name": name},
    )
    assert created.status_code == 200, created.text
    return {
        "account_id": int(created.json()["account_id"]),
        "headers": {"Authorization": "Bearer " + created.json()["access_token"]},
    }


def add_member(character: dict, faction_id: str, rank: int) -> None:
    with SessionLocal() as db:
        db.add(FactionMembership(
            account_id=character["account_id"],
            faction_id=faction_id,
            rank=rank,
            on_duty=False,
        ))
        db.commit()


def test_leave_lifecycle_is_available_and_isolated_for_all_official_factions():
    factions = ("police", "army", "ems", "republican_guard")
    members: dict[str, dict] = {}
    leaders: dict[str, dict] = {}
    leave_ids: dict[str, int] = {}

    for index, faction_id in enumerate(factions):
        members[faction_id] = make_character(
            f"leave-{faction_id}-member-{index}@test.invalid",
            f"Leave{faction_id.title()}Member",
        )
        leaders[faction_id] = make_character(
            f"leave-{faction_id}-leader-{index}@test.invalid",
            f"Leave{faction_id.title()}Leader",
        )
        add_member(members[faction_id], faction_id, 2)
        add_member(leaders[faction_id], faction_id, 14)

    # Every faction can request and see its own leave request.
    for faction_id in factions:
        requested = client.post(
            "/factions/leave/request",
            headers=members[faction_id]["headers"],
            json={"reason": "ظروف شخصية مؤقتة", "duration_hours": 12},
        )
        assert requested.status_code == 200, f"{faction_id}: {requested.text}"
        leave_ids[faction_id] = int(requested.json()["leave_id"])
        pending = client.get(
            "/factions/leave/pending",
            headers=leaders[faction_id]["headers"],
        )
        assert pending.status_code == 200, f"{faction_id}: {pending.text}"
        assert any(
            int(row["leave_id"]) == leave_ids[faction_id]
            for row in pending.json()["requests"]
        )

    # A leader of another faction cannot inspect or approve the request.
    for index, faction_id in enumerate(factions):
        other_faction = factions[(index + 1) % len(factions)]
        cross_review = client.post(
            f"/factions/leave/{leave_ids[faction_id]}/review",
            headers=leaders[other_faction]["headers"],
            json={"decision": "approve"},
        )
        assert cross_review.status_code == 404, (
            f"{faction_id} reviewed by {other_faction}: {cross_review.text}"
        )

    # The correct faction command can approve and the member receives the right status.
    for faction_id in factions:
        approved = client.post(
            f"/factions/leave/{leave_ids[faction_id]}/review",
            headers=leaders[faction_id]["headers"],
            json={"decision": "approve"},
        )
        assert approved.status_code == 200, f"{faction_id}: {approved.text}"
        assert approved.json()["status"] == "approved"
        assert approved.json()["ends_at"] - approved.json()["starts_at"] == 12 * 3600

        status = client.get(
            "/factions/leave",
            headers=members[faction_id]["headers"],
        )
        assert status.status_code == 200, f"{faction_id}: {status.text}"
        assert status.json()["faction_id"] == faction_id
        assert status.json()["on_leave"] is True

    print("PASS: police, army, EMS and Republican Guard complete the server leave lifecycle")
    print("PASS: cross-faction command cannot review another faction's leave request")
