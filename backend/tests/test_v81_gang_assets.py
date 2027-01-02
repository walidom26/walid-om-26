"""V81 regression tests for treasury-backed stock, custody and gang fleet registry."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v81_assets.db")
os.environ["JWT_SECRET"] = "test-only-v81-gang-assets-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, OwnedVehicle
import app.main as main_module

main_module._AUTH_WINDOWS["/auth/register"] = (100, 3600)
client = TestClient(app)
_case = 0


def register(email, name):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def setup_gang():
    global _case
    _case += 1
    suffix = str(_case)
    leader_id, leader = register(f"v81-leader-{suffix}@test.invalid", "V81 Leader")
    created = client.post("/v24/gangs", headers=leader, json={
        "name": f"V81 Asset Gang {suffix}", "tag": f"A{_case:03d}"
    })
    assert created.status_code == 200, created.text
    gang_id = int(created.json()["gang_id"])
    member_id, member = register(f"v81-member-{suffix}@test.invalid", "V81 Member")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:member,'member',:now,1)"""),
            {"gang": gang_id, "member": member_id, "now": int(time.time())})
        db.execute(text("""INSERT INTO v73_gang_economy
            (gang_id,cash,diamonds,influence,updated_at)
            VALUES(:gang,100000,1000,1000,:now)
            ON CONFLICT(gang_id) DO UPDATE SET cash=100000,diamonds=1000,
                influence=1000,updated_at=:now"""),
            {"gang": gang_id, "now": int(time.time())})
        db.commit()
    return gang_id, leader_id, leader, member_id, member


def create_vehicle(owner_id, plate):
    with SessionLocal() as db:
        vehicle = OwnedVehicle(owner_account_id=owner_id, model_id="sedan_executive",
            display_name="Executive Sedan", plate=plate, stored=True, health=1000,
            fuel=100.0, lease_until=0)
        db.add(vehicle)
        db.commit()
        return int(vehicle.id)


def test_treasury_purchase_storage_transfer_issue_return_and_reclaim():
    _, _, leader, member_id, member = setup_gang()
    purchased = client.post("/v81/gangs/store/purchase", headers=leader,
        json={"item_key": "ammo_bundle", "quantity": 4})
    assert purchased.status_code == 200, purchased.text
    assert purchased.json()["charged"]["cash"] == 2000

    moved = client.post("/v81/gangs/storage/transfer", headers=leader, json={
        "item_key": "ammo_bundle", "quantity": 3, "source": "vault",
        "destination": "armory", "reason": "نقل ذخيرة إلى مخزن التسليح"
    })
    assert moved.status_code == 200, moved.text
    issued = client.post("/v81/gangs/storage/issue", headers=leader, json={
        "item_key": "ammo_bundle", "quantity": 2, "account_id": member_id,
        "location": "armory", "reason": "تسليم عهدة تدريب ميداني"
    })
    assert issued.status_code == 200, issued.text
    returned = client.post("/v81/gangs/storage/return", headers=member, json={
        "item_key": "ammo_bundle", "quantity": 1, "reason": "إرجاع جزء غير مستخدم"
    })
    assert returned.status_code == 200, returned.text
    reclaimed = client.post("/v81/gangs/storage/reclaim", headers=leader, json={
        "item_key": "ammo_bundle", "quantity": 1, "account_id": member_id,
        "reason": "استرجاع عهدة بعد نهاية المهمة"
    })
    assert reclaimed.status_code == 200, reclaimed.text

    assets = client.get("/v81/gangs/assets", headers=leader)
    assert assets.status_code == 200
    stock = {(x["item_key"], x["location"]): x["quantity"] for x in assets.json()["storage"]}
    assert stock[("ammo_bundle", "vault")] == 3
    assert stock[("ammo_bundle", "armory")] == 1
    custody = assets.json()["custody"]
    assert not [x for x in custody if x["account_id"] == member_id and x["quantity"] > 0]
    with SessionLocal() as db:
        legacy_total = db.execute(text("""SELECT quantity FROM v73_gang_inventory
            WHERE item_key='ammo_bundle' AND gang_id=:gang"""),
            {"gang": assets.json()["gang_id"]}).scalar_one()
    assert legacy_total == 4
    events = client.get("/v81/gangs/assets/movements", headers=leader).json()["events"]
    assert [x["action"] for x in events[:4]] == [
        "custody_reclaimed", "returned_by_member", "issued_to_member", "location_transfer"
    ]


def test_store_purchase_retry_is_idempotent_and_key_cannot_change_purchase():
    gang_id, leader_id, leader, _, _ = setup_gang()
    request_id = "c" * 32
    payload = {"item_key": "ammo_bundle", "quantity": 3, "request_id": request_id}
    first = client.post("/v81/gangs/store/purchase", headers=leader, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["duplicate"] is False
    retry = client.post("/v81/gangs/store/purchase", headers=leader, json=payload)
    assert retry.status_code == 200, retry.text
    assert retry.json()["duplicate"] is True
    assert retry.json()["charged"] == first.json()["charged"]
    mismatch = client.post("/v81/gangs/store/purchase", headers=leader,
        json={"item_key": "ammo_bundle", "quantity": 4, "request_id": request_id})
    assert mismatch.status_code == 409
    with SessionLocal() as db:
        economy = db.execute(text("""SELECT cash FROM v73_gang_economy WHERE gang_id=:gang"""),
            {"gang": gang_id}).scalar_one()
        stock = db.execute(text("""SELECT quantity FROM v81_storage_balances
            WHERE gang_id=:gang AND item_key='ammo_bundle' AND location='vault'"""),
            {"gang": gang_id}).scalar_one()
        requests = db.execute(text("""SELECT COUNT(*) FROM v81_purchase_requests
            WHERE gang_id=:gang AND actor_id=:actor AND request_id=:request"""),
            {"gang": gang_id, "actor": leader_id, "request": request_id}).scalar_one()
        ledger = db.execute(text("""SELECT COUNT(*) FROM v73_gang_ledger
            WHERE gang_id=:gang AND account_id=:actor AND reason='V81 store:ammo_bundle'"""),
            {"gang": gang_id, "actor": leader_id}).scalar_one()
    assert int(economy) == 98500
    assert int(stock) == 3
    assert int(requests) == 1
    assert int(ledger) == 1


def test_storage_movements_are_idempotent_across_network_retries():
    gang_id, _, leader, member_id, member = setup_gang()
    bought = client.post("/v81/gangs/store/purchase", headers=leader,
        json={"item_key":"ammo_bundle","quantity":6})
    assert bought.status_code == 200, bought.text

    transfer = {"item_key":"ammo_bundle","quantity":4,"source":"vault",
        "destination":"armory","reason":"نقل ذخيرة للمخزن الداخلي","request_id":"a"*32}
    first_transfer = client.post("/v81/gangs/storage/transfer", headers=leader, json=transfer)
    retry_transfer = client.post("/v81/gangs/storage/transfer", headers=leader, json=transfer)
    assert first_transfer.status_code == 200, first_transfer.text
    assert retry_transfer.status_code == 200 and retry_transfer.json()["duplicate"] is True
    changed_transfer = dict(transfer, quantity=3)
    assert client.post("/v81/gangs/storage/transfer", headers=leader,
        json=changed_transfer).status_code == 409

    issue = {"item_key":"ammo_bundle","quantity":2,"account_id":member_id,
        "location":"armory","reason":"تسليم عهدة للمهمة الميدانية","request_id":"b"*32}
    first_issue = client.post("/v81/gangs/storage/issue", headers=leader, json=issue)
    retry_issue = client.post("/v81/gangs/storage/issue", headers=leader, json=issue)
    assert first_issue.status_code == 200, first_issue.text
    assert retry_issue.status_code == 200 and retry_issue.json()["duplicate"] is True

    returned = {"item_key":"ammo_bundle","quantity":1,
        "reason":"إرجاع ذخيرة غير مستعملة","request_id":"d"*32}
    first_return = client.post("/v81/gangs/storage/return", headers=member, json=returned)
    retry_return = client.post("/v81/gangs/storage/return", headers=member, json=returned)
    assert first_return.status_code == 200, first_return.text
    assert retry_return.status_code == 200 and retry_return.json()["duplicate"] is True

    reclaim = {"account_id":member_id,"item_key":"ammo_bundle","quantity":1,
        "reason":"استرجاع عهدة بعد نهاية المهمة","request_id":"e"*32}
    first_reclaim = client.post("/v81/gangs/storage/reclaim", headers=leader, json=reclaim)
    retry_reclaim = client.post("/v81/gangs/storage/reclaim", headers=leader, json=reclaim)
    assert first_reclaim.status_code == 200, first_reclaim.text
    assert retry_reclaim.status_code == 200 and retry_reclaim.json()["duplicate"] is True

    assets = client.get("/v81/gangs/assets", headers=leader).json()
    stock = {(x["item_key"],x["location"]):x["quantity"] for x in assets["storage"]}
    assert stock[("ammo_bundle","vault")] == 4
    assert stock[("ammo_bundle","armory")] == 2
    assert not [x for x in assets["custody"] if x["account_id"] == member_id]
    events = client.get("/v81/gangs/assets/movements", headers=leader).json()["events"]
    assert len([x for x in events if x["item_key"] == "ammo_bundle"]) == 5
    with SessionLocal() as db:
        requests = db.execute(text("""SELECT COUNT(*) FROM v81_asset_requests
            WHERE gang_id=:gang"""), {"gang":gang_id}).scalar_one()
    assert int(requests) == 4


def test_stock_underflow_and_rank_permissions_are_denied():
    _, _, leader, _, member = setup_gang()
    bought = client.post("/v81/gangs/store/purchase", headers=leader,
        json={"item_key": "gang_outfit", "quantity": 1})
    assert bought.status_code == 200
    overdraw = client.post("/v81/gangs/storage/transfer", headers=leader, json={
        "item_key": "gang_outfit", "quantity": 2, "source": "vault",
        "destination": "armory", "reason": "محاولة نقل كمية غير متوفرة"
    })
    assert overdraw.status_code == 409
    member_purchase = client.post("/v81/gangs/store/purchase", headers=member,
        json={"item_key": "gang_outfit", "quantity": 1})
    assert member_purchase.status_code == 403
    member_transfer = client.post("/v81/gangs/storage/transfer", headers=member, json={
        "item_key": "gang_outfit", "quantity": 1, "source": "vault",
        "destination": "armory", "reason": "محاولة تجاوز صلاحيات القيادة"
    })
    assert member_transfer.status_code == 403
    old_route = client.post("/v73/gangs/store/purchase", headers=leader,
        json={"item_key": "gang_outfit", "quantity": 1})
    assert old_route.status_code == 410


def test_gang_assets_and_contributor_vehicle_survive_leadership_transfer():
    gang_id, old_leader_id, old_leader, new_leader_id, new_leader = setup_gang()

    purchased = client.post("/v81/gangs/store/purchase", headers=old_leader,
        json={"item_key": "ammo_bundle", "quantity": 4,
              "request_id": "a"*32})
    assert purchased.status_code == 200, purchased.text
    issued = client.post("/v81/gangs/storage/issue", headers=old_leader, json={
        "item_key": "ammo_bundle", "quantity": 2, "account_id": new_leader_id,
        "location": "vault", "reason": "تسليم عهدة للقائد الجديد"
    })
    assert issued.status_code == 200, issued.text

    vehicle_id = create_vehicle(old_leader_id, "V81LT001")
    registered = client.post("/v81/gangs/fleet/register", headers=old_leader, json={
        "vehicle_id": vehicle_id, "note": "مركبة مساهمة محفوظة باسم مالكها",
        "request_id": "b"*32
    })
    assert registered.status_code == 200, registered.text

    transferred = client.post("/v80/gangs/leadership/transfer", headers=old_leader,
        json={"account_id": new_leader_id,
              "reason": "تسليم قيادة العصابة وفق اتفاق الأعضاء"})
    assert transferred.status_code == 200, transferred.text

    assets = client.get("/v81/gangs/assets", headers=new_leader)
    assert assets.status_code == 200, assets.text
    snapshot = assets.json()
    assert snapshot["gang_id"] == gang_id
    assert snapshot["treasury"]["cash"] == 98000
    assert any(x["item_key"] == "ammo_bundle" and x["location"] == "vault"
               and x["quantity"] == 2 for x in snapshot["storage"])
    assert any(x["account_id"] == new_leader_id and x["item_key"] == "ammo_bundle"
               and x["quantity"] == 2 for x in snapshot["custody"])
    assert any(x["vehicle_id"] == vehicle_id and x["contributor_id"] == old_leader_id
               for x in snapshot["fleet"])

    # The new leader can manage the gang fleet, but cannot take legal title
    # away from the member who contributed the vehicle.
    maintenance = client.post("/v81/gangs/fleet/status", headers=new_leader, json={
        "vehicle_id": vehicle_id, "status": "maintenance",
        "reason": "فحص المركبة بعد تغيير القيادة", "request_id": "c"*32
    })
    assert maintenance.status_code == 200, maintenance.text
    with SessionLocal() as db:
        vehicle_owner = db.execute(text(
            "SELECT owner_account_id FROM owned_vehicles WHERE id=:id"),
            {"id": vehicle_id}).scalar_one()
        fleet_status = db.execute(text(
            "SELECT status FROM v81_gang_fleet WHERE gang_id=:gang AND vehicle_id=:id"),
            {"gang": gang_id, "id": vehicle_id}).scalar_one()
    assert vehicle_owner == old_leader_id
    assert fleet_status == "maintenance"

    new_leader_withdrawal = client.post("/v81/gangs/fleet/withdraw", headers=new_leader,
        json={"vehicle_id": vehicle_id, "reason": "محاولة سحب مركبة عضو آخر",
              "request_id": "d"*32})
    assert new_leader_withdrawal.status_code == 404

    # The contributor retains the right to reclaim their own vehicle after
    # the leadership change; the gang never becomes its legal owner.
    contributor_withdrawal = client.post("/v81/gangs/fleet/withdraw", headers=old_leader,
        json={"vehicle_id": vehicle_id, "reason": "استرجاع المركبة من مساهمة العصابة",
              "request_id": "e"*32})
    assert contributor_withdrawal.status_code == 200, contributor_withdrawal.text
    assert contributor_withdrawal.json()["legal_owner_id"] == old_leader_id


def test_fleet_contribution_is_owner_consented_and_withdrawal_is_safe():
    _, _, leader, member_id, member = setup_gang()
    vehicle_id = create_vehicle(member_id, "V81M001")
    registration_payload = {"vehicle_id": vehicle_id, "note": "مساهمة مركبة للعصابة",
        "request_id": "f"*32}
    registered = client.post("/v81/gangs/fleet/register", headers=member, json=registration_payload)
    assert registered.status_code == 200, registered.text
    assert registered.json()["legal_owner_id"] == member_id
    registration_retry = client.post("/v81/gangs/fleet/register", headers=member, json=registration_payload)
    assert registration_retry.status_code == 200 and registration_retry.json()["duplicate"] is True
    registration_key_mismatch = client.post("/v81/gangs/fleet/register", headers=member,
        json={"vehicle_id":vehicle_id,"note":"ملاحظة مختلفة","request_id":"f"*32})
    assert registration_key_mismatch.status_code == 409

    not_owner = client.post("/v81/gangs/fleet/register", headers=leader,
        json={"vehicle_id": vehicle_id, "note": "محاولة تسجيل مركبة عضو آخر"})
    assert not_owner.status_code == 404
    duplicate = client.post("/v81/gangs/fleet/register", headers=member,
        json={"vehicle_id": vehicle_id, "note": "تسجيل مكرر للمركبة"})
    assert duplicate.status_code == 409

    maintenance_payload = {"vehicle_id": vehicle_id, "status": "maintenance",
        "reason": "إدخال المركبة إلى الصيانة الدورية", "request_id": "1"*32}
    maintenance = client.post("/v81/gangs/fleet/status", headers=leader, json=maintenance_payload)
    assert maintenance.status_code == 200
    maintenance_retry = client.post("/v81/gangs/fleet/status", headers=leader, json=maintenance_payload)
    assert maintenance_retry.status_code == 200 and maintenance_retry.json()["duplicate"] is True
    status_key_mismatch = client.post("/v81/gangs/fleet/status", headers=leader,
        json={"vehicle_id":vehicle_id,"status":"available","reason":"إعادة استخدام مفتاح الحالة",
              "request_id":"1"*32})
    assert status_key_mismatch.status_code == 409
    available = client.post("/v81/gangs/fleet/status", headers=leader,
        json={"vehicle_id": vehicle_id, "status": "available",
              "reason": "اعتماد المركبة بعد الصيانة", "request_id": "2"*32})
    assert available.status_code == 200

    with SessionLocal() as db:
        db.execute(text("UPDATE owned_vehicles SET stored=0 WHERE id=:id"), {"id": vehicle_id})
        db.commit()
    unavailable = client.post("/v81/gangs/fleet/status", headers=leader,
        json={"vehicle_id": vehicle_id, "status": "available",
              "reason": "إعادة مركبة غير موجودة بالمرآب"})
    assert unavailable.status_code == 409
    cannot_withdraw = client.post("/v81/gangs/fleet/withdraw", headers=member,
        json={"vehicle_id": vehicle_id, "reason": "سحب المركبة أثناء استخدامها"})
    assert cannot_withdraw.status_code == 409

    with SessionLocal() as db:
        db.execute(text("UPDATE owned_vehicles SET stored=1,lease_token='busy',lease_until=:until WHERE id=:id"),
            {"until": int(time.time()) + 300, "id": vehicle_id})
        db.commit()
    leased = client.post("/v81/gangs/fleet/withdraw", headers=member,
        json={"vehicle_id": vehicle_id, "reason": "سحب مركبة عليها عقد نشط"})
    assert leased.status_code == 409
    with SessionLocal() as db:
        db.execute(text("UPDATE owned_vehicles SET lease_token=NULL,lease_until=0 WHERE id=:id"),
            {"id": vehicle_id})
        db.commit()
    withdrawal_payload = {"vehicle_id": vehicle_id, "reason": "انتهاء المساهمة واسترجاع المركبة",
        "request_id": "3"*32}
    withdrawn = client.post("/v81/gangs/fleet/withdraw", headers=member, json=withdrawal_payload)
    assert withdrawn.status_code == 200
    withdrawal_retry = client.post("/v81/gangs/fleet/withdraw", headers=member, json=withdrawal_payload)
    assert withdrawal_retry.status_code == 200 and withdrawal_retry.json()["duplicate"] is True
    withdrawal_key_mismatch = client.post("/v81/gangs/fleet/withdraw", headers=member,
        json={"vehicle_id":vehicle_id,"reason":"سبب مختلف لإعادة استخدام المفتاح","request_id":"3"*32})
    assert withdrawal_key_mismatch.status_code == 409
    fleet = client.get("/v81/gangs/assets", headers=leader).json()["fleet"]
    assert fleet == []


def test_fleet_contribution_requires_stored_vehicle_and_membership():
    _, _, leader, member_id, member = setup_gang()
    vehicle_id = create_vehicle(member_id, "V81M002")
    with SessionLocal() as db:
        db.execute(text("UPDATE owned_vehicles SET stored=0 WHERE id=:id"), {"id": vehicle_id})
        db.commit()
    response = client.post("/v81/gangs/fleet/register", headers=member,
        json={"vehicle_id": vehicle_id, "note": "مساهمة مركبة في الأسطول"})
    assert response.status_code == 409
    no_gang_id, no_gang = register("v81-outsider@test.invalid", "V81 Outsider")
    blocked = client.get("/v81/gangs/assets", headers=no_gang)
    assert blocked.status_code == 403


def test_cross_server_member_assets_and_fleet_are_isolated():
    gang_id, leader_id, leader, member_id, member = setup_gang()
    vehicle_id = create_vehicle(member_id, "V81X001")
    registered = client.post("/v81/gangs/fleet/register", headers=member,
        json={"vehicle_id": vehicle_id, "note": "مساهمة قبل تغيير الخادم"})
    assert registered.status_code == 200, registered.text

    with SessionLocal() as db:
        now = int(time.time())
        db.execute(text("""INSERT INTO v81_storage_custody
            (gang_id,account_id,item_key,quantity,issued_by,issued_at,updated_at)
            VALUES(:gang,:member,'gang_outfit',1,:leader,:now,:now)"""),
            {"gang": gang_id, "member": member_id, "leader": leader_id, "now": now})
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id": member_id})
        db.commit()

    hidden = client.get("/v81/gangs/assets", headers=leader)
    assert hidden.status_code == 200, hidden.text
    assert hidden.json()["custody"] == []
    assert hidden.json()["fleet"] == []
    assert client.get("/v81/gangs/assets", headers=member).status_code == 403

    issue = client.post("/v81/gangs/storage/issue", headers=leader,
        json={"item_key":"gang_outfit","quantity":1,"account_id":member_id,
              "location":"vault","reason":"صرف عهدة لعضو من خادم آخر"})
    reclaim = client.post("/v81/gangs/storage/reclaim", headers=leader,
        json={"item_key":"gang_outfit","quantity":1,"account_id":member_id,
              "reason":"استرجاع عهدة عضو من خادم آخر"})
    status = client.post("/v81/gangs/fleet/status", headers=leader,
        json={"vehicle_id":vehicle_id,"status":"maintenance",
              "reason":"تغيير حالة مركبة من خادم آخر"})
    assert issue.status_code == 404
    assert reclaim.status_code == 404
    assert status.status_code == 404


def test_leader_can_reclaim_outstanding_custody_after_member_is_removed():
    gang_id, leader_id, leader, member_id, _member = setup_gang()
    purchased = client.post("/v81/gangs/store/purchase", headers=leader,
        json={"item_key":"ammo_bundle","quantity":3})
    assert purchased.status_code == 200, purchased.text
    issued = client.post("/v81/gangs/storage/issue", headers=leader, json={
        "item_key":"ammo_bundle","quantity":2,"account_id":member_id,
        "location":"vault","reason":"تسليم عهدة قبل انتهاء العضوية"
    })
    assert issued.status_code == 200, issued.text
    with SessionLocal() as db:
        db.execute(text("""UPDATE v24_gang_members SET active=0
            WHERE gang_id=:gang AND account_id=:member"""),
            {"gang":gang_id,"member":member_id})
        db.commit()

    reclaimed = client.post("/v81/gangs/storage/reclaim", headers=leader, json={
        "account_id":member_id,"item_key":"ammo_bundle","quantity":2,
        "reason":"استرجاع عهدة بعد إخراج العضو","request_id":"f"*32
    })
    assert reclaimed.status_code == 200, reclaimed.text
    retry = client.post("/v81/gangs/storage/reclaim", headers=leader, json={
        "account_id":member_id,"item_key":"ammo_bundle","quantity":2,
        "reason":"استرجاع عهدة بعد إخراج العضو","request_id":"f"*32
    })
    assert retry.status_code == 200 and retry.json()["duplicate"] is True
    with SessionLocal() as db:
        custody = db.execute(text("""SELECT COALESCE((SELECT quantity FROM v81_storage_custody
            WHERE gang_id=:gang AND account_id=:member AND item_key='ammo_bundle'),0)"""),
            {"gang":gang_id,"member":member_id}).scalar_one()
        vault = db.execute(text("""SELECT quantity FROM v81_storage_balances
            WHERE gang_id=:gang AND item_key='ammo_bundle' AND location='vault'"""),
            {"gang":gang_id}).scalar_one()
    assert int(custody) == 0
    assert int(vault) == 3


def test_postgresql_asset_mutations_lock_current_gang_membership_and_authority():
    source = (Path(__file__).resolve().parents[1] / "app/v81_gang_assets.py").read_text(encoding="utf-8")
    assert 'lock_clause = " FOR UPDATE OF m,g" if lock and db.get_bind().dialect.name == "postgresql" else ""' in source
    for endpoint in ["v81_purchase", "v81_transfer", "v81_issue", "v81_return",
                     "v81_reclaim", "v81_fleet_register", "v81_fleet_status"]:
        start = source.index("def " + endpoint + "(")
        end = source.find("\n    @app.", start + 10)
        if end < 0:
            end = len(source)
        assert "gang_for(db, account.id, account.server_id, lock=True)" in source[start:end], endpoint
    withdraw_start = source.index("def v81_fleet_withdraw(")
    withdraw_end = source.find("\n    @app.", withdraw_start + 10)
    assert "gang_for(db, account.id, account.server_id, lock=True, allow_inactive=True)" in source[withdraw_start:withdraw_end]
    for endpoint in ["v81_assets", "v81_movements", "v81_fleet_status_list"]:
        if "def " + endpoint + "(" not in source:
            continue
        start = source.index("def " + endpoint + "(")
        end = source.find("\n    @app.", start + 10)
        if end < 0:
            end = len(source)
        assert "lock=True" not in source[start:end], endpoint

def test_former_member_can_reclaim_own_contributed_vehicle_after_leaving():
    gang_id, _, leader, member_id, member = setup_gang()
    vehicle_id = create_vehicle(member_id, "V81EXIT01")
    registered = client.post("/v81/gangs/fleet/register", headers=member, json={
        "vehicle_id": vehicle_id, "note": "مركبة خاصة مساهمة في أسطول العصابة",
        "request_id": "9"*32
    })
    assert registered.status_code == 200, registered.text

    left = client.post("/v80/gangs/leave", headers=member, json={
        "reason": "مغادرة العصابة واسترجاع الممتلكات الخاصة"
    })
    assert left.status_code == 200, left.text
    assert client.get("/v81/gangs/assets", headers=member).status_code == 403

    reclaimed = client.post("/v81/gangs/fleet/withdraw", headers=member, json={
        "vehicle_id": vehicle_id, "reason": "استرجاع مركبتي بعد مغادرة العصابة",
        "request_id": "a"*32
    })
    assert reclaimed.status_code == 200, reclaimed.text
    assert reclaimed.json()["legal_owner_id"] == member_id
    retry = client.post("/v81/gangs/fleet/withdraw", headers=member, json={
        "vehicle_id": vehicle_id, "reason": "استرجاع مركبتي بعد مغادرة العصابة",
        "request_id": "a"*32
    })
    assert retry.status_code == 200 and retry.json()["duplicate"] is True

    with SessionLocal() as db:
        fleet = db.execute(text("""SELECT status,withdrawn_at FROM v81_gang_fleet
            WHERE gang_id=:gang AND vehicle_id=:vehicle"""),
            {"gang": gang_id, "vehicle": vehicle_id}).mappings().one()
        owner = db.execute(text("SELECT owner_account_id FROM owned_vehicles WHERE id=:id"),
            {"id": vehicle_id}).scalar_one()
        event = db.execute(text("""SELECT action,actor_id FROM v81_asset_movements
            WHERE gang_id=:gang AND item_key=:item ORDER BY id DESC LIMIT 1"""),
            {"gang": gang_id, "item": "vehicle:" + str(vehicle_id)}).mappings().one()
    assert fleet["status"] == "withdrawn" and fleet["withdrawn_at"] is not None
    assert owner == member_id
    assert event["action"] == "fleet_withdrawal" and event["actor_id"] == member_id
