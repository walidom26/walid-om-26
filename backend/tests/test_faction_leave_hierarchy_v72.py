"""V72 integration checks for strict faction leave-review hierarchy."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "faction_leave_hierarchy.db")
os.environ["JWT_SECRET"] = "test-only-faction-leave-hierarchy-secret-000000000000"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, FactionMembership, FactionLeave

client = TestClient(app)


def register(email: str, name: str) -> tuple[dict, int]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "FactionLeave!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload, int(payload["account_id"])


command, command_id = register("leave-command12@test.invalid", "LeaveCommand12")
peer, peer_id = register("leave-peer12@test.invalid", "LeavePeer12")
senior, senior_id = register("leave-senior13@test.invalid", "LeaveSenior13")
chief, chief_id = register("leave-chief14@test.invalid", "LeaveChief14")
self_member, self_id = register("leave-self12@test.invalid", "LeaveSelf12")

with SessionLocal() as db:
    for account_id, rank, on_duty in (
        (command_id, 12, True),
        (peer_id, 12, False),
        (senior_id, 13, False),
        (chief_id, 14, True),
        (self_id, 12, False),
    ):
        db.add(FactionMembership(
            account_id=account_id,
            faction_id="republican_guard",
            rank=rank,
            on_duty=on_duty,
        ))
    db.commit()


def headers(payload: dict) -> dict:
    return {"Authorization": "Bearer " + payload["access_token"]}


def request_leave(payload: dict, suffix: str) -> int:
    response = client.post("/factions/leave/request", headers=headers(payload), json={
        "reason": "Temporary personal leave request",
        "duration_hours": 24,
    })
    assert response.status_code == 200, response.text
    return int(response.json()["leave_id"])


peer_leave = request_leave(peer, "peer")
senior_leave = request_leave(senior, "senior")
self_leave = request_leave(self_member, "self")

# A public rank-11 commander (stored rank 12) cannot review equal or higher ranks.
equal_review = client.post(
    f"/factions/leave/{peer_leave}/review",
    headers=headers(command),
    json={"decision": "approve"},
)
assert equal_review.status_code == 403, equal_review.text

higher_review = client.post(
    f"/factions/leave/{senior_leave}/review",
    headers=headers(command),
    json={"decision": "approve"},
)
assert higher_review.status_code == 403, higher_review.text

# A member cannot approve their own request, even if they meet the command threshold.
self_review = client.post(
    f"/factions/leave/{self_leave}/review",
    headers=headers(self_member),
    json={"decision": "approve"},
)
assert self_review.status_code == 403, self_review.text

with SessionLocal() as db:
    assert db.get(FactionLeave, peer_leave).status == "pending"
    assert db.get(FactionLeave, senior_leave).status == "pending"
    assert db.get(FactionLeave, self_leave).status == "pending"

# Public rank 13 (stored rank 14) can approve a lower-ranked public rank-12 member.
valid_review = client.post(
    f"/factions/leave/{senior_leave}/review",
    headers=headers(chief),
    json={"decision": "approve"},
)
assert valid_review.status_code == 200, valid_review.text
assert valid_review.json()["status"] == "approved"

print("PASS: faction leave reviews reject self-review and equal/higher ranks; senior command may approve lower ranks")
