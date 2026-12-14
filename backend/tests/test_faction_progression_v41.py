"""V41 faction rank catalog and legacy rank mapping tests."""
from app.faction_progression_v41 import RANKS, rank_payload


def test_each_core_faction_has_fourteen_named_ranks():
    assert set(RANKS) == {"police", "army", "republican_guard", "ems"}
    assert all(len(ranks) == 14 for ranks in RANKS.values())
    assert all(all(isinstance(name, str) and name for name in ranks) for ranks in RANKS.values())


def test_legacy_one_based_membership_maps_to_zero_based_display_rank():
    assert rank_payload("police", 1) == {"rank_number": 0, "rank_name": "متدرب"}
    assert rank_payload("police", 14) == {"rank_number": 13, "rank_name": "رئيس الشرطة"}


def test_legacy_rank_values_outside_catalog_are_safely_clamped():
    assert rank_payload("army", 0)["rank_number"] == 0
    assert rank_payload("republican_guard", 99)["rank_number"] == 13


def test_medical_rank_nine_uses_professional_title():
    assert rank_payload("ems", 10) == {"rank_number": 9, "rank_name": "استشاري أول"}
