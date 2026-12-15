from datetime import datetime, timezone, timedelta

from app.v56_weekly_race_schedule import weekly_race_schedule, GAME_TIMEZONE


def test_friday_race_is_scheduled_for_20_and_reminder_one_hour_before():
    friday = datetime(2026, 12, 4, 18, 59, tzinfo=timezone.utc)  # 19:59 game time
    schedule = weekly_race_schedule(friday)
    start = datetime.fromisoformat(schedule["race_start"])
    reminder = datetime.fromisoformat(schedule["reminder_at"])
    assert start.weekday() == 4
    assert (start.hour, start.minute) == (20, 0)
    assert reminder == start - timedelta(hours=1)
    assert schedule["reminder_due"] is True
    assert schedule["event_window"] is False


def test_after_friday_event_window_next_occurrence_is_next_friday():
    after_start = datetime(2026, 12, 4, 21, 5, tzinfo=timezone.utc)  # 22:05 game time
    schedule = weekly_race_schedule(after_start)
    start = datetime.fromisoformat(schedule["race_start"])
    assert start.date().isoformat() == "2026-12-11"
    assert (start.hour, start.minute) == (20, 0)
    assert schedule["event_window"] is False


def test_race_event_window_is_two_hours():
    inside = datetime(2026, 12, 4, 19, 30, tzinfo=timezone.utc)  # 20:30 game time
    schedule = weekly_race_schedule(inside)
    assert schedule["event_window"] is True
    assert schedule["weekday"] == "Friday"
    assert schedule["hour"] == "20:00"
