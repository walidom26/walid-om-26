"""V89 survival needs HUD presentation and single-source-of-truth contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
HUD = (ROOT / "scripts" / "systems" / "survival_needs_hud.gd").read_text(encoding="utf-8")
VITALS = (ROOT / "scripts" / "systems" / "vitals_and_vehicle_system.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_survival_hud_is_attached_to_the_live_game_scene():
    assert 'const SURVIVAL_NEEDS_HUD = preload("res://scripts/systems/survival_needs_hud.gd")' in MAIN
    assert 'survival_needs_hud.name = "SurvivalNeedsHUD"' in MAIN
    assert "survival_needs_hud.configure(self)" in MAIN


def test_hud_subscribes_to_the_existing_authoritative_vitals_service():
    assert "VitalsVehicleSystem.vitals_changed.connect(_on_vitals_changed)" in HUD
    assert "func fetch_needs() -> Error:" in (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert "ApiClient.fetch_needs()" in VITALS
    assert 'if success and operation in ["character_create", "character_select"]:' in VITALS
    assert "if not ApiClient.access_token.is_empty():" in VITALS
    assert 'if success and operation in ["login", "register"]:' not in VITALS
    assert 'if operation in ["needs", "use_item"]:' in VITALS
    assert "ApiClient.fetch_needs()" not in HUD


def test_vitals_service_refreshes_from_server_and_consumption_updates_the_same_snapshot():
    assert "The backend owns needs decay" in VITALS
    assert "apply_server_vitals(payload)" in VITALS
    assert "def _decayed_needs(hunger: int, thirst: int, last_update: int, now: int)" in BACKEND
    assert "hunger, thirst = _decayed_needs(row.hunger, row.thirst, row.last_update, now)" in BACKEND


def test_hud_displays_bounded_hunger_and_thirst_without_client_authority():
    assert 'title.text = "احتياجات الشخصية"' in HUD
    assert "_hunger_bar.value = safe_hunger" in HUD
    assert "_thirst_bar.value = safe_thirst" in HUD
    assert "clampi(int(snapshot.get(\"hunger\", 100)), 0, 100)" in HUD
    assert "clampi(int(snapshot.get(\"thirst\", 100)), 0, 100)" in HUD
    assert 'if safe_hunger <= 20 or safe_thirst <= 20:' in HUD

def test_needs_panel_uses_responsive_top_right_anchors_not_cached_viewport_coordinates():
    assert "panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)" in HUD
    assert "panel.offset_left = -184.0" in HUD
    assert "panel.offset_right = -12.0" in HUD
    assert "panel.position = Vector2(maxf(8.0, get_viewport().get_visible_rect().size.x - 184.0), 76.0)" not in HUD


def test_needs_hud_reserves_top_safe_spacing_and_never_blocks_gameplay_input():
    assert "root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)" in HUD
    assert "root.mouse_filter = Control.MOUSE_FILTER_IGNORE" in HUD
    assert "panel.offset_top = 76.0" in HUD
    assert "panel.mouse_filter = Control.MOUSE_FILTER_IGNORE" in HUD
    assert "panel.offset_bottom = 172.0" in HUD
