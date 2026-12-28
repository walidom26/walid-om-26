"""Regression checks for the public vehicle dealership inventory contract."""

from fastapi.testclient import TestClient

from app.main import VEHICLE_CATALOG, app

client = TestClient(app)

# Explicit business contract: unknown/new categories must not silently appear
# in the standard showroom. Faction-only vehicles are never public inventory.
SHOWROOM_CATEGORIES = {
    "standard": {"family", "economy", "suv", "offroad", "pickup", "electric", "taxi"},
    "luxury": {"luxury"},
    "motorcycles": {"motorcycle"},
    "sports": {"sports"},
    "legendary": {"legendary"},
    "commercial": {"truck", "bus", "delivery", "commercial", "heavy"},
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
        if vehicle.get("price", 0) > 0 and not vehicle.get("faction")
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
    assert actual["commercial"]
    assert not (actual["standard"] & (actual["sports"] | actual["legendary"] | actual["commercial"]))
    assert not any(
        vehicle_id in actual_ids
        for vehicle_id, vehicle in VEHICLE_CATALOG.items()
        if vehicle.get("faction") or vehicle.get("price", 0) <= 0
    )


def test_public_catalog_has_balanced_prices_and_physical_specifications():
    response = client.get("/vehicles/catalog")
    assert response.status_code == 200, response.text
    rows = response.json()
    public = [row for row in rows if row["available_to_players"]]
    assert len(public) == 26, "Only civilian showroom vehicles are purchasable; taxi and freight fleets are job-only"
    for row in public:
        assert row["price"] > 0
        assert row["top_speed_kmh"] == round(row["max_speed"] * 3.6)
        assert row["zero_to_100_s"] > 0
        assert row["manufacturer"] == "WISE Automotive"
        assert row["category_ar"]
        assert row["powertrain"]
        assert row["drivetrain"]
        assert "fuel_consumption_l_100km" in row or "energy_consumption_kwh_100km" in row
    assert next(row for row in public if row["id"] == "spectral_gt_rs")["price"] > next(
        row for row in public if row["id"] == "hypercar"
    )["price"]


def test_showroom_inventory_is_grouped_by_class_and_sorted_by_price():
    response = client.get("/vehicles/showrooms")
    assert response.status_code == 200, response.text
    category_order = {
        "economy": 0, "family": 1, "taxi": 2, "suv": 3, "offroad": 4,
        "pickup": 5, "electric": 6, "luxury": 7, "motorcycle": 8,
        "sports": 9, "legendary": 10, "delivery": 11, "bus": 12, "truck": 13,
    }
    for showroom in response.json():
        vehicles = showroom["vehicles"]
        categories = [vehicle["category"] for vehicle in vehicles]
        expected_categories = sorted(categories, key=lambda category: category_order[category])
        assert categories == expected_categories, showroom["id"]
        by_category = {}
        for vehicle in vehicles:
            by_category.setdefault(vehicle["category"], []).append(vehicle["price"])
        for category, prices in by_category.items():
            assert prices == sorted(prices), (showroom["id"], category)


def test_police_special_vehicles_are_confined_by_rank_and_traffic_unit():
    import ast
    from pathlib import Path
    backend_source = Path(__file__).resolve().parents[1].joinpath("app/main.py").read_text(encoding="utf-8")
    tree = ast.parse(backend_source)
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ("VEHICLE_CATALOG", "FACTION_FLEET"):
            values[node.targets[0].id] = ast.literal_eval(node.value)
    assert "police_interceptor" in values["FACTION_FLEET"]["police"]
    assert "police_traffic_bike" in values["FACTION_FLEET"]["police"]
    assert values["VEHICLE_CATALOG"]["police_interceptor"]["faction"] == "police"
    assert values["VEHICLE_CATALOG"]["police_traffic_bike"]["faction"] == "police"
    assert 'member.rank<9' in backend_source
    assert 'member.rank<5' in backend_source
    assert 'unit.unit_id!="traffic"' in backend_source


def test_approved_price_bands_and_job_only_vehicles():
    expected = {
        "economy": (150000, 320000), "family": (380000, 750000),
        "motorcycle": (95000, 650000), "pickup": (700000, 1200000),
        "delivery": (950000, 4500000), "bus": (950000, 4500000),
        "suv": (1300000, 2600000), "electric": (1800000, 3500000),
        "sports": (3000000, 9500000), "luxury": (4500000, 12000000),
        "legendary": (20000000, 50000000),
    }
    public = {key: row for key, row in VEHICLE_CATALOG.items() if row.get("price", 0) > 0 and not row.get("faction")}
    for vehicle_id, row in public.items():
        category = row["category"]
        if category in expected:
            low, high = expected[category]
            assert low <= row["price"] <= high, (vehicle_id, row["price"], category)
    for vehicle_id in ("taxi_sedan", "taxi_minivan"):
        row = VEHICLE_CATALOG[vehicle_id]
        assert row["price"] == 0 and row["faction"] == "taxi" and row["job_only"] is True
    truck = VEHICLE_CATALOG["cargo_truck"]
    assert truck["price"] == 0 and truck["mission_only"] is True
    response = client.get("/vehicles/showrooms")
    listed = {v["id"] for group in response.json() for v in group["vehicles"]}
    assert not ({"taxi_sedan", "taxi_minivan", "cargo_truck"} & listed)
    catalogue = {row["id"]: row for row in client.get("/vehicles/catalog").json()}
    assert not catalogue["taxi_sedan"]["available_to_players"]
    assert not catalogue["taxi_minivan"]["available_to_players"]
    assert not catalogue["cargo_truck"]["available_to_players"]
