"""V56 fixed weekly race schedule using the game's UTC+01:00 clock."""
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI

GAME_TIMEZONE = timezone(timedelta(hours=1))
RACE_WEEKDAY = 4  # datetime.weekday(): Monday=0, Friday=4
RACE_HOUR = 20


def weekly_race_schedule(now: datetime | None = None) -> dict:
    current = (now or datetime.now(timezone.utc)).astimezone(GAME_TIMEZONE)
    days_until_friday = (RACE_WEEKDAY - current.weekday()) % 7
    start = current.replace(hour=RACE_HOUR, minute=0, second=0, microsecond=0)
    if days_until_friday:
        start += timedelta(days=days_until_friday)
    elif current >= start + timedelta(hours=2):
        # Keep the current Friday's start while the two-hour event is live;
        # only roll forward after the event window has ended.
        start += timedelta(days=7)

    reminder_at = start - timedelta(hours=1)
    end = start + timedelta(hours=2)
    return {
        "timezone_offset": "+01:00",
        "game_time": current.isoformat(),
        "race_start": start.isoformat(),
        "race_start_unix": int(start.timestamp()),
        "reminder_at": reminder_at.isoformat(),
        "reminder_at_unix": int(reminder_at.timestamp()),
        "reminder_due": reminder_at <= current < start,
        "event_window": start <= current < end,
        "recurrence": "weekly",
        "weekday": "Friday",
        "hour": "20:00",
        "duration_hours": 2,
        "notice": "موعد أسبوعي ثابت حسب ساعة اللعبة؛ يجب أن يبقى العميل متصلاً لاستلام التنبيه داخل اللعبة."
    }


def register_v56_weekly_race(app: FastAPI) -> None:
    @app.get("/v56/weekly-race/schedule")
    def v56_weekly_race_schedule():
        return weekly_race_schedule()
