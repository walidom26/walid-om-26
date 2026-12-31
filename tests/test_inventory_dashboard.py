"""V88 inventory and shop dashboard integration contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
UI = (ROOT / "scripts" / "systems" / "inventory_dashboard.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_inventory_dashboard_is_attached_to_the_live_game_scene():
    assert 'const INVENTORY_DASHBOARD = preload("res://scripts/systems/inventory_dashboard.gd")' in MAIN
    assert 'inventory_dashboard.name = "InventoryDashboard"' in MAIN
    assert "inventory_dashboard.configure(self)" in MAIN


def test_inventory_and_shop_use_real_backend_endpoints():
    assert "func fetch_inventory(" in API
    assert "func fetch_shop_catalog(" in API
    assert "func buy_shop_item(" in API
    assert "func use_inventory_item(" in API
    assert '"/inventory"' in API
    assert '"/shop/catalog"' in API
    assert '"/shop/buy"' in API
    assert '"/inventory/use"' in API


def test_inventory_ui_lists_items_and_exposes_only_supported_consumables():
    for token in (
        "func _render_inventory()", "func _render_shop()",
        "func _buy_item(", "func _use_item(",
        '["water", "soda", "sandwich", "burger", "meal"]',
        "ApiClient.fetch_inventory()", "ApiClient.fetch_shop_catalog()",
    ):
        assert token in UI


def test_shop_purchases_and_consumption_are_serialized_writes():
    shop_start = BACKEND.index("def shop_buy(")
    shop_end = BACKEND.index('\n@app.post("/factions/apply")', shop_start)
    shop = BACKEND[shop_start:shop_end]
    assert "Depends(serialized_write_db_dep)" in shop
    assert "with_for_update()" in shop
    use_start = BACKEND.index("def use_inventory_item(")
    use_end = BACKEND.index("\n@app.", use_start)
    use = BACKEND[use_start:use_end]
    assert "Depends(serialized_write_db_dep)" in use
    assert "select(Account).where(Account.id==account.id).with_for_update()" in use
    assert "with_for_update()" in use


def test_inventory_and_consumption_are_server_validated():
    assert '@app.get("/inventory")' in BACKEND
    assert '@app.post("/shop/buy")' in BACKEND
    assert '@app.post("/inventory/use")' in BACKEND
    assert "This item cannot be consumed" in BACKEND
    assert "Item not in inventory" in BACKEND

def test_v292_physical_pharmacies_open_only_the_authoritative_medical_storefront():
    for token in (
        'category == "pharmacy_shop"',
        'venue_action = "pharmacy_store"',
        'inventory_dashboard.call(',
        '"open_city_pharmacy"',
        "func open_city_pharmacy(",
        '_vendor_item_filter = ["medkit", "bandage", "medicine", "pills"]',
        "func _buy_vendor_item(",
        "ApiClient.buy_v292_city_pharmacy_item(venue_id, item_id)",
        "func buy_v292_city_pharmacy_item(",
        '"/v292/city-vendors/"',
        '@app.post("/v292/city-vendors/{venue_id}/purchase")',
        "CITY_PHARMACY_POSITIONS",
        "CITY_PHARMACY_ITEMS",
        "live_world.by_account.get(account.id)",
        "math.hypot(player_x - location[0], player_z - location[1]) > 7.0",
        'kind="city_vendor_purchase"',
    ):
        assert token in MAIN + API + UI + BACKEND, token


def test_v292_pharmacy_server_allowlist_matches_all_four_catalog_entrances():
    import json

    venues = json.loads((ROOT / "data" / "city_venues_catalog.json").read_text(encoding="utf-8"))["venues"]
    pharmacy_entries = {
        item["id"]: tuple(float(value) for value in item["entry_position"])
        for item in venues
        if item.get("category") == "pharmacy_shop"
    }
    assert pharmacy_entries == {
        "pharmacy_01": (-2690.0, 0.0, 1076.0),
        "pharmacy_02": (-1440.0, 0.0, -2674.0),
        "pharmacy_03": (-190.0, 0.0, 2326.0),
        "pharmacy_04": (1060.0, 0.0, -1424.0),
    }
    for venue_id, (_x, _y, _z) in pharmacy_entries.items():
        assert f'"{venue_id}"' in BACKEND


def test_v292_physical_pharmacies_open_only_the_authoritative_medical_storefront():
    for token in (
        'category == "pharmacy_shop"',
        'venue_action = "pharmacy_store"',
        '"open_city_pharmacy"',
        "func open_city_pharmacy(",
        '_vendor_item_filter = ["medkit", "bandage", "medicine", "pills"]',
        "func _buy_vendor_item(",
        "ApiClient.buy_v292_city_pharmacy_item(venue_id, item_id)",
        "func buy_v292_city_pharmacy_item(",
        '"/v292/city-vendors/"',
        '@app.post("/v292/city-vendors/{venue_id}/purchase")',
        "CITY_PHARMACY_POSITIONS",
        "CITY_PHARMACY_ITEMS",
        "live_world.by_account.get(account.id)",
        "math.hypot(player_x - location[0], player_z - location[1]) > 7.0",
        'kind="city_vendor_purchase"',
    ):
        assert token in MAIN + API + UI + BACKEND, token


def test_v292_pharmacy_server_allowlist_matches_all_four_catalog_entrances():
    import json

    venues = json.loads((ROOT / "data" / "city_venues_catalog.json").read_text(encoding="utf-8"))["venues"]
    pharmacy_entries = {
        item["id"]: tuple(float(value) for value in item["entry_position"])
        for item in venues
        if item.get("category") == "pharmacy_shop"
    }
    assert pharmacy_entries == {
        "pharmacy_01": (-2690.0, 0.0, 1076.0),
        "pharmacy_02": (-1440.0, 0.0, -2674.0),
        "pharmacy_03": (-190.0, 0.0, 2326.0),
        "pharmacy_04": (1060.0, 0.0, -1424.0),
    }
    for venue_id in pharmacy_entries:
        assert f'"{venue_id}"' in BACKEND
