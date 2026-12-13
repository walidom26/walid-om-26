"""Global login identity and isolated per-server character slots."""
from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient

from app.main import app


def test_global_account_then_one_character_per_open_server(monkeypatch):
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

    monkeypatch.setenv("GAME_SERVERS_JSON", json.dumps([
        {"server_id": "main", "name": "WISE CITY | LEGACY", "world": "wise-city", "status": "online", "capacity": 1000},
        {"server_id": "elite", "name": "WISE CITY | ELITE", "world": "wise-city", "status": "configured", "capacity": 1000},
        {"server_id": "royal", "name": "WISE CITY | ROYAL", "world": "wise-city", "status": "configured", "capacity": 1000},
        {"server_id": "prime", "name": "WISE CITY | PRIME", "world": "wise-city", "status": "configured", "capacity": 1000},
    ]))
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
    assert {row["server_id"] for row in rows} == {"main"}

    selected = client.post(
        "/account/characters/select",
        headers=global_headers,
        json={"server_id": "main"},
    )
    assert selected.status_code == 200, selected.text
    assert selected.json()["account_id"] == created.json()["account_id"]
    selected_headers = {"Authorization": "Bearer " + selected.json()["access_token"]}
    assert client.get("/me", headers=selected_headers).status_code == 200

    # Even staff queries are constrained to the authenticated character's server.
    # Seed a second-server character directly because ELITE is intentionally locked.
    from app.main import Account, Profile, SessionLocal
    with SessionLocal() as db:
        main_account = db.get(Account, int(created.json()["account_id"]))
        main_account.role = "owner"
        elite_account = Account(
            email=f"elite-{uuid.uuid4().hex[:10]}@test.invalid",
            password_hash="test-only",
            server_id="elite",
        )
        db.add(elite_account)
        db.flush()
        elite_id = elite_account.id
        db.add(Profile(account_id=elite_id, display_name="EliteOnlyPlayer"))
        db.commit()
    players = client.get("/admin/players", headers=selected_headers)
    assert players.status_code == 200, players.text
    assert all(int(row["account_id"]) != elite_id for row in players.json())
    assert client.get(f"/admin/players/{elite_id}", headers=selected_headers).status_code == 404
