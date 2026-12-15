"""V51 unified activity board tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v51_activity_board.db")
os.environ["JWT_SECRET"] = "test-only-v51-activity-board-secret"

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def register(email: str, name: str):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_board_aggregates_existing_challenges_and_groups():
    headers = register("activity-board@test.invalid", "ActivityPlayer")

    group = client.post("/v26/social/groups", json={
        "name": "Downtown Crew", "activity_key": "city_social"
    }, headers=headers)
    assert group.status_code == 200, group.text

    response = client.get("/v51/activity-board", headers=headers)
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["version"] == "V51"
    assert len(payload["challenges"]) == 6
    assert payload["groups"][0]["title"] == "Downtown Crew"
    assert payload["groups"][0]["joined"] == 1
    assert payload["groups"][0]["source"] == "social_group"
    assert any("لا تُمنح مكافآت" in notice for notice in payload["notices"])


def test_board_requires_authentication():
    response = client.get("/v51/activity-board")
    assert response.status_code in (401, 403)


if __name__ == "__main__":
    test_board_aggregates_existing_challenges_and_groups()
    test_board_requires_authentication()
    print("V51_ACTIVITY_BOARD_TESTS_PASSED")
