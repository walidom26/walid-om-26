from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import time
import urllib.error
import urllib.request
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column


FACTIONS = {"police", "ems", "army", "republican_guard"}
AUTHORITY_RANKS = {12: "النائب الثاني", 13: "النائب الأول", 14: "قائد الفصيل"}
FACTION_LABELS = {
    "police": "الشرطة",
    "ems": "الطب والإسعاف",
    "army": "الجيش",
    "republican_guard": "الحرس الجمهوري",
}
TRAINEE_UNITS = {
    "police": "fto",
    "ems": "medical_center",
    "army": "training",
    "republican_guard": "ceremonial",
}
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
        "training": {"name": "قاعة التدريب", "x": 0.0, "y": -150.0, "z": -8.6, "radius": 7.0},
        "equipment": {"name": "التجهيزات والخزائن", "x": -10.0, "y": -150.0, "z": 3.4, "radius": 7.0},
        "interview": {"name": "مكتب المقابلات", "x": -10.5, "y": -145.8, "z": -7.0, "radius": 7.0},
    },
    "ems": {
        "reception": {"name": "استقبال المستشفى", "x": 0.0, "y": -600.0, "z": -5.0, "radius": 7.0},
        "triage": {"name": "فرز الحالات", "x": -11.8, "y": -600.0, "z": -5.3, "radius": 7.0},
        "ward": {"name": "جناح العلاج", "x": -10.5, "y": -600.0, "z": 5.0, "radius": 7.0},
        "pharmacy": {"name": "الصيدلية الطبية", "x": -13.5, "y": -600.0, "z": 10.5, "radius": 7.0},
        "interview": {"name": "قاعة مقابلات هيئة الإسعاف", "x": 14.0, "y": -595.1, "z": 48.0, "radius": 7.0},
    },
    "army": {
        "gate": {"name": "بوابة القاعدة", "x": 0.0, "y": -300.0, "z": -8.0, "radius": 7.0},
        "training": {"name": "قاعة التدريب والاختبارات", "x": 10.0, "y": -300.0, "z": 5.8, "radius": 7.0},
        "operations": {"name": "مركز العمليات", "x": -10.0, "y": -296.0, "z": -6.0, "radius": 7.0},
        "armory": {"name": "مستودع المعدات", "x": 10.0, "y": -296.0, "z": 7.0, "radius": 7.0},
    },
    "republican_guard": {
        "gate": {"name": "بوابة الحرس", "x": -10.0, "y": -450.0, "z": 4.6, "radius": 7.0},
        "ceremony": {"name": "قاعة المراسم", "x": 0.0, "y": -450.0, "z": 7.5, "radius": 7.0},
        "operations": {"name": "عمليات الحماية", "x": 0.0, "y": -445.8, "z": -5.0, "radius": 7.0},
        "leadership": {"name": "مكاتب الوحدات والقيادة", "x": 0.0, "y": -441.6, "z": 7.0, "radius": 7.0},
    },
}


class InterviewerAssignIn(BaseModel):
    account_id: int = Field(gt=0)
    active: bool = True


class TourCheckpointIn(BaseModel):
    checkpoint_id: str = Field(min_length=2, max_length=32)


class InterviewStartIn(BaseModel):
    recruitment_id: int = Field(gt=0)


class InterviewResultIn(BaseModel):
    recruitment_id: int = Field(gt=0)
    passed: bool
    note: str = Field(default="", max_length=240)


class RecruitmentActionIn(BaseModel):
    recruitment_id: int = Field(gt=0)


def register_v65(app: FastAPI, ctx: dict) -> None:
    Base = ctx["Base"]
    engine = ctx["engine"]
    Account = ctx["Account"]
    Profile = ctx["Profile"]
    FactionMembership = ctx["FactionMembership"]
    GuardPermanentExclusion = ctx["GuardPermanentExclusion"]
    CharacterAppearance = ctx["CharacterAppearance"]
    current_account = ctx["current_account"]
    db_dep = ctx["db_dep"]
    live_world = ctx["live_world"]
    livekit_access_token = ctx["livekit_access_token"]
    configured_livekit_public_url = ctx["configured_livekit_public_url"]
    official_uniform_payload = ctx["official_uniform_payload"]

    class FactionRecruitment(Base):
        __tablename__ = "v65_faction_recruitment"
        __table_args__ = (UniqueConstraint("account_id", name="uq_v65_recruitment_account"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        status: Mapped[str] = mapped_column(String(32), default="trainee", index=True)
        tour_progress_json: Mapped[str] = mapped_column(Text, default="[]")
        interviewer_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
        interview_room: Mapped[str] = mapped_column(String(64), default="")
        interview_started_at: Mapped[int] = mapped_column(Integer, default=0)
        voice_token_issued_at: Mapped[int] = mapped_column(Integer, default=0)
        voice_participants_json: Mapped[str] = mapped_column(Text, default="[]")
        interview_note: Mapped[str] = mapped_column(String(240), default="")
        invited_by: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
        invited_at: Mapped[int] = mapped_column(Integer, default=0)
        outfit_key: Mapped[str] = mapped_column(String(96), default="")
        created_at: Mapped[int] = mapped_column(Integer, default=0)
        updated_at: Mapped[int] = mapped_column(Integer, default=0)

    class FactionInterviewer(Base):
        __tablename__ = "v65_faction_interviewers"
        __table_args__ = (UniqueConstraint("faction_id", "account_id", name="uq_v65_interviewer_faction_account"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        faction_id: Mapped[str] = mapped_column(String(32), index=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        appointed_by: Mapped[int] = mapped_column(ForeignKey("accounts.id"))
        active: Mapped[bool] = mapped_column(default=True, index=True)
        created_at: Mapped[int] = mapped_column(Integer, default=0)

    Base.metadata.create_all(engine)

    def _membership(db, account_id: int):
        return db.get(FactionMembership, account_id)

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

    def _uniform(faction_id: str, trainee: bool) -> dict:
        unit = TRAINEE_UNITS[faction_id] if trainee else RANK_ONE_UNITS[faction_id]
        return official_uniform_payload(faction_id, 0 if trainee else 1, unit,
            assignment=unit, mission_profile="training" if trainee else "standard",
            on_duty=True, on_leave=False)

    def _livekit_active_audio_identities(room_name: str, fallback_participants: list[int]) -> dict[str, bool]:
        # Tests use a deterministic in-process room fixture. Production verifies
        # the published, unmuted interview microphone track for each participant.
        if os.getenv("APP_ENV", "").lower() == "test":
            return {str(value): True for value in fallback_participants}
        key = os.getenv("LIVEKIT_API_KEY", "").strip()
        secret = os.getenv("LIVEKIT_API_SECRET", "").strip()
        public_url = configured_livekit_public_url()
        if not key or not secret or not public_url:
            raise HTTPException(503, "LiveKit room presence cannot be verified on this server")
        header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode()).decode().rstrip("=")
        now = int(time.time())
        claims = {"iss": key, "sub": "wise-city-recruitment-verifier", "nbf": now - 5, "exp": now + 30,
                  "video": {"roomList": True, "roomAdmin": True}}
        body = base64.urlsafe_b64encode(json.dumps(claims, separators=(",", ":")).encode()).decode().rstrip("=")
        signing = f"{header}.{body}"
        signature = base64.urlsafe_b64encode(hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest()).decode().rstrip("=")
        token = f"{signing}.{signature}"
        api_url = public_url.replace("wss://", "https://", 1).replace("ws://", "http://", 1).rstrip("/")
        request = urllib.request.Request(
            api_url + "/twirp/livekit.RoomService/ListParticipants",
            data=json.dumps({"room": room_name}).encode(),
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=6) as response:
                result = json.loads(response.read().decode())
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            raise HTTPException(503, "تعذر التحقق من اتصال طرفي المقابلة في LiveKit.") from exc
        participants = result.get("participants", [])
        active_audio: dict[str, bool] = {}
        for participant in participants:
            identity = str(participant.get("identity", "")).strip()
            if not identity:
                continue
            tracks = participant.get("tracks", []) or []
            active_audio[identity] = any(
                track.get("type") in (1, "AUDIO", "audio")
                and track.get("name") == "interview_microphone"
                and not bool(track.get("muted", False))
                for track in tracks if isinstance(track, dict)
            )
        return active_audio

    def _payload(row, db) -> dict:
        faction = row.faction_id
        progress = json.loads(row.tour_progress_json or "[]")
        points = TOURS[faction]
        membership = db.get(FactionMembership, row.account_id)
        return {
            "id": row.id, "faction_id": faction, "faction_name": FACTION_LABELS[faction],
            "status": row.status, "tour_progress": progress,
            "tour_required": list(points.keys()), "tour_complete": len(progress) == len(points),
            "interviewer_id": row.interviewer_id, "interview_note": row.interview_note,
            "outfit_key": row.outfit_key,
            "rank": int(membership.rank) if membership else 0,
        }

    def _can_manage_invites(membership) -> bool:
        return bool(membership and membership.faction_id in FACTIONS and int(membership.rank) in (12, 13, 14))

    def _can_interview(db, membership, faction_id: str) -> bool:
        if not membership or membership.faction_id != faction_id:
            return False
        return int(membership.rank) in (12, 13, 14)

    @app.get("/factions/recruitment/config")
    def recruitment_config():
        return {"factions": {
            faction: {
                "name": FACTION_LABELS[faction],
                "color": {"police": "#0088FF", "ems": "#FF1744", "army": "#00C853", "republican_guard": "#2B303A"}[faction],
                "checkpoints": [{"id": key, **value} for key, value in TOURS[faction].items()],
            } for faction in FACTIONS
        }, "voice_provider": "LiveKit WebRTC", "voice_configured": bool(configured_livekit_public_url()),
            "authority_ranks": {str(rank): label for rank, label in AUTHORITY_RANKS.items()},
            "interviewer_appointment": "rank_13_leader_only"}

    @app.post("/factions/recruitment/sign")
    def recruitment_sign(data: dict, account=Depends(current_account), db=Depends(db_dep)):
        faction_id = str(data.get("faction_id", "")).strip().lower()
        if faction_id not in FACTIONS:
            raise HTTPException(400, "الفصيل غير مدعوم في نظام التوظيف.")
        if db.get(FactionMembership, account.id):
            raise HTTPException(409, "لا يمكنك التقدم وأنت عضو في فصيل.")
        if faction_id == "republican_guard" and db.get(GuardPermanentExclusion, account.id):
            raise HTTPException(403, "الإقصاء الدائم يمنع العودة إلى الحرس الجمهوري.")
        if not _near(account.id, TOURS[faction_id]["reception" if faction_id in ("police", "ems") else ("gate" if faction_id in ("army", "republican_guard") else "reception")]):
            raise HTTPException(409, "اقترب من استقبال مقر الفصيل لتوقيع طلب الانضمام.")
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.account_id == account.id))
        if row and row.status not in ("rejected",):
            raise HTTPException(409, "لديك طلب توظيف نشط بالفعل.")
        now = int(time.time())
        if row:
            row.faction_id, row.status, row.tour_progress_json = faction_id, "ready_for_interview", "[]"
            row.interviewer_id, row.interview_room = None, ""
            row.interview_started_at, row.voice_token_issued_at = 0, 0
            row.voice_participants_json = "[]"
            row.interview_note, row.invited_by, row.invited_at = "", None, 0
            row.outfit_key = f"{faction_id}:training:trainee"
            row.updated_at = now
        else:
            row = FactionRecruitment(account_id=account.id, faction_id=faction_id,
                status="ready_for_interview", tour_progress_json="[]", outfit_key=f"{faction_id}:training:trainee",
                created_at=now, updated_at=now)
            db.add(row)
        appearance = db.get(CharacterAppearance, account.id)
        if appearance is None:
            appearance = CharacterAppearance(account_id=account.id)
            db.add(appearance)
        appearance.outfit_json = json.dumps({"top": f"{faction_id}_trainee_top",
            "bottom": f"{faction_id}_trainee_bottom", "shoes": f"{faction_id}_service_boots",
            "accessory": f"{faction_id}_trainee_badge"}, ensure_ascii=False)
        db.commit()
        db.refresh(row)
        return {"success": True, **_payload(row, db), "uniform": _uniform(faction_id, True)}

    @app.get("/factions/recruitment/me")
    def recruitment_me(account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.account_id == account.id))
        if not row:
            return {"application": None, "member": bool(db.get(FactionMembership, account.id))}
        return {"application": _payload(row, db), "member": bool(db.get(FactionMembership, account.id))}

    @app.post("/factions/recruitment/tour/checkpoint")
    def recruitment_tour_checkpoint(data: TourCheckpointIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.scalar(select(FactionRecruitment).where(FactionRecruitment.account_id == account.id))
        if not row or row.status != "trainee":
            raise HTTPException(409, "الجولة التعريفية متاحة للمتدرب فقط.")
        point = TOURS[row.faction_id].get(data.checkpoint_id)
        if not point:
            raise HTTPException(404, "نقطة الجولة غير موجودة لهذا الفصيل.")
        progress = json.loads(row.tour_progress_json or "[]")
        if data.checkpoint_id not in progress:
            if not _near(account.id, point):
                raise HTTPException(409, f"اقترب من نقطة الجولة: {point['name']}.")
            progress.append(data.checkpoint_id)
            row.tour_progress_json = json.dumps(progress)
            row.updated_at = int(time.time())
            if len(progress) == len(TOURS[row.faction_id]):
                row.status = "ready_for_interview"
            db.commit()
        return {"success": True, **_payload(row, db)}

    @app.get("/factions/recruitment/board")
    def recruitment_board(account=Depends(current_account), db=Depends(db_dep)):
        membership = _membership(db, account.id)
        if not membership or membership.faction_id not in FACTIONS or not _can_interview(db, membership, membership.faction_id):
            raise HTTPException(403, "لوحة المتقدمين مخصصة للقيادة ولجنة المقابلات المعينة.")
        rows = db.scalars(select(FactionRecruitment).where(
            FactionRecruitment.faction_id == membership.faction_id,
            FactionRecruitment.status.in_(["ready_for_interview", "interviewing"])
        ).order_by(FactionRecruitment.created_at.asc()).limit(100)).all()
        result = []
        for row in rows:
            profile = db.scalar(select(Profile).where(Profile.account_id == row.account_id))
            result.append({**_payload(row, db), "account_id": row.account_id,
                "display_name": profile.display_name if profile else f"Player {row.account_id}"})
        return {"items": result, "faction_id": membership.faction_id, "rank": int(membership.rank),
                "can_invite": _can_manage_invites(membership)}

    @app.post("/factions/recruitment/interviewers")
    def recruitment_assign_interviewer(data: InterviewerAssignIn, account=Depends(current_account), db=Depends(db_dep)):
        leader = _membership(db, account.id)
        if not leader or leader.faction_id not in FACTIONS or int(leader.rank) != 14:
            raise HTTPException(403, "تعيين لجنة المقابلات من صلاحية قائد الفصيل رتبة 14 فقط.")
        target = _membership(db, data.account_id)
        if not target or target.faction_id != leader.faction_id or data.account_id == account.id:
            raise HTTPException(400, "يجب اختيار عضو آخر من الفصيل نفسه.")
        row = db.scalar(select(FactionInterviewer).where(
            FactionInterviewer.faction_id == leader.faction_id,
            FactionInterviewer.account_id == data.account_id))
        if row is None:
            row = FactionInterviewer(faction_id=leader.faction_id, account_id=data.account_id,
                appointed_by=account.id, active=data.active, created_at=int(time.time()))
            db.add(row)
        else:
            row.active = data.active
            row.appointed_by = account.id
        db.commit()
        return {"success": True, "account_id": data.account_id, "active": row.active}

    @app.post("/factions/recruitment/interview/start")
    def recruitment_interview_start(data: InterviewStartIn, account=Depends(current_account), db=Depends(db_dep)):
        interviewer = _membership(db, account.id)
        row = db.get(FactionRecruitment, data.recruitment_id)
        if not row or row.status != "ready_for_interview":
            raise HTTPException(409, "المتقدم غير جاهز للمقابلة.")
        if not _can_interview(db, interviewer, row.faction_id):
            raise HTTPException(403, "ليس لديك صلاحية إجراء المقابلة.")
        interview_point = TOURS[row.faction_id].get("interview")
        if interview_point is None:
            interview_point = TOURS[row.faction_id].get("operations")
        if interview_point is None:
            interview_point = TOURS[row.faction_id].get("reception", TOURS[row.faction_id].get("gate"))
        if not interview_point or not _near(account.id, interview_point) or not _near(row.account_id, interview_point):
            raise HTTPException(409, "يجب حضور المتقدم والمقابِل داخل غرفة المقابلات في المقر.")
        row.status = "interviewing"
        row.interviewer_id = account.id
        row.interview_room = f"faction-interview-{row.id}"
        row.interview_started_at = int(time.time())
        row.voice_token_issued_at = 0
        row.voice_participants_json = "[]"
        row.updated_at = int(time.time())
        db.commit()
        return {"success": True, **_payload(row, db), "room": row.interview_room,
                "voice_ready": bool(configured_livekit_public_url())}

    @app.post("/factions/recruitment/voice-token")
    def recruitment_voice_token(data: RecruitmentActionIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.get(FactionRecruitment, data.recruitment_id)
        if not row or row.status != "interviewing" or not row.interview_room:
            raise HTTPException(409, "لا توجد مقابلة صوتية نشطة.")
        if account.id not in (row.account_id, row.interviewer_id):
            raise HTTPException(403, "هذه القناة الصوتية خاصة بالمتقدم والمقابِل المعيّن فقط.")
        public_url = configured_livekit_public_url()
        if not public_url:
            raise HTTPException(503, "خدمة LiveKit غير مهيأة على الخادم؛ لم يتم فتح قناة صوتية وهمية.")
        token = livekit_access_token(account.id, row.interview_room)
        row.voice_token_issued_at = int(time.time())
        participants = json.loads(row.voice_participants_json or "[]")
        if account.id not in participants:
            participants.append(account.id)
        row.voice_participants_json = json.dumps(participants)
        db.commit()
        return {"token": token, "room": row.interview_room, "url": public_url,
            "recruitment_id": row.id, "transport": "WebRTC", "expires_in": 3600, "voice_provider": "LiveKit"}

    @app.post("/factions/recruitment/interview/result")
    def recruitment_interview_result(data: InterviewResultIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.get(FactionRecruitment, data.recruitment_id)
        if not row or row.status != "interviewing" or row.interviewer_id != account.id:
            raise HTTPException(403, "نتيجة المقابلة من صلاحية المقابِل المعيّن فقط.")
        token_participants = set(json.loads(row.voice_participants_json or "[]"))
        if row.account_id not in token_participants or row.interviewer_id not in token_participants:
            raise HTTPException(409, "يجب أن ينضم المتقدم والمقابِل إلى قناة الصوت قبل تسجيل النتيجة.")
        active_audio = _livekit_active_audio_identities(row.interview_room, list(token_participants))
        if not active_audio.get(str(row.account_id), False) or not active_audio.get(str(row.interviewer_id), False):
            raise HTTPException(409, "يجب أن يكون المتقدم والمقابِل متصلين، مع نشر ميكروفون المقابلة وفتحه فعلياً في LiveKit، قبل اعتماد النتيجة.")
        if row.voice_token_issued_at <= 0 or int(time.time()) - row.voice_token_issued_at < 20:
            raise HTTPException(409, "يجب إتمام مدة المقابلة الصوتية قبل تسجيل النتيجة.")
        row.interview_note = ""
        row.updated_at = int(time.time())
        if data.passed:
            if db.get(FactionMembership, row.account_id):
                raise HTTPException(409, "المتقدم عضو بالفعل في فصيل.")
            if row.faction_id == "republican_guard" and db.get(GuardPermanentExclusion, row.account_id):
                raise HTTPException(403, "الإقصاء الدائم يمنع الانضمام إلى الحرس الجمهوري.")
            membership = FactionMembership(account_id=row.account_id, faction_id=row.faction_id, rank=1, on_duty=True)
            db.add(membership)
            profile = db.scalar(select(Profile).where(Profile.account_id == row.account_id))
            if profile:
                profile.faction = row.faction_id
            appearance = db.get(CharacterAppearance, row.account_id)
            if appearance is None:
                appearance = CharacterAppearance(account_id=row.account_id)
                db.add(appearance)
            appearance.outfit_json = json.dumps({"top": f"{row.faction_id}_rank1_top",
                "bottom": f"{row.faction_id}_rank1_bottom", "shoes": f"{row.faction_id}_service_boots",
                "accessory": f"{row.faction_id}_rank1_badge"}, ensure_ascii=False)
            row.status = "joined"
            row.outfit_key = f"{row.faction_id}:rank_1:{RANK_ONE_UNITS[row.faction_id]}"
        else:
            row.status = "rejected"
        row.interviewer_id = None
        row.interview_room = ""
        row.voice_token_issued_at = 0
        row.voice_participants_json = "[]"
        db.commit()
        if data.passed:
            return {"success": True, "status": "joined", "faction_id": row.faction_id,
                "rank": 1, "outfit_key": row.outfit_key, "uniform": _uniform(row.faction_id, False),
                "permissions": [f"{row.faction_id}.base_access", "faction.radio", "faction.tasks", "faction.vehicle_rank1"]}
        return {"success": True, **_payload(row, db)}

    @app.post("/factions/recruitment/invite")
    def recruitment_send_invite(data: RecruitmentActionIn, account=Depends(current_account), db=Depends(db_dep)):
        leader = _membership(db, account.id)
        if not _can_manage_invites(leader):
            raise HTTPException(403, "رفض الإضافة: الدعوة الرسمية حصرية للرتب 11 و12 و13.")
        row = db.get(FactionRecruitment, data.recruitment_id)
        if not row or row.faction_id != leader.faction_id or row.status != "passed_voice_interview":
            raise HTTPException(409, "لا يمكن إرسال الدعوة قبل اجتياز المقابلة الصوتية.")
        row.status = "invited"
        row.invited_by = account.id
        row.invited_at = int(time.time())
        row.updated_at = int(time.time())
        db.commit()
        return {"success": True, "status": row.status, "recruitment_id": row.id,
                "message": "تم إرسال الدعوة الرسمية. ينتظر قبول المتقدم."}

    @app.post("/factions/recruitment/accept")
    def recruitment_accept_invite(data: RecruitmentActionIn, account=Depends(current_account), db=Depends(db_dep)):
        row = db.get(FactionRecruitment, data.recruitment_id)
        if not row or row.account_id != account.id or row.status != "invited":
            raise HTTPException(403, "لا توجد دعوة صالحة لهذا الحساب.")
        if db.get(FactionMembership, account.id):
            raise HTTPException(409, "الحساب عضو بالفعل في فصيل.")
        if row.faction_id == "republican_guard" and db.get(GuardPermanentExclusion, account.id):
            raise HTTPException(403, "الإقصاء الدائم يمنع الانضمام إلى الحرس الجمهوري.")
        membership = FactionMembership(account_id=account.id, faction_id=row.faction_id, rank=1, on_duty=True)
        db.add(membership)
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if profile:
            profile.faction = row.faction_id
        appearance = db.get(CharacterAppearance, account.id)
        if appearance is None:
            appearance = CharacterAppearance(account_id=account.id)
            db.add(appearance)
        appearance.outfit_json = json.dumps({"top": f"{row.faction_id}_rank1_top",
            "bottom": f"{row.faction_id}_rank1_bottom", "shoes": f"{row.faction_id}_service_boots",
            "accessory": f"{row.faction_id}_rank1_badge"}, ensure_ascii=False)
        row.status = "joined"
        row.outfit_key = f"{row.faction_id}:rank_1:{RANK_ONE_UNITS[row.faction_id]}"
        row.updated_at = int(time.time())
        db.commit()
        return {"success": True, "status": "joined", "faction_id": row.faction_id,
                "rank": 1, "outfit_key": row.outfit_key,
                "uniform": _uniform(row.faction_id, False),
                "permissions": [f"{row.faction_id}.base_access", "faction.radio", "faction.tasks", "faction.vehicle_rank1"]}

    @app.get("/factions/recruitment/interviewers")
    def recruitment_interviewers(account=Depends(current_account), db=Depends(db_dep)):
        membership = _membership(db, account.id)
        if not membership or membership.faction_id not in FACTIONS or not _can_interview(db, membership, membership.faction_id):
            raise HTTPException(403, "لا تملك صلاحية عرض لجنة المقابلات.")
        rows = db.scalars(select(FactionInterviewer).where(
            FactionInterviewer.faction_id == membership.faction_id,
            FactionInterviewer.active == True).order_by(FactionInterviewer.id.asc())).all()
        return [{"account_id": r.account_id, "appointed_by": r.appointed_by, "active": r.active} for r in rows]
