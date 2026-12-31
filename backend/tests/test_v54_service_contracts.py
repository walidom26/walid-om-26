"""V54 escrow contract lifecycle and access-control tests."""
import os, tempfile
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v54_contracts.db")
os.environ["JWT_SECRET"] = "test-only-v54-contract-secret"
from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Profile, Account
client = TestClient(app)

def register(email, name):
    r = client.post("/auth/register", json={"email":email,"password":"StrongPass!123","display_name":name})
    assert r.status_code == 200, r.text
    token = r.json().get("access_token") or r.json().get("token")
    assert token
    return {"Authorization":"Bearer "+token}

def test_escrow_contract_complete_and_release():
    buyer = register("buyer-v54@test.invalid","BuyerV54")
    provider = register("provider-v54@test.invalid","ProviderV54")
    with SessionLocal() as db:
        buyer_id = db.query(Account).filter_by(email="buyer-v54@test.invalid").one().id
        provider_id = db.query(Account).filter_by(email="provider-v54@test.invalid").one().id
        buyer_profile = db.query(Profile).filter_by(account_id=buyer_id).one()
        provider_profile = db.query(Profile).filter_by(account_id=provider_id).one()
        buyer_profile.cash = 10000
        provider_profile.cash = 1000
        db.commit()
    created = client.post("/v54/contracts",headers=buyer,json={
        "provider_account_id":provider_id,"service_key":"mechanic",
        "description":"Repair and inspect my vehicle engine","amount":1200})
    assert created.status_code == 200, created.text
    cid = created.json()["contract"]["id"]
    with SessionLocal() as db:
        assert db.query(Profile).filter_by(account_id=buyer_id).one().cash == 8800
    wrong = client.post(f"/v54/contracts/{cid}/accept",headers=buyer)
    assert wrong.status_code == 403
    accepted = client.post(f"/v54/contracts/{cid}/accept",headers=provider)
    assert accepted.status_code == 200, accepted.text
    premature = client.post(f"/v54/contracts/{cid}/release",headers=buyer)
    assert premature.status_code == 409
    completed = client.post(f"/v54/contracts/{cid}/complete",headers=provider)
    assert completed.status_code == 200
    released = client.post(f"/v54/contracts/{cid}/release",headers=buyer)
    assert released.status_code == 200, released.text
    with SessionLocal() as db:
        assert db.query(Profile).filter_by(account_id=provider_id).one().cash == 2200
    assert client.get(f"/v54/contracts/{cid}",headers=buyer).json()["contract"]["status"] == "paid"

def test_decline_refunds_escrow_and_auth_is_required():
    buyer = register("buyer2-v54@test.invalid","BuyerTwo")
    provider = register("provider2-v54@test.invalid","ProviderTwo")
    with SessionLocal() as db:
        buyer_id = db.query(Account).filter_by(email="buyer2-v54@test.invalid").one().id
        provider_id = db.query(Account).filter_by(email="provider2-v54@test.invalid").one().id
        db.query(Profile).filter_by(account_id=buyer_id).one().cash = 5000
        db.commit()
    created = client.post("/v54/contracts",headers=buyer,json={
        "provider_account_id":provider_id,"service_key":"transport",
        "description":"Deliver a package to the central market","amount":900})
    assert created.status_code == 200, created.text
    cid = created.json()["contract"]["id"]
    declined = client.post(f"/v54/contracts/{cid}/decline",headers=provider)
    assert declined.status_code == 200
    with SessionLocal() as db:
        assert db.query(Profile).filter_by(account_id=buyer_id).one().cash == 5000
    assert client.get("/v54/contracts/mine",headers=buyer).status_code == 200
    assert client.get("/v54/contracts/mine").status_code in (401,403)

def test_invalid_contract_inputs_are_rejected():
    buyer = register("buyer3-v54@test.invalid","BuyerThree")
    provider_headers = register("provider3-v54@test.invalid","ProviderThree")
    with SessionLocal() as db:
        buyer_id = db.query(Account).filter_by(email="buyer3-v54@test.invalid").one().id
        db.query(Profile).filter_by(account_id=buyer_id).one().cash = 5000
        provider_id = db.query(Account).filter_by(email="provider3-v54@test.invalid").one().id
        db.commit()
    bad = client.post("/v54/contracts",headers=buyer,json={
        "provider_account_id":provider_id,"service_key":"unknown",
        "description":"A valid description","amount":500})
    assert bad.status_code == 404
    self_deal = client.post("/v54/contracts",headers=buyer,json={
        "provider_account_id":buyer_id,"service_key":"mechanic",
        "description":"A valid description","amount":500})
    assert self_deal.status_code == 400


def test_contracts_cannot_cross_server_or_transition_after_participant_moves():
    buyer = register("buyer-isolation-v54@test.invalid","BuyerIsolation")
    provider = register("provider-isolation-v54@test.invalid","ProviderIsolation")
    with SessionLocal() as db:
        buyer_id = db.query(Account).filter_by(email="buyer-isolation-v54@test.invalid").one().id
        provider_id = db.query(Account).filter_by(email="provider-isolation-v54@test.invalid").one().id
        db.query(Profile).filter_by(account_id=buyer_id).one().cash = 9000
        db.commit()
    created = client.post("/v54/contracts",headers=buyer,json={
        "provider_account_id":provider_id,"service_key":"mechanic",
        "description":"Repair the engine and inspect brakes","amount":1000})
    assert created.status_code == 200, created.text
    contract_id = created.json()["contract"]["id"]
    with SessionLocal() as db:
        db.get(Account,provider_id).server_id = "isolated-server"
        db.commit()
    assert client.get(f"/v54/contracts/{contract_id}",headers=buyer).status_code == 404
    assert client.post(f"/v54/contracts/{contract_id}/accept",headers=provider).status_code == 404
    assert client.post(f"/v54/contracts/{contract_id}/decline",headers=provider).status_code == 404
    assert client.get("/v54/contracts/mine",headers=buyer).json() == []
    with SessionLocal() as db:
        assert db.query(Profile).filter_by(account_id=buyer_id).one().cash == 8000
