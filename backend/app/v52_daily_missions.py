"""V52 server-verified daily missions, reusing completed civilian job runs."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
from sqlalchemy import Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column
from fastapi import Depends, HTTPException


def register_v52_daily_missions(app, Base, engine, current_account, db_dep, write_db_dep, Profile, WalletTransaction, JobRun, civilian_job_catalog):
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
    # Count only real civilian jobs from the server catalog. Racing has its own
    # event lifecycle and must never satisfy a generic daily work mission.
    civilian_job_ids = tuple(key for key in civilian_job_catalog if key not in ("fisher", "street_racer"))
    game_timezone = ZoneInfo("Africa/Algiers")

    @app.get("/v52/daily-missions")
    def v52_daily_missions(account=Depends(current_account), db=Depends(db_dep)):
        now = datetime.now(game_timezone)
        day_start = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        date_key = now.strftime("%Y-%m-%d")
        completed = len(db.scalars(select(JobRun.id).where(
            JobRun.account_id == account.id,
            JobRun.status == "completed",
            JobRun.job_id.in_(civilian_job_ids),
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
    def v52_claim_daily_mission(mission_key: str, account=Depends(current_account), db=Depends(write_db_dep)):
        if mission_key != "two_civilian_jobs":
            raise HTTPException(404, "Daily mission not found")
        now = datetime.now(game_timezone)
        day_start = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        date_key = now.strftime("%Y-%m-%d")
        completed_ids = db.scalars(select(JobRun.id).where(
            JobRun.account_id == account.id,
            JobRun.status == "completed",
            JobRun.job_id.in_(civilian_job_ids),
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
        profile.xp += 30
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
                "reward": {"cash": 250, "xp": 30}, "cash": profile.cash, "xp": profile.xp}
