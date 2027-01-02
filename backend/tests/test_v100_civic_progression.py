"""V100 civic identity, practical licences and balanced progression tests."""
import os
import tempfile
import time
import uuid
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v100_civic.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-v100-civic-secret-000000000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import (
    app, SessionLocal, Account, Profile, PlayerState, OwnedVehicle, FactionMembership,
    WalletTransaction, hash_password, make_token, live_world, _v100_civic,
)

client = TestClient(app)
CivicIdentityCard = _v100_civic["CivicIdentityCard"]
CivicLicense = _v100_civic["CivicLicense"]
TrainingSession = _v100_civic["TrainingSession"]
TrainingVehicle = _v100_civic["TrainingVehicle"]
ActivityEvent = _v100_civic["ActivityEvent"]
DRIVING_STEPS = _v100_civic["driving_steps"]


def player(label: str, level: int = 5, position: tuple[float, float, float] = (0.0, 0.15, 8.0)):
    email = f"{label}-{uuid.uuid4().hex[:10]}@v100.test"
    with SessionLocal() as db:
        account = Account(email=email, password_hash=hash_password("V100-Test!123"))
        db.add(account)
        db.flush()
        profile = Profile(account_id=account.id, display_name=label[:24], level=level, xp=0)
        db.add(profile)
        db.add(PlayerState(account_id=account.id, x=position[0], y=position[1], z=position[2], heading=0.0))
        db.commit()
        account_id = int(account.id)
    return account_id, {"Authorization": "Bearer " + make_token(account_id)}


def issue_identity(account_id: int, headers: dict, signature: str):
    return client.post("/v100/civic/identity/issue", headers=headers, json={"signature": signature})


class TrainingSocket:
    async def send_text(self, message: str):
        return None


def set_live_pose(account_id: int, x: float, z: float, server_id: str = "main"):
    room = f"{server_id}:v100-training-{account_id}"
    websocket = TrainingSocket()
    now = time.monotonic()
    state = {"x": float(x), "y": 0.15, "z": float(z), "heading": 0.0}
    entry = {
        "ws": websocket, "state": state, "last_pose_at": 0.0,
        "last_input_at": now, "last_seq": 1, "visible_players": set(),
    }
    live_world.rooms.setdefault(room, {})[account_id] = entry
    live_world.by_account[account_id] = (room, websocket)
    live_world.last_pose[account_id] = (state["x"], state["y"], state["z"], now, 1)
    return room, websocket


def clear_live_pose(account_id: int):
    binding = live_world.by_account.pop(account_id, None)
    if binding:
        room, websocket = binding
        live_world.rooms.get(room, {}).pop(account_id, None)
        if not live_world.rooms.get(room):
            live_world.rooms.pop(room, None)
    live_world.last_pose.pop(account_id, None)


def test_identity_card_is_level_five_permanent_and_one_time():
    low_id, low_headers = player("TooEarly", level=4)
    blocked = issue_identity(low_id, low_headers, "TooEarly")
    assert blocked.status_code == 403

    account_id, headers = player("Citizen", level=5)
    wrong_name = issue_identity(account_id, headers, "Other Name")
    assert wrong_name.status_code == 422

    issued = issue_identity(account_id, headers, "Citizen")
    assert issued.status_code == 200, issued.text
    assert issued.json()["identity_card"]["permanent"] is True

    duplicate = issue_identity(account_id, headers, "Citizen")
    assert duplicate.status_code == 409

    dashboard = client.get("/v100/civic/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["identity_card"]["number"] == issued.json()["identity_card"]["number"]


def test_driving_school_issues_permanent_licence_only_after_six_server_checkpoints():
    # Deliberately stale saved position: the lesson car must use the current live pose.
    account_id, headers = player("Driver", level=5, position=(1800.0, 0.15, 1800.0))
    issued = issue_identity(account_id, headers, "Driver")
    assert issued.status_code == 200, issued.text
    set_live_pose(account_id, -675.0, -820.0)

    started = client.post("/v100/training/driving/start", headers=headers, json={})
    assert started.status_code == 200, started.text
    payload = started.json()
    session_id = int(payload["session_id"])
    vehicle_id = int(payload["vehicle"]["id"])
    assert len(payload["steps"]) == 6
    lesson_position = payload["vehicle"]["position"]
    assert abs(float(lesson_position["x"]) - (-672.0)) < 0.1, lesson_position
    assert abs(float(lesson_position["z"]) - (-820.0)) < 0.1, lesson_position
    assert abs(float(lesson_position["y"]) - 0.55) < 0.1, lesson_position

    for index, checkpoint in enumerate(DRIVING_STEPS):
        with SessionLocal() as db:
            vehicle = db.get(OwnedVehicle, vehicle_id)
            assert vehicle is not None
            vehicle.world_x = float(checkpoint["x"])
            vehicle.world_z = float(checkpoint["z"])
            vehicle.last_reported_speed = 1.0
            session = db.get(TrainingSession, session_id)
            assert session is not None
            session.last_action_at = 0
            db.commit()
        result = client.post("/v100/training/driving/checkpoint", headers=headers, json={
            "session_id": session_id,
            "checkpoint": index,
        })
        assert result.status_code == 200, result.text
        if index < 5:
            assert result.json()["completed"] is False
        else:
            assert result.json()["completed"] is True
            assert result.json()["license"] == "driving"

    dashboard = client.get("/v100/civic/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert any(item["type"] == "driving" and item["permanent"] for item in dashboard.json()["licenses"])
    with SessionLocal() as db:
        assert db.get(OwnedVehicle, vehicle_id) is None
        assert db.get(TrainingVehicle, vehicle_id) is None
    clear_live_pose(account_id)


def test_weapon_range_uses_server_target_layout_and_awards_permanent_permit_at_eight_hits():
    account_id, headers = player("WeaponExam", level=8, position=(1825.0, 0.15, -820.0))
    identity = issue_identity(account_id, headers, "WeaponExam")
    assert identity.status_code == 200, identity.text
    set_live_pose(account_id, 1825.0, -820.0)

    started = client.post("/v100/training/weapon/start", headers=headers, json={})
    assert started.status_code == 200, started.text
    session_id = int(started.json()["session_id"])
    target = int(started.json()["target"])
    lane = int(started.json()["target_lane"])
    assert 0 <= lane <= 2

    final_result = {}
    for index in range(10):
        with SessionLocal() as db:
            session = db.get(TrainingSession, session_id)
            assert session is not None
            session.last_action_at = 0
            db.commit()
        # Eight correct choices and two deliberate misses prove the exact threshold.
        aim_lane = lane if index < 8 else (lane + 1) % 3
        result = client.post("/v100/training/weapon/target", headers=headers, json={
            "session_id": session_id, "target": target, "aim_lane": aim_lane,
        })
        assert result.status_code == 200, result.text
        final_result = result.json()
        if index < 9:
            assert final_result["finished"] is False
            target = int(final_result["target"])
            lane = int(final_result["target_lane"])
    assert final_result["finished"] is True
    assert final_result["passed"] is True
    assert final_result["hits"] == 8
    assert final_result["license"] == "weapon"

    dashboard = client.get("/v100/civic/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert any(item["type"] == "weapon" and item["permanent"] for item in dashboard.json()["licenses"])
    clear_live_pose(account_id)


def test_training_requires_a_current_live_pose_at_the_selected_servers_real_facility():
    account_id, headers = player("TrainingPresence", level=5, position=(-675.0, 0.15, -820.0))
    issued = issue_identity(account_id, headers, "TrainingPresence")
    assert issued.status_code == 200, issued.text

    # A saved respawn position near the school is not proof of current presence.
    offline = client.post("/v100/training/driving/start", headers=headers, json={})
    assert offline.status_code == 409, offline.text

    # A connected character on the wrong street must not start the lesson.
    set_live_pose(account_id, -500.0, -500.0)
    remote = client.post("/v100/training/driving/start", headers=headers, json={})
    assert remote.status_code == 409, remote.text

    # Only the currently connected, server-owned pose at the school entrance passes.
    set_live_pose(account_id, -675.0, -820.0)
    started = client.post("/v100/training/driving/start", headers=headers, json={})
    assert started.status_code == 200, started.text
    cancelled = client.post(
        "/v100/training/driving/cancel",
        headers=headers, json={"session_id": int(started.json()["session_id"])},
    )
    assert cancelled.status_code == 200, cancelled.text
    clear_live_pose(account_id)


def test_daily_missions_are_server_claimed_once_and_pay_xp_cash():
    account_id, headers = player("MissionRunner", level=1)
    now = int(time.time())
    with SessionLocal() as db:
        for index in range(3):
            db.add(ActivityEvent(
                account_id=account_id, event_key="job_completed",
                source_key=f"test-job:{index}", amount=1, created_at=now,
            ))
        db.commit()

    board = client.get("/v100/missions", headers=headers)
    assert board.status_code == 200
    daily = board.json()["daily"]["missions"]
    three_jobs = next(item for item in daily if item["id"] == "daily_job_3")
    assert three_jobs["completed"] is True

    claim = client.post("/v100/missions/daily/daily_job_3/claim", headers=headers, json={})
    assert claim.status_code == 200, claim.text
    assert claim.json()["reward"]["xp"] == 70
    assert claim.json()["reward"]["cash"] == 420

    duplicate = client.post("/v100/missions/daily/daily_job_3/claim", headers=headers, json={})
    assert duplicate.status_code == 409

    with SessionLocal() as db:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        assert profile is not None
        assert profile.xp >= 70
        assert profile.cash >= 420


def test_mission_level_up_pays_unique_cash_gift_and_tracks_new_level():
    account_id, headers = player("LevelUpCitizen", level=1)
    with SessionLocal() as db:
        profile = db.get(Profile, account_id)
        assert profile is not None
        profile.xp = 950
        now = int(time.time())
        for index in range(3):
            db.add(ActivityEvent(account_id=account_id, event_key="job_completed",
                source_key=f"levelup-job:{index}", amount=1, created_at=now))
        db.commit()

    claim = client.post("/v100/missions/daily/daily_job_3/claim", headers=headers, json={})
    assert claim.status_code == 200, claim.text
    body = claim.json()
    assert body["level"] == 2
    assert len(body["level_ups"]) == 1
    assert body["level_ups"][0]["level"] == 2
    assert body["level_ups"][0]["cash_reward"] > 0
    assert body["level_ups"][0]["gift"]

    dashboard = client.get("/v100/civic/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert any(item["level"] == 2 for item in dashboard.json()["level_rewards"])


def test_motorcycle_can_be_spawned_and_driven_without_a_driving_licence():
    account_id, headers = player("UnlicensedMoto", level=7)
    with SessionLocal() as db:
        motorcycle = OwnedVehicle(
            owner_account_id=account_id, model_id="sport_motorcycle", display_name="Test Motorcycle",
            plate=f"UM{account_id}", color="#20252b", health=1000, fuel=100.0,
            odometer=0.0, stored=True, locked=True,
        )
        db.add(motorcycle)
        db.commit()
        vehicle_id = int(motorcycle.id)
        assert db.scalar(select(CivicLicense.id).where(
            CivicLicense.account_id == account_id, CivicLicense.license_type == "driving"
        )) is None

    spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers, json={})
    assert spawned.status_code == 200, spawned.text
    lease = spawned.json()["lease_token"]
    position = spawned.json()["vehicle"]["position"]
    moved = client.post(f"/vehicles/{vehicle_id}/state", headers=headers, json={
        "lease_token": lease, "x": position["x"] + 1.0, "y": position["y"],
        "z": position["z"], "heading": 0.0, "speed": 0.0,
    })
    assert moved.status_code == 200, moved.text
    assert moved.json()["odometer"] >= 1.0


def test_personal_car_requires_a_driving_licence():
    account_id, headers = player("UnlicensedCar", level=7)
    with SessionLocal() as db:
        car = OwnedVehicle(
            owner_account_id=account_id, model_id="compact_sedan", display_name="Test Sedan",
            plate=f"UC{account_id}", color="#20252b", health=1000, fuel=100.0,
            odometer=0.0, stored=True, locked=True,
        )
        db.add(car)
        db.commit()
        vehicle_id = int(car.id)
        assert db.scalar(select(CivicLicense.id).where(
            CivicLicense.account_id == account_id, CivicLicense.license_type == "driving"
        )) is None

    denied = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers, json={})
    assert denied.status_code == 403, denied.text

    with SessionLocal() as db:
        db.add(CivicLicense(
            account_id=account_id, license_type="driving",
            issued_at=int(time.time()), training_session_id=0,
        ))
        db.commit()
    allowed = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers, json={})
    assert allowed.status_code == 200, allowed.text


def test_faction_armory_refuses_weapon_collection_without_weapon_permit():
    account_id, headers = player("NoWeaponPermit", level=10)
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=2, on_duty=True))
        db.commit()
    inventory = client.get("/factions/armory", headers=headers)
    assert inventory.status_code == 403, inventory.text
    collect = client.post("/factions/armory/collect-all", headers=headers, json={})
    assert collect.status_code == 403, collect.text


def test_legacy_v27_faction_vehicle_checkout_is_denied_without_driving_permit():
    account_id, headers = player("NoFactionDrivingPermit", level=10)
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=5, on_duty=True))
        db.commit()
    denied = client.post("/v27/factions/vehicles/checkout", headers=headers, json={"model_id":"police_sedan"})
    assert denied.status_code == 403, denied.text


def test_legacy_gang_creation_and_all_combat_loadout_actions_require_civic_permits():
    account_id, headers = player("NoCivicPermits", level=8)

    create = client.post("/v24/gangs", headers=headers, json={
        "name": f"Blocked Gang {account_id}", "tag": f"BG{account_id:06d}"[:8],
    })
    assert create.status_code == 403, create.text

    loadout = client.put("/v24/combat/loadout", headers=headers, json={
        "weapon_id": "sidearm", "ammo": 12, "reserve_ammo": 48,
    })
    assert loadout.status_code == 403, loadout.text
    aim = client.post("/v24/combat/aim", headers=headers, json={
        "target_id": account_id + 1, "action": "aim",
    })
    assert aim.status_code == 403, aim.text
    fire = client.post("/v24/combat/fire", headers=headers, json={
        "target_id": account_id + 1, "amount": 10, "weapon_id": "sidearm",
    })
    assert fire.status_code == 403, fire.text
    reload = client.post("/v24/combat/reload", headers=headers)
    assert reload.status_code == 403, reload.text


def test_document_requirements_match_each_faction_category():
    account_id, headers = player("EmtPaperwork", level=10)
    issue_identity(account_id, headers, "EmtPaperwork")
    with SessionLocal() as db:
        db.add(CivicLicense(account_id=account_id, license_type="driving", issued_at=int(time.time()), training_session_id=0))
        db.commit()
    dashboard = client.get("/v100/civic/dashboard", headers=headers)
    assert dashboard.status_code == 200
    eligibility = dashboard.json()["eligibility"]
    assert eligibility["ems"]["eligible"] is True
    assert eligibility["police"]["eligible"] is False
    assert eligibility["army"]["eligible"] is False
    assert eligibility["republican_guard"]["eligible"] is False
    assert eligibility["gang"]["eligible"] is False


print("V100 civic progression test cases registered.")
