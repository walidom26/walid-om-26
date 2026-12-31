"""V41 faction rank catalog and legacy rank mapping tests."""
from app.faction_progression_v41 import RANKS, rank_payload, rank_thresholds_for_faction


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

import json


def test_rank_thresholds_require_fourteen_non_decreasing_integers():
    values = list(range(0, 1400, 100))
    config = json.dumps({"police": values})
    assert rank_thresholds_for_faction("police", config) == values
    assert rank_thresholds_for_faction("army", config) is None
    assert rank_thresholds_for_faction("police", "not-json") is None


def test_rank_thresholds_reject_wrong_length_booleans_decreases_and_duplicates():
    assert rank_thresholds_for_faction("ems", json.dumps({"ems": [0, 100]})) is None
    assert rank_thresholds_for_faction("ems", json.dumps({"ems": [0, True] + [200] * 12})) is None
    assert rank_thresholds_for_faction("ems", json.dumps({"ems": [0, 200, 100] + [300] * 11})) is None
    assert rank_thresholds_for_faction("ems", json.dumps({"ems": [0, 100, 100] + [200] * 11})) is None


from app.faction_progression_v41 import faction_roster_summary


def test_v110_roster_summary_counts_duty_discipline_and_rank_distribution():
    roster = [
        {"rank_number": 0, "online": True, "on_duty": True, "reprimands": 1},
        {"rank_number": 0, "online": False, "on_duty": False, "reprimands": 0},
        {"rank_number": 3, "online": True, "on_duty": True, "reprimands": 2},
    ]
    result = faction_roster_summary(roster, "police")
    assert result["members"] == 3
    assert result["online"] == 2 and result["offline"] == 1
    assert result["on_duty"] == 2 and result["off_duty"] == 1
    assert result["reprimands"] == 3
    assert result["rank_distribution"] == [
        {"rank_number": 0, "rank_name": "متدرب", "members": 2},
        {"rank_number": 3, "rank_name": "ضابط شرطة ثانٍ", "members": 1},
    ]


def test_v110_roster_summary_is_independent_of_filtered_member_page():
    full_roster = [
        {"rank_number": 0, "online": True, "on_duty": True, "reprimands": 0},
        {"rank_number": 1, "online": False, "on_duty": False, "reprimands": 1},
        {"rank_number": 2, "online": True, "on_duty": False, "reprimands": 0},
    ]
    full = faction_roster_summary(full_roster, "army")
    filtered_page = faction_roster_summary([full_roster[0]], "army")
    assert full["members"] == 3
    assert full["online"] == 2
    assert full["on_duty"] == 1
    assert full["reprimands"] == 1
    assert filtered_page["members"] == 1
    assert full["members"] != filtered_page["members"]


def test_v110_roster_summary_empty_roster_is_zeroed():
    result = faction_roster_summary([], "ems")
    assert result == {
        "members": 0, "online": 0, "offline": 0, "on_duty": 0, "off_duty": 0,
        "reprimands": 0, "rank_distribution": [],
    }
