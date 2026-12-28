"""V52 daily mission server-verification and anti-duplicate tests."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v52_daily.db")
os.environ["JWT_SECRET"] = "test-only-v52-daily-missions-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, JobRun, Account

client = TestClient(app)


def register(email, name):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_daily_mission_requires_server_completed_jobs_and_is_single_claim():
    headers = register("daily-v52@test.invalid", "DailyPlayer")
    status = client.get("/v52/daily-missions", headers=headers)
    assert status.status_code == 200
    assert status.json()["missions"][0]["progress"] == 0
    denied = client.post("/v52/daily-missions/two_civilian_jobs/claim", headers=headers)
    assert denied.status_code == 409

    with SessionLocal() as db:
        account = db.query(Account).filter_by(email="daily-v52@test.invalid").one()
        import time
        from datetime import datetime
        from zoneinfo import ZoneInfo
        now = int(time.time())
        day_start = int(datetime.now(ZoneInfo("Africa/Algiers")).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        assert now >= day_start
        db.add_all([
            JobRun(account_id=account.id, job_id="police_patrol", started_at=now-90,
                   completed_at=now, reward=0, status="completed"),
            JobRun(account_id=account.id, job_id="street_racer", started_at=now-90,
                   completed_at=now, reward=0, status="completed")
        ])
        db.commit()

    # Faction-like and dedicated race runs must not satisfy a civilian-work mission.
    excluded = client.get("/v52/daily-missions", headers=headers).json()["missions"][0]
    assert excluded["progress"] == 0 and not excluded["completed"]
    with SessionLocal() as db:
        account = db.query(Account).filter_by(email="daily-v52@test.invalid").one()
        db.add_all([
            JobRun(account_id=account.id, job_id="delivery_driver", started_at=now-90,
                   completed_at=now, reward=70, status="completed"),
            JobRun(account_id=account.id, job_id="taxi_driver", started_at=now-90,
                   completed_at=now, reward=80, status="completed")
        ])
        db.commit()

    ready = client.get("/v52/daily-missions", headers=headers).json()["missions"][0]
    assert ready["progress"] == 2 and ready["completed"] and not ready["claimed"]
    claimed = client.post("/v52/daily-missions/two_civilian_jobs/claim", headers=headers)
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["reward"] == {"cash": 250, "xp": 30}
    duplicate = client.post("/v52/daily-missions/two_civilian_jobs/claim", headers=headers)
    assert duplicate.status_code == 409
    final = client.get("/v52/daily-missions", headers=headers).json()["missions"][0]
    assert final["claimed"] is True


def test_daily_missions_require_authentication():
    assert client.get("/v52/daily-missions").status_code in (401, 403)


if __name__ == "__main__":
    test_daily_mission_requires_server_completed_jobs_and_is_single_claim()
    test_daily_missions_require_authentication()
    print("V52_DAILY_MISSION_TESTS_PASSED")
