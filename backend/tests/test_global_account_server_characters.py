"""Global login identity and isolated per-server character slots."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app


def test_global_account_then_one_character_per_open_server():
    client = TestClient(app)
    email = f"multi-{uuid.uuid4().hex[:12]}@test.invalid"
    password = "StrongPass!123"

    registered = client.post("/auth/register", json={"email": email, "password": password})
    assert registered.status_code == 200, registered.text
    global_token = registered.json()["access_token"]
    global_headers = {"Authorization": f"Bearer {global_token}"}

    logged_in = client.post("/auth/login", json={"email": email, "password": password})
    assert logged_in.status_code == 200
    assert logged_in.json()["user_id"] == registered.json()["user_id"]

    directory = client.get("/multiplayer/servers", headers=global_headers)
    assert directory.status_code == 200, directory.text
    servers = directory.json()["servers"]
    assert [row["server_id"] for row in servers] == ["main", "elite", "royal", "prime"]
    assert [row["status"] for row in servers] == ["online", "configured", "configured", "configured"]
    assert len({row["world"] for row in servers}) == 1

    # Global credentials are not accepted by character/gameplay endpoints.
    assert client.get("/me", headers=global_headers).status_code == 401

    created = client.post(
        "/account/characters",
        headers=global_headers,
        json={"server_id": "main", "display_name": f"Player{uuid.uuid4().hex[:7]}"},
    )
    assert created.status_code == 200, created.text
    character_token = created.json()["access_token"]
    character_headers = {"Authorization": f"Bearer {character_token}"}
    assert client.get("/me", headers=character_headers).status_code == 200

    duplicate = client.post(
        "/account/characters",
        headers=global_headers,
        json={"server_id": "main", "display_name": "SecondCharacter"},
    )
    assert duplicate.status_code == 409

    for locked_server in ("elite", "royal", "prime"):
        locked = client.post(
            "/account/characters",
            headers=global_headers,
            json={"server_id": locked_server, "display_name": f"Locked{locked_server}"},
        )
        assert locked.status_code == 403, (locked_server, locked.text)

    characters = client.get("/account/characters", headers=global_headers)
    assert characters.status_code == 200
    rows = characters.json()["characters"]
    assert len(rows) == 1 and rows[0]["server_id"] == "main"

    selected = client.post(
        "/account/characters/select",
        headers=global_headers,
        json={"server_id": "main"},
    )
    assert selected.status_code == 200, selected.text
    assert selected.json()["account_id"] == created.json()["account_id"]
    assert client.get("/me", headers={"Authorization": "Bearer " + selected.json()["access_token"]}).status_code == 200
