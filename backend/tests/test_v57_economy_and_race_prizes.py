"""V57 regression tests for the USD/Gold wallet and weekly race prize contract."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v57_economy.db")
os.environ["JWT_SECRET"] = "test-only-v57-economy-secret-not-production"

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_city_sprint_is_capped_at_100_and_exposes_requested_prizes():
    response = client.get("/v50/challenges")
    assert response.status_code == 200, response.text
    event = next(item for item in response.json()["events"] if item["id"] == "city_sprint")
    assert event["capacity"] == 100
    assert event["max_participants"] == 100
    assert event["prizes"] == [
        {"rank": 1, "cash": 1_000_000, "gold": 15},
        {"rank": 2, "cash": 700_000, "gold": 10},
        {"rank": 3, "cash": 400_000, "gold": 5},
        {"rank": 4, "cash": 200_000, "gold": 0},
        {"rank": 5, "cash": 100_000, "gold": 0},
        {"rank": 6, "cash": 50_000, "gold": 0},
        {"rank": 7, "cash": 28_000, "gold": 0},
        {"rank": 8, "cash": 14_000, "gold": 0},
        {"rank": 9, "cash": 7_000, "gold": 0},
        {"rank": 10, "cash": 5_000, "gold": 0},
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
