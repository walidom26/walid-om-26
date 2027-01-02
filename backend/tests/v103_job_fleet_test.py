"""End-to-end contract for mission-only city buses and port cargo trucks.

Run from backend/: python tests/v103_job_fleet_test.py
"""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v103-job-fleet.db")
os.environ["JWT_SECRET"] = "test-only-v103-job-fleet-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import (
    app,
    SessionLocal,
    Profile,
    JobRun,
    OwnedVehicle,
    V22JobProgress,
    live_world,
)

client = TestClient(app)


def register(email: str, display: str):
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "StrongPass123!",
            "display_name": display,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    return str(payload["access_token"]), int(payload["account_id"])


def headers(token: str):
    return {"Authorization": "Bearer " + token}


def set_live_pose(account_id: int, x: float, z: float):
    room = f"main:v103-job-fleet-{account_id}"
    websocket = object()
    state = {"x": float(x), "y": 0.15, "z": float(z), "heading": 0.0}
    live_world.by_account[account_id] = (room, websocket)
    live_world.rooms.setdefault(room, {})[account_id] = {
        "ws": websocket,
        "state": state,
    }
    live_world.last_pose[account_id] = (
        float(x), 0.15, float(z), time.monotonic(), 1
    )


def start_shift(token: str, job_id: str):
    accepted = client.post(
        "/v22/jobs/accept", headers=headers(token), json={"job_id": job_id}
    )
    assert accepted.status_code == 200, accepted.text
    started = client.post("/v22/jobs/start", headers=headers(token))
    assert started.status_code == 200, started.text
    return int(started.json()["run_id"])


def assert_vehicle_returned(vehicle_id: int, run_id: int, status: str):
    with SessionLocal() as db:
        vehicle = db.get(OwnedVehicle, vehicle_id)
        assert vehicle is not None
        assert vehicle.stored is True
        assert vehicle.locked is True
        assert vehicle.lease_token is None
        assert int(vehicle.lease_until) == 0
        session = db.execute(
            text(
                "SELECT status FROM v103_job_fleet_sessions "
                "WHERE vehicle_id=:vehicle AND job_run_id=:run "
                "ORDER BY id DESC LIMIT 1"
            ),
            {"vehicle": vehicle_id, "run": run_id},
        ).first()
        assert session is not None and str(session.status) == status


token, account_id = register("v103-job-fleet@example.test", "V103FleetTester")
auth = headers(token)
with SessionLocal() as db:
    profile = db.get(Profile, account_id)
    assert profile is not None
    profile.level = 50
    profile.bank = 500000
    db.commit()

catalog = {row["id"]: row for row in client.get("/vehicles/catalog").json()}
for model_id in ("city_bus", "cargo_truck"):
    assert catalog[model_id]["available_to_players"] is False, catalog[model_id]
    assert catalog[model_id]["price"] == 0, catalog[model_id]
    purchase = client.post(
        "/vehicles/buy", headers=auth, json={"item_id": model_id}
    )
    assert purchase.status_code == 403, purchase.text

showroom_ids = {
    vehicle["id"]
    for showroom in client.get("/vehicles/showrooms").json()
    for vehicle in showroom.get("vehicles", [])
}
assert "city_bus" not in showroom_ids
assert "cargo_truck" not in showroom_ids

# Bus shift: no owned/civilian bus, depot presence, dispatch, lease and return.
bus_run = start_shift(token, "bus_driver")
set_live_pose(account_id, -500.0, -500.0)
wrong_depot = client.post("/rp/job-fleet/dispatch", headers=auth)
assert wrong_depot.status_code == 409, wrong_depot.text
set_live_pose(account_id, -82.0, -18.0)

# Job stages cannot be submitted on foot without the assigned government bus.
missing_bus_stage = client.post(
    "/v22/jobs/progress",
    headers=auth,
    json={
        "run_id": bus_run,
        "stage": "1",
        "idempotency_key": "v103-bus-stage-without-vehicle",
    },
)
assert missing_bus_stage.status_code == 403, missing_bus_stage.text

bus_dispatch = client.post("/rp/job-fleet/dispatch", headers=auth)
assert bus_dispatch.status_code == 200, bus_dispatch.text
bus_payload = bus_dispatch.json()
assert bus_payload["job_id"] == "bus_driver"
assert bus_payload["model_id"] == "city_bus"
bus_id = int(bus_payload["vehicle_id"])

# The temporary government vehicle never appears in the citizen's garage.
garage = client.get("/vehicles/mine", headers=auth)
assert garage.status_code == 200, garage.text
assert all(int(row["id"]) != bus_id for row in garage.json())

# No permanent V100 driving licence is granted or required for the assigned job fleet.
spawned_bus = client.post(f"/vehicles/{bus_id}/spawn", headers=auth)
assert spawned_bus.status_code == 200, spawned_bus.text
bus_lease = str(spawned_bus.json()["lease_token"])
assert len(bus_lease) >= 32
assert spawned_bus.json()["vehicle"]["model_id"] == "city_bus"
assert spawned_bus.json()["vehicle"]["stored"] is False
bus_position = spawned_bus.json()["vehicle"]["position"]

def save_vehicle_state(vehicle_id: int, lease: str, position: dict):
    response = client.post(
        f"/vehicles/{vehicle_id}/state",
        headers=auth,
        json={
            "lease_token": lease,
            "x": float(position["x"]),
            "y": float(position["y"]),
            "z": float(position["z"]),
            "heading": float(position.get("heading", 0.0)),
            "speed": 0.0,
        },
    )
    assert response.status_code == 200, response.text
    return response

# Old vehicle telemetry cannot be used to score a transport checkpoint.
with SessionLocal() as db:
    vehicle = db.get(OwnedVehicle, bus_id)
    vehicle.last_state_at = int(time.time()) - 12
    db.commit()
stale_bus_stage = client.post(
    "/v22/jobs/progress",
    headers=auth,
    json={
        "run_id": bus_run,
        "stage": "1",
        "idempotency_key": "v103-bus-stage-stale-vehicle",
    },
)
assert stale_bus_stage.status_code == 409, stale_bus_stage.text
save_vehicle_state(bus_id, bus_lease, bus_position)

# The server accepts the first bus route checkpoint only while the player is
# physically close to the assigned vehicle and the server waypoint.
set_live_pose(account_id, -82.0, -18.0)
bus_stage = client.post(
    "/v22/jobs/progress",
    headers=auth,
    json={
        "run_id": bus_run,
        "stage": "1",
        "idempotency_key": "v103-bus-stage-valid-0001",
    },
)
assert bus_stage.status_code == 200, bus_stage.text

# Abandonment cancels the temporary lease, locks the bus and returns it.
bus_abandoned = client.post(
    f"/v22/jobs/abandon/{bus_run}", headers=auth
)
assert bus_abandoned.status_code == 200, bus_abandoned.text
assert bus_id in bus_abandoned.json()["fleet_vehicles_returned"]
assert_vehicle_returned(bus_id, bus_run, "cancelled")
assert client.post(f"/vehicles/{bus_id}/spawn", headers=auth).status_code == 403
assert all(
    int(row["id"]) != bus_id
    for row in client.get("/vehicles/mine", headers=auth).json()
)

# Truck shift: only the port depot issues the cargo truck.
truck_run = start_shift(token, "trucker")
set_live_pose(account_id, -82.0, -18.0)
wrong_truck_depot = client.post("/rp/job-fleet/dispatch", headers=auth)
assert wrong_truck_depot.status_code == 409, wrong_truck_depot.text
set_live_pose(account_id, -4200.0, 0.0)
truck_dispatch = client.post("/rp/job-fleet/dispatch", headers=auth)
assert truck_dispatch.status_code == 200, truck_dispatch.text
truck_payload = truck_dispatch.json()
assert truck_payload["job_id"] == "trucker"
assert truck_payload["model_id"] == "cargo_truck"
truck_id = int(truck_payload["vehicle_id"])
spawned_truck = client.post(f"/vehicles/{truck_id}/spawn", headers=auth)
assert spawned_truck.status_code == 200, spawned_truck.text
truck_lease = str(spawned_truck.json()["lease_token"])
truck_position = spawned_truck.json()["vehicle"]["position"]
save_vehicle_state(truck_id, truck_lease, truck_position)

# Completion uses the same transactional return path as abandonment.
# Seed the two server-owned V22 progress records to isolate the settlement
# contract; checkpoint movement is exercised above for the bus shift.
with SessionLocal() as db:
    run = db.get(JobRun, truck_run)
    run.started_at = int(time.time()) - 60
    db.add(V22JobProgress(
        run_id=truck_run,
        stage="1",
        reference="V103-TRUCK-SETTLE-0001",
    ))
    db.add(V22JobProgress(
        run_id=truck_run,
        stage="2",
        reference="V103-TRUCK-SETTLE-0002",
    ))
    db.commit()
truck_completed = client.post(
    f"/v22/jobs/complete/{truck_run}", headers=auth
)
assert truck_completed.status_code == 200, truck_completed.text
assert truck_completed.json()["reward"] > 0
assert truck_id in truck_completed.json()["fleet_vehicles_returned"]
assert_vehicle_returned(truck_id, truck_run, "completed")
assert client.post(f"/vehicles/{truck_id}/spawn", headers=auth).status_code == 403

# Expired leases are reconciled on the next authenticated job-state restore.
# This covers players who leave the server without explicitly ending a shift.
expired_bus_run = start_shift(token, "bus_driver")
set_live_pose(account_id, -82.0, -18.0)
expired_bus_dispatch = client.post("/rp/job-fleet/dispatch", headers=auth)
assert expired_bus_dispatch.status_code == 200, expired_bus_dispatch.text
expired_bus_id = int(expired_bus_dispatch.json()["vehicle_id"])
expired_bus_spawn = client.post(
    f"/vehicles/{expired_bus_id}/spawn", headers=auth
)
assert expired_bus_spawn.status_code == 200, expired_bus_spawn.text
with SessionLocal() as db:
    db.execute(
        text(
            "UPDATE v103_job_fleet_sessions SET expires_at=:expired "
            "WHERE job_run_id=:run AND vehicle_id=:vehicle AND status='active'"
        ),
        {
            "expired": int(time.time()) - 1,
            "run": expired_bus_run,
            "vehicle": expired_bus_id,
        },
    )
    db.commit()
restored_job_state = client.get("/v22/jobs/me", headers=auth)
assert restored_job_state.status_code == 200, restored_job_state.text
assert expired_bus_id in restored_job_state.json()["fleet_vehicles_returned"]
assert_vehicle_returned(expired_bus_id, expired_bus_run, "expired")
assert client.post(
    f"/vehicles/{expired_bus_id}/spawn", headers=auth
).status_code == 403

print(
    "PASS V103 job fleet: civilian purchase/showroom/garage denied; "
    "correct depot and active shift required; fresh vehicle telemetry and "
    "near-vehicle route validation enforced; bus/truck leases returned on "
    "abandonment and completion"
)
_tmp.cleanup()
