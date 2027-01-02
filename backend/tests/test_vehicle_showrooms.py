"""Regression checks for the public vehicle dealership inventory contract."""

from fastapi.testclient import TestClient

from app.main import VEHICLE_CATALOG, app

client = TestClient(app)

# Explicit business contract: unknown/new categories must not silently appear
# in the standard showroom. Faction-only vehicles are never public inventory.
SHOWROOM_CATEGORIES = {
    "standard": {"family", "economy", "suv", "offroad", "pickup", "electric", "taxi"},
    "luxury": {"luxury"},
    "sports": {"sports"},
    "motorcycles": {"motorcycle"},
    "legendary": {"legendary"},
    "commercial": {"delivery", "commercial"},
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
        if vehicle.get("price", 0) > 0 and not vehicle.get("faction") and not vehicle.get("mission_only")
    }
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
    assert "delivery_van" in actual["commercial"]
    assert not (actual["standard"] & (actual["sports"] | actual["legendary"] | actual["commercial"]))
    assert not any(
        vehicle_id in actual_ids
        for vehicle_id, vehicle in VEHICLE_CATALOG.items()
        if vehicle.get("faction") or vehicle.get("price", 0) <= 0
    )
