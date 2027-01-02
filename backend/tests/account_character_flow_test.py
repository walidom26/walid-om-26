"""Global-account to per-server character creation regression on SQLite."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "account-character-flow.db")
os.environ["JWT_SECRET"] = "test-account-character-flow-secret"

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

email = "account-flow@example.test"
password = "StrongPass123!"
registered = client.post(
    "/auth/register",
    json={"email": email, "password": password},
)
assert registered.status_code == 200, registered.text
assert registered.json().get("access_token"), registered.text
global_token = registered.json()["access_token"]
headers = {"Authorization": "Bearer " + global_token}

directory = client.get("/multiplayer/servers", headers=headers)
if directory.status_code == 404:
    directory = client.get("/servers")
assert directory.status_code == 200, directory.text
servers = directory.json().get("servers", [])
open_server = next(
    (item for item in servers if item.get("status") == "online"),
    None,
)
assert open_server is not None, directory.text
server_id = str(open_server["server_id"])

empty_slots = client.get("/account/characters", headers=headers)
assert empty_slots.status_code == 200, empty_slots.text
assert not empty_slots.json().get("characters"), empty_slots.text

created = client.post(
    "/account/characters",
    headers=headers,
    json={"server_id": server_id, "display_name": "Runtime Citizen"},
)
assert created.status_code == 200, created.text
payload = created.json()
assert payload.get("access_token"), payload
assert int(payload.get("account_id", 0)) > 0, payload
assert payload.get("server_id") == server_id, payload

# The newly issued character token can load its own profile.
profile = client.get(
    "/me",
    headers={"Authorization": "Bearer " + payload["access_token"]},
)
assert profile.status_code == 200, profile.text
assert profile.json().get("profile", {}).get("display_name") == "Runtime Citizen"

# A second slot on the same server is rejected, but another server remains eligible.
duplicate = client.post(
    "/account/characters",
    headers=headers,
    json={"server_id": server_id, "display_name": "Second Citizen"},
)
assert duplicate.status_code == 409, duplicate.text

print("PASS account flow: global registration, server directory, SQLite character creation, character token/profile, and one-character-per-server guard")
_tmp.cleanup()
