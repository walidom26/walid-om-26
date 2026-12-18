"""V57 dual-currency wallet and explicitly admin-verified weekly race prizes.

Cash remains the standard dollar balance. Gold is a separate premium balance.
Race payouts are never triggered by client checkpoints: an administrator must
confirm the ordered winners after reviewing the race.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


GAME_TZ = timezone(timedelta(hours=1))
RACE_PRIZES = {
    1: {"cash": 800_000, "gold": 30},
    2: {"cash": 500_000, "gold": 20},
    3: {"cash": 300_000, "gold": 10},
    **{rank: {"cash": 100_000, "gold": 0} for rank in range(4, 11)},
}


class EconomyBase(DeclarativeBase):
    pass


class GoldWallet(EconomyBase):
    __tablename__ = "v57_gold_wallets"
    account_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gold: Mapped[int] = mapped_column(Integer, default=0)


class EconomyLedger(EconomyBase):
    __tablename__ = "v57_economy_ledger"
    __table_args__ = (UniqueConstraint("reference", name="uq_v57_economy_reference"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    currency: Mapped[str] = mapped_column(String(8))
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(120))
    reference: Mapped[str] = mapped_column(String(120), unique=True)
    created_at: Mapped[int] = mapped_column(Integer)


class RaceAwardInput(BaseModel):
    run_ids_in_finish_order: List[int] = Field(min_length=1, max_length=10)


def register_v57_economy(app: FastAPI, engine, SessionLocal, current_account,
                         admin_account, Profile, WalletTransaction, FactionMembership) -> None:
    EconomyBase.metadata.create_all(engine)

    @app.get("/v57/wallet")
    def v57_wallet(account=Depends(current_account)):
        with SessionLocal() as db:
            wallet = db.get(GoldWallet, account.id)
            if wallet is None:
                wallet = GoldWallet(account_id=account.id, gold=0)
                db.add(wallet)
                db.commit()
                db.refresh(wallet)
            profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
            if profile is None:
                raise HTTPException(404, "ملف اللاعب غير موجود")
            return {
                "cash": int(profile.cash),
                "bank": int(profile.bank),
                "gold": int(wallet.gold),
                "currency_labels": {"cash": "$", "bank": "$", "gold": "Gold"},
            }

    @app.post("/v57/admin/races/city_sprint/award")
    def v57_award_city_sprint(data: RaceAwardInput, actor=Depends(admin_account)):
        if len(set(data.run_ids_in_finish_order)) != len(data.run_ids_in_finish_order):
            raise HTTPException(400, "قائمة النتائج تحتوي على محاولات مكررة")
        from app.v50_challenge_runs import ChallengeRun

        with SessionLocal() as db:
            runs = [db.get(ChallengeRun, run_id) for run_id in data.run_ids_in_finish_order]
            if any(run is None for run in runs):
                raise HTTPException(404, "إحدى محاولات السباق غير موجودة")
            if any(run.event_id != "city_sprint" or run.status != "provisional" for run in runs):
                raise HTTPException(409, "يمكن اعتماد محاولات سباق المدينة المؤقتة فقط")
            if len({run.account_id for run in runs}) != len(runs):
                raise HTTPException(400, "لا يمكن منح أكثر من مركز للاعب نفسه")
            local_fridays = []
            for run in runs:
                local_start = datetime.fromtimestamp(run.started_at, timezone.utc).astimezone(GAME_TZ)
                if local_start.weekday() not in (1, 4) or not (20 <= local_start.hour < 22):
                    raise HTTPException(409, "المحاولة ليست ضمن نافذة سباق الثلاثاء أو الجمعة من 20:00 إلى 22:00")
                local_fridays.append(local_start.date().isoformat())
            if len(set(local_fridays)) != 1:
                raise HTTPException(409, "يجب أن تكون النتائج من نفس سباق الثلاثاء أو الجمعة")
            week_key = local_fridays[0]
            paid = []
            for rank, run in enumerate(runs, start=1):
                prize = RACE_PRIZES[rank]
                reference = f"city_sprint:{week_key}:run:{run.id}"
                prior_week_award = db.scalar(select(EconomyLedger).where(
                    EconomyLedger.account_id == run.account_id,
                    EconomyLedger.reason.like("city_sprint_rank_%"),
                    EconomyLedger.reference.like(f"city_sprint:{week_key}:%"),
                ))
                if prior_week_award or db.scalar(select(EconomyLedger).where(EconomyLedger.reference == reference)):
                    raise HTTPException(409, "لا يمكن للاعب الحصول على أكثر من جائزة واحدة في السباق نفسه")
                profile = db.scalar(select(Profile).where(Profile.account_id == run.account_id).with_for_update())
                if profile is None:
                    raise HTTPException(404, "ملف أحد الفائزين غير موجود")
                wallet = db.get(GoldWallet, run.account_id)
                if wallet is None:
                    wallet = GoldWallet(account_id=run.account_id, gold=0)
                    db.add(wallet)
                    db.flush()
                profile.cash += prize["cash"]
                wallet.gold += prize["gold"]
                run.status = "verified"
                db.add(WalletTransaction(
                    account_id=run.account_id, amount=prize["cash"],
                    kind="race_prize", reason=f"city_sprint:{week_key}:rank:{rank}"
                ))
                if prize["gold"]:
                    db.add(EconomyLedger(
                        account_id=run.account_id, currency="GOLD",
                        amount=prize["gold"], reason=f"city_sprint_rank_{rank}",
                        reference=reference, created_at=run.finished_at
                    ))
                else:
                    db.add(EconomyLedger(
                        account_id=run.account_id, currency="USD",
                        amount=prize["cash"], reason=f"city_sprint_rank_{rank}",
                        reference=reference, created_at=run.finished_at
                    ))
                paid.append({"rank": rank, "account_id": run.account_id,
                             "cash": prize["cash"], "gold": prize["gold"]})
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(409, "تعارض في صرف الجوائز؛ لم يتم اعتماد الدفعة")
            return {"success": True, "week": week_key, "winners": paid,
                    "notice": "تم اعتماد وصرف الجوائز بعد مراجعة إدارية للترتيب."}


    # V64 authoritative gang layer is registered after the shared account and
    # wallet dependencies are available. It owns its DB sessions via this adapter.
    def gang_db_dep():
        with SessionLocal() as db:
            yield db

    from app.v64_gang_system import register_v64_gangs
    register_v64_gangs(app, engine, SessionLocal, current_account, gang_db_dep, Profile, WalletTransaction)

    from app.v65_gang_rewards import register_v65_gang_rewards
    register_v65_gang_rewards(app, engine, SessionLocal, Profile, WalletTransaction,
                              GoldWallet, EconomyLedger, FactionMembership)
