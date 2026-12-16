"""V91 API integration tests: idempotent cash/bank movement and ledger isolation."""
import os, tempfile
fd, dbpath = tempfile.mkstemp(suffix=".db")
os.close(fd)
os.environ["DATABASE_URL"] = "sqlite:///" + dbpath
os.environ["JWT_SECRET"] = "test-secret-v91-banking"
from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Profile
client = TestClient(app)

def register(email):
    response = client.post("/auth/register", json={"email": email, "password": "StrongPass123!", "display_name": "BankTest"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"], response.json()["account_id"]

def auth(token):
    return {"Authorization": "Bearer " + token}

token, account_id = register("v91-bank@example.com")
other_token, other_id = register("v91-other@example.com")
with SessionLocal() as db:
    profile = db.get(Profile, account_id)
    profile.cash = 4000
    profile.bank = 6000
    other = db.get(Profile, other_id)
    other.cash = 1000
    other.bank = 1000
    db.commit()

deposit = {"amount": 750, "idempotency_key": "v91-deposit-test-0001"}
response = client.post("/v22/economy/deposit", headers=auth(token), json=deposit)
assert response.status_code == 200, response.text
assert response.json()["cash"] == 3250 and response.json()["bank"] == 6750
assert client.post("/v22/economy/deposit", headers=auth(token), json=deposit).json()["duplicate"] is True
assert client.post("/v22/economy/deposit", headers=auth(token), json=dict(deposit, amount=700)).status_code == 409

withdraw = {"amount": 1250, "idempotency_key": "v91-withdraw-test-0001"}
response = client.post("/v22/economy/withdraw", headers=auth(token), json=withdraw)
assert response.status_code == 200, response.text
assert response.json()["cash"] == 4500 and response.json()["bank"] == 5500
assert client.post("/v22/economy/withdraw", headers=auth(token), json=withdraw).json()["duplicate"] is True
assert client.post("/v22/economy/withdraw", headers=auth(token), json=dict(withdraw, amount=1200)).status_code == 409

assert client.post("/v22/economy/deposit", headers=auth(token), json={"amount": 50000, "idempotency_key": "v91-overdraft-deposit"}).status_code == 400
assert client.post("/v22/economy/withdraw", headers=auth(token), json={"amount": 50001, "idempotency_key": "v91-limit-withdraw"}).status_code == 422
assert client.post("/v22/economy/withdraw", headers=auth(token), json={"amount": 7000, "idempotency_key": "v91-overdraft-withdraw"}).status_code == 400
after = client.get("/v22/economy/account", headers=auth(token)).json()
assert after["cash"] == 4500 and after["bank"] == 5500

other_deposit = {"amount": 100, "idempotency_key": "v91-other-deposit-0001"}
assert client.post("/v22/economy/deposit", headers=auth(other_token), json=other_deposit).status_code == 200
ledger = client.get("/v22/economy/ledger", headers=auth(token)).json()
other_ledger = client.get("/v22/economy/ledger", headers=auth(other_token)).json()
assert any(row["kind"] == "cash_deposit" and row["delta"] == -750 for row in ledger)
assert any(row["kind"] == "cash_deposit" and row["delta"] == 750 for row in ledger)
assert any(row["kind"] == "cash_withdrawal" and row["delta"] == -1250 for row in ledger)
assert any(row["kind"] == "cash_withdrawal" and row["delta"] == 1250 for row in ledger)
assert not any(row["reference"] == "V91-CASH_DEPOSIT-v91-other-deposit-0001" for row in ledger)
assert any(row["reference"] == "V91-CASH_DEPOSIT-v91-other-deposit-0001" for row in other_ledger)
print("PASS V91: cash/bank movement, duplicate idempotency, conflicting retries, insufficient funds, caps and per-account ledger isolation")
os.unlink(dbpath)
