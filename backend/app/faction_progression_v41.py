"""V41 server-scoped faction roster and rank progression read API.

Membership ranks remain in the legacy one-based database representation in this
read-only layer. No salary, permission, or promotion semantics are changed here.
"""
from __future__ import annotations

import json
import os

from fastapi import Depends, HTTPException, Query
from sqlalchemy import select, func
from app.faction_service_points_v41 import install_service_point_tables, read_service_points
from app.faction_command_v42 import allowed_member_actions


RANKS = {
    "police": ["متدرب", "طالب شرطة", "ضابط شرطة أول", "ضابط شرطة ثانٍ", "عريف", "رقيب", "رقيب أول", "ملازم", "نقيب", "لواء", "قائد قطاع / آمر عام", "نائب رئيس الشرطة الثاني", "نائب رئيس الشرطة الأول", "رئيس الشرطة"],
    "army": ["مجند", "جندي", "جندي أول", "أخصائي", "عريف", "رقيب", "رقيب أول", "ملازم", "نقيب", "لواء", "فريق", "نائب القائد العام الثاني", "نائب القائد العام الأول", "القائد العام / جنرال"],
    "republican_guard": ["مجند", "جندي", "جندي أول", "أخصائي", "عريف", "رقيب", "رقيب أول", "ملازم", "نقيب", "لواء", "قائد قطاع / آمر حرس", "نائب قائد الحرس الجمهوري الثاني", "نائب قائد الحرس الجمهوري الأول", "قائد الحرس الجمهوري"],
    "ems": ["ممرض", "مسعف", "مسعف أول", "فني طبي", "طبيب متدرب", "طبيب مقيم", "طبيب", "طبيب أول", "أخصائي / جراح", "استشاري أول", "كبير الجراحين / رئيس قسم", "نائب كبير الأطباء الثاني", "نائب كبير الأطباء الأول", "كبير الأطباء"],
}
FACTION_NAMES = {"police": "الشرطة", "army": "الجيش", "republican_guard": "الحرس الجمهوري", "ems": "الطب والإسعاف"}

# Cumulative service-point targets for public ranks 0..13.
# Several varied duties per promotion; leadership remains manual.
DEFAULT_RANK_THRESHOLDS = {
    "police": [0, 120, 300, 550, 850, 1200, 1600, 2100, 2700, 3400, 4200, 5100, 6100, 7300],
    "army": [0, 120, 300, 550, 850, 1200, 1600, 2100, 2700, 3400, 4200, 5100, 6100, 7300],
    "republican_guard": [0, 120, 300, 550, 850, 1200, 1600, 2100, 2700, 3400, 4200, 5100, 6100, 7300],
    "ems": [0, 120, 300, 550, 850, 1200, 1600, 2100, 2700, 3400, 4200, 5100, 6100, 7300],
}

# Milestone qualifications are earned by passing server-graded faction courses.
PROMOTION_QUALIFICATIONS = {
    "police": {2: "police_basic", 4: "police_traffic", 7: "swat_qualification"},
    "army": {2: "army_basic", 4: "army_logistics", 7: "army_operations"},
    "republican_guard": {2: "guard_security", 4: "guard_convoy", 7: "guard_operations"},
    "ems": {2: "ems_first_aid", 4: "ems_advanced", 5: "ems_emergency", 8: "ems_surgery"},
}
QUALIFICATION_LABELS = {
    "police_basic": "أساسيات الشرطة", "police_traffic": "تأهيل المرور", "swat_qualification": "تأهيل SWAT",
    "army_basic": "التدريب العسكري الأساسي", "army_logistics": "الإمداد والمستودعات", "army_operations": "قيادة العمليات",
    "guard_security": "حراسة المنشآت", "guard_convoy": "المرافقة والموكب", "guard_operations": "عمليات الحرس",
    "ems_first_aid": "الإسعاف الأولي والفرز", "ems_advanced": "تأهيل الطوارئ المتقدم",
    "ems_emergency": "تأهيل الاستجابة للطوارئ", "ems_surgery": "التأهيل الطبي التخصصي",
}


def rank_payload(faction_id: str, legacy_rank: int):
    names = RANKS.get(faction_id, [])
    index = max(0, min(int(legacy_rank or 1) - 1, len(names) - 1))
    return {"rank_number": index, "rank_name": names[index] if names else "غير محدد"}


def rank_thresholds_for_faction(faction_id: str, raw_config: str | None):
    try:
        configured = json.loads(raw_config or "{}")
    except (TypeError, ValueError):
        return None
    values = configured.get(faction_id) if isinstance(configured, dict) else None
    if not isinstance(values, list) or len(values) != 14:
        return None
    if any(type(value) is not int or value < 0 for value in values):
        return None
    if any(values[index] >= values[index + 1] for index in range(13)):
        return None
    return values


def register_v41(app, ns):
    Account = ns["Account"]
    Profile = ns["Profile"]
    FactionMembership = ns["FactionMembership"]
    current_account = ns["current_account"]
    db_dep = ns["db_dep"]
    live_world = ns["live_world"]
    engine = ns["engine"]
    service_point_balances, service_point_ledger = install_service_point_tables(Account.metadata, engine)

    @app.get("/v41/factions/members")
    def v41_faction_members(
        search: str = Query(default="", max_length=24),
        status: str = Query(default="all", pattern="^(all|online|offline)$"),
        sort: str = Query(default="rank_desc", pattern="^(rank_desc|rank_asc|name_asc|name_desc)$"),
        page: int = Query(default=1, ge=1),
        per_page: int = Query(default=25, ge=1, le=50),
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        actor = db.get(FactionMembership, account.id)
        if not actor or actor.faction_id not in RANKS:
            raise HTTPException(403, "عضوية أحد الفصائل الأربعة مطلوبة")
        # The account's selected server is the isolation boundary for every roster row.
        rows = db.execute(
            select(FactionMembership, Account, Profile)
            .join(Account, Account.id == FactionMembership.account_id)
            .join(Profile, Profile.account_id == Account.id)
            .where(
                FactionMembership.faction_id == actor.faction_id,
                Account.server_id == account.server_id,
            )
        ).all()
        actor_rank = int(actor.rank or 1) - 1
        search_matched = []
        needle = search.strip().casefold()
        for membership, member_account, profile in rows:
            is_online = member_account.id in live_world.by_account
            if needle and needle not in profile.display_name.casefold():
                continue
            rank = rank_payload(actor.faction_id, membership.rank)
            reprimands_table = Account.metadata.tables.get("faction_member_reprimands")
            reprimand_count = 0
            if reprimands_table is not None:
                reprimand_count = int(db.scalar(
                    select(func.count()).select_from(reprimands_table).where(
                        reprimands_table.c.account_id == member_account.id,
                        reprimands_table.c.faction_id == actor.faction_id,
                    )
                ) or 0)
            entry = {
                "character_name": profile.display_name,
                "rank_number": rank["rank_number"],
                "rank_name": rank["rank_name"],
                "online": is_online,
                "on_duty": bool(membership.on_duty),
                "reprimands": reprimand_count,
            }
            # Actions are computed from the same policy used by the mutation endpoints.
            entry["allowed_actions"] = allowed_member_actions(actor_rank, rank["rank_number"])
            if entry["allowed_actions"]:
                entry["target_account_id"] = int(member_account.id)
            search_matched.append(entry)
        # Header counts stay stable while the user switches the online/offline filter.
        total = len(search_matched)
        online_count = sum(1 for item in search_matched if item["online"])
        members = [
            item for item in search_matched
            if status == "all" or (status == "online" and item["online"]) or (status == "offline" and not item["online"])
        ]
        if sort == "rank_desc":
            members.sort(key=lambda x: (-x["rank_number"], x["character_name"].casefold()))
        elif sort == "rank_asc":
            members.sort(key=lambda x: (x["rank_number"], x["character_name"].casefold()))
        elif sort == "name_desc":
            members.sort(key=lambda x: x["character_name"].casefold(), reverse=True)
        else:
            members.sort(key=lambda x: x["character_name"].casefold())
        start = (page - 1) * per_page
        return {
            "faction_id": actor.faction_id,
            "faction_name": FACTION_NAMES[actor.faction_id],
            "actor_rank": actor_rank,
            "can_add_members": actor_rank >= 10,
            "can_read_audit": actor_rank >= 11,
            "total": total,
            "online": online_count,
            "offline": total - online_count,
            "page": page,
            "per_page": per_page,
            "pages": (total + per_page - 1) // per_page,
            "members": members[start:start + per_page],
        }

    @app.get("/v41/factions/service-points/ledger")
    def v41_faction_service_point_ledger(
        limit: int = Query(default=10, ge=1, le=50),
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        membership = db.get(FactionMembership, account.id)
        if not membership or membership.faction_id not in RANKS:
            raise HTTPException(403, "عضوية أحد الفصائل الأربعة مطلوبة")
        rows = db.execute(
            select(service_point_ledger.c.points, service_point_ledger.c.source, service_point_ledger.c.created_at)
            .where(
                service_point_ledger.c.account_id == account.id,
                service_point_ledger.c.faction_id == membership.faction_id,
            )
            .order_by(service_point_ledger.c.created_at.desc(), service_point_ledger.c.id.desc())
            .limit(limit)
        ).mappings().all()
        return {
            "faction_id": membership.faction_id,
            "entries": [
                {"points": int(row["points"]), "source": row["source"], "created_at": int(row["created_at"])}
                for row in rows
            ],
        }

    @app.get("/v41/factions/progression")
    def v41_faction_progression(account=Depends(current_account), db=Depends(db_dep)):
        membership = db.get(FactionMembership, account.id)
        if not membership or membership.faction_id not in RANKS:
            raise HTTPException(403, "عضوية أحد الفصائل الأربعة مطلوبة")
        rank = rank_payload(membership.faction_id, membership.rank)
        names = RANKS[membership.faction_id]
        service_points = read_service_points(db, service_point_balances, service_point_ledger, account.id, membership.faction_id)
        configured_thresholds = os.getenv("FACTION_RANK_POINT_THRESHOLDS")
        if not configured_thresholds:
            configured_thresholds = json.dumps(DEFAULT_RANK_THRESHOLDS)
        faction_thresholds = rank_thresholds_for_faction(
            membership.faction_id, configured_thresholds
        )
        thresholds_valid = faction_thresholds is not None
        next_rank_number = rank["rank_number"] + 1
        next_threshold = faction_thresholds[next_rank_number] if thresholds_valid and next_rank_number < 14 else None
        points_remaining = max(0, next_threshold - service_points) if next_threshold is not None else None
        qualification_map = PROMOTION_QUALIFICATIONS.get(membership.faction_id, {})
        required_qualification = qualification_map.get(next_rank_number)
        training_table = Account.metadata.tables.get("v23_faction_training")
        completed_qualifications = set()
        if training_table is not None:
            completed_qualifications = set(db.scalars(
                select(training_table.c.course_id).where(
                    training_table.c.account_id == account.id,
                    training_table.c.faction_id == membership.faction_id,
                    training_table.c.passed == True,
                )
            ).all())
        qualification_required = bool(required_qualification)
        qualification_completed = bool(required_qualification and required_qualification in completed_qualifications)
        promotion_eligible = bool(
            next_threshold is not None and service_points >= next_threshold
            and (not qualification_required or qualification_completed)
        )
        member_ids = db.scalars(
            select(FactionMembership.account_id)
            .join(Account, Account.id == FactionMembership.account_id)
            .where(FactionMembership.faction_id == membership.faction_id, Account.server_id == account.server_id)
        ).all()
        member_count_total = len(member_ids)
        member_count_online = sum(1 for member_id in member_ids if member_id in live_world.by_account)
        counts = db.execute(
            select(FactionMembership.rank, func.count(FactionMembership.account_id))
            .join(Account, Account.id == FactionMembership.account_id)
            .where(
                FactionMembership.faction_id == membership.faction_id,
                Account.server_id == account.server_id,
            )
            .group_by(FactionMembership.rank)
        ).all()
        distribution = []
        for legacy_rank, count in counts:
            item = rank_payload(membership.faction_id, legacy_rank)
            distribution.append({**item, "members": int(count)})
        return {
            "faction_id": membership.faction_id,
            "faction_name": FACTION_NAMES[membership.faction_id],
            **rank,
            "next_rank": ({"rank_number": next_rank_number, "rank_name": names[next_rank_number]} if next_rank_number < len(names) else None),
            "service_points": service_points,
            "next_rank_required_points": next_threshold,
            "points_remaining": points_remaining,
            "promotion_eligible": promotion_eligible,
            "thresholds_configured": bool(thresholds_valid),
            "threshold_configuration": "FACTION_RANK_POINT_THRESHOLDS",
            "rank_catalog": [
                {"rank_number": i, "rank_name": name,
                 "required_points": faction_thresholds[i] if thresholds_valid else None,
                 "required_qualification": qualification_map.get(i),
                 "required_qualification_name": QUALIFICATION_LABELS.get(qualification_map.get(i), "") if qualification_map.get(i) else None,
                 "qualification_completed": (qualification_map.get(i) in completed_qualifications) if qualification_map.get(i) else True,
                 "is_current": i == rank["rank_number"], "is_next": i == next_rank_number}
                for i, name in enumerate(names)
            ],
            "rank_distribution": sorted(distribution, key=lambda item: item["rank_number"]),
            "promotion_policy": "manual_command_approval",
            "member_count_total": int(member_count_total),
            "member_count_online": int(member_count_online),
            "progress_percent": (min(100, int(service_points * 100 / next_threshold)) if next_threshold else 100),
            "promotion_waiting_for_leadership": promotion_eligible,
            "next_rank_required_qualification": required_qualification,
            "next_rank_required_qualification_name": QUALIFICATION_LABELS.get(required_qualification, "") if required_qualification else None,
            "next_rank_qualification_completed": (qualification_completed if qualification_required else True),
            "completed_qualifications": sorted(completed_qualifications),
        }
