"""Vehicle registrations and used-car listings are isolated by server."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "vehicle_server_scope.db")
os.environ["JWT_SECRET"] = "test-only-vehicle-server-scope-secret"

from fastapi.testclient import TestClient
from app.main import Account, OwnedVehicle, Profile, SessionLocal, UsedVehicleListing, app

client = TestClient(app)


def register(email, name, server_id):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    with SessionLocal() as db:
        db.get(Account, account_id).server_id = server_id
        db.commit()
    return account_id, {"Authorization": "Bearer " + response.json()["access_token"]}


def test_vehicle_plate_namespace_and_used_market_are_per_server():
    local_id, local = register("vehicle-local@test.invalid", "Local Driver", "main")
    remote_id, remote = register("vehicle-remote@test.invalid", "Remote Driver", "elite")
    now = int(time.time())
    with SessionLocal() as db:
        local_vehicle = OwnedVehicle(owner_account_id=local_id, server_id="main",
            model_id="sedan_01", display_name="Local Sedan", plate="WC-1234",
            stored=True, fuel=80.0, health=1000)
        remote_vehicle = OwnedVehicle(owner_account_id=remote_id, server_id="elite",
            model_id="sedan_01", display_name="Remote Sedan", plate="WC-1234",
            stored=True, fuel=80.0, health=1000)
        db.add_all([local_vehicle, remote_vehicle])
        db.flush()
        local_listing = UsedVehicleListing(vehicle_id=local_vehicle.id, seller_id=local_id,
            price=25000, expires_at=now+3600)
        remote_listing = UsedVehicleListing(vehicle_id=remote_vehicle.id, seller_id=remote_id,
            price=25000, expires_at=now+3600)
        db.add_all([local_listing, remote_listing])
        db.commit()
        local_listing_id, remote_listing_id = local_listing.id, remote_listing.id

    local_market = client.get("/vehicles/market-listings", headers=local)
    remote_market = client.get("/vehicles/market-listings", headers=remote)
    assert local_market.status_code == 200 and remote_market.status_code == 200
    assert [row["id"] for row in local_market.json()] == [local_listing_id]
    assert [row["id"] for row in remote_market.json()] == [remote_listing_id]

    denied = client.post(f"/vehicles/market-listings/{remote_listing_id}/buy", headers=local)
    assert denied.status_code == 409, denied.text
    with SessionLocal() as db:
        assert db.get(OwnedVehicle, local_vehicle.id).owner_account_id == local_id
        assert db.get(OwnedVehicle, remote_vehicle.id).owner_account_id == remote_id
