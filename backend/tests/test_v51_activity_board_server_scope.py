"""V51 activity board never mixes server-owned events, groups or challenges."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v51_server_scope.db")
os.environ["JWT_SECRET"] = "test-only-v51-server-scope-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, Account, SessionLocal

client = TestClient(app)


def register(email, name, server="main"):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    with SessionLocal() as db:
        account = db.get(Account, account_id)
        account.server_id = server
        account.role = "owner"
        db.commit()
    return account_id, {"Authorization": "Bearer " + response.json()["access_token"]}


def test_activity_board_is_scoped_to_current_server():
    local_id, local = register("v51-local@test.invalid", "Local Admin")
    remote_id, remote = register("v51-remote@test.invalid", "Remote Admin", "elite")
    now = int(time.time())

    local_event = client.post("/v26/events", headers=local, json={
        "event_type": "city", "title": "Local Server Festival",
        "location_key": "central_plaza", "starts_at": now + 600,
        "ends_at": now + 3600, "reward": 0,
    })
    remote_event = client.post("/v26/events", headers=remote, json={
        "event_type": "city", "title": "Remote Server Festival",
        "location_key": "central_plaza", "starts_at": now + 600,
        "ends_at": now + 3600, "reward": 0,
    })
    assert local_event.status_code == 200 and remote_event.status_code == 200

    local_group = client.post("/v26/social/groups", headers=local, json={
        "name": "Local City Club", "activity_key": "social",
    })
    remote_group = client.post("/v26/social/groups", headers=remote, json={
        "name": "Remote City Club", "activity_key": "social",
    })
    assert local_group.status_code == 200 and remote_group.status_code == 200

    # Distinct per-server challenge counters are also reflected in the board.
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v50_challenge_server_state
            (server_id,event_id,registered_count,active,updated_at)
            VALUES('main','city_sprint',2,1,:t)
            ON CONFLICT(server_id,event_id) DO UPDATE SET registered_count=2"""), {"t": now})
        db.execute(text("""INSERT INTO v50_challenge_server_state
            (server_id,event_id,registered_count,active,updated_at)
            VALUES('elite','city_sprint',5,1,:t)
            ON CONFLICT(server_id,event_id) DO UPDATE SET registered_count=5"""), {"t": now})
        db.commit()

    local_board = client.get("/v51/activity-board", headers=local)
    remote_board = client.get("/v51/activity-board", headers=remote)
    assert local_board.status_code == 200 and remote_board.status_code == 200
    local_data, remote_data = local_board.json(), remote_board.json()
    assert [x["id"] for x in local_data["events"]] == [local_event.json()["event_id"]]
    assert [x["id"] for x in remote_data["events"]] == [remote_event.json()["event_id"]]
    assert [x["id"] for x in local_data["groups"]] == [local_group.json()["group_id"]]
    assert [x["id"] for x in remote_data["groups"]] == [remote_group.json()["group_id"]]
    local_challenge = next(x for x in local_data["challenges"] if x["id"] == "city_sprint")
    remote_challenge = next(x for x in remote_data["challenges"] if x["id"] == "city_sprint")
    assert local_challenge["registered_count"] == 2
    assert remote_challenge["registered_count"] == 5
