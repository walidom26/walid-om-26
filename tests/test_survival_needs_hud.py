"""V89 survival needs HUD integration and server-authority contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
HUD = (ROOT / "scripts" / "systems" / "survival_needs_hud.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_survival_hud_is_attached_to_the_live_game_scene():
    assert 'const SURVIVAL_NEEDS_HUD = preload("res://scripts/systems/survival_needs_hud.gd")' in MAIN
    assert 'survival_needs_hud.name = "SurvivalNeedsHUD"' in MAIN
    assert "survival_needs_hud.configure(self)" in MAIN


def test_hud_reads_server_needs_and_refreshes_at_a_mobile_safe_interval():
    assert "func fetch_needs() -> Error:" in API
    assert '"/needs"' in API
    assert "REFRESH_INTERVAL := 60.0" in HUD
    assert "RETRY_INTERVAL := 15.0" in HUD
    assert "ApiClient.fetch_needs()" in HUD
    assert "ApiClient.has_authenticated_session()" in HUD


def test_hud_displays_bounded_hunger_and_thirst_without_client_authority():
    assert 'title.text = "احتياجات الشخصية"' in HUD
    assert "_hunger_bar.value = safe_hunger" in HUD
    assert "_thirst_bar.value = safe_thirst" in HUD
    assert "clampi(hunger, 0, 100)" in HUD
    assert "clampi(thirst, 0, 100)" in HUD
    assert 'elif operation == "use_item" and success:' in HUD
    assert 'return {"hunger":max(0,row.hunger-decay),"thirst":max(0,row.thirst-decay*2)}' in BACKEND
