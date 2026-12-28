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

def test_contributor_vehicle_consent_survives_leadership_transfer():
    owner_id,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    granted = client.post("/v82/gangs/fleet/access/grant", headers=owner, json={
        "vehicle_id": vehicle_id, "account_id": driver_id,
        "note": "تصريح قيادة بموافقة المالك", "request_id": "f"*32
    })
    assert granted.status_code == 200, granted.text
    key_id = int(granted.json()["key_id"])

    transferred = client.post("/v80/gangs/leadership/transfer", headers=owner, json={
        "account_id": driver_id,
        "reason": "تسليم القيادة مع بقاء ملكية المركبة لصاحبها"
    })
    assert transferred.status_code == 200, transferred.text

    # Leadership alone must not grant legal-owner powers over a contributed car.
    new_leader_revoke = client.post("/v82/gangs/fleet/access/revoke", headers=driver,
        json={"key_id": key_id, "reason": "محاولة إلغاء تصريح مركبة عضو آخر",
              "request_id": "1"*32})
    assert new_leader_revoke.status_code == 403

    # Existing owner-issued consent remains usable after the leadership change.
    booked = client.post("/v82/gangs/fleet/book", headers=driver,
        json={"vehicle_id": vehicle_id, "request_id": "2"*32})
    assert booked.status_code == 200, booked.text
    booking_id = int(booked.json()["booking_id"])
    handover = client.post("/v82/gangs/fleet/handover-confirm", headers=owner,
        json={"booking_id": booking_id, "reason": "المالك يؤكد تسليم المركبة",
              "request_id": "3"*32})
    assert handover.status_code == 200, handover.text

    revoked = client.post("/v82/gangs/fleet/access/revoke", headers=owner,
        json={"key_id": key_id, "reason": "انتهاء موافقة المالك",
              "request_id": "4"*32})
    assert revoked.status_code == 200, revoked.text
    with SessionLocal() as db:
        legal_owner = db.execute(text(
            "SELECT owner_account_id FROM owned_vehicles WHERE id=:vehicle"),
            {"vehicle": vehicle_id}).scalar_one()
        key_status = db.execute(text(
            "SELECT status FROM v82_gang_vehicle_keys WHERE id=:key"),
            {"key": key_id}).scalar_one()
        booking_status = db.execute(text(
            "SELECT status FROM v82_gang_fleet_bookings WHERE id=:booking"),
            {"booking": booking_id}).scalar_one()
        vehicle_state = db.execute(text(
            "SELECT stored,locked,lease_token FROM owned_vehicles WHERE id=:vehicle"),
            {"vehicle": vehicle_id}).mappings().one()
    assert legal_owner == owner_id
    assert key_status == "revoked"
    assert booking_status == "revoked"
    assert bool(vehicle_state["stored"]) is True
    assert bool(vehicle_state["locked"]) is True
    assert vehicle_state["lease_token"] is None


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

def test_driver_can_release_active_lease_without_being_vehicle_owner():
    owner_id,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    approved = grant(owner,driver_id,vehicle_id)
    assert approved.status_code == 200, approved.text
    key_id = int(approved.json()["key_id"])
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert booked.status_code == 200, booked.text
    booking_id = int(booked.json()["booking_id"])
    confirmed = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json={"booking_id":booking_id,"reason":"تأكيد تسليم المركبة"})
    assert confirmed.status_code == 200, confirmed.text
    now = int(time.time())
    with SessionLocal() as db:
        gang_id = int(db.execute(text("SELECT gang_id FROM v82_gang_fleet_bookings WHERE id=:id"),
            {"id":booking_id}).scalar_one())
        db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='active_driving',
            expires_at=:expires WHERE id=:id"""), {"expires":now+90,"id":booking_id})
        db.execute(text("""INSERT INTO v83_gang_driver_leases
            (booking_id,key_id,gang_id,vehicle_id,owner_id,driver_id,lease_token_hash,
             status,expires_at,started_at)
            VALUES(:booking,:key,:gang,:vehicle,:owner,:driver,:token,'active',:expires,:now)"""),
            {"booking":booking_id,"key":key_id,"gang":gang_id,"vehicle":vehicle_id,
             "owner":owner_id,"driver":driver_id,"token":"a"*64,"expires":now+90,"now":now})
        db.execute(text("""UPDATE owned_vehicles SET stored=0,locked=0,lease_token='delegated-test-token',
            lease_until=:expires WHERE id=:id"""), {"expires":now+90,"id":vehicle_id})
        db.commit()
    released = client.post("/v82/gangs/fleet/release",headers=driver,
        json={"booking_id":booking_id,"reason":"انتهاء استخدام السائق","request_id":"f"*32})
    assert released.status_code == 200, released.text
    with SessionLocal() as db:
        vehicle = db.execute(text("""SELECT owner_account_id,stored,locked,lease_token,lease_until
            FROM owned_vehicles WHERE id=:id"""), {"id":vehicle_id}).mappings().one()
        lease = db.execute(text("SELECT status FROM v83_gang_driver_leases WHERE booking_id=:id"),
            {"id":booking_id}).scalar_one()
    assert int(vehicle["owner_account_id"]) == owner_id
    assert bool(vehicle["stored"]) is True and bool(vehicle["locked"]) is True
    assert vehicle["lease_token"] is None and int(vehicle["lease_until"] or 0) == 0
    assert lease == "released"

def test_release_remains_available_after_vehicle_is_withdrawn_from_fleet():
    owner_id,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    approved = grant(owner,driver_id,vehicle_id)
    assert approved.status_code == 200, approved.text
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert booked.status_code == 200, booked.text
    booking_id = int(booked.json()["booking_id"])
    confirmed = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json={"booking_id":booking_id,"reason":"تأكيد التسليم قبل السحب"})
    assert confirmed.status_code == 200, confirmed.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v81_gang_fleet SET withdrawn_at=:now,status='withdrawn'
            WHERE vehicle_id=:vehicle"""), {"now":int(time.time()),"vehicle":vehicle_id})
        db.commit()
    released = client.post("/v82/gangs/fleet/release",headers=driver,
        json={"booking_id":booking_id,"reason":"إلغاء التصريح بعد سحب المركبة","request_id":"9"*32})
    assert released.status_code == 200, released.text
    assert released.json()["status"] == "released"
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v82_gang_fleet_bookings WHERE id=:id"),
            {"id":booking_id}).scalar_one()
    assert status == "released"


def test_release_secures_active_driving_booking_when_lease_row_is_missing():
    owner_id,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    approved = grant(owner,driver_id,vehicle_id)
    assert approved.status_code == 200, approved.text
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert booked.status_code == 200, booked.text
    booking_id = int(booked.json()["booking_id"])
    confirmed = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json={"booking_id":booking_id,"reason":"تأكيد التسليم"})
    assert confirmed.status_code == 200, confirmed.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v82_gang_fleet_bookings SET status='active_driving'
            WHERE id=:id"""), {"id":booking_id})
        db.execute(text("""UPDATE owned_vehicles SET stored=0,locked=0,
            lease_token='orphaned-legacy-lease',lease_until=:expires WHERE id=:id"""),
            {"expires":int(time.time())+90,"id":vehicle_id})
        db.commit()
    released = client.post("/v82/gangs/fleet/release",headers=driver,
        json={"booking_id":booking_id,"reason":"تنظيف حجز قديم","request_id":"8"*32})
    assert released.status_code == 200, released.text
    with SessionLocal() as db:
        vehicle = db.execute(text("""SELECT stored,locked,lease_token,lease_until
            FROM owned_vehicles WHERE id=:id"""), {"id":vehicle_id}).mappings().one()
    assert bool(vehicle["stored"]) is True and bool(vehicle["locked"]) is True
    assert vehicle["lease_token"] is None and int(vehicle["lease_until"] or 0) == 0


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

def test_revoke_secures_active_vehicle_when_legacy_driver_lease_row_is_missing():
    _,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    approved = grant(owner,driver_id,vehicle_id)
    assert approved.status_code == 200, approved.text
    key_id = approved.json()["key_id"]
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert booked.status_code == 200, booked.text
    booking_id = booked.json()["booking_id"]
    confirmed = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json={"booking_id":booking_id,"reason":"تأكيد التسليم"})
    assert confirmed.status_code == 200, confirmed.text
    spawned = client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code == 200, spawned.text
    with SessionLocal() as db:
        db.execute(text("""DELETE FROM v83_gang_driver_leases
            WHERE booking_id=:booking"""),{"booking":booking_id})
        db.commit()
    revoked = client.post("/v82/gangs/fleet/access/revoke",headers=owner,
        json={"key_id":key_id,"reason":"إلغاء التفويض بعد فقدان سجل الجلسة"})
    assert revoked.status_code == 200, revoked.text
    with SessionLocal() as db:
        vehicle = db.get(OwnedVehicle,vehicle_id)
        booking = db.execute(text("""SELECT status FROM v82_gang_fleet_bookings
            WHERE id=:booking"""),{"booking":booking_id}).mappings().first()
        assert vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until == 0
        assert booking["status"] == "revoked"

def test_owner_can_revoke_active_driver_after_vehicle_is_withdrawn_from_fleet():
    _,owner,driver_id,driver,_,_,vehicle_id = setup_gang()
    approved = grant(owner,driver_id,vehicle_id)
    assert approved.status_code == 200, approved.text
    key_id = approved.json()["key_id"]
    booked = client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert booked.status_code == 200, booked.text
    booking_id = booked.json()["booking_id"]
    confirmed = client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json={"booking_id":booking_id,"reason":"تأكيد التسليم"})
    assert confirmed.status_code == 200, confirmed.text
    spawned = client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code == 200, spawned.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v81_gang_fleet SET withdrawn_at=:now,status='withdrawn'
            WHERE vehicle_id=:vehicle"""),{"now":int(time.time()),"vehicle":vehicle_id})
        db.commit()
    revoked = client.post("/v82/gangs/fleet/access/revoke",headers=owner,
        json={"key_id":key_id,"reason":"إلغاء التفويض بعد سحب المركبة من الأسطول"})
    assert revoked.status_code == 200, revoked.text
    with SessionLocal() as db:
        vehicle = db.get(OwnedVehicle,vehicle_id)
        booking = db.execute(text("SELECT status FROM v82_gang_fleet_bookings WHERE id=:id"),
            {"id":booking_id}).mappings().first()
        assert vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until == 0
        assert booking["status"] == "revoked"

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


def test_postgresql_fleet_mutations_lock_gang_membership_and_authority_first():
    source = (Path(__file__).resolve().parents[1] / "app/v82_gang_fleet_access.py").read_text(encoding="utf-8")
    assert 'lock_clause = " FOR UPDATE OF m,g" if lock and db.get_bind().dialect.name == "postgresql" else ""' in source
    for endpoint in ["v82_grant", "v82_revoke", "v82_book",
                     "v82_handover_confirm", "v82_release"]:
        start = source.index("def " + endpoint + "(")
        end = source.find("\n    @app.", start + 10)
        if end < 0:
            end = len(source)
        section = source[start:end]
        assert "gang_for(db, account.id, account.server_id, lock=True)" in section, endpoint
        vehicle_lock = section.find("fleet_vehicle(")
        if vehicle_lock >= 0:
            assert section.index("gang_for(db, account.id, account.server_id, lock=True)") < vehicle_lock
    read_start = source.index("def v82_access(")
    read_end = source.find("\n    @app.", read_start + 10)
    assert "lock=True" not in source[read_start:read_end]


def test_revoke_uses_valid_postgresql_lock_targets_for_each_query():
    source = (Path(__file__).resolve().parents[1] / "app/v82_gang_fleet_access.py").read_text(encoding="utf-8")
    start = source.index("def v82_revoke(")
    end = source.find("\n    @app.", start + 10)
    section = source[start:end]
    assert 'fleet_lock_suffix = " FOR UPDATE OF f,v"' in section
    assert 'row_lock_suffix = " FOR UPDATE"' in section
    assert '""" + fleet_lock_suffix' in section
    assert section.count('""" + row_lock_suffix') == 3
    assert '""" + lock_suffix' not in section


def test_release_locks_active_driver_lease_before_booking_like_heartbeat():
    source = (Path(__file__).resolve().parents[1] / "app/v82_gang_fleet_access.py").read_text(encoding="utf-8")
    start = source.index("def v82_release(")
    end = source.find("\n    @app.", start + 10)
    section = source[start:end]
    lease_lock = section.index('SELECT vehicle_id FROM v83_gang_driver_leases')
    booking_lock = section.index('SELECT * FROM v82_gang_fleet_bookings', section.index('vehicle_lock'))
    assert lease_lock < booking_lock
    assert section.index("FROM owned_vehicles v") < lease_lock
