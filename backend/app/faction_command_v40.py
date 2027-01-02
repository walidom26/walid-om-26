"""V40 authoritative faction command and uniform contract.

This layer composes the existing V23/V27 systems; it does not create parallel
memberships or make SWAT/FTO/UFS/IRC independent factions.
"""
import json, time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, select
from sqlalchemy.orm import Mapped, mapped_column


def register_v40(app, ns):
    globals().update(ns)
    Base = ns["Base"]
    FactionMembership = ns["FactionMembership"]
    Account = ns["Account"]
    FactionMemberUnit = ns["FactionMemberUnit"]
    CharacterAppearance = ns["CharacterAppearance"]
    FactionActionLog = ns["FactionActionLog"]
    V23FactionRecord = ns["V23FactionRecord"]
    V23_FACTIONS = ns["V23_FACTIONS"]
    FACTION_FLEET = ns["FACTION_FLEET"]
    current_account = ns["current_account"]
    db_dep = ns["db_dep"]
    FactionLeave = ns["FactionLeave"]

    class V40FactionAppointment(Base):
        __tablename__ = "v40_faction_appointments"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        actor_account_id: Mapped[int] = mapped_column(Integer, index=True)
        target_account_id: Mapped[int] = mapped_column(Integer, index=True)
        old_rank: Mapped[int] = mapped_column(Integer)
        new_rank: Mapped[int] = mapped_column(Integer)
        old_unit_id: Mapped[str] = mapped_column(String(40))
        new_unit_id: Mapped[str] = mapped_column(String(40))
        reason: Mapped[str] = mapped_column(String(300))
        created_at: Mapped[int] = mapped_column(Integer, index=True)

    class V40UniformIssue(Base):
        __tablename__ = "v40_uniform_issues"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(Integer, index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        rank: Mapped[int] = mapped_column(Integer)
        unit_id: Mapped[str] = mapped_column(String(40))
        uniform_id: Mapped[str] = mapped_column(String(120))
        issued_at: Mapped[int] = mapped_column(Integer, index=True)

    class AppointmentIn(BaseModel):
        account_id: int = Field(gt=0)
        rank: int = Field(ge=1, le=14)
        unit_id: str = Field(min_length=2, max_length=40)
        assignment: str = Field(default="", max_length=64)
        mission_profile: str = Field(default="standard", max_length=64)
        reason: str = Field(min_length=5, max_length=300)

    class UniformRefreshIn(BaseModel):
        force: bool = False

    allowed_units = {
        "police": {"general", "patrol", "traffic", "investigations", "fto", "swat", "ufs"},
        "army": {"general", "infantry", "training", "base_security", "logistics", "operations"},
        "ems": {"general", "ambulance", "emergency", "triage", "medical_center", "transport"},
        "republican_guard": {"general", "personal_protection", "government_protection", "convoy", "ceremonial", "operations", "heavy_vehicles"},
    }
    command_rank = {"police": 12, "army": 12, "ems": 12, "republican_guard": 12}
    unit_rank = {
        "fto": 5, "swat": 7, "ufs": 9,
        "logistics": 2, "operations": 4, "heavy_vehicles": 10,
        "personal_protection": 3, "government_protection": 3,
        "convoy": 4, "emergency": 2, "triage": 2, "medical_center": 5, "transport": 2,
    }

    def member(account, db):
        return db.get(FactionMembership, account.id)

    def unit_of(db, account_id):
        row = db.get(FactionMemberUnit, account_id)
        return row.unit_id if row else "general"

    def unit_context(db, account_id):
        row = db.get(FactionMemberUnit, account_id)
        return (row.unit_id, getattr(row, "assignment", "general"), getattr(row, "mission_profile", "standard")) if row else ("general", "general", "standard")

    def leave_state(db, account_id, now):
        row = db.scalar(select(FactionLeave).where(FactionLeave.account_id == account_id).order_by(FactionLeave.id.desc()).limit(1))
        return row if row and row.status == "approved" and row.starts_at <= now < row.ends_at else None

    def official_uniform(faction_id, rank, unit_id):
        unit = unit_id if unit_id in allowed_units.get(faction_id, set()) else "general"
        return official_uniform_payload(faction_id, rank, unit, unit, "standard", True, False)

    def profile_payload(account, db):
        row = member(account, db)
        if not row:
            return {"member": False, "uniform": official_uniform("civilian", 0, "general")}
        now = int(time.time())
        leave = leave_state(db, account.id, now)
        uid, assignment, mission = unit_context(db, account.id)
        return {
            "member": True, "faction_id": row.faction_id, "rank": row.rank,
            "rank_name": V23_FACTIONS.get(row.faction_id, {}).get("ranks", [""])[max(0, min(row.rank - 1, len(V23_FACTIONS.get(row.faction_id, {}).get("ranks", [""])) - 1))],
            "unit_id": uid, "assignment": assignment, "mission_profile": mission, "on_duty": bool(row.on_duty), "on_leave": bool(leave),
            "leave_ends_at": leave.ends_at if leave else 0,
            "uniform": official_uniform_payload(row.faction_id, row.rank, uid, assignment, mission, bool(row.on_duty), bool(leave)),
            "fleet": FACTION_FLEET.get(row.faction_id, []),
            "capabilities": sorted(k for k, minimum in V23_FACTIONS.get(row.faction_id, {}).get("caps", {}).items() if row.rank >= minimum),
        }

    @app.get("/v40/factions/catalog")
    def v40_catalog():
        result = {}
        for fid, cfg in V23_FACTIONS.items():
            result[fid] = {"name": cfg["name"], "ranks": cfg["ranks"], "units": cfg["units"], "uniforms": cfg["uniforms"], "fleet": FACTION_FLEET.get(fid, []), "command_rank": command_rank.get(fid)}
        return {"factions": result, "notes": ["SWAT وFTO وUFS وIRC وحدات شرطة وليست فصائل مستقلة.", "الزي الرسمي يحسبه الخادم من العضوية والرتبة والوحدة والدوام."]}

    @app.get("/v40/factions/profile")
    def v40_profile(account=Depends(current_account), db=Depends(db_dep)):
        return profile_payload(account, db)

    @app.post("/v40/factions/members/appoint")
    def v40_appoint(data: AppointmentIn, account=Depends(current_account), db=Depends(db_dep)):
        actor = member(account, db)
        target_account = db.get(Account, data.account_id)
        if not target_account or target_account.server_id != account.server_id:
            raise HTTPException(404, "العضو المستهدف غير موجود على هذا السيرفر")
        target = db.get(FactionMembership, data.account_id)
        if not actor or not actor.on_duty or actor.faction_id not in command_rank or actor.rank < command_rank[actor.faction_id]:
            raise HTTPException(403, "تتطلب التعيينات قيادة الفصيل ودواماً فعالاً")
        if not target or target.faction_id != actor.faction_id or target.account_id == account.id:
            raise HTTPException(404, "العضو المستهدف ليس من فصيلك")
        if target.rank >= actor.rank or data.rank >= actor.rank:
            raise HTTPException(403, "لا يمكن التعيين إلى رتبة مساوية أو أعلى من رتبتك")
        if data.unit_id not in allowed_units.get(actor.faction_id, set()):
            raise HTTPException(400, "الوحدة غير معتمدة لهذا الفصيل")
        rank_names = V23_FACTIONS.get(actor.faction_id, {}).get("ranks", [])
        if rank_names and data.rank > len(rank_names):
            raise HTTPException(400, "الرتبة تتجاوز الحد الأعلى المعتمد للفصيل")
        # Keep V40 appointments identical to the existing V27 police-unit rank bands.
        if actor.faction_id == "police":
            police_unit_ranks = {"fto": {5, 6}, "swat": {7, 8}, "ufs": {9}}
            eligible_ranks = police_unit_ranks.get(data.unit_id)
            if eligible_ranks is not None and data.rank not in eligible_ranks:
                raise HTTPException(400, "رتبة العضو لا تسمح بالتعيين في هذه الوحدة")
        required = unit_rank.get(data.unit_id, 1)
        if data.rank < required:
            raise HTTPException(400, "رتبة العضو لا تسمح بهذه الوحدة")
        old_rank, old_unit = target.rank, unit_of(db, target.account_id)
        target.rank = data.rank
        unit = db.get(FactionMemberUnit, target.account_id)
        if unit:
            unit.unit_id = data.unit_id; unit.assignment = data.assignment or data.unit_id; unit.mission_profile = data.mission_profile; unit.updated_by = account.id
        else:
            db.add(FactionMemberUnit(account_id=target.account_id, unit_id=data.unit_id, assignment=data.assignment or data.unit_id, mission_profile=data.mission_profile, updated_by=account.id))
        details = json.dumps({"old_rank": old_rank, "new_rank": data.rank, "old_unit": old_unit, "new_unit": data.unit_id, "reason": data.reason}, ensure_ascii=False)
        db.add(V40FactionAppointment(faction_id=actor.faction_id, actor_account_id=account.id, target_account_id=target.account_id, old_rank=old_rank, new_rank=data.rank, old_unit_id=old_unit, new_unit_id=data.unit_id, reason=data.reason, created_at=int(time.time())))
        db.add(V23FactionRecord(faction_id=actor.faction_id, actor_account_id=account.id, target_account_id=target.account_id, action_key="command.appointment", details=details, status="completed"))
        db.add(FactionActionLog(account_id=account.id, faction_id=actor.faction_id, action_key="command.appointment", target_account_id=target.account_id, details=details))
        db.commit()
        return {"success": True, "member": profile_payload(type("A", (), {"id": target.account_id})(), db)}

    @app.post("/v40/factions/uniform/refresh")
    def v40_uniform_refresh(data: UniformRefreshIn, account=Depends(current_account), db=Depends(db_dep)):
        row = member(account, db)
        if not row: raise HTTPException(403, "عضوية فصيل مطلوبة")
        if not row.on_duty: raise HTTPException(403, "لا يصرف الزي الرسمي خارج الدوام")
        uid, assignment, mission = unit_context(db, account.id)
        uniform = official_uniform_payload(row.faction_id, row.rank, uid, assignment, mission, True, False)
        appearance = db.get(CharacterAppearance, account.id)
        if not appearance: appearance = CharacterAppearance(account_id=account.id); db.add(appearance)
        outfit = {"official_uniform": uniform["id"], "faction_id": row.faction_id, "unit_id": uid, "rank": row.rank}
        appearance.outfit_json = json.dumps(outfit, ensure_ascii=False)
        db.add(V40UniformIssue(account_id=account.id, faction_id=row.faction_id, rank=row.rank, unit_id=uid, uniform_id=uniform["id"], issued_at=int(time.time())))
        db.add(FactionActionLog(account_id=account.id, faction_id=row.faction_id, action_key="uniform.issue", details=uniform["id"]))
        db.commit()
        return {"success": True, "uniform": uniform, "appearance": outfit}

    @app.get("/v40/factions/records")
    def v40_records(limit: int = 100, account=Depends(current_account), db=Depends(db_dep)):
        row = member(account, db)
        if not row: raise HTTPException(403, "عضوية فصيل مطلوبة")
        local_accounts = select(Account.id).where(Account.server_id == account.server_id)
        rows = db.scalars(select(V23FactionRecord).where(
            V23FactionRecord.faction_id == row.faction_id,
            V23FactionRecord.actor_account_id.in_(local_accounts),
            (V23FactionRecord.target_account_id.is_(None) |
             V23FactionRecord.target_account_id.in_(local_accounts))
        ).order_by(V23FactionRecord.id.desc()).limit(max(1, min(limit, 200)))).all()
        return {"faction_id": row.faction_id, "records": [{"id": r.id, "actor_account_id": r.actor_account_id, "target_account_id": r.target_account_id, "action": r.action_key, "details": r.details, "status": r.status, "created_at": r.created_at.isoformat()} for r in rows]}

    Base.metadata.create_all(ns["engine"])
