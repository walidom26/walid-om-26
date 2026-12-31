"""V96 live event circuit: server-timed rotations, faction/gang eligibility and verified attendance.

This module deliberately separates event attendance from mission completion. Attendance
can earn a modest participation reward; the Diamond Facility roster is only an assembly
record until its in-world heist objectives are implemented and verified.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import math
import secrets
import uuid
import time as clock

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError


try:
    GAME_TIMEZONE = ZoneInfo("Africa/Algiers")
except ZoneInfoNotFoundError:
    GAME_TIMEZONE = ZoneInfo("Etc/GMT-1")

FACTIONS = {"police", "army", "republican_guard", "ems"}
DIAMOND_REQUIRED_ACTIVITIES = {"industrial", "smuggling", "resources"}
DIAMOND_CORE_ROLES = {"scout", "technician", "assault", "driver"}
DIAMOND_ALL_ROLES = DIAMOND_CORE_ROLES | {"cargo_guard", "support"}
EVENT_ATTENDANCE_SECONDS = 240
CHECKIN_MIN_GAP_SECONDS = 20
CHECKIN_MAX_GAP_SECONDS = 90
CHECKIN_CREDIT_CAP_SECONDS = 45
DAILY_EVENT_REWARD_CAP = 3


# Coordinates are WISE CITY world coordinates, never real-world GPS coordinates.
VENUES = {
    "city_theatre": {"name": "مسرح وايز الوطني", "x": 62.0, "y": 0.0, "z": 14.0, "radius": 70.0},
    "commercial_dealership": {"name": "معرض وايز التجاري", "x": -420.0, "y": 0.0, "z": 360.0, "radius": 70.0},
    "luxury_dealership": {"name": "معرض وايز الفاخر", "x": 300.0, "y": 0.0, "z": 88.0, "radius": 65.0},
    "old_town": {"name": "المدينة القديمة", "x": -268.0, "y": 0.0, "z": 172.0, "radius": 70.0},
    "restaurant_row": {"name": "شارع المطاعم", "x": 150.0, "y": 0.0, "z": -100.0, "radius": 65.0},
    "amusement_island": {"name": "جزيرة الملاهي", "x": 1900.0, "y": 0.0, "z": 3885.0, "radius": 90.0},
    "harbor": {"name": "ميناء وايز", "x": -4200.0, "y": 0.0, "z": 120.0, "radius": 100.0},
    "diamond_facility": {"name": "منشأة وايز للأمن الدولي", "x": 3000.0, "y": 0.0, "z": -1640.0, "radius": 110.0},
    "government": {"name": "مركز العمليات الحكومية", "x": 900.0, "y": 0.0, "z": -800.0, "radius": 85.0},
    "industrial": {"name": "المنطقة الصناعية", "x": -4250.0, "y": 0.0, "z": -150.0, "radius": 100.0},
}

# Tue/Fri championship is an existing V56 system and is surfaced here, not duplicated.
WEEKLY_EVENTS = {
    0: {
        "event_key": "gang_supply_intercept",
        "title_ar": "مهمة إمدادات العصابة السرية",
        "category": "gang",
        "start": "21:00",
        "duration_minutes": 45,
        "venue": "harbor",
        "description_ar": "مهمة جماعية للعصابة: استلام شحنة مشفرة وفحصها وتسليمها عبر ثلاث نقاط ميدانية.",
        "min_level": 1,
        "attendance_reward": False,
        "mission_reward": True,
        "min_participants": 2,
        "max_participants": 8,
        "system_ref": "v96",
    },
    1: {
        "event_key": "city_championship",
        "title_ar": "بطولة سباقات المدينة",
        "category": "public",
        "start": "20:00",
        "duration_minutes": 45,
        "venue": "commercial_dealership",
        "description_ar": "البطولة الرسمية الثلاثاء والجمعة؛ التسجيل والنتائج يديرهما نظام السباقات V56.",
        "min_level": 1,
        "attendance_reward": False,
        "external_system": "v56_weekly_race",
    },
    2: {
        "event_key": "diamond_facility",
        "title_ar": "عملية منشأة الألماس الفاخرة",
        "category": "gang",
        "start": "21:00",
        "duration_minutes": 60,
        "venue": "diamond_facility",
        "description_ar": "عملية تسلل مشتركة إلى منشأة أمنية دولية؛ بطاقة وصول ورمز وخط ليزر وحقيبة ألماس ومخرجان للهروب.",
        "min_level": 1,
        "attendance_reward": False,
        "crew_min": 4,
        "crew_max": 8,
        "system_ref": "v96_diamond_roster",
    },
    3: {
        "event_key": "joint_faction_operations",
        "title_ar": "مناورة العمليات المشتركة",
        "category": "faction",
        "start": "20:30",
        "duration_minutes": 45,
        "venue": "government",
        "description_ar": "تجمع تنسيقي للشرطة والجيش والحرس الجمهوري والإسعاف؛ يتطلب الوجود في الخدمة.",
        "min_level": 1,
        "attendance_reward": False,
        "mission_reward": True,
        "system_ref": "v96",
    },
    4: {
        "event_key": "city_championship",
        "title_ar": "بطولة سباقات المدينة",
        "category": "public",
        "start": "20:00",
        "duration_minutes": 45,
        "venue": "commercial_dealership",
        "description_ar": "البطولة الرسمية الثلاثاء والجمعة؛ التسجيل والنتائج يديرهما نظام السباقات V56.",
        "min_level": 1,
        "attendance_reward": False,
        "external_system": "v56_weekly_race",
    },
    5: {
        "event_key": "diamond_facility",
        "title_ar": "عملية منشأة الألماس الفاخرة",
        "category": "gang",
        "start": "21:00",
        "duration_minutes": 60,
        "venue": "diamond_facility",
        "description_ar": "الموعد الثاني أسبوعياً؛ شحنة واحدة مشتركة لكل شارد، ويمكن اعتراض الحقيبة بعد إسقاطها.",
        "min_level": 1,
        "attendance_reward": False,
        "crew_min": 4,
        "crew_max": 8,
        "system_ref": "v96_diamond_roster",
    },
    6: {
        "event_key": "city_supply_convoy",
        "title_ar": "قافلة إمدادات المدينة",
        "category": "public",
        "start": "20:00",
        "duration_minutes": 45,
        "venue": "harbor",
        "description_ar": "فعالية مدنية جماعية مفتوحة للاعبين؛ لا تتطلب الانضمام إلى فصيل أو عصابة.",
        "min_level": 1,
        "attendance_reward": False,
        "mission_reward": True,
        "min_participants": 3,
        "max_participants": 40,
        "system_ref": "v96",
    },
}

# Rotating safe-zone micro-events make the daily board change without creating
# artificial login streak pressure or forcing players into combat.
MICRO_EVENTS = (
    {"event_key": "city_photo_meet", "title_ar": "لقاء مصوري المدينة", "category": "social",
     "venue": "city_theatre", "description_ar": "لقطة جماعية وتعارف في ساحة المسرح."},
    {"event_key": "luxury_auto_show", "title_ar": "استعراض المركبات الفاخرة", "category": "social",
     "venue": "luxury_dealership", "description_ar": "عرض مركبات اللاعبين وتبادل الخبرات حول التخصيص."},
    {"event_key": "old_town_discovery", "title_ar": "جولة اكتشاف المدينة القديمة", "category": "exploration",
     "venue": "old_town", "description_ar": "جولة استكشاف وتصوير في أزقة المدينة القديمة."},
    {"event_key": "food_street_gathering", "title_ar": "ملتقى شارع المطاعم", "category": "social",
     "venue": "restaurant_row", "description_ar": "لقاء اجتماعي قصير في شارع المطاعم."},
    {"event_key": "island_evening", "title_ar": "أمسية جزيرة الملاهي", "category": "social",
     "venue": "amusement_island", "description_ar": "نشاط اجتماعي هادئ في جزيرة الملاهي."},
    {"event_key": "harbor_logistics_meet", "title_ar": "ملتقى الخدمات اللوجستية", "category": "public",
     "venue": "commercial_dealership", "description_ar": "تجمع سائقي النقل والميكانيكيين وأصحاب الأعمال."},
    {"event_key": "industrial_safety_day", "title_ar": "يوم السلامة الصناعية", "category": "public",
     "venue": "industrial", "description_ar": "توعية وتجمع مهني في المنطقة الصناعية."},
)


MISSION_ROUTES = {
    "gang_supply_intercept": [
        {"key": "meet_contact", "title_ar": "مقابلة جهة الاتصال", "x": -4380.0, "y": 0.0, "z": -280.0, "radius": 28.0, "minimum_travel_seconds": 18},
        {"key": "inspect_cargo", "title_ar": "فحص الشحنة في الرصيف", "x": -4380.0, "y": 0.0, "z": 280.0, "radius": 28.0, "minimum_travel_seconds": 25},
        {"key": "deliver_supplies", "title_ar": "تسليم الإمدادات في مرآب الميناء", "x": -4050.0, "y": 0.0, "z": 600.0, "radius": 32.0, "minimum_travel_seconds": 20},
    ],
    "joint_faction_operations": [
        {"key": "command_briefing", "title_ar": "استلام خطة القيادة", "x": 900.0, "y": 0.0, "z": -800.0, "radius": 45.0, "minimum_travel_seconds": 10},
        {"key": "medical_coordination", "title_ar": "تنسيق الإسناد الطبي في المستشفى", "x": 14.0, "y": 0.0, "z": -14.0, "radius": 35.0, "minimum_travel_seconds": 25},
        {"key": "joint_debrief", "title_ar": "تسليم التقرير في ساحة المدينة", "x": 62.0, "y": 0.0, "z": 14.0, "radius": 45.0, "minimum_travel_seconds": 30},
    ],
    "city_supply_convoy": [
        {"key": "load_supplies", "title_ar": "تحميل الإمدادات من الميناء", "x": -4200.0, "y": 0.0, "z": 120.0, "radius": 42.0, "minimum_travel_seconds": 10},
        {"key": "city_checkpoint", "title_ar": "تأكيد المرور في ساحة المدينة", "x": 62.0, "y": 0.0, "z": 14.0, "radius": 45.0, "minimum_travel_seconds": 30},
        {"key": "distribute_supplies", "title_ar": "تسليم الإمدادات إلى شارع المطاعم", "x": 150.0, "y": 0.0, "z": -100.0, "radius": 38.0, "minimum_travel_seconds": 10},
    ],
}


class EventRegisterIn(BaseModel):
    role: str = Field(default="support", min_length=3, max_length=20)


class DiamondInteractIn(BaseModel):
    interaction_key: str = Field(min_length=4, max_length=32)
    vault_code: str = Field(default="", max_length=4)


def _parse_hhmm(value: str) -> time:
    hour, minute = (int(part) for part in value.split(":"))
    return time(hour, minute)


def micro_event_for_day(day: date) -> dict:
    # Every consecutive seven-day window uses each template exactly once.
    # The sequence is deterministic across shards and requires no client randomness.
    index = day.toordinal() % len(MICRO_EVENTS)
    return dict(MICRO_EVENTS[index])


def events_for_day(day: date) -> list[dict]:
    events = []
    venue = VENUES[micro_event_for_day(day)["venue"]]
    micro = micro_event_for_day(day)
    events.append({
        **micro,
        "start": "17:30",
        "duration_minutes": 15,
        "min_level": 1,
        "attendance_reward": True,
        "system_ref": "v96",
    })
    weekly = WEEKLY_EVENTS.get(day.weekday())
    if weekly:
        events.append(dict(weekly))
    result = []
    for item in events:
        start_local = datetime.combine(day, _parse_hhmm(item["start"]), tzinfo=GAME_TIMEZONE)
        end_local = start_local + timedelta(minutes=int(item["duration_minutes"]))
        registration_open = start_local - timedelta(minutes=15)
        entry = {
            **item,
            "event_date": day.isoformat(),
            "occurrence_key": f"{day.isoformat()}:{item['event_key']}",
            "start_at": start_local.isoformat(),
            "start_unix": int(start_local.timestamp()),
            "end_at": end_local.isoformat(),
            "end_unix": int(end_local.timestamp()),
            "registration_opens_at": registration_open.isoformat(),
            "registration_opens_unix": int(registration_open.timestamp()),
            "venue": dict(VENUES[item["venue"]]),
            "attendance_minimum_seconds": EVENT_ATTENDANCE_SECONDS if item["attendance_reward"] else 0,
            "mission_objectives": [dict(stage) for stage in MISSION_ROUTES.get(item["event_key"], [])],
            "mission_reward": bool(item.get("mission_reward", False)),
            "clock_label": "توقيت اللعبة",
        }
        result.append(entry)
    return result


def weekly_schedule(now: datetime | None = None) -> dict:
    current = (now or datetime.now(GAME_TIMEZONE)).astimezone(GAME_TIMEZONE)
    days = [current.date() + timedelta(days=offset) for offset in range(7)]
    events = [item for day in days for item in events_for_day(day)]
    return {
        "version": "V96",
        "clock_label": "توقيت اللعبة",
        "game_time": current.isoformat(),
        "timezone_policy": "Africa/Algiers",
        "events": events,
        "weekly_rules": {
            "diamond_facility": "الأربعاء والسبت فقط، 21:00–22:00، محاولة فريق واحدة لكل عصابة.",
            "city_championship": "الثلاثاء والجمعة 20:00 عبر نظام V56 الحالي دون إنشاء سباق مكرر.",
            "daily_micro_event": "موعد متغير يومياً 17:30 لمدة 15 دقيقة.",
        },
        "engagement_policy": {
            "daily_attendance_reward_limit": DAILY_EVENT_REWARD_CAP,
            "no_streak_penalty": True,
            "no_energy_refill_sales": True,
            "participation_rewards_are_capped": True,
        },
    }


def event_for_occurrence(event_key: str, event_date: str) -> dict:
    try:
        day = date.fromisoformat(event_date)
    except (TypeError, ValueError):
        raise HTTPException(400, "Invalid event date")
    matches = [item for item in events_for_day(day) if item["event_key"] == event_key]
    if not matches:
        raise HTTPException(404, "Event is not scheduled for this date")
    return matches[0]


def _one(db, sql: str, **params):
    return db.execute(text(sql), params).mappings().first()


def _gang_membership(db, account, account_id: int):
    row = _one(db, """SELECT m.gang_id,m.rank,g.name AS gang_name,
            m.membership_generation
        FROM v24_gang_members m
        JOIN v24_gangs g ON g.id=m.gang_id
        JOIN accounts member_account ON member_account.id=m.account_id
        JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
        WHERE m.account_id=:account AND m.active=TRUE
          AND member_account.server_id=:server
          AND gang_owner.server_id=:server
        LIMIT 1""", account=account_id, server=str(account.server_id))
    return dict(row) if row else None


def _event_identity(db, account, event: dict, account_id: int):
    category = event["category"]
    if category == "faction":
        membership = db.get(FactionMembershipModel, account_id)
        if (not membership or str(membership.faction_id).strip().lower() not in FACTIONS
                or not bool(membership.on_duty)):
            raise HTTPException(403, "هذه العملية مخصصة لأفراد الفصائل الأربعة أثناء الخدمة")
        return {"faction_id": str(membership.faction_id).strip().lower(), "gang_id": None}
    if category == "gang":
        gang = _gang_membership(db, account, account_id)
        if not gang:
            raise HTTPException(403, "عضوية عصابة نشطة على هذا الخادم مطلوبة")
        return {"faction_id": None, "gang_id": int(gang["gang_id"]), "gang": gang}
    return {"faction_id": None, "gang_id": None}


# The registrar assigns this model at startup to avoid a second ORM Base.
FactionMembershipModel = None


def _validate_diamond_intelligence(db, gang_id: int, now: int) -> dict:
    try:
        rows = db.execute(text("""SELECT activity_key,COUNT(*) AS completed_runs,
                COUNT(DISTINCT account_id) AS contributors
            FROM v73_gang_activities
            WHERE gang_id=:gang AND status='completed'
              AND completed_at>=:cutoff
              AND activity_key IN ('industrial','smuggling','resources')
            GROUP BY activity_key"""),
            {"gang": gang_id, "cutoff": now - 7 * 86400}).mappings().all()
    except Exception:
        raise HTTPException(503, "بيانات أنشطة العصابة السابقة غير متاحة للتحقق")
    summary = {str(row["activity_key"]): int(row["completed_runs"]) for row in rows}
    contributors = db.execute(text("""SELECT COUNT(DISTINCT account_id)
        FROM v73_gang_activities
        WHERE gang_id=:gang AND status='completed' AND completed_at>=:cutoff
          AND activity_key IN ('industrial','smuggling','resources')"""),
        {"gang": gang_id, "cutoff": now - 7 * 86400}).scalar() or 0
    missing = sorted(DIAMOND_REQUIRED_ACTIVITIES - {key for key, count in summary.items() if count > 0})
    if missing or int(contributors) < 2:
        raise HTTPException(403, detail={
            "message": "تحتاج العصابة إلى إكمال الأنشطة الصناعية والتهريب والموارد خلال آخر 7 أيام بمساهمة عضوين على الأقل.",
            "missing_activities": missing,
            "verified_contributors": int(contributors),
        })
    return {"activity_runs": summary, "verified_contributors": int(contributors)}


def register_v96_live_events(app, engine, current_account, db_dep, Account, Profile,
                              WalletTransaction, FactionMembership, live_world,
                              serialized_write_db_dep=None):
    global FactionMembershipModel
    FactionMembershipModel = FactionMembership
    write_db_dep = serialized_write_db_dep or db_dep
    id_column = ("BIGSERIAL PRIMARY KEY" if engine.dialect.name == "postgresql"
                 else "INTEGER PRIMARY KEY AUTOINCREMENT")
    with engine.begin() as conn:
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_event_participants (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            event_key VARCHAR(48) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            event_day VARCHAR(10) NOT NULL,
            account_id INTEGER NOT NULL,
            faction_id VARCHAR(32),
            gang_id INTEGER,
            role VARCHAR(20) NOT NULL DEFAULT 'support',
            first_checkin_at INTEGER,
            last_checkin_at INTEGER,
            active_seconds INTEGER NOT NULL DEFAULT 0,
            checkin_count INTEGER NOT NULL DEFAULT 0,
            reward_claimed INTEGER NOT NULL DEFAULT 0,
            reward_cash INTEGER NOT NULL DEFAULT 0,
            reward_xp INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            UNIQUE(server_id,occurrence_key,account_id)
        )"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_gang_event_attempts (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            gang_id INTEGER NOT NULL,
            event_key VARCHAR(48) NOT NULL,
            leader_account_id INTEGER NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'assembling',
            created_at INTEGER NOT NULL,
            UNIQUE(server_id,occurrence_key,gang_id)
        )"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_event_objectives (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            event_key VARCHAR(48) NOT NULL,
            account_id INTEGER NOT NULL,
            objective_index INTEGER NOT NULL,
            objective_key VARCHAR(48) NOT NULL,
            recorded_x FLOAT NOT NULL,
            recorded_y FLOAT NOT NULL,
            recorded_z FLOAT NOT NULL,
            created_at INTEGER NOT NULL,
            UNIQUE(server_id,occurrence_key,account_id,objective_key),
            UNIQUE(server_id,occurrence_key,account_id,objective_index)
        )"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_diamond_facility_state (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            event_day VARCHAR(10) NOT NULL,
            phase VARCHAR(20) NOT NULL DEFAULT 'approach',
            alarm_level INTEGER NOT NULL DEFAULT 0,
            vault_code VARCHAR(4) NOT NULL,
            bag_id VARCHAR(64) NOT NULL,
            bag_type VARCHAR(24) NOT NULL,
            bag_quantity INTEGER NOT NULL DEFAULT 1,
            bag_status VARCHAR(16) NOT NULL DEFAULT 'sealed',
            carrier_account_id INTEGER,
            carrier_gang_id INTEGER,
            bag_x FLOAT NOT NULL,
            bag_y FLOAT NOT NULL,
            bag_z FLOAT NOT NULL,
            bag_last_seen_at INTEGER NOT NULL DEFAULT 0,
            exit_key VARCHAR(32) NOT NULL,
            delivered_at INTEGER,
            rewarded_gang_id INTEGER,
            reward_cash INTEGER NOT NULL DEFAULT 0,
            reward_diamonds INTEGER NOT NULL DEFAULT 0,
            reward_influence INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            UNIQUE(server_id,occurrence_key)
        )"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_diamond_team_state (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            gang_id INTEGER NOT NULL,
            phase VARCHAR(20) NOT NULL DEFAULT 'assembling',
            access_card_verified INTEGER NOT NULL DEFAULT 0,
            cameras_disabled_until INTEGER NOT NULL DEFAULT 0,
            code_revealed INTEGER NOT NULL DEFAULT 0,
            laser_disabled INTEGER NOT NULL DEFAULT 0,
            code_attempts INTEGER NOT NULL DEFAULT 0,
            vault_opened INTEGER NOT NULL DEFAULT 0,
            reward_claimed INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL,
            UNIQUE(server_id,occurrence_key,gang_id)
        )"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_diamond_contributions (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            gang_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL,
            action_count INTEGER NOT NULL DEFAULT 0,
            last_action VARCHAR(32) NOT NULL DEFAULT '',
            updated_at INTEGER NOT NULL,
            UNIQUE(server_id,occurrence_key,gang_id,account_id)
        )"""))
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_diamond_audit (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            gang_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL,
            action_key VARCHAR(32) NOT NULL,
            result_key VARCHAR(24) NOT NULL,
            details VARCHAR(240) NOT NULL DEFAULT '',
            x FLOAT NOT NULL DEFAULT 0,
            y FLOAT NOT NULL DEFAULT 0,
            z FLOAT NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL
        )"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v96_event_roster
            ON v96_event_participants(server_id,occurrence_key,gang_id,created_at)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v96_event_claims
            ON v96_event_participants(server_id,event_day,account_id,reward_claimed)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v96_diamond_audit
            ON v96_diamond_audit(server_id,occurrence_key,gang_id,created_at)"""))
        conn.execute(text("""CREATE INDEX IF NOT EXISTS ix_v96_diamond_bag_carrier
            ON v96_diamond_facility_state(server_id,bag_status,carrier_account_id)"""))
        conn.execute(text("""CREATE UNIQUE INDEX IF NOT EXISTS uq_v96_diamond_role
            ON v96_event_participants(server_id,occurrence_key,gang_id,role)
            WHERE gang_id IS NOT NULL AND role NOT IN ('support')"""))

    def event_now(event):
        now = datetime.now(GAME_TIMEZONE)
        start = datetime.fromtimestamp(event["start_unix"], GAME_TIMEZONE)
        end = datetime.fromtimestamp(event["end_unix"], GAME_TIMEZONE)
        return now, start, end

    def validate_live_location(account, event):
        session = live_world.by_account.get(int(account.id))
        pose = live_world.last_pose.get(int(account.id))
        if not session or not pose or len(pose) < 4:
            raise HTTPException(409, "اتصل بعالم اللعب وأرسل موقعاً حديثاً قبل تسجيل الحضور")
        expected_prefix = str(account.server_id) + ":"
        if not str(session[0]).startswith(expected_prefix):
            raise HTTPException(403, "جلسة اللعب لا تتبع الخادم الحالي")
        if clock.monotonic() - float(pose[3]) > 8.0:
            raise HTTPException(409, "موقع اللاعب قديم؛ حدّث اتصال العالم وحاول مجدداً")
        venue = event["venue"]
        distance = math.sqrt((float(pose[0]) - venue["x"]) ** 2
                             + (float(pose[1]) - venue["y"]) ** 2
                             + (float(pose[2]) - venue["z"]) ** 2)
        if distance > float(venue["radius"]):
            raise HTTPException(403, detail={
                "message": "اقترب من موقع الفعالية المحدد على الخريطة لتأكيد الحضور.",
                "distance_m": round(distance, 1),
                "required_radius_m": float(venue["radius"]),
                "venue": venue["name"],
            })
        return round(distance, 1)

    DIAMOND_INTERACTIONS = {
        "front_gate": {"x": 3000.0, "y": 0.0, "z": -1695.0, "radius": 7.0, "roles": {"scout", "technician", "assault", "driver"}},
        "security_terminal": {"x": 2981.0, "y": 0.0, "z": -1657.0, "radius": 6.0, "roles": {"technician"}},
        "admin_console": {"x": 2993.0, "y": 0.0, "z": -1637.0, "radius": 6.0, "roles": {"technician"}},
        "laser_panel": {"x": 3018.0, "y": 0.0, "z": -1637.0, "radius": 6.0, "roles": {"technician"}},
        "vault_keypad": {"x": 3000.0, "y": 0.0, "z": -1614.0, "radius": 6.0, "roles": {"technician", "assault"}},
        "diamond_case": {"x": 3012.0, "y": 0.0, "z": -1614.0, "radius": 5.0, "roles": {"assault", "cargo_guard"}},
        "extraction_primary": {"x": 3120.0, "y": 0.0, "z": -1640.0, "radius": 9.0, "roles": {"driver", "cargo_guard"}},
        "extraction_secondary": {"x": 2880.0, "y": 0.0, "z": -1640.0, "radius": 9.0, "roles": {"driver", "cargo_guard"}},
    }
    DIAMOND_CARRIER_GRACE_SECONDS = 20
    DIAMOND_REWARD = {"cash": 4500, "diamonds": 2, "influence": 180, "material": "secured_diamond_crate"}

    def diamond_event_context(db, account, event_date: str):
        event = event_for_occurrence("diamond_facility", event_date)
        now, start, end = event_now(event)
        if now < start or now >= end:
            raise HTTPException(409, "منشأة الألماس تفتح من 21:00 إلى 22:00 فقط في يوم الحدث")
        identity = _event_identity(db, account, event, int(account.id))
        gang_id = int(identity["gang_id"])
        participant = _one(db, """SELECT * FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence
              AND account_id=:account AND gang_id=:gang""",
            server=str(account.server_id), occurrence=event["occurrence_key"],
            account=int(account.id), gang=gang_id)
        if not participant:
            raise HTTPException(403, "سجّل في فريق منشأة الألماس أولاً")
        roster = db.execute(text("""SELECT account_id,role FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "gang": gang_id}).mappings().all()
        roles = {str(row["role"]) for row in roster}
        if len(roster) < int(event["crew_min"]) or len(roster) > int(event["crew_max"]):
            raise HTTPException(409, "يجب أن يتكون الفريق من 4 إلى 8 أعضاء مسجلين")
        if not DIAMOND_CORE_ROLES.issubset(roles):
            raise HTTPException(409, detail={
                "message": "الفريق غير مكتمل؛ يجب تعيين الكشاف والتقني والاقتحام والسائق.",
                "missing_roles": sorted(DIAMOND_CORE_ROLES - roles),
            })
        intelligence = _validate_diamond_intelligence(db, gang_id, int(now.timestamp()))
        team = _one(db, """SELECT * FROM v96_diamond_team_state
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang""",
            server=str(account.server_id), occurrence=event["occurrence_key"], gang=gang_id)
        if not team:
            db.execute(text("""INSERT INTO v96_diamond_team_state
                (server_id,occurrence_key,gang_id,phase,access_card_verified,created_at,updated_at)
                VALUES(:server,:occurrence,:gang,'assembling',1,:now,:now)
                ON CONFLICT(server_id,occurrence_key,gang_id) DO NOTHING"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "gang": gang_id, "now": int(now.timestamp())})
            team = _one(db, """SELECT * FROM v96_diamond_team_state
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang""",
                server=str(account.server_id), occurrence=event["occurrence_key"], gang=gang_id)
        return event, now, identity, participant, dict(team), roster, intelligence

    def diamond_live_position(account, interaction_key: str):
        marker = DIAMOND_INTERACTIONS.get(interaction_key)
        if not marker:
            raise HTTPException(422, "تفاعل منشأة غير معروف")
        session = live_world.by_account.get(int(account.id))
        pose = live_world.last_pose.get(int(account.id))
        if not session or not pose or len(pose) < 4:
            raise HTTPException(409, "اتصل بعالم اللعب وأرسل موقعاً حديثاً")
        if not str(session[0]).startswith(str(account.server_id) + ":"):
            raise HTTPException(403, "جلسة العالم لا تتبع خادم الشخصية الحالي")
        if clock.monotonic() - float(pose[3]) > 8.0:
            raise HTTPException(409, "موقع اللاعب قديم؛ حدّث اتصال العالم")
        distance = math.sqrt((float(pose[0]) - marker["x"]) ** 2
                             + (float(pose[1]) - marker["y"]) ** 2
                             + (float(pose[2]) - marker["z"]) ** 2)
        if distance > float(marker["radius"]):
            raise HTTPException(403, detail={
                "message": "اقترب من نقطة التفاعل الصحيحة داخل المنشأة.",
                "interaction": interaction_key,
                "distance_m": round(distance, 1),
                "required_radius_m": marker["radius"],
            })
        return pose, marker

    def diamond_ensure_global_state(db, account, event, now):
        state = _one(db, """SELECT * FROM v96_diamond_facility_state
            WHERE server_id=:server AND occurrence_key=:occurrence""",
            server=str(account.server_id), occurrence=event["occurrence_key"])
        if state:
            return dict(state)
        vault_code = f"{secrets.randbelow(10000):04d}"
        shipment_type = secrets.choice(("natural_diamonds", "industrial_diamonds", "rare_diamonds"))
        exit_key = secrets.choice(("extraction_primary", "extraction_secondary"))
        db.execute(text("""INSERT INTO v96_diamond_facility_state
            (server_id,occurrence_key,event_day,phase,alarm_level,vault_code,bag_id,
             bag_type,bag_quantity,bag_status,bag_x,bag_y,bag_z,bag_last_seen_at,
             exit_key,created_at,updated_at)
            VALUES(:server,:occurrence,:day,'approach',0,:code,:bag,:type,1,'sealed',
             3012.0,0.0,-1614.0,0,:exit,:now,:now)
            ON CONFLICT(server_id,occurrence_key) DO NOTHING"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "day": event["event_date"], "code": vault_code, "bag": uuid.uuid4().hex,
             "type": shipment_type, "exit": exit_key, "now": int(now.timestamp())})
        state = _one(db, """SELECT * FROM v96_diamond_facility_state
            WHERE server_id=:server AND occurrence_key=:occurrence""",
            server=str(account.server_id), occurrence=event["occurrence_key"])
        return dict(state)

    def diamond_audit(db, account, event, gang_id, interaction_key, result_key,
                      details: str, pose=None, now: int | None = None):
        coords = pose or (0.0, 0.0, 0.0)
        db.execute(text("""INSERT INTO v96_diamond_audit
            (server_id,occurrence_key,gang_id,account_id,action_key,result_key,details,x,y,z,created_at)
            VALUES(:server,:occurrence,:gang,:account,:action,:result,:details,:x,:y,:z,:now)"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "gang": int(gang_id), "account": int(account.id), "action": interaction_key,
             "result": result_key, "details": str(details)[:240],
             "x": float(coords[0]), "y": float(coords[1]), "z": float(coords[2]),
             "now": int(now if now is not None else time.time())})

    def diamond_contribute(db, account, event, gang_id, action_key, now):
        db.execute(text("""INSERT INTO v96_diamond_contributions
            (server_id,occurrence_key,gang_id,account_id,action_count,last_action,updated_at)
            VALUES(:server,:occurrence,:gang,:account,1,:action,:now)
            ON CONFLICT(server_id,occurrence_key,gang_id,account_id)
            DO UPDATE SET action_count=v96_diamond_contributions.action_count+1,
                last_action=:action,updated_at=:now"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "gang": int(gang_id), "account": int(account.id),
             "action": action_key, "now": int(now)})

    def diamond_reconcile_carrier(db, account_server_id: str, state, now: int):
        if not state or state["bag_status"] != "carried" or not state["carrier_account_id"]:
            return dict(state) if state else None
        carrier_id = int(state["carrier_account_id"])
        session = live_world.by_account.get(carrier_id)
        pose = live_world.last_pose.get(carrier_id)
        carrier_down = _one(db, "SELECT health,is_down FROM medical_states WHERE account_id=:account",
                            account=carrier_id)
        down = bool(carrier_down and (bool(carrier_down["is_down"]) or int(carrier_down["health"]) <= 0))
        same_server = bool(session and str(session[0]).startswith(str(account_server_id) + ":"))
        fresh = bool(pose and len(pose) >= 4 and clock.monotonic() - float(pose[3]) <= 8.0)
        if down and same_server and fresh:
            db.execute(text("""UPDATE v96_diamond_facility_state
                SET bag_status='dropped',carrier_account_id=NULL,carrier_gang_id=NULL,
                    bag_x=:x,bag_y=:y,bag_z=:z,updated_at=:now
                WHERE id=:id AND bag_status='carried'"""),
                {"x": float(pose[0]), "y": float(pose[1]), "z": float(pose[2]),
                 "now": now, "id": int(state["id"])})
            state = dict(state)
            state.update({"bag_status": "dropped", "carrier_account_id": None,
                          "carrier_gang_id": None, "bag_x": float(pose[0]),
                          "bag_y": float(pose[1]), "bag_z": float(pose[2])})
            return state
        if same_server and fresh:
            db.execute(text("""UPDATE v96_diamond_facility_state
                SET bag_x=:x,bag_y=:y,bag_z=:z,bag_last_seen_at=:now,updated_at=:now
                WHERE id=:id AND bag_status='carried'"""),
                {"x": float(pose[0]), "y": float(pose[1]), "z": float(pose[2]),
                 "now": now, "id": int(state["id"])})
            state = dict(state)
            state.update({"bag_x": float(pose[0]), "bag_y": float(pose[1]),
                          "bag_z": float(pose[2]), "bag_last_seen_at": now})
            return state
        last_seen = int(state["bag_last_seen_at"] or state["updated_at"])
        if int(now) - last_seen >= DIAMOND_CARRIER_GRACE_SECONDS:
            db.execute(text("""UPDATE v96_diamond_facility_state
                SET bag_status='dropped',carrier_account_id=NULL,carrier_gang_id=NULL,updated_at=:now
                WHERE id=:id AND bag_status='carried'"""),
                {"now": now, "id": int(state["id"])})
            db.execute(text("""INSERT INTO v96_diamond_audit
                (server_id,occurrence_key,gang_id,account_id,action_key,result_key,details,x,y,z,created_at)
                VALUES(:server,:occurrence,:gang,:account,'carrier_disconnect','bag_dropped',
                       'disconnect grace expired; bag retained at last verified position',
                       :x,:y,:z,:now)"""),
                {"server": str(account_server_id), "occurrence": state["occurrence_key"],
                 "gang": int(state["carrier_gang_id"] or 0), "account": carrier_id,
                 "x": float(state["bag_x"]), "y": float(state["bag_y"]),
                 "z": float(state["bag_z"]), "now": now})
            state = dict(state)
            state.update({"bag_status": "dropped", "carrier_account_id": None,
                          "carrier_gang_id": None})
        return state

    def diamond_state_payload(db, event, team, global_state):
        contributions = db.execute(text("""SELECT account_id,action_count,last_action
            FROM v96_diamond_contributions
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang
            ORDER BY action_count DESC,account_id ASC"""),
            {"server": str(event["_server_id"]), "occurrence": event["occurrence_key"],
             "gang": int(team["gang_id"])}).mappings().all()
        return {
            "success": True, "version": "V96-DIAMOND",
            "event_date": event["event_date"], "team": dict(team),
            "facility": {
                "phase": global_state["phase"], "alarm_level": int(global_state["alarm_level"]),
                "cameras_disabled_until": int(team["cameras_disabled_until"]),
                "code_revealed": bool(team["code_revealed"]),
                "laser_disabled": bool(team["laser_disabled"]),
                "vault_opened": bool(team["vault_opened"]),
                "exit_key": str(global_state["exit_key"]) if global_state["bag_status"] in {"available", "carried", "dropped", "delivered"} else "",
            },
            "bag": {
                "id": str(global_state["bag_id"]), "status": str(global_state["bag_status"]),
                "type": str(global_state["bag_type"]), "quantity": int(global_state["bag_quantity"]),
                "carrier_account_id": int(global_state["carrier_account_id"]) if global_state["carrier_account_id"] else None,
                "x": float(global_state["bag_x"]), "y": float(global_state["bag_y"]), "z": float(global_state["bag_z"]),
            },
            "contributions": [dict(row) for row in contributions],
        }

    @app.get("/v96/events/schedule")
    def v96_schedule():
        return weekly_schedule()

    @app.get("/v96/events/me")
    def v96_my_events(account=Depends(current_account), db=Depends(db_dep)):
        now = datetime.now(GAME_TIMEZONE)
        rows = db.execute(text("""SELECT event_key,occurrence_key,event_day,faction_id,
                gang_id,role,active_seconds,checkin_count,reward_claimed,
                reward_cash,reward_xp,created_at,updated_at
            FROM v96_event_participants
            WHERE server_id=:server AND account_id=:account
            ORDER BY event_day DESC,created_at DESC LIMIT 50"""),
            {"server": str(account.server_id), "account": int(account.id)}).mappings().all()
        return {"version": "V96", "game_time": now.isoformat(),
                "events": [dict(row) for row in rows]}

    @app.post("/v96/events/{event_key}/register")
    def v96_register_event(event_key: str, data: EventRegisterIn,
                           event_date: str = Query(default=""),
                           account=Depends(current_account), db=Depends(write_db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        event = event_for_occurrence(event_key, chosen_date)
        if event.get("external_system"):
            raise HTTPException(409, "هذا الحدث تديره واجهة السباقات V56؛ لا تسجل هنا")
        now, start, end = event_now(event)
        if now < start - timedelta(minutes=15) or now > start + timedelta(minutes=10):
            raise HTTPException(409, "التسجيل يفتح قبل الموعد بـ15 دقيقة ويغلق بعد البداية بـ10 دقائق")
        if str(account.server_id).strip() == "":
            raise HTTPException(409, "Server identity is unavailable")
        db.scalar(select(Account).where(Account.id == account.id).with_for_update())
        identity = _event_identity(db, account, event, int(account.id))
        role = data.role.strip().lower()
        if event_key == "diamond_facility":
            if engine.dialect.name == "postgresql":
                db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": f"wise_city_v96_diamond:{account.server_id}:{event['occurrence_key']}:{identity['gang_id']}"})
            if role not in DIAMOND_ALL_ROLES:
                raise HTTPException(422, "اختر دوراً معتمداً لفريق العملية")
            intelligence = _validate_diamond_intelligence(db, int(identity["gang_id"]), int(now.timestamp()))
            attempt = _one(db, """SELECT * FROM v96_gang_event_attempts
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang""",
                server=str(account.server_id), occurrence=event["occurrence_key"],
                gang=int(identity["gang_id"]))
            if not attempt:
                try:
                    db.execute(text("""INSERT INTO v96_gang_event_attempts
                        (server_id,occurrence_key,gang_id,event_key,leader_account_id,status,created_at)
                        VALUES(:server,:occurrence,:gang,:event,:leader,'assembling',:now)"""),
                        {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                         "gang": int(identity["gang_id"]), "event": event_key,
                         "leader": int(account.id), "now": int(now.timestamp())})
                    db.flush()
                except IntegrityError:
                    db.rollback()
                    attempt = _one(db, """SELECT * FROM v96_gang_event_attempts
                        WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang""",
                        server=str(account.server_id), occurrence=event["occurrence_key"],
                        gang=int(identity["gang_id"]))
            elif int(attempt["leader_account_id"]) != int(account.id):
                # A crew member may join the existing attempt; only the first
                # successful registrant owns the attempt record.
                pass
            current_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "gang": int(identity["gang_id"])}).scalar() or 0
            if int(current_count) >= int(event["crew_max"]):
                raise HTTPException(409, "اكتمل العدد الأقصى لفريق هذه العصابة")
            existing_role = _one(db, """SELECT account_id FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang
                  AND role=:role""", server=str(account.server_id),
                occurrence=event["occurrence_key"], gang=int(identity["gang_id"]), role=role)
            already = _one(db, """SELECT id FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account""",
                server=str(account.server_id), occurrence=event["occurrence_key"], account=int(account.id))
            if existing_role and (not already or int(existing_role["account_id"]) != int(account.id)):
                raise HTTPException(409, "هذا الدور محجوز لعضو آخر في الفريق")
            if already:
                raise HTTPException(409, "أنت مسجل بالفعل في هذه المحاولة")
            db.execute(text("""INSERT INTO v96_event_participants
                (server_id,event_key,occurrence_key,event_day,account_id,faction_id,gang_id,role,
                 created_at,updated_at)
                VALUES(:server,:event,:occurrence,:day,:account,NULL,:gang,:role,:now,:now)"""),
                {"server": str(account.server_id), "event": event_key,
                 "occurrence": event["occurrence_key"], "day": chosen_date,
                 "account": int(account.id), "gang": int(identity["gang_id"]),
                 "role": role, "now": int(now.timestamp())})
            crew_count = int(current_count) + 1
            core_roles = db.execute(text("""SELECT role FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "gang": int(identity["gang_id"])}).scalars().all()
            ready = crew_count >= int(event["crew_min"]) and DIAMOND_CORE_ROLES.issubset(set(core_roles))
            db.commit()
            return {
                "success": True, "event_key": event_key, "role": role,
                "gang_id": int(identity["gang_id"]), "crew_count": crew_count,
                "crew_minimum": int(event["crew_min"]), "crew_maximum": int(event["crew_max"]),
                "core_roles_assigned": sorted(DIAMOND_CORE_ROLES & set(core_roles)),
                "crew_ready": ready,
                "verified_intelligence": intelligence,
                "playable_objectives_enabled": False,
                "notice_ar": "تم حفظ تشكيل الفريق والتحقق من الاستخبارات. لم تُفعّل أهداف الخزنة والاستخراج بعد، لذلك لا تُصرف مكافأة ألماس أو إكمال لهذه المرحلة.",
            }

        existing = _one(db, """SELECT id FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account""",
            server=str(account.server_id), occurrence=event["occurrence_key"], account=int(account.id))
        if existing:
            raise HTTPException(409, "أنت مسجل بالفعل في هذه الفعالية")
        if event_key == "gang_supply_intercept":
            if engine.dialect.name == "postgresql":
                db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": f"wise_city_v96_gang_event:{account.server_id}:{event['occurrence_key']}:{identity['gang_id']}"})
            team_size = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "gang": int(identity["gang_id"])}).scalar() or 0
            if int(team_size) >= int(event.get("max_participants", 8)):
                raise HTTPException(409, "اكتمل الحد الأقصى لفريق العصابة لهذه العملية")
        elif event_key == "city_supply_convoy":
            if engine.dialect.name == "postgresql":
                db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": f"wise_city_v96_public_event:{account.server_id}:{event['occurrence_key']}"})
            participant_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"]}).scalar() or 0
            if int(participant_count) >= int(event.get("max_participants", 40)):
                raise HTTPException(409, "اكتمل الحد الأقصى لمشاركي القافلة")
        try:
            db.execute(text("""INSERT INTO v96_event_participants
                (server_id,event_key,occurrence_key,event_day,account_id,faction_id,gang_id,role,
                 created_at,updated_at)
                VALUES(:server,:event,:occurrence,:day,:account,:faction,:gang,:role,:now,:now)"""),
                {"server": str(account.server_id), "event": event_key,
                 "occurrence": event["occurrence_key"], "day": chosen_date,
                 "account": int(account.id), "faction": identity["faction_id"],
                 "gang": identity["gang_id"], "role": role,
                 "now": int(now.timestamp())})
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "أنت مسجل بالفعل في هذه الفعالية")
        return {"success": True, "event_key": event_key, "occurrence_key": event["occurrence_key"],
                "category": event["category"], "role": role, "status": "registered",
                "attendance_reward": bool(event["attendance_reward"])}

    @app.post("/v96/events/{event_key}/advance")
    def v96_advance_event_objective(event_key: str, event_date: str = Query(default=""),
                                    account=Depends(current_account), db=Depends(write_db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        event = event_for_occurrence(event_key, chosen_date)
        route = MISSION_ROUTES.get(event_key, [])
        if not route or not event.get("mission_reward"):
            raise HTTPException(409, "هذه الفعالية لا تستخدم مسار مراحل ميداني")
        now, start, end = event_now(event)
        if now < start or now >= end:
            raise HTTPException(409, "تنفيذ مراحل المهمة متاح أثناء وقت الفعالية فقط")
        db.scalar(select(Account).where(Account.id == account.id).with_for_update())
        participant = _one(db, """SELECT * FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account""",
            server=str(account.server_id), occurrence=event["occurrence_key"], account=int(account.id))
        if not participant:
            raise HTTPException(403, "سجل في الفعالية أولاً")
        identity = _event_identity(db, account, event, int(account.id))
        if event["category"] == "faction" and identity["faction_id"] != participant["faction_id"]:
            raise HTTPException(403, "عضوية الفصيل أو حالة الخدمة تغيرت بعد التسجيل")
        if event["category"] == "gang" and int(identity["gang_id"]) != int(participant["gang_id"]):
            raise HTTPException(403, "عضوية العصابة تغيرت بعد التسجيل")
        if event_key == "gang_supply_intercept":
            crew_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "gang": int(participant["gang_id"])}).scalar() or 0
            if int(crew_count) < 2:
                raise HTTPException(409, "تتطلب المهمة تسجيل عضوين نشطين على الأقل من العصابة نفسها")
        if event_key == "city_supply_convoy":
            convoy_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"]}).scalar() or 0
            if int(convoy_count) < int(event.get("min_participants", 3)):
                raise HTTPException(409, "تبدأ القافلة بمشاركة ثلاثة لاعبين على الأقل")
        if event_key == "joint_faction_operations":
            faction_count = db.execute(text("""SELECT COUNT(DISTINCT faction_id)
                FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence
                  AND faction_id IN ('police','army','republican_guard','ems')"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"]}).scalar() or 0
            if int(faction_count) < 2:
                raise HTTPException(409, "تتطلب المناورة المشتركة تسجيل عضوين على الأقل من فصيلين مختلفين")
        progress = db.execute(text("""SELECT objective_index,recorded_x,recorded_y,
                recorded_z,created_at FROM v96_event_objectives
            WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account
            ORDER BY objective_index ASC"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "account": int(account.id)}).mappings().all()
        stage_index = len(progress)
        if stage_index >= len(route):
            raise HTTPException(409, "أكملت جميع مراحل هذه المهمة بالفعل")
        stage = route[stage_index]
        session = live_world.by_account.get(int(account.id))
        pose = live_world.last_pose.get(int(account.id))
        if not session or not pose or len(pose) < 4:
            raise HTTPException(409, "اتصل بعالم اللعب وأرسل موقعاً حديثاً قبل تنفيذ المرحلة")
        if not str(session[0]).startswith(str(account.server_id) + ":"):
            raise HTTPException(403, "جلسة اللعب لا تتبع الخادم الحالي")
        if clock.monotonic() - float(pose[3]) > 8.0:
            raise HTTPException(409, "موقع اللاعب قديم؛ حدّث موقع العالم وحاول مجدداً")
        distance = math.sqrt((float(pose[0]) - float(stage["x"])) ** 2
                             + (float(pose[1]) - float(stage["y"])) ** 2
                             + (float(pose[2]) - float(stage["z"])) ** 2)
        if distance > float(stage["radius"]):
            raise HTTPException(403, detail={
                "message": "لم تصل إلى نقطة المهمة المحددة بعد.",
                "objective": stage["title_ar"],
                "distance_m": round(distance, 1),
                "required_radius_m": float(stage["radius"]),
            })
        now_epoch = int(now.timestamp())
        if progress:
            previous = progress[-1]
            gap = max(0, now_epoch - int(previous["created_at"]))
            travel_distance = math.sqrt(
                (float(stage["x"]) - float(previous["recorded_x"])) ** 2
                + (float(stage["y"]) - float(previous["recorded_y"])) ** 2
                + (float(stage["z"]) - float(previous["recorded_z"])) ** 2
            )
            minimum_gap = max(int(stage["minimum_travel_seconds"]),
                              int(math.ceil(travel_distance / 90.0)))
        else:
            gap = now_epoch - int(event["start_unix"])
            minimum_gap = max(5, int(stage["minimum_travel_seconds"]))
        if gap < minimum_gap:
            raise HTTPException(429, detail={
                "message": "لم يمض وقت كافٍ للوصول واقعياً إلى نقطة المهمة التالية.",
                "retry_after_seconds": minimum_gap - gap,
            })
        try:
            db.execute(text("""INSERT INTO v96_event_objectives
                (server_id,occurrence_key,event_key,account_id,objective_index,
                 objective_key,recorded_x,recorded_y,recorded_z,created_at)
                VALUES(:server,:occurrence,:event,:account,:idx,:key,:x,:y,:z,:now)"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "event": event_key, "account": int(account.id), "idx": stage_index,
                 "key": stage["key"], "x": float(pose[0]), "y": float(pose[1]),
                 "z": float(pose[2]), "now": now_epoch})
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "تم اعتماد هذه المرحلة مسبقاً")
        completed_count = stage_index + 1
        next_stage = route[completed_count] if completed_count < len(route) else None
        return {
            "success": True, "event_key": event_key,
            "completed_objective": stage["key"], "objective_title": stage["title_ar"],
            "completed_stages": completed_count, "required_stages": len(route),
            "mission_complete": completed_count == len(route),
            "next_objective": dict(next_stage) if next_stage else None,
            "notice_ar": "تم اعتماد المرحلة من موقع العالم المحفوظ على الخادم.",
        }

    @app.post("/v96/events/{event_key}/check-in")
    def v96_checkin_event(event_key: str, event_date: str = Query(default=""),
                          account=Depends(current_account), db=Depends(write_db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        event = event_for_occurrence(event_key, chosen_date)
        if event.get("external_system"):
            raise HTTPException(409, "هذا الحدث يديره نظام السباقات V56")
        if not event["attendance_reward"]:
            raise HTTPException(409, "هذا الحدث لا يمنح مكافأة حضور؛ اتبع آلية أهدافه الخاصة")
        now, start, end = event_now(event)
        if now < start or now >= end:
            raise HTTPException(409, "تأكيد الحضور متاح أثناء وقت الفعالية فقط")
        db.scalar(select(Account).where(Account.id == account.id).with_for_update())
        participant = _one(db, """SELECT * FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account""",
            server=str(account.server_id), occurrence=event["occurrence_key"], account=int(account.id))
        if not participant:
            raise HTTPException(403, "سجل في الفعالية أولاً")
        identity = _event_identity(db, account, event, int(account.id))
        if event["category"] == "faction" and identity["faction_id"] != participant["faction_id"]:
            raise HTTPException(403, "تغيرت عضويتك؛ لم يعد تسجيل الفعالية صالحاً")
        if event["category"] == "gang" and int(identity["gang_id"]) != int(participant["gang_id"]):
            raise HTTPException(403, "تغيرت عضوية العصابة؛ لم يعد تسجيل الفعالية صالحاً")
        distance = validate_live_location(account, event)
        now_epoch = int(now.timestamp())
        previous = participant["last_checkin_at"]
        added = 0
        if previous is None:
            first = now_epoch
        else:
            gap = max(0, now_epoch - int(previous))
            if gap < CHECKIN_MIN_GAP_SECONDS:
                raise HTTPException(429, detail={
                    "message": "تأكيد الحضور متكرر بسرعة؛ انتظر قليلاً.",
                    "retry_after_seconds": CHECKIN_MIN_GAP_SECONDS - gap,
                })
            if gap <= CHECKIN_MAX_GAP_SECONDS:
                added = min(gap, CHECKIN_CREDIT_CAP_SECONDS)
            first = int(participant["first_checkin_at"] or now_epoch)
        total = int(participant["active_seconds"]) + added
        changed = db.execute(text("""UPDATE v96_event_participants
            SET first_checkin_at=COALESCE(first_checkin_at,:first),
                last_checkin_at=:now,active_seconds=:active,
                checkin_count=checkin_count+1,updated_at=:now
            WHERE id=:id AND ((last_checkin_at IS NULL AND :previous IS NULL)
                OR last_checkin_at=:previous)"""),
            {"first": first, "now": now_epoch, "active": total,
             "previous": previous, "id": int(participant["id"])})
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "تم تحديث الحضور للتو؛ حدّث الحالة وحاول بعد قليل")
        db.commit()
        return {"success": True, "event_key": event_key, "checkin_count": int(participant["checkin_count"]) + 1,
                "credited_seconds": added, "active_seconds": total,
                "required_seconds": EVENT_ATTENDANCE_SECONDS,
                "distance_m": distance,
                "eligible_to_claim_after_event": total >= EVENT_ATTENDANCE_SECONDS}

    @app.post("/v96/events/{event_key}/claim")
    def v96_claim_event(event_key: str, event_date: str = Query(default=""),
                        account=Depends(current_account), db=Depends(write_db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        event = event_for_occurrence(event_key, chosen_date)
        if not event["attendance_reward"] and not event.get("mission_reward", False):
            raise HTTPException(409, "هذا الحدث لا يمنح مكافأة مشاركة عبر هذا المسار")
        now, start, end = event_now(event)
        if now < end:
            raise HTTPException(409, "تنتهي الفعالية أولاً ثم تُراجع أهلية مكافأة الحضور")
        db.scalar(select(Account).where(Account.id == account.id).with_for_update())
        participant = _one(db, """SELECT * FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account""",
            server=str(account.server_id), occurrence=event["occurrence_key"], account=int(account.id))
        if not participant:
            raise HTTPException(404, "Event registration not found")
        if int(participant["reward_claimed"]):
            raise HTTPException(409, "مكافأة هذه الفعالية صُرفت سابقاً")
        if event.get("mission_reward"):
            required_objectives = len(MISSION_ROUTES.get(event_key, []))
            completed_objectives = db.execute(text("""SELECT COUNT(*) FROM v96_event_objectives
                WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "account": int(account.id)}).scalar() or 0
            if int(completed_objectives) != required_objectives:
                raise HTTPException(409, detail={
                    "message": "أكمل كل نقاط المهمة الميدانية قبل طلب المكافأة.",
                    "completed_stages": int(completed_objectives),
                    "required_stages": required_objectives,
                })
        elif int(participant["active_seconds"]) < EVENT_ATTENDANCE_SECONDS:
            raise HTTPException(409, detail={
                "message": "مدة الحضور المؤكدة غير كافية لاستحقاق المكافأة.",
                "active_seconds": int(participant["active_seconds"]),
                "required_seconds": EVENT_ATTENDANCE_SECONDS,
            })
        # Maximum three small attendance or mission rewards per game day; no escalating
        # login streak, loss-on-absence, paid boost or loot-box mechanic.
        claimed_today = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
            WHERE server_id=:server AND account_id=:account AND event_day=:day
              AND reward_claimed=1"""),
            {"server": str(account.server_id), "account": int(account.id),
             "day": chosen_date}).scalar() or 0
        if int(claimed_today) >= DAILY_EVENT_REWARD_CAP:
            raise HTTPException(429, "بلغت الحد اليومي لمكافآت الحضور؛ يمكنك متابعة اللعب دون خسارة تقدمك")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "Profile missing")
        if event.get("mission_reward"):
            cash_reward, xp_reward = {
                "gang_supply_intercept": (850, 70),
                "joint_faction_operations": (800, 65),
                "city_supply_convoy": (750, 60),
            }.get(event_key, (700, 55))
        else:
            cash_reward, xp_reward = (350, 30) if event["category"] in {"social", "exploration"} else (500, 40)
        if int(profile.cash) + cash_reward > 2_000_000_000:
            raise HTTPException(409, "Wallet cap would be exceeded")
        changed = db.execute(text("""UPDATE v96_event_participants
            SET reward_claimed=1,reward_cash=:cash,reward_xp=:xp,updated_at=:now
            WHERE id=:id AND reward_claimed=0"""),
            {"cash": cash_reward, "xp": xp_reward, "now": int(now.timestamp()),
             "id": int(participant["id"])})
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "مكافأة هذه الفعالية صُرفت سابقاً")
        profile.cash = int(profile.cash) + cash_reward
        profile.xp = int(profile.xp) + xp_reward
        while profile.xp >= profile.level * 1000:
            profile.xp -= profile.level * 1000
            profile.level += 1
        db.add(WalletTransaction(account_id=account.id, amount=cash_reward,
            kind="live_event_attendance", reason=f"V96:{event_key}:{chosen_date}"))
        db.commit()
        return {"success": True, "event_key": event_key,
                "reward": {"cash": cash_reward, "xp": xp_reward},
                "cash": int(profile.cash), "xp": int(profile.xp), "level": int(profile.level),
                "daily_claims_used": int(claimed_today) + 1,
                "daily_claim_limit": DAILY_EVENT_REWARD_CAP}

    @app.get("/v96/events/{event_key}/roster")
    def v96_event_roster(event_key: str, event_date: str = Query(default=""),
                         account=Depends(current_account), db=Depends(db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        event = event_for_occurrence(event_key, chosen_date)
        if event["category"] != "gang":
            raise HTTPException(404, "Gang roster not found")
        identity = _event_identity(db, account, event, int(account.id))
        rows = db.execute(text("""SELECT p.account_id,p.role,p.created_at,
                COALESCE(pr.display_name,'لاعب') AS display_name
            FROM v96_event_participants p
            LEFT JOIN profiles pr ON pr.account_id=p.account_id
            WHERE p.server_id=:server AND p.occurrence_key=:occurrence
              AND p.gang_id=:gang
            ORDER BY p.created_at ASC,p.account_id ASC"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "gang": int(identity["gang_id"])}).mappings().all()
        roles = {str(row["role"]) for row in rows}
        return {"event_key": event_key, "gang_id": int(identity["gang_id"]),
                "crew_count": len(rows), "crew_minimum": int(event.get("crew_min", 4)),
                "crew_maximum": int(event.get("crew_max", 25)),
                "crew_ready": len(rows) >= int(event.get("crew_min", 4))
                    and (event_key != "diamond_facility" or DIAMOND_CORE_ROLES.issubset(roles)),
                "members": [dict(row) for row in rows]}
