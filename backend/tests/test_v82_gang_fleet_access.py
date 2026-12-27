"""V82 regression tests: consented fleet access, exclusive booking and revocation."""
import os
import tempfile
import time
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v82_fleet_access.db")
os.environ["JWT_SECRET"] = "test-only-v82-gang-fleet-access-secret"
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, OwnedVehicle
import app.main as main_module
main_module._AUTH_WINDOWS["/auth/register"] = (100, 3600)
client = TestClient(app)
_case = 0

def register(email, name):
    response = client.post("/auth/register", json={"email":email,"password":"StrongPass!123","display_name":name})
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {"Authorization":"Bearer "+response.json()["access_token"]}

def setup_gang():
    global _case
    _case += 1
    suffix = str(_case)
    owner_id, owner = register(f"v82-owner-{suffix}@test.invalid", "V82 Owner")
    created = client.post("/v24/gangs", headers=owner, json={"name":f"V82 Access Gang {suffix}","tag":f"B{_case:03d}"})
    assert created.status_code == 200, created.text
    gang_id = int(created.json()["gang_id"])
    driver_id, driver = register(f"v82-driver-{suffix}@test.invalid", "V82 Driver")
    outsider_id, outsider = register(f"v82-outsider-{suffix}@test.invalid", "V82 Outsider")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:member,'member',:now,1)"""), {"gang":gang_id,"member":driver_id,"now":int(time.time())})
        vehicle = OwnedVehicle(owner_account_id=owner_id,model_id="sedan_executive",display_name="Executive Sedan",
            plate=f"V82{_case:04d}",stored=True,health=1000,fuel=100.0,lease_until=0)
        db.add(vehicle); db.flush(); vehicle_id = int(vehicle.id)
        db.execute(text("""INSERT INTO v81_gang_fleet
            (gang_id,vehicle_id,contributor_id,status,note,registered_at,updated_at)
            VALUES(:gang,:vehicle,:owner,'available','V82 test fleet',:now,:now)"""),
            {"gang":gang_id,"vehicle":vehicle_id,"owner":owner_id,"now":int(time.time())})
        db.commit()
    return owner_id,owner,driver_id,driver,outsider_id,outsider,vehicle_id

def grant(owner, driver_id, vehicle_id):
    return client.post("/v82/gangs/fleet/access/grant",headers=owner,
        json={"vehicle_id":vehicle_id,"account_id":driver_id,"note":"تصريح قيادة تجريبي"})

def test_owner_consent_and_active_member_required():
    _,owner,driver_id,driver,outsider_id,_,vehicle_id = setup_gang()
    assert client.post("/v82/gangs/fleet/access/grant",headers=driver,
        json={"vehicle_id":vehicle_id,"account_id":outsider_id}).status_code == 403
    assert grant(owner,outsider_id,vehicle_id).status_code == 404
    grant_payload = {"vehicle_id":vehicle_id,"account_id":driver_id,
        "note":"تصريح قيادة تجريبي","request_id":"a"*32}
    approved = client.post("/v82/gangs/fleet/access/grant",headers=owner,json=grant_payload)
    assert approved.status_code == 200, approved.text
    assert approved.json()["vehicle_operation_enabled"] is False
    grant_retry = client.post("/v82/gangs/fleet/access/grant",headers=owner,json=grant_payload)
    assert grant_retry.status_code == 200 and grant_retry.json()["duplicate"] is True
    grant_mismatch = client.post("/v82/gangs/fleet/access/grant",headers=owner,
        json=dict(grant_payload,note="ملاحظة مختلفة"))
    assert grant_mismatch.status_code == 409

def test_exclusive_booking_handover_and_release():
    _,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    approved = grant(owner,driver_id,vehicle_id); assert approved.status_code == 200, approved.text
    book_payload = {"vehicle_id":vehicle_id,"request_id":"b"*32}
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json=book_payload)
    assert booked.status_code == 200, booked.text
    booking_id = booked.json()["booking_id"]
    book_retry = client.post("/v82/gangs/fleet/book",headers=driver,json=book_payload)
    assert book_retry.status_code == 200 and book_retry.json()["duplicate"] is True
    assert client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id}).status_code == 409
    assert client.post("/v82/gangs/fleet/handover-confirm",headers=driver,
        json={"booking_id":booking_id}).status_code == 403
    handover_payload = {"booking_id":booking_id,"reason":"تم تأكيد تسليم التصريح","request_id":"c"*32}
    confirmed = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,json=handover_payload)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "handover_confirmed"
    handover_retry = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,json=handover_payload)
    assert handover_retry.status_code == 200 and handover_retry.json()["duplicate"] is True
    handover_mismatch = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json=dict(handover_payload, reason="سبب مختلف لتأكيد التسليم"))
    assert handover_mismatch.status_code == 409
    release_payload = {"booking_id":booking_id,"reason":"انتهاء فترة الاستخدام","request_id":"d"*32}
    released = client.post("/v82/gangs/fleet/release",headers=driver,json=release_payload)
    assert released.status_code == 200 and released.json()["status"] == "released"
    release_retry = client.post("/v82/gangs/fleet/release",headers=driver,json=release_payload)
    assert release_retry.status_code == 200 and release_retry.json()["duplicate"] is True
    release_mismatch = client.post("/v82/gangs/fleet/release",headers=driver,
        json=dict(release_payload, reason="سبب مختلف لإنهاء الحجز"))
    assert release_mismatch.status_code == 409

def test_revocation_cancels_reservation_and_blocks_new_booking():
    _,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    approved = grant(owner,driver_id,vehicle_id); assert approved.status_code == 200, approved.text
    key_id = approved.json()["key_id"]
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert booked.status_code == 200, booked.text
    revoke_payload = {"key_id":key_id,"reason":"انتهاء تصريح العضو المؤقت","request_id":"e"*32}
    revoked = client.post("/v82/gangs/fleet/access/revoke",headers=owner,json=revoke_payload)
    assert revoked.status_code == 200, revoked.text
    revoke_retry = client.post("/v82/gangs/fleet/access/revoke",headers=owner,json=revoke_payload)
    assert revoke_retry.status_code == 200 and revoke_retry.json()["duplicate"] is True
    assert client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id}).status_code == 403
    state = client.get("/v82/gangs/fleet/access",headers=owner).json()
    assert not [x for x in state["bookings"] if x["status"] in ("reserved","handover_confirmed")]

def test_unstored_or_currently_leased_vehicle_blocks_booking():
    _,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    assert grant(owner,driver_id,vehicle_id).status_code == 200
    with SessionLocal() as db:
        db.execute(text("UPDATE owned_vehicles SET stored=0,lease_token='busy-token',lease_until=:until WHERE id=:id"),
            {"until":int(time.time())+120,"id":vehicle_id}); db.commit()
    blocked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert blocked.status_code == 409

def test_removed_member_cannot_use_old_key():
    _,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    assert grant(owner,driver_id,vehicle_id).status_code == 200
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:id"),{"id":driver_id}); db.commit()
    blocked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert blocked.status_code == 403

def test_owner_cannot_confirm_after_vehicle_leaves_storage():
    _,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    assert grant(owner,driver_id,vehicle_id).status_code == 200
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert booked.status_code == 200, booked.text
    with SessionLocal() as db:
        db.execute(text("UPDATE owned_vehicles SET stored=0,lease_token='owner-driving-token',lease_until=:until WHERE id=:id"),
            {"until":int(time.time())+120,"id":vehicle_id})
        db.commit()
    denied = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json={"booking_id":booked.json()["booking_id"],"reason":"تأكيد الاستلام بعد خروج المركبة"})
    assert denied.status_code == 409


def test_access_keys_cannot_cross_servers_and_owner_can_revoke_them():
    owner_id, owner, driver_id, driver, _, _, vehicle_id = setup_gang()
    grant = client.post("/v82/gangs/fleet/access/grant", headers=owner,
        json={"vehicle_id":vehicle_id,"account_id":driver_id,"note":"server boundary"})
    assert grant.status_code == 200, grant.text
    key_id = int(grant.json()["key_id"])
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id":driver_id})
        db.commit()
    assert client.get("/v82/gangs/fleet/access", headers=driver).status_code == 403
    assert client.post("/v82/gangs/fleet/book", headers=driver,
        json={"vehicle_id":vehicle_id}).status_code == 403
    owner_access = client.get("/v82/gangs/fleet/access", headers=owner)
    assert owner_access.status_code == 200, owner_access.text
    assert any(int(item["id"]) == key_id for item in owner_access.json()["keys"])
    revoked = client.post("/v82/gangs/fleet/access/revoke", headers=owner,
        json={"key_id":key_id,"reason":"driver account moved to another server"})
    assert revoked.status_code == 200, revoked.text
