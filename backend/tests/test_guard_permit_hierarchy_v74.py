"""V74 integration checks for Republican Guard vehicle-permit command authority."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "guard_permit_hierarchy.db")
os.environ["JWT_SECRET"] = "test-only-guard-permit-hierarchy-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, FactionMembership, FactionVehiclePermit

client = TestClient(app)


def register(email: str, name: str) -> tuple[dict, int]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "GuardPermit!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload, int(payload["account_id"])


junior, junior_id = register("permit-rank12@test.invalid", "PermitRank12")
peer, peer_id = register("permit-peer12@test.invalid", "PermitPeer12")
senior, senior_id = register("permit-rank13@test.invalid", "PermitRank13")
chief, chief_id = register("permit-rank14@test.invalid", "PermitRank14")
off_duty, off_duty_id = register("permit-off-duty14@test.invalid", "PermitOffDuty14")

with SessionLocal() as db:
    for account_id, rank, on_duty in (
        (junior_id, 12, True),
        (peer_id, 12, True),
        (senior_id, 13, True),
        (chief_id, 14, True),
        (off_duty_id, 14, False),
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


def grant(actor: dict, target_id: int):
    return client.post(
        "/republican-guard/vehicle-permits",
        headers=headers(actor),
        json={"account_id": target_id, "vehicle_class": "tank", "duration_hours": 24},
    )


# Rank 11 (stored rank 12) cannot grant a permit to themselves, a peer, or a superior.
assert grant(junior, junior_id).status_code == 403
assert grant(junior, peer_id).status_code == 403
assert grant(junior, senior_id).status_code == 403

# Command members must be on duty for sensitive permit approvals.
assert grant(off_duty, junior_id).status_code == 403

with SessionLocal() as db:
    assert db.scalar(select(FactionVehiclePermit.id)) is None

# A higher-ranked, on-duty commander may authorize a qualified junior.
approved = grant(chief, junior_id)
assert approved.status_code == 200, approved.text
assert approved.json()["vehicle_class"] == "tank"

with SessionLocal() as db:
    permits = db.scalars(select(FactionVehiclePermit).where(
        FactionVehiclePermit.account_id == junior_id,
        FactionVehiclePermit.active == True,
    )).all()
    assert len(permits) == 1
    assert permits[0].granted_by == chief_id

print("PASS: Guard vehicle permits require an on-duty higher-ranked commander and cannot be self-issued")
