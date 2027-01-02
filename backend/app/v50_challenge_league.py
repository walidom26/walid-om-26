"""V50 City Challenge League registration and atomic City Sprint entry fees.

This module reserves seats and collects/refunds the City Sprint entry fee in
the same transaction. It does not award prizes or accept client-submitted race
times; those require server-validated checkpoint telemetry.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from sqlalchemy import Boolean, Integer, String, UniqueConstraint, select, update, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from fastapi import Depends, HTTPException
from app.v57_economy_and_race_prizes import RACE_PRIZES
from app.v56_weekly_race_schedule import GAME_TIMEZONE, RACE_WEEKDAYS, RACE_HOUR, REGISTRATION_MINUTES, ENTRY_FEE_CASH


class LeagueBase(DeclarativeBase):
    pass


class ChallengeEvent(LeagueBase):
    __tablename__ = "v50_challenge_events"
    event_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name_ar: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(24), index=True)
    description_ar: Mapped[str] = mapped_column(String(300))
    capacity: Mapped[int] = mapped_column(Integer, default=32)
    registered_count: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    updated_at: Mapped[int] = mapped_column(Integer, default=0)


class ChallengeServerState(LeagueBase):
    __tablename__ = "v50_challenge_server_state"
    server_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    event_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    registered_count: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[int] = mapped_column(Integer, default=0)


class ChallengeRegistration(LeagueBase):
    __tablename__ = "v50_challenge_registrations"
    __table_args__ = (UniqueConstraint("account_id", "event_id", name="uq_v50_challenge_account_event"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    event_id: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(16), default="registered", index=True)
    joined_at: Mapped[int] = mapped_column(Integer, default=0)
    cancelled_at: Mapped[int] = mapped_column(Integer, default=0)


class RaceEntryFee(LeagueBase):
    __tablename__ = "v56_race_entry_fees"
    registration_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    amount: Mapped[int] = mapped_column(Integer, default=ENTRY_FEE_CASH)
    status: Mapped[str] = mapped_column(String(12), default="paid", index=True)
    updated_at: Mapped[int] = mapped_column(Integer, default=0)


SEED_EVENTS = (
    ("city_sprint", "سباق شوارع المدينة", "race", "سباق نقاط تفتيش على طرق مغلقة ومركبات ضمن فئات متوازنة."),
    ("desert_drift", "تحدي الدريفت الصحراوي", "drift", "قياس التحكم والانجراف داخل حلبة مخصصة بعيداً عن حركة المرور."),
    ("precision_park", "تحدي القيادة الدقيقة", "precision", "مواقف دقيقة ومسارات Slalom وتفادي عوائق."),
    ("rooftop_parkour", "مسار الباركور الحضري", "parkour", "مسار جري وقفز بنقاط تحقق ومناطق آمنة مخصصة."),
    ("team_relay", "سباق التتابع الجماعي", "team", "تحدي فرق بمراحل متعاقبة وتبديل الأدوار."),
    ("stunt_arena", "ساحة الاستعراض", "stunt", "قفزات ومناورات محسوبة في ساحة مغلقة ومجهزة."),
)


def _event_payload(row: ChallengeEvent, registered_count: int | None = None, active: bool | None = None) -> dict:
    count = int(row.registered_count if registered_count is None else registered_count)
    is_active = bool(row.active if active is None else active)
    payload = {
        "id": row.event_id, "name": row.name_ar, "category": row.category,
        "description": row.description_ar, "capacity": row.capacity,
        "registered": count, "seats_left": max(0, row.capacity - count),
        "active": is_active,
    }
    if row.event_id == "city_sprint":
        payload["max_participants"] = 100
        payload["prizes"] = [
            {"rank": rank, "cash": prize["cash"], "gold": prize["gold"]}
            for rank, prize in sorted(RACE_PRIZES.items())
        ]
    return payload


def register_v50(app, engine, SessionLocal, current_account, admin_account, Profile=None, WalletTransaction=None):
    LeagueBase.metadata.create_all(engine)

    def ensure_server_state(db, server_id: str, event_id: str):
        event = db.get(ChallengeEvent, event_id)
        initial_active = int(bool(event.active)) if event is not None else 1
        db.execute(text("""INSERT INTO v50_challenge_server_state
            (server_id,event_id,registered_count,active,updated_at)
            VALUES(:server,:event,0,:active,:now)
            ON CONFLICT(server_id,event_id) DO NOTHING"""),
            {"server": server_id, "event": event_id, "active": initial_active, "now": int(time.time())})
        state = db.get(ChallengeServerState, (server_id, event_id))
        if state is None:
            raise HTTPException(503, "Challenge server state is unavailable")
        return state

    with SessionLocal() as db:
        for event_id, name, category, description in SEED_EVENTS:
            event = db.get(ChallengeEvent, event_id)
            if event is None:
                db.add(ChallengeEvent(event_id=event_id, name_ar=name, category=category,
                                      description_ar=description,
                                      capacity=100 if event_id == "city_sprint" else 32,
                                      registered_count=0, active=True, updated_at=int(time.time())))
            elif event_id == "city_sprint" and event.capacity != 100:
                # Migrate existing installations from the former 32-seat cap.
                event.capacity = 100
                event.updated_at = int(time.time())
        db.commit()

    @app.get("/v50/challenges")
    def v50_challenge_catalog(account=Depends(current_account)):
        with SessionLocal() as db:
            rows = db.scalars(select(ChallengeEvent).order_by(ChallengeEvent.category, ChallengeEvent.event_id)).all()
            payloads = []
            for row in rows:
                state = ensure_server_state(db, account.server_id, row.event_id)
                payloads.append(_event_payload(row, state.registered_count, state.active))
            db.commit()
            return {"events": payloads,
                    "scope": "registration_board",
                    "notice": "التسجيل فقط؛ النتائج والجوائز لا تُحتسب قبل ربط نقاط التحقق والتحقق الخادمي."}

    def city_sprint_registration_open(now_unix: int | None = None) -> bool:
        now = datetime.fromtimestamp(int(time.time()) if now_unix is None else int(now_unix), timezone.utc).astimezone(GAME_TIMEZONE)
        if now.weekday() not in RACE_WEEKDAYS or now.hour != RACE_HOUR - 1:
            return False
        return now.minute >= 60 - REGISTRATION_MINUTES

    @app.post("/v50/challenges/{event_id}/join")
    def v50_challenge_join(event_id: str, account=Depends(current_account)):
        with SessionLocal() as db:
            event = db.get(ChallengeEvent, event_id)
            if not event:
                raise HTTPException(404, "الفعالية غير موجودة")
            state = ensure_server_state(db, account.server_id, event_id)
            if not state.active:
                raise HTTPException(409, "التسجيل مغلق لهذه الفعالية")
            if event_id == "city_sprint" and not city_sprint_registration_open():
                raise HTTPException(409, "يفتح تسجيل سباق المدينة قبل الانطلاق بـ15 دقيقة يومي الثلاثاء والجمعة")
            existing = db.scalar(select(ChallengeRegistration).where(
                ChallengeRegistration.account_id == account.id,
                ChallengeRegistration.event_id == event_id))
            if existing and existing.status == "registered":
                raise HTTPException(409, "أنت مسجل بالفعل")
            reserved = db.execute(update(ChallengeServerState).where(
                ChallengeServerState.server_id == account.server_id,
                ChallengeServerState.event_id == event_id,
                ChallengeServerState.active.is_(True),
                ChallengeServerState.registered_count < event.capacity
            ).values(registered_count=ChallengeServerState.registered_count + 1,
                     updated_at=int(time.time())))
            if reserved.rowcount != 1:
                db.rollback()
                raise HTTPException(409, "اكتمل عدد المشاركين أو أُغلق التسجيل")
            if event_id == "city_sprint":
                if Profile is None or WalletTransaction is None:
                    db.rollback()
                    raise HTTPException(503, "نظام رسوم السباق غير مهيأ")
                debited = db.execute(update(Profile).where(
                    Profile.account_id == account.id,
                    Profile.cash >= ENTRY_FEE_CASH
                ).values(cash=Profile.cash - ENTRY_FEE_CASH))
                if debited.rowcount != 1:
                    db.rollback()
                    raise HTTPException(409, "تحتاج إلى 30,000$ للتسجيل في سباق المدينة")
                db.add(WalletTransaction(
                    account_id=account.id, amount=-ENTRY_FEE_CASH,
                    kind="race_entry", reason="رسوم دخول سباق المدينة",
                ))
            now = int(time.time())
            if existing:
                existing.status = "registered"
                existing.joined_at = now
                existing.cancelled_at = 0
                registration = existing
            else:
                registration = ChallengeRegistration(account_id=account.id, event_id=event_id,
                                                       status="registered", joined_at=now)
                db.add(registration)
            db.flush()
            if event_id == "city_sprint":
                fee_record = db.get(RaceEntryFee, registration.id)
                if fee_record is None:
                    db.add(RaceEntryFee(
                        registration_id=registration.id, account_id=account.id,
                        amount=ENTRY_FEE_CASH, status="paid", updated_at=now,
                    ))
                else:
                    fee_record.amount = ENTRY_FEE_CASH
                    fee_record.status = "paid"
                    fee_record.updated_at = now
            try:
                db.commit()
            except Exception as exc:
                db.rollback()
                from sqlalchemy.exc import IntegrityError
                if isinstance(exc, IntegrityError):
                    raise HTTPException(409, "تم تسجيلك بالفعل في هذه الفعالية")
                raise
            return {"success": True, "registration_id": registration.id, "event_id": event_id,
                    "status": "registered", "entry_fee": ENTRY_FEE_CASH if event_id == "city_sprint" else 0}

    @app.post("/v50/challenges/{event_id}/leave")
    def v50_challenge_leave(event_id: str, account=Depends(current_account)):
        with SessionLocal() as db:
            registration = db.scalar(select(ChallengeRegistration).where(
                ChallengeRegistration.account_id == account.id,
                ChallengeRegistration.event_id == event_id))
            if not registration or registration.status != "registered":
                raise HTTPException(409, "لا يوجد تسجيل نشط لهذه الفعالية")
            if event_id == "city_sprint":
                local_now = datetime.fromtimestamp(int(time.time()), timezone.utc).astimezone(GAME_TIMEZONE)
                joined_local = datetime.fromtimestamp(int(registration.joined_at), timezone.utc).astimezone(GAME_TIMEZONE)
                race_start = joined_local.replace(hour=RACE_HOUR, minute=0, second=0, microsecond=0)
                if local_now >= race_start:
                    raise HTTPException(409, "لا يمكن إلغاء التسجيل بعد انطلاق موعد السباق")
            changed = db.execute(update(ChallengeRegistration).where(
                ChallengeRegistration.id == registration.id,
                ChallengeRegistration.status == "registered"
            ).values(status="cancelled", cancelled_at=int(time.time())))
            if changed.rowcount != 1:
                db.rollback()
                raise HTTPException(409, "تعذر إلغاء التسجيل؛ حاول مجدداً")
            state = ensure_server_state(db, account.server_id, event_id)
            db.execute(update(ChallengeServerState).where(
                ChallengeServerState.server_id == account.server_id,
                ChallengeServerState.event_id == event_id,
                ChallengeServerState.registered_count > 0
            ).values(registered_count=ChallengeServerState.registered_count - 1,
                     updated_at=int(time.time())))
            refund_amount = 0
            if event_id == "city_sprint":
                fee_record = db.get(RaceEntryFee, registration.id)
                if fee_record is not None and fee_record.status == "paid":
                    if Profile is None or WalletTransaction is None:
                        db.rollback()
                        raise HTTPException(503, "نظام استرداد رسوم السباق غير مهيأ")
                    refunded = db.execute(update(Profile).where(
                        Profile.account_id == account.id
                    ).values(cash=Profile.cash + ENTRY_FEE_CASH))
                    if refunded.rowcount != 1:
                        db.rollback()
                        raise HTTPException(409, "تعذر استرداد رسوم السباق؛ لم يتم إلغاء التسجيل")
                    db.add(WalletTransaction(
                        account_id=account.id, amount=ENTRY_FEE_CASH,
                        kind="race_refund", reason="استرداد رسوم إلغاء تسجيل سباق المدينة",
                    ))
                    fee_record.status = "refunded"
                    fee_record.updated_at = int(time.time())
                    refund_amount = ENTRY_FEE_CASH
            db.commit()
            return {"success": True, "event_id": event_id, "status": "cancelled",
                    "refund": refund_amount}

    @app.get("/v50/challenges/me")
    def v50_my_challenges(account=Depends(current_account)):
        with SessionLocal() as db:
            rows = db.scalars(select(ChallengeRegistration).where(
                ChallengeRegistration.account_id == account.id
            ).order_by(ChallengeRegistration.joined_at.desc()).limit(50)).all()
            return {"registrations": [
                {"id": row.id, "event_id": row.event_id, "status": row.status,
                 "joined_at": row.joined_at, "cancelled_at": row.cancelled_at}
                for row in rows
            ]}

    @app.patch("/v50/admin/challenges/{event_id}/active")
    def v50_admin_set_challenge_active(event_id: str, active: bool, actor=Depends(admin_account)):
        with SessionLocal() as db:
            event = db.get(ChallengeEvent, event_id)
            if not event:
                raise HTTPException(404, "الفعالية غير موجودة")
            state = ensure_server_state(db, actor.server_id, event_id)
            state.active = active
            state.updated_at = int(time.time())
            db.commit()
            return {"success": True, "event": _event_payload(event, state.registered_count, state.active)}
