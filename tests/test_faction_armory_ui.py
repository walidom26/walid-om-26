"""Contracts for server-backed faction armory wiring and asset revocation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
ARMORY = (ROOT / "backend/app/faction_armory_v68.py").read_text(encoding="utf-8")
COMMAND = (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
PANEL = (ROOT / "scripts/ui/faction_armory_panel.gd").read_text(encoding="utf-8")
WORLD = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
GUARD = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")


def test_armory_routes_are_registered_and_use_serialized_writes():
    assert "register_v68_armory(app" in MAIN
    assert '"serialized_write_db_dep": serialized_write_db_dep' in MAIN
    assert '@app.get("/factions/armory")' in ARMORY
    assert '@app.post("/factions/armory/collect-all")' in ARMORY
    assert "db=Depends(write_db_dep)" in ARMORY
    assert "membership_or_403(db, account.id, lock=True)" in ARMORY
    assert "member_query.with_for_update()" in ARMORY


def test_armory_requires_membership_and_active_duty_and_has_independent_cooldowns():
    assert "member.faction_id not in FACTIONS" in ARMORY
    assert "if not member.on_duty:" in ARMORY
    assert 'member.faction_id == "republican_guard" and int(member.rank or 1) < 5' in ARMORY
    assert "uq_faction_armory_cooldown" in ARMORY
    assert "cooldown.ready_at > now" in ARMORY
    assert "asset.quantity += supply[\"qty\"]" in ARMORY


def test_armory_is_cumulative_and_personal_store_items_are_not_revoked():
    assert "unlimited_accumulation" in ARMORY
    assert "store_purchases_are_separate" in ARMORY
    assert "revoke_faction_assets" in ARMORY
    assert "revoke_faction_armory_assets(db, target_account_id, target.faction_id)" in MAIN
    assert "revoke_faction_armory_assets(db, target_account.id, old_faction)" in COMMAND
    assert "revoke_faction_armory_assets(db, account.id, member.faction_id)" in COMMAND


def test_single_collect_all_button_uses_authoritative_api():
    assert 'func collect_all_faction_armory() -> Error:' in API
    assert '"/factions/armory/collect-all"' in API
    assert 'ApiClient.collect_all_faction_armory()' in PANEL
    assert 'جمع كل الذخيرة والعتاد الجاهز' in PANEL
    assert 'handle_api_result(operation: String, success: bool, payload: Dictionary)' in PANEL


def test_police_and_army_physical_armories_open_the_same_faction_aware_panel():
    assert 'faction_armory_panel.call("open_for_faction", "police")' in WORLD
    assert 'faction_armory_panel.call("open_for_faction", "army")' in WORLD
    assert 'faction_armory_panel.call("open_for_faction", "republican_guard")' in WORLD
    assert "FactionArmoryPanel" in WORLD
    assert "faction_armory_panel.call(\"handle_api_result\"" in WORLD


def test_republican_guard_has_a_physical_rank_gated_armory_marker():
    assert '"مستودع العتاد الرسمي — جمع العهدة","armory"' in GUARD
    assert '"armory":' in GUARD
    assert 'permission_key = "guard_armory"; minimum_rank = 4' in GUARD


def test_army_legacy_arsenal_remains_available_alongside_cumulative_collection():
    assert "legacy_army_button" in PANEL
    assert 'game_root.call("_show_army_armory_window")' in PANEL


def test_faction_armory_accepts_both_physical_and_catalog_action_keys():
    assert '"armory", "police_armory"' in WORLD
    assert '"armory", "army_armory"' in WORLD
    assert '"armory", "guard_armory"' in WORLD
