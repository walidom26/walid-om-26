"""Integration regression for the official 30-minute faction payroll.

Exercises all 56 faction/rank combinations against an isolated SQLite database,
then checks cooldown replay and off-duty rejection against persisted records.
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
from sqlalchemy import select, text
from app.main import (
    app, SessionLocal, Account, Profile, FactionMembership,
    FactionPayrollProgress, WalletTransaction,
)

client = TestClient(app)
HEADERS = lambda token: {"Authorization": "Bearer " + token}

PAYROLL = {
    "police": [3500, 4500, 6000, 7800, 10000, 12800, 16000, 20000, 25000, 31000, 38000, 46000, 56000, 68000],
    "army": [4200, 5400, 7300, 9600, 12400, 16000, 20200, 25500, 32000, 40000, 49500, 60500, 74000, 91000],
    "republican_guard": [5000, 6500, 8800, 11600, 15000, 19400, 24500, 31000, 39000, 49000, 60500, 74000, 91000, 112000],
    "ems": [2900, 3800, 5000, 6500, 8300, 10600, 13200, 16400, 20400, 25200, 30800, 37000, 44800, 54000],
}
RANK_XP = [85, 100, 120, 145, 175, 210, 250, 295, 345, 400, 460, 525, 595, 670]


def register_member(faction_id: str, rank_index: int, on_duty: bool = True):
    response = client.post("/auth/register", json={
        "email": f"{faction_id}-{rank_index}-{time.time_ns()}@payroll.test",
        "password": "PayrollTest!123",
        "display_name": f"Pay{faction_id[:3]}{rank_index}",
    })
    assert response.status_code == 200, response.text
    token, account_id = response.json()["access_token"], int(response.json()["account_id"])
    with SessionLocal() as db:
        profile = db.get(Profile, account_id)
        assert profile is not None
        profile.faction = faction_id
        db.add(FactionMembership(
            account_id=account_id, faction_id=faction_id,
            rank=rank_index + 1, on_duty=on_duty,
            last_salary=int(time.time()) - 1801,
        ))
        server_id = str(db.get(Account, account_id).server_id or "main")
        # V99 payroll is paid from the faction's server-scoped treasury.
        # Fund the isolated test treasury so all 56 rank combinations can be verified.
        db.execute(text("""INSERT INTO v99_faction_treasury
            (server_id,faction_id,balance,updated_at)
            VALUES(:server,:faction,:balance,:now)
            ON CONFLICT(server_id,faction_id)
            DO UPDATE SET balance=:balance,updated_at=:now"""), {
                "server": server_id, "faction": faction_id,
                "balance": 10_000_000, "now": int(time.time()),
            })
        db.commit()
    return token, account_id


def test_all_four_factions_pay_exact_configured_salary_and_xp_for_all_fourteen_ranks():
    for faction_id, salary_table in PAYROLL.items():
        for rank_index, expected_salary in enumerate(salary_table):
            token, account_id = register_member(faction_id, rank_index)
            paid = client.post("/factions/salary", headers=HEADERS(token))
            assert paid.status_code == 200, paid.text
            payload = paid.json()
            assert payload["paid"] is True
            assert payload["faction"] == faction_id
            assert payload["rank"] == rank_index
            assert payload["amount"] == expected_salary
            assert payload["xp_awarded"] == RANK_XP[rank_index]
            assert payload["faction_xp"] == RANK_XP[rank_index]

            with SessionLocal() as db:
                progress = db.scalar(select(FactionPayrollProgress).where(
                    FactionPayrollProgress.account_id == account_id,
                    FactionPayrollProgress.faction_id == faction_id,
                ))
                payments = db.scalars(select(WalletTransaction).where(
                    WalletTransaction.account_id == account_id,
                    WalletTransaction.kind == "faction_salary",
                )).all()
                assert progress is not None and progress.xp == RANK_XP[rank_index]
                assert len(payments) == 1 and payments[0].amount == expected_salary
                assert payments[0].reason == f"{faction_id}:rank_{rank_index}:30m"


def test_replayed_payroll_request_cannot_duplicate_wallet_or_xp_award():
    token, account_id = register_member("police", rank_index=0)
    first = client.post("/factions/salary", headers=HEADERS(token))
    second = client.post("/factions/salary", headers=HEADERS(token))
    assert first.status_code == 200 and first.json()["paid"] is True
    assert second.status_code == 200 and second.json()["paid"] is False
    assert second.json()["next_salary_in"] > 0
    with SessionLocal() as db:
        progress = db.scalar(select(FactionPayrollProgress).where(
            FactionPayrollProgress.account_id == account_id,
            FactionPayrollProgress.faction_id == "police",
        ))
        payments = db.scalars(select(WalletTransaction).where(
            WalletTransaction.account_id == account_id,
            WalletTransaction.kind == "faction_salary",
        )).all()
        assert progress is not None and progress.xp == RANK_XP[0]
        assert len(payments) == 1 and payments[0].amount == PAYROLL["police"][0]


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
