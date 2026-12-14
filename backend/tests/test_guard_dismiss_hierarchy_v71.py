"""V71 integration checks for Republican Guard dismissal rank hierarchy."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "guard_hierarchy.db")
os.environ["JWT_SECRET"] = "test-only-guard-hierarchy-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, FactionMembership, FactionMemberUnit

client = TestClient(app)


def register(email: str, name: str) -> tuple[dict, int]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "GuardHierarchy!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload, int(payload["account_id"])


junior, junior_id = register("guard-rank12@test.invalid", "GuardRank12")
peer, peer_id = register("guard-rank12-peer@test.invalid", "GuardPeer")
senior, senior_id = register("guard-rank13@test.invalid", "GuardRank13")
chief, chief_id = register("guard-rank14@test.invalid", "GuardRank14")

with SessionLocal() as db:
    for account_id, rank in (
        (junior_id, 12),
        (peer_id, 12),
        (senior_id, 13),
        (chief_id, 14),
    ):
        db.add(FactionMembership(
            account_id=account_id,
            faction_id="republican_guard",
            rank=rank,
            on_duty=True,
        ))
        db.add(FactionMemberUnit(account_id=account_id, unit_id="operations"))
    db.commit()

junior_headers = {"Authorization": "Bearer " + junior["access_token"]}
chief_headers = {"Authorization": "Bearer " + chief["access_token"]}

# Rank 11 (stored rank 12) cannot dismiss an equal-ranked peer or a superior officer.
equal = client.post(
    f"/republican-guard/members/{peer_id}/dismiss",
    headers=junior_headers,
    params={"reason": "Hierarchy protection test"},
)
assert equal.status_code == 403, equal.text

higher = client.post(
    f"/republican-guard/members/{senior_id}/dismiss",
    headers=junior_headers,
    params={"reason": "Hierarchy protection test"},
)
assert higher.status_code == 403, higher.text

with SessionLocal() as db:
    assert db.get(FactionMembership, peer_id) is not None
    assert db.get(FactionMembership, senior_id) is not None

# Rank 13 (stored rank 14) may dismiss a lower-ranked member, preserving permanent exclusion.
valid = client.post(
    f"/republican-guard/members/{senior_id}/dismiss",
    headers=chief_headers,
    params={"reason": "Repeated serious duty violations"},
)
assert valid.status_code == 200, valid.text
assert valid.json()["permanent_exclusion"] is True

with SessionLocal() as db:
    assert db.get(FactionMembership, senior_id) is None

print("PASS: Republican Guard dismissal respects strict rank hierarchy and preserves permanent exclusion")
