"""V57 live inspection/return contracts backed only by V100 server telemetry."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v57-live.db")
os.environ["JWT_SECRET"] = "test-only-v57-live-fleet-secret-000000"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Base, FactionMembership, FactionVehicleLease

client = TestClient(app)


def register(email):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": "Live Fleet"
    })
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def create_lease(account_id, token):
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=4, on_duty=True))
        db.add(FactionVehicleLease(
            account_id=account_id, faction_id="police", model_id="police_sedan",
            lease_token=token, active=True, expires_at=int(time.time()) + 1800
        ))
        db.commit()


def baseline(headers, token):
    return client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 0, "y": 0.55, "z": 0, "heading": 0, "speed": 0
    })


def test_live_inspection_requires_server_baseline_and_snapshots_fuel_health():
    account_id, headers = register("v57-live-inspection@test.invalid")
    token = "v57-live-inspection-lease-token-0123456789"
    create_lease(account_id, token)

    missing = client.post("/v57/fleet/inspection-live", headers=headers, json={"lease_token": token})
    assert missing.status_code == 409
    assert baseline(headers, token).status_code == 200

    state_table = Base.metadata.tables["v100_faction_fleet_telemetry"]
    with SessionLocal() as db:
        row = db.execute(state_table.select().where(state_table.c.account_id == account_id)).mappings().one()
        db.execute(state_table.update().where(state_table.c.lease_id == row["lease_id"]).values(
            fuel_percent=63.4, health=620, odometer_m=1234.5
        ))
        db.commit()

    inspected = client.post("/v57/fleet/inspection-live", headers=headers, json={"lease_token": token})
    assert inspected.status_code == 200, inspected.text
    payload = inspected.json()
    assert payload["fuel_percent"] == 63
    assert payload["health"] == 620
    assert payload["condition"] == "minor_damage"
    assert payload["odometer_m"] == 1234.5
    assert len(payload["damage_note"]) >= 8

    replay = client.post("/v57/fleet/inspection-live", headers=headers, json={"lease_token": token})
    assert replay.status_code == 200 and replay.json()["replayed"] is True


def test_live_return_is_atomic_idempotent_and_visible_in_history():
    account_id, headers = register("v57-live-return@test.invalid")
    token = "v57-live-return-lease-token-012345678901234567"
    create_lease(account_id, token)
    assert baseline(headers, token).status_code == 200

    state_table = Base.metadata.tables["v100_faction_fleet_telemetry"]
    with SessionLocal() as db:
        row = db.execute(state_table.select().where(state_table.c.account_id == account_id)).mappings().one()
        db.execute(state_table.update().where(state_table.c.lease_id == row["lease_id"]).values(
            fuel_percent=41.8, health=200, odometer_m=9876.5
        ))
        db.commit()

    returned = client.post("/v57/fleet/return-live", headers=headers, json={"lease_token": token})
    assert returned.status_code == 200, returned.text
    payload = returned.json()
    assert payload["fuel_percent"] == 42
    assert payload["condition"] == "major_damage"
    assert payload["health"] == 200
    assert payload["odometer_m"] == 9876.5

    replay = client.post("/v57/fleet/return-live", headers=headers, json={"lease_token": token})
    assert replay.status_code == 200 and replay.json()["replayed"] is True

    history = client.get("/v57/fleet/history", headers=headers)
    assert history.status_code == 200
    assert history.json()["returns"][0]["fuel_percent"] == 42
    assert history.json()["returns"][0]["condition"] == "major_damage"

    with SessionLocal() as db:
        lease = db.query(FactionVehicleLease).filter_by(lease_token=token).one()
        assert lease.active is False


def test_live_return_rejects_another_account_and_never_trusts_client_fuel():
    owner_id, owner_headers = register("v57-live-owner@test.invalid")
    other_id, other_headers = register("v57-live-other@test.invalid")
    token = "v57-live-owner-lease-token-012345678901234567"
    create_lease(owner_id, token)
    assert baseline(owner_headers, token).status_code == 200

    wrong_owner = client.post("/v57/fleet/return-live", headers=other_headers, json={"lease_token": token})
    assert wrong_owner.status_code == 404

    with SessionLocal() as db:
        lease = db.query(FactionVehicleLease).filter_by(lease_token=token).one()
        state_table = Base.metadata.tables["v100_faction_fleet_telemetry"]
        db.execute(state_table.update().where(state_table.c.lease_id == lease.id).values(fuel_percent=12.2))
        db.commit()

    returned = client.post("/v57/fleet/return-live", headers=owner_headers, json={"lease_token": token})
    assert returned.status_code == 200
    assert returned.json()["fuel_percent"] == 12
