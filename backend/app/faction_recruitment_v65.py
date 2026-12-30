from __future__ import annotations

import json
import math
import os
import time
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column


FACTIONS = {"police", "ems", "army", "republican_guard"}
FACTION_LABELS = {
    "police": "الشرطة",
    "ems": "الطب والإسعاف",
    "army": "الجيش",
    "republican_guard": "الحرس الجمهوري",
}
AUTHORITY_RANKS = frozenset({11, 12, 13, 14})  # Public ranks 10–13; database ranks are one-based.
RANK_ONE_UNITS = {
    "police": "patrol",
    "ems": "ambulance",
    "army": "infantry",
    "republican_guard": "ceremonial",
}
# Coordinates match isolated generated HQ interiors: police -150, army -300, guard -450, EMS -600 on the Y axis.
# A checkpoint is accepted only when the authenticated player's live world socket is nearby.
TOURS = {
    "police": {
        "reception": {"name": "الاستقبال والتوظيف", "x": 0.0, "y": -145.8, "z": 8.5, "radius": 7.0},
        "interview": {"name": "مكتب المقابلات", "x": -10.5, "y": -145.8, "z": -7.0, "radius": 7.0},
    },
    "ems": {
        "reception": {"name": "استقبال المستشفى", "x": 0.0, "y": -600.0, "z": -5.0, "radius": 7.0},
        "interview": {"name": "قاعة المقابلة", "x": 14.0, "y": -595.1, "z": 48.0, "radius": 7.0},
    },
    "army": {
        "gate": {"name": "بوابة القاعدة", "x": 0.0, "y": -300.0, "z": -8.0, "radius": 7.0},
        "operations": {"name": "مركز القيادة", "x": -10.0, "y": -296.0, "z": -6.0, "radius": 7.0},
    },
    "republican_guard": {
        "gate": {"name": "بوابة الحرس", "x": -10.0, "y": -450.0, "z": 4.6, "radius": 7.0},
        "operations": {"name": "مقر القيادة", "x": 0.0, "y": -445.8, "z": -5.0, "radius": 7.0},
    },
}


class InterviewStartIn(BaseModel):
    recruitment_id: int = Field(gt=0)


class InterviewResultIn(BaseModel):
    recruitment_id: int = Field(gt=0)
    passed: bool


class InviteResponseIn(BaseModel):
    invite_id: int = Field(gt=0)
    accepted: bool


class TrainingTaskIn(BaseModel):
    task_id: str = Field(min_length=1, max_length=40)


def register_v65(app: FastAPI, ctx: dict) -> None:
    Base = ctx["Base"]
    engine = ctx["engine"]
    Account = ctx["Account"]
    Profile = ctx["Profile"]
    FactionMembership = ctx["FactionMembership"]
    FactionActionLog = ctx.get("FactionActionLog")
    GuardPermanentExclusion = ctx["GuardPermanentExclusion"]
    CharacterAppearance = ctx["CharacterAppearance"]
    current_account = ctx["current_account"]
    db_dep = ctx["db_dep"]
    write_db_dep = ctx.get("serialized_write_db_dep", db_dep)
    live_world = ctx["live_world"]
    official_uniform_payload = ctx["official_uniform_payload"]

    class FactionRecruitment(Base):
        __tablename__ = "v65_faction_recruitment"
        __table_args__ = (UniqueConstraint("account_id", name="uq_v65_recruitment_account"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        interviewer_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
        status: Mapped[str] = mapped_column(String(32), default="trainee", index=True)
        outfit_key: Mapped[str] = mapped_column(String(96), default="")
        created_at: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[int] = mapped_column(Integer, default=0)

    class FactionTrainingProgress(Base):
        __tablename__ = "v66_faction_training_progress"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        recruitment_id: Mapped[int] = mapped_column(ForeignKey("v65_faction_recruitment.id"), unique=True, index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), unique=True, index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        points: Mapped[int] = mapped_column(Integer, default=0)
        completed_tasks_json: Mapped[str] = mapped_column(Text, default="[]")
        contract_version: Mapped[str] = mapped_column(String(32), default="faction-trainee-v1")
        contract_accepted_at: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[int] = mapped_column(Integer, default=0)

    class FactionRecruitmentInvite(Base):
        __tablename__ = "v66_faction_recruitment_invites"
        __table_args__ = (UniqueConstraint("recruitment_id", name="uq_v66_recruitment_invite"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        recruitment_id: Mapped[int] = mapped_column(ForeignKey("v65_faction_recruitment.id"), unique=True, index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        issued_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
        status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
        created_at: Mapped[int] = mapped_column(Integer, default=0)
        responded_at: Mapped[int] = mapped_column(Integer, default=0)

    Base.metadata.create_all(engine)

    TRAINING_TASKS = {
        "hq_orientation": {"points": 50, "checkpoint": "reception", "label": "التعرّف على مقر الفصيل", "location_label": "الاستقبال/البوابة"},
        "basic_training": {"points": 50, "checkpoint": "interview", "label": "التدريب الأساسي", "location_label": "قاعة المقابلة/العمليات"},
    }
    TRAINING_REQUIRED_POINTS = 100
    TRAINING_UNITS = {"police": "fto", "ems": "ambulance", "army": "training", "republican_guard": "ceremonial"}
    RANK_ZERO_UNITS = {"police": "fto", "ems": "ambulance", "army": "training", "republican_guard": "ceremonial"}

    def _membership(db, account_id: int):
        return db.get(FactionMembership, account_id)

    def _require_same_server_account(actor_id: int, target_id: int, db):
        actor_account = db.get(Account, actor_id)
        target_account = db.get(Account, target_id)
        if not actor_account or not target_account or actor_account.server_id != target_account.server_id:
            raise HTTPException(404, "طلب التوظيف غير موجود على خادمك.")
        return target_account

    def _require_same_server_room(actor_id: int, target_id: int, db):
        _require_same_server_account(actor_id, target_id, db)
        actor_session = live_world.by_account.get(actor_id)
        target_session = live_world.by_account.get(target_id)
        if not actor_session or not target_session or actor_session[0] != target_session[0]:
            raise HTTPException(409, "يجب وجود المتقدم والمقابِل في غرفة اللعب نفسها.")


    def _world_position(account_id: int) -> Optional[dict]:
        session = live_world.by_account.get(account_id)
        if not session:
            return None
        room, ws = session
        entry = live_world.rooms.get(room, {}).get(account_id)
        state = entry.get("state") if entry and entry.get("ws") is ws else None
        if not isinstance(state, dict):
            return None
        try:
            position = {axis: float(state.get(axis, 0.0)) for axis in ("x", "y", "z")}
        except (TypeError, ValueError):
            return None
        if not all(math.isfinite(v) for v in position.values()):
            return None
        return position

    def _near(account_id: int, point: dict) -> bool:
        pos = _world_position(account_id)
        if not pos:
            raise HTTPException(409, "اتصل بعالم اللعب الجماعي حتى نتحقق من موقعك.")
        dx = pos["x"] - float(point["x"])
        dy = pos["y"] - float(point["y"])
        dz = pos["z"] - float(point["z"])
        return dx * dx + dy * dy + dz * dz <= float(point.get("radius", 7.0)) ** 2

    def _uniform(faction_id: str, rank: int = 0, unit: Optional[str] = None, mission: str = "training") -> dict:
        unit_id = unit or RANK_ZERO_UNITS[faction_id]
        return official_uniform_payload(faction_id, rank, unit_id,
            assignment=unit_id, mission_profile=mission, on_duty=True, on_leave=False)

    def _payload(row, db) -> dict:
        faction = row.faction_id
        membership = db.get(FactionMembership, row.account_id)
        progress = db.scalar(select(FactionTrainingProgress).where(FactionTrainingProgress.recruitment_id == row.id).with_for_update())
        invite = db.scalar(select(FactionRecruitmentInvite).where(FactionRecruitmentInvite.recruitment_id == row.id).with_for_update())
        public_rank = max(0, int(membership.rank) - 1) if membership else 0
        payload = {
            "id": row.id,
            "faction_id": faction,
            "faction_name": FACTION_LABELS[faction],
            "status": row.status,
            "outfit_key": row.outfit_key,
            "rank": public_rank,
            "training_points": int(progress.points) if progress else 0,
            "training_required_points": TRAINING_REQUIRED_POINTS,
            "completed_tasks": json.loads(progress.completed_tasks_json or "[]") if progress else [],
        }
        if row.status in ("trainee", "trainee_ready", "waiting_interview", "invite_pending"):
            is_ready = row.status in ("trainee_ready", "waiting_interview", "invite_pending")
            training_style = "training_ready" if is_ready else "training"
            training_uniform = _uniform(faction, 0, TRAINING_UNITS[faction], training_style)
            training_uniform["name"] = FACTION_LABELS[faction] + (" — متدرب جاهز" if is_ready else " — متدرب")
            payload["uniform"] = training_uniform
        if invite:
            payload["invite"] = {"id": invite.id, "status": invite.status, "issued_by": invite.issued_by}
        if membership:
            payload["unit_id"] = RANK_ZERO_UNITS[faction]
            payload["uniform"] = _uniform(faction, public_rank, RANK_ZERO_UNITS[faction], "standard")
        return payload

    def _can_interview(db, membership, faction_id: str) -> bool:
        return bool(membership and membership.faction_id == faction_id and int(membership.rank) in AUTHORITY_RANKS)

    @app.get("/factions/recruitment/config")
    def recruitment_config():
        return {"factions": {
            faction: {
                "name": FACTION_LABELS[faction],
                "checkpoints": [{"id": key, **TOURS[faction][key]} for key in (("reception",) if faction in ("police", "ems") else ("gate",))],
            } for faction in FACTIONS
        }}

    @app.post("/factions/recruitment/sign")
    def recruitment_sign(data: dict, account=Depends(current_account), db=Depends(write_db_dep)):
        # Serialize concurrent applications for the same account before checking membership or active recruitment.
        locked_account = db.scalar(select(Account).where(Account.id == account.id).with_for_update())
        if not locked_account:
            raise HTTPException(401, "الحساب غير متاح.")
        faction_id = str(data.get("faction_id", "")).strip().lower()
        if faction_id not in FACTIONS:
            raise HTTPException(400, "الفصيل غير مدعوم في نظام التوظيف.")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if not profile or int(profile.level or 1) < 10:
            raise HTTPException(403, "يجب أن يكون مستواك 10 على الأقل للانضمام إلى الفصيل.")
        if not bool(data.get("contract_accepted", False)):
            raise HTTPException(422, "يجب قراءة عقد الفصيل والموافقة عليه أولاً.")
        if db.get(FactionMembership, account.id):
            raise HTTPException(409, "لا يمكنك التقدم وأنت عضو في فصيل.")
        if faction_id == "republican_guard" and db.get(GuardPermanentExclusion, account.id):
            raise HTTPException(403, "الإقصاء الدائم يمنع العودة إلى الحرس الجمهوري.")
        if not _near(account.id, TOURS[faction_id]["reception" if faction_id in ("police", "ems") else ("gate" if faction_id in ("army", "republican_guard") else "reception")]):
            raise HTTPException(409, "اقترب من استقبال مقر الفصيل لتوقيع طلب الانضمام.")
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.account_id == account.id).with_for_update())
        if row and row.status not in ("rejected",):
            raise HTTPException(409, "لديك طلب توظيف نشط بالفعل.")
        now = int(time.time())
        if row:
            row.faction_id = faction_id
            row.status = "trainee"
            row.interviewer_id = None
            row.outfit_key = f"{faction_id}:trainee"
            row.updated_at = now
        else:
            row = FactionRecruitment(account_id=account.id, faction_id=faction_id,
                status="trainee", outfit_key=f"{faction_id}:trainee",
                created_at=now, updated_at=now)
            db.add(row)
            db.flush()
        progress = db.scalar(select(FactionTrainingProgress).where(FactionTrainingProgress.recruitment_id == row.id))
        if progress is None:
            progress = FactionTrainingProgress(recruitment_id=row.id, account_id=account.id,
                faction_id=faction_id, points=0, completed_tasks_json="[]", contract_version="faction-trainee-v1", contract_accepted_at=now, updated_at=now)
            db.add(progress)
        else:
            progress.points = 0
            progress.completed_tasks_json = "[]"
            progress.contract_version = "faction-trainee-v1"
            progress.contract_accepted_at = now
            progress.updated_at = now
        trainee_uniform = _uniform(faction_id, 0, TRAINING_UNITS[faction_id], "training")
        db.commit()
        db.refresh(row)
        return {"success": True, **_payload(row, db), "uniform": trainee_uniform,
            "contract": {"accepted": True, "version": "faction-trainee-v1"}}

    @app.get("/factions/recruitment/me")
    def recruitment_me(account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.account_id == account.id))
        if not row:
            return {"application": None, "member": bool(db.get(FactionMembership, account.id))}
        return {"application": _payload(row, db), "member": bool(db.get(FactionMembership, account.id))}

    @app.get("/factions/recruitment/board")
    def recruitment_board(account=Depends(current_account), db=Depends(db_dep)):
        membership = _membership(db, account.id)
        if not membership or membership.faction_id not in FACTIONS or not _can_interview(db, membership, membership.faction_id):
            raise HTTPException(403, "لوحة المتقدمين مخصصة لمسؤولي الفصيل من الرتب 10 إلى 13.")
        rows = db.scalars(
            select(FactionRecruitment)
            .join(Account, Account.id == FactionRecruitment.account_id)
            .where(
                FactionRecruitment.faction_id == membership.faction_id,
                FactionRecruitment.status.in_(["trainee_ready", "waiting_interview"]),
                Account.server_id == account.server_id,
            )
            .order_by(FactionRecruitment.created_at.asc(), FactionRecruitment.id.asc())
            .limit(100)
        ).all()
        result = []
        for row in rows:
            profile = db.scalar(select(Profile).where(Profile.account_id == row.account_id))
            result.append({**_payload(row, db), "account_id": row.account_id,
                "display_name": profile.display_name if profile else f"Player {row.account_id}"})
        return {"items": result, "faction_id": membership.faction_id, "rank": max(0, int(membership.rank) - 1)}

    @app.post("/factions/recruitment/interview/start")
    def recruitment_interview_start(data: InterviewStartIn, account=Depends(current_account), db=Depends(write_db_dep)):
        interviewer = _membership(db, account.id)
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.id == data.recruitment_id).with_for_update())
        if not row:
            raise HTTPException(404, "طلب التوظيف غير موجود.")
        _require_same_server_room(account.id, row.account_id, db)
        if not _can_interview(db, interviewer, row.faction_id):
            raise HTTPException(403, "المقابلة متاحة لمسؤولي الفصيل فقط.")
        if row.status not in ("trainee_ready", "waiting_interview"):
            raise HTTPException(409, "المتقدم لم يكمل نقاط التدريب بعد.")
        active_interview = db.scalar(
            select(FactionRecruitment)
            .join(Account, Account.id == FactionRecruitment.account_id)
            .where(
                FactionRecruitment.faction_id == row.faction_id,
                FactionRecruitment.status == "interviewing",
                FactionRecruitment.id != row.id,
                Account.server_id == account.server_id,
            )
            .limit(1)
        )
        if active_interview:
            raise HTTPException(409, "هناك مقابلة أخرى جارية؛ انتظر دورك في قائمة المتدربين.")
        queue_rows = db.scalars(
            select(FactionRecruitment)
            .join(Account, Account.id == FactionRecruitment.account_id)
            .where(
                FactionRecruitment.faction_id == row.faction_id,
                FactionRecruitment.status.in_(["trainee_ready", "waiting_interview"]),
                FactionRecruitment.created_at <= row.created_at,
                Account.server_id == account.server_id,
            )
            .order_by(FactionRecruitment.created_at.asc(), FactionRecruitment.id.asc())
            .with_for_update()
        ).all()
        # Re-check after locking the queue so concurrent leaders cannot start two interviews.
        active_interview = db.scalar(
            select(FactionRecruitment)
            .join(Account, Account.id == FactionRecruitment.account_id)
            .where(
                FactionRecruitment.faction_id == row.faction_id,
                FactionRecruitment.status == "interviewing",
                FactionRecruitment.id != row.id,
                Account.server_id == account.server_id,
            )
            .with_for_update()
            .limit(1)
        )
        if active_interview:
            raise HTTPException(409, "هناك مقابلة أخرى جارية؛ انتظر دورك في قائمة المتدربين.")
        first_online = next((queued for queued in queue_rows
            if _world_position(queued.account_id) is not None), None)
        if first_online is not None and first_online.id != row.id:
            raise HTTPException(409, "انتظر دور المتقدم الأسبق في قائمة المقابلات.")
        interview_point = TOURS[row.faction_id].get("interview")
        if interview_point is None:
            interview_point = TOURS[row.faction_id].get("operations")
        if interview_point is None:
            interview_point = TOURS[row.faction_id].get("reception", TOURS[row.faction_id].get("gate"))
        if not interview_point or not _near(account.id, interview_point) or not _near(row.account_id, interview_point):
            raise HTTPException(409, "يجب حضور المتقدم والمقابِل داخل غرفة المقابلات في المقر.")
        row.status = "interviewing"
        row.interviewer_id = account.id
        row.updated_at = int(time.time())
        db.commit()
        return {"success": True, **_payload(row, db)}

    @app.post("/factions/recruitment/training/complete")
    def recruitment_training_complete(data: TrainingTaskIn, account=Depends(current_account), db=Depends(write_db_dep)):
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.account_id == account.id))
        if not row or row.status != "trainee":
            raise HTTPException(409, "لا يوجد تدريب متدرب نشط.")
        task = TRAINING_TASKS.get(data.task_id)
        if not task:
            raise HTTPException(400, "مهمة التدريب غير معروفة.")
        point_key = task["checkpoint"]
        point = TOURS[row.faction_id].get(point_key)
        if point is None and point_key == "interview":
            point = TOURS[row.faction_id].get("operations")
        if point is None:
            point = TOURS[row.faction_id].get("reception", TOURS[row.faction_id].get("gate"))
        if not point or not _near(account.id, point):
            raise HTTPException(409, f"اذهب إلى {task['location_label']} لإكمال هذه المهمة.")
        progress = db.scalar(select(FactionTrainingProgress).where(FactionTrainingProgress.recruitment_id == row.id))
        if progress is None:
            raise HTTPException(409, "سجل نقاط التدريب غير موجود.")
        completed = json.loads(progress.completed_tasks_json or "[]")
        if data.task_id in completed:
            raise HTTPException(409, "أنجزت هذه المهمة من قبل.")
        completed.append(data.task_id)
        progress.completed_tasks_json = json.dumps(completed)
        progress.points = min(TRAINING_REQUIRED_POINTS, int(progress.points) + int(task["points"]))
        progress.updated_at = int(time.time())
        if progress.points >= TRAINING_REQUIRED_POINTS:
            row.status = "trainee_ready"
            row.outfit_key = f"{row.faction_id}:trainee_ready"
            ready_uniform = _uniform(row.faction_id, 0, TRAINING_UNITS[row.faction_id], "training_ready")
            ready_uniform["name"] = FACTION_LABELS[row.faction_id] + " — متدرب جاهز"
            db.commit()
            return {"success": True, **_payload(row, db), "uniform": ready_uniform}
        db.commit()
        return {"success": True, **_payload(row, db), "task": task["label"]}

    @app.post("/factions/recruitment/invite/respond")
    def recruitment_invite_respond(data: InviteResponseIn, account=Depends(current_account), db=Depends(write_db_dep)):
        invite = db.scalar(select(FactionRecruitmentInvite).where(FactionRecruitmentInvite.id == data.invite_id).with_for_update())
        if not invite or invite.account_id != account.id or invite.status != "pending":
            raise HTTPException(404, "دعوة الانضمام غير موجودة أو انتهت صلاحيتها.")
        _require_same_server_account(invite.issued_by, account.id, db)
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.id == invite.recruitment_id).with_for_update())
        if not row or row.status != "invite_pending" or row.account_id != account.id or row.faction_id != invite.faction_id:
            raise HTTPException(409, "طلب الانضمام لم يعد صالحاً.")
        _require_same_server_account(invite.issued_by, account.id, db)
        now = int(time.time())
        invite.status = "accepted" if data.accepted else "declined"
        invite.responded_at = now
        if not data.accepted:
            row.status = "rejected"
            row.updated_at = now
            db.commit()
            return {"success": True, **_payload(row, db), "invite_accepted": False}
        if db.get(FactionMembership, account.id):
            raise HTTPException(409, "أنت عضو بالفعل في فصيل.")
        if invite.faction_id == "republican_guard" and db.get(GuardPermanentExclusion, account.id):
            raise HTTPException(403, "الإقصاء الدائم يمنع الانضمام إلى الحرس الجمهوري.")
        member = FactionMembership(account_id=account.id, faction_id=invite.faction_id, rank=1, on_duty=True)
        db.add(member)
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if profile:
            profile.faction = invite.faction_id
        unit = RANK_ZERO_UNITS[invite.faction_id]
        appearance = db.get(CharacterAppearance, account.id)
        if appearance is None:
            appearance = CharacterAppearance(account_id=account.id)
            db.add(appearance)
        appearance.outfit_json = json.dumps({"top": f"{invite.faction_id}_rank0_top",
            "bottom": f"{invite.faction_id}_rank0_bottom", "shoes": f"{invite.faction_id}_service_boots",
            "accessory": f"{invite.faction_id}_rank0_badge"}, ensure_ascii=False)
        row.status = "joined"
        row.outfit_key = f"{invite.faction_id}:rank_0:{unit}"
        row.updated_at = now
        if FactionActionLog is not None:
            db.add(FactionActionLog(account_id=account.id, faction_id=invite.faction_id,
                action_key="faction.member.add", target_account_id=account.id,
                details="from=none;to=0;reason=recruitment_invite_accepted"))
        db.commit()
        db.refresh(member)
        return {"success": True, **_payload(row, db), "rank": 0, "unit_id": unit,
            "uniform": _uniform(invite.faction_id, 0, unit, "standard"),
            "permissions": [f"{invite.faction_id}.base_access", "faction.radio", "faction.tasks"]}

    @app.post("/factions/recruitment/interview/result")
    def recruitment_interview_result(data: InterviewResultIn, account=Depends(current_account), db=Depends(write_db_dep)):
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.id == data.recruitment_id).with_for_update())
        if not row or row.status != "interviewing" or row.interviewer_id != account.id:
            raise HTTPException(403, "قرار المقابلة من صلاحية المسؤول الذي يجريها فقط.")
        _require_same_server_room(account.id, row.account_id, db)
        membership = _membership(db, account.id)
        if not _can_interview(db, membership, row.faction_id):
            raise HTTPException(403, "هذه الصلاحية لمسؤولي الفصيل فقط.")
        interview_point = TOURS[row.faction_id].get("interview")
        if interview_point is None:
            interview_point = TOURS[row.faction_id].get("operations")
        if interview_point is None:
            interview_point = TOURS[row.faction_id].get("reception", TOURS[row.faction_id].get("gate"))
        if not interview_point or not _near(account.id, interview_point) or not _near(row.account_id, interview_point):
            raise HTTPException(409, "يجب أن يكون المسؤول والمتقدم حاضرين معاً في مقر الفصيل.")
        row.updated_at = int(time.time())
        if data.passed:
            invite = db.scalar(select(FactionRecruitmentInvite).where(FactionRecruitmentInvite.recruitment_id == row.id))
            if invite is None:
                invite = FactionRecruitmentInvite(recruitment_id=row.id, account_id=row.account_id,
                    faction_id=row.faction_id, issued_by=account.id, status="pending",
                    created_at=int(time.time()), responded_at=0)
                db.add(invite)
            else:
                invite.issued_by = account.id
                invite.status = "pending"
                invite.created_at = int(time.time())
                invite.responded_at = 0
            row.status = "invite_pending"
            row.outfit_key = f"{row.faction_id}:interview_passed"
        else:
            row.status = "rejected"
            row.outfit_key = ""
        row.interviewer_id = None
        db.commit()
        if data.passed:
            return {"success": True, **_payload(row, db),
                "status": "invite_pending", "invite_sent": True}
        return {"success": True, **_payload(row, db)}
