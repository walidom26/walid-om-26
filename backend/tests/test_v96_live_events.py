from datetime import date, datetime
from fastapi import HTTPException

from app.v96_live_events import (
    GAME_TIMEZONE,
    DAILY_EVENT_REWARD_CAP,
    MICRO_EVENTS,
    events_for_day,
    event_for_occurrence,
    micro_event_for_day,
    weekly_schedule,
)


def test_diamond_facility_is_scheduled_twice_weekly():
    schedule = weekly_schedule(datetime(2026, 12, 31, 12, 0, tzinfo=GAME_TIMEZONE))
    diamond = [event for event in schedule["events"] if event["event_key"] == "diamond_facility"]
    assert [event["event_date"] for event in diamond] == ["2027-01-02", "2027-01-06"]
    assert all(event["start"] == "21:00" for event in diamond)
    assert all(event["duration_minutes"] == 60 for event in diamond)
    assert all(event["attendance_reward"] is False for event in diamond)


def test_existing_race_days_are_referenced_not_duplicated():
    for day in (date(2026, 12, 29), date(2027, 1, 1)):
        race = [event for event in events_for_day(day) if event["event_key"] == "city_championship"]
        assert len(race) == 1
        assert race[0]["external_system"] == "v56_weekly_race"
        assert race[0]["attendance_reward"] is False


def test_daily_micro_events_rotate_without_adjacent_repetition():
    days = [date(2026, 12, 20) + __import__("datetime").timedelta(days=i) for i in range(7)]
    selected = [micro_event_for_day(day)["event_key"] for day in days]
    assert len(set(selected)) == len(MICRO_EVENTS)
    assert len(MICRO_EVENTS) >= 7


def test_event_instances_reject_unscheduled_weekdays():
    try:
        event_for_occurrence("diamond_facility", "2026-12-31")  # Thursday
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("Diamond Facility must not be scheduled on Thursday")


def test_event_board_uses_game_clock_and_has_non_compulsive_reward_limits():
    schedule = weekly_schedule(datetime(2026, 12, 31, 12, 0, tzinfo=GAME_TIMEZONE))
    assert schedule["timezone_policy"] == "Africa/Algiers"
    assert schedule["clock_label"] == "توقيت اللعبة"
    assert schedule["engagement_policy"]["no_streak_penalty"] is True
    assert schedule["engagement_policy"]["no_energy_refill_sales"] is True
    assert DAILY_EVENT_REWARD_CAP == 3
