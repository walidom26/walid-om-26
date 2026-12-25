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
from app.main import Account, FactionMembership, SessionLocal, app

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


def test_leave_lifecycle_is_available_for_police_army_ems_and_guard():
    factions = ("police", "army", "ems", "republican_guard")
    for index, faction_id in enumerate(factions):
        member = make_character(
            f"leave-{faction_id}-member-{index}@test.invalid",
            f"Leave{faction_id.title()}Member",
        )
        leader = make_character(
            f"leave-{faction_id}-leader-{index}@test.invalid",
            f"Leave{faction_id.title()}Leader",
        )
        add_member(member, faction_id, 2)
        add_member(leader, faction_id, 14)

        requested = client.post(
            "/factions/leave/request",
            headers=member["headers"],
            json={"reason": "ظروف شخصية مؤقتة", "duration_hours": 12},
        )
        assert requested.status_code == 200, f"{faction_id}: {requested.text}"
        leave_id = int(requested.json()["leave_id"])

        pending = client.get("/factions/leave/pending", headers=leader["headers"])
        assert pending.status_code == 200, f"{faction_id}: {pending.text}"
        assert any(int(row["leave_id"]) == leave_id for row in pending.json()["requests"])

        approved = client.post(
            f"/factions/leave/{leave_id}/review",
            headers=leader["headers"],
            json={"decision": "approve"},
        )
        assert approved.status_code == 200, f"{faction_id}: {approved.text}"
        assert approved.json()["status"] == "approved"
        assert approved.json()["ends_at"] - approved.json()["starts_at"] == 12 * 3600

        status = client.get("/factions/leave", headers=member["headers"])
        assert status.status_code == 200, f"{faction_id}: {status.text}"
        assert status.json()["faction_id"] == faction_id
        assert status.json()["on_leave"] is True

    print("PASS: police, army, EMS and Republican Guard all complete the server leave lifecycle")
