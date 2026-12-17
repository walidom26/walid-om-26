"""V97 property furniture editor integration and authority contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
DASH = (ROOT / "scripts" / "systems" / "property_dashboard.gd").read_text(encoding="utf-8")
EDITOR = (ROOT / "scripts" / "systems" / "property_furniture_editor.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_editor_is_loaded_and_connected_to_property_selection():
    assert 'const PROPERTY_FURNITURE_EDITOR = preload("res://scripts/systems/property_furniture_editor.gd")' in MAIN
    assert 'property_furniture_editor.name = "PropertyFurnitureEditor"' in MAIN
    assert "property_dashboard.property_selected.connect(property_furniture_editor.select_property)" in MAIN
    assert "property_furniture_editor.configure(self)" in MAIN


def test_apartment_entry_and_exit_bind_editor_to_live_interior():
    assert "property_furniture_editor.set_interior_root(interior_root, offset)" in MAIN
    assert "property_furniture_editor.clear_interior()" in MAIN


def test_editor_uses_server_persisted_layout_and_supported_asset_catalog():
    assert "ApiClient.fetch_property_furniture(_selected_property_id)" in EDITOR
    assert "ApiClient.place_property_furniture(_selected_property_id" in EDITOR
    assert "func fetch_property_furniture(" in API
    assert "func place_property_furniture(" in API
    assert (ROOT / "assets/models/user_pack/vinish_interior_furniture/chairs/wingback-chair.glb").is_file()
    assert (ROOT / "assets/models/user_pack/vinish_interior_furniture/sofas/corner-sofa.glb").is_file()
    assert (ROOT / "assets/models/user_pack/vinish_interior_furniture/sofas/sofa-bed.glb").is_file()
    assert '"chair"' in EDITOR and '"sofa"' in EDITOR and '"bed"' in EDITOR
    assert "func _spawn_saved_item(" in EDITOR
    assert "wise_city_property_furniture" in EDITOR


def test_property_selection_signal_is_emitted_from_owned_property_row():
    assert "signal property_selected(property_id: int)" in DASH
    assert "property_selected.emit(property_id)" in DASH


def test_backend_remains_authoritative_and_enforces_placement_limit():
    start = BACKEND.index('def place_furniture(')
    end = BACKEND.find('\n@app.', start)
    source = BACKEND[start:end]
    assert "prop.owner_account_id!=account.id" in source
    assert "if len(rows)>=40" in source
    assert 'raise HTTPException(400,"Furniture item unavailable")' in source
    assert "prop.owner_account_id!=account.id" in source
