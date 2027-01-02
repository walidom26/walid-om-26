"""Regression contracts for the active faction and gang authority layers.

These are source-level guards only. They complement, and never replace, the
backend API, SQLite/PostgreSQL concurrency, Godot runtime and Android gates.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend" / "app"


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_gang_headquarters_are_six_by_six_and_overflow_fails_closed():
    module = ast.parse(source("backend/app/v73_gang_headquarters.py"))
    constants = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in module.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in {"HQ_COUNT", "ROOMS_PER_HQ"}
    }
    assert constants == {"HQ_COUNT": 6, "ROOMS_PER_HQ": 6}
    text = source("backend/app/v73_gang_headquarters.py")
    assert "UNIQUE(hq_no, room_no)" in text
    assert "for hq in range(1, HQ_COUNT + 1)" in text
    assert "for room in range(1, ROOMS_PER_HQ + 1)" in text
    assert "All 36 private gang rooms are assigned" in text
    assert "ON CONFLICT DO NOTHING RETURNING hq_no,room_no" in text


def test_hq_entry_session_is_bound_to_live_membership_generation():
    text = source("backend/app/v85_gang_hq_sessions.py")
    assert "membership_generation" in text
    assert "expires_at" in text
    assert "status='active'" in text
    assert "v24_gang_members" in text
    assert "revoke" in text.lower() or "revoked" in text.lower()
    main = source("backend/app/main.py")
    assert "register_v85_gang_hq_sessions(app" in main


def test_property_gang_facilities_require_owner_consent_and_audited_access():
    text = source("backend/app/v84_gang_facilities.py")
    assert "status='pending'" in text
    assert "status='active'" in text
    assert "owner_still_valid" in text
    assert "v84_facility_access_log" in text
    assert "Only gang leader or deputy may approve a facility" in text
    main = source("backend/app/main.py")
    assert "register_v84_property_gang_facilities(app" in main


def test_faction_rank_catalog_has_four_canonical_fourteen_rank_ladders():
    module = ast.parse(source("backend/app/faction_progression_v41.py"))
    ranks = None
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "RANKS"
            for target in node.targets
        ):
            ranks = ast.literal_eval(node.value)
            break
    assert ranks is not None
    assert set(ranks) == {"police", "army", "republican_guard", "ems"}
    assert all(len(names) == 14 for names in ranks.values())


def test_v27_uses_canonical_ranks_before_legacy_fallbacks():
    text = source("backend/app/factions_v27.py")
    assert "from app.faction_progression_v41 import RANKS as CANONICAL_FACTION_RANKS" in text
    assert "CANONICAL_FACTION_RANKS.get(actor.faction_id" in text
    assert "CANONICAL_FACTION_RANKS.get(faction_id" in text


def test_active_authority_layers_are_wired_in_main():
    main = source("backend/app/main.py")
    for marker in (
        "register_v40(app",
        "register_v41(app",
        "register_v73_gang_hq(app",
        "register_v84_property_gang_facilities(app",
        "register_v85_gang_hq_sessions(app",
    ):
        assert marker in main
