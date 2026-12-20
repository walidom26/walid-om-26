"""Regression tests for the canonical zero-based faction rank contract."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
FACTION_DATA = (ROOT / "scripts/factions/faction_data.gd").read_text(encoding="utf-8")
PERMISSION_MANAGER = (ROOT / "scripts/systems/permission_manager.gd").read_text(encoding="utf-8")
PROGRESSION = json.loads(
    (ROOT / "assets/catalogs/faction_progression_dashboard.v1.json").read_text(encoding="utf-8")
)


def test_shared_rank_maximum_matches_canonical_catalog():
    assert PROGRESSION["rank_catalog"]["range"] == [0, 13]
    assert "const MAX_RANK := 13" in FACTION_DATA


def test_rank_zero_site_access_is_preserved_for_approved_members():
    assert re.search(r'"guard_site"\s*:\s*0', FACTION_DATA)
    assert re.search(r'"army_base"\s*:\s*0', FACTION_DATA)
    assert re.search(r'"ems_duty"\s*:\s*0', FACTION_DATA)
    assert "PERMISSION_MIN_RANK.get(permission_key, 0)" in FACTION_DATA


def test_permission_hint_does_not_raise_rank_zero_to_rank_one():
    assert "clampi(required, 0, FACTION_DATA_SCRIPT.MAX_RANK)" in PERMISSION_MANAGER
    assert "clampi(required, 1, FACTION_DATA_SCRIPT.MAX_RANK)" not in PERMISSION_MANAGER


def test_client_permission_manager_remains_hint_only():
    assert "Every gameplay action must still be validated by the API." in PERMISSION_MANAGER

def test_guard_headquarters_zone_minimums_match_rank_authority():
    guard_hq = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")
    assert "var minimum_rank := 0" in guard_hq
    assert '"missions":' in guard_hq and 'permission_key = "guard_site"; minimum_rank = 3' in guard_hq
    assert '"records":' in guard_hq and 'permission_key = "guard_site"; minimum_rank = 5' in guard_hq

def test_interaction_zone_catalog_preserves_rank_zero_and_canonical_maximum():
    zones = (ROOT / "scripts/systems/interaction_zone_catalog.gd").read_text(encoding="utf-8")
    assert '"permission":"guard_site","rank":0' in zones
    assert '"permission":"army_base","rank":0' in zones
    assert '"permission":"ems_duty","rank":0' in zones
    assert "clampi(minimum_rank, 0, FACTION_DATA_SCRIPT.MAX_RANK)" in zones
    assert "clampi(minimum_rank, 1, 14)" not in zones

def test_legacy_faction_rank_endpoints_receive_zero_based_public_rank_translation():
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    assert 'rank < 0 or rank > 13' in api
    assert '"rank":rank + 1' in api
    assert 'rank < 1 or rank > 20' not in api
    assert 'rank < 1 or rank > 18' not in api
    assert "Public/gameplay ranks are zero-based" in api
    assert "public rank 0..13" in api


def test_default_permission_hint_does_not_silently_exclude_rank_zero_members():
    assert "func can_access_zone(required_faction: String, minimum_rank: int = 0" in PERMISSION_MANAGER

def test_leadership_rank_selector_includes_public_rank_zero_and_stays_below_leader():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "rank_input.min_value = 0" in main
    assert "rank_input.max_value = clampi(faction_rank - 2, 0, 13)" in main
    assert "rank_input.value = clampi(faction_rank - 2, 0, 13)" in main
    assert "rank_input.min_value = 1" not in main
