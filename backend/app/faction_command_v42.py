"""V42 server-authoritative faction command, audit and three-reprimand dismissal."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table, func, inspect, select


CORE_FACTIONS = {"police", "army", "republican_guard", "ems"}
FACTION_XP_REQUIRED = [0,6000,15000,29000,48000,73000,105000,145000,193000,251000,321000,405000,503000,620000]
# Minimum distinct, server-verified tasks completed during the current rank stage.
FACTION_TASKS_PER_STEP = [3,4,4,5,5,6,6,7,7,8,9,10,12]
FACTION_TASKS_REQUIRED = FACTION_TASKS_PER_STEP


def canonical_rank(legacy_rank: int) -> int:
    """Translate legacy one-based membership storage into public rank 0..13."""
    return max(0, min(13, int(legacy_rank or 1) - 1))


def can_manage_rank(actor_rank: int, target_rank: int) -> bool:
    """Rank 9+ may discipline strictly lower ranks; deputies only manage 0..10."""
    actor_rank = int(actor_rank)
    target_rank = int(target_rank)
    if actor_rank not in (9, 10, 11, 12, 13) or not 0 <= target_rank < actor_rank:
        return False
    if actor_rank in (11, 12) and target_rank > 10:
        return False
    return True


def allowed_member_actions(actor_rank: int, target_rank: int) -> list[str]:
    if not can_manage_rank(actor_rank, target_rank):
        return []
    actions: list[str] = []
    if actor_rank >= 11:
        if (actor_rank == 13 and target_rank < 12) or (actor_rank in (11, 12) and target_rank < 10):
            actions.append("promote")
        actions.append("demote")
    if actor_rank >= 9:
        actions.append("reprimand")
    if actor_rank >= 10:
        actions.extend(["resign", "expel", "expel_permanent"])
    return actions


class FactionCommandAction(BaseModel):
    target_account_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=300)


class FactionAddMemberAction(BaseModel):
    target_account_id: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=300)


def register_v42(app, ns):
    Account = ns["Account"]
    Profile = ns["Profile"]
    FactionMembership = ns["FactionMembership"]
    FactionPayrollProgress = ns.get("FactionPayrollProgress")
    FactionMemberUnit = ns.get("FactionMemberUnit")
    FactionActionLog = ns["FactionActionLog"]
    current_account = ns["current_account"]
    db_dep = ns["db_dep"]
    write_db_dep = ns.get("serialized_write_db_dep", db_dep)
    engine = ns["engine"]
    revoke_faction_armory_assets = ns.get("revoke_faction_armory_assets")
    import os
    from app.faction_service_points_v41 import install_service_point_tables, read_service_points
    from app.faction_progression_v41 import (
        rank_thresholds_for_faction, PROMOTION_QUALIFICATIONS, QUALIFICATION_LABELS,
    )
    service_point_balances, service_point_ledger = install_service_point_tables(Account.metadata, engine)

    reprimands = Table(
        "faction_member_reprimands", Account.metadata,
        Column("id", Integer, primary_key=True),
        Column("account_id", ForeignKey("accounts.id"), nullable=False, index=True),
        Column("faction_id", String(32), nullable=False, index=True),
        Column("issued_by", ForeignKey("accounts.id"), nullable=False, index=True),
        Column("reason", String(300), nullable=False),
        Column("created_at", DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)),
    )
    Account.metadata.create_all(engine, tables=[reprimands])

    faction_resignation_intents = Table(
        "faction_resignation_intents", Account.metadata,
        Column("id", Integer, primary_key=True),
        Column("account_id", ForeignKey("accounts.id"), nullable=False, index=True),
        Column("faction_id", String(32), nullable=False, index=True),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("confirm_after", DateTime(timezone=True), nullable=False),
        Column("expires_at", DateTime(timezone=True), nullable=False),
        Column("status", String(16), nullable=False, default="pending"),
        Column("reason", String(300), nullable=False, default="استقالة ذاتية بطلب اللاعب"),
    )
    faction_leave_intents = Table(
        "faction_leave_intents", Account.metadata,
        Column("id", Integer, primary_key=True),
        Column("account_id", ForeignKey("accounts.id"), nullable=False, index=True),
        Column("faction_id", String(32), nullable=False, index=True),
        Column("created_at", DateTime(timezone=True), nullable=False),
        Column("confirm_after", DateTime(timezone=True), nullable=False),
        Column("expires_at", DateTime(timezone=True), nullable=False),
        Column("status", String(16), nullable=False, default="pending"),
    )
    FactionLeave = ns["FactionLeave"]
    Account.metadata.create_all(engine, tables=[faction_resignation_intents, faction_leave_intents])
    with engine.begin() as conn:
        resignation_columns = {column["name"] for column in inspect(conn).get_columns("faction_resignation_intents")}
        if "reason" not in resignation_columns:
            conn.execute(text("""ALTER TABLE faction_resignation_intents
                ADD COLUMN reason VARCHAR(300) NOT NULL DEFAULT 'استقالة ذاتية بطلب اللاعب'"""))
    vehicle_checkouts = Account.metadata.tables.get("v27_faction_vehicle_checkouts")

    def has_active_faction_vehicle(account_id, db):
        if vehicle_checkouts is None:
            return False
        return db.execute(select(vehicle_checkouts.c.id).where(
            vehicle_checkouts.c.account_id == account_id,
            vehicle_checkouts.c.returned_at.is_(None),
        ).limit(1)).first() is not None

    def actor_context(account, db):
        actor = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        if not actor or actor.faction_id not in CORE_FACTIONS:
            raise HTTPException(403, "عضوية الفصيل مطلوبة")
        return actor, canonical_rank(actor.rank)

    def member_names(actor_account_id, target_account_id, db):
        actor_profile = db.scalar(select(Profile).where(Profile.account_id == actor_account_id))
        target_profile = db.scalar(select(Profile).where(Profile.account_id == target_account_id))
        return (
            actor_profile.display_name if actor_profile else f"#{actor_account_id}",
            target_profile.display_name if target_profile else f"#{target_account_id}",
        )

    def write_audit(db, account, actor, actor_rank, target_account, target_rank, action, details):
        actor_name, target_name = member_names(account.id, target_account.id, db)
        snapshot = (
            f"server={account.server_id};actor={account.id};actor_name={actor_name};actor_rank={actor_rank};"
            f"target={target_account.id};target_name={target_name};target_rank={target_rank};{details}"
        )
        db.add(FactionActionLog(
            account_id=account.id, faction_id=actor.faction_id, action_key=action,
            target_account_id=target_account.id, details=snapshot[:500],
        ))

    def load_command_target(account, target_account_id, action, db):
        actor, actor_rank = actor_context(account, db)
        if action in {"promote", "demote"} and actor_rank < 11:
            raise HTTPException(403, "الترقية والتخفيض متاحان للرتب 11 فما فوق")
        if action in {"resign", "expel", "expel_permanent"} and actor_rank < 10:
            raise HTTPException(403, "إنهاء الخدمة الإداري متاح ابتداءً من الرتبة 10")
        if action == "reprimand" and actor_rank < 9:
            raise HTTPException(403, "التوبيخ متاح ابتداءً من الرتبة 9")
        if target_account_id == account.id:
            raise HTTPException(403, "لا يمكنك إدارة نفسك")
        target_account = db.get(Account, target_account_id)
        if not target_account or target_account.server_id != account.server_id:
            raise HTTPException(404, "عضو الفصيل غير موجود في هذا الخادم")
        target = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == target_account_id
        ).with_for_update())
        if not target or target.faction_id != actor.faction_id:
            raise HTTPException(404, "العضو ليس ضمن فصيلك")
        target_rank = canonical_rank(target.rank)
        if action not in allowed_member_actions(actor_rank, target_rank):
            raise HTTPException(403, "لا يمكنك تنفيذ هذا الإجراء على رتبة مساوية أو أعلى")
        return actor, target, target_account, actor_rank, target_rank

    def remove_member(db, actor, target, target_account, account, actor_rank, target_rank, action, reason):
        old_faction = target.faction_id
        if revoke_faction_armory_assets:
            revoke_faction_armory_assets(db, target_account.id, old_faction)
        if FactionMemberUnit is not None:
            unit = db.get(FactionMemberUnit, target_account.id)
            if unit:
                db.delete(unit)
        profile = db.scalar(select(Profile).where(Profile.account_id == target_account.id).with_for_update())
        if profile:
            profile.faction = "Civilian"
        db.delete(target)
        write_audit(db, account, actor, actor_rank, target_account, target_rank, action, f"reason={reason.strip()}")
        return old_faction

    @app.post("/v42/factions/members/add")
    def v42_faction_add(data: FactionAddMemberAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, actor_rank = actor_context(account, db)
        if actor_rank < 10:
            raise HTTPException(403, "إضافة الأعضاء متاحة ابتداءً من الرتبة 10")
        if data.target_account_id == account.id:
            raise HTTPException(403, "لا يمكنك إضافة نفسك")
        target_account = db.get(Account, data.target_account_id)
        if not target_account or target_account.server_id != account.server_id:
            raise HTTPException(404, "الحساب غير موجود في هذا الخادم")
        if db.get(FactionMembership, target_account.id):
            raise HTTPException(409, "اللاعب عضو بالفعل في فصيل")
        permanent_record = db.query(FactionActionLog).filter(
            FactionActionLog.target_account_id == target_account.id,
            FactionActionLog.faction_id == actor.faction_id,
            FactionActionLog.action_key == "faction.member.permanent_expel"
        ).first()
        if permanent_record:
            raise HTTPException(403, "هذا اللاعب مطرود نهائياً ولا يمكن إعادته إلى هذا الفصيل")
        profile = db.scalar(select(Profile).where(Profile.account_id == target_account.id).with_for_update())
        if not profile:
            raise HTTPException(404, "شخصية اللاعب غير موجودة")
        if str(profile.faction).strip().lower() not in {"civilian", "none", ""}:
            raise HTTPException(409, "لا يمكن نقل لاعب من فصيل آخر بهذه العملية")
        membership = FactionMembership(account_id=target_account.id, faction_id=actor.faction_id, rank=1, on_duty=False)
        db.add(membership)
        profile.faction = actor.faction_id
        write_audit(db, account, actor, actor_rank, target_account, 0, "faction.member.add",
                    f"from=none;to=0;reason={data.reason.strip()}")
        db.commit()
        return {"success": True, "rank_number": 0, "message": "تمت إضافة اللاعب إلى الفصيل بالرتبة 0"}

    @app.post("/v42/factions/members/promote")
    def v42_faction_promote(data: FactionCommandAction, account=Depends(current_account), db=Depends(write_db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, "promote", db)
        if target_rank >= 12 or (actor_rank in (11, 12) and target_rank >= 10):
            raise HTTPException(403, "لا يمكن تجاوز حدود الترقية المخصصة لرتبتك")
        next_rank = target_rank + 1
        if next_rank >= 13:
            raise HTTPException(403, "الرتبة 13 تتطلب قرار تعيين قيادي منفصل")
        progress_model = FactionPayrollProgress
        if progress_model is None:
            raise HTTPException(503, "نظام خبرة الفصيل غير متاح حالياً")
        progress = db.scalar(select(progress_model).where(
            progress_model.account_id == target_account.id,
            progress_model.faction_id == actor.faction_id,
        ).with_for_update())
        faction_xp = int(progress.xp) if progress else 0
        required_xp = FACTION_XP_REQUIRED[next_rank]
        task_ledger = Account.metadata.tables.get("v41_faction_service_point_ledger")
        if task_ledger is None:
            raise HTTPException(503, "سجل مهام الفصيل غير متاح حالياً")
        # Only ordered V103 board tasks satisfy the task gate. Legacy pre-sequence
        # records and generic activity points cannot bypass the required task path.
        task_scope = (task_ledger.c.account_id == target_account.id, task_ledger.c.faction_id == actor.faction_id,
                      task_ledger.c.rank_number == target_rank, task_ledger.c.source.like("V103:%"))
        completed_tasks = int(db.scalar(select(func.count(func.distinct(task_ledger.c.task_id))).where(*task_scope)) or 0)
        task_types = int(db.scalar(select(func.count(func.distinct(task_ledger.c.source))).where(*task_scope)) or 0)
        required_tasks = FACTION_TASKS_REQUIRED[target_rank]
        required_task_types = 3 if target_rank >= 6 else 2
        if faction_xp < required_xp or completed_tasks < required_tasks or task_types < required_task_types:
            raise HTTPException(409, detail={
                "code": "faction_promotion_requirements_not_met",
                "message": "لا يمكن اعتماد الترقية قبل استيفاء خبرة الفصيل والمهام الفريدة المطلوبة",
                "rank_number": target_rank,
                "next_rank": next_rank,
                "faction_xp": faction_xp,
                "required_xp": required_xp,
                "xp_remaining": max(0, required_xp - faction_xp),
                "unique_tasks": completed_tasks,
                "required_unique_tasks": required_tasks,
                "unique_task_types": task_types,
                "required_task_types": required_task_types,
                "tasks_remaining": max(0, required_tasks - completed_tasks),
            })
        thresholds = rank_thresholds_for_faction(
            actor.faction_id, os.getenv("FACTION_RANK_POINT_THRESHOLDS")
        )
        if thresholds is None:
            raise HTTPException(503, "إعدادات نقاط الترقية غير صالحة؛ تم إيقاف الترقية حتى تصحيحها")
        required_points = int(thresholds[next_rank])
        earned_points = read_service_points(
            db, service_point_balances, service_point_ledger, target_account.id, actor.faction_id
        )
        if earned_points < required_points:
            raise HTTPException(409, detail={
                "code": "faction_promotion_points_not_met",
                "message": "نقاط الخدمة غير مكتملة لاعتماد الترقية",
                "service_points": earned_points,
                "required_points": required_points,
                "points_remaining": required_points - earned_points,
            })
        required_course = PROMOTION_QUALIFICATIONS.get(actor.faction_id, {}).get(next_rank)
        if required_course:
            training_table = Account.metadata.tables.get("v23_faction_training")
            qualified = bool(training_table is not None and db.execute(
                select(training_table.c.id).where(
                    training_table.c.account_id == target_account.id,
                    training_table.c.faction_id == actor.faction_id,
                    training_table.c.course_id == required_course,
                    training_table.c.passed == True,
                ).limit(1)
            ).first())
            if not qualified:
                raise HTTPException(409, detail={
                    "code": "faction_promotion_qualification_not_met",
                    "message": "الترقية تتطلب اجتياز التأهيل المهني المطلوب",
                    "required_qualification": required_course,
                    "required_qualification_name": QUALIFICATION_LABELS.get(required_course, required_course),
                })
        target.rank = next_rank + 1
        write_audit(db, account, actor, actor_rank, target_account, target_rank, "faction.member.promote",
                    f"from={target_rank};to={next_rank};faction_xp={faction_xp};required_xp={required_xp};"
                    f"unique_tasks={completed_tasks};required_tasks={required_tasks};task_types={task_types};"
                    f"required_task_types={required_task_types};service_points={earned_points};"
                    f"required_points={required_points};qualification={required_course or 'none'};reason={data.reason.strip()}")
        db.commit()
        return {"success": True, "rank_number": next_rank, "faction_xp": faction_xp,
                "unique_tasks": completed_tasks, "unique_task_types": task_types,
                "required_xp": required_xp, "required_unique_tasks": required_tasks,
                "required_task_types": required_task_types, "service_points": earned_points,
                "required_points": required_points, "required_qualification": required_course}

    @app.post("/v42/factions/members/demote")
    def v42_faction_demote(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, "demote", db)
        if target_rank <= 0:
            raise HTTPException(409, "العضو في أدنى رتبة بالفعل")
        next_rank = target_rank - 1
        target.rank = next_rank + 1
        write_audit(db, account, actor, actor_rank, target_account, target_rank, "faction.member.demote",
                    f"from={target_rank};to={next_rank};reason={data.reason.strip()}")
        db.commit()
        return {"success": True, "rank_number": next_rank}

    @app.post("/v42/factions/members/reprimand")
    def v42_faction_reprimand(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, "reprimand", db)
        now = datetime.now(timezone.utc)
        db.execute(reprimands.insert().values(
            account_id=target_account.id, faction_id=actor.faction_id,
            issued_by=account.id, reason=data.reason.strip(), created_at=now,
        ))
        count = int(db.scalar(select(func.count()).select_from(reprimands).where(
            reprimands.c.account_id == target_account.id,
            reprimands.c.faction_id == actor.faction_id,
        )) or 0)
        write_audit(db, account, actor, actor_rank, target_account, target_rank, "faction.member.reprimand",
                    f"reprimands={count};reason={data.reason.strip()}")
        expelled = count >= 3
        if expelled:
            remove_member(db, actor, target, target_account, account, actor_rank, target_rank,
                          "faction.member.auto_expel_three_reprimands", f"third_reprimand={data.reason.strip()}")
        db.commit()
        return {"success": True, "reprimands": count, "expelled": expelled,
                "message": "تم طرد العضو تلقائياً بعد التوبيخ الثالث" if expelled else "تم تسجيل التوبيخ"}

    @app.post("/v42/factions/members/expel")
    def v42_faction_expel(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, "expel", db)
        remove_member(db, actor, target, target_account, account, actor_rank, target_rank,
                      "faction.member.expel", data.reason)
        db.commit()
        return {"success": True, "expelled": True}

    @app.post("/v42/factions/members/resign")
    def v42_faction_record_resignation(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, "resign", db)
        remove_member(db, actor, target, target_account, account, actor_rank, target_rank,
                      "faction.member.resign", data.reason)
        db.commit()
        return {"success": True, "resigned": True, "exit_type": "resignation",
                "message": "تم تسجيل استقالة اللاعب وإنهاء خدمته وحفظ السبب في دفتر سجل العمل"}

    @app.post("/v42/factions/members/expel-permanent")
    def v42_faction_expel_permanent(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        reason = data.reason.strip()
        sentence_endings = sum(reason.count(mark) for mark in (".", "!", "?", "؟", "。"))
        if len(reason) > 180 or "\n" in reason or "\r" in reason or sentence_endings > 1:
            raise HTTPException(422, "سبب الطرد النهائي يجب أن يكون ملخصاً في جملة واحدة لا تتجاوز 180 حرفاً")
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, "expel_permanent", db)
        remove_member(db, actor, target, target_account, account, actor_rank, target_rank,
                      "faction.member.permanent_expel", reason)
        db.commit()
        return {"success": True, "expelled": True, "permanent": True,
                "message": "تم الطرد النهائي ومنع العودة إلى هذا الفصيل"}


    @app.post("/v42/factions/self/resignation/start")
    def v42_self_resignation_start(data: dict | None = None, account=Depends(current_account), db=Depends(db_dep)):
        reason = str((data or {}).get("reason", "استقالة ذاتية بطلب اللاعب")).strip()
        if len(reason) < 5 or len(reason) > 300:
            raise HTTPException(422, "سبب الاستقالة يجب أن يكون بين 5 و300 حرف")
        member = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        if not member or member.faction_id not in CORE_FACTIONS:
            raise HTTPException(409, "لا توجد عضوية فصيل نشطة للاستقالة منها")
        if member.on_duty:
            raise HTTPException(409, "أنه الدوام قبل الاستقالة")
        if has_active_faction_vehicle(account.id, db):
            raise HTTPException(409, "أعد مركبة الفصيل إلى المرآب قبل الاستقالة")
        now = datetime.now(timezone.utc)
        db.execute(faction_resignation_intents.update().where(
            faction_resignation_intents.c.account_id == account.id,
            faction_resignation_intents.c.status == "pending",
        ).values(status="cancelled"))
        result = db.execute(faction_resignation_intents.insert().values(
            account_id=account.id, faction_id=member.faction_id,
            created_at=now, confirm_after=now + timedelta(seconds=20),
            expires_at=now + timedelta(minutes=3), status="pending", reason=reason,
        ))
        intent_id = int(result.inserted_primary_key[0])
        db.commit()
        return {"success": True, "intent_id": intent_id, "wait_seconds": 20,
                "message": "تم بدء مهلة تأكيد الاستقالة؛ لن تنفذ قبل التأكيد الثاني"}

    @app.post("/v42/factions/self/resignation/confirm")
    def v42_self_resignation_confirm(data: dict, account=Depends(current_account), db=Depends(db_dep)):
        intent_id = int(data.get("intent_id", 0) or 0)
        intent = db.execute(select(faction_resignation_intents).where(
            faction_resignation_intents.c.id == intent_id,
            faction_resignation_intents.c.account_id == account.id,
            faction_resignation_intents.c.status == "pending",
        ).with_for_update()).mappings().first()
        now = datetime.now(timezone.utc)
        if not intent:
            raise HTTPException(409, "انتهت مهلة الاستقالة؛ ابدأ العملية من جديد")
        expires_at = intent["expires_at"]
        confirm_after = intent["confirm_after"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if confirm_after.tzinfo is None:
            confirm_after = confirm_after.replace(tzinfo=timezone.utc)
        if expires_at < now:
            raise HTTPException(409, "انتهت مهلة الاستقالة؛ ابدأ العملية من جديد")
        if now < confirm_after:
            raise HTTPException(429, "يجب انتظار 20 ثانية قبل التأكيد النهائي")
        member = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        if not member or member.faction_id != intent["faction_id"]:
            raise HTTPException(409, "تغيرت عضوية الفصيل؛ أُلغيت الاستقالة")
        if member.on_duty:
            raise HTTPException(409, "أنه الدوام قبل تأكيد الاستقالة")
        if has_active_faction_vehicle(account.id, db):
            raise HTTPException(409, "أعد مركبة الفصيل إلى المرآب قبل تأكيد الاستقالة")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id).with_for_update())
        if FactionMemberUnit is not None:
            unit = db.get(FactionMemberUnit, account.id)
            if unit:
                db.delete(unit)
        if profile:
            profile.faction = "Civilian"
        if revoke_faction_armory_assets:
            revoke_faction_armory_assets(db, account.id, member.faction_id)
        db.delete(member)
        db.add(FactionActionLog(
            account_id=account.id, faction_id=intent["faction_id"],
            action_key="faction.member.resign", target_account_id=account.id,
            details=f"actor_name=اللاعب نفسه;reason={str(intent['reason'])[:300]}",
        ))
        db.execute(faction_resignation_intents.update().where(
            faction_resignation_intents.c.id == intent_id
        ).values(status="confirmed"))
        db.commit()
        return {"success": True, "resigned": True, "faction_id": intent["faction_id"],
                "message": "تمت الاستقالة وإعادتك إلى الحالة المدنية وحفظها في سجل العمل"}



    @app.post("/v42/factions/leave-requests/start")
    def v42_faction_leave_start(account=Depends(current_account), db=Depends(db_dep)):
        member = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        if not member or member.faction_id not in CORE_FACTIONS:
            raise HTTPException(403, "عضوية الفصيل مطلوبة لطلب الإجازة")
        if member.on_duty:
            raise HTTPException(409, "أنه الدوام قبل طلب الإجازة")
        if has_active_faction_vehicle(account.id, db):
            raise HTTPException(409, "أعد مركبة الفصيل إلى المرآب قبل طلب الإجازة")
        now = datetime.now(timezone.utc)
        now_epoch = int(now.timestamp())
        active_leave = db.scalar(select(FactionLeave).where(
            FactionLeave.account_id == account.id,
            FactionLeave.faction_id == member.faction_id,
            FactionLeave.status == "approved",
            FactionLeave.starts_at <= now_epoch,
            FactionLeave.ends_at > now_epoch,
        ).order_by(FactionLeave.id.desc()))
        if active_leave:
            raise HTTPException(409, "لديك إجازة معتمدة وفعالة بالفعل")
        pending = db.scalar(select(FactionLeave).where(
            FactionLeave.account_id == account.id,
            FactionLeave.faction_id == member.faction_id,
            FactionLeave.status == "pending",
        ).order_by(FactionLeave.id.desc()))
        if pending:
            raise HTTPException(409, "لديك طلب إجازة بانتظار قرار القيادة")
        db.execute(faction_leave_intents.update().where(
            faction_leave_intents.c.account_id == account.id,
            faction_leave_intents.c.status == "pending",
        ).values(status="cancelled"))
        result = db.execute(faction_leave_intents.insert().values(
            account_id=account.id, faction_id=member.faction_id,
            created_at=now, confirm_after=now + timedelta(seconds=20),
            expires_at=now + timedelta(minutes=3), status="pending",
        ))
        intent_id = int(result.inserted_primary_key[0])
        db.commit()
        return {"success": True, "intent_id": intent_id, "wait_seconds": 20,
                "message": "بدأت مهلة طلب الإجازة؛ أكّد بعد 20 ثانية"}

    @app.post("/v42/factions/leave-requests/confirm")
    def v42_faction_leave_confirm(data: dict, account=Depends(current_account), db=Depends(db_dep)):
        intent_id = int(data.get("intent_id", 0) or 0)
        intent = db.execute(select(faction_leave_intents).where(
            faction_leave_intents.c.id == intent_id,
            faction_leave_intents.c.account_id == account.id,
            faction_leave_intents.c.status == "pending",
        ).with_for_update()).mappings().first()
        now = datetime.now(timezone.utc)
        if not intent:
            raise HTTPException(409, "انتهت مهلة طلب الإجازة؛ ابدأ من جديد")
        expires_at = intent["expires_at"]
        confirm_after = intent["confirm_after"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if confirm_after.tzinfo is None:
            confirm_after = confirm_after.replace(tzinfo=timezone.utc)
        if expires_at < now:
            raise HTTPException(409, "انتهت مهلة طلب الإجازة؛ ابدأ من جديد")
        if now < confirm_after:
            raise HTTPException(429, "يجب انتظار 20 ثانية قبل تأكيد طلب الإجازة")
        member = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        if not member or member.faction_id != intent["faction_id"]:
            raise HTTPException(409, "تغيرت عضويتك؛ أُلغي طلب الإجازة")
        if member.on_duty:
            raise HTTPException(409, "أنه الدوام قبل تأكيد طلب الإجازة")
        if has_active_faction_vehicle(account.id, db):
            raise HTTPException(409, "أعد مركبة الفصيل إلى المرآب قبل تأكيد طلب الإجازة")
        now_epoch = int(now.timestamp())
        pending = db.scalar(select(FactionLeave).where(
            FactionLeave.account_id == account.id,
            FactionLeave.faction_id == member.faction_id,
            FactionLeave.status == "pending",
        ).order_by(FactionLeave.id.desc()))
        if pending:
            raise HTTPException(409, "لديك طلب إجازة بانتظار قرار القيادة")
        request = FactionLeave(
            account_id=account.id, faction_id=member.faction_id, reason="طلب إجازة ذاتي",
            duration_hours=0, status="pending", requested_at=now_epoch,
            reviewed_by=None, reviewed_at=0, starts_at=0, ends_at=0,
            appearance_snapshot="{}",
        )
        db.add(request)
        db.execute(faction_leave_intents.update().where(
            faction_leave_intents.c.id == intent_id
        ).values(status="confirmed"))
        db.commit()
        db.refresh(request)
        return {"success": True, "request_id": request.id, "status": "pending",
                "message": "تم إرسال طلب الإجازة إلى القائد ونوابه"}

    @app.get("/v42/factions/leave-requests")
    def v42_faction_leave_requests(account=Depends(current_account), db=Depends(db_dep)):
        actor, actor_rank = actor_context(account, db)
        if actor_rank < 11:
            raise HTTPException(403, "طلبات الإجازة متاحة للقائد ونوابه فقط")
        rows = db.execute(select(FactionLeave, Profile.display_name).join(
            Profile, Profile.account_id == FactionLeave.account_id
        ).join(Account, Account.id == FactionLeave.account_id).where(
            FactionLeave.faction_id == actor.faction_id,
            Account.server_id == account.server_id,
            FactionLeave.status == "pending",
        ).order_by(FactionLeave.requested_at.asc())).all()
        requests = []
        for leave, display_name in rows:
            requests.append({"id": int(leave.id), "account_id": int(leave.account_id),
                             "character_name": display_name, "requested_at": int(leave.requested_at or 0)})
        return {"faction_id": actor.faction_id, "requests": requests}

    @app.post("/v42/factions/leave-requests/{request_id}/decision")
    def v42_faction_leave_decision(request_id: int, data: dict,
                                   account=Depends(current_account), db=Depends(db_dep)):
        actor, actor_rank = actor_context(account, db)
        if actor_rank < 11:
            raise HTTPException(403, "قبول ورفض الإجازات متاحان للقائد ونوابه فقط")
        decision = str(data.get("decision", "")).strip().lower()
        duration = int(data.get("duration_seconds", 0) or 0)
        if decision not in {"approve", "reject"}:
            raise HTTPException(422, "قرار الإجازة غير صالح")
        if decision == "approve" and duration not in {43200, 86400, 259200}:
            raise HTTPException(422, "مدة الإجازة يجب أن تكون 12 ساعة أو 24 ساعة أو 3 أيام")
        request = db.scalar(select(FactionLeave).join(
            Account, Account.id == FactionLeave.account_id
        ).where(
            FactionLeave.id == request_id,
            FactionLeave.faction_id == actor.faction_id,
            Account.server_id == account.server_id,
            FactionLeave.status == "pending",
        ).with_for_update())
        if not request:
            raise HTTPException(404, "طلب الإجازة غير موجود أو تمت معالجته")
        current_member = db.get(FactionMembership, int(request.account_id))
        if not current_member or current_member.faction_id != actor.faction_id:
            raise HTTPException(409, "لم يعد مقدم الطلب عضواً في هذا الفصيل")
        if current_member.on_duty:
            raise HTTPException(409, "يجب على اللاعب إنهاء الدوام قبل اعتماد الإجازة")
        if has_active_faction_vehicle(int(request.account_id), db):
            raise HTTPException(409, "يجب إعادة مركبة الفصيل قبل اعتماد الإجازة")
        now = int(datetime.now(timezone.utc).timestamp())
        request.status = "approved" if decision == "approve" else "rejected"
        request.reviewed_by = account.id
        request.reviewed_at = now
        request.duration_hours = duration // 3600 if decision == "approve" else 0
        request.starts_at = now if decision == "approve" else 0
        request.ends_at = now + duration if decision == "approve" else 0
        actor_name, target_name = member_names(account.id, int(request.account_id), db)
        db.add(FactionActionLog(
            account_id=account.id, faction_id=actor.faction_id,
            action_key="faction.leave.approved" if decision == "approve" else "faction.leave.rejected",
            target_account_id=int(request.account_id),
            details=f"actor_name={actor_name};target_name={target_name};decision={decision};duration_seconds={duration if decision == 'approve' else 0}",
        ))
        db.commit()
        return {"success": True, "decision": decision, "duration_seconds": duration if decision == "approve" else 0,
                "message": "تمت الموافقة على الإجازة" if decision == "approve" else "تم رفض طلب الإجازة"}

    @app.get("/v42/factions/leave/me")
    def v42_faction_leave_me(account=Depends(current_account), db=Depends(db_dep)):
        member = db.get(FactionMembership, account.id)
        if not member:
            return {"status": "none"}
        row = db.scalar(select(FactionLeave).where(
            FactionLeave.account_id == account.id,
            FactionLeave.faction_id == member.faction_id,
        ).order_by(FactionLeave.id.desc()))
        if not row:
            return {"status": "none"}
        return {"status": row.status, "requested_at": int(row.requested_at or 0),
                "starts_at": int(row.starts_at or 0), "ends_at": int(row.ends_at or 0),
                "duration_hours": int(row.duration_hours or 0)}

    @app.get("/v42/factions/audit")
    def v42_faction_audit(limit: int = Query(default=50, ge=1, le=100),
                          account=Depends(current_account), db=Depends(db_dep)):
        actor, actor_rank = actor_context(account, db)
        if actor_rank < 11:
            raise HTTPException(403, "سجل الإدارة متاح للقائد ونائبيه فقط")
        rows = db.scalars(select(FactionActionLog).join(
            Account, Account.id == FactionActionLog.account_id
        ).where(
            FactionActionLog.faction_id == actor.faction_id,
            Account.server_id == account.server_id,
        ).order_by(FactionActionLog.created_at.desc(), FactionActionLog.id.desc()).limit(limit)).all()
        return {
            "faction_id": actor.faction_id,
            "entries": [{
                "id": row.id, "actor_account_id": row.account_id,
                "target_account_id": row.target_account_id, "action": row.action_key,
                "details": row.details, "created_at": row.created_at.isoformat() if row.created_at else None,
            } for row in rows],
        }
