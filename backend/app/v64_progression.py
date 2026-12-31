"""V64 persistent player progression, offence history and server-granted achievements."""
from __future__ import annotations

import time
from datetime import datetime, timezone

from fastapi import Depends, HTTPException
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column


ACHIEVEMENTS = {
    "first_steps": {"title": "بداية الرحلة", "stat": "contracts_completed", "target": 1, "cash": 250, "xp": 50},
    "courier_veteran": {"title": "ساعي المدينة", "stat": "contracts_completed", "target": 10, "cash": 2500, "xp": 300},
    "good_citizen": {"title": "مواطن صالح", "stat": "reputation", "target": 100, "cash": 1000, "xp": 150},
    "clean_driver": {"title": "سائق محترف", "stat": "distance_km", "target": 100, "cash": 1500, "xp": 200},
    "road_legend": {"title": "أسطورة الطرق", "stat": "distance_km", "target": 1000, "cash": 10000, "xp": 1000},
}


def register_v64(app, context):
    Base = context["Base"]
    engine = context["engine"]
    Account = context["Account"]
    Profile = context["Profile"]
    WalletTransaction = context["WalletTransaction"]
    current_account = context["current_account"]
    db_dep = context["db_dep"]
    award_xp = context.get("award_xp")

    class PlayerProgress(Base):
        __tablename__ = "v64_player_progress"
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
        reputation: Mapped[int] = mapped_column(Integer, default=0)
        contracts_completed: Mapped[int] = mapped_column(Integer, default=0)
        distance_km: Mapped[int] = mapped_column(Integer, default=0)
        distance_meters: Mapped[int] = mapped_column(Integer, default=0)
        vehicles_owned: Mapped[int] = mapped_column(Integer, default=0)
        playtime_minutes: Mapped[int] = mapped_column(Integer, default=0)
        selected_title: Mapped[str] = mapped_column(String(64), default="")
        updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    class PlayerOffence(Base):
        __tablename__ = "v64_player_offences"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        actor_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        code: Mapped[str] = mapped_column(String(40))
        description: Mapped[str] = mapped_column(String(240))
        severity: Mapped[int] = mapped_column(Integer)
        created_at: Mapped[int] = mapped_column(Integer, default=0)

    class PlayerAchievement(Base):
        __tablename__ = "v64_player_achievements"
        __table_args__ = (UniqueConstraint("account_id", "achievement_id", name="uq_v64_player_achievement"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id"), index=True)
        achievement_id: Mapped[str] = mapped_column(String(40))
        unlocked_at: Mapped[int] = mapped_column(Integer, default=0)
        reward_cash: Mapped[int] = mapped_column(Integer, default=0)
        reward_xp: Mapped[int] = mapped_column(Integer, default=0)

    Base.metadata.create_all(engine, tables=[PlayerProgress.__table__, PlayerOffence.__table__, PlayerAchievement.__table__])

    def ensure_progress(db, account_id: int):
        row = db.scalar(select(PlayerProgress).where(PlayerProgress.account_id == account_id).with_for_update())
        if row is None:
            row = PlayerProgress(account_id=account_id)
            db.add(row)
            db.flush()
        return row

    def evaluate_achievements(db, progress, profile):
        newly_unlocked = []
        values = {
            "contracts_completed": progress.contracts_completed,
            "distance_km": progress.distance_km,
            "reputation": progress.reputation,
        }
        for achievement_id, spec in ACHIEVEMENTS.items():
            if values.get(spec["stat"], 0) < spec["target"]:
                continue
            existing = db.scalar(select(PlayerAchievement).where(
                PlayerAchievement.account_id == progress.account_id,
                PlayerAchievement.achievement_id == achievement_id,
            ))
            if existing:
                continue
            db.add(PlayerAchievement(
                account_id=progress.account_id,
                achievement_id=achievement_id,
                unlocked_at=int(time.time()),
                reward_cash=spec["cash"],
                reward_xp=spec["xp"],
            ))
            profile.cash += spec["cash"]
            level_ups = []
            if award_xp is not None:
                level_ups = award_xp(db, profile, spec["xp"], f"achievement:{achievement_id}")
            else:
                profile.xp += spec["xp"]
            db.add(WalletTransaction(
                account_id=progress.account_id,
                amount=spec["cash"],
                kind="achievement",
                reason=achievement_id,
            ))
            newly_unlocked.append({"id": achievement_id, "title": spec["title"],
                                   "cash": spec["cash"], "xp": spec["xp"],
                                   "level_ups": level_ups})
        return newly_unlocked

    def record_contract_completion(db, account_id: int, run_id: int):
        progress = ensure_progress(db, account_id)
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id).with_for_update())
        if not profile:
            raise HTTPException(404, "Profile missing")
        progress.contracts_completed += 1
        progress.reputation = min(1000, progress.reputation + 1)
        progress.updated_at = datetime.now(timezone.utc)
        unlocked = evaluate_achievements(db, progress, profile)
        return {"contracts_completed": progress.contracts_completed,
                "reputation": progress.reputation, "new_achievements": unlocked}

    def record_vehicle_distance(db, account_id: int, distance_meters: float):
        if distance_meters <= 0:
            return None
        progress = ensure_progress(db, account_id)
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id).with_for_update())
        if not profile:
            return None
        old_km = progress.distance_km
        progress.distance_meters += max(0, int(distance_meters))
        progress.distance_km = progress.distance_meters // 1000
        progress.updated_at = datetime.now(timezone.utc)
        unlocked = evaluate_achievements(db, progress, profile) if progress.distance_km > old_km else []
        return {"distance_km": progress.distance_km, "new_achievements": unlocked}

    def record_offence(db, account_id: int, actor_account_id: int, code: str, description: str, severity: int):
        progress = ensure_progress(db, account_id)
        safe_severity = max(1, min(5, int(severity)))
        progress.reputation = max(-1000, progress.reputation - safe_severity * 2)
        progress.updated_at = datetime.now(timezone.utc)
        db.add(PlayerOffence(account_id=account_id, actor_account_id=actor_account_id,
                             code=code[:40], description=description[:240],
                             severity=safe_severity, created_at=int(time.time())))
        return progress.reputation

    def snapshot(db, account_id: int):
        progress = ensure_progress(db, account_id)
        rows = db.scalars(select(PlayerAchievement).where(
            PlayerAchievement.account_id == account_id
        ).order_by(PlayerAchievement.unlocked_at.asc())).all()
        offences = db.scalars(select(PlayerOffence).where(
            PlayerOffence.account_id == account_id
        ).order_by(PlayerOffence.created_at.desc()).limit(50)).all()
        return {
            "reputation": progress.reputation,
            "statistics": {
                "contracts_completed": progress.contracts_completed,
                "distance_km": progress.distance_km,
                "vehicles_owned": progress.vehicles_owned,
                "playtime_minutes": progress.playtime_minutes,
            },
            "selected_title": progress.selected_title,
            "achievements": [
                {"id": row.achievement_id, "unlocked_at": row.unlocked_at,
                 "reward_cash": row.reward_cash, "reward_xp": row.reward_xp}
                for row in rows
            ],
            "offences": [
                {"id": row.id, "actor_account_id": row.actor_account_id,
                 "code": row.code, "description": row.description,
                 "severity": row.severity, "timestamp": row.created_at}
                for row in offences
            ],
        }

    @app.get("/me/progression")
    def get_my_progression(account=Depends(current_account), db=Depends(db_dep)):
        result = snapshot(db, account.id)
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        result["wanted"] = profile.wanted if profile else 0
        result["custody_until"] = profile.jail_until if profile else 0
        result["profile"] = ({
            "display_name": profile.display_name, "level": profile.level,
            "xp": profile.xp, "cash": profile.cash, "bank": profile.bank,
            "faction": profile.faction, "job": profile.job,
        } if profile else {})
        db.commit()
        return result

    @app.patch("/me/progression/title")
    def set_my_title(data: dict, account=Depends(current_account), db=Depends(db_dep)):
        title_id = str(data.get("achievement_id", "")).strip()
        if title_id not in ACHIEVEMENTS:
            raise HTTPException(400, "Unknown achievement title")
        unlocked = db.scalar(select(PlayerAchievement).where(
            PlayerAchievement.account_id == account.id,
            PlayerAchievement.achievement_id == title_id,
        ))
        if not unlocked:
            raise HTTPException(403, "Achievement title is not unlocked")
        progress = ensure_progress(db, account.id)
        progress.selected_title = title_id
        db.commit()
        return {"success": True, "selected_title": title_id}

    return {"record_contract_completion": record_contract_completion,
            "record_vehicle_distance": record_vehicle_distance,
            "record_offence": record_offence, "snapshot": snapshot}
