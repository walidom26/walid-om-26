"""V73 integration checks for authoritative Republican Guard wanted jurisdiction."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "guard_wanted_jurisdiction.db")
os.environ["JWT_SECRET"] = "test-only-guard-wanted-jurisdiction-secret-000000000000"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, FactionMembership, Profile, Account, account_from_token, _require_law_enforcement

client = TestClient(app)


def register(email: str, name: str) -> tuple[dict, int]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "GuardWanted!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload, int(payload["account_id"])


guard, guard_id = register("wanted-guard@test.invalid", "WantedGuard")
police, police_id = register("wanted-police@test.invalid", "WantedPolice")
civilian, civilian_id = register("wanted-civilian@test.invalid", "WantedCivilian")

with SessionLocal() as db:
    db.add(FactionMembership(
        account_id=guard_id, faction_id="republican_guard", rank=5, on_duty=True
    ))
    # Deliberately leave the profile's legacy faction value as Civilian.
    db.add(FactionMembership(
        account_id=police_id, faction_id="police", rank=2, on_duty=True
    ))
    db.commit()
    guard_member = db.get(FactionMembership, guard_id)
    assert guard_member is not None
    assert guard_member.faction_id == "republican_guard"
    assert int(guard_member.rank) >= 5 and guard_member.on_duty is True

headers = {"Authorization": "Bearer " + guard["access_token"]}
assert account_from_token(guard["access_token"]) == guard_id
with SessionLocal() as db:
    guard_account = db.get(Account, guard_id)
    assert guard_account is not None and guard_account.id == guard_id
    actual_member = db.get(FactionMembership, guard_account.id)
    assert actual_member is not None
    assert _require_law_enforcement(guard_account, db).faction_id == "republican_guard"

# Membership is authoritative even when the legacy profile faction is stale.
with SessionLocal() as db:
    guard_member = db.get(FactionMembership, guard_id)
    assert guard_member is not None and guard_member.faction_id == "republican_guard"
    assert int(guard_member.rank) >= 5 and guard_member.on_duty is True
protected = client.post("/police/wanted", headers=headers, json={
    "target_account_id": police_id,
    "level": 1,
    "reason": "Jurisdiction regression test",
})
assert protected.status_code == 403, protected.text
assert protected.json()["detail"] == "Guard jurisdiction requires a serious offense for faction personnel", protected.text
with SessionLocal() as db:
    guard_account = db.get(Account, guard_id)
    assert _require_law_enforcement(guard_account, db).faction_id == "republican_guard"

# A civilian can still receive an ordinary low-level wanted status.
civilian_result = client.post("/police/wanted", headers=headers, json={
    "target_account_id": civilian_id,
    "level": 1,
    "reason": "Civilian jurisdiction regression test",
})
assert civilian_result.status_code == 200, civilian_result.text
assert civilian_result.json()["wanted_level"] == 1

with SessionLocal() as db:
    police_profile = db.query(Profile).filter(Profile.account_id == police_id).one()
    civilian_profile = db.query(Profile).filter(Profile.account_id == civilian_id).one()
    assert police_profile.wanted == 0
    assert civilian_profile.wanted == 1

print("PASS: Guard wanted jurisdiction uses faction membership, not stale legacy profile faction")
