"""End-to-end checks for persistent world services reaching live players."""
from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import Account, app, SessionLocal


def _register(client: TestClient, prefix: str, role: str = "player"):
    response = client.post("/auth/register", json={
        "email": f"{prefix}@example.test",
        "password": "WiseCity-WorldEvent-2026!",
        "display_name": prefix[:24],
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    with SessionLocal() as db:
        account = db.get(Account, payload["account_id"])
        assert account is not None
        account.role = role
        db.commit()
    return int(payload["account_id"]), {"Authorization": f"Bearer {payload['access_token']}"}


def test_admin_world_changes_reach_all_live_players_and_match_saved_state():
    client = TestClient(app)
    prefix = "world-live-" + uuid4().hex[:10]
    _, admin_headers = _register(client, prefix + "-admin", "owner")
    _, player_a_headers = _register(client, prefix + "-a")
    _, player_b_headers = _register(client, prefix + "-b")

    with client.websocket_connect("/ws/world/main", headers=player_a_headers) as player_a:
        assert player_a.receive_json()["type"] == "welcome"
        with client.websocket_connect("/ws/world/main", headers=player_b_headers) as player_b:
            assert player_b.receive_json()["type"] == "welcome"
            assert player_b.receive_json()["type"] == "player_position"
            assert player_a.receive_json()["type"] == "player_joined"

            world_response = client.put("/v26/world/state", headers=admin_headers, json={
                "day_seconds": 64800,
                "weather": "storm",
                "intensity": 4,
                "traffic_level": 3,
            })
            assert world_response.status_code == 200, world_response.text
            expected_state = world_response.json()["state"]
            for websocket in (player_a, player_b):
                event = websocket.receive_json()
                assert event["type"] == "world_state_update", event
                assert event["state"] == expected_state

            incident_response = client.post("/v26/world/incidents", headers=admin_headers, json={
                "incident_type": "traffic_collision",
                "location_key": "central_highway",
                "severity": 3,
                "duration_seconds": 600,
            })
            assert incident_response.status_code == 200, incident_response.text
            for websocket in (player_a, player_b):
                event = websocket.receive_json()
                assert event["type"] == "world_incident", event
                assert event["incident"]["id"] == incident_response.json()["incident_id"]
                assert event["incident"]["location_key"] == "central_highway"

    state_response = client.get("/v26/world/state", headers=player_a_headers)
    assert state_response.status_code == 200
    assert state_response.json()["state"]["weather"] == "storm"
    incidents_response = client.get("/v26/world/incidents", headers=player_a_headers)
    assert any(item["location_key"] == "central_highway" for item in incidents_response.json())
