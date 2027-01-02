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
    "hospital": {"name": "المستشفى المركزي", "x": 14.0, "y": 0.0, "z": -14.0, "radius": 65.0},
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

# Additional, single-faction field operations and public activities. These are
# separate from the fixed championship and Diamond Facility windows.
ADDITIONAL_WEEKLY_EVENTS = {
    0: [{
        "event_key": "police_city_patrol",
        "title_ar": "دورية أمن المدينة وجمع الأدلة",
        "category": "faction",
        "eligible_factions": ["police"],
        "faction_label_ar": "الشرطة",
        "start": "19:30",
        "duration_minutes": 30,
        "venue": "government",
        "description_ar": "دورية شرطة تبدأ بإحاطة العمليات، ثم نقطة مرور ميدانية، وتنتهي بتسليم محضر الأدلة.",
        "min_level": 11,
        "attendance_reward": False,
        "mission_reward": True,
        "min_participants": 1,
        "max_participants": 12,
        "system_ref": "v112",
    }],
    1: [{
        "event_key": "army_supply_escort",
        "title_ar": "مرافقة قافلة الإمداد العسكري",
        "category": "faction",
        "eligible_factions": ["army"],
        "faction_label_ar": "الجيش",
        "start": "21:00",
        "duration_minutes": 30,
        "venue": "harbor",
        "description_ar": "تحميل شحنة التدريب من الميناء، تأمين الطريق الصناعي، وتسليمها إلى مركز الإمداد.",
        "min_level": 11,
        "attendance_reward": False,
        "mission_reward": True,
        "min_participants": 2,
        "max_participants": 8,
        "system_ref": "v112",
    }],
    3: [{
        "event_key": "gang_smuggling_relay",
        "title_ar": "مسار التهريب الليلي",
        "category": "gang",
        "start": "21:30",
        "duration_minutes": 30,
        "venue": "industrial",
        "description_ar": "تشكيل فريق من العصابة، استلام حمولة موارد، نقلها عبر الميناء، ثم إخفاؤها في نقطة التسليم.",
        "min_level": 8,
        "attendance_reward": False,
        "mission_reward": True,
        "min_participants": 2,
        "max_participants": 8,
        "system_ref": "v112",
    }],
    4: [{
        "event_key": "guard_motorcade",
        "title_ar": "مرافقة الموكب الرسمي",
        "category": "faction",
        "eligible_factions": ["republican_guard"],
        "faction_label_ar": "الحرس الجمهوري",
        "start": "21:00",
        "duration_minutes": 30,
        "venue": "government",
        "description_ar": "توزيع نقاط الحماية، مرافقة الموكب عبر مسار المدينة، ثم تأكيد الوصول وتسليم سجل المهمة.",
        "min_level": 11,
        "attendance_reward": False,
        "mission_reward": True,
        "min_participants": 2,
        "max_participants": 8,
        "system_ref": "v112",
    }],
    6: [
        {
            "event_key": "ems_emergency_response",
            "title_ar": "استجابة الإسعاف للحوادث الكبرى",
            "category": "faction",
            "eligible_factions": ["ems"],
            "faction_label_ar": "الإسعاف",
            "start": "18:30",
            "duration_minutes": 30,
            "venue": "hospital",
            "description_ar": "استلام بلاغ طبي، الوصول إلى موقع الحالة، ثم نقل المصاب وتسليم الحالة إلى المستشفى.",
            "min_level": 11,
            "attendance_reward": False,
            "mission_reward": True,
            "min_participants": 2,
            "max_participants": 12,
            "system_ref": "v112",
        },
        {
            "event_key": "city_treasure_trail",
            "title_ar": "جولة معالم واكتشاف المدينة",
            "category": "public",
            "start": "21:00",
            "duration_minutes": 30,
            "venue": "city_theatre",
            "description_ar": "جولة استكشاف مدنية تمر عبر المسرح الوطني والمدينة القديمة وشارع المطاعم؛ لا قتال ولا أفضلية قتالية.",
            "min_level": 1,
            "attendance_reward": False,
            "mission_reward": True,
            "min_participants": 1,
            "max_participants": 40,
            "system_ref": "v112",
        },
    ],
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
    "police_city_patrol": [
        {"key": "operations_briefing", "title_ar": "استلام خطة الدورية من العمليات", "x": 900.0, "y": 0.0, "z": -800.0, "radius": 45.0, "minimum_travel_seconds": 10},
        {"key": "traffic_checkpoint", "title_ar": "تنظيم نقطة المرور في ساحة المدينة", "x": 62.0, "y": 0.0, "z": 14.0, "radius": 38.0, "minimum_travel_seconds": 22},
        {"key": "evidence_return", "title_ar": "تسليم محضر الدورية في المدينة القديمة", "x": -268.0, "y": 0.0, "z": 172.0, "radius": 38.0, "minimum_travel_seconds": 20},
    ],
    "army_supply_escort": [
        {"key": "load_training_supplies", "title_ar": "تحميل إمدادات التدريب من الميناء", "x": -4200.0, "y": 0.0, "z": 120.0, "radius": 45.0, "minimum_travel_seconds": 10},
        {"key": "secure_industrial_route", "title_ar": "تأمين نقطة الطريق الصناعي", "x": -4250.0, "y": 0.0, "z": -150.0, "radius": 45.0, "minimum_travel_seconds": 16},
        {"key": "deliver_military_supplies", "title_ar": "تسليم القافلة إلى مركز الإمداد", "x": 900.0, "y": 0.0, "z": -800.0, "radius": 55.0, "minimum_travel_seconds": 58},
    ],
    "guard_motorcade": [
        {"key": "motorcade_briefing", "title_ar": "استلام خطة الموكب الحكومي", "x": 900.0, "y": 0.0, "z": -800.0, "radius": 45.0, "minimum_travel_seconds": 10},
        {"key": "motorcade_city_route", "title_ar": "تأمين نقطة العبور في ساحة المدينة", "x": 62.0, "y": 0.0, "z": 14.0, "radius": 40.0, "minimum_travel_seconds": 22},
        {"key": "motorcade_arrival", "title_ar": "تأكيد الوصول وتسليم سجل الحماية", "x": -268.0, "y": 0.0, "z": 172.0, "radius": 40.0, "minimum_travel_seconds": 20},
    ],
    "ems_emergency_response": [
        {"key": "medical_dispatch", "title_ar": "استلام بلاغ الطوارئ من المستشفى", "x": 14.0, "y": 0.0, "z": -14.0, "radius": 38.0, "minimum_travel_seconds": 10},
        {"key": "patient_pickup", "title_ar": "الوصول إلى نقطة إسعاف الحالة", "x": -268.0, "y": 0.0, "z": 172.0, "radius": 42.0, "minimum_travel_seconds": 20},
        {"key": "hospital_handover", "title_ar": "تسليم الحالة إلى المستشفى", "x": 14.0, "y": 0.0, "z": -14.0, "radius": 38.0, "minimum_travel_seconds": 20},
    ],
    "gang_smuggling_relay": [
        {"key": "meet_supplier", "title_ar": "مقابلة المورد في المنطقة الصناعية", "x": -4250.0, "y": 0.0, "z": -150.0, "radius": 42.0, "minimum_travel_seconds": 10},
        {"key": "secure_cargo", "title_ar": "استلام الحمولة عند رصيف الميناء", "x": -4200.0, "y": 0.0, "z": 120.0, "radius": 42.0, "minimum_travel_seconds": 16},
        {"key": "hide_cargo", "title_ar": "إخفاء الحمولة في نقطة التسليم", "x": -4050.0, "y": 0.0, "z": 600.0, "radius": 45.0, "minimum_travel_seconds": 20},
    ],
    "city_treasure_trail": [
        {"key": "first_city_clue", "title_ar": "الوصول إلى المسرح الوطني", "x": 62.0, "y": 0.0, "z": 14.0, "radius": 36.0, "minimum_travel_seconds": 5},
        {"key": "old_town_clue", "title_ar": "استكشاف المدينة القديمة", "x": -268.0, "y": 0.0, "z": 172.0, "radius": 36.0, "minimum_travel_seconds": 16},
        {"key": "final_city_clue", "title_ar": "إنهاء جولة المعالم في شارع المطاعم", "x": 150.0, "y": 0.0, "z": -100.0, "radius": 36.0, "minimum_travel_seconds": 16},
    ],
}


class EventRegisterIn(BaseModel):
    role: str = Field(default="support", min_length=3, max_length=20)


class DiamondInteractIn(BaseModel):
    interaction_key: str = Field(min_length=4, max_length=32)
    vault_code: str = Field(default="", max_length=4)

class DiamondAlertIn(BaseModel):
    reason_key: str = Field(pattern="^(guard_spotted|camera_spotted|gunfire)$")

class DiamondRoleIn(BaseModel):
    role: str = Field(min_length=3, max_length=20)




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
    events.extend(dict(item) for item in ADDITIONAL_WEEKLY_EVENTS.get(day.weekday(), []))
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
    result.sort(key=lambda item: item["start_unix"])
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
        faction_id = str(membership.faction_id).strip().lower() if membership else ""
        if not membership or faction_id not in FACTIONS or not bool(membership.on_duty):
            raise HTTPException(403, "هذه العملية مخصصة لأفراد الفصائل الأربعة أثناء الخدمة")
        eligible_factions = {str(value).strip().lower() for value in event.get("eligible_factions", [])}
        if eligible_factions and faction_id not in eligible_factions:
            faction_label = str(event.get("faction_label_ar", "فصيل محدد"))
            raise HTTPException(403, f"هذه المهمة مخصصة لفصيل {faction_label} فقط")
        return {"faction_id": faction_id, "gang_id": None}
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
                              serialized_write_db_dep=None, award_xp=None):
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
        conn.execute(text(f"""CREATE TABLE IF NOT EXISTS v96_diamond_alert_cooldowns (
            id {id_column},
            server_id VARCHAR(32) NOT NULL,
            occurrence_key VARCHAR(80) NOT NULL,
            account_id INTEGER NOT NULL,
            last_alert_at INTEGER NOT NULL,
            UNIQUE(server_id,occurrence_key,account_id)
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
        "vault_keypad": {"x": 3000.0, "y": 0.0, "z": -1624.0, "radius": 6.0, "roles": {"technician", "assault"}},
        "diamond_case": {"x": 3012.0, "y": 0.0, "z": -1624.0, "radius": 5.0, "roles": {"cargo_guard", "driver"}},
        "pickup_bag": {"x": 3012.0, "y": 0.0, "z": -1624.0, "radius": 5.0, "roles": {"cargo_guard", "driver"}},
        "extraction_primary": {"x": 3120.0, "y": 0.0, "z": -1640.0, "radius": 9.0, "roles": {"driver", "cargo_guard"}},
        "extraction_secondary": {"x": 2880.0, "y": 0.0, "z": -1640.0, "radius": 9.0, "roles": {"driver", "cargo_guard"}},
    }
    DIAMOND_CARRIER_GRACE_SECONDS = 20
    DIAMOND_REWARD = {"cash": 4500, "diamonds": 2, "influence": 180, "material": "secured_diamond_crate"}

    def diamond_event_context(db, account, event_date: str, allow_prestart: bool = False):
        event = event_for_occurrence("diamond_facility", event_date)
        now, start, end = event_now(event)
        earliest = start - timedelta(minutes=15) if allow_prestart else start
        if now < earliest or now >= end:
            raise HTTPException(409, "تسجيل الحالة يفتح قبل الحدث بـ15 دقيقة؛ التفاعلات تبدأ 21:00 وتنتهي 22:00")
        identity = _event_identity(db, account, event, int(account.id))
        gang_id = int(identity["gang_id"])
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"wise_city_v96_diamond_roles:{account.server_id}:{event['occurrence_key']}:{gang_id}"})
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

    def diamond_live_position(db, account, interaction_key: str, marker_override=None):
        marker = marker_override or DIAMOND_INTERACTIONS.get(interaction_key)
        if not marker:
            raise HTTPException(422, "تفاعل منشأة غير معروف")
        medical = _one(db, "SELECT health,is_down FROM medical_states WHERE account_id=:account",
                       account=int(account.id))
        if medical and (bool(medical["is_down"]) or int(medical["health"]) <= 0):
            raise HTTPException(403, "لا يمكنك تنفيذ تفاعل المنشأة أثناء حالة السقوط الطبي")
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
             3012.0,0.0,-1624.0,0,:exit,:now,:now)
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
        last_seen = int(state["bag_last_seen_at"] or state["updated_at"])

        if down and same_server and fresh:
            db.execute(text("""UPDATE v96_diamond_facility_state
                SET bag_status='dropped',carrier_account_id=NULL,carrier_gang_id=NULL,
                    bag_x=:x,bag_y=:y,bag_z=:z,updated_at=:now
                WHERE id=:id AND bag_status='carried'"""),
                {"x": float(pose[0]), "y": float(pose[1]), "z": float(pose[2]),
                 "now": now, "id": int(state["id"])})
            db.execute(text("""INSERT INTO v96_diamond_audit
                (server_id,occurrence_key,gang_id,account_id,action_key,result_key,details,x,y,z,created_at)
                VALUES(:server,:occurrence,:gang,:account,'carrier_down','bag_dropped',
                       'carrier entered medical down state; bag dropped at last server pose',
                       :x,:y,:z,:now)"""),
                {"server": str(account_server_id), "occurrence": state["occurrence_key"],
                 "gang": int(state["carrier_gang_id"] or 0), "account": carrier_id,
                 "x": float(pose[0]), "y": float(pose[1]), "z": float(pose[2]), "now": now})
            state = dict(state)
            state.update({"bag_status": "dropped", "carrier_account_id": None,
                          "carrier_gang_id": None, "bag_x": float(pose[0]),
                          "bag_y": float(pose[1]), "bag_z": float(pose[2])})
            return state

        if same_server and fresh:
            elapsed = max(1, int(now) - last_seen)
            verified_distance = math.sqrt(
                (float(pose[0]) - float(state["bag_x"])) ** 2
                + (float(pose[1]) - float(state["bag_y"])) ** 2
                + (float(pose[2]) - float(state["bag_z"])) ** 2
            )
            if verified_distance / float(elapsed) > 5.4:
                # Carrier movement is server-checked; impossible speed drops
                # the single shipment at its last previously verified position.
                db.execute(text("""UPDATE v96_diamond_facility_state
                    SET bag_status='dropped',carrier_account_id=NULL,carrier_gang_id=NULL,updated_at=:now
                    WHERE id=:id AND bag_status='carried'"""),
                    {"now": now, "id": int(state["id"])})
                db.execute(text("""INSERT INTO v96_diamond_audit
                    (server_id,occurrence_key,gang_id,account_id,action_key,result_key,details,x,y,z,created_at)
                    VALUES(:server,:occurrence,:gang,:account,'carrier_speed_check','bag_dropped',
                           'carrier exceeded server-side cargo movement limit',
                           :x,:y,:z,:now)"""),
                    {"server": str(account_server_id), "occurrence": state["occurrence_key"],
                     "gang": int(state["carrier_gang_id"] or 0), "account": carrier_id,
                     "x": float(state["bag_x"]), "y": float(state["bag_y"]),
                     "z": float(state["bag_z"]), "now": now})
                state = dict(state)
                state.update({"bag_status": "dropped", "carrier_account_id": None,
                              "carrier_gang_id": None})
                return state

            db.execute(text("""UPDATE v96_diamond_facility_state
                SET bag_x=:x,bag_y=:y,bag_z=:z,bag_last_seen_at=:now,updated_at=:now
                WHERE id=:id AND bag_status='carried'"""),
                {"x": float(pose[0]), "y": float(pose[1]), "z": float(pose[2]),
                 "now": now, "id": int(state["id"])})
            state = dict(state)
            state.update({"bag_x": float(pose[0]), "bag_y": float(pose[1]),
                          "bag_z": float(pose[2]), "bag_last_seen_at": now})
            return state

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

    def diamond_state_payload(db, event, team, global_state, server_id: str):
        contributions = db.execute(text("""SELECT account_id,action_count,last_action
            FROM v96_diamond_contributions
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang
            ORDER BY action_count DESC,account_id ASC"""),
            {"server": str(server_id), "occurrence": event["occurrence_key"],
             "gang": int(team["gang_id"])}).mappings().all()
        return {
            "success": True, "version": "V96-DIAMOND",
            "playable_objectives_enabled": True,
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

    @app.post("/v96/diamond/role")
    def v96_diamond_role(data: DiamondRoleIn, event_date: str = Query(default=""),
                          account=Depends(current_account), db=Depends(write_db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        event = event_for_occurrence("diamond_facility", chosen_date)
        now = datetime.now(GAME_TIMEZONE)
        start = datetime.fromtimestamp(event["start_unix"], GAME_TIMEZONE)
        if now < start - timedelta(minutes=15) or now >= start:
            raise HTTPException(409, "يمكن تعديل أدوار الفريق قبل بداية العملية فقط")
        identity = _event_identity(db, account, event, int(account.id))
        gang_id = int(identity["gang_id"])
        participant = _one(db, """SELECT * FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence
              AND account_id=:account AND gang_id=:gang""",
            server=str(account.server_id), occurrence=event["occurrence_key"],
            account=int(account.id), gang=gang_id)
        if not participant:
            raise HTTPException(403, "يجب التسجيل في فريق منشأة الألماس قبل تعديل الدور")
        role = data.role.strip().lower()
        if role not in DIAMOND_ALL_ROLES:
            raise HTTPException(422, "الدور المحدد غير معتمد لفريق العملية")
        occupied = _one(db, """SELECT account_id FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang
              AND role=:role AND account_id<>:account""",
            server=str(account.server_id), occurrence=event["occurrence_key"],
            gang=gang_id, role=role, account=int(account.id))
        if occupied and role != "support":
            raise HTTPException(409, "هذا الدور محجوز لعضو آخر؛ اختر دوراً آخر")
        try:
            changed = db.execute(text("""UPDATE v96_event_participants
                SET role=:role,updated_at=:now
                WHERE server_id=:server AND occurrence_key=:occurrence
                  AND account_id=:account AND gang_id=:gang"""),
                {"role": role, "now": int(now.timestamp()), "server": str(account.server_id),
                 "occurrence": event["occurrence_key"], "account": int(account.id),
                 "gang": gang_id})
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "حجز عضو آخر هذا الدور قبل تحديثك؛ اختر دوراً بديلاً")
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "تغير تسجيل الفريق؛ حدّث القائمة وحاول مجدداً")
        roles = db.execute(text("""SELECT role FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "gang": gang_id}).scalars().all()
        missing = sorted(DIAMOND_CORE_ROLES - {str(value) for value in roles})
        db.commit()
        return {
            "success": True, "event_key": "diamond_facility",
            "your_role": role, "crew_ready": not missing,
            "missing_roles": missing,
            "notice_ar": "تم تحديث دورك. " + ("الفريق جاهز للعملية." if not missing else "لا تزال أدوار أساسية ناقصة.")
        }

    @app.get("/v96/diamond/state")
    def v96_diamond_state(event_date: str = Query(default=""),
                          account=Depends(current_account), db=Depends(write_db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        scheduled_event = event_for_occurrence("diamond_facility", chosen_date)
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"wise_city_v96_diamond_global:{account.server_id}:{scheduled_event['occurrence_key']}"})
        event, now, identity, participant, team, roster, intelligence = diamond_event_context(
            db, account, chosen_date, allow_prestart=True)
        state = diamond_ensure_global_state(db, account, event, now)
        state = diamond_reconcile_carrier(db, str(account.server_id), state, int(now.timestamp()))
        db.commit()
        team = _one(db, """SELECT * FROM v96_diamond_team_state
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang""",
            server=str(account.server_id), occurrence=event["occurrence_key"],
            gang=int(identity["gang_id"]))
        payload = diamond_state_payload(db, event, dict(team), state, str(account.server_id))
        payload["verified_intelligence"] = intelligence
        payload["crew"] = {
            "count": len(roster), "minimum": int(event["crew_min"]),
            "maximum": int(event["crew_max"]),
            "roles_ready": sorted(DIAMOND_CORE_ROLES),
            "members": [{"account_id": int(row["account_id"]), "role": str(row["role"])} for row in roster],
        }
        return payload

    @app.post("/v96/diamond/alert")
    def v96_diamond_alert(data: DiamondAlertIn, event_date: str = Query(default=""),
                          account=Depends(current_account), db=Depends(write_db_dep)):
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        scheduled_event = event_for_occurrence("diamond_facility", chosen_date)
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"wise_city_v96_diamond_global:{account.server_id}:{scheduled_event['occurrence_key']}"})
        event, now, identity, participant, team, roster, intelligence = diamond_event_context(
            db, account, chosen_date)
        alert_marker = {"x": 3000.0, "y": 0.0, "z": -1640.0, "radius": 72.0}
        pose, _ = diamond_live_position(db, account, "guard_alert", marker_override=alert_marker)
        now_epoch = int(now.timestamp())
        previous = _one(db, """SELECT last_alert_at FROM v96_diamond_alert_cooldowns
            WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account""",
            server=str(account.server_id), occurrence=event["occurrence_key"],
            account=int(account.id))
        if previous and now_epoch - int(previous["last_alert_at"]) < 8:
            db.commit()
            return {
                "success": True, "throttled": True,
                "retry_after_seconds": max(1, 8 - (now_epoch - int(previous["last_alert_at"]))),
                "notice_ar": "وصل بلاغ أمني حديث؛ يجري تحديث مستوى الإنذار.",
            }
        db.execute(text("""INSERT INTO v96_diamond_alert_cooldowns
            (server_id,occurrence_key,account_id,last_alert_at)
            VALUES(:server,:occurrence,:account,:now)
            ON CONFLICT(server_id,occurrence_key,account_id)
            DO UPDATE SET last_alert_at=:now"""),
            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
             "account": int(account.id), "now": now_epoch})
        state = diamond_ensure_global_state(db, account, event, now)
        db.execute(text("""UPDATE v96_diamond_facility_state
            SET alarm_level=CASE WHEN alarm_level < 3 THEN alarm_level+1 ELSE 3 END,
                updated_at=:now WHERE id=:id"""),
            {"now": now_epoch, "id": int(state["id"])})
        reason_labels = {
            "guard_spotted": "دورية الحراسة رصدت حركة مشتبه بها",
            "camera_spotted": "كاميرا مراقبة رصدت لاعباً داخل المنشأة",
            "gunfire": "تم رصد إطلاق نار قرب المنشأة",
        }
        diamond_audit(db, account, event, int(identity["gang_id"]),
                      "security_alert", data.reason_key, reason_labels[data.reason_key],
                      pose, now_epoch)
        diamond_contribute(db, account, event, identity["gang_id"], "security_alert", now_epoch)
        updated = _one(db, """SELECT alarm_level FROM v96_diamond_facility_state WHERE id=:id""",
                        id=int(state["id"]))
        db.commit()
        return {
            "success": True, "throttled": False,
            "alarm_level": int(updated["alarm_level"]) if updated else 0,
            "reason_key": data.reason_key,
            "notice_ar": reason_labels[data.reason_key],
        }

    @app.post("/v96/diamond/interact")
    def v96_diamond_interact(data: DiamondInteractIn, event_date: str = Query(default=""),
                             account=Depends(current_account), db=Depends(write_db_dep)):
        interaction_key = data.interaction_key.strip().lower()
        if interaction_key not in DIAMOND_INTERACTIONS:
            raise HTTPException(422, "تفاعل منشأة الألماس غير معروف")
        chosen_date = event_date or datetime.now(GAME_TIMEZONE).date().isoformat()
        scheduled_event = event_for_occurrence("diamond_facility", chosen_date)
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"wise_city_v96_diamond_global:{account.server_id}:{scheduled_event['occurrence_key']}"})
        event, now, identity, participant, team, roster, intelligence = diamond_event_context(
            db, account, chosen_date)
        marker = DIAMOND_INTERACTIONS[interaction_key]
        role = str(participant["role"]).strip().lower()
        if role not in marker["roles"]:
            raise HTTPException(403, detail={
                "message": "هذا التفاعل يتطلب دوراً مختلفاً داخل فريق العملية.",
                "required_roles": sorted(marker["roles"]), "your_role": role,
            })
        now_epoch = int(now.timestamp())
        state = _one(db, """SELECT * FROM v96_diamond_facility_state
            WHERE server_id=:server AND occurrence_key=:occurrence""",
            server=str(account.server_id), occurrence=event["occurrence_key"])
        if interaction_key == "pickup_bag":
            if not state:
                raise HTTPException(404, "لا توجد حقيبة ألماس في موقع الحدث")
            state = diamond_reconcile_carrier(db, str(account.server_id), dict(state), now_epoch)
            if state["bag_status"] != "dropped":
                raise HTTPException(409, "لا توجد حقيبة ساقطة قابلة للالتقاط حالياً")
            marker = {"x": float(state["bag_x"]), "y": float(state["bag_y"]),
                      "z": float(state["bag_z"]), "radius": 5.5}
            pose, _ = diamond_live_position(db, account, interaction_key, marker_override=marker)
        else:
            pose, _ = diamond_live_position(db, account, interaction_key)
        if team["phase"] in {"failed", "completed"}:
            raise HTTPException(409, "محاولة هذه العصابة منتهية ولا يمكن إعادة تشغيلها في النافذة نفسها")
        if interaction_key == "front_gate":
            state = diamond_ensure_global_state(db, account, event, now)
            db.execute(text("""UPDATE v96_diamond_team_state
                SET phase='infiltration',access_card_verified=1,updated_at=:now
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                {"now": now_epoch, "server": str(account.server_id),
                 "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
            db.execute(text("""UPDATE v96_diamond_facility_state
                SET phase=CASE WHEN phase='approach' THEN 'infiltration' ELSE phase END,
                    updated_at=:now WHERE id=:id"""),
                {"now": now_epoch, "id": int(state["id"])})
            result_key = "access_granted"
            details = "verified seven-day industrial, smuggling and resources preparation"
        else:
            if not state:
                raise HTTPException(409, "ابدأ العملية من بوابة المنشأة أولاً")
            state = diamond_reconcile_carrier(db, str(account.server_id), dict(state), now_epoch)
            if interaction_key == "security_terminal":
                if team["phase"] not in {"infiltration", "control"}:
                    raise HTTPException(409, "يجب دخول المنشأة قبل غرفة التحكم")
                disabled_until = now_epoch + 120
                db.execute(text("""UPDATE v96_diamond_team_state
                    SET phase='control',cameras_disabled_until=:until,updated_at=:now
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                    {"until": disabled_until, "now": now_epoch, "server": str(account.server_id),
                     "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
                db.execute(text("""UPDATE v96_diamond_facility_state
                    SET phase='control',updated_at=:now WHERE id=:id"""),
                    {"now": now_epoch, "id": int(state["id"])})
                result_key = "cameras_disabled"
                details = f"security cameras disabled until {disabled_until}"
            elif interaction_key == "admin_console":
                if int(team["cameras_disabled_until"]) < now_epoch:
                    db.execute(text("""UPDATE v96_diamond_facility_state
                        SET alarm_level=CASE WHEN alarm_level < 3 THEN alarm_level+1 ELSE 3 END,updated_at=:now WHERE id=:id"""),
                        {"now": now_epoch, "id": int(state["id"])})
                    diamond_audit(db, account, event, identity["gang_id"], interaction_key,
                                  "exposed", "terminal reached while cameras were active", pose, now_epoch)
                    db.commit()
                    return {"success": False, "alarm_raised": True,
                            "notice_ar": "الكاميرات عادت للعمل؛ ارتفع مستوى الإنذار."}
                if team["phase"] not in {"control", "admin"}:
                    raise HTTPException(409, "عطّل الكاميرات أولاً ثم افتح لوحة الإدارة")
                db.execute(text("""UPDATE v96_diamond_team_state
                    SET phase='admin',code_revealed=1,updated_at=:now
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                    {"now": now_epoch, "server": str(account.server_id),
                     "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
                result_key = "vault_code_revealed"
                details = "four-digit vault code disclosed to registered technician at admin console"
            elif interaction_key == "laser_panel":
                if not int(team["code_revealed"]) or team["phase"] not in {"admin", "vault"}:
                    raise HTTPException(409, "افتح لوحة الإدارة واحصل على الرمز قبل تعطيل الليزر")
                db.execute(text("""UPDATE v96_diamond_team_state
                    SET phase='vault',laser_disabled=1,updated_at=:now
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                    {"now": now_epoch, "server": str(account.server_id),
                     "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
                result_key = "laser_bypassed"
                details = "laser circuit bypassed using verified resources preparation"
            elif interaction_key == "vault_keypad":
                if (not int(team["access_card_verified"]) or not int(team["code_revealed"])
                        or not int(team["laser_disabled"])):
                    raise HTTPException(409, "الخزنة تتطلب بطاقة الوصول والرمز وتعطيل دائرة الليزر")
                supplied = data.vault_code.strip()
                if len(supplied) != 4 or not supplied.isdigit():
                    raise HTTPException(422, "أدخل الرمز المكون من أربعة أرقام")
                if supplied != str(state["vault_code"]):
                    attempts = int(team["code_attempts"]) + 1
                    failed = attempts >= 3
                    db.execute(text("""UPDATE v96_diamond_team_state
                        SET code_attempts=:attempts,phase=:phase,updated_at=:now
                        WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                        {"attempts": attempts, "phase": "failed" if failed else "vault",
                         "now": now_epoch, "server": str(account.server_id),
                         "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
                    db.execute(text("""UPDATE v96_diamond_facility_state
                        SET alarm_level=CASE WHEN alarm_level < 3 THEN alarm_level+1 ELSE 3 END,updated_at=:now WHERE id=:id"""),
                        {"now": now_epoch, "id": int(state["id"])})
                    if failed:
                        db.execute(text("""UPDATE v96_gang_event_attempts
                            SET status='failed' WHERE server_id=:server AND occurrence_key=:occurrence
                              AND gang_id=:gang"""),
                            {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                             "gang": int(identity["gang_id"])})
                    diamond_audit(db, account, event, identity["gang_id"], interaction_key,
                                  "code_rejected", f"attempt {attempts}/3", pose, now_epoch)
                    db.commit()
                    return {"success": False, "code_attempts": attempts,
                            "attempts_remaining": max(0, 3 - attempts),
                            "alarm_level": min(3, int(state["alarm_level"]) + 1),
                            "team_failed": failed,
                            "notice_ar": "الرمز غير صحيح؛ تم تسجيل المحاولة ورفع الإنذار."}
                if str(state["bag_status"]) == "sealed":
                    db.execute(text("""UPDATE v96_diamond_facility_state
                        SET phase='vault_open',bag_status='available',vault_code='----',updated_at=:now
                        WHERE id=:id AND bag_status='sealed'"""),
                        {"now": now_epoch, "id": int(state["id"])})
                db.execute(text("""UPDATE v96_diamond_team_state
                    SET phase='haul',vault_opened=1,updated_at=:now
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                    {"now": now_epoch, "server": str(account.server_id),
                     "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
                result_key = "vault_opened"
                details = "vault keypad accepted the server-held one-time code"
            elif interaction_key in {"diamond_case", "pickup_bag"}:
                if str(state["bag_status"]) == "carried" and int(state["carrier_account_id"] or 0) != int(account.id):
                    raise HTTPException(409, "حقيبة الألماس يحملها لاعب آخر حالياً")
                if interaction_key == "pickup_bag" and str(state["bag_status"]) != "dropped":
                    raise HTTPException(409, "الحقيبة ليست ساقطة الآن")
                if interaction_key == "diamond_case" and str(state["bag_status"]) not in {"available", "carried"}:
                    raise HTTPException(409, "حقيبة الشحنة ليست متاحة لهذا التفاعل")
                if str(state["bag_status"]) == "available" and not int(team["vault_opened"]):
                    raise HTTPException(403, "يجب أن تفتح عصابتك الخزنة قبل أخذ الحقيبة")
                if str(state["bag_status"]) == "dropped" and interaction_key != "pickup_bag":
                    raise HTTPException(409, "الحقيبة سقطت؛ استخدم علامة الالتقاط الديناميكية")
                db.execute(text("""UPDATE v96_diamond_facility_state
                    SET bag_status='carried',carrier_account_id=:account,carrier_gang_id=:gang,
                        bag_x=:x,bag_y=:y,bag_z=:z,bag_last_seen_at=:now,
                        phase='haul',updated_at=:now WHERE id=:id"""),
                    {"account": int(account.id), "gang": int(identity["gang_id"]),
                     "x": float(pose[0]), "y": float(pose[1]), "z": float(pose[2]),
                     "now": now_epoch, "id": int(state["id"])})
                db.execute(text("""UPDATE v96_diamond_team_state
                    SET phase='extraction',vault_opened=1,updated_at=:now
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                    {"now": now_epoch, "server": str(account.server_id),
                     "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
                result_key = "cargo_picked_up"
                details = "physical shipment bag picked up by registered crew member"
            elif interaction_key in {"extraction_primary", "extraction_secondary"}:
                if (str(state["bag_status"]) != "carried"
                        or int(state["carrier_account_id"] or 0) != int(account.id)
                        or int(state["carrier_gang_id"] or 0) != int(identity["gang_id"])):
                    raise HTTPException(403, "حامل الحقيبة المسجل وحده يستطيع تسليم الشحنة")
                if interaction_key != str(state["exit_key"]):
                    db.execute(text("""UPDATE v96_diamond_facility_state
                        SET alarm_level=CASE WHEN alarm_level < 3 THEN alarm_level+1 ELSE 3 END,updated_at=:now WHERE id=:id"""),
                        {"now": now_epoch, "id": int(state["id"])})
                    diamond_audit(db, account, event, identity["gang_id"], interaction_key,
                                  "exit_rejected", "wrong exit selected for this event", pose, now_epoch)
                    db.commit()
                    return {"success": False, "correct_exit": False,
                            "notice_ar": "هذا المخرج مغلق في هذه العملية؛ اتبع مسار الاستخراج الآخر."}
                claim = db.execute(text("""UPDATE v96_diamond_facility_state
                    SET bag_status='delivered',phase='completed',delivered_at=:now,
                        rewarded_gang_id=:gang,updated_at=:now
                    WHERE id=:id AND bag_status='carried' AND carrier_account_id=:account
                      AND rewarded_gang_id IS NULL"""),
                    {"now": now_epoch, "gang": int(identity["gang_id"]),
                     "id": int(state["id"]), "account": int(account.id)})
                if claim.rowcount != 1:
                    db.rollback()
                    raise HTTPException(409, "تم تسليم الشحنة أو تغيير حاملها بالفعل")
                team_claim = db.execute(text("""UPDATE v96_diamond_team_state
                    SET phase='completed',reward_claimed=1,updated_at=:now
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang
                      AND reward_claimed=0"""),
                    {"now": now_epoch, "server": str(account.server_id),
                     "occurrence": event["occurrence_key"], "gang": int(identity["gang_id"])})
                if team_claim.rowcount != 1:
                    db.rollback()
                    raise HTTPException(409, "مكافأة هذه العصابة صُرفت سابقاً")
                reward = DIAMOND_REWARD
                db.execute(text("""INSERT INTO v73_gang_economy(gang_id,updated_at)
                    VALUES(:gang,:now) ON CONFLICT(gang_id) DO NOTHING"""),
                    {"gang": int(identity["gang_id"]), "now": now_epoch})
                db.execute(text("""UPDATE v73_gang_economy
                    SET cash=cash+:cash,diamonds=diamonds+:diamonds,
                        influence=influence+:influence,updated_at=:now
                    WHERE gang_id=:gang"""),
                    {"cash": int(reward["cash"]), "diamonds": int(reward["diamonds"]),
                     "influence": int(reward["influence"]), "now": now_epoch,
                     "gang": int(identity["gang_id"])})
                for currency, amount in (("cash", int(reward["cash"])),
                                         ("diamonds", int(reward["diamonds"])),
                                         ("influence", int(reward["influence"]))):
                    db.execute(text("""INSERT INTO v73_gang_ledger
                        (gang_id,account_id,currency,delta,reason,created_at)
                        VALUES(:gang,:account,:currency,:delta,:reason,:now)"""),
                        {"gang": int(identity["gang_id"]), "account": int(account.id),
                         "currency": currency, "delta": amount,
                         "reason": "diamond_facility:" + str(state["bag_id"]), "now": now_epoch})
                db.execute(text("""INSERT INTO v73_gang_inventory(gang_id,item_key,quantity)
                    VALUES(:gang,:item,1)
                    ON CONFLICT(gang_id,item_key)
                    DO UPDATE SET quantity=v73_gang_inventory.quantity+1"""),
                    {"gang": int(identity["gang_id"]), "item": str(reward["material"])})
                db.execute(text("""UPDATE v96_gang_event_attempts SET status='completed'
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                    {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                     "gang": int(identity["gang_id"])})
                diamond_audit(db, account, event, identity["gang_id"], interaction_key,
                              "shipment_delivered", f"reward:{reward}", pose, now_epoch)
                diamond_contribute(db, account, event, identity["gang_id"], "shipment_delivered", now_epoch)
                db.commit()
                return {"success": True, "event_key": "diamond_facility",
                        "status": "completed", "bag_id": str(state["bag_id"]),
                        "reward": {"cash": int(reward["cash"]), "diamonds": int(reward["diamonds"]),
                                   "influence": int(reward["influence"]), "material": reward["material"]},
                        "notice_ar": "تم تسليم حقيبة الألماس وتسجيل مكافأة العصابة في خزنتها V79."}
            else:
                raise HTTPException(422, "تفاعل غير مدعوم في هذه المرحلة")

        diamond_contribute(db, account, event, identity["gang_id"], interaction_key, now_epoch)
        diamond_audit(db, account, event, identity["gang_id"], interaction_key,
                      result_key, details, pose, now_epoch)
        db.commit()
        team = _one(db, """SELECT * FROM v96_diamond_team_state
            WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang""",
            server=str(account.server_id), occurrence=event["occurrence_key"],
            gang=int(identity["gang_id"]))
        state = _one(db, """SELECT * FROM v96_diamond_facility_state
            WHERE server_id=:server AND occurrence_key=:occurrence""",
            server=str(account.server_id), occurrence=event["occurrence_key"])
        response = diamond_state_payload(db, event, dict(team), dict(state), str(account.server_id))
        response["interaction_result"] = result_key
        response["notice_ar"] = {
            "access_granted": "تم اعتماد بطاقة الوصول؛ وصل الفريق إلى المنطقة الأمنية.",
            "cameras_disabled": "تم تعطيل كاميرات القطاع مؤقتاً.",
            "vault_code_revealed": "تم استخراج رمز الخزنة من مكتب الإدارة.",
            "laser_bypassed": "تم تجاوز دائرة الليزر.",
            "vault_opened": "فُتحت الخزنة؛ الشحنة الواحدة أصبحت متاحة.",
            "cargo_picked_up": "أصبحت حقيبة الألماس معك؛ تحرك إلى المخرج المعتمد.",
        }.get(result_key, "تم اعتماد التفاعل من الخادم.")
        if interaction_key == "admin_console":
            response["vault_code"] = str(state["vault_code"])
        return response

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
        event_profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if event_profile is None:
            raise HTTPException(404, "ملف اللاعب غير موجود")
        if int(event_profile.level or 1) < int(event.get("min_level", 1)):
            raise HTTPException(403, f"تتطلب هذه الفعالية المستوى {int(event.get('min_level', 1))} على الأقل")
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
                "success": True, "event_key": event_key, "event_date": chosen_date,
                "occurrence_key": event["occurrence_key"], "role": role,
                "gang_id": int(identity["gang_id"]), "crew_count": crew_count,
                "crew_minimum": int(event["crew_min"]), "crew_maximum": int(event["crew_max"]),
                "core_roles_assigned": sorted(DIAMOND_CORE_ROLES & set(core_roles)),
                "crew_ready": ready,
                "verified_intelligence": intelligence,
                "playable_objectives_enabled": True,
                "notice_ar": ("اكتمل الفريق وتوزعت الأدوار الأساسية؛ يمكنكم بدء العملية عند فتح الموعد." if ready else "تم تسجيلك في عملية الألماس؛ ننتظر بقية الأعضاء وتوزيع أدوار الكشاف والتقني والاقتحام والسائق قبل بدء العملية."),
            }

        existing = _one(db, """SELECT id FROM v96_event_participants
            WHERE server_id=:server AND occurrence_key=:occurrence AND account_id=:account""",
            server=str(account.server_id), occurrence=event["occurrence_key"], account=int(account.id))
        if existing:
            raise HTTPException(409, "أنت مسجل بالفعل في هذه الفعالية")
        if event_key in {"gang_smuggling_relay", "police_city_patrol", "army_supply_escort",
                         "guard_motorcade", "ems_emergency_response", "city_treasure_trail"}:
            gang_scoped = event_key == "gang_smuggling_relay"
            capacity_scope = (f":gang:{identity['gang_id']}" if gang_scoped else "")
            if engine.dialect.name == "postgresql":
                db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                    {"lock_key": f"wise_city_v112_event_capacity:{account.server_id}:{event['occurrence_key']}{capacity_scope}"})
            if gang_scoped:
                current_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                    WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                    {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                     "gang": int(identity["gang_id"])}).scalar() or 0
            else:
                current_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                    WHERE server_id=:server AND occurrence_key=:occurrence"""),
                    {"server": str(account.server_id), "occurrence": event["occurrence_key"]}).scalar() or 0
            if int(current_count) >= int(event.get("max_participants", 40)):
                raise HTTPException(409, "اكتمل عدد المشاركين المسموح لهذه الفعالية")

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
        if event_key in {"gang_supply_intercept", "gang_smuggling_relay"}:
            crew_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND gang_id=:gang"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "gang": int(participant["gang_id"])}).scalar() or 0
            if int(crew_count) < 2:
                raise HTTPException(409, "تتطلب المهمة تسجيل عضوين نشطين على الأقل من العصابة نفسها")
        if event_key in {"army_supply_escort", "guard_motorcade", "ems_emergency_response"}:
            faction_count = db.execute(text("""SELECT COUNT(*) FROM v96_event_participants
                WHERE server_id=:server AND occurrence_key=:occurrence AND faction_id=:faction"""),
                {"server": str(account.server_id), "occurrence": event["occurrence_key"],
                 "faction": str(identity["faction_id"])}).scalar() or 0
            if int(faction_count) < int(event.get("min_participants", 2)):
                raise HTTPException(409, "تتطلب المهمة تسجيل العدد الأدنى من أعضاء الفصيل نفسه")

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
                "police_city_patrol": (650, 60),
                "army_supply_escort": (700, 65),
                "guard_motorcade": (650, 60),
                "ems_emergency_response": (700, 65),
                "gang_smuggling_relay": (800, 70),
                "city_treasure_trail": (450, 45),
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
        level_ups = award_xp(db, profile, xp_reward, "live_event") if award_xp else []
        if award_xp is None:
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
                "level_ups": level_ups,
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
