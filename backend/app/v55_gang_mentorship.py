"""V55 gang mentorship: server-verified onboarding, progress and dual rewards."""
from __future__ import annotations

import time
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Index, Integer, String, UniqueConstraint, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column


class V55AssignIn(BaseModel):
    mentor_account_id: int = Field(gt=0)
    mentee_account_id: int = Field(gt=0)


def register_v55_mentorship(app, Base, engine, current_account, db_dep, Profile, WalletTransaction, JobRun, civilian_job_catalog):
    class Mentorship(Base):
        __tablename__ = "v55_gang_mentorships"
        __table_args__ = (Index("uq_v55_active_mentee", "mentee_account_id", unique=True, sqlite_where=text("status = 'active'"), postgresql_where=text("status = 'active'")),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        gang_id: Mapped[int] = mapped_column(Integer, index=True)
        mentor_account_id: Mapped[int] = mapped_column(Integer, index=True)
        mentee_account_id: Mapped[int] = mapped_column(Integer, index=True)
        assigned_at: Mapped[int] = mapped_column(Integer)
        status: Mapped[str] = mapped_column(String(16), default="active")

    class MentorshipClaim(Base):
        __tablename__ = "v55_mentorship_claims"
        __table_args__ = (UniqueConstraint("mentorship_id", "milestone", "account_id", name="uq_v55_mentorship_claim"),)
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        mentorship_id: Mapped[int] = mapped_column(Integer, index=True)
        milestone: Mapped[int] = mapped_column(Integer)
        account_id: Mapped[int] = mapped_column(Integer, index=True)
        cash: Mapped[int] = mapped_column(Integer)
        xp: Mapped[int] = mapped_column(Integer)
        claimed_at: Mapped[int] = mapped_column(Integer)

    Base.metadata.create_all(engine, tables=[Mentorship.__table__, MentorshipClaim.__table__])

    milestones = {1: {"mentee": (100, 15), "mentor": (75, 10)},
                  3: {"mentee": (200, 30), "mentor": (150, 20)},
                  5: {"mentee": (350, 50), "mentor": (250, 35)}}

    def one(db, sql, **params):
        return db.execute(text(sql), params).mappings().first()

    def gang_member(db, account_id, server_id):
        return one(db, """SELECT m.gang_id,m.rank FROM v24_gang_members m
            JOIN accounts member_account ON member_account.id=m.account_id
            JOIN v24_gangs g ON g.id=m.gang_id
            JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id
            WHERE m.account_id=:account AND m.active=1
              AND member_account.server_id=:server AND gang_owner.server_id=:server""",
            account=account_id, server=server_id)

    civilian_job_ids = tuple(key for key in civilian_job_catalog if key != "fisher")

    def progress(db, mentorship):
        if not civilian_job_ids:
            return 0
        return min(5, len(db.scalars(
            select(JobRun.id).where(
                JobRun.account_id == mentorship.mentee_account_id,
                JobRun.status == "completed",
                JobRun.job_id.in_(civilian_job_ids),
                JobRun.completed_at > mentorship.assigned_at
            ).limit(5)
        ).all()))

    def payload(db, row, actor_id):
        done = progress(db, row)
        claims = db.scalars(select(MentorshipClaim).where(
            MentorshipClaim.mentorship_id == row.id,
            MentorshipClaim.account_id == actor_id
        )).all()
        claimed = {c.milestone for c in claims}
        return {
            "id": row.id, "gang_id": row.gang_id,
            "mentor_account_id": row.mentor_account_id,
            "mentee_account_id": row.mentee_account_id,
            "status": row.status, "progress": done, "target": 5,
            "milestones": [{"jobs": m, "unlocked": done >= m, "claimed": m in claimed,
                            "reward": {"cash": milestones[m]["mentee" if actor_id == row.mentee_account_id else "mentor"][0],
                                       "xp": milestones[m]["mentee" if actor_id == row.mentee_account_id else "mentor"][1]}}
                           for m in milestones]
        }

    @app.get("/v55/mentorship")
    def v55_my_mentorship(account=Depends(current_account), db=Depends(db_dep)):
        local_accounts = db.execute(text("SELECT id FROM accounts WHERE server_id=:server"),
                                    {"server": account.server_id}).scalars().all()
        local_gangs = db.execute(text("""SELECT g.id FROM v24_gangs g
            JOIN accounts owner ON owner.id=g.owner_account_id
            WHERE owner.server_id=:server"""), {"server": account.server_id}).scalars().all()
        rows = db.scalars(select(Mentorship).where(
            ((Mentorship.mentor_account_id == account.id) | (Mentorship.mentee_account_id == account.id)),
            Mentorship.mentor_account_id.in_(local_accounts),
            Mentorship.mentee_account_id.in_(local_accounts),
            Mentorship.gang_id.in_(local_gangs)
        ).order_by(Mentorship.id.desc()).limit(30)).all()
        return {"version": "V55", "mentorships": [payload(db, row, account.id) for row in rows]}

    @app.post("/v55/mentorship")
    def v55_assign_mentorship(data: V55AssignIn, account=Depends(current_account), db=Depends(db_dep)):
        if data.mentor_account_id == data.mentee_account_id:
            raise HTTPException(400, "Mentor and trainee must be different accounts")
        leader = gang_member(db, account.id, account.server_id)
        mentor = gang_member(db, data.mentor_account_id, account.server_id)
        mentee = gang_member(db, data.mentee_account_id, account.server_id)
        if not leader or leader["rank"] not in ("leader", "deputy"):
            raise HTTPException(403, "Gang leader or deputy required")
        if not mentor or not mentee or mentor["gang_id"] != leader["gang_id"] or mentee["gang_id"] != leader["gang_id"]:
            raise HTTPException(400, "Mentor and new member must belong to your gang")
        if mentor["rank"] not in ("leader", "deputy", "officer") or mentee["rank"] != "member":
            raise HTTPException(400, "Mentor must be deputy/officer and trainee must be a member")
        if not one(db, "SELECT id FROM accounts WHERE id=:a AND server_id=:server",
                   a=data.mentor_account_id, server=account.server_id) or not one(
                   db, "SELECT id FROM accounts WHERE id=:a AND server_id=:server",
                   a=data.mentee_account_id, server=account.server_id):
            raise HTTPException(404, "Gang member not found on this server")
        if db.scalar(select(Mentorship.id).where(Mentorship.mentee_account_id == data.mentee_account_id, Mentorship.status == "active")):
            raise HTTPException(409, "New member already has an active mentor")
        if db.scalar(select(Mentorship.id).where(Mentorship.mentor_account_id == data.mentor_account_id, Mentorship.status == "active").limit(3).offset(2)):
            raise HTTPException(409, "Mentor has reached the three-trainee limit")
        row = Mentorship(gang_id=leader["gang_id"], mentor_account_id=data.mentor_account_id,
                         mentee_account_id=data.mentee_account_id, assigned_at=int(time.time()), status="active")
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "New member already has an active mentor")
        return {"success": True, "mentorship": payload(db, row, account.id)}

    @app.post("/v55/mentorship/{mentorship_id}/claim/{milestone}")
    def v55_claim_mentorship(mentorship_id: int, milestone: int, account=Depends(current_account), db=Depends(db_dep)):
        if milestone not in milestones:
            raise HTTPException(404, "Mentorship milestone not found")
        row = db.get(Mentorship, mentorship_id)
        if not row or account.id not in (row.mentor_account_id, row.mentee_account_id):
            raise HTTPException(404, "Mentorship not found")
        partner_id = row.mentor_account_id if account.id == row.mentee_account_id else row.mentee_account_id
        if not one(db, "SELECT id FROM accounts WHERE id=:a AND server_id=:server",
                   a=partner_id, server=account.server_id) or not one(
                   db, """SELECT g.id FROM v24_gangs g JOIN accounts owner ON owner.id=g.owner_account_id
                       WHERE g.id=:gang AND owner.server_id=:server""",
                   gang=row.gang_id, server=account.server_id):
            raise HTTPException(404, "Mentorship not found on this server")
        if progress(db, row) < milestone:
            raise HTTPException(409, "Complete more server-recorded civilian jobs first")
        role = "mentee" if account.id == row.mentee_account_id else "mentor"
        cash, xp = milestones[milestone][role]
        if db.scalar(select(MentorshipClaim.id).where(
            MentorshipClaim.mentorship_id == row.id,
            MentorshipClaim.milestone == milestone,
            MentorshipClaim.account_id == account.id
        )):
            raise HTTPException(409, "Milestone reward already claimed")
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        if not profile:
            raise HTTPException(404, "Player profile missing")
        db.add(MentorshipClaim(mentorship_id=row.id, milestone=milestone, account_id=account.id,
                               cash=cash, xp=xp, claimed_at=int(time.time())))
        profile.cash += cash
        profile.xp += xp
        db.add(WalletTransaction(account_id=account.id, amount=cash, kind="gang_mentor",
                                 reason=f"V55 mentorship {row.id} milestone {milestone} ({role})"))
        if milestone == 5:
            row.status = "completed"
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Milestone reward already claimed")
        return {"success": True, "mentorship_id": row.id, "milestone": milestone,
                "role": role, "reward": {"cash": cash, "xp": xp},
                "cash": profile.cash, "xp": profile.xp}
