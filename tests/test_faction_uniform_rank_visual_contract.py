from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = (ROOT / "scripts/systems/faction_uniform_registry.gd").read_text(encoding="utf-8")
VISUAL = (ROOT / "scripts/character_visual.gd").read_text(encoding="utf-8")


def test_all_official_factions_have_ranked_uniform_profiles():
    for faction in ("police", "army", "ems", "republican_guard"):
        assert f'"{faction}"' in REGISTRY
    assert "RANK_TITLES" in REGISTRY
    assert "rank_title_for" in REGISTRY


def test_rank_insignia_has_three_distinct_progression_families():
    assert '"chevron"' in REGISTRY
    assert '"bar"' in REGISTRY
    assert '"star"' in REGISTRY
    assert "rank_mark_count" in REGISTRY


def test_mission_profiles_change_uniform_material_and_equipment():
    for profile in ("field", "operations", "ceremonial", "ambulance", "close_protection"):
        assert f'"{profile}"' in REGISTRY
    assert "PROFILE_STYLE" in REGISTRY


def test_runtime_visual_builds_rank_marks_on_both_shoulders():
    assert '["L_Upperarm", "R_Upperarm"]' in VISUAL
    assert "_build_official_rank_marks" in VISUAL
    assert "RankChevronL_" in VISUAL
    assert "RankBar_" in VISUAL
    assert "RankStar_" in VISUAL


def test_visual_registry_remains_presentation_only():
    assert "Membership, rank, unit and duty state are server-issued" in REGISTRY

def test_rank_titles_match_the_canonical_faction_progression_catalog():
    import json
    import re

    catalog = json.loads(
        (ROOT / "assets/catalogs/faction_progression_dashboard.v1.json").read_text(encoding="utf-8")
    )["rank_catalog"]["factions"]
    for faction in ("police", "army", "republican_guard", "ems"):
        match = re.search(rf'"{faction}": \[(.*?)\]', REGISTRY)
        assert match, f"missing {faction} rank title list"
        visual_titles = re.findall(r'"([^"]*)"', match.group(1))
        canonical_titles = [entry["name"] for entry in catalog[faction]["ranks"]]
        assert visual_titles == canonical_titles
