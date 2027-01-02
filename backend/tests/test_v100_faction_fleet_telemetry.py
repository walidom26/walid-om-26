"""V100 regression tests for authoritative faction fleet telemetry."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v100.db")
os.environ["JWT_SECRET"] = "test-only-v100-fleet-telemetry-secret-000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, FactionMembership, FactionVehicleLease
from app.v100_faction_fleet_telemetry import register_v100_fleet_telemetry  # noqa: F401

client = TestClient(app)


def register(email):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": "Fleet Telemetry"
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


def test_faction_telemetry_uses_server_distance_for_fuel_and_odometer():
    account_id, headers = register("v100-driver@test.invalid")
    token = "v100-faction-lease-token-012345678901234567"
    create_lease(account_id, token)

    baseline = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 0, "y": 0.55, "z": 0, "heading": 0, "speed": 0
    })
    assert baseline.status_code == 200, baseline.text
    assert baseline.json()["baseline"] is True
    assert baseline.json()["fuel_percent"] == 100

    from app.v100_faction_fleet_telemetry import register_v100_fleet_telemetry
    # Backdate only the server-owned sample timestamp to model a real driving interval.
    from app.main import Base
    state_table = Base.metadata.tables["v100_faction_fleet_telemetry"]
    with SessionLocal() as db:
        row = db.execute(state_table.select()).mappings().first()
        db.execute(state_table.update().where(state_table.c.lease_id == row["lease_id"]).values(
            last_state_at=int(time.time()) - 3
        ))
        db.commit()

    moved = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 20, "y": 0.55, "z": 0, "heading": 0, "speed": 10
    })
    assert moved.status_code == 200, moved.text
    payload = moved.json()
    assert payload["baseline"] is False
    assert payload["odometer_m"] >= 19.9
    assert payload["fuel_percent"] < 100
    assert payload["distance_m"] >= 19.9

    state = client.get("/v100/fleet/state", headers=headers)
    assert state.status_code == 200
    assert state.json()["state"]["position"]["x"] == 20


def test_faction_telemetry_rejects_wrong_driver_and_impossible_motion():
    account_id, headers = register("v100-owner@test.invalid")
    other_id, other_headers = register("v100-other@test.invalid")
    token = "v100-faction-lease-token-112345678901234567"
    create_lease(account_id, token)

    wrong_driver = client.post("/v100/fleet/telemetry", headers=other_headers, json={
        "lease_token": token, "x": 0, "y": 0, "z": 0, "speed": 0
    })
    assert wrong_driver.status_code == 409

    baseline = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 0, "y": 0, "z": 0, "speed": 0
    })
    assert baseline.status_code == 200
    from app.main import Base
    table = Base.metadata.tables["v100_faction_fleet_telemetry"]
    with SessionLocal() as db:
        row = db.execute(table.select()).mappings().first()
        db.execute(table.update().where(table.c.lease_id == row["lease_id"]).values(
            last_state_at=int(time.time()) - 2
        ))
        db.commit()

    teleport = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 600, "y": 0, "z": 600, "speed": 10
    })
    assert teleport.status_code == 409


def test_faction_collision_updates_authoritative_health_and_requires_baseline():
    account_id, headers = register("v100-collision@test.invalid")
    token = "v100-faction-lease-token-212345678901234567"
    create_lease(account_id, token)
    collision = {"lease_token": token, "impact_speed": 20, "damage": 20}

    before_baseline = client.post("/v100/fleet/collision", headers=headers, json=collision)
    assert before_baseline.status_code == 409

    baseline = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 0, "y": 0, "z": 0, "speed": 0
    })
    assert baseline.status_code == 200
    damaged = client.post("/v100/fleet/collision", headers=headers, json=collision)
    assert damaged.status_code == 200, damaged.text
    assert damaged.json()["health"] == 800

    # A fresh lease for the same member/model must not restore a damaged vehicle to factory condition.
    with SessionLocal() as db:
        lease = db.scalar(select(FactionVehicleLease).where(FactionVehicleLease.lease_token == token))
        lease.active = False
        next_token = "v100-faction-lease-token-312345678901234567"
        db.add(FactionVehicleLease(
            account_id=account_id, faction_id="police", model_id="police_sedan",
            lease_token=next_token, active=True, expires_at=int(time.time()) + 1800
        ))
        db.commit()
    next_baseline = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": next_token, "x": 4, "y": 0, "z": 0, "speed": 0
    })
    assert next_baseline.status_code == 200, next_baseline.text
    assert next_baseline.json()["health"] == 800


def test_destroyed_faction_vehicle_cannot_resume_movement_before_repair():
    account_id, headers = register("v100-out-of-service@test.invalid")
    token = "v100-faction-lease-token-412345678901234567"
    create_lease(account_id, token)
    baseline = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 0, "y": 0, "z": 0, "speed": 0
    })
    assert baseline.status_code == 200, baseline.text

    from app.main import Base
    table = Base.metadata.tables["v100_faction_fleet_telemetry"]
    with SessionLocal() as db:
        lease = db.scalar(select(FactionVehicleLease).where(
            FactionVehicleLease.lease_token == token
        ))
        assert lease is not None
        db.execute(table.update().where(table.c.lease_id == lease.id).values(
            health=0, last_state_at=int(time.time()) - 3
        ))
        db.commit()

    blocked = client.post("/v100/fleet/telemetry", headers=headers, json={
        "lease_token": token, "x": 25, "y": 0, "z": 0, "speed": 12
    })
    assert blocked.status_code == 409
    assert "out of service" in blocked.json()["detail"]


def test_destroyed_vehicle_guard_runs_before_stale_session_baseline_reset():
    source = (Path(__file__).resolve().parents[1] / "app" / "v100_faction_fleet_telemetry.py").read_text(encoding="utf-8")
    handler_start = source.index('def v100_fleet_telemetry(')
    handler_end = source.index('\n    @app.get("/v100/fleet/state")', handler_start)
    handler = source[handler_start:handler_end]
    guard = handler.index('if row.health <= 0 and distance > 1.0:')
    stale_reset = handler.index('if elapsed > 90:')
    assert guard < stale_reset
    assert guard < handler.index('if elapsed <= 0:')
    assert 'Faction vehicle is out of service and must be repaired before driving' in handler
