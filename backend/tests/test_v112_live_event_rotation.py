from datetime import date, datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import v96_live_events as live


def _scheduled(day: date, event_key: str) -> dict:
    matches = [
        item for item in live.events_for_day(day)
        if item["event_key"] == event_key
    ]
    assert len(matches) == 1
    return matches[0]


def test_v112_adds_distinct_missions_for_all_four_factions_and_two_public_groups():
    cases = [
        (date(2027, 1, 4), "police_city_patrol", "19:30", "police"),
        (date(2026, 12, 29), "army_supply_escort", "21:00", "army"),
        (date(2027, 1, 1), "guard_motorcade", "21:00", "republican_guard"),
        (date(2027, 1, 3), "ems_emergency_response", "18:30", "ems"),
    ]
    for day, event_key, start, faction in cases:
        event = _scheduled(day, event_key)
        assert event["start"] == start
        assert event["category"] == "faction"
        assert event["eligible_factions"] == [faction]
        assert event["min_level"] == 11
        assert event["mission_reward"] is True
        assert event["attendance_reward"] is False
        assert len(event["mission_objectives"]) == 3

    gang = _scheduled(date(2026, 12, 31), "gang_smuggling_relay")
    public = _scheduled(date(2027, 1, 3), "city_treasure_trail")
    assert gang["category"] == "gang" and gang["min_participants"] == 2
    assert gang["start"] == "21:30" and len(gang["mission_objectives"]) == 3
    assert public["category"] == "public" and public["start"] == "21:00"
    assert public["min_participants"] == 1 and len(public["mission_objectives"]) == 3


def test_v112_weekly_schedule_has_no_overlap_with_race_or_existing_major_events():
    schedule = live.weekly_schedule(datetime(2026, 12, 31, 12, 0, tzinfo=live.GAME_TIMEZONE))
    by_day = {}
    for item in schedule["events"]:
        by_day.setdefault(item["event_date"], []).append(item)

    for day_events in by_day.values():
        ordered = sorted(day_events, key=lambda item: item["start_unix"])
        assert [item["start_unix"] for item in day_events] == [
            item["start_unix"] for item in ordered
        ]
        for current, following in zip(ordered, ordered[1:]):
            assert current["end_unix"] <= following["start_unix"], (
                current["event_key"], following["event_key"]
            )

    assert len([
        item for item in by_day["2027-01-01"]
        if item["event_key"] == "city_championship"
    ]) == 1
    assert any(item["event_key"] == "guard_motorcade" for item in by_day["2027-01-01"])
    assert any(item["event_key"] == "diamond_facility" for item in by_day["2027-01-02"])
    assert any(item["event_key"] == "ems_emergency_response" for item in by_day["2027-01-03"])
    assert any(item["event_key"] == "city_supply_convoy" for item in by_day["2027-01-03"])
    assert any(item["event_key"] == "city_treasure_trail" for item in by_day["2027-01-03"])


def test_v112_mission_routes_have_three_grounded_server_checked_stages():
    days = [
        date(2026, 12, 29), date(2026, 12, 31),
        date(2027, 1, 1), date(2027, 1, 3), date(2027, 1, 4),
    ]
    for day in days:
        for item in live.events_for_day(day):
            if item["event_key"] not in {
                "police_city_patrol", "army_supply_escort", "guard_motorcade",
                "ems_emergency_response", "gang_smuggling_relay", "city_treasure_trail",
            }:
                continue
            stages = item["mission_objectives"]
            assert len(stages) == 3
            for stage in stages:
                assert stage["radius"] > 0
                assert stage["minimum_travel_seconds"] > 0
                assert all(key in stage for key in ("x", "y", "z", "key"))


def test_v112_single_faction_operations_reject_other_factions(monkeypatch):
    monkeypatch.setattr(live, "FactionMembershipModel", object())

    class FakeDb:
        def get(self, _model, _account_id):
            return SimpleNamespace(faction_id="army", on_duty=True)

    allowed = {
        "category": "faction",
        "eligible_factions": ["army"],
        "faction_label_ar": "الجيش",
    }
    rejected = {
        "category": "faction",
        "eligible_factions": ["police"],
        "faction_label_ar": "الشرطة",
    }
    assert live._event_identity(FakeDb(), None, allowed, 77)["faction_id"] == "army"
    with pytest.raises(HTTPException) as exc:
        live._event_identity(FakeDb(), None, rejected, 77)
    assert exc.value.status_code == 403
    assert "الشرطة" in str(exc.value.detail)

