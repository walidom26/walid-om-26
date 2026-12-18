"""V87 property ownership and guest access UI/API integration contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
UI = (ROOT / "scripts" / "systems" / "property_dashboard.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_property_dashboard_is_attached_to_the_live_game_scene():
    assert 'const PROPERTY_DASHBOARD = preload("res://scripts/systems/property_dashboard.gd")' in MAIN
    assert 'property_dashboard.name = "PropertyDashboard"' in MAIN
    assert "property_dashboard.configure(self)" in MAIN


def test_property_catalog_ownership_and_access_api_calls_exist():
    for method in (
        "fetch_property_catalog", "fetch_my_properties", "buy_property",
        "fetch_property_access", "grant_property_access", "revoke_property_access",
    ):
        assert f"func {method}(" in API
    for operation in (
        '"property_catalog"', '"property_mine"', '"property_buy"',
        '"property_access_list"', '"property_access_grant"', '"property_access_revoke"',
    ):
        assert operation in API


def test_dashboard_supports_catalog_purchase_and_owned_property_management():
    for token in (
        "إدارة العقارات والمساكن", "العقارات المتاحة للشراء", "ممتلكاتي",
        "func _buy(", "func _render_catalog()", "func _render_owned()",
        "func _grant_access()", "func _revoke_access(", "func _render_access(",
        "ApiClient.fetch_property_catalog()", "ApiClient.fetch_my_properties()",
    ):
        assert token in UI


def test_property_purchase_is_atomic_and_scoped_per_server():
    start = BACKEND.index('def buy_property(')
    end = BACKEND.index('\n@app.get("/shop/catalog")', start)
    purchase = BACKEND[start:end]
    assert "Depends(serialized_write_db_dep)" in purchase
    assert "pg_advisory_xact_lock" in purchase
    assert "Account.server_id == account.server_id" in purchase
    assert ".with_for_update()" in purchase
    assert "Insufficient bank balance" in purchase


def test_guest_access_is_server_authoritative_and_server_scoped():
    assert '@app.post("/properties/{property_id}/access")' in BACKEND
    assert '@app.get("/properties/{property_id}/access")' in BACKEND
    assert '@app.delete("/properties/{property_id}/access/{guest_id}")' in BACKEND
    assert "guest.server_id != account.server_id" in BACKEND
    assert "Property access can only be granted to an account on the same server" in BACKEND
