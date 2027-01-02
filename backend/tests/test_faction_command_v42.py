import json
from pathlib import Path

from app.faction_command_v42 import allowed_member_actions, can_manage_rank, canonical_rank


def test_legacy_rank_is_exposed_as_zero_based():
    assert canonical_rank(1) == 0
    assert canonical_rank(14) == 13
    assert canonical_rank(18) == 13


def test_commander_and_deputy_hierarchy():
    assert can_manage_rank(13, 12)
    assert can_manage_rank(13, 0)
    assert not can_manage_rank(13, 13)
    assert can_manage_rank(12, 10)
    assert can_manage_rank(12, 0)
    assert not can_manage_rank(12, 11)
    assert can_manage_rank(11, 10)
    assert not can_manage_rank(11, 11)


def test_rank_ten_can_add_expel_and_reprimand_but_not_promote():
    assert allowed_member_actions(10, 9) == ["reprimand", "resign", "expel", "expel_permanent"]
    assert allowed_member_actions(10, 10) == []
    assert allowed_member_actions(10, 11) == []


def test_rank_nine_can_only_reprimand_lower_members():
    assert allowed_member_actions(9, 8) == ["reprimand"]
    assert allowed_member_actions(9, 9) == []
    assert allowed_member_actions(9, 10) == []


def test_ranks_eleven_to_thirteen_have_expected_controls():
    assert allowed_member_actions(11, 10) == ["demote", "reprimand", "resign", "expel", "expel_permanent"]
    assert allowed_member_actions(12, 10) == ["demote", "reprimand", "resign", "expel", "expel_permanent"]
    assert allowed_member_actions(13, 12) == ["demote", "reprimand", "resign", "expel", "expel_permanent"]
    assert allowed_member_actions(13, 11) == ["promote", "demote", "reprimand", "resign", "expel", "expel_permanent"]


def test_rank_nine_and_ten_cannot_change_rank():
    assert can_manage_rank(10, 9)
    assert "promote" not in allowed_member_actions(10, 9)
    assert "demote" not in allowed_member_actions(9, 8)


def test_authority_catalog_matches_server_enforced_rank_limits():
    root = Path(__file__).resolve().parents[2]
    catalog = json.loads((root / "assets/catalogs/faction_rank_authority.v1.json").read_text(encoding="utf-8"))
    assert catalog["rank_model"]["minimum"] == 0
    assert catalog["rank_model"]["maximum"] == 13
    for faction_id in ("police", "army", "republican_guard", "ems"):
        ranks = catalog["rank_catalog"]["factions"][faction_id]["ranks"]
        assert [item["rank"] for item in ranks] == list(range(14))
    limits = catalog["rank_progression"]["promotion_limits"]
    assert limits["rank_13_commander"]["max_target_rank_before_promotion"] == 11
    assert limits["rank_13_commander"]["max_promoted_rank"] == 12
    for key in ("rank_12_deputy", "rank_11_deputy"):
        assert limits[key]["max_target_rank_before_promotion"] == 9
        assert limits[key]["max_promoted_rank"] == 10
    assert catalog["migration_blockers"] == []


def test_resignation_reason_schema_migration_imports_sqlalchemy_text():
    source = (Path(__file__).resolve().parents[1] / "app" / "faction_command_v42.py").read_text(encoding="utf-8")
    assert "from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table, func, inspect, select, text" in source
    assert 'conn.execute(text("""ALTER TABLE faction_resignation_intents' in source
