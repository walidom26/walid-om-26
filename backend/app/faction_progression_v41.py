"""V41 server-scoped faction roster and rank progression read API.

Membership ranks remain in the legacy one-based database representation in this
read-only layer. No salary, permission, or promotion semantics are changed here.
"""
from __future__ import annotations

import json
import os

from fastapi import Depends, HTTPException, Query
from sqlalchemy import select, func, or_, and_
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

# Cumulative service-point thresholds for public ranks 0..13.
DEFAULT_RANK_THRESHOLDS = [0, 120, 300, 550, 850, 1200, 1600, 2100, 2700, 3400, 4200, 5100, 6100, 7300]
PROMOTION_QUALIFICATIONS = {
    "police": {2: "police_basic", 4: "police_traffic", 7: "swat_qualification"},
    "army": {2: "army_basic", 4: "army_logistics", 7: "army_operations"},
    "republican_guard": {2: "guard_security", 4: "guard_convoy", 7: "guard_operations"},
    "ems": {2: "ems_first_aid", 4: "ems_advanced", 5: "ems_emergency", 8: "ems_surgery"},
}
QUALIFICATION_LABELS = {
    "police_basic": "التأهيل الشرطي الأساسي",
    "police_traffic": "تأهيل المرور",
    "swat_qualification": "تأهيل القوات الخاصة",
    "army_basic": "التدريب العسكري الأساسي",
    "army_logistics": "تأهيل الإمداد العسكري",
    "army_operations": "تأهيل العمليات العسكرية",
    "guard_security": "تأهيل أمن الحرس",
    "guard_convoy": "تأهيل حماية المواكب",
    "guard_operations": "تأهيل العمليات الخاصة",
    "ems_first_aid": "تأهيل الإسعافات الأولية",
    "ems_advanced": "التأهيل الطبي المتقدم",
    "ems_emergency": "تأهيل الاستجابة للطوارئ",
    "ems_surgery": "تأهيل الجراحة",
}


def rank_payload(faction_id: str, legacy_rank: int):
    names = RANKS.get(faction_id, [])
    index = max(0, min(int(legacy_rank or 1) - 1, len(names) - 1))
    return {"rank_number": index, "rank_name": names[index] if names else "غير محدد"}


def faction_roster_summary(roster: list[dict], faction_id: str):
    names = RANKS.get(faction_id, [])
    counts: dict[int, int] = {}
    for item in roster:
        rank_number = max(0, min(int(item.get("rank_number", 0)), len(names) - 1))
        counts[rank_number] = counts.get(rank_number, 0) + 1
    total = len(roster)
    online = sum(1 for item in roster if bool(item.get("online", False)))
    on_duty = sum(1 for item in roster if bool(item.get("on_duty", False)))
    reprimands = sum(max(0, int(item.get("reprimands", 0))) for item in roster)
    return {
        "members": total,
        "online": online,
        "offline": total - online,
        "on_duty": on_duty,
        "off_duty": total - on_duty,
        "reprimands": reprimands,
        "rank_distribution": [
            {"rank_number": rank_number, "rank_name": names[rank_number], "members": count}
            for rank_number, count in sorted(counts.items())
        ],
    }


def rank_thresholds_for_faction(faction_id: str, raw_config: str | None):
    if raw_config in (None, "", "{}"):
        return list(DEFAULT_RANK_THRESHOLDS)
    try:
        configured = json.loads(raw_config)
    except (TypeError, ValueError):
        return None
    if not isinstance(configured, dict):
        return None
    values = configured.get(faction_id)
    if values is None:
        return None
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
    FactionAttendance = ns.get("V23FactionAttendance")
    FactionActionLog = ns.get("FactionActionLog")
    FactionMemberUnit = ns.get("FactionMemberUnit")
    faction_catalog = ns.get("V23_FACTIONS", {})
    payroll_tables = ns.get("FACTION_PAYROLL_TABLE", {})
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
        all_roster = []
        needle = search.strip().casefold()
        for membership, member_account, profile in rows:
            is_online = member_account.id in live_world.by_account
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
            all_roster.append(entry)
            if needle and needle not in profile.display_name.casefold():
                continue
            search_matched.append(entry)
        # Header counts stay stable while the user switches the online/offline filter.
        # Summary uses the complete same-server roster, independent of search and page filters.
        faction_summary = faction_roster_summary(all_roster, actor.faction_id)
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
            "faction_totals": faction_summary,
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

    @app.get("/v41/factions/units")
    def v41_faction_units(
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        actor = db.get(FactionMembership, account.id)
        if not actor or actor.faction_id not in RANKS:
            raise HTTPException(403, "عضوية أحد الفصائل الرسمية مطلوبة")
        if int(actor.rank or 1) - 1 < 11:
            raise HTTPException(403, "مركز الوحدات متاح للقائد ونوابه فقط")
        faction_definition = faction_catalog.get(actor.faction_id, {})
        unit_ids = list(dict.fromkeys(["general"] + [str(unit) for unit in faction_definition.get("units", []) if str(unit)]))
        roster = db.execute(
            select(FactionMembership, Account, Profile)
            .join(Account, Account.id == FactionMembership.account_id)
            .join(Profile, Profile.account_id == Account.id)
            .where(
                FactionMembership.faction_id == actor.faction_id,
                Account.server_id == account.server_id,
            )
        ).all()
        account_ids = [int(member_account.id) for _, member_account, _ in roster]
        assignment_by_account = {}
        if FactionMemberUnit is not None and account_ids:
            assignments = db.scalars(select(FactionMemberUnit).where(
                FactionMemberUnit.account_id.in_(account_ids)
            )).all()
            assignment_by_account = {int(row.account_id): row for row in assignments}
        task_table = Account.metadata.tables.get("v27_faction_tasks")
        task_counts = {}
        if task_table is not None:
            server_accounts = select(Account.id).where(Account.server_id == account.server_id)
            rows = db.execute(
                select(task_table.c.unit_id, task_table.c.status, func.count())
                .where(
                    task_table.c.faction_id == actor.faction_id,
                    or_(
                        task_table.c.assigned_account_id.in_(server_accounts),
                        and_(
                            task_table.c.assigned_account_id.is_(None),
                            task_table.c.created_by.in_(server_accounts),
                        ),
                    ),
                )
                .group_by(task_table.c.unit_id, task_table.c.status)
            ).all()
            for unit_id, status, count in rows:
                key = str(unit_id or "general")
                task_counts.setdefault(key, {"open": 0, "claimed": 0, "review": 0, "completed": 0})
                raw_status = str(status)
                normalized_status = (
                    "review" if raw_status in ("submitted", "review", "pending_review")
                    else "completed" if raw_status in ("approved", "completed")
                    else "open" if raw_status in ("rejected", "returned")
                    else raw_status
                )
                if normalized_status in task_counts[key]:
                    task_counts[key][normalized_status] += int(count)
        members_by_unit = {unit_id: [] for unit_id in unit_ids}
        members_by_unit.setdefault("general", [])
        for membership, member_account, profile in roster:
            member_id = int(member_account.id)
            assignment = assignment_by_account.get(member_id)
            unit_id = str(assignment.unit_id if assignment else "general")
            members_by_unit.setdefault(unit_id, [])
            rank = rank_payload(actor.faction_id, membership.rank)
            members_by_unit[unit_id].append({
                "account_id": member_id,
                "character_name": profile.display_name,
                "rank_number": rank["rank_number"],
                "rank_name": rank["rank_name"],
                "online": member_id in live_world.by_account,
                "on_duty": bool(membership.on_duty),
                "unit_id": unit_id,
                "assignment": str(assignment.assignment if assignment else unit_id),
                "mission_profile": str(assignment.mission_profile if assignment else "standard"),
                "can_assign_unit": member_id != int(account.id) and int(membership.rank or 1) < int(actor.rank or 1),
            })
        units = []
        for unit_id in list(dict.fromkeys(unit_ids + sorted(set(members_by_unit) - set(unit_ids)))):
            members = members_by_unit.get(unit_id, [])
            members.sort(key=lambda item: (-int(item["rank_number"]), item["character_name"].casefold()))
            online = sum(1 for item in members if item["online"])
            on_duty = sum(1 for item in members if item["on_duty"])
            units.append({
                "unit_id": unit_id,
                "member_count": len(members),
                "online": online,
                "on_duty": on_duty,
                "off_duty": len(members) - on_duty,
                "tasks": task_counts.get(unit_id, {"open": 0, "claimed": 0, "review": 0, "completed": 0}),
                "members": members,
            })
        return {
            "faction_id": actor.faction_id,
            "faction_name": FACTION_NAMES.get(actor.faction_id, actor.faction_id),
            "total_members": len(roster),
            "units": units,
            "unit_assignment_source": "FactionMemberUnit",
            "task_counts_source": "v27_faction_tasks",
        }

    @app.get("/v41/factions/leadership-report")
    def v41_faction_leadership_report(
        limit: int = Query(default=50, ge=1, le=100),
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        actor = db.get(FactionMembership, account.id)
        if not actor or actor.faction_id not in RANKS or int(actor.rank or 1) - 1 < 11:
            raise HTTPException(403, "تقرير أداء الفصيل متاح للقائد ونوابه فقط")
        roster = db.execute(
            select(FactionMembership, Account, Profile)
            .join(Account, Account.id == FactionMembership.account_id)
            .join(Profile, Profile.account_id == Account.id)
            .where(
                FactionMembership.faction_id == actor.faction_id,
                Account.server_id == account.server_id,
            )
        ).all()
        account_ids = [int(member_account.id) for _, member_account, _ in roster]
        if not account_ids:
            return {"faction_id": actor.faction_id, "members": [], "total_members": 0}
        points_by_account = {}
        for row in db.execute(
            select(service_point_ledger.c.account_id, func.coalesce(func.sum(service_point_ledger.c.points), 0))
            .where(service_point_ledger.c.faction_id == actor.faction_id,
                   service_point_ledger.c.account_id.in_(account_ids))
            .group_by(service_point_ledger.c.account_id)
        ).all():
            points_by_account[int(row[0])] = int(row[1] or 0)
        xp_by_account = {}
        if FactionPayrollProgress is not None:
            for row in db.execute(
                select(FactionPayrollProgress.account_id, FactionPayrollProgress.xp).where(
                    FactionPayrollProgress.faction_id == actor.faction_id,
                    FactionPayrollProgress.account_id.in_(account_ids),
                )
            ).all():
                xp_by_account[int(row[0])] = int(row[1] or 0)
        duty_by_account = {}
        if FactionAttendance is not None:
            for row in db.execute(
                select(FactionAttendance.account_id,
                       func.coalesce(func.sum(FactionAttendance.duration_seconds), 0))
                .where(FactionAttendance.faction_id == actor.faction_id,
                       FactionAttendance.account_id.in_(account_ids))
                .group_by(FactionAttendance.account_id)
            ).all():
                duty_by_account[int(row[0])] = int(row[1] or 0)
            # Include the currently open duty session in live leadership reports.
            # Completed attendance rows retain their recorded duration; an open
            # session contributes elapsed time only and is never written here.
            now = int(__import__("time").time())
            active_sessions = db.execute(
                select(FactionAttendance.account_id, FactionAttendance.started_at)
                .where(
                    FactionAttendance.faction_id == actor.faction_id,
                    FactionAttendance.account_id.in_(account_ids),
                    FactionAttendance.ended_at.is_(None),
                )
            ).all()
            for row in active_sessions:
                member_id = int(row[0])
                started_at = int(row[1] or now)
                duty_by_account[member_id] = duty_by_account.get(member_id, 0) + max(0, now - started_at)
        reprimand_table = Account.metadata.tables.get("faction_member_reprimands")
        reprimands_by_account = {}
        if reprimand_table is not None:
            for row in db.execute(
                select(reprimand_table.c.account_id, func.count())
                .where(reprimand_table.c.faction_id == actor.faction_id,
                       reprimand_table.c.account_id.in_(account_ids))
                .group_by(reprimand_table.c.account_id)
            ).all():
                reprimands_by_account[int(row[0])] = int(row[1] or 0)
        actions_by_account = {}
        if FactionActionLog is not None:
            for row in db.execute(
                select(FactionActionLog.account_id, func.count())
                .join(Account, Account.id == FactionActionLog.account_id)
                .where(FactionActionLog.faction_id == actor.faction_id,
                       Account.server_id == account.server_id,
                       FactionActionLog.account_id.in_(account_ids))
                .group_by(FactionActionLog.account_id)
            ).all():
                actions_by_account[int(row[0])] = int(row[1] or 0)
        members = []
        for membership, member_account, profile in roster:
            member_id = int(member_account.id)
            rank = rank_payload(actor.faction_id, membership.rank)
            members.append({
                "character_name": profile.display_name,
                "rank_number": rank["rank_number"],
                "rank_name": rank["rank_name"],
                "online": member_id in live_world.by_account,
                "on_duty": bool(membership.on_duty),
                "service_points": points_by_account.get(member_id, 0),
                "faction_xp": xp_by_account.get(member_id, 0),
                "recorded_duty_seconds": duty_by_account.get(member_id, 0),
                "reprimands": reprimands_by_account.get(member_id, 0),
                "leadership_actions": actions_by_account.get(member_id, 0),
            })
        members.sort(key=lambda item: (
            -int(item["service_points"]), -int(item["faction_xp"]),
            -int(item["recorded_duty_seconds"]), item["character_name"].casefold()
        ))
        return {
            "faction_id": actor.faction_id,
            "total_members": len(members),
            "members": members[:limit],
            "metrics_note": "مؤشرات نشاط موثقة وليست قرار ترقية آلياً.",
        }

    @app.get("/v41/factions/career")
    def v41_faction_career(
        limit: int = Query(default=12, ge=1, le=30),
        account=Depends(current_account),
        db=Depends(db_dep),
    ):
        membership = db.get(FactionMembership, account.id)
        if not membership or membership.faction_id not in RANKS:
            raise HTTPException(403, "عضوية أحد الفصائل الأربعة مطلوبة")
        now = int(__import__("time").time())
        active = None
        attendance_rows = []
        total_seconds = 0
        if FactionAttendance is not None:
            active = db.scalar(select(FactionAttendance).where(
                FactionAttendance.account_id == account.id,
                FactionAttendance.faction_id == membership.faction_id,
                FactionAttendance.ended_at.is_(None),
            ).order_by(FactionAttendance.id.desc()).limit(1))
            attendance_rows = db.scalars(select(FactionAttendance).where(
                FactionAttendance.account_id == account.id,
                FactionAttendance.faction_id == membership.faction_id,
            ).order_by(FactionAttendance.started_at.desc(), FactionAttendance.id.desc()).limit(limit)).all()
            total_seconds = int(db.scalar(select(func.coalesce(func.sum(FactionAttendance.duration_seconds), 0)).where(
                FactionAttendance.account_id == account.id,
                FactionAttendance.faction_id == membership.faction_id,
            )) or 0)
        rank = rank_payload(membership.faction_id, membership.rank)
        payroll = payroll_tables.get(membership.faction_id, {})
        salary_values = payroll.get("salary", []) if isinstance(payroll, dict) else []
        xp_values = payroll.get("xp", []) if isinstance(payroll, dict) else []
        rank_index = rank["rank_number"]
        progress = db.scalar(select(FactionPayrollProgress).where(
            FactionPayrollProgress.account_id == account.id,
            FactionPayrollProgress.faction_id == membership.faction_id,
        )) if FactionPayrollProgress is not None else None
        attendance = [{
            "started_at": int(row.started_at or 0),
            "ended_at": int(row.ended_at or 0) if row.ended_at else None,
            "duration_seconds": max(0, int(row.duration_seconds or 0)),
        } for row in attendance_rows]
        return {
            "faction_id": membership.faction_id,
            "rank_number": rank_index,
            "rank_name": rank["rank_name"],
            "on_duty": bool(membership.on_duty),
            "active_started_at": int(active.started_at) if active else None,
            "active_elapsed_seconds": max(0, now - int(active.started_at)) if active else 0,
            "total_recorded_duty_seconds": max(0, total_seconds),
            "last_salary_at": int(membership.last_salary or 0),
            "salary_per_30_minutes": int(salary_values[rank_index]) if rank_index < len(salary_values) else None,
            "xp_per_30_minutes": int(xp_values[rank_index]) if rank_index < len(xp_values) else None,
            "faction_xp": int(progress.xp) if progress else 0,
            "attendance": attendance,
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
        points_eligible = bool(next_threshold is not None and service_points >= next_threshold)
        required_course = PROMOTION_QUALIFICATIONS.get(membership.faction_id, {}).get(next_rank_number)
        training_table = Account.metadata.tables.get("v23_faction_training")
        completed_qualifications = set()
        if training_table is not None:
            completed_qualifications = {
                str(row[0]) for row in db.execute(
                    select(training_table.c.course_id).where(
                        training_table.c.account_id == account.id,
                        training_table.c.faction_id == membership.faction_id,
                        training_table.c.passed == True,
                    )
                ).all()
            }
        qualification_completed = required_course is None or required_course in completed_qualifications
        qualification_name = (QUALIFICATION_LABELS.get(required_course, required_course) or "") if required_course else ""
        promotion_eligible = bool(
            next_rank_number < 13 and points_eligible and xp_eligible
            and tasks_eligible and qualification_completed
        )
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
            "points_eligible": points_eligible,
            "next_rank_required_qualification": required_course,
            "next_rank_required_qualification_name": qualification_name,
            "next_rank_qualification_completed": qualification_completed,
            "qualification_completion_status": qualification_completed,
            "completed_qualifications": sorted(completed_qualifications),
            "promotion_waiting_for_leadership": promotion_eligible,
            "promotion_eligible": promotion_eligible,
            "progress_percent": min(100, int(service_points * 100 / next_threshold)) if next_threshold else 100,
            "succession_required": succession_required,
            "thresholds_configured": bool(thresholds_valid),
            "threshold_configuration": "FACTION_RANK_POINT_THRESHOLDS",
            "rank_catalog": [
                {"rank_number": i, "rank_name": name,
                 "required_points": faction_thresholds[i] if thresholds_valid else None,
                 "required_xp": FACTION_XP_REQUIRED[i],
                 "required_unique_tasks": FACTION_TASKS_REQUIRED[i - 1] if 0 < i < 14 else (0 if i == 0 else None),
                 "required_qualification": PROMOTION_QUALIFICATIONS.get(membership.faction_id, {}).get(i),
                 "required_qualification_name": (QUALIFICATION_LABELS.get(PROMOTION_QUALIFICATIONS.get(membership.faction_id, {}).get(i), PROMOTION_QUALIFICATIONS.get(membership.faction_id, {}).get(i)) or ""),
                 "qualification_completed": PROMOTION_QUALIFICATIONS.get(membership.faction_id, {}).get(i) is None or PROMOTION_QUALIFICATIONS.get(membership.faction_id, {}).get(i) in completed_qualifications,
                 "is_current": i == rank["rank_number"], "is_next": i == next_rank_number}
                for i, name in enumerate(names)
            ],
            "rank_distribution": sorted(distribution, key=lambda item: item["rank_number"]),
            "promotion_policy": "manual_command_approval",
        }
