"""V103 transport fleet end-to-end lease and return regression."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v103-job-fleet.db")
os.environ["JWT_SECRET"] = "test-only-v103-job-fleet-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Profile, OwnedVehicle, live_world

client = TestClient(app)


def register():
    response = client.post(
        "/auth/register",
        json={
            "email": "v103-job-fleet@example.test",
            "password": "StrongPass123!",
            "display_name": "V103FleetTester",
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload.get("account_id"), payload
    return str(payload["access_token"]), int(payload["account_id"])


def set_live_pose(account_id: int, server_id: str, x: float, z: float, *, age: float = 0.0):
    room = f"{server_id}:v103-job-fleet-{account_id}"
    websocket = object()
    state = {"x": float(x), "y": 0.15, "z": float(z), "heading": 0.0}
    live_world.by_account[account_id] = (room, websocket)
    live_world.rooms.setdefault(room, {})[account_id] = {
        "ws": websocket,
        "state": state,
    }
    live_world.last_pose[account_id] = (
        float(x), 0.15, float(z), time.monotonic() - age, 1
    )


token, account_id = register()
headers = {"Authorization": "Bearer " + token}

with SessionLocal() as db:
    account = db.get(__import__("app.main", fromlist=["Account"]).Account, account_id)
    assert account is not None
    server_id = str(account.server_id)
    profile = db.get(Profile, account_id)
    assert profile is not None
    profile.level = 50
    db.commit()

catalog = {item["id"]: item for item in client.get("/vehicles/catalog").json()}
for model_id in ("city_bus", "cargo_truck"):
    assert catalog[model_id]["available_to_players"] is False, catalog[model_id]
    blocked_purchase = client.post("/vehicles/buy", headers=headers, json={"item_id": model_id})
    assert blocked_purchase.status_code == 403, blocked_purchase.text

showrooms = client.get("/vehicles/showrooms").json()
showroom_ids = {
    vehicle["id"]
    for showroom in showrooms
    for vehicle in showroom.get("vehicles", [])
}
assert "city_bus" not in showroom_ids
assert "cargo_truck" not in showroom_ids

# Bus and truck are separate government assets, dispatched only for their own
# accepted shift and only from the correct physical depot.
for job_id, model_id, depot, wrong_depot in (
    ("bus_driver", "city_bus", (-82.0, -18.0), (-4200.0, 0.0)),
    ("trucker", "cargo_truck", (-4200.0, 0.0), (-82.0, -18.0)),
):
    accepted = client.post("/v22/jobs/accept", headers=headers, json={"job_id": job_id})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["job_id"] == job_id

    started = client.post("/v22/jobs/start", headers=headers)
    assert started.status_code == 200, started.text
    run_id = int(started.json()["run_id"])
    assert started.json()["job_id"] == job_id

    # No dispatch is allowed from the other transport depot.
    set_live_pose(account_id, server_id, wrong_depot[0], wrong_depot[1])
    wrong_depot_dispatch = client.post("/rp/job-fleet/dispatch", headers=headers)
    assert wrong_depot_dispatch.status_code == 409, wrong_depot_dispatch.text

    set_live_pose(account_id, server_id, depot[0], depot[1])
    dispatched = client.post("/rp/job-fleet/dispatch", headers=headers)
    assert dispatched.status_code == 200, dispatched.text
    dispatch_payload = dispatched.json()
    assert dispatch_payload["model_id"] == model_id, dispatch_payload
    vehicle_id = int(dispatch_payload["vehicle_id"])

    # Government fleet is hidden from the citizen's personal garage.
    personal_garage = client.get("/vehicles/mine", headers=headers)
    assert personal_garage.status_code == 200, personal_garage.text
    assert all(int(vehicle["id"]) != vehicle_id for vehicle in personal_garage.json())

    # A stale world pose cannot be used to spawn a government vehicle.
    set_live_pose(account_id, server_id, depot[0], depot[1], age=9.0)
    stale_spawn = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers)
    assert stale_spawn.status_code == 409, stale_spawn.text

    # A fresh server pose at the exact depot permits the current shift to take
    # custody of the vehicle; the server chooses its spawn position.
    set_live_pose(account_id, server_id, depot[0], depot[1])
    spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers)
    assert spawned.status_code == 200, spawned.text
    lease_token = str(spawned.json()["lease_token"])
    assert len(lease_token) >= 32
    assert spawned.json()["vehicle"]["model_id"] == model_id
    assert spawned.json()["vehicle"]["stored"] is False

    # The second shift cannot replace the first active shift's fleet custody.
    other_job = "trucker" if job_id == "bus_driver" else "bus_driver"
    blocked_switch = client.post("/v22/jobs/accept", headers=headers, json={"job_id": other_job})
    assert blocked_switch.status_code == 409, blocked_switch.text

    # Abandoning a shift returns the vehicle, revokes its lease and closes the
    # session. A later spawn attempt must not revive the cancelled government key.
    abandoned = client.post(f"/v22/jobs/abandon/{run_id}", headers=headers)
    assert abandoned.status_code == 200, abandoned.text
    assert vehicle_id in abandoned.json()["fleet_vehicles_returned"], abandoned.json()

    with SessionLocal() as db:
        vehicle = db.get(OwnedVehicle, vehicle_id)
        assert vehicle is not None
        assert vehicle.stored is True
        assert vehicle.locked is True
        assert vehicle.lease_token is None
        assert vehicle.lease_until == 0
        fleet_session = db.execute(
            __import__("sqlalchemy").text(
                "SELECT status FROM v103_job_fleet_sessions WHERE vehicle_id=:vehicle ORDER BY id DESC LIMIT 1"
            ),
            {"vehicle": vehicle_id},
        ).first()
        assert fleet_session is not None and str(fleet_session.status) == "cancelled"

    denied_after_abandon = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers)
    assert denied_after_abandon.status_code == 403, denied_after_abandon.text

print("PASS V103 fleet: job binding, depot presence, no civilian purchase/showroom/garage, fresh pose, server lease and automatic return on abandonment")
_tmp.cleanup()
