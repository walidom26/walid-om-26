"""Lease-bound WebSocket vehicle movement and learner-session enforcement."""
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import (
    Account,
    OwnedVehicle,
    PlayerState,
    SessionLocal,
    app,
    live_world,
)

client = TestClient(app)


def _register(prefix: str):
    response = client.post("/auth/register", json={
        "email": f"{prefix}@example.test",
        "password": "WiseVehiclePose!2027",
        "display_name": prefix[:24],
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return int(payload["account_id"]), {
        "Authorization": "Bearer " + payload["access_token"]
    }


def test_unlicensed_learner_car_requires_active_v97_session_for_websocket_movement():
    prefix = "vehicle-pose-" + uuid4().hex[:12]
    account_id, headers = _register(prefix)
    school_x, school_y, school_z = -820.0, 0.15, 620.0

    with SessionLocal() as db:
        account = db.get(Account, account_id)
        assert account is not None
        state = db.get(PlayerState, account_id)
        if state is None:
            state = PlayerState(
                account_id=account_id,
                x=school_x,
                y=school_y,
                z=school_z,
                heading=0.0,
            )
            db.add(state)
        else:
            state.x, state.y, state.z, state.heading = school_x, school_y, school_z, 0.0
        vehicle = OwnedVehicle(
            owner_account_id=account_id,
            model_id="economy_hatch",
            display_name="Learner Test Car",
            plate="WLP" + uuid4().hex[:8].upper(),
            stored=True,
            locked=True,
            fuel=100.0,
            world_x=school_x,
            world_y=0.55,
            world_z=school_z,
        )
        db.add(vehicle)
        db.commit()
        db.refresh(vehicle)
        vehicle_id = int(vehicle.id)

    with client.websocket_connect("/ws/world/main", headers=headers) as ws:
        welcome = ws.receive_json()
        assert welcome["type"] == "welcome", welcome
        assert welcome["server_id"] == "main"

        spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers)
        assert spawned.status_code == 200, spawned.text
        lease = spawned.json()["lease_token"]
        spawn_position = spawned.json()["vehicle"]["position"]
        packet = {
            "type": "vehicle_pose",
            "seq": 1,
            "vehicle_id": vehicle_id,
            "lease_token": lease,
            "x": float(spawn_position["x"]),
            "y": float(spawn_position["y"]),
            "z": float(spawn_position["z"]),
            "heading": 0.0,
            "speed": 0.0,
        }

        # Possessing a car and being near the school is enough to dispatch it,
        # but not enough to move it before the server creates the learner session.
        ws.send_json(packet)
        rejected = ws.receive_json()
        assert rejected["type"] == "pose_rejected", rejected
        assert "رخصة سياقة السيارة مطلوبة" in rejected["reason"], rejected

        started = client.post(
            "/v97/training/start",
            headers=headers,
            json={"course_id": "driving"},
        )
        assert started.status_code == 200, started.text
        assert int(started.json()["vehicle_id"]) == vehicle_id

        # The exact same vehicle lease becomes movable only after its V97 session exists.
        packet["seq"] = 2
        ws.send_json(packet)
        accepted = ws.receive_json()
        assert accepted["type"] == "player_position", accepted
        assert accepted["vehicle_id"] == vehicle_id
        assert accepted["in_vehicle"] is True
        assert accepted["vehicle_model_id"] == "economy_hatch"
        assert accepted["vehicle_color"]

        # A client cannot switch back to ordinary on-foot pose packets to bypass
        # the vehicle lease and vehicle-specific speed envelope.
        ws.send_json({
            "type": "pose",
            "seq": 3,
            "x": float(spawn_position["x"]) + 1.0,
            "y": float(spawn_position["y"]),
            "z": float(spawn_position["z"]),
            "heading": 0.0,
        })
        pose_rejected = ws.receive_json()
        assert pose_rejected["type"] == "pose_rejected", pose_rejected
        assert pose_rejected["reason"] == "vehicle_pose_required"


def test_unlicensed_motorcycle_uses_the_authorized_vehicle_pose_channel():
    prefix = "motorcycle-pose-" + uuid4().hex[:12]
    account_id, headers = _register(prefix)
    start_x, start_y, start_z = 80.0, 0.15, 80.0

    with SessionLocal() as db:
        account = db.get(Account, account_id)
        assert account is not None
        state = db.get(PlayerState, account_id)
        if state is None:
            state = PlayerState(
                account_id=account_id,
                x=start_x,
                y=start_y,
                z=start_z,
                heading=0.0,
            )
            db.add(state)
        else:
            state.x, state.y, state.z, state.heading = start_x, start_y, start_z, 0.0
        bike = OwnedVehicle(
            owner_account_id=account_id,
            model_id="scooter_motorcycle",
            display_name="Unlicensed Test Motorcycle",
            plate="WMB" + uuid4().hex[:8].upper(),
            stored=True,
            locked=True,
            fuel=100.0,
            world_x=start_x,
            world_y=0.55,
            world_z=start_z,
        )
        db.add(bike)
        db.commit()
        db.refresh(bike)
        bike_id = int(bike.id)

    with client.websocket_connect("/ws/world/main", headers=headers) as ws:
        assert ws.receive_json()["type"] == "welcome"
        spawned = client.post(f"/vehicles/{bike_id}/spawn", headers=headers)
        assert spawned.status_code == 200, spawned.text
        position = spawned.json()["vehicle"]["position"]
        ws.send_json({
            "type": "vehicle_pose",
            "seq": 1,
            "vehicle_id": bike_id,
            "lease_token": spawned.json()["lease_token"],
            "x": float(position["x"]),
            "y": float(position["y"]),
            "z": float(position["z"]),
            "heading": 0.0,
            "speed": 0.0,
        })
        accepted = ws.receive_json()
        assert accepted["type"] == "player_position", accepted
        assert accepted["vehicle_id"] == bike_id
        assert accepted["in_vehicle"] is True
