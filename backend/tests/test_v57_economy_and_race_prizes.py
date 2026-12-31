"""V57 regression tests for the USD/Gold wallet and weekly race prize contract."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v57_economy.db")
os.environ["JWT_SECRET"] = "test-only-v57-economy-secret-not-production"

from fastapi.testclient import TestClient
from app.main import app, Account, SessionLocal

client = TestClient(app)


def test_city_sprint_is_capped_at_100_and_exposes_requested_prizes():
    registered = client.post("/auth/register", json={
        "email": "v57-challenge-catalog@test.invalid",
        "password": "StrongPass!123", "display_name": "ChallengeCatalog",
    })
    assert registered.status_code == 200, registered.text
    headers = {"Authorization": "Bearer " + registered.json()["access_token"]}
    response = client.get("/v50/challenges", headers=headers)
    assert response.status_code == 200, response.text
    event = next(item for item in response.json()["events"] if item["id"] == "city_sprint")
    assert event["capacity"] == 100
    assert event["max_participants"] == 100
    assert event["prizes"] == [
        {"rank": 1, "cash": 800_000, "gold": 30},
        {"rank": 2, "cash": 500_000, "gold": 20},
        {"rank": 3, "cash": 300_000, "gold": 10},
        *[{"rank": rank, "cash": 100_000, "gold": 0} for rank in range(4, 11)],
    ]


def test_new_player_wallet_uses_usd_and_gold_as_separate_balances():
    registered = client.post("/auth/register", json={
        "email": "v57-wallet@test.invalid",
        "password": "StrongPass!123",
        "display_name": "WalletTest",
    })
    assert registered.status_code == 200, registered.text
    headers = {"Authorization": "Bearer " + registered.json()["access_token"]}
    wallet = client.get("/v57/wallet", headers=headers)
    assert wallet.status_code == 200, wallet.text
    data = wallet.json()
    assert data["cash"] == 2500
    assert data["bank"] == 10000
    assert data["gold"] == 0
    assert data["currency_labels"] == {"cash": "$", "bank": "$", "gold": "Gold"}


def test_race_prize_contract_has_no_extra_cash_or_gold_for_places_four_to_ten():
    from app.v57_economy_and_race_prizes import RACE_PRIZES
    assert RACE_PRIZES[1] == {"cash": 800_000, "gold": 30}
    assert RACE_PRIZES[2] == {"cash": 500_000, "gold": 20}
    assert RACE_PRIZES[3] == {"cash": 300_000, "gold": 10}
    assert all(RACE_PRIZES[rank] == {"cash": 100_000, "gold": 0} for rank in range(4, 11))
    assert len(RACE_PRIZES) == 10


def test_admin_cannot_award_race_runs_from_another_server():
    from datetime import datetime, timezone, timedelta
    from app.v50_challenge_runs import ChallengeRun

    admin = client.post("/auth/register", json={
        "email":"v57-admin-isolation@test.invalid","password":"StrongPass!123",
        "display_name":"Local Admin",
    })
    local = client.post("/auth/register", json={
        "email":"v57-local-runner@test.invalid","password":"StrongPass!123",
        "display_name":"Local Runner",
    })
    remote = client.post("/auth/register", json={
        "email":"v57-remote-runner@test.invalid","password":"StrongPass!123",
        "display_name":"Remote Runner",
    })
    assert all(x.status_code == 200 for x in (admin,local,remote))
    admin_id = int(admin.json()["account_id"])
    local_id = int(local.json()["account_id"])
    remote_id = int(remote.json()["account_id"])
    with SessionLocal() as db:
        db.get(Account, admin_id).role = "owner"
        db.get(Account, remote_id).server_id = "elite"
        # Tuesday 20:00 in the canonical game clock (UTC+01:00).
        started = int(datetime(2026, 12, 29, 20, 0,
                               tzinfo=timezone(timedelta(hours=1))).timestamp())
        local_run = ChallengeRun(account_id=local_id,event_id="city_sprint",
            player_name="Local Runner",status="provisional",started_at=started,
            finished_at=started+120,elapsed_ms=120000)
        remote_run = ChallengeRun(account_id=remote_id,event_id="city_sprint",
            player_name="Remote Runner",status="provisional",started_at=started,
            finished_at=started+130,elapsed_ms=130000)
        db.add_all([local_run,remote_run])
        db.commit()
        local_run_id,remote_run_id = local_run.id,remote_run.id
    headers = {"Authorization":"Bearer "+admin.json()["access_token"]}
    denied = client.post("/v57/admin/races/city_sprint/award",headers=headers,
        json={"run_ids_in_finish_order":[local_run_id,remote_run_id]})
    assert denied.status_code == 404, denied.text
    with SessionLocal() as db:
        assert db.get(ChallengeRun,local_run_id).status == "provisional"
        assert db.get(ChallengeRun,remote_run_id).status == "provisional"
