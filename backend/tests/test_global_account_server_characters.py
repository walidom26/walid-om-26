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


def test_onboarding_progress_is_server_authoritative_and_monotonic(monkeypatch):
    from app.main import Account, CharacterOnboarding, Profile, SessionLocal, make_token

    client = TestClient(app)
    email = f"onboard-{uuid.uuid4().hex[:12]}@test.invalid"
    registered = client.post("/auth/register", json={"email": email, "password": "StrongPass!123"})
    assert registered.status_code == 200, registered.text
    global_headers = {"Authorization": "Bearer " + registered.json()["access_token"]}

    monkeypatch.setenv("GAME_SERVERS_JSON", json.dumps([
        {"server_id": "main", "name": "WISE CITY | LEGACY", "world": "wise-city", "status": "online", "capacity": 1000},
    ]))
    created = client.post(
        "/account/characters",
        headers=global_headers,
        json={"server_id": "main", "display_name": f"Guide{uuid.uuid4().hex[:7]}"},
    )
    assert created.status_code == 200, created.text
    character_headers = {"Authorization": "Bearer " + created.json()["access_token"]}

    initial = client.get("/onboarding/progress", headers=character_headers)
    assert initial.status_code == 200, initial.text
    assert initial.json()["step"] == 0
    assert initial.json()["completed"] is False

    first = client.put("/onboarding/progress", headers=character_headers, json={"step": 1, "completed": False})
    assert first.status_code == 200, first.text
    skipped = client.put("/onboarding/progress", headers=character_headers, json={"step": 3, "completed": False})
    assert skipped.status_code == 409, skipped.text
    regressed = client.put("/onboarding/progress", headers=character_headers, json={"step": 0, "completed": False})
    assert regressed.status_code == 409, regressed.text

    for step in range(2, 7):
        response = client.put("/onboarding/progress", headers=character_headers, json={"step": step, "completed": False})
        assert response.status_code == 200, response.text
    completed = client.put("/onboarding/progress", headers=character_headers, json={"step": 7, "completed": True})
    assert completed.status_code == 200, completed.text
    assert completed.json()["completed"] is True
    completed_profile = client.get("/me", headers=character_headers)
    assert completed_profile.status_code == 200, completed_profile.text
    assert completed_profile.json()["profile"]["last_position"] == [0.0, 0.15, -1330.0]
    duplicate = client.put("/onboarding/progress", headers=character_headers, json={"step": 7, "completed": True})
    assert duplicate.status_code == 200, duplicate.text

    # A separate server character owns a separate tutorial record.
    with SessionLocal() as db:
        global_user_id = int(registered.json()["user_id"])
        other = Account(user_id=global_user_id, email=email, password_hash="test-only", server_id="elite")
        db.add(other)
        db.flush()
        other_id = other.id
        db.add(Profile(account_id=other_id, display_name="EliteGuide"))
        db.add(CharacterOnboarding(account_id=other_id, step=2, completed=False))
        db.commit()
    other_headers = {"Authorization": "Bearer " + make_token(other_id)}
    other_progress = client.get("/onboarding/progress", headers=other_headers)
    assert other_progress.status_code == 200, other_progress.text
    assert other_progress.json()["step"] == 2
    assert other_progress.json()["completed"] is False
    final_main = client.get("/onboarding/progress", headers=character_headers)
    assert final_main.json()["step"] == 7
    assert final_main.json()["completed"] is True

def test_one_independent_character_slot_per_server_for_same_global_account(monkeypatch):
    client = TestClient(app)
    email = f"four-slots-{uuid.uuid4().hex[:12]}@test.invalid"
    password = "StrongPass!123"
    registered = client.post("/auth/register", json={"email": email, "password": password})
    assert registered.status_code == 200, registered.text
    global_headers = {"Authorization": "Bearer " + registered.json()["access_token"]}

    server_ids = ("main", "elite", "royal", "prime")
    monkeypatch.setenv("GAME_SERVERS_JSON", json.dumps([
        {
            "server_id": server_id,
            "name": f"WISE CITY | {server_id.upper()}",
            "world": "wise-city",
            "status": "online",
            "capacity": 1000,
            "ws_url": f"wss://{server_id}.example.invalid/ws",
        }
        for server_id in server_ids
    ]))

    created_by_server = {}
    for server_id in server_ids:
        created = client.post(
            "/account/characters",
            headers=global_headers,
            json={"server_id": server_id, "display_name": f"Player{server_id.title()}"},
        )
        assert created.status_code == 200, (server_id, created.text)
        created_by_server[server_id] = created.json()

        duplicate = client.post(
            "/account/characters",
            headers=global_headers,
            json={"server_id": server_id, "display_name": f"Duplicate{server_id.title()}"},
        )
        assert duplicate.status_code == 409, (server_id, duplicate.text)

    account_ids = {row["account_id"] for row in created_by_server.values()}
    assert len(account_ids) == 4, "each server slot must have a distinct character/account ID"

    listed = client.get("/account/characters", headers=global_headers)
    assert listed.status_code == 200, listed.text
    listed_rows = listed.json()["characters"]
    assert {row["server_id"] for row in listed_rows} == set(server_ids)
    assert len({row["account_id"] for row in listed_rows}) == 4

    # Selecting a slot changes the active character identity and never reuses
    # another server's character token/profile.
    for server_id in server_ids:
        selected = client.post(
            "/account/characters/select",
            headers=global_headers,
            json={"server_id": server_id},
        )
        assert selected.status_code == 200, (server_id, selected.text)
        assert selected.json()["account_id"] == created_by_server[server_id]["account_id"]
        character_headers = {"Authorization": "Bearer " + selected.json()["access_token"]}
        profile = client.get("/me", headers=character_headers)
        assert profile.status_code == 200, (server_id, profile.text)
        assert profile.json()["profile"]["display_name"] == f"Player{server_id.title()}"

def test_character_creation_authentication_and_write_share_one_sqlalchemy_session(monkeypatch):
    """The user token check and slot creation must reuse one SQLite writer session."""
    import json
    import uuid

    from app.main import SessionLocal, serialized_write_db_dep

    client = TestClient(app)
    suffix = uuid.uuid4().hex[:12]
    registered = client.post(
        "/auth/register",
        json={"email": f"shared-session-{suffix}@test.invalid", "password": "StrongPass!123"},
    )
    assert registered.status_code == 200, registered.text
    headers = {"Authorization": "Bearer " + registered.json()["access_token"]}

    monkeypatch.setenv("GAME_SERVERS_JSON", json.dumps([
        {"server_id": "main", "name": "WISE CITY | LEGACY", "world": "wise-city",
         "status": "online", "capacity": 1000},
    ]))

    opened_sessions = []

    def tracked_write_session():
        db = SessionLocal()
        opened_sessions.append(id(db))
        try:
            yield db
        finally:
            db.close()

    previous_override = app.dependency_overrides.get(serialized_write_db_dep)
    app.dependency_overrides[serialized_write_db_dep] = tracked_write_session
    try:
        created = client.post(
            "/account/characters",
            headers=headers,
            json={"server_id": "main", "display_name": f"Shared{suffix[:7]}"},
        )
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(serialized_write_db_dep, None)
        else:
            app.dependency_overrides[serialized_write_db_dep] = previous_override

    assert created.status_code == 200, created.text
    assert len(opened_sessions) == 1, (
        "global account authentication and character creation must use the same cached "
        f"write-session dependency; opened {len(opened_sessions)} sessions"
    )
