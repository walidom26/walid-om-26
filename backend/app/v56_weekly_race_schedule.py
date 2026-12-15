"""V56 weekly Friday elimination championship schedule and rules."""
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI

GAME_TIMEZONE = timezone(timedelta(hours=1))
RACE_WEEKDAY = 4  # Monday=0, Friday=4
RACE_HOUR = 20
REGISTRATION_MINUTES = 15
ROUND_BREAK_MINUTES = 3

# Each round ends as soon as the required number of finishers is reached.
# Remaining entrants are eliminated; no fixed round duration is imposed.
TOURNAMENT_ROUNDS = [
    {"round": 1, "name": "التصفيات الأولى", "entrants": 100, "qualifiers": 80, "eliminated": 20},
    {"round": 2, "name": "التصفيات الثانية", "entrants": 80, "qualifiers": 50, "eliminated": 30},
    {"round": 3, "name": "التصفيات الثالثة", "entrants": 50, "qualifiers": 30, "eliminated": 20},
    {"round": 4, "name": "نصف النهائي", "entrants": 30, "qualifiers": 20, "eliminated": 10},
    {"round": 5, "name": "ما قبل النهائي", "entrants": 20, "qualifiers": 10, "eliminated": 10},
    {"round": 6, "name": "النهائي الكبير", "entrants": 10, "qualifiers": 3, "eliminated": 7},
]

FINALIST_REWARD = {"usd": 100_000, "gold": 2}
PODIUM_REWARDS = {
    "1": {"usd": 1_000_000, "gold": 50},
    "2": {"usd": 800_000, "gold": 30},
    "3": {"usd": 500_000, "gold": 10},
}


def weekly_race_schedule(now: datetime | None = None) -> dict:
    current = (now or datetime.now(timezone.utc)).astimezone(GAME_TIMEZONE)
    days_until_friday = (RACE_WEEKDAY - current.weekday()) % 7
    start = current.replace(hour=RACE_HOUR, minute=0, second=0, microsecond=0)
    if days_until_friday:
        start += timedelta(days=days_until_friday)
    elif current >= start + timedelta(hours=2):
        # The championship is expected to finish dynamically; this two-hour
        # guard only prevents a stale Friday event from remaining current.
        start += timedelta(days=7)

    registration = start - timedelta(minutes=REGISTRATION_MINUTES)
    reminder_at = registration
    return {
        "timezone_offset": "+01:00",
        "game_time": current.isoformat(),
        "registration_start": registration.isoformat(),
        "registration_start_unix": int(registration.timestamp()),
        "registration_minutes": REGISTRATION_MINUTES,
        "race_start": start.isoformat(),
        "race_start_unix": int(start.timestamp()),
        "reminder_at": reminder_at.isoformat(),
        "reminder_at_unix": int(reminder_at.timestamp()),
        "reminder_due": reminder_at <= current < start,
        "registration_open": registration <= current < start,
        "event_window": start <= current,
        "recurrence": "weekly",
        "weekday": "Friday",
        "hour": "20:00",
        "round_break_minutes": ROUND_BREAK_MINUTES,
        "round_end_rule": "end_when_qualifier_target_reached",
        "rounds": TOURNAMENT_ROUNDS,
        "finalist_reward_each": FINALIST_REWARD,
        "podium_rewards": PODIUM_REWARDS,
        "prize_stacking": "finalists_receive_finalist_reward_in_addition_to_podium_reward",
        "notice": "يفتح التسجيل الجمعة 19:45 ويبدأ السباق 20:00. تنتهي كل جولة عند اكتمال عدد المتأهلين، ثم استراحة 3 دقائق."
    }


def register_v56_weekly_race(app: FastAPI) -> None:
    @app.get("/v56/weekly-race/schedule")
    def v56_weekly_race_schedule():
        return weekly_race_schedule()
