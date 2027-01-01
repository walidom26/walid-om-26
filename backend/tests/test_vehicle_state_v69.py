"""V69 regression coverage for owned-vehicle state validation."""
import time

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.main import app, SessionLocal, Account, OwnedVehicle

client = TestClient(app)


def _register(email: str, name: str) -> tuple[dict, int]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "VehiclePass!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    account_id = int(payload["account_id"])
    now = int(time.time())
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v28_license_applications
            (account_id,server_id,license_type,status,exam_attempts,exam_score,
             applied_at,decided_at,expires_at)
            VALUES(:account,'main','car','active',0,5,:now,:now,:expires)"""),
            {"account": account_id, "now": now, "expires": now + 365 * 86400})
        db.commit()
    return payload, account_id


def _vehicle(account_id: int, *, token: str, model_id: str = "compact_sedan", last_state_at: int | None = None) -> int:
    now = int(time.time())
    with SessionLocal() as db:
        row = OwnedVehicle(
            owner_account_id=account_id,
            model_id=model_id,
            display_name="Wise Sedan",
            plate=f"V{account_id:05d}{token[:3].upper()}",
            stored=False,
            locked=False,
            lease_token=token,
            lease_until=now + 90,
            last_state_at=last_state_at if last_state_at is not None else now - 2,
            world_x=0.0,
            world_y=0.55,
            world_z=0.0,
            fuel=100.0,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.id


def test_vehicle_state_requires_lease_and_rejects_teleport():
    user, account_id = _register("vehicle-owner@test.invalid", "VehicleOwner")
    headers = {"Authorization": "Bearer " + user["access_token"]}
    lease = "a" * 48
    vehicle_id = _vehicle(account_id, token=lease)

    wrong_lease = client.post(
        f"/vehicles/{vehicle_id}/state",
        headers=headers,
        json={"lease_token": "b" * 48, "x": 1, "y": 0.55, "z": 0, "speed": 5},
    )
    assert wrong_lease.status_code == 409

    teleport = client.post(
        f"/vehicles/{vehicle_id}/state",
        headers=headers,
        json={"lease_token": lease, "x": 500, "y": 0.55, "z": 500, "speed": 5},
    )
    assert teleport.status_code == 409

    valid = client.post(
        f"/vehicles/{vehicle_id}/state",
        headers=headers,
        json={"lease_token": lease, "x": 20, "y": 0.55, "z": 0, "heading": 15, "speed": 10},
    )
    assert valid.status_code == 200, valid.text
    payload = valid.json()
    assert payload["position"]["x"] == 20
    assert payload["odometer"] > 19
    assert payload["fuel"] < 100

    with SessionLocal() as db:
        saved = db.get(OwnedVehicle, vehicle_id)
        assert saved is not None
        assert saved.world_x == 20
        assert saved.lease_until > int(time.time())


def test_vehicle_state_rejects_expired_lease_and_impossible_reported_speed():
    user, account_id = _register("vehicle-owner2@test.invalid", "VehicleOwner2")
    headers = {"Authorization": "Bearer " + user["access_token"]}
    expired_token = "c" * 48
    vehicle_id = _vehicle(account_id, token=expired_token, last_state_at=int(time.time()) - 2)
    with SessionLocal() as db:
        saved = db.get(OwnedVehicle, vehicle_id)
        saved.lease_until = int(time.time()) - 1
        db.commit()

    expired = client.post(
        f"/vehicles/{vehicle_id}/state",
        headers=headers,
        json={"lease_token": expired_token, "x": 1, "y": 0.55, "z": 0, "speed": 5},
    )
    assert expired.status_code == 409

    active_token = "d" * 48
    active_id = _vehicle(account_id, token=active_token, model_id="economy_hatch")
    speed = client.post(
        f"/vehicles/{active_id}/state",
        headers=headers,
        json={"lease_token": active_token, "x": 1, "y": 0.55, "z": 0, "speed": 100},
    )
    assert speed.status_code == 400


if __name__ == "__main__":
    test_vehicle_state_requires_lease_and_rejects_teleport()
    test_vehicle_state_rejects_expired_lease_and_impossible_reported_speed()
    print("V69_VEHICLE_STATE_TESTS_PASSED")


def test_vehicle_spawn_lease_is_exclusive_and_rotates_after_expiry():
    owner, account_id = _register("vehicle-lease-owner@test.invalid", "LeaseOwner")
    other, _ = _register("vehicle-lease-other@test.invalid", "LeaseOther")
    owner_headers = {"Authorization": "Bearer " + owner["access_token"]}
    other_headers = {"Authorization": "Bearer " + other["access_token"]}
    vehicle_id = _vehicle(account_id, token="e" * 48)

    # A vehicle with a live lease cannot be spawned a second time.
    active = client.post(f"/vehicles/{vehicle_id}/spawn", headers=owner_headers)
    assert active.status_code == 409, active.text

    # Another account cannot take over or update the owner's leased vehicle.
    takeover = client.post(f"/vehicles/{vehicle_id}/spawn", headers=other_headers)
    assert takeover.status_code == 404, takeover.text
    update = client.post(
        f"/vehicles/{vehicle_id}/state",
        headers=other_headers,
        json={"lease_token": "e" * 48, "x": 1, "y": 0.55, "z": 0, "speed": 1},
    )
    assert update.status_code == 404, update.text

    # Once the old lease expires, a fresh spawn rotates the token.
    with SessionLocal() as db:
        saved = db.get(OwnedVehicle, vehicle_id)
        saved.lease_until = int(time.time()) - 1
        db.commit()
    respawn = client.post(f"/vehicles/{vehicle_id}/spawn", headers=owner_headers)
    assert respawn.status_code == 200, respawn.text
    new_token = respawn.json()["lease_token"]
    assert new_token and new_token != "e" * 48
    stale = client.post(
        f"/vehicles/{vehicle_id}/state",
        headers=owner_headers,
        json={"lease_token": "e" * 48, "x": 1, "y": 0.55, "z": 0, "speed": 1},
    )
    assert stale.status_code == 409, stale.text
