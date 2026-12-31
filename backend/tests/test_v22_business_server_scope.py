"""V22 business ownership is replicated independently on every game server."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v22_business_server_scope.db")
os.environ["JWT_SECRET"] = "test-only-v22-business-server-scope-secret"

from fastapi.testclient import TestClient
from app.main import Account, BusinessOwnership, Profile, SessionLocal, app

client = TestClient(app)


def register(email, name, server_id):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    with SessionLocal() as db:
        account = db.get(Account, account_id)
        account.server_id = server_id
        db.get(Profile, account_id).bank = 1_000_000
        db.commit()
    return account_id, {"Authorization": "Bearer " + response.json()["access_token"]}


def test_fixed_business_keys_are_available_independently_per_server():
    local_id, local = register("v22-local-business@test.invalid", "Local Owner", "main")
    remote_id, remote = register("v22-remote-business@test.invalid", "Remote Owner", "elite")

    local_buy = client.post("/business/buy", headers=local, json={"business_id": "market_01"})
    remote_buy = client.post("/business/buy", headers=remote, json={"business_id": "market_01"})
    assert local_buy.status_code == 200, local_buy.text
    assert remote_buy.status_code == 200, remote_buy.text
    assert local_buy.json()["business_id"] != remote_buy.json()["business_id"]

    local_mine = client.get("/business/mine", headers=local)
    remote_mine = client.get("/business/mine", headers=remote)
    assert [row["business_key"] for row in local_mine.json()] == ["market_01"]
    assert [row["business_key"] for row in remote_mine.json()] == ["market_01"]

    local_v22 = client.get("/v22/businesses/me", headers=local)
    remote_v22 = client.get("/v22/businesses/me", headers=remote)
    assert [row["business_key"] for row in local_v22.json()] == ["market_01"]
    assert [row["business_key"] for row in remote_v22.json()] == ["market_01"]

    with SessionLocal() as db:
        rows = db.query(BusinessOwnership).filter(
            BusinessOwnership.business_key == "market_01"
        ).all()
        assert {(row.owner_id, row.server_id) for row in rows} == {
            (local_id, "main"), (remote_id, "elite")
        }
