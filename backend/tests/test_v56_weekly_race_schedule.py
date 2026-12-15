from datetime import datetime, timezone, timedelta

from app.v56_weekly_race_schedule import (
    weekly_race_schedule,
    GAME_TIMEZONE,
    TOURNAMENT_ROUNDS,
    FINALIST_REWARD,
    PODIUM_REWARDS,
)


def test_friday_registration_opens_15_minutes_before_start():
    before_registration = datetime(2026, 12, 4, 18, 44, tzinfo=timezone.utc)
    during_registration = datetime(2026, 12, 4, 18, 50, tzinfo=timezone.utc)
    before = weekly_race_schedule(before_registration)
    during = weekly_race_schedule(during_registration)
    start = datetime.fromisoformat(during["race_start"])
    registration = datetime.fromisoformat(during["registration_start"])
    assert start.weekday() == 4
    assert (start.hour, start.minute) == (20, 0)
    assert registration == start - timedelta(minutes=15)
    assert before["registration_open"] is False
    assert during["registration_open"] is True
    assert during["registration_minutes"] == 15


def test_championship_rounds_and_qualifier_counts_are_consistent():
    assert [r["entrants"] for r in TOURNAMENT_ROUNDS] == [100, 80, 50, 30, 20, 10]
    assert [r["qualifiers"] for r in TOURNAMENT_ROUNDS] == [80, 50, 30, 20, 10, 3]
    assert [r["eliminated"] for r in TOURNAMENT_ROUNDS] == [20, 30, 20, 10, 10, 7]
    for current, following in zip(TOURNAMENT_ROUNDS, TOURNAMENT_ROUNDS[1:]):
        assert current["qualifiers"] == following["entrants"]


def test_rounds_end_on_qualifier_target_and_have_three_minute_break():
    schedule = weekly_race_schedule(datetime(2026, 12, 4, 18, 50, tzinfo=timezone.utc))
    assert schedule["round_end_rule"] == "end_when_qualifier_target_reached"
    assert schedule["round_break_minutes"] == 3


def test_finalist_and_podium_rewards_stack():
    assert FINALIST_REWARD == {"usd": 100_000, "gold": 2}
    assert PODIUM_REWARDS["1"] == {"usd": 1_000_000, "gold": 50}
    assert PODIUM_REWARDS["2"] == {"usd": 800_000, "gold": 30}
    assert PODIUM_REWARDS["3"] == {"usd": 500_000, "gold": 10}


def test_friday_championship_has_no_fixed_two_hour_cutoff():
    late_friday = datetime(2026, 12, 4, 22, 30, tzinfo=timezone.utc)  # 23:30 game time
    schedule = weekly_race_schedule(late_friday)
    start = datetime.fromisoformat(schedule["race_start"])
    assert start.date().isoformat() == "2026-12-04"
    assert (start.hour, start.minute) == (20, 0)
    assert schedule["event_window"] is True


def test_timezone_offset_is_game_clock_plus_one():
    now = datetime(2026, 12, 4, 18, 50, tzinfo=timezone.utc)
    schedule = weekly_race_schedule(now)
    assert schedule["timezone_offset"] == "+01:00"
