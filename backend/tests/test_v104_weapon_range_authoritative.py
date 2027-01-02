"""V104: live-position-bound, server-scored civilian weapon-range integration."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v104-weapon-range.db")
os.environ["JWT_SECRET"] = "test-only-v104-weapon-range-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app, SessionLocal, Account, Profile, PlayerLicense, live_world
from app import v104_weapon_range as range_module

client = TestClient(app)


class FakeClock:
    def __init__(self):
        self.wall = 1_900_000_000
        self.mono = 500.0

    def time(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds


def register():
    response = client.post("/auth/register", json={
        "email": "v104-range@example.test",
        "password": "StrongPass123!",
        "display_name": "V104Range",
    })
    assert response.status_code == 200, response.text
    return str(response.json()["access_token"]), int(response.json()["account_id"])


def main():
    clock = FakeClock()
    original_time = range_module.time
    range_module.time = clock
    token, account_id = register()
    headers = {"Authorization": "Bearer " + token}
    with SessionLocal() as db:
        account = db.get(Account, account_id)
        server_id = str(account.server_id)
        profile = db.get(Profile, account_id)
        profile.bank = 2000
        foreign_session = db.execute(text("""
            INSERT INTO v104_weapon_range_sessions(
                account_id,server_id,session_token,target_order,stage,score,hits,misses,
                status,started_at,last_shot_at,expires_at
            ) VALUES(:account,:server,'foreign-token','[1,2,3,1,2,3,1,2]',8,80,8,0,
                     'passed',:now,:now,:expires) RETURNING id
        """), {"account": account_id, "server": server_id + "-other",
                "now": clock.time(), "expires": clock.time() + 600}).first()
        db.execute(text("""
            INSERT INTO v104_weapon_permits(account_id,server_id,session_id,status,issued_at,expires_at)
            VALUES(:account,:server,:session,'active',:now,:expires)
        """), {"account": account_id, "server": server_id + "-other",
                "session": int(foreign_session[0]), "now": clock.time(),
                "expires": clock.time() + 365 * 86400})
        db.commit()
        # Legacy account-wide approval and another server's enrollment must not
        # authorize this server's training course.
        db.add(PlayerLicense(account_id=account_id, license_type="weapon", status="approved"))
        db.execute(text("""
            INSERT INTO v104_weapon_range_enrollments(
                account_id,server_id,status,enrolled_at,updated_at
            ) VALUES(:account,:server,'enrolled',:now,:now)
        """), {"account": account_id, "server": server_id + "-other", "now": clock.time()})
        db.commit()

    room = f"{server_id}:v104-range-{account_id}"
    websocket = object()

    def set_pose():
        state = {"x": 920.0, "y": 0.15, "z": -1370.0, "heading": 0.0}
        live_world.by_account[account_id] = (room, websocket)
        live_world.rooms.setdefault(room, {})[account_id] = {"ws": websocket, "state": state}
        live_world.last_pose[account_id] = (920.0, 0.15, -1370.0, clock.monotonic(), 1)

    try:
        set_pose()
        state = client.get("/rp/weapon-range/state", headers=headers)
        assert state.status_code == 200, state.text
        assert state.json()["permit"]["active"] is False, state.json()
        assert state.json()["enrollment"]["enrolled"] is False, state.json()
        wallet = client.get("/v29/documents/me", headers=headers)
        assert wallet.status_code == 200, wallet.text
        assert wallet.json()["documents"]["weapon_permit"]["active"] is False, wallet.json()
        assert all(item["type"] != "weapon" for item in wallet.json()["documents"]["driving_license"]), wallet.json()
        legacy_only_start = client.post("/rp/weapon-range/start", headers=headers)
        assert legacy_only_start.status_code == 409, legacy_only_start.text

        away_room = f"{server_id}:away-{account_id}"
        live_world.by_account[account_id] = (away_room, websocket)
        live_world.rooms.setdefault(away_room, {})[account_id] = {
            "ws": websocket, "state": {"x": 100.0, "y": 0.15, "z": 100.0}
        }
        live_world.last_pose[account_id] = (100.0, 0.15, 100.0, clock.monotonic(), 1)
        denied = client.post("/rp/weapon-range/enroll", headers=headers)
        assert denied.status_code == 409, denied.text

        set_pose()
        enrolled = client.post("/rp/weapon-range/enroll", headers=headers)
        assert enrolled.status_code == 200 and enrolled.json()["fee"] == 500, enrolled.text
        repeated_enroll = client.post("/rp/weapon-range/enroll", headers=headers)
        assert repeated_enroll.status_code == 200 and repeated_enroll.json()["fee"] == 0, repeated_enroll.text
        assert repeated_enroll.json()["already_enrolled"] is True, repeated_enroll.json()
        with SessionLocal() as db:
            assert db.get(Profile, account_id).bank == 1500
            enrollment_rows = db.execute(text("""
                SELECT server_id,status FROM v104_weapon_range_enrollments
                WHERE account_id=:account
            """), {"account": account_id}).mappings().all()
            assert len(enrollment_rows) == 2, enrollment_rows
            assert {row["server_id"] for row in enrollment_rows} == {server_id, server_id + "-other"}

        started = client.post("/rp/weapon-range/start", headers=headers)
        assert started.status_code == 200, started.text
        payload = started.json()
        session_id = int(payload["session_id"])
        session_token = str(payload["session_token"])
        assert len(session_token) >= 32

        forged = client.post("/rp/weapon-range/shot", headers=headers, json={
            "session_id": session_id, "session_token": "x" * 40,
            "shot_index": 0, "ray_origin": [920.0, 1.6, -1370.0],
            "ray_direction": [0.0, 0.0, -1.0],
        })
        assert forged.status_code == 403, forged.text

        wrong_order = client.post("/rp/weapon-range/shot", headers=headers, json={
            "session_id": session_id, "session_token": session_token,
            "shot_index": 1, "ray_origin": [920.0, 1.6, -1370.0],
            "ray_direction": [0.0, 0.0, -1.0],
        })
        assert wrong_order.status_code == 409, wrong_order.text

        clock.advance(1)
        invalid_origin = client.post("/rp/weapon-range/shot", headers=headers, json={
            "session_id": session_id, "session_token": session_token,
            "shot_index": 0, "ray_origin": [900.0, 1.6, -1370.0],
            "ray_direction": [0.0, 0.0, -1.0],
        })
        assert invalid_origin.status_code == 403, invalid_origin.text

        clock.advance(1)
        miss = client.post("/rp/weapon-range/shot", headers=headers, json={
            "session_id": session_id, "session_token": session_token,
            "shot_index": 0, "ray_origin": [920.0, 1.6, -1370.0],
            "ray_direction": [0.0, 0.0, 1.0],
        })
        assert miss.status_code == 200 and miss.json()["last_zone"] == "miss", miss.text
        assert miss.json()["hits"] == 0 and miss.json()["misses"] == 1, miss.json()

        result = miss
        for shot_index in range(1, 8):
            clock.advance(3)
            set_pose()
            status = client.get("/rp/weapon-range/state", headers=headers)
            assert status.status_code == 200, status.text
            expected_target = int(status.json()["session"]["next_target_index"])
            target_x = {1: 908.0, 2: 920.0, 3: 932.0}[expected_target]
            origin = (920.0, 1.6, -1370.0)
            target = (target_x, 2.65, -1450.0)
            direction = [target[i] - origin[i] for i in range(3)]
            length = sum(value * value for value in direction) ** 0.5
            direction = [value / length for value in direction]
            result = client.post("/rp/weapon-range/shot", headers=headers, json={
                "session_id": session_id, "session_token": session_token,
                "shot_index": shot_index, "ray_origin": list(origin),
                "ray_direction": direction,
            })
            assert result.status_code == 200, result.text
            assert result.json()["last_zone"] == "center", result.json()

        assert result.json()["completed"] is True
        assert result.json()["passed"] is True, result.json()
        assert result.json()["hits"] == 7 and result.json()["score"] == 70, result.json()
        with SessionLocal() as db:
            completed_enrollment = db.execute(text("""
                SELECT status FROM v104_weapon_range_enrollments
                WHERE account_id=:account AND server_id=:server
            """), {"account": account_id, "server": server_id}).scalar_one()
            assert completed_enrollment == "completed"
        status = client.get("/rp/weapon-range/state", headers=headers)
        assert status.status_code == 200 and status.json()["permit"]["active"] is True, status.text
        assert int(status.json()["permit"]["expires_at"]) == clock.time() + 365 * 86400
        wallet_after_pass = client.get("/v29/documents/me", headers=headers)
        assert wallet_after_pass.status_code == 200, wallet_after_pass.text
        assert wallet_after_pass.json()["documents"]["weapon_permit"]["active"] is True, wallet_after_pass.json()
        assert all(item["type"] != "weapon" for item in wallet_after_pass.json()["documents"]["driving_license"]), wallet_after_pass.json()
        duplicate_enrol = client.post("/rp/weapon-range/enroll", headers=headers)
        assert duplicate_enrol.status_code == 409, duplicate_enrol.text
    finally:
        range_module.time = original_time
        live_world.by_account.pop(account_id, None)
        live_world.rooms.get(room, {}).pop(account_id, None)
        live_world.last_pose.pop(account_id, None)


def test_v104_weapon_range_uses_server_scored_rays():
    main()


if __name__ == "__main__":
    main()
