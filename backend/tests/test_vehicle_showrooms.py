"""Regression checks for the public vehicle dealership inventory contract."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from uuid import uuid4

from app.main import VEHICLE_CATALOG, OwnedVehicle, Profile, SessionLocal, app

client = TestClient(app)

# Explicit business contract: unknown/new categories must not silently appear
# in the standard showroom. Faction-only vehicles are never public inventory.
SHOWROOM_CATEGORIES = {
    "standard": {"family", "economy", "suv", "offroad", "pickup", "electric", "taxi"},
    "commercial": {"delivery"},
    "luxury": {"luxury"},
    "sports": {"sports"},
    "motorcycles": {"motorcycle"},
    "legendary": {"legendary"},
}


def test_showrooms_keep_public_categories_separate():
    response = client.get("/vehicles/showrooms")
    assert response.status_code == 200, response.text

    payload = response.json()
    assert isinstance(payload, list)
    showrooms = {row["id"]: row["vehicles"] for row in payload}
    assert set(showrooms) == set(SHOWROOM_CATEGORIES)
    assert len(payload) == len(showrooms), "Showroom identifiers must be unique"

    actual = {}
    for showroom_id, vehicles in showrooms.items():
        actual[showroom_id] = {vehicle["id"] for vehicle in vehicles}
        assert all(
            vehicle["category"] in SHOWROOM_CATEGORIES[showroom_id]
            for vehicle in vehicles
        ), f"Unexpected category in {showroom_id} showroom"

    expected_public = {
        vehicle_id
        for vehicle_id, vehicle in VEHICLE_CATALOG.items()
        if vehicle.get("price", 0) > 0
        and not vehicle.get("faction")
        and vehicle_id not in {"city_bus", "cargo_truck"}
        and vehicle.get("category") not in {"bus", "truck"}
    }
    catalog_response = client.get("/vehicles/catalog")
    assert catalog_response.status_code == 200, catalog_response.text
    catalog = {item["id"]: item for item in catalog_response.json()}
    for heavy_id in ("city_bus", "cargo_truck"):
        assert catalog[heavy_id]["available_to_players"] is False
    actual_ids = [vehicle_id for group in actual.values() for vehicle_id in group]

    assert set(actual_ids) == expected_public
    assert len(actual_ids) == len(set(actual_ids)), "A vehicle must belong to exactly one showroom"

    for showroom_id, categories in SHOWROOM_CATEGORIES.items():
        expected_group = {
            vehicle_id
            for vehicle_id, vehicle in VEHICLE_CATALOG.items()
            if vehicle_id in expected_public and vehicle["category"] in categories
        }
        assert actual[showroom_id] == expected_group

    # Stable examples catch accidental reassignment of premium inventory.
    assert "hypercar" in actual["legendary"]
    assert "sport_coupe" in actual["sports"]
    assert not (actual["standard"] & (actual["sports"] | actual["legendary"]))
    assert not any(
        vehicle_id in actual_ids
        for vehicle_id, vehicle in VEHICLE_CATALOG.items()
        if vehicle.get("faction") or vehicle.get("price", 0) <= 0
    )



def test_civilians_cannot_buy_or_spawn_buses_and_cargo_trucks():
    email = f"heavy-fleet-{uuid4().hex}@test.invalid"
    registered = client.post("/auth/register", json={
        "email": email,
        "password": "StrongPass!12345",
        "display_name": "Heavy Fleet Civilian",
    })
    assert registered.status_code == 200, registered.text
    account_id = int(registered.json()["account_id"])
    headers = {"Authorization": "Bearer " + registered.json()["access_token"]}

    with SessionLocal() as db:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        bank_before = int(profile.bank)

    # A catalog listing is informational; the transaction endpoint remains the
    # final authority and must reject both heavy vehicle categories.
    for model_id in ("city_bus", "cargo_truck"):
        denied = client.post("/vehicles/buy", headers=headers, json={"item_id": model_id})
        assert denied.status_code == 403, denied.text

    with SessionLocal() as db:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        assert int(profile.bank) == bank_before
        assert db.scalars(select(OwnedVehicle).where(
            OwnedVehicle.owner_account_id == account_id,
            OwnedVehicle.model_id.in_(("city_bus", "cargo_truck")),
        )).all() == []

    # Even a legacy/manual row without the server-issued job_fleet marker is
    # rejected by the spawn endpoint before any lease can be issued.
    vehicle_ids = []
    with SessionLocal() as db:
        for index, model_id in enumerate(("city_bus", "cargo_truck"), start=1):
            vehicle = OwnedVehicle(
                owner_account_id=account_id,
                model_id=model_id,
                display_name=f"Unauthorized heavy vehicle {index}",
                plate=f"HF{uuid4().hex[:8].upper()}",
                extras_json="[]",
                stored=True,
            )
            db.add(vehicle)
            db.flush()
            vehicle_ids.append(int(vehicle.id))
        db.commit()

    for vehicle_id in vehicle_ids:
        denied = client.post(f"/vehicles/{vehicle_id}/spawn", headers=headers, json={})
        assert denied.status_code == 403, denied.text
        with SessionLocal() as db:
            vehicle = db.get(OwnedVehicle, vehicle_id)
            assert vehicle is not None and bool(vehicle.stored) is True
            assert not vehicle.lease_token
