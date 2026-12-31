"""Regression checks for the civilian showroom inventory and approved price contract."""

import json
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import VEHICLE_CATALOG, app

client = TestClient(app)

SHOWROOM_CATEGORIES = {
    "standard": {"economy", "family", "suv", "pickup", "electric"},
    "luxury": {"luxury"},
    "motorcycles": {"motorcycle"},
    "sports": {"sports"},
    "legendary": {"legendary"},
    "elite_royal": {"elite_royal"},
}

PRICE_BANDS = {
    "motorcycle": (200000, 1500000),
    "economy": (350000, 750000),
    "family": (850000, 1800000),
    "pickup": (1600000, 3000000),
    "suv": (3000000, 6500000),
    "electric": (4500000, 9000000),
    "sports": (7500000, 22000000),
    "luxury": (12000000, 30000000),
    "legendary": (45000000, 120000000),
}


def _civilian_purchasable(vehicle):
    return (
        (vehicle.get("price", 0) > 0 or vehicle.get("gold_price", 0) > 0)
        and not vehicle.get("faction")
        and not vehicle.get("job_only")
        and not vehicle.get("mission_only")
        and not vehicle.get("faction_only")
        and vehicle.get("category") not in {
            "taxi", "truck", "bus", "delivery", "commercial", "heavy",
            "police", "swat", "ambulance", "army", "republican_guard",
            "mechanic", "fire",
        }
    )


def test_showrooms_contain_only_civilian_purchasable_vehicles():
    response = client.get("/vehicles/showrooms")
    assert response.status_code == 200, response.text
    payload = response.json()
    showrooms = {row["id"]: row["vehicles"] for row in payload}
    assert set(showrooms) == set(SHOWROOM_CATEGORIES)
    assert len(payload) == len(showrooms)
    actual_ids = []
    for showroom_id, vehicles in showrooms.items():
        assert all(v["category"] in SHOWROOM_CATEGORIES[showroom_id] for v in vehicles)
        actual_ids.extend(v["id"] for v in vehicles)
    expected = {key for key, value in VEHICLE_CATALOG.items() if _civilian_purchasable(value)}
    assert set(actual_ids) == expected
    assert len(actual_ids) == len(set(actual_ids))
    forbidden = {
        key for key, value in VEHICLE_CATALOG.items()
        if value.get("faction") or value.get("job_only") or value.get("mission_only")
        or value.get("category") in {"taxi", "truck", "bus", "delivery", "commercial", "heavy"}
    }
    assert not (set(actual_ids) & forbidden)
    assert "hypercar" in {v["id"] for v in showrooms["legendary"]}
    assert "spectral_gt_rs" in {v["id"] for v in showrooms["legendary"]}
    assert showrooms["elite_royal"] == []


def test_new_price_bands_are_respected():
    rows = client.get("/vehicles/catalog").json()
    public = [row for row in rows if row["available_to_players"]]
    assert len(public) == sum(1 for row in VEHICLE_CATALOG.values() if _civilian_purchasable(row))
    for row in public:
        if row.get("gold_only"):
            assert row["price"] == 0 and 1000 <= row["gold_price"] <= 2500
            continue
        low, high = PRICE_BANDS[row["category"]]
        assert low <= row["price"] <= high, (row["id"], row["price"], row["category"])
        assert row["top_speed_kmh"] == round(row["max_speed"] * 3.6)
        assert row["manufacturer"] == "WISE Automotive"
        assert row["powertrain"] and row["drivetrain"]
    spectral = next(row for row in rows if row["id"] == "spectral_gt_rs")
    assert spectral["gold_only"] is True and 1000 <= spectral["gold_price"] <= 2500
    assert spectral["available_to_players"] is True


def test_job_mission_and_faction_vehicles_are_not_for_sale():
    for vehicle_id in ("taxi_sedan", "taxi_minivan"):
        row = VEHICLE_CATALOG[vehicle_id]
        assert row["price"] == 0 and row["job_only"] is True
    for vehicle_id in ("delivery_van", "city_bus", "cargo_truck"):
        row = VEHICLE_CATALOG[vehicle_id]
        assert row["price"] == 0 and row["mission_only"] is True
    for key, row in VEHICLE_CATALOG.items():
        if row.get("faction"):
            assert row["price"] == 0
    listed = {v["id"] for group in client.get("/vehicles/showrooms").json() for v in group["vehicles"]}
    assert not ({"taxi_sedan", "taxi_minivan", "delivery_van", "city_bus", "cargo_truck"} & listed)


def test_gold_only_vehicle_purchase_route_is_registered():
    schema_response = client.get("/openapi.json")
    assert schema_response.status_code == 200, schema_response.text
    schema = schema_response.json()
    assert "/vehicles/buy-gold" in schema["paths"]
    assert "GoldVehiclePurchaseIn" in schema["components"]["schemas"]
    assert "/v29/documents/present" in schema["paths"]
    assert "PresentIn" in schema["components"]["schemas"]


def test_police_special_vehicles_are_confined_by_rank_and_traffic_unit():
    from pathlib import Path
    import ast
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


def test_vehicle_source_catalog_preserves_restricted_classes_without_listing_them_for_sale():
    source = json.loads((Path(__file__).resolve().parents[2] / "data/vehicles_catalog.json").read_text(encoding="utf-8"))
    classes = {row["id"]: row for row in source["classes"]}
    assert len(classes) >= 15
    assert classes["motorcycle"]["min_price"] == 200000 and classes["motorcycle"]["max_price"] == 1500000
    assert classes["economy"]["min_price"] == 350000 and classes["economy"]["max_price"] == 750000
    assert classes["family"]["min_price"] == 850000 and classes["family"]["max_price"] == 1800000
    assert classes["pickup"]["min_price"] == 1600000 and classes["pickup"]["max_price"] == 3000000
    assert classes["suv"]["min_price"] == 3000000 and classes["suv"]["max_price"] == 6500000
    assert classes["electric"]["min_price"] == 4500000 and classes["electric"]["max_price"] == 9000000
    assert classes["sports"]["min_price"] == 7500000 and classes["sports"]["max_price"] == 22000000
    assert classes["luxury"]["min_price"] == 12000000 and classes["luxury"]["max_price"] == 30000000
    assert classes["legendary"]["min_price"] == 45000000 and classes["legendary"]["max_price"] == 120000000
    assert classes["legendary"]["min_gold_price"] == 1000 and classes["legendary"]["max_gold_price"] == 2500
    assert classes["elite_royal"]["min_gold_price"] == 3000 and classes["elite_royal"]["max_gold_price"] == 8000
    for class_id in ("taxi", "bus", "truck", "delivery", "police", "swat", "ambulance", "army", "republican_guard"):
        assert classes[class_id]["purchasable"] is False
        assert classes[class_id]["showroom_visible"] is False
