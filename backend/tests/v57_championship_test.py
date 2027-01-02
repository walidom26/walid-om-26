"""Persistent V57 championship smoke test: schedule, paid idempotent entry and refund."""
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

_tmp = tempfile.TemporaryDirectory(prefix="wise-v57-test-")
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v57-championship.db")
os.environ["JWT_SECRET"] = "test-only-v57-championship-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, Account, Profile, OwnedVehicle, SessionLocal
import app.v57_championship_service as championship_service

client = TestClient(app)
LOCAL_TZ = ZoneInfo("Africa/Algiers")


def register() -> tuple[int, dict]:
    email = f"v57-{uuid.uuid4().hex[:10]}@wise-city.test"
    response = client.post("/auth/register", json={
        "email": email,
        "password": "StrongV57Test123!",
        "display_name": "V57Racer",
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return int(payload["account_id"]), {"Authorization": "Bearer " + payload["access_token"]}


def main() -> None:
    account_id, headers = register()
    second_account_id, second_headers = register()
    current = client.get("/v57/championship/current", headers=headers)
    assert current.status_code == 200, current.text
    payload = current.json()
    assert payload["status"] == "registration"
    start_at = int(payload["scheduled_start_at"])
    local_start = datetime.fromtimestamp(start_at, LOCAL_TZ)
    assert local_start.weekday() in (1, 4), local_start
    assert local_start.hour == 20 and local_start.minute == 0, local_start
    assert int(payload["registration_open_at"]) == start_at - 900
    assert int(payload["entry_fee"]) == 30_000
    assert [int(row["entrants"]) for row in payload["round_rules"]] == [100, 80, 50, 30, 20, 10]
    assert [int(row["advance"]) for row in payload["round_rules"]] == [80, 50, 30, 20, 10, 3]

    championship_id = int(payload["id"])
    fake_now = start_at - 600
    with SessionLocal() as db:
        profile = db.scalar(__import__("sqlalchemy").select(Profile).where(Profile.account_id == account_id))
        profile.cash = 100_000
        vehicle = OwnedVehicle(
            owner_account_id=account_id,
            model_id="sedan_sport",
            display_name="Test civilian sedan",
            plate=f"V57{uuid.uuid4().hex[:6].upper()}",
            health=1000,
            stored=False,
            locked=False,
            lease_token="v57-test-driving-lease-token-000000000",
            lease_until=fake_now + 3600,
            extras_json="[]",
        )
        db.add(vehicle)
        db.commit()
        db.refresh(vehicle)
        vehicle_id = int(vehicle.id)
        db.execute(text("""INSERT INTO v28_license_applications
            (account_id,license_type,status,exam_attempts,exam_score,applied_at,decided_at,expires_at)
            VALUES(:account,'car','active',1,100,:now,:now,:expires)"""),
            {"account": account_id, "now": fake_now - 100, "expires": fake_now + 365 * 86400})
        second_profile = db.scalar(__import__("sqlalchemy").select(Profile).where(Profile.account_id == second_account_id))
        second_profile.cash = 100_000
        second_vehicle = OwnedVehicle(
            owner_account_id=second_account_id,
            model_id="sedan_sport",
            display_name="Second test civilian sedan",
            plate=f"V57{uuid.uuid4().hex[:6].upper()}",
            health=1000,
            stored=False,
            locked=False,
            lease_token="v57-second-driving-lease-token-00000000",
            lease_until=fake_now + 3600,
            extras_json="[]",
        )
        db.add(second_vehicle)
        db.flush()
        second_vehicle_id = int(second_vehicle.id)
        db.execute(text("""INSERT INTO v28_license_applications
            (account_id,license_type,status,exam_attempts,exam_score,applied_at,decided_at,expires_at)
            VALUES(:account,'car','active',1,100,:now,:now,:expires)"""),
            {"account": second_account_id, "now": fake_now - 100, "expires": fake_now + 365 * 86400})
        db.commit()
        before_cash = int(profile.cash)
        second_before_cash = int(second_profile.cash)

    # Move the service clock into the real registration window for deterministic tests.
    championship_service._epoch = lambda: fake_now
    joined = client.post(
        f"/v57/championships/{championship_id}/join",
        headers=headers, json={"vehicle_id": vehicle_id},
    )
    assert joined.status_code == 200, joined.text
    assert joined.json()["paid_cash"] == 30_000
    assert joined.json()["registered_players"] == 1
    repeated = client.post(
        f"/v57/championships/{championship_id}/join",
        headers=headers, json={"vehicle_id": vehicle_id},
    )
    assert repeated.status_code == 200 and repeated.json()["already_registered"] is True, repeated.text
    with SessionLocal() as db:
        profile = db.scalar(__import__("sqlalchemy").select(Profile).where(Profile.account_id == account_id))
        assert int(profile.cash) == before_cash - 30_000

    left = client.post(f"/v57/championships/{championship_id}/leave", headers=headers)
    assert left.status_code == 200 and left.json()["refund"] == 30_000, left.text
    repeated_leave = client.post(f"/v57/championships/{championship_id}/leave", headers=headers)
    assert repeated_leave.status_code == 200 and repeated_leave.json()["already_refunded"] is True
    assert client.post(
        f"/v57/championships/{championship_id}/join",
        headers=headers, json={"vehicle_id": vehicle_id},
    ).status_code == 409
    second_join = client.post(
        f"/v57/championships/{championship_id}/join",
        headers=second_headers, json={"vehicle_id": second_vehicle_id},
    )
    assert second_join.status_code == 200, second_join.text

    # The published six-round rules require a full field of 100. An underfilled
    # event is cancelled at start and every paid entry receives one idempotent refund.
    championship_service._epoch = lambda: start_at
    cancelled = client.get("/v57/championship/current", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    with SessionLocal() as db:
        profile = db.scalar(__import__("sqlalchemy").select(Profile).where(Profile.account_id == account_id))
        entry = db.execute(text("""SELECT id,status FROM v57_championship_entries
            WHERE championship_id=:championship AND account_id=:account"""),
            {"championship": championship_id, "account": account_id}).mappings().one()
        refunds = db.execute(text("""SELECT COUNT(*) FROM v57_championship_refunds
            WHERE entry_id=:entry"""), {"entry": int(entry["id"])}).scalar_one()
        assert entry["status"] == "refunded"
        assert int(refunds) == 1
        assert int(profile.cash) == before_cash
        second_entry = db.execute(text("""SELECT id,status FROM v57_championship_entries
            WHERE championship_id=:championship AND account_id=:account"""),
            {"championship": championship_id, "account": second_account_id}).mappings().one()
        second_refunds = db.execute(text("""SELECT COUNT(*) FROM v57_championship_refunds
            WHERE entry_id=:entry"""), {"entry": int(second_entry["id"])}).scalar_one()
        second_profile = db.scalar(__import__("sqlalchemy").select(Profile).where(Profile.account_id == second_account_id))
        assert second_entry["status"] == "refunded" and int(second_refunds) == 1
        assert int(second_profile.cash) == second_before_cash
        transactions = db.execute(text("""SELECT COUNT(*) FROM wallet_transactions
            WHERE account_id=:account AND kind='championship_refund'"""),
            {"account": account_id}).scalar_one()
        assert int(transactions) == 1
        second_transactions = db.execute(text("""SELECT COUNT(*) FROM wallet_transactions
            WHERE account_id=:account AND kind='championship_refund'"""),
            {"account": second_account_id}).scalar_one()
        assert int(second_transactions) == 1

    print("PASS V57: schedule, paid idempotent entry, player withdrawal, single refunds and underfilled event settlement")


if __name__ == "__main__":
    main()
