"""V42 server-authoritative faction command, audit and three-reprimand dismissal."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table, func, select


CORE_FACTIONS = {"police", "army", "republican_guard", "ems"}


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
    FactionMemberUnit = ns.get("FactionMemberUnit")
    FactionActionLog = ns["FactionActionLog"]
    current_account = ns["current_account"]
    db_dep = ns["db_dep"]
    engine = ns["engine"]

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
    def v42_faction_promote(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, "promote", db)
        if target_rank >= 12 or (actor_rank in (11, 12) and target_rank >= 10):
            raise HTTPException(403, "لا يمكن تجاوز حدود الترقية المخصصة لرتبتك")
        next_rank = target_rank + 1
        target.rank = next_rank + 1
        write_audit(db, account, actor, actor_rank, target_account, target_rank, "faction.member.promote",
                    f"from={target_rank};to={next_rank};reason={data.reason.strip()}")
        db.commit()
        return {"success": True, "rank_number": next_rank}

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
