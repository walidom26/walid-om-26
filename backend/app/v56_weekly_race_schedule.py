"""Twice-weekly Tuesday and Friday championship schedule on the canonical WISE CITY game clock."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import FastAPI

# Internal conversion only. Player-facing payloads call this "توقيت اللعبة".
try:
    GAME_TIMEZONE = ZoneInfo("Africa/Algiers")
except ZoneInfoNotFoundError:
    GAME_TIMEZONE = timezone(timedelta(hours=1), name="game-clock")

RACE_WEEKDAYS = (1, 4)  # Tuesday and Friday; Monday=0
RACE_HOUR = 20
REGISTRATION_MINUTES = 15
ROUND_BREAK_MINUTES = 3
ENTRY_FEE_CASH = 30_000
TOURNAMENT_ROUNDS = [
    {"round": 1, "name": "التصفيات الأولى", "entrants": 100, "qualifiers": 80, "eliminated": 20},
    {"round": 2, "name": "التصفيات الثانية", "entrants": 80, "qualifiers": 50, "eliminated": 30},
    {"round": 3, "name": "التصفيات الثالثة", "entrants": 50, "qualifiers": 30, "eliminated": 20},
    {"round": 4, "name": "نصف النهائي", "entrants": 30, "qualifiers": 20, "eliminated": 10},
    {"round": 5, "name": "ما قبل النهائي", "entrants": 20, "qualifiers": 10, "eliminated": 10},
    {"round": 6, "name": "النهائي الكبير", "entrants": 10, "qualifiers": 3, "eliminated": 7},
]
FINALIST_REWARD = {"usd": 100_000, "gold": 0}
PODIUM_REWARDS = {
    "1": {"usd": 800_000, "gold": 30},
    "2": {"usd": 500_000, "gold": 20},
    "3": {"usd": 300_000, "gold": 10},
}

def next_race_start(now: datetime | None = None) -> datetime:
    current = (now or datetime.now(timezone.utc)).astimezone(GAME_TIMEZONE)
    candidates = []
    for weekday in RACE_WEEKDAYS:
        days = (weekday - current.weekday()) % 7
        candidate = current.replace(hour=RACE_HOUR, minute=0, second=0, microsecond=0) + timedelta(days=days)
        if candidate <= current:
            candidate += timedelta(days=7)
        candidates.append(candidate)
    return min(candidates)

def weekly_race_schedule(now: datetime | None = None) -> dict:
    current = (now or datetime.now(timezone.utc)).astimezone(GAME_TIMEZONE)
    start = next_race_start(current)
    registration = start - timedelta(minutes=REGISTRATION_MINUTES)
    weekday_name = start.strftime("%A")
    return {
        "clock_label": "توقيت اللعبة",
        "game_time": current.isoformat(),
        "registration_start": registration.isoformat(),
        "registration_start_unix": int(registration.timestamp()),
        "registration_minutes": REGISTRATION_MINUTES,
        "registration_open": registration <= current < start,
        "race_start": start.isoformat(),
        "race_start_unix": int(start.timestamp()),
        "seconds_until_start": max(0, int((start - current).total_seconds())),
        "weekday": weekday_name,
        "weekdays": ["Tuesday", "Friday"],
        "hour": "20:00",
        "capacity": 100,
        "recurrence": "twice_weekly",
        "entry_fee": {"cash": ENTRY_FEE_CASH, "currency": "USD"},
        "round_break_minutes": ROUND_BREAK_MINUTES,
        "round_end_rule": "end_when_qualifier_target_reached",
        "rounds": TOURNAMENT_ROUNDS,
        "finalist_reward_each": FINALIST_REWARD,
        "podium_rewards": PODIUM_REWARDS,
        "prize_stacking": "podium_places_1_to_3_only; places_4_to_10_receive_100000_usd",
        "notice": "يفتح التسجيل قبل السباق بـ15 دقيقة. الثلاثاء والجمعة الساعة 20:00 بتوقيت اللعبة."
    }

def register_v56_weekly_race(app: FastAPI) -> None:
    @app.get("/v56/weekly-race/schedule")
    def v56_weekly_race_schedule():
        return weekly_race_schedule()
