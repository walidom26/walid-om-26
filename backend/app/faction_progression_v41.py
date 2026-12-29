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
FACTION_XP_REQUIRED = [0,6000,15000,29000,48000,73000,105000,145000,193000,251000,321000,405000,503000,620000]
FACTION_TASKS_PER_STEP = [3,4,4,5,5,6,6,7,7,8,9,10,12]
FACTION_TASKS_REQUIRED = FACTION_TASKS_PER_STEP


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
    FactionPayrollProgress = ns.get("FactionPayrollProgress")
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
            select(service_point_ledger.c.points, service_point_ledger.c.source, service_point_ledger.c.created_at, service_point_ledger.c.rank_number)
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
                {"points": int(row["points"]), "source": row["source"][5:] if str(row["source"]).startswith("V103:") else row["source"], "created_at": int(row["created_at"]), "rank_number": int(row["rank_number"])}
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
        faction_thresholds = rank_thresholds_for_faction(
            membership.faction_id, os.getenv("FACTION_RANK_POINT_THRESHOLDS", "{}")
        )
        thresholds_valid = faction_thresholds is not None
        next_rank_number = rank["rank_number"] + 1
        next_threshold = faction_thresholds[next_rank_number] if thresholds_valid and next_rank_number < 14 else None
        points_remaining = max(0, next_threshold - service_points) if next_threshold is not None else None
        payroll_progress = db.scalar(select(FactionPayrollProgress).where(
            FactionPayrollProgress.account_id == account.id,
            FactionPayrollProgress.faction_id == membership.faction_id,
        )) if FactionPayrollProgress is not None else None
        faction_xp = int(payroll_progress.xp) if payroll_progress else 0
        next_xp_threshold = FACTION_XP_REQUIRED[next_rank_number] if next_rank_number < 14 else None
        xp_remaining = max(0, next_xp_threshold - faction_xp) if next_xp_threshold is not None else None
        xp_eligible = bool(next_xp_threshold is not None and faction_xp >= next_xp_threshold)
        task_ledger = Account.metadata.tables.get("v41_faction_service_point_ledger")
        task_scope = (task_ledger.c.account_id == account.id, task_ledger.c.faction_id == membership.faction_id,
                      task_ledger.c.rank_number == rank["rank_number"], task_ledger.c.source.like("V103:%")) if task_ledger is not None else ()
        unique_tasks = int(db.scalar(select(func.count(func.distinct(task_ledger.c.task_id))).where(*task_scope)) or 0) if task_ledger is not None else 0
        unique_task_types = int(db.scalar(select(func.count(func.distinct(task_ledger.c.source))).where(*task_scope)) or 0) if task_ledger is not None else 0
        next_rank_required_tasks = FACTION_TASKS_REQUIRED[rank["rank_number"]] if next_rank_number < 14 else None
        required_task_types = (3 if rank["rank_number"] >= 6 else 2) if next_rank_number < 14 else None
        tasks_remaining = max(0, next_rank_required_tasks - unique_tasks) if next_rank_required_tasks is not None else None
        tasks_eligible = bool(next_rank_required_tasks is not None and unique_tasks >= next_rank_required_tasks and unique_task_types >= required_task_types)
        promotion_eligible = bool(next_rank_number < 13 and next_xp_threshold is not None and xp_eligible and tasks_eligible)
        succession_required = next_rank_number == 13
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
            "faction_xp": faction_xp,
            "next_rank_required_xp": next_xp_threshold,
            "xp_remaining": xp_remaining,
            "xp_eligible": xp_eligible,
            "unique_tasks_completed": unique_tasks,
            "unique_task_types_completed": unique_task_types,
            "required_task_types": required_task_types,
            "next_rank_required_tasks": next_rank_required_tasks,
            "tasks_remaining": tasks_remaining,
            "tasks_eligible": tasks_eligible,
            "points_remaining": points_remaining,
            "promotion_eligible": promotion_eligible,
            "succession_required": succession_required,
            "thresholds_configured": bool(thresholds_valid),
            "threshold_configuration": "FACTION_RANK_POINT_THRESHOLDS",
            "rank_catalog": [
                {"rank_number": i, "rank_name": name,
                 "required_points": faction_thresholds[i] if thresholds_valid else None,
                 "required_xp": FACTION_XP_REQUIRED[i],
                 "required_unique_tasks": FACTION_TASKS_REQUIRED[i - 1] if 0 < i < 14 else (0 if i == 0 else None),
                 "is_current": i == rank["rank_number"], "is_next": i == next_rank_number}
                for i, name in enumerate(names)
            ],
            "rank_distribution": sorted(distribution, key=lambda item: item["rank_number"]),
            "promotion_policy": "manual_command_approval",
        }
