"""V83 end-to-end delegated driving lease tests using the real vehicle endpoints."""
import os
import tempfile
import time
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v83_shared_driving.db")
os.environ["JWT_SECRET"] = "test-only-v83-shared-driving-secret"
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, OwnedVehicle, Profile
import app.main as main_module
main_module._AUTH_WINDOWS["/auth/register"] = (100, 3600)
client = TestClient(app)
_case = 0

def register(email, name):
    response = client.post("/auth/register", json={"email":email,"password":"StrongPass!123","display_name":name})
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {"Authorization":"Bearer "+response.json()["access_token"]}

def setup():
    global _case
    _case += 1
    owner_id, owner = register(f"v83-owner-{_case}@test.invalid", "V83 Owner")
    gang = client.post("/v24/gangs",headers=owner,json={"name":f"V83 Driving Gang {_case}","tag":f"D{_case:03d}"})
    assert gang.status_code == 200, gang.text
    gang_id = int(gang.json()["gang_id"])
    driver_id, driver = register(f"v83-driver-{_case}@test.invalid", "V83 Driver")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:driver,'member',:now,1)"""),{"gang":gang_id,"driver":driver_id,"now":int(time.time())})
        vehicle = OwnedVehicle(owner_account_id=owner_id,model_id="luxury_sedan",
            display_name="Executive Sedan",plate=f"V83{_case:04d}",stored=True,health=1000,
            fuel=100.0,lease_until=0)
        db.add(vehicle);db.flush();vehicle_id=int(vehicle.id)
        db.execute(text("""INSERT INTO v81_gang_fleet
            (gang_id,vehicle_id,contributor_id,status,note,registered_at,updated_at)
            VALUES(:gang,:vehicle,:owner,'available','V83 test',:now,:now)"""),
            {"gang":gang_id,"vehicle":vehicle_id,"owner":owner_id,"now":int(time.time())})
        db.commit()
    grant=client.post("/v82/gangs/fleet/access/grant",headers=owner,
        json={"vehicle_id":vehicle_id,"account_id":driver_id,"note":"تصريح قيادة تجريبي"})
    assert grant.status_code==200,grant.text
    book=client.post("/v82/gangs/fleet/book",headers=driver,json={"vehicle_id":vehicle_id})
    assert book.status_code==200,book.text
    confirm=client.post("/v82/gangs/fleet/handover-confirm",headers=owner,
        json={"booking_id":book.json()["booking_id"],"reason":"تم اعتماد تفويض السائق"})
    assert confirm.status_code==200,confirm.text
    return owner_id,owner,driver_id,driver,vehicle_id,book.json()["booking_id"]

def test_delegated_driver_uses_real_spawn_state_damage_and_store_routes():
    owner_id,owner,driver_id,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    token=spawned.json()["lease_token"]
    assert spawned.json()["shared_driver"] is True
    with SessionLocal() as db:
        row=db.get(OwnedVehicle,vehicle_id)
        assert row.owner_account_id==owner_id and row.stored is False
    state=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,
        json={"lease_token":token,"x":4.0,"y":0.55,"z":1.0,"heading":0,"speed":0})
    assert state.status_code==200,state.text
    damage=client.post(f"/vehicles/{vehicle_id}/damage",headers=driver,
        json={"lease_token":token,"damage":1,"impact_speed":8.0})
    assert damage.status_code==200,damage.text
    stored=client.post(f"/vehicles/{vehicle_id}/store",headers=driver,json={"lease_token":token})
    assert stored.status_code==200,stored.text
    with SessionLocal() as db:
        row=db.get(OwnedVehicle,vehicle_id)
        assert row.owner_account_id==owner_id and row.stored is True and row.lease_token is None
    assert client.post(f"/vehicles/{vehicle_id}/state",headers=driver,
        json={"lease_token":token,"x":4.0,"y":0.55,"z":1.0,"speed":0}).status_code==409

def test_owner_can_revoke_active_driver_lease_immediately():
    _,owner,_,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    revoke_payload={"vehicle_id":vehicle_id,"reason":"إلغاء تفويض السائق فوراً","request_id":"9"*32}
    revoked=client.post("/v83/gangs/fleet/driver/revoke",headers=owner,json=revoke_payload)
    assert revoked.status_code==200,revoked.text
    revoke_retry=client.post("/v83/gangs/fleet/driver/revoke",headers=owner,json=revoke_payload)
    assert revoke_retry.status_code==200 and revoke_retry.json()["duplicate"] is True
    mismatch=client.post("/v83/gangs/fleet/driver/revoke",headers=owner,
        json={"vehicle_id":vehicle_id,"reason":"سبب آخر لإعادة استخدام المفتاح","request_id":"9"*32})
    assert mismatch.status_code==409
    assert client.post(f"/vehicles/{vehicle_id}/state",headers=driver,
        json={"lease_token":spawned.json()["lease_token"],"x":4.0,"y":0.55,"z":1.0,"speed":0}).status_code==409

def test_owner_can_revoke_active_driver_after_fleet_withdrawal():
    _,owner,_,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v81_gang_fleet SET withdrawn_at=:now
            WHERE vehicle_id=:vehicle AND withdrawn_at IS NULL"""),
            {"now":int(time.time()),"vehicle":vehicle_id})
        db.commit()
    revoked=client.post("/v83/gangs/fleet/driver/revoke",headers=owner,json={
        "vehicle_id":vehicle_id,"reason":"سحب المركبة من الأسطول مع إنهاء التفويض",
        "request_id":"e"*32})
    assert revoked.status_code==200,revoked.text
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        lease=db.execute(text("""SELECT status FROM v83_gang_driver_leases
            WHERE vehicle_id=:vehicle ORDER BY id DESC LIMIT 1"""),
            {"vehicle":vehicle_id}).mappings().first()
        assert vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until==0
        assert lease["status"]=="revoked"

def test_active_driver_lookup_expires_and_secures_stale_vehicle_lease():
    _,owner,_,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v83_gang_driver_leases SET expires_at=:expired
            WHERE booking_id=:booking AND status='active'"""),
            {"expired":int(time.time())-1,"booking":booking_id})
        db.execute(text("UPDATE owned_vehicles SET lease_until=:expired WHERE id=:vehicle"),
            {"expired":int(time.time())-1,"vehicle":vehicle_id})
        db.commit()
    expired=client.get(f"/v83/gangs/fleet/driver/active?vehicle_id={vehicle_id}",headers=owner)
    assert expired.status_code==409,expired.text
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        lease=db.execute(text("""SELECT status FROM v83_gang_driver_leases
            WHERE booking_id=:booking"""),{"booking":booking_id}).mappings().first()
        booking=db.execute(text("""SELECT status FROM v82_gang_fleet_bookings
            WHERE id=:booking"""),{"booking":booking_id}).mappings().first()
        assert vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until==0
        assert lease["status"]=="expired"
        assert booking["status"]=="expired"

def test_expired_lease_clears_stale_token_even_if_vehicle_already_marked_stored():
    _,owner,_,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v83_gang_driver_leases SET expires_at=:expired
            WHERE booking_id=:booking AND status='active'"""),
            {"expired":int(time.time())-1,"booking":booking_id})
        db.execute(text("""UPDATE owned_vehicles SET stored=1,lease_until=:expired
            WHERE id=:vehicle"""),{"expired":int(time.time())-1,"vehicle":vehicle_id})
        db.commit()
    expired=client.get(f"/v83/gangs/fleet/driver/active?vehicle_id={vehicle_id}",headers=owner)
    assert expired.status_code==409,expired.text
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        assert vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until==0
        assert vehicle.last_state_at==0

def test_vehicle_state_and_collision_reports_are_idempotent():
    _,_,_,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    token=spawned.json()["lease_token"]
    pos=spawned.json()["vehicle"]["position"]
    state_payload={"lease_token":token,"x":pos["x"]+0.5,"y":pos["y"],"z":pos["z"],
        "heading":pos["heading"],"speed":0,"request_id":"a"*32}
    first=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,json=state_payload)
    assert first.status_code==200,first.text
    with SessionLocal() as db:
        after_first=db.get(OwnedVehicle,vehicle_id)
        first_odometer=after_first.odometer
        first_fuel=after_first.fuel
    retry=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,json=state_payload)
    assert retry.status_code==200 and retry.json()["duplicate"] is True
    with SessionLocal() as db:
        after_retry=db.get(OwnedVehicle,vehicle_id)
        assert after_retry.odometer==first_odometer
        assert after_retry.fuel==first_fuel
    mismatch=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,
        json=dict(state_payload,x=state_payload["x"]+0.1))
    assert mismatch.status_code==409

    damage_payload={"lease_token":token,"damage":2,"impact_speed":20,"request_id":"b"*32}
    damaged=client.post(f"/vehicles/{vehicle_id}/damage",headers=driver,json=damage_payload)
    assert damaged.status_code==200,damaged.text
    with SessionLocal() as db:
        first_health=db.get(OwnedVehicle,vehicle_id).health
    damage_retry=client.post(f"/vehicles/{vehicle_id}/damage",headers=driver,json=damage_payload)
    assert damage_retry.status_code==200 and damage_retry.json()["duplicate"] is True
    with SessionLocal() as db:
        assert db.get(OwnedVehicle,vehicle_id).health==first_health
    damage_mismatch=client.post(f"/vehicles/{vehicle_id}/damage",headers=driver,
        json=dict(damage_payload,damage=3))
    assert damage_mismatch.status_code==409

def test_delegated_vehicle_garage_return_is_idempotent():
    _,_,_,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    token=spawned.json()["lease_token"]
    store_payload={"lease_token":token,"request_id":"c"*32}
    stored=client.post(f"/vehicles/{vehicle_id}/store",headers=driver,json=store_payload)
    assert stored.status_code==200,stored.text
    assert stored.json()["stored"] is True
    retry=client.post(f"/vehicles/{vehicle_id}/store",headers=driver,json=store_payload)
    assert retry.status_code==200 and retry.json()["duplicate"] is True
    mismatch=client.post(f"/vehicles/{vehicle_id}/store",headers=driver,
        json={"lease_token":"d"*48,"request_id":"c"*32})
    assert mismatch.status_code==409
    with SessionLocal() as db:
        row=db.get(OwnedVehicle,vehicle_id)
        assert row.stored is True and row.lease_token is None
        lease=db.execute(text("""SELECT status FROM v83_gang_driver_leases
            WHERE vehicle_id=:vehicle ORDER BY id DESC LIMIT 1"""),{"vehicle":vehicle_id}).mappings().first()
        assert lease["status"]=="released"

def test_removed_member_cannot_continue_delegated_drive():
    _,_,driver_id,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:driver"),{"driver":driver_id})
        db.commit()
    denied=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,
        json={"lease_token":spawned.json()["lease_token"],"x":4.0,"y":0.55,"z":1.0,"speed":0})
    assert denied.status_code==409
    with SessionLocal() as db:
        row=db.get(OwnedVehicle,vehicle_id)
        assert row.stored is True and row.lease_token is None

def test_member_removal_secures_active_booking_when_legacy_lease_row_is_missing():
    owner_id,owner,driver_id,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        db.execute(text("DELETE FROM v83_gang_driver_leases WHERE booking_id=:booking"),
            {"booking":booking_id})
        db.commit()
    removed=client.post("/v80/gangs/members/remove",headers=owner,json={
        "account_id":driver_id,"reason":"إنهاء عضوية سائق لديه حجز قديم"})
    assert removed.status_code==200,removed.text
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        booking=db.execute(text("SELECT status FROM v82_gang_fleet_bookings WHERE id=:id"),
            {"id":booking_id}).mappings().one()
        assert vehicle.owner_account_id==owner_id
        assert vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until==0
        assert booking["status"]=="revoked"


def test_three_warning_removal_revokes_vehicle_consent_and_active_lease():
    owner_id,owner,driver_id,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        key_id=db.execute(text("""SELECT key_id FROM v83_gang_driver_leases
            WHERE booking_id=:booking AND status='active'"""),
            {"booking":booking_id}).scalar_one()
    final_warning=None
    for reason in ("ترك موقع الحراسة دون إذن", "إفشاء أسرار العصابة للآخرين",
                   "تكرار مخالفة تعليمات القيادة والانضباط"):
        final_warning=client.post("/v80/gangs/members/warnings",headers=owner,json={
            "account_id":driver_id,"reason":reason})
        assert final_warning.status_code==200,final_warning.text
    assert final_warning.json()["member_removed"] is True
    assert final_warning.json()["revoked_driver_leases"]==1
    denied=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,json={
        "lease_token":spawned.json()["lease_token"],"x":8.0,"y":0.5,"z":2.0,"speed":0})
    assert denied.status_code==409
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        lease=db.execute(text("SELECT status FROM v83_gang_driver_leases WHERE booking_id=:id"),
            {"id":booking_id}).scalar_one()
        booking=db.execute(text("SELECT status FROM v82_gang_fleet_bookings WHERE id=:id"),
            {"id":booking_id}).scalar_one()
        key=db.execute(text("SELECT status FROM v82_gang_vehicle_keys WHERE id=:id"),
            {"id":key_id}).scalar_one()
        membership=db.execute(text("""SELECT active FROM v24_gang_members
            WHERE account_id=:driver"""),{"driver":driver_id}).scalar_one()
    assert vehicle.owner_account_id==owner_id
    assert vehicle.stored is True and vehicle.locked is True
    assert vehicle.lease_token is None and vehicle.lease_until==0
    assert lease=="revoked" and booking=="revoked" and key=="revoked"
    assert membership==0


def test_gang_member_removal_revokes_active_delegated_vehicle_lease():
    owner_id,owner,driver_id,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    removed=client.post("/v80/gangs/members/remove",headers=owner,json={
        "account_id":driver_id,"reason":"إزالة السائق بعد مخالفة قواعد العصابة"})
    assert removed.status_code==200,removed.text
    assert removed.json()["revoked_driver_leases"]==1
    denied=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,json={
        "lease_token":spawned.json()["lease_token"],"x":2.0,"y":0.5,"z":1.0,"speed":0})
    assert denied.status_code==409
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        lease=db.execute(text("SELECT status FROM v83_gang_driver_leases WHERE booking_id=:booking"),
            {"booking":booking_id}).mappings().one()
        booking=db.execute(text("SELECT status FROM v82_gang_fleet_bookings WHERE id=:booking"),
            {"booking":booking_id}).mappings().one()
        assert vehicle.owner_account_id==owner_id
        assert vehicle.stored is True and vehicle.locked is True and vehicle.lease_token is None
        assert lease["status"]=="revoked" and booking["status"]=="revoked"


def test_rejoining_member_cannot_reuse_old_fleet_grant_or_handover():
    owner_id,owner,driver_id,driver,vehicle_id,booking_id=setup()
    with SessionLocal() as db:
        key_id=db.execute(text("""SELECT id FROM v82_gang_vehicle_keys
            WHERE vehicle_id=:vehicle AND grantee_id=:driver AND status='active'"""),
            {"vehicle":vehicle_id,"driver":driver_id}).scalar_one()
    removed=client.post("/v80/gangs/members/remove",headers=owner,json={
        "account_id":driver_id,"reason":"إزالة العضو قبل إعادة دعوته"})
    assert removed.status_code==200,removed.text
    invite=client.post("/v80/gangs/invites",headers=owner,json={"account_id":driver_id})
    assert invite.status_code==200,invite.text
    accepted=client.post("/v80/gangs/invites/accept",headers=driver,
        json={"invite_id":invite.json()["invite_id"]})
    assert accepted.status_code==200,accepted.text
    with SessionLocal() as db:
        key=db.execute(text("SELECT status FROM v82_gang_vehicle_keys WHERE id=:id"),
            {"id":key_id}).scalar_one()
        booking=db.execute(text("SELECT status FROM v82_gang_fleet_bookings WHERE id=:id"),
            {"id":booking_id}).scalar_one()
    assert key=="revoked"
    assert booking=="revoked"
    denied=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert denied.status_code in (403,404,409)


def test_gang_member_voluntary_leave_revokes_active_delegated_vehicle_lease():
    owner_id,owner,driver_id,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    left=client.post("/v80/gangs/leave",headers=driver,json={
        "reason":"مغادرة العصابة بطلب شخصي من السائق"})
    assert left.status_code==200,left.text
    assert left.json()["revoked_driver_leases"]==1
    denied=client.post(f"/vehicles/{vehicle_id}/state",headers=driver,json={
        "lease_token":spawned.json()["lease_token"],"x":2.0,"y":0.5,"z":1.0,"speed":0})
    assert denied.status_code==409
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        lease=db.execute(text("SELECT status FROM v83_gang_driver_leases WHERE booking_id=:booking"),
            {"booking":booking_id}).mappings().one()
        assert vehicle.owner_account_id==owner_id
        assert vehicle.stored is True and vehicle.locked is True and vehicle.lease_token is None
        assert lease["status"]=="revoked"


def test_owner_cannot_be_displaced_and_legal_title_never_changes():
    owner_id,owner,_,driver,vehicle_id,_=setup()
    owner_spawn=client.post(f"/vehicles/{vehicle_id}/spawn",headers=owner,json={})
    assert owner_spawn.status_code==200,owner_spawn.text
    assert client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={}).status_code==409
    with SessionLocal() as db:
        row=db.get(OwnedVehicle,vehicle_id)
        assert row.owner_account_id==owner_id

def test_non_owner_without_confirmed_booking_cannot_spawn_contributed_vehicle():
    owner_id,owner,driver_id,driver,vehicle_id,_=setup()
    with SessionLocal() as db:
        db.execute(text("UPDATE v82_gang_fleet_bookings SET status='released' WHERE vehicle_id=:vehicle"),
            {"vehicle":vehicle_id});db.commit()
    denied=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert denied.status_code==404

def test_delegated_driver_can_lock_with_lease_but_cannot_use_owner_only_controls():
    _,owner,_,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    token=spawned.json()["lease_token"]
    locked=client.patch(f"/vehicles/{vehicle_id}/lock",headers=driver,
        json={"locked":True,"lease_token":token})
    assert locked.status_code==200,locked.text
    denied=client.patch(f"/vehicles/{vehicle_id}/lock",headers=driver,json={"locked":False})
    assert denied.status_code==403
    # Delegated authorization is not title or finance permission.
    assert client.post(f"/vehicles/{vehicle_id}/service",headers=driver,json={"action":"repair"}).status_code in (403,404)

def test_v82_owner_key_revocation_ends_live_shared_driving_lease():
    _,owner,driver_id,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        key=db.execute(text("""SELECT id FROM v82_gang_vehicle_keys
            WHERE vehicle_id=:vehicle AND grantee_id=:driver AND status='active'"""),
            {"vehicle":vehicle_id,"driver":driver_id}).mappings().first()
    assert key
    revoked=client.post("/v82/gangs/fleet/access/revoke",headers=owner,
        json={"key_id":key["id"],"reason":"إلغاء مفتاح القيادة من المالك"})
    assert revoked.status_code==200,revoked.text
    with SessionLocal() as db:
        row=db.get(OwnedVehicle,vehicle_id)
        assert row.stored is True and row.lease_token is None
        lease=db.execute(text("""SELECT status FROM v83_gang_driver_leases
            WHERE vehicle_id=:vehicle ORDER BY id DESC LIMIT 1"""),{"vehicle":vehicle_id}).mappings().first()
        assert lease["status"]=="revoked"
    assert client.post(f"/vehicles/{vehicle_id}/state",headers=driver,
        json={"lease_token":spawned.json()["lease_token"],"x":4.0,"y":0.55,"z":1.0,"speed":0}).status_code==409

def test_driver_lease_token_is_hashed_and_never_persisted_in_plain_text():
    _,_,_,driver,vehicle_id,_=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    token=spawned.json()["lease_token"]
    with SessionLocal() as db:
        lease=db.execute(text("SELECT lease_token_hash FROM v83_gang_driver_leases WHERE vehicle_id=:vehicle"),
            {"vehicle":vehicle_id}).mappings().first()
        assert lease and lease["lease_token_hash"] != token
        assert len(lease["lease_token_hash"])==64

def test_confirmed_and_active_dispatch_vehicle_appears_in_driver_garage_list():
    _,_,_,driver,vehicle_id,_=setup()
    listed=client.get("/vehicles/mine",headers=driver)
    assert listed.status_code==200,listed.text
    item=next((x for x in listed.json() if int(x["id"])==vehicle_id),None)
    assert item is not None and item["shared_driver"] is True
    assert item["dispatch_status"]=="handover_confirmed"
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    listed=client.get("/vehicles/mine",headers=driver)
    item=next((x for x in listed.json() if int(x["id"])==vehicle_id),None)
    assert item is not None and item["dispatch_status"]=="active_driving"

def test_owner_can_release_active_booking_and_end_driver_lease():
    _,owner,_,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    released=client.post("/v82/gangs/fleet/release",headers=owner,
        json={"booking_id":booking_id,"reason":"المالك أنهى تفويض قيادة العصابة"})
    assert released.status_code==200,released.text
    with SessionLocal() as db:
        row=db.get(OwnedVehicle,vehicle_id)
        assert row.stored is True and row.lease_token is None
    assert client.post(f"/vehicles/{vehicle_id}/state",headers=driver,
        json={"lease_token":spawned.json()["lease_token"],"x":4.0,"y":0.55,"z":1.0,"speed":0}).status_code==409


def test_shared_driver_lease_is_server_scoped_but_owner_can_revoke_after_migration():
    owner_id, owner, driver_id, driver, vehicle_id, booking_id = setup()
    spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=driver, json={})
    assert spawned.status_code == 200, spawned.text
    token = spawned.json()["lease_token"]
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id":driver_id})
        db.commit()
    denied = client.post(f"/vehicles/{vehicle_id}/state", headers=driver,
        json={"lease_token":token,"x":1.0,"y":0.5,"z":1.0,"speed":0})
    assert denied.status_code == 404
    active = client.get("/v83/gangs/fleet/driver/active", headers=owner,
        params={"vehicle_id":vehicle_id})
    assert active.status_code == 200, active.text
    assert int(active.json()["driver_id"]) == driver_id
    revoked = client.post("/v83/gangs/fleet/driver/revoke", headers=owner,
        json={"vehicle_id":vehicle_id,"reason":"driver moved to another server"})
    assert revoked.status_code == 200, revoked.text
    with SessionLocal() as db:
        row = db.get(OwnedVehicle, vehicle_id)
        assert row.owner_account_id == owner_id and row.stored is True
        assert row.lease_token is None and row.locked is True



def test_vehicle_spawn_retries_recover_same_lease_without_storing_plain_token():
    _, _, driver_id, driver, vehicle_id, _ = setup()
    payload = {"request_id": "e" * 32}
    first = client.post(f"/vehicles/{vehicle_id}/spawn", headers=driver, json=payload)
    assert first.status_code == 200, first.text
    first_token = first.json()["lease_token"]
    assert len(first_token) == 48
    retry = client.post(f"/vehicles/{vehicle_id}/spawn", headers=driver, json=payload)
    assert retry.status_code == 200, retry.text
    assert retry.json()["duplicate"] is True
    assert retry.json()["lease_token"] == first_token
    mismatch = client.post(f"/vehicles/{vehicle_id}/spawn", headers=driver,
        json=dict(payload, x=0.25))
    assert mismatch.status_code == 409
    with SessionLocal() as db:
        row = db.get(OwnedVehicle, vehicle_id)
        assert row.lease_token == first_token and row.stored is False
        saved = db.execute(text("""SELECT response_json FROM vehicle_action_requests
            WHERE vehicle_id=:vehicle AND actor_id=:actor AND request_id=:request"""),
            {"vehicle": vehicle_id, "actor": driver_id, "request": "e" * 32}).mappings().first()
        assert saved is not None
        assert first_token not in (saved["response_json"] or "")



def test_vehicle_repair_payment_is_idempotent_across_retries():
    owner_id, owner, _, _, vehicle_id, _ = setup()
    spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=owner, json={})
    assert spawned.status_code == 200, spawned.text
    with SessionLocal() as db:
        row = db.get(OwnedVehicle, vehicle_id)
        row.health = 700
        profile = db.get(Profile, owner_id)
        cash_before = profile.cash
        db.commit()
    payload = {"action": "repair", "request_id": "f" * 32}
    first = client.post(f"/vehicles/{vehicle_id}/service", headers=owner, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["cost"] == 600 and first.json()["health"] == 1000
    retry = client.post(f"/vehicles/{vehicle_id}/service", headers=owner, json=payload)
    assert retry.status_code == 200 and retry.json()["duplicate"] is True
    assert retry.json()["cost"] == first.json()["cost"]
    mismatch = client.post(f"/vehicles/{vehicle_id}/service", headers=owner,
        json={"action": "refuel", "request_id": "f" * 32})
    assert mismatch.status_code == 409
    with SessionLocal() as db:
        assert db.get(Profile, owner_id).cash == cash_before - 600
        assert db.get(OwnedVehicle, vehicle_id).health == 1000
        count = db.execute(text("""SELECT COUNT(*) FROM wallet_transactions
            WHERE account_id=:actor AND kind='vehicle_service'"""), {"actor": owner_id}).scalar_one()
        assert count == 1


def test_driver_revoke_locks_vehicle_before_active_lease_row():
    source = (Path(__file__).resolve().parents[1] / "app/v83_gang_vehicle_driving.py").read_text(encoding="utf-8")
    start = source.index("def v83_revoke_driver(")
    end = source.find("\n    @app.", start + 10)
    section = source[start:end]
    vehicle_lock = section.index('lock_suffix = " FOR UPDATE OF v,f"')
    lease_lock = section.index('lease_lock_suffix = " FOR UPDATE"')
    lease_query = section.index('SELECT * FROM v83_gang_driver_leases')
    assert vehicle_lock < lease_lock < lease_query
    assert '""" + lease_lock_suffix' in section


def test_active_driver_expiry_check_locks_vehicle_and_lease_before_closing():
    source = (Path(__file__).resolve().parents[1] / "app/v83_gang_vehicle_driving.py").read_text(encoding="utf-8")
    start = source.index("def v83_active_driver(")
    end = source.find("\n    @app.", start + 10)
    section = source[start:end]
    assert 'lock_suffix = " FOR UPDATE OF l,v"' in section
    assert '""" + lock_suffix' in section
    assert section.index("lock_suffix") < section.index("close_shared_vehicle_lease")


def test_vehicle_service_rejects_corrupt_health_without_charging():
    for index, invalid_health in enumerate((1201, -1, 450.5), start=1):
        owner_id, owner, _, _, vehicle_id, _ = setup()
        spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=owner, json={})
        assert spawned.status_code == 200, spawned.text
        with SessionLocal() as db:
            row = db.get(OwnedVehicle, vehicle_id)
            row.health = invalid_health
            profile = db.get(Profile, owner_id)
            cash_before = profile.cash
            db.commit()
        rejected = client.post(f"/vehicles/{vehicle_id}/service", headers=owner,
            json={"action":"repair"})
        assert rejected.status_code == 409, rejected.text
        with SessionLocal() as db:
            assert db.get(Profile, owner_id).cash == cash_before
            assert db.get(OwnedVehicle, vehicle_id).health == invalid_health
            count = db.execute(text("""SELECT COUNT(*) FROM wallet_transactions
                WHERE account_id=:actor AND kind='vehicle_service'"""), {"actor":owner_id}).scalar_one()
            assert count == 0


def test_vehicle_service_rejects_stored_vehicle_before_wallet_mutation():
    owner_id, owner, _, _, vehicle_id, _ = setup()
    with SessionLocal() as db:
        cash_before = db.get(Profile, owner_id).cash
    rejected = client.post(f"/vehicles/{vehicle_id}/service", headers=owner,
        json={"action":"refuel"})
    assert rejected.status_code == 400, rejected.text
    with SessionLocal() as db:
        assert db.get(Profile, owner_id).cash == cash_before
        assert db.get(OwnedVehicle, vehicle_id).fuel == 100.0


def test_vehicle_refuel_payment_is_idempotent_and_ledgered_once():
    owner_id, owner, _, _, vehicle_id, _ = setup()
    spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=owner, json={})
    assert spawned.status_code == 200, spawned.text
    with SessionLocal() as db:
        row = db.get(OwnedVehicle, vehicle_id)
        row.fuel = 60.0
        cash_before = db.get(Profile, owner_id).cash
        db.commit()
    payload = {"action":"refuel","request_id":"e" * 32}
    first = client.post(f"/vehicles/{vehicle_id}/service", headers=owner, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["cost"] == 600 and first.json()["fuel"] == 100.0
    retry = client.post(f"/vehicles/{vehicle_id}/service", headers=owner, json=payload)
    assert retry.status_code == 200 and retry.json()["duplicate"] is True
    with SessionLocal() as db:
        assert db.get(Profile, owner_id).cash == cash_before - 600
        assert db.get(OwnedVehicle, vehicle_id).fuel == 100.0
        count = db.execute(text("""SELECT COUNT(*) FROM wallet_transactions
            WHERE account_id=:actor AND kind='vehicle_service' AND reason='refuel'"""),
            {"actor":owner_id}).scalar_one()
        assert count == 1


def test_owner_can_service_vehicle_after_delegated_driver_returns_it():
    owner_id, owner, driver_id, driver, vehicle_id, booking_id = setup()
    spawned = client.post(f"/vehicles/{vehicle_id}/spawn", headers=driver, json={})
    assert spawned.status_code == 200, spawned.text
    returned = client.post(f"/vehicles/{vehicle_id}/store", headers=driver,
        json={"lease_token":spawned.json()["lease_token"]})
    assert returned.status_code == 200, returned.text
    assert returned.json()["stored"] is True
    # Delegated access never grants maintenance or wallet authority.
    denied = client.post(f"/vehicles/{vehicle_id}/service", headers=driver,
        json={"action":"repair"})
    assert denied.status_code == 404
    owner_spawn = client.post(f"/vehicles/{vehicle_id}/spawn", headers=owner, json={})
    assert owner_spawn.status_code == 200, owner_spawn.text
    with SessionLocal() as db:
        row = db.get(OwnedVehicle, vehicle_id)
        row.health = 800
        db.commit()
    repaired = client.post(f"/vehicles/{vehicle_id}/service", headers=owner,
        json={"action":"repair","request_id":"a" * 32})
    assert repaired.status_code == 200, repaired.text
    assert repaired.json()["cost"] == 400 and repaired.json()["health"] == 1000
    with SessionLocal() as db:
        assert db.get(OwnedVehicle, vehicle_id).owner_account_id == owner_id


def test_owner_insurance_claim_revokes_active_delegated_driver_once():
    _,owner,_,driver,vehicle_id,booking_id=setup()
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=driver,json={})
    assert spawned.status_code==200,spawned.text
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        vehicle.health=500
        vehicle.insurance_until=int(time.time())+7*86400
        profile=db.get(Profile,vehicle.owner_account_id)
        profile.bank=10000
        db.commit()
    payload={"action":"claim","request_id":"c"*32}
    first=client.post(f"/vehicles/{vehicle_id}/insurance",headers=owner,json=payload)
    assert first.status_code==200,first.text
    assert first.json()["health"]==1000 and first.json()["stored"] is True
    retry=client.post(f"/vehicles/{vehicle_id}/insurance",headers=owner,json=payload)
    assert retry.status_code==200 and retry.json()["duplicate"] is True
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        lease=db.execute(text("SELECT status FROM v83_gang_driver_leases WHERE booking_id=:booking"),
            {"booking":booking_id}).scalar_one()
        booking=db.execute(text("SELECT status FROM v82_gang_fleet_bookings WHERE id=:booking"),
            {"booking":booking_id}).scalar_one()
        claims=db.execute(text("""SELECT COUNT(*) FROM wallet_transactions
            WHERE account_id=:owner AND kind='vehicle_claim'"""),
            {"owner":vehicle.owner_account_id}).scalar_one()
        profile=db.get(Profile,vehicle.owner_account_id)
        assert vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until==0
        assert lease=="revoked" and booking=="revoked"
        assert int(claims)==1 and int(profile.bank)==9500


def test_vehicle_upgrade_customization_and_insurance_renewal_retry_once():
    _,owner,_,_,vehicle_id,_=setup()
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        vehicle.insurance_until=0
        profile=db.get(Profile,vehicle.owner_account_id)
        profile.bank=10000
        db.commit()
    upgrade_payload={"upgrade":"engine","request_id":"d"*32}
    upgrade=client.post(f"/vehicles/{vehicle_id}/upgrade",headers=owner,json=upgrade_payload)
    upgrade_retry=client.post(f"/vehicles/{vehicle_id}/upgrade",headers=owner,json=upgrade_payload)
    assert upgrade.status_code==200 and upgrade.json()["level"]==1,upgrade.text
    assert upgrade_retry.status_code==200 and upgrade_retry.json()["duplicate"] is True
    custom_payload={"color":"#123ABC","request_id":"e"*32}
    custom=client.patch(f"/vehicles/{vehicle_id}/customize",headers=owner,json=custom_payload)
    custom_retry=client.patch(f"/vehicles/{vehicle_id}/customize",headers=owner,json=custom_payload)
    assert custom.status_code==200 and custom.json()["cost"]==100,custom.text
    assert custom_retry.status_code==200 and custom_retry.json()["duplicate"] is True
    insurance_payload={"action":"renew","request_id":"f"*32}
    renewal=client.post(f"/vehicles/{vehicle_id}/insurance",headers=owner,json=insurance_payload)
    renewal_retry=client.post(f"/vehicles/{vehicle_id}/insurance",headers=owner,json=insurance_payload)
    assert renewal.status_code==200 and renewal.json()["cost"]==1500,renewal.text
    assert renewal_retry.status_code==200 and renewal_retry.json()["duplicate"] is True
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        profile=db.get(Profile,vehicle.owner_account_id)
        counts=db.execute(text("""SELECT kind,COUNT(*) AS n FROM wallet_transactions
            WHERE account_id=:owner AND kind IN ('vehicle_upgrade','vehicle_custom','vehicle_insurance')
            GROUP BY kind"""),{"owner":vehicle.owner_account_id}).mappings().all()
        assert vehicle.engine_level==1 and vehicle.color=="#123ABC"
        assert vehicle.insurance_until>int(time.time())
        assert int(profile.bank)==6000
        assert {row["kind"]:int(row["n"]) for row in counts}=={
            "vehicle_upgrade":1,"vehicle_custom":1,"vehicle_insurance":1}


def setup_market_vehicle():
    global _case
    _case += 1
    seller_id,seller=register(f"market-seller-{_case}@test.invalid","Market Seller")
    buyer_id,buyer=register(f"market-buyer-{_case}@test.invalid","Market Buyer")
    with SessionLocal() as db:
        vehicle=OwnedVehicle(owner_account_id=seller_id,model_id="luxury_sedan",
            display_name="Executive Sedan",plate=f"MK{_case:06d}",stored=True,
            locked=True,health=850,fuel=72.5,odometer=1250.0,lease_until=0)
        db.add(vehicle);db.flush();vehicle_id=int(vehicle.id)
        seller_wallet=db.get(Profile,seller_id);seller_wallet.bank=1200
        buyer_wallet=db.get(Profile,buyer_id);buyer_wallet.bank=10000
        db.commit()
    return seller_id,seller,buyer_id,buyer,vehicle_id


def test_used_vehicle_market_lists_filters_and_completes_atomic_idempotent_sale():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    payload={"vehicle_id":vehicle_id,"price":3000,"duration_hours":24}
    created=client.post("/vehicles/market-listings",headers=seller,json=payload)
    assert created.status_code==200,created.text
    listing_id=created.json()["listing_id"]
    duplicate_create=client.post("/vehicles/market-listings",headers=seller,json=payload)
    assert duplicate_create.status_code==200 and duplicate_create.json()["listing_id"]==listing_id
    board=client.get("/vehicles/market-listings?model_id=luxury_sedan&min_price=2500&max_price=3500",
        headers=buyer)
    assert board.status_code==200 and len(board.json())==1
    item=board.json()[0]
    assert item["id"]==listing_id and item["seller_name"]=="Market Seller"
    assert item["health"]==850 and item["fuel"]==72.5
    bought=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=buyer,json={})
    assert bought.status_code==200,bought.text
    retry=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=buyer,json={})
    assert retry.status_code==200 and retry.json()["duplicate"] is True
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        seller_wallet=db.get(Profile,seller_id);buyer_wallet=db.get(Profile,buyer_id)
        listing=db.execute(text("SELECT status,buyer_id FROM used_vehicle_listings WHERE id=:id"),
            {"id":listing_id}).mappings().one()
        ledger=db.execute(text("""SELECT kind,COUNT(*) AS n FROM wallet_transactions
            WHERE account_id IN (:seller,:buyer) AND kind IN ('used_vehicle_buy','used_vehicle_sell')
            GROUP BY kind"""),{"seller":seller_id,"buyer":buyer_id}).mappings().all()
        assert vehicle.owner_account_id==buyer_id and vehicle.stored is True and vehicle.locked is True
        assert vehicle.lease_token is None and vehicle.lease_until==0
        assert int(seller_wallet.bank)==4200 and int(buyer_wallet.bank)==7000
        assert listing["status"]=="sold" and listing["buyer_id"]==buyer_id
        assert {row["kind"]:int(row["n"]) for row in ledger}=={"used_vehicle_buy":1,"used_vehicle_sell":1}


def test_used_vehicle_market_enforces_server_scope_and_owner_cancellation():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    created=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2000,"duration_hours":24})
    assert created.status_code==200,created.text
    listing_id=created.json()["listing_id"]
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='market-other' WHERE id=:id"),{"id":buyer_id})
        db.commit()
    board=client.get("/vehicles/market-listings",headers=buyer)
    assert board.status_code==200 and board.json()==[]
    hidden=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=buyer,json={})
    assert hidden.status_code==404
    forbidden=client.post(f"/vehicles/market-listings/{listing_id}/cancel",headers=buyer,json={})
    assert forbidden.status_code==404
    cancelled=client.post(f"/vehicles/market-listings/{listing_id}/cancel",headers=seller,json={})
    assert cancelled.status_code==200 and cancelled.json()["status"]=="cancelled"


def test_used_vehicle_market_rejects_private_sale_conflicts_and_expires_old_listings():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    offer=client.post(f"/vehicles/{vehicle_id}/sale-offers",headers=seller,
        json={"buyer_account_id":buyer_id,"price":2500})
    assert offer.status_code==200,offer.text
    conflict=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2500,"duration_hours":24})
    assert conflict.status_code==409
    with SessionLocal() as db:
        db.execute(text("UPDATE vehicle_sale_offers SET status='cancelled' WHERE id=:id"),
            {"id":offer.json()["offer_id"]})
        db.commit()
    created=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2500,"duration_hours":24})
    assert created.status_code==200,created.text
    listing_id=created.json()["listing_id"]
    with SessionLocal() as db:
        db.execute(text("UPDATE used_vehicle_listings SET expires_at=:now WHERE id=:id"),
            {"now":int(time.time())-1,"id":listing_id})
        db.commit()
    expired=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=buyer,json={})
    assert expired.status_code==404
    with SessionLocal() as db:
        status=db.execute(text("SELECT status FROM used_vehicle_listings WHERE id=:id"),
            {"id":listing_id}).scalar_one()
        assert status=="expired"


def test_used_vehicle_market_routes_are_documented_and_authenticated():
    source=(Path(__file__).resolve().parents[1]/"app"/"main.py").read_text(encoding="utf-8")
    for route in ('@app.post("/vehicles/market-listings")','@app.get("/vehicles/market-listings")',
        '@app.post("/vehicles/market-listings/{listing_id}/buy")',
        '@app.post("/vehicles/market-listings/{listing_id}/cancel")'):
        assert route in source
    api=(Path(__file__).resolve().parents[2]/"scripts"/"systems"/"api_client.gd").read_text(encoding="utf-8")
    assert '"/vehicles/market-listings"' in api
    assert '"/vehicles/market-listings/%d/buy"' in api
    assert '"/vehicles/market-listings/%d/cancel"' in api



def test_used_vehicle_market_hides_cross_server_listing_and_rejects_purchase_without_mutation():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    created=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2800,"duration_hours":24})
    assert created.status_code==200,created.text
    listing_id=created.json()["listing_id"]
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"),
            {"id":buyer_id})
        db.commit()

    board=client.get("/vehicles/market-listings",headers=buyer)
    hidden=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=buyer,json={})
    assert board.status_code==200 and all(item["id"]!=listing_id for item in board.json())
    assert hidden.status_code==404
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        listing=db.execute(text("SELECT status,buyer_id FROM used_vehicle_listings WHERE id=:id"),
            {"id":listing_id}).mappings().one()
        seller_wallet=db.get(Profile,seller_id)
        assert vehicle.owner_account_id==seller_id and vehicle.stored is True
        assert listing["status"]=="open" and listing["buyer_id"] is None
        assert int(seller_wallet.bank)==1200


def test_used_market_and_auction_reject_impounded_vehicles():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO vehicle_impounds
            (vehicle_id,owner_account_id,reason,fee,released,created_at)
            VALUES(:vehicle,:owner,'Administrative hold',500,0,CURRENT_TIMESTAMP)"""),
            {"vehicle":vehicle_id,"owner":seller_id})
        db.commit()
    market=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2500,"duration_hours":24})
    assert market.status_code==409,market.text
    auction=client.post("/auction/listings",headers=seller,json={
        "item_type":"vehicle","item_id":vehicle_id,"title":"Executive Sedan",
        "start_price":2000,"buy_now_price":3000,"duration_hours":24})
    assert auction.status_code==409,auction.text


def test_private_vehicle_sale_rechecks_impound_before_transfer_and_is_retry_safe_after_completion():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    offer=client.post(f"/vehicles/{vehicle_id}/sale-offers",headers=seller,
        json={"buyer_account_id":buyer_id,"price":2500})
    assert offer.status_code==200,offer.text
    offer_id=offer.json()["offer_id"]
    seller_confirm=client.post(f"/vehicles/sale-offers/{offer_id}/confirm",headers=seller,json={})
    assert seller_confirm.status_code==200 and seller_confirm.json()["status"]=="pending"
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO vehicle_impounds
            (vehicle_id,owner_account_id,reason,fee,released,created_at)
            VALUES(:vehicle,:owner,'Impound during private sale',500,0,CURRENT_TIMESTAMP)"""),
            {"vehicle":vehicle_id,"owner":seller_id})
        db.commit()
    blocked=client.post(f"/vehicles/sale-offers/{offer_id}/confirm",headers=buyer,json={})
    assert blocked.status_code==409,blocked.text
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        seller_wallet=db.get(Profile,seller_id);buyer_wallet=db.get(Profile,buyer_id)
        assert vehicle.owner_account_id==seller_id
        assert int(seller_wallet.bank)==1200 and int(buyer_wallet.bank)==10000
        assert db.execute(text("SELECT status FROM vehicle_sale_offers WHERE id=:id"),
            {"id":offer_id}).scalar_one()=="pending"


def test_private_and_public_vehicle_sales_reject_stale_active_lease_credentials():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        vehicle.lease_token="a"*48
        vehicle.lease_until=int(time.time())+60
        db.commit()
    public=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2500,"duration_hours":24})
    assert public.status_code==409
    private=client.post(f"/vehicles/{vehicle_id}/sale-offers",headers=seller,
        json={"buyer_account_id":buyer_id,"price":2500})
    assert private.status_code==409


def test_used_vehicle_market_hides_listings_after_administrative_impound():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    created=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2500,"duration_hours":24})
    assert created.status_code==200,created.text
    listing_id=created.json()["listing_id"]
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO vehicle_impounds
            (vehicle_id,owner_account_id,reason,fee,released,created_at)
            VALUES(:vehicle,:owner,'Impounded listed car',500,0,CURRENT_TIMESTAMP)"""),
            {"vehicle":vehicle_id,"owner":seller_id})
        db.commit()
    board=client.get("/vehicles/market-listings",headers=buyer)
    assert board.status_code==200 and board.json()==[]
    purchase=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=buyer,json={})
    assert purchase.status_code==409


def test_private_vehicle_sale_completion_is_idempotent_for_both_participants():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    offer=client.post(f"/vehicles/{vehicle_id}/sale-offers",headers=seller,
        json={"buyer_account_id":buyer_id,"price":2500})
    assert offer.status_code==200,offer.text
    offer_id=offer.json()["offer_id"]
    seller_first=client.post(f"/vehicles/sale-offers/{offer_id}/confirm",headers=seller,json={})
    assert seller_first.status_code==200 and seller_first.json()["status"]=="pending"
    buyer_first=client.post(f"/vehicles/sale-offers/{offer_id}/confirm",headers=buyer,json={})
    assert buyer_first.status_code==200 and buyer_first.json()["status"]=="completed"
    buyer_retry=client.post(f"/vehicles/sale-offers/{offer_id}/confirm",headers=buyer,json={})
    seller_retry=client.post(f"/vehicles/sale-offers/{offer_id}/confirm",headers=seller,json={})
    assert buyer_retry.status_code==200 and buyer_retry.json()["duplicate"] is True
    assert seller_retry.status_code==200 and seller_retry.json()["duplicate"] is True
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        seller_wallet=db.get(Profile,seller_id);buyer_wallet=db.get(Profile,buyer_id)
        ledger=db.execute(text("""SELECT kind,COUNT(*) AS n FROM wallet_transactions
            WHERE account_id IN (:seller,:buyer) AND kind IN ('vehicle_sale_buy','vehicle_sale_sell')
            GROUP BY kind"""),{"seller":seller_id,"buyer":buyer_id}).mappings().all()
        assert vehicle.owner_account_id==buyer_id and vehicle.stored and vehicle.locked
        assert int(seller_wallet.bank)==3700 and int(buyer_wallet.bank)==7500
        assert {row["kind"]:int(row["n"]) for row in ledger}=={
            "vehicle_sale_buy":1,"vehicle_sale_sell":1}


def test_used_market_schema_is_present_in_both_deployment_migrations():
    root=Path(__file__).resolve().parents[2]
    sqlite=(root/"backend"/"migrations"/"V19_SQLITE_FROM_V18.sql").read_text(encoding="utf-8")
    postgres=(root/"backend"/"migrations"/"V19_POSTGRES_FROM_V18.sql").read_text(encoding="utf-8")
    schema=(root/"backend"/"sql"/"schema_postgresql.sql").read_text(encoding="utf-8")
    for content in (sqlite,postgres,schema):
        assert "CREATE TABLE IF NOT EXISTS used_vehicle_listings" in content
        assert "buyer_id" in content
        assert "ix_used_vehicle_listings_expires_at" in content


def test_used_vehicle_market_rejects_self_purchase_and_insufficient_funds_without_mutation():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    created=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":12000,"duration_hours":24})
    assert created.status_code==200,created.text
    listing_id=created.json()["listing_id"]
    self_buy=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=seller,json={})
    assert self_buy.status_code==400
    insufficient=client.post(f"/vehicles/market-listings/{listing_id}/buy",headers=buyer,json={})
    assert insufficient.status_code==400
    with SessionLocal() as db:
        vehicle=db.get(OwnedVehicle,vehicle_id)
        seller_wallet=db.get(Profile,seller_id);buyer_wallet=db.get(Profile,buyer_id)
        listing=db.execute(text("SELECT status,buyer_id FROM used_vehicle_listings WHERE id=:id"),
            {"id":listing_id}).mappings().one()
        ledger=db.execute(text("""SELECT COUNT(*) FROM wallet_transactions
            WHERE account_id IN (:seller,:buyer) AND kind IN ('used_vehicle_buy','used_vehicle_sell')"""),
            {"seller":seller_id,"buyer":buyer_id}).scalar_one()
        assert vehicle.owner_account_id==seller_id and vehicle.stored is True
        assert int(seller_wallet.bank)==1200 and int(buyer_wallet.bank)==10000
        assert listing["status"]=="open" and listing["buyer_id"] is None
        assert int(ledger)==0


def test_used_market_routes_are_unique_and_keep_consistent_vehicle_listing_lock_order():
    source=(Path(__file__).resolve().parents[1]/"app"/"main.py").read_text(encoding="utf-8")
    for route in (
        '@app.post("/vehicles/market-listings")',
        '@app.get("/vehicles/market-listings")',
        '@app.post("/vehicles/market-listings/{listing_id}/buy")',
        '@app.post("/vehicles/market-listings/{listing_id}/cancel")',
    ):
        assert source.count(route)==1,route
    create=source[source.index("def create_used_vehicle_listing("):source.index('@app.get("/vehicles/market-listings")')]
    buy=source[source.index("def buy_used_vehicle_listing("):source.index('@app.post("/vehicles/market-listings/{listing_id}/cancel")')]
    assert "OwnedVehicle.id==data.vehicle_id).with_for_update()" in create
    assert '.where(UsedVehicleListing.vehicle_id==vehicle.id,UsedVehicleListing.status=="open"' in create
    assert ".with_for_update()" not in create[create.index("active=db.scalar"):create.index("if impound or auction")]
    assert "UsedVehicleListing.id==listing_id).with_for_update()" in buy
    assert "OwnedVehicle.id==listing.vehicle_id).with_for_update()" in buy
    assert buy.index("UsedVehicleListing.id==listing_id).with_for_update()") < buy.index("OwnedVehicle.id==listing.vehicle_id).with_for_update()")


def test_private_sale_wallets_are_locked_once_in_stable_account_order():
    source=(Path(__file__).resolve().parents[1]/"app"/"main.py").read_text(encoding="utf-8")
    start=source.index("def confirm_vehicle_sale_offer(")
    end=source.index('@app.post("/vehicles/sale-offers/{offer_id}/cancel")',start)
    confirm=source[start:end]
    assert "_lock_auction_profiles(db,[offer.seller_id,offer.buyer_id])" in confirm
    assert "select(Profile).where(Profile.account_id==offer.seller_id).with_for_update()" not in confirm
    assert "select(Profile).where(Profile.account_id==offer.buyer_id).with_for_update()" not in confirm


def test_public_and_private_sale_reservations_block_vehicle_spawn_until_cancelled():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    public=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2400,"duration_hours":24})
    assert public.status_code==200,public.text
    blocked_public=client.post(f"/vehicles/{vehicle_id}/spawn",headers=seller,json={})
    assert blocked_public.status_code==409
    cancelled=client.post(f"/vehicles/market-listings/{public.json()['listing_id']}/cancel",
        headers=seller,json={})
    assert cancelled.status_code==200
    spawned=client.post(f"/vehicles/{vehicle_id}/spawn",headers=seller,json={})
    assert spawned.status_code==200,spawned.text
    stored=client.post(f"/vehicles/{vehicle_id}/store",headers=seller,
        json={"lease_token":spawned.json()["lease_token"]})
    assert stored.status_code==200,stored.text
    private=client.post(f"/vehicles/{vehicle_id}/sale-offers",headers=seller,
        json={"buyer_account_id":buyer_id,"price":2400})
    assert private.status_code==200,private.text
    blocked_private=client.post(f"/vehicles/{vehicle_id}/spawn",headers=seller,json={})
    assert blocked_private.status_code==409
    cancel_offer=client.post(f"/vehicles/sale-offers/{private.json()['offer_id']}/cancel",
        headers=seller,json={})
    assert cancel_offer.status_code==200
    spawned_again=client.post(f"/vehicles/{vehicle_id}/spawn",headers=seller,json={})
    assert spawned_again.status_code==200,spawned_again.text

def test_vehicle_maintenance_rejects_public_and_private_sale_reservations():
    seller_id,seller,buyer_id,buyer,vehicle_id=setup_market_vehicle()
    public=client.post("/vehicles/market-listings",headers=seller,json={
        "vehicle_id":vehicle_id,"price":2600,"duration_hours":24})
    assert public.status_code==200,public.text
    upgrade=client.post(f"/vehicles/{vehicle_id}/upgrade",headers=seller,json={
        "upgrade":"engine","request_id":"1"*32})
    customize=client.patch(f"/vehicles/{vehicle_id}/customize",headers=seller,json={
        "color":"#123456","request_id":"2"*32})
    renew=client.post(f"/vehicles/{vehicle_id}/insurance",headers=seller,json={
        "action":"renew","request_id":"3"*32})
    claim=client.post(f"/vehicles/{vehicle_id}/insurance",headers=seller,json={
        "action":"claim","request_id":"4"*32})
    assert [upgrade.status_code,customize.status_code,renew.status_code,claim.status_code]==[409,409,409,409]
    cancelled=client.post(f"/vehicles/market-listings/{public.json()['listing_id']}/cancel",
        headers=seller,json={})
    assert cancelled.status_code==200
    private=client.post(f"/vehicles/{vehicle_id}/sale-offers",headers=seller,json={
        "buyer_account_id":buyer_id,"price":2600})
    assert private.status_code==200,private.text
    blocked_upgrade=client.post(f"/vehicles/{vehicle_id}/upgrade",headers=seller,json={
        "upgrade":"engine","request_id":"5"*32})
    blocked_custom=client.patch(f"/vehicles/{vehicle_id}/customize",headers=seller,json={
        "color":"#654321","request_id":"6"*32})
    assert blocked_upgrade.status_code==409 and blocked_custom.status_code==409
