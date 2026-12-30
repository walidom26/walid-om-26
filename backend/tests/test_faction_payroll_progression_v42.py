"""Integration regression for 30-minute payroll across all four official factions.

Runs against an isolated SQLite database and checks server-side duty, rank mapping,
wallet credit, faction XP, and duplicate-claim cooldown behavior.
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

_test_db = tempfile.TemporaryDirectory(prefix="wise-faction-payroll-")
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_db.name) / "payroll.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-faction-payroll-secret-0000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import (
    app, SessionLocal, Account, Profile, FactionMembership,
    FactionPayrollProgress, WalletTransaction,
)

client = TestClient(app)
HEADERS = lambda token: {"Authorization": "Bearer " + token}

PAYROLL = {
    "police": (3500, 85, 68000, 670),
    "army": (4200, 85, 91000, 670),
    "republican_guard": (5000, 85, 112000, 670),
    "ems": (2900, 85, 54000, 670),
}


def register_member(faction_id: str, rank_index: int, on_duty: bool = True):
    response = client.post("/auth/register", json={
        "email": f"{faction_id}-{rank_index}-{int(time.time_ns())}@payroll.test",
        "password": "PayrollTest!123",
        "display_name": f"Pay{faction_id[:3]}{rank_index}",
    })
    assert response.status_code == 200, response.text
    token, account_id = response.json()["access_token"], int(response.json()["account_id"])
    with SessionLocal() as db:
        profile = db.get(Profile, account_id)
        profile.faction = faction_id
        db.add(FactionMembership(
            account_id=account_id,
            faction_id=faction_id,
            rank=rank_index + 1,
            on_duty=on_duty,
            last_salary=int(time.time()) - 1801,
        ))
        db.commit()
    return token, account_id


def test_rank_zero_payroll_is_exact_for_every_official_faction_and_cannot_repeat():
    for faction_id, (salary, xp, _top_salary, _top_xp) in PAYROLL.items():
        token, account_id = register_member(faction_id, rank_index=0)
        before = client.get("/player/profile", headers=HEADERS(token))
        # Profile route naming has changed in older clients; the database is the
        # authoritative assertion for the wallet and payroll progress below.
        assert before.status_code in (200, 404)

        paid = client.post("/factions/salary", headers=HEADERS(token))
        assert paid.status_code == 200, paid.text
        payload = paid.json()
        assert payload["paid"] is True
        assert payload["faction"] == faction_id
        assert payload["rank"] == 0
        assert payload["amount"] == salary
        assert payload["xp_awarded"] == xp
        assert payload["faction_xp"] == xp

        repeated = client.post("/factions/salary", headers=HEADERS(token))
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()["paid"] is False
        assert repeated.json()["next_salary_in"] > 0

        with SessionLocal() as db:
            progress = db.scalar(select(FactionPayrollProgress).where(
                FactionPayrollProgress.account_id == account_id,
                FactionPayrollProgress.faction_id == faction_id,
            ))
            payments = db.scalar(select(WalletTransaction).where(
                WalletTransaction.account_id == account_id,
                WalletTransaction.kind == "faction_salary",
            ))
            assert progress is not None and progress.xp == xp
            assert payments is not None and payments.amount == salary
            assert db.scalar(select(WalletTransaction.id).where(
                WalletTransaction.account_id == account_id,
                WalletTransaction.kind == "faction_salary",
            ).limit(1)) is not None
            assert len(db.scalars(select(WalletTransaction).where(
                WalletTransaction.account_id == account_id,
                WalletTransaction.kind == "faction_salary",
            )).all()) == 1


def test_top_rank_payroll_uses_rank_thirteen_values_without_index_overflow():
    for faction_id, (_salary_zero, _xp_zero, salary_top, xp_top) in PAYROLL.items():
        token, account_id = register_member(faction_id, rank_index=13)
        paid = client.post("/factions/salary", headers=HEADERS(token))
        assert paid.status_code == 200, paid.text
        payload = paid.json()
        assert payload["paid"] is True
        assert payload["rank"] == 13
        assert payload["amount"] == salary_top
        assert payload["xp_awarded"] == xp_top
        with SessionLocal() as db:
            membership = db.get(FactionMembership, account_id)
            assert membership is not None and membership.rank == 14


def test_off_duty_member_cannot_collect_salary_or_faction_xp():
    token, account_id = register_member("police", rank_index=0, on_duty=False)
    response = client.post("/factions/salary", headers=HEADERS(token))
    assert response.status_code == 403
    with SessionLocal() as db:
        assert db.scalar(select(FactionPayrollProgress).where(
            FactionPayrollProgress.account_id == account_id,
            FactionPayrollProgress.faction_id == "police",
        )) is None
        assert db.scalar(select(WalletTransaction.id).where(
            WalletTransaction.account_id == account_id,
            WalletTransaction.kind == "faction_salary",
        )) is None
