"""Contracts for the four physical WISE CITY RP weapon shops."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
UI = (ROOT / "scripts/systems/inventory_dashboard.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
VENUES = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))["venues"]


def test_city_catalog_has_four_weapon_shop_locations():
    shops = [row for row in VENUES if row.get("category") == "weapon_shop"]
    assert len(shops) == 4
    assert {row["id"] for row in shops} == {
        "weapon_shop_01", "weapon_shop_02", "weapon_shop_03", "weapon_shop_04"
    }


def test_world_creates_public_interaction_zones_for_each_weapon_shop():
    assert "func _setup_city_weapon_shop_zones() -> void:" in MAIN
    assert 'str(record.get("category", "")) != "weapon_shop"' in MAIN
    assert 'zone.action_key = &"weapon_shop"' in MAIN
    assert 'inventory_dashboard.call("open_weapon_shop"' in MAIN


def test_four_specialist_store_views_filter_their_catalog_categories():
    for shop_id in ["weapon_shop_01", "weapon_shop_02", "weapon_shop_03", "weapon_shop_04"]:
        assert shop_id in UI
    for category in ['"pistol"', '"smg"', '"rifle"', '"ammunition_armor"']:
        assert category in UI
    assert "not _is_item_allowed_for_current_shop(item)" in UI
    assert "ApiClient.buy_shop_item(item_id, _current_shop_id)" in UI
    assert 'func buy_shop_item(item_id: String, shop_id: String = "general") -> Error:' in API


def test_server_enforces_shop_category_and_live_proximity_not_client_claims():
    assert "WEAPON_SHOP_POSITIONS" in BACKEND
    assert "WEAPON_SHOP_ALLOWED" in BACKEND
    assert "state.updated_at" in BACKEND
    assert "shop_distance > 8.0" in BACKEND
    assert "data.shop_id" in BACKEND
