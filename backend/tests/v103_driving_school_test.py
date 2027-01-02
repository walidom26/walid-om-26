"""End-to-end V103 practical driving-school integration regression."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v103-driving-school.db")
os.environ["JWT_SECRET"] = "test-only-v103-driving-school-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app, SessionLocal, Account, Profile, OwnedVehicle, PlayerLicense, live_world, _has_current_car_license
from app.v103_driving_school import DRIVING_ROUTE

client = TestClient(app)


def register(email: str, display_name: str) -> tuple[str, int]:
    response = client.post(
        "/auth/register",
        json={"email": email, "password": "StrongPass123!", "display_name": display_name},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload.get("account_id"), payload
    return str(payload["access_token"]), int(payload["account_id"])


def auth(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


token, account_id = register("v103-school@example.test", "V103School")
headers = auth(token)

with SessionLocal() as db:
    account = db.get(Account, account_id)
    assert account is not None
    server_id = str(account.server_id)
    profile = db.get(Profile, account_id)
    assert profile is not None
    profile.bank = 500000
    now = int(time.time())
    db.execute(text("""
        INSERT INTO v28_license_applications(
            account_id, server_id, license_type, status, applied_at, decided_at, expires_at
        ) VALUES(:account, :server, 'car', 'active', :now, :now, :expires)
    """), {
        "account": account_id,
        "server": server_id + "-other",
        "now": now,
        "expires": now + 365 * 86400,
    })
    db.commit()

room = f"{server_id}:v103-driving-school-{account_id}"
websocket = object()


def set_live_pose(x: float, z: float) -> None:
    state = {"x": float(x), "y": 0.15, "z": float(z), "heading": 0.0}
    live_world.by_account[account_id] = (room, websocket)
    live_world.rooms.setdefault(room, {})[account_id] = {
        "ws": websocket,
        "state": state,
    }
    live_world.last_pose[account_id] = (
        float(x), 0.15, float(z), time.monotonic(), 1
    )


# A valid licence on another server must not leak into this character's state
# or block the current server's driving-school application.
foreign_state = client.get("/rp/driving-school/state", headers=headers)
assert foreign_state.status_code == 200, foreign_state.text
assert foreign_state.json()["license"] is None, foreign_state.json()
identity_state = client.get("/rp/civic/identity", headers=headers)
assert identity_state.status_code == 200, identity_state.text
assert identity_state.json()["licenses"] == [], identity_state.json()

# Legacy approvals have no server id: keep them on main only, never reuse
# them as authority on another selected world.
with SessionLocal() as db:
    db.add(PlayerLicense(account_id=account_id, license_type="car", status="active"))
    db.commit()
    assert not _has_current_car_license(db, account_id, server_id + "-secondary", int(time.time()))
    if server_id == "main":
        assert _has_current_car_license(db, account_id, server_id, int(time.time()))
    else:
        assert not _has_current_car_license(db, account_id, server_id, int(time.time()))


# Enrolment is charged once and requires a real live-world position at the school.
set_live_pose(320.0, -1350.0)
enrol = client.post("/rp/driving-school/enroll", headers=headers)
assert enrol.status_code == 200, enrol.text
assert enrol.json()["fee"] == 500
application_id = int(enrol.json()["application_id"])
with SessionLocal() as db:
    assert db.get(Profile, account_id).bank == 499500

# Starting away from the campus is rejected; the actual campus entry is accepted.
set_live_pose(500.0, -1350.0)
far_start = client.post("/rp/driving-school/start", headers=headers)
assert far_start.status_code == 409, far_start.text
set_live_pose(320.0, -1350.0)
start = client.post("/rp/driving-school/start", headers=headers)
assert start.status_code == 200, start.text
session_id = int(start.json()["session_id"])
session_token = str(start.json()["session_token"])
training_vehicle_id = int(start.json()["training_vehicle_id"])
assert len(session_token) >= 32
assert len(DRIVING_ROUTE) == 4

# A training car is available only through the exact live school session.
spawn = client.post(f"/vehicles/{training_vehicle_id}/spawn", headers=headers)
assert spawn.status_code == 200, spawn.text
lease = str(spawn.json()["lease_token"])
assert len(lease) >= 32

# Reject forged session tokens, premature checkpoints and unsafe speed at the stop line.
bad_token = client.post(
    "/rp/driving-school/checkpoint",
    headers=headers,
    json={"session_id": session_id, "session_token": "x" * 40},
)
assert bad_token.status_code == 403, bad_token.text

first = DRIVING_ROUTE[0]
with SessionLocal() as db:
    vehicle = db.get(OwnedVehicle, training_vehicle_id)
    vehicle.world_x = float(first["x"])
    vehicle.world_z = float(first["z"])
    vehicle.last_reported_speed = 0.0
    vehicle.last_state_at = int(time.time())
    session = db.execute(
        text("SELECT updated_at FROM v103_driving_school_sessions WHERE id=:id"),
        {"id": session_id},
    ).first()
    assert session is not None
    db.execute(
        text("UPDATE v103_driving_school_sessions SET updated_at=:now WHERE id=:id"),
        {"now": int(time.time()), "id": session_id},
    )
    db.commit()

too_early = client.post(
    "/rp/driving-school/checkpoint",
    headers=headers,
    json={"session_id": session_id, "session_token": session_token},
)
assert too_early.status_code == 429, too_early.text

# A stored coordinate cannot be reused after the vehicle stops reporting state.
with SessionLocal() as db:
    vehicle = db.get(OwnedVehicle, training_vehicle_id)
    vehicle.last_state_at = int(time.time()) - 20
    db.execute(
        text("UPDATE v103_driving_school_sessions SET updated_at=:now WHERE id=:id"),
        {"now": int(time.time()) - int(first["min_seconds"]) - 2, "id": session_id},
    )
    db.commit()
stale_pose = client.post(
    "/rp/driving-school/checkpoint",
    headers=headers,
    json={"session_id": session_id, "session_token": session_token},
)
assert stale_pose.status_code == 409, stale_pose.text

# The checkpoint must be reached at or below its permitted stop-line speed.
with SessionLocal() as db:
    vehicle = db.get(OwnedVehicle, training_vehicle_id)
    vehicle.last_reported_speed = float(first["max_speed"]) + 2.0
    vehicle.last_state_at = int(time.time())
    db.execute(
        text("UPDATE v103_driving_school_sessions SET updated_at=:now WHERE id=:id"),
        {"now": int(time.time()) - int(first["min_seconds"]) - 2, "id": session_id},
    )
    db.commit()
too_fast = client.post(
    "/rp/driving-school/checkpoint",
    headers=headers,
    json={"session_id": session_id, "session_token": session_token},
)
assert too_fast.status_code == 409, too_fast.text

# Complete all four ordered checkpoints against server-saved vehicle positions.
for index, checkpoint in enumerate(DRIVING_ROUTE):
    with SessionLocal() as db:
        session_row = db.execute(
            text("SELECT stage,status FROM v103_driving_school_sessions WHERE id=:id"),
            {"id": session_id},
        ).first()
        assert session_row is not None
        assert int(session_row.stage) == index, session_row
        assert str(session_row.status) == "active", session_row
        vehicle = db.get(OwnedVehicle, training_vehicle_id)
        assert vehicle is not None
        vehicle.world_x = float(checkpoint["x"])
        vehicle.world_z = float(checkpoint["z"])
        vehicle.last_reported_speed = 0.0
        vehicle.last_state_at = int(time.time())
        db.execute(
            text("UPDATE v103_driving_school_sessions SET updated_at=:now WHERE id=:id"),
            {"now": int(time.time()) - int(checkpoint["min_seconds"]) - 2,
             "id": session_id},
        )
        db.commit()

    result = client.post(
        "/rp/driving-school/checkpoint",
        headers=headers,
        json={"session_id": session_id, "session_token": session_token},
    )
    assert result.status_code == 200, result.text
    if index < len(DRIVING_ROUTE) - 1:
        assert result.json()["completed"] is False
    else:
        assert result.json()["completed"] is True
        assert result.json()["status"] == "active"

# Passing grants one year, returns the training vehicle and removes its driving lease.
now = int(time.time())
with SessionLocal() as db:
    licence = db.execute(
        text("""SELECT status,expires_at FROM v28_license_applications
            WHERE id=:id AND account_id=:account AND server_id=:server"""),
        {"id": application_id, "account": account_id, "server": server_id},
    ).mappings().one()
    assert licence["status"] == "active", licence
    assert now + 364 * 86400 < int(licence["expires_at"]) < now + 366 * 86400
    completed = db.execute(
        text("SELECT status,stage FROM v103_driving_school_sessions WHERE id=:id"),
        {"id": session_id},
    ).first()
    assert completed.status == "completed" and int(completed.stage) == len(DRIVING_ROUTE)
    training_vehicle = db.get(OwnedVehicle, training_vehicle_id)
    assert training_vehicle.stored is True
    assert training_vehicle.lease_token is None
    assert training_vehicle.lease_until == 0

# A completed training asset cannot be reused as a private car.
reused_training_car = client.post(
    f"/vehicles/{training_vehicle_id}/spawn", headers=headers
)
assert reused_training_car.status_code == 403, reused_training_car.text

# The newly issued licence authorizes a separately purchased civilian car.
purchase = client.post(
    "/vehicles/buy", headers=headers, json={"item_id": "compact_sedan"}
)
assert purchase.status_code == 200, purchase.text
civilian_car_id = int(purchase.json()["vehicle_id"])
civilian_spawn = client.post(f"/vehicles/{civilian_car_id}/spawn", headers=headers)
assert civilian_spawn.status_code == 200, civilian_spawn.text

print("PASS V103: enrolment, campus presence, one-time fee, training lease, anti-replay token, time gate, stop-line speed, ordered route, one-year licence, training-car return and civilian-car authorization")
_tmp.cleanup()
