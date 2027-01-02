"""End-to-end V97 academy API tests with deterministic live-world state."""
from __future__ import annotations

import os
import tempfile
import time as real_time
from pathlib import Path

_test_db = tempfile.TemporaryDirectory(prefix="wise-v97-training-api-")
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_db.name) / "training.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-v97-training-api-secret-0000000000"

from fastapi.testclient import TestClient
from sqlalchemy import text

import app.v97_training as v97_module
from app.main import Account, OwnedVehicle, SessionLocal, app, live_world

client = TestClient(app)


class FakeClock:
    def __init__(self) -> None:
        self.wall = int(real_time.time())
        self.mono = real_time.monotonic()

    def time(self) -> float:
        return float(self.wall)

    def monotonic(self) -> float:
        return float(self.mono)

    def advance(self, seconds: int) -> None:
        self.wall += int(seconds)
        self.mono += float(seconds)


def _register(email: str, name: str) -> tuple[str, int]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "V97Training!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["access_token"], int(payload["account_id"])


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


def _set_pose(account_id: int, clock: FakeClock, position: tuple[float, float, float]) -> None:
    live_world.by_account[account_id] = ("main:academy-test", object())
    live_world.last_pose[account_id] = (
        float(position[0]), float(position[1]), float(position[2]), clock.monotonic(), 1
    )


def _create_vehicle(
    account_id: int,
    clock: FakeClock,
    model_id: str,
    x: float,
    y: float,
    z: float,
) -> int:
    with SessionLocal() as db:
        row = OwnedVehicle(
            owner_account_id=account_id,
            model_id=model_id,
            display_name=f"V97 test {model_id}",
            plate=f"W97{account_id:08d}{model_id[:2].upper()}",
            stored=False,
            locked=False,
            lease_token=f"v97-test-lease-{account_id}-{model_id}",
            lease_until=clock.wall + 3600,
            last_state_at=clock.wall,
            world_x=x,
            world_y=y,
            world_z=z,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return int(row.id)


def _move_vehicle(vehicle_id: int, clock: FakeClock, position: tuple[float, float, float]) -> None:
    with SessionLocal() as db:
        row = db.get(OwnedVehicle, vehicle_id)
        assert row is not None
        row.world_x, row.world_y, row.world_z = position
        row.last_state_at = clock.wall
        # A connected training vehicle renews its short driving lease with each
        # accepted server state packet; keep the test lease alive like gameplay.
        row.lease_until = clock.wall + 90
        db.commit()


def _restore_live_state(account_id: int, previous_room, previous_pose) -> None:
    if previous_room is None:
        live_world.by_account.pop(account_id, None)
    else:
        live_world.by_account[account_id] = previous_room
    if previous_pose is None:
        live_world.last_pose.pop(account_id, None)
    else:
        live_world.last_pose[account_id] = previous_pose


def test_driving_course_requires_a_civilian_car_and_issues_server_scoped_license(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(v97_module, "time", clock)
    token, account_id = _register("v97-driving-api@test.invalid", "V97DrivingApi")
    previous_room = live_world.by_account.get(account_id)
    previous_pose = live_world.last_pose.get(account_id)
    headers = _headers(token)

    try:
        _set_pose(account_id, clock, v97_module.DRIVING_SCHOOL)
        motorcycle_id = _create_vehicle(
            account_id, clock, "scooter_motorcycle", *v97_module.DRIVING_SCHOOL
        )
        rejected = client.post(
            "/v97/training/start", headers=headers, json={"course_id": "driving"}
        )
        assert rejected.status_code == 403, rejected.text
        assert "سيارة مدنية" in rejected.json()["detail"]

        with SessionLocal() as db:
            motorcycle = db.get(OwnedVehicle, motorcycle_id)
            assert motorcycle is not None
            motorcycle.stored = True
            motorcycle.lease_token = None
            motorcycle.lease_until = 0
            motorcycle.last_state_at = 0
            db.commit()

        vehicle_id = _create_vehicle(
            account_id, clock, "economy_hatch", *v97_module.DRIVING_SCHOOL
        )
        with SessionLocal() as db:
            learner_vehicle = db.get(OwnedVehicle, vehicle_id)
            assert learner_vehicle is not None
            learner_vehicle.stored = True
            learner_vehicle.locked = True
            learner_vehicle.lease_token = None
            learner_vehicle.lease_until = 0
            learner_vehicle.last_state_at = 0
            db.commit()

        # Without a car license, the player can dispatch their owned car only
        # from the school parking area as a learner vehicle.
        learner_spawn = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers)
        assert learner_spawn.status_code == 200, learner_spawn.text
        learner_lease = learner_spawn.json()["lease_token"]
        learner_position = learner_spawn.json()["vehicle"]["position"]
        blocked_drive = client.post(
            f"/vehicles/{vehicle_id}/state",
            headers=headers,
            json={
                "lease_token": learner_lease,
                "x": float(learner_position["x"]) + 1.0,
                "y": float(learner_position["y"]),
                "z": float(learner_position["z"]),
                "heading": 0,
                "speed": 1,
            },
        )
        assert blocked_drive.status_code == 403, blocked_drive.text

        started = client.post(
            "/v97/training/start", headers=headers, json={"course_id": "driving"}
        )
        assert started.status_code == 200, started.text
        learner_move = client.post(
            f"/vehicles/{vehicle_id}/state",
            headers=headers,
            json={
                "lease_token": learner_lease,
                "x": float(learner_position["x"]) + 1.0,
                "y": float(learner_position["y"]),
                "z": float(learner_position["z"]),
                "heading": 0,
                "speed": 1,
            },
        )
        assert learner_move.status_code == 200, learner_move.text
        session_id = int(started.json()["session_id"])
        assert started.json()["vehicle_id"] == vehicle_id

        # An active driving session survives an attempt to switch to the range.
        _set_pose(account_id, clock, v97_module.FIRING_LINE)
        switched = client.post(
            "/v97/training/start", headers=headers, json={"course_id": "weapon"}
        )
        assert switched.status_code == 409, switched.text
        with SessionLocal() as db:
            status = db.execute(
                text("SELECT status FROM v97_training_sessions WHERE id=:id"),
                {"id": session_id},
            ).scalar_one()
        assert status == "active"

        previous_checkpoint = v97_module.DRIVING_SCHOOL
        for index, point in enumerate(v97_module.DRIVING_CHECKPOINTS):
            distance = sum((float(point[i]) - float(previous_checkpoint[i])) ** 2 for i in range(3)) ** 0.5
            clock.advance(max(8, int(distance / 24.0)) + 2)
            _move_vehicle(vehicle_id, clock, point)
            _set_pose(account_id, clock, point)
            completed = client.post(
                "/v97/training/checkpoint",
                headers=headers,
                json={"session_id": session_id, "checkpoint_index": index},
            )
            assert completed.status_code == 200, completed.text
            assert completed.json()["step_index"] == index + 1
            assert completed.json()["completed"] is (index == 4)
            previous_checkpoint = point

        current = client.get("/v97/training/me", headers=headers)
        assert current.status_code == 200, current.text
        assert current.json()["driving_license"]["status"] == "active"
        wallet = client.get("/v29/documents/me", headers=headers)
        assert wallet.status_code == 200, wallet.text
        assert any(
            row["type"] == "car" and row["status"] == "active"
            for row in wallet.json()["documents"]["driving_license"]
        )
    finally:
        _restore_live_state(account_id, previous_room, previous_pose)


def test_weapon_range_requires_distinct_hits_and_preserves_active_session(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(v97_module, "time", clock)
    token, account_id = _register("v97-range-api@test.invalid", "V97RangeApi")
    previous_room = live_world.by_account.get(account_id)
    previous_pose = live_world.last_pose.get(account_id)
    headers = _headers(token)

    try:
        _set_pose(account_id, clock, v97_module.FIRING_LINE)
        started = client.post(
            "/v97/training/start", headers=headers, json={"course_id": "weapon"}
        )
        assert started.status_code == 200, started.text
        session_id = int(started.json()["session_id"])

        # Switching to driving cannot cancel the active range session.
        _create_vehicle(account_id, clock, "economy_hatch", *v97_module.DRIVING_SCHOOL)
        _set_pose(account_id, clock, v97_module.DRIVING_SCHOOL)
        switched = client.post(
            "/v97/training/start", headers=headers, json={"course_id": "driving"}
        )
        assert switched.status_code == 409, switched.text
        with SessionLocal() as db:
            status = db.execute(
                text("SELECT status FROM v97_training_sessions WHERE id=:id"),
                {"id": session_id},
            ).scalar_one()
        assert status == "active"

        _set_pose(account_id, clock, v97_module.FIRING_LINE)
        clock.advance(8)
        first = client.post(
            "/v97/training/target-hit",
            headers=headers,
            json={"session_id": session_id, "target_index": 0},
        )
        assert first.status_code == 200, first.text
        assert first.json()["hits"] == 1

        clock.advance(2)
        duplicate = client.post(
            "/v97/training/target-hit",
            headers=headers,
            json={"session_id": session_id, "target_index": 0},
        )
        assert duplicate.status_code == 409, duplicate.text

        for target_index in range(1, 5):
            clock.advance(2)
            _set_pose(account_id, clock, v97_module.FIRING_LINE)
            result = client.post(
                "/v97/training/target-hit",
                headers=headers,
                json={"session_id": session_id, "target_index": target_index},
            )
            assert result.status_code == 200, result.text
            assert result.json()["hits"] == target_index + 1
            assert result.json()["completed"] is (target_index == 4)

        current = client.get("/v97/training/me", headers=headers)
        assert current.status_code == 200, current.text
        assert current.json()["weapon_permit"]["status"] == "active"
        wallet = client.get("/v29/documents/me", headers=headers)
        assert wallet.status_code == 200, wallet.text
        assert wallet.json()["documents"]["weapon_permit"]["status"] == "active"
    finally:
        _restore_live_state(account_id, previous_room, previous_pose)
