from datetime import datetime, timezone, timedelta
from pathlib import Path

from app.v56_weekly_race_schedule import (
    weekly_race_schedule,
    GAME_TIMEZONE,
    TOURNAMENT_ROUNDS,
    FINALIST_REWARD,
    PODIUM_REWARDS,
)


def test_tuesday_and_friday_races_use_game_clock_and_one_hundred_player_capacity():
    tuesday = weekly_race_schedule(datetime(2026, 12, 15, 18, 50, tzinfo=timezone.utc))
    friday = weekly_race_schedule(datetime(2026, 12, 18, 18, 50, tzinfo=timezone.utc))
    assert datetime.fromisoformat(tuesday["race_start"]).weekday() == 1
    assert datetime.fromisoformat(friday["race_start"]).weekday() == 4
    assert tuesday["hour"] == friday["hour"] == "20:00"
    assert tuesday["weekdays"] == ["Tuesday", "Friday"]
    assert friday["capacity"] == 100
    assert tuesday["recurrence"] == friday["recurrence"] == "twice_weekly"
    assert tuesday["entry_fee"] == friday["entry_fee"] == {"cash": 30_000, "currency": "USD"}
    from app.v56_weekly_race_schedule import ENTRY_FEE_CASH
    assert ENTRY_FEE_CASH == 30_000
    league = (Path(__file__).resolve().parents[1] / "app" / "v50_challenge_league.py").read_text(encoding="utf-8")
    assert "تحتاج إلى 30,000$ للتسجيل في سباق المدينة" in league


def test_live_race_start_gate_accepts_both_tuesday_and_friday():
    source = (Path(__file__).resolve().parents[1] / "app" / "v50_challenge_runs.py").read_text(encoding="utf-8")
    assert "game_now.weekday() not in (1, 4)" in source
    assert "الثلاثاء أو الجمعة" in source


def test_registration_opens_fifteen_minutes_before_race():
    before = weekly_race_schedule(datetime(2026, 12, 18, 18, 44, tzinfo=timezone.utc))
    during = weekly_race_schedule(datetime(2026, 12, 18, 18, 50, tzinfo=timezone.utc))
    start = datetime.fromisoformat(during["race_start"])
    registration = datetime.fromisoformat(during["registration_start"])
    assert registration == start - timedelta(minutes=15)
    assert before["registration_open"] is False
    assert during["registration_open"] is True


def test_schedule_exposes_only_game_time_label_not_location_timezone():
    schedule = weekly_race_schedule(datetime(2026, 12, 15, 18, 50, tzinfo=timezone.utc))
    assert schedule["clock_label"] == "توقيت اللعبة"
    assert "timezone" not in schedule
    assert "timezone_offset" not in schedule
    assert "Africa/Algiers" not in str(schedule)
    assert "بتوقيت اللعبة" in schedule["notice"]
    assert "الثلاثاء" in schedule["notice"] and "الجمعة" in schedule["notice"]


def test_round_progression_and_breaks_are_consistent():
    schedule = weekly_race_schedule(datetime(2026, 12, 15, 18, 50, tzinfo=timezone.utc))
    assert [r["entrants"] for r in TOURNAMENT_ROUNDS] == [100, 80, 50, 30, 20, 10]
    assert [r["qualifiers"] for r in TOURNAMENT_ROUNDS] == [80, 50, 30, 20, 10, 3]
    assert [r["eliminated"] for r in TOURNAMENT_ROUNDS] == [20, 30, 20, 10, 10, 7]
    assert schedule["round_end_rule"] == "end_when_qualifier_target_reached"
    assert schedule["round_break_minutes"] == 3


def test_exact_non_stacking_prizes():
    assert FINALIST_REWARD == {"usd": 100_000, "gold": 0}
    assert PODIUM_REWARDS == {
        "1": {"usd": 800_000, "gold": 30},
        "2": {"usd": 500_000, "gold": 20},
        "3": {"usd": 300_000, "gold": 10},
    }


def test_race_awards_accept_tuesday_and_friday():
    source = (Path(__file__).resolve().parents[1] / "app" / "v57_economy_and_race_prizes.py").read_text(encoding="utf-8")
    assert "if local_start.weekday() not in (1, 4)" in source
    assert "نافذة سباق الثلاثاء أو الجمعة" in source
