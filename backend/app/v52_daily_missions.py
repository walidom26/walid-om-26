"""V52 server-verified daily missions, reusing completed civilian job runs."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column
from fastapi import Depends, HTTPException


def register_v52_daily_missions(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun, award_xp=None, record_activity=None):
    class DailyMissionClaim(Base):
        __tablename__ = "v52_daily_mission_claims"
        __table_args__ = (UniqueConstraint("account_id", "mission_date", "mission_key", name="uq_v52_daily_mission_claim"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        account_id: Mapped[int] = mapped_column(Integer, index=True)
        mission_date: Mapped[str] = mapped_column(String(10), index=True)
        mission_key: Mapped[str] = mapped_column(String(48))
        progress: Mapped[int] = mapped_column(Integer, default=0)
        reward_cash: Mapped[int] = mapped_column(Integer, default=0)
        reward_xp: Mapped[int] = mapped_column(Integer, default=0)
        claimed_at: Mapped[int] = mapped_column(Integer)

    Base.metadata.create_all(engine, tables=[DailyMissionClaim.__table__])

    @app.get("/v52/daily-missions")
    def v52_daily_missions(account=Depends(current_account), db=Depends(db_dep)):
        now = datetime.now(ZoneInfo("Africa/Algiers"))
        day_start = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        date_key = now.strftime("%Y-%m-%d")
        completed = len(db.scalars(select(JobRun.id).where(
            JobRun.account_id == account.id,
            JobRun.status == "completed",
            JobRun.completed_at >= day_start
        )).all())
        claimed = db.scalar(select(DailyMissionClaim).where(
            DailyMissionClaim.account_id == account.id,
            DailyMissionClaim.mission_date == date_key,
            DailyMissionClaim.mission_key == "two_civilian_jobs"
        )) is not None
        return {
            "version": "V52",
            "date_local": date_key,
            "timezone": "Africa/Algiers",
            "date_utc": date_key,  # Backward-compatible key; value follows the city reset clock.
            "missions": [{
                "id": "two_civilian_jobs",
                "title_ar": "إنجاز مهمتين مدنيتين",
                "description_ar": "أكمل وظيفتين مدنيتين مسجلتين في الخادم اليوم.",
                "progress": min(completed, 2),
                "target": 2,
                "reward": {"cash": 250, "xp": 30},
                "completed": completed >= 2,
                "claimed": claimed
            }],
            "verification": "يُحتسب الإنجاز من سجلات JobRun المكتملة على الخادم فقط."
        }

    @app.post("/v52/daily-missions/{mission_key}/claim")
    def v52_claim_daily_mission(mission_key: str, account=Depends(current_account), db=Depends(db_dep)):
        if mission_key != "two_civilian_jobs":
            raise HTTPException(404, "Daily mission not found")
        now = datetime.now(ZoneInfo("Africa/Algiers"))
        day_start = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        date_key = now.strftime("%Y-%m-%d")
        completed_ids = db.scalars(select(JobRun.id).where(
            JobRun.account_id == account.id,
            JobRun.status == "completed",
            JobRun.completed_at >= day_start
        )).all()
        progress = min(len(completed_ids), 2)
        if progress < 2:
            raise HTTPException(409, "Daily mission requirements not met")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if not profile:
            raise HTTPException(404, "Profile missing")
        db.add(DailyMissionClaim(
            account_id=account.id, mission_date=date_key, mission_key=mission_key,
            progress=progress, reward_cash=250, reward_xp=30, claimed_at=int(now.timestamp())
        ))
        profile.cash += 250
        now_ts = int(now.timestamp())
        level_ups = award_xp(db, profile, 30, f"v52_daily:{date_key}") if award_xp else []
        if award_xp is None:
            profile.xp += 30
        if record_activity is not None:
            record_activity(db, account.id, "daily_claims", 1, f"v52_daily:{date_key}", now_ts)
        db.add(WalletTransaction(
            account_id=account.id, amount=250, kind="daily_mission",
            reason="V52: two_civilian_jobs"
        ))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Daily mission reward already claimed")
        return {"success": True, "mission_id": mission_key, "progress": progress,
                "reward": {"cash": 250, "xp": 30}, "cash": profile.cash, "xp": profile.xp,
                "level": profile.level, "level_ups": level_ups}
