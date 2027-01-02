"""V57 faction fleet inspection and accountability tests."""
import os, tempfile
from pathlib import Path
# The legacy fixture adapter is intentionally available only in test mode.
os.environ.setdefault("APP_ENV", "test")
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v57.db")
os.environ["JWT_SECRET"] = "test-only-v57-fleet-secret-000000000000000000"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, Account, FactionMembership, FactionVehicleLease, SessionLocal

client = TestClient(app)

def register(email):
    r = client.post("/auth/register", json={"email":email,"password":"StrongPass!123","display_name":"Fleet Tester"})
    assert r.status_code == 200, r.text
    return r.json()["account_id"], {"Authorization":"Bearer "+r.json()["access_token"]}

def test_fleet_inspection_requires_owned_active_lease_and_records_condition():
    account_id, headers = register("v57-owner@test.invalid")
    other_id, other_headers = register("v57-other@test.invalid")
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=3, on_duty=True))
        db.add(FactionMembership(account_id=other_id, faction_id="police", rank=3, on_duty=True))
        lease = FactionVehicleLease(account_id=account_id, faction_id="police", model_id="police_sedan",
                                    lease_token="v57-test-lease-token-01234567890123456789",
                                    active=True, expires_at=9999999999)
        db.add(lease); db.commit()
        token = lease.lease_token
        lease_id = lease.id
    missing = client.get("/v57/fleet/active", headers=other_headers)
    assert missing.status_code == 200 and missing.json()["active"] is False
    forbidden = client.post("/v57/fleet/inspection", headers=other_headers, json={
        "lease_token":token,"fuel_percent":70,"condition":"good","damage_note":""
    })
    assert forbidden.status_code == 404
    invalid_note = client.post("/v57/fleet/inspection", headers=headers, json={
        "lease_token":token,"fuel_percent":42,"condition":"minor_damage","damage_note":"dent"
    })
    assert invalid_note.status_code == 422
    inspected = client.post("/v57/fleet/inspection", headers=headers, json={
        "lease_token":token,"fuel_percent":42,"condition":"minor_damage","damage_note":"خدش في الباب الأيمن"
    })
    assert inspected.status_code == 200, inspected.text
    assert inspected.json()["lease_id"] == lease_id and inspected.json()["fuel_percent"] == 42
    active = client.get("/v57/fleet/active", headers=headers)
    assert active.json()["vehicle"]["inspection"]["condition"] == "minor_damage"
    duplicate = client.post("/v57/fleet/inspection", headers=headers, json={
        "lease_token":token,"fuel_percent":40,"condition":"good","damage_note":""
    })
    assert duplicate.status_code == 409


def test_fleet_return_records_inspection_and_closes_lease_atomically():
    account_id, headers = register("v57-return@test.invalid")
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="republican_guard", rank=4, on_duty=True))
        lease = FactionVehicleLease(account_id=account_id, faction_id="republican_guard", model_id="guard_suv",
                                    lease_token="v57-return-token-01234567890123456789",
                                    active=True, expires_at=9999999999)
        db.add(lease); db.commit()
        lease_id = lease.id
    response = client.post("/v57/fleet/return", headers=headers, json={
        "lease_token":"v57-return-token-01234567890123456789",
        "fuel_percent":18,"condition":"major_damage","damage_note":"اصطدام في الباب الخلفي"
    })
    assert response.status_code == 200, response.text
    assert response.json()["returned"] is True
    with SessionLocal() as db:
        lease = db.get(FactionVehicleLease, lease_id)
        assert lease.active is False
    active = client.get("/v57/fleet/active", headers=headers)
    assert active.status_code == 200 and active.json()["active"] is False
    duplicate = client.post("/v57/fleet/return", headers=headers, json={
        "lease_token":"v57-return-token-01234567890123456789",
        "fuel_percent":18,"condition":"good","damage_note":""
    })
    assert duplicate.status_code == 404


def test_fleet_can_be_checked_then_returned_without_losing_checkout_inspection():
    account_id, headers = register("v57-checkout-return@test.invalid")
    token = "v57-checkout-return-token-01234567890123456789"
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=4, on_duty=True))
        db.add(FactionVehicleLease(account_id=account_id, faction_id="police", model_id="police_suv",
                                   lease_token=token, active=True, expires_at=9999999999))
        db.commit()
    checkout = client.post("/v57/fleet/inspection", headers=headers, json={
        "lease_token":token,"fuel_percent":96,"condition":"good","damage_note":""
    })
    assert checkout.status_code == 200, checkout.text
    returned = client.post("/v57/fleet/return", headers=headers, json={
        "lease_token":token,"fuel_percent":63,"condition":"minor_damage","damage_note":"خدش جديد في الصدام"
    })
    assert returned.status_code == 200, returned.text
    assert returned.json()["returned"] is True
    history = client.get("/v57/fleet/history", headers=headers)
    assert history.status_code == 200
    assert len(history.json()["returns"]) == 1
    assert history.json()["returns"][0]["fuel_percent"] == 63
    duplicate = client.post("/v57/fleet/return", headers=headers, json={
        "lease_token":token,"fuel_percent":60,"condition":"good","damage_note":""
    })
    assert duplicate.status_code == 404


def test_expired_active_flag_is_not_reported_as_an_active_faction_vehicle():
    account_id, headers = register("v57-expired-lease@test.invalid")
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="army", rank=4, on_duty=True))
        db.add(FactionVehicleLease(
            account_id=account_id, faction_id="army", model_id="army_suv",
            lease_token="v57-expired-lease-token-01234567890123456789",
            active=True, expires_at=int(__import__("time").time()) - 1,
        ))
        db.commit()
    response = client.get("/v57/fleet/active", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json() == {"active": False, "vehicle": None}


def test_active_fleet_snapshot_does_not_expose_vehicle_after_faction_membership_changes():
    account_id, headers = register("v57-switched-faction@test.invalid")
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=4, on_duty=True))
        db.add(FactionVehicleLease(
            account_id=account_id, faction_id="police", model_id="police_suv",
            lease_token="v57-switched-faction-token-01234567890123456789",
            active=True, expires_at=9999999999,
        ))
        db.commit()
    with SessionLocal() as db:
        member = db.get(FactionMembership, account_id)
        member.faction_id = "army"
        db.commit()
    response = client.get("/v57/fleet/active", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json() == {"active": False, "vehicle": None}


def test_fleet_inspection_requires_active_duty_and_unexpired_lease():
    account_id, headers = register("v57-off-duty-inspection@test.invalid")
    token = "v57-off-duty-inspection-token-01234567890123456789"
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=4, on_duty=False))
        db.add(FactionVehicleLease(account_id=account_id, faction_id="police", model_id="police_suv",
                                   lease_token=token, active=True, expires_at=9999999999))
        db.commit()
    payload = {"lease_token":token,"fuel_percent":88,"condition":"good","damage_note":""}
    off_duty = client.post("/v57/fleet/inspection", headers=headers, json=payload)
    assert off_duty.status_code == 403, off_duty.text
    with SessionLocal() as db:
        db.query(FactionMembership).filter_by(account_id=account_id).update({"on_duty": True})
        lease = db.query(FactionVehicleLease).filter_by(lease_token=token).one()
        lease.expires_at = 1
        db.commit()
    expired = client.post("/v57/fleet/inspection", headers=headers, json=payload)
    assert expired.status_code == 409, expired.text
    with SessionLocal() as db:
        lease = db.query(FactionVehicleLease).filter_by(lease_token=token).one()
        lease.expires_at = 9999999999
        db.commit()
    valid = client.post("/v57/fleet/inspection", headers=headers, json=payload)
    assert valid.status_code == 200, valid.text


def test_fleet_history_remains_available_after_faction_transfer():
    account_id, headers = register("v57-history-transfer@test.invalid")
    token = "v57-history-transfer-token-01234567890123456789"
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id, faction_id="police", rank=4, on_duty=True))
        db.add(FactionVehicleLease(account_id=account_id, faction_id="police", model_id="police_suv",
                                   lease_token=token, active=True, expires_at=9999999999))
        db.commit()
    returned = client.post("/v57/fleet/return", headers=headers, json={
        "lease_token":token,"fuel_percent":72,"condition":"good","damage_note":""
    })
    assert returned.status_code == 200, returned.text
    with SessionLocal() as db:
        db.query(FactionMembership).filter_by(account_id=account_id).update({
            "faction_id":"army", "rank":2, "on_duty":False
        })
        db.commit()
    history = client.get("/v57/fleet/history", headers=headers)
    assert history.status_code == 200, history.text
    assert history.json()["current_faction_id"] == "army"
    assert len(history.json()["returns"]) == 1
    assert history.json()["returns"][0]["faction_id"] == "police"
    assert history.json()["returns"][0]["model_id"] == "police_suv"
