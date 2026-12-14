"""V42 hierarchical faction command and three-reprimand dismissal workflow."""
from __future__ import annotations

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Table, func, select
from datetime import datetime, timezone


def canonical_rank(legacy_rank: int) -> int:
    """Translate legacy one-based membership storage into the public 0..13 rank."""
    return max(0, min(13, int(legacy_rank or 1) - 1))


def can_manage_rank(actor_rank: int, target_rank: int) -> bool:
    """Only rank 11/12/13 command may manage strictly lower ranks; deputies cannot manage deputies."""
    actor_rank = int(actor_rank)
    target_rank = int(target_rank)
    if actor_rank not in (11, 12, 13) or target_rank >= actor_rank:
        return False
    if actor_rank in (11, 12) and target_rank >= 11:
        return False
    return 0 <= target_rank <= 13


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

    class FactionCommandAction(BaseModel):
        target_account_id: int = Field(gt=0)
        reason: str = Field(min_length=5, max_length=300)

    def load_command_target(account, target_account_id, db):
        actor = db.scalar(select(FactionMembership).where(
            FactionMembership.account_id == account.id
        ).with_for_update())
        if not actor or actor.faction_id not in {"police", "army", "republican_guard", "ems"}:
            raise HTTPException(403, "قيادة الفصيل فقط")
        actor_rank = canonical_rank(actor.rank)
        if actor_rank not in (11, 12, 13):
            raise HTTPException(403, "لا تملك صلاحيات قيادة الفصيل")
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
        if not can_manage_rank(actor_rank, target_rank):
            raise HTTPException(403, "لا يمكنك إدارة رتبة مساوية لرتبتك أو أعلى")
        return actor, target, target_account, actor_rank, target_rank

    @app.post("/v42/factions/members/promote")
    def v42_faction_promote(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, db)
        if target_rank >= 12 or (actor_rank in (11, 12) and target_rank >= 10):
            raise HTTPException(403, "لا يمكن ترقية العضو إلى رتبة نائب أو قائد؛ هذه صلاحية القائد فقط")
        target.rank = target_rank + 2
        db.add(FactionActionLog(account_id=account.id, faction_id=actor.faction_id,
            action_key="faction.member.promote", target_account_id=target_account.id,
            details=f"from={target_rank};to={target_rank + 1};reason={data.reason.strip()}"))
        db.commit()
        return {"success": True, "rank_number": target_rank + 1}

    @app.post("/v42/factions/members/demote")
    def v42_faction_demote(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, db)
        if target_rank <= 0:
            raise HTTPException(409, "العضو في أدنى رتبة بالفعل")
        target.rank = target_rank
        db.add(FactionActionLog(account_id=account.id, faction_id=actor.faction_id,
            action_key="faction.member.demote", target_account_id=target_account.id,
            details=f"from={target_rank};to={target_rank - 1};reason={data.reason.strip()}"))
        db.commit()
        return {"success": True, "rank_number": target_rank - 1}

    @app.post("/v42/factions/members/reprimand")
    def v42_faction_reprimand(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, db)
        now = datetime.now(timezone.utc)
        db.execute(reprimands.insert().values(
            account_id=target_account.id, faction_id=actor.faction_id,
            issued_by=account.id, reason=data.reason.strip(), created_at=now,
        ))
        count = db.scalar(select(func.count()).select_from(reprimands).where(
            reprimands.c.account_id == target_account.id,
            reprimands.c.faction_id == actor.faction_id,
        )) or 0
        expelled = count >= 3
        if expelled:
            old_faction = target.faction_id
            db.delete(target)
            if FactionMemberUnit is not None:
                unit = db.get(FactionMemberUnit, target_account.id)
                if unit:
                    db.delete(unit)
            profile = db.scalar(select(Profile).where(Profile.account_id == target_account.id).with_for_update())
            if profile:
                profile.faction = "Civilian"
            db.add(FactionActionLog(account_id=account.id, faction_id=old_faction,
                action_key="faction.member.auto_expel_three_reprimands",
                target_account_id=target_account.id,
                details=f"reprimands={count};third_reason={data.reason.strip()}"))
        else:
            db.add(FactionActionLog(account_id=account.id, faction_id=actor.faction_id,
                action_key="faction.member.reprimand", target_account_id=target_account.id,
                details=f"reprimands={count};reason={data.reason.strip()}"))
        db.commit()
        return {"success": True, "reprimands": int(count), "expelled": expelled,
                "message": "تم طرد العضو تلقائياً بعد التوبيخ الثالث" if expelled else "تم تسجيل التوبيخ"}

    @app.post("/v42/factions/members/expel")
    def v42_faction_expel(data: FactionCommandAction, account=Depends(current_account), db=Depends(db_dep)):
        actor, target, target_account, actor_rank, target_rank = load_command_target(account, data.target_account_id, db)
        old_faction = target.faction_id
        db.delete(target)
        if FactionMemberUnit is not None:
            unit = db.get(FactionMemberUnit, target_account.id)
            if unit:
                db.delete(unit)
        profile = db.scalar(select(Profile).where(Profile.account_id == target_account.id).with_for_update())
        if profile:
            profile.faction = "Civilian"
        db.add(FactionActionLog(account_id=account.id, faction_id=old_faction,
            action_key="faction.member.expel", target_account_id=target_account.id,
            details=f"reason={data.reason.strip()}"))
        db.commit()
        return {"success": True, "expelled": True}
