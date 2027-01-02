import os, tempfile

fd, dbpath = tempfile.mkstemp(suffix=".db")
os.close(fd)
os.environ["DATABASE_URL"] = "sqlite:///" + dbpath
os.environ["JWT_SECRET"] = "test-secret-army-operations-v95"

from fastapi.testclient import TestClient
from sqlalchemy import select, update, func
from app.main import app, SessionLocal, Base, Account, Profile, FactionMembership, FactionMemberUnit, V23FactionTraining, V23ArmyOperation, V23ArmyEquipmentLease, V23FactionStock, FactionVehicleLease

client = TestClient(app)

def register(email, name):
    response = client.post("/auth/register", json={"email": email, "password": "StrongPass123!", "display_name": name})
    assert response.status_code == 200, response.text
    return response.json()["access_token"], response.json()["account_id"]

def headers(token):
    return {"Authorization": "Bearer " + token}

leader, leader_id = register("army-ops-leader@example.com", "ArmyOpsLeader")
member, member_id = register("army-ops-member@example.com", "ArmyOpsMember")
commander, commander_id = register("army-ops-commander@example.com", "ArmyOpsCommander")
outsider, outsider_id = register("army-ops-outsider@example.com", "ArmyOpsOutsider")
foreign_commander, foreign_commander_id = register("army-ops-foreign-commander@example.com", "ForeignArmyCommander")
with SessionLocal() as db:
    foreign_account = db.get(Account, foreign_commander_id)
    foreign_account.server_id = "server-2"
    foreign_profile = db.scalar(select(Profile).where(Profile.account_id == foreign_commander_id))
    foreign_profile.faction = "army"
    db.add(FactionMembership(account_id=foreign_commander_id, faction_id="army", rank=11, on_duty=True))
    db.add(FactionMemberUnit(account_id=foreign_commander_id, unit_id="general"))
    db.commit()

with SessionLocal() as db:
    for account_id, rank, unit_id in [
        (leader_id, 2, "base_security"),
        (member_id, 2, "base_security"),
        (commander_id, 11, "general"),
    ]:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        profile.faction = "army"
        db.add(FactionMembership(account_id=account_id, faction_id="army", rank=rank, on_duty=True))
        db.add(FactionMemberUnit(account_id=account_id, unit_id=unit_id))
    db.commit()

# Army equipment returns are bound to the member's own active lease; stock cannot be inflated.
stock = client.get("/v23/army/armory", headers=headers(commander))
assert stock.status_code == 200, stock.text
initial_radio_stock = next(item["quantity"] for item in stock.json()["items"] if item["item_id"] == "radio")
assert client.post("/v23/army/armory", headers=headers(leader), json={"item_id":"radio","quantity":1,"action":"issue"}).status_code == 403
assert client.post("/v23/army/armory", headers=headers(leader), json={"item_id":"radio","quantity":1,"action":"return"}).status_code == 409
issued = client.post("/v23/army/armory", headers=headers(commander), json={"item_id":"radio","quantity":3,"action":"issue"})
assert issued.status_code == 200 and issued.json()["issued_quantity"] == 3, issued.text
assert issued.json()["quantity"] == initial_radio_stock - 3
assert client.post("/v23/army/armory", headers=headers(leader), json={"item_id":"radio","quantity":1,"action":"return"}).status_code == 409
assert client.post("/v23/army/armory", headers=headers(commander), json={"item_id":"radio","quantity":1,"action":"issue"}).status_code == 409
assert client.post("/v23/army/armory", headers=headers(commander), json={"item_id":"radio","quantity":4,"action":"return"}).status_code == 409
partial_return = client.post("/v23/army/armory", headers=headers(commander), json={"item_id":"radio","quantity":2,"action":"return"})
assert partial_return.status_code == 200 and partial_return.json()["issued_quantity"] == 1
full_return = client.post("/v23/army/armory", headers=headers(commander), json={"item_id":"radio","quantity":1,"action":"return"})
assert full_return.status_code == 200 and full_return.json()["lease_active"] is False
assert full_return.json()["quantity"] == initial_radio_stock
assert client.post("/v23/army/armory", headers=headers(commander), json={"item_id":"radio","quantity":1,"action":"return"}).status_code == 409
with SessionLocal() as db:
    lease = db.scalar(select(V23ArmyEquipmentLease).where(
        V23ArmyEquipmentLease.account_id == commander_id,
        V23ArmyEquipmentLease.item_id == "radio",
    ))
    assert lease is not None and lease.active is False and lease.quantity == 0

# Ending duty automatically returns Army equipment and any active faction vehicle.
with SessionLocal() as db:
    db.add(V23FactionTraining(account_id=commander_id, faction_id="army", course_id="army_basic", score=3, passed=True))
    db.commit()
reissued = client.post("/v23/army/armory", headers=headers(commander), json={"item_id":"radio","quantity":2,"action":"issue"})
assert reissued.status_code == 200, reissued.text
vehicle_checkout = client.post("/v27/factions/vehicles/checkout", headers=headers(commander), json={"model_id":"army_suv"})
assert vehicle_checkout.status_code == 200, vehicle_checkout.text
duty_end = client.post("/v27/factions/duty/end", headers=headers(commander))
assert duty_end.status_code == 200, duty_end.text
assert duty_end.json()["equipment_returned"] == 1
assert duty_end.json()["vehicle_returned"] is True
assert "army_suv" in duty_end.json()["returned_vehicles"]
with SessionLocal() as db:
    lease = db.scalar(select(V23ArmyEquipmentLease).where(
        V23ArmyEquipmentLease.account_id == commander_id,
        V23ArmyEquipmentLease.item_id == "radio",
    ))
    assert lease is not None and lease.active is False and lease.quantity == 0
    vehicle_lease = db.scalar(select(FactionVehicleLease).where(
        FactionVehicleLease.lease_token == vehicle_checkout.json()["lease_token"]
    ))
    assert vehicle_lease is not None and vehicle_lease.active is False
    fleet_returns = Base.metadata.tables.get("v57_fleet_returns")
    assert fleet_returns is not None
    recorded_return = db.execute(select(fleet_returns).where(fleet_returns.c.lease_id == vehicle_lease.id)).mappings().first()
    assert recorded_return is not None
    assert recorded_return["account_id"] == commander_id
    assert recorded_return["faction_id"] == "army"
    assert recorded_return["model_id"] == "army_suv"
    assert recorded_return["condition"] == "good"
    assert recorded_return["fuel_percent"] == 100
    assert "automatic_return_at_duty_end" in recorded_return["damage_note"]
    radio_stock = db.scalar(select(V23FactionStock).where(V23FactionStock.faction_id == "army", V23FactionStock.item_id == "radio"))
    assert radio_stock is not None and radio_stock.quantity == initial_radio_stock
restarted_duty = client.post("/v27/factions/duty/start", headers=headers(commander))
assert restarted_duty.status_code == 200, restarted_duty.text

# The new specialist courses are server-scored and persist as qualifications.
exam = client.get("/v23/factions/training/army_security", headers=headers(leader))
assert exam.status_code == 200, exam.text
answers = {question["id"]: 0 for question in exam.json()["questions"]}
passed = client.post("/v23/factions/training/army_security/submit", headers=headers(leader), json={"answers": answers})
assert passed.status_code == 200 and passed.json()["passed"] is True, passed.text
exam = client.get("/v23/factions/training/army_security", headers=headers(member))
answers = {question["id"]: 0 for question in exam.json()["questions"]}
assert client.post("/v23/factions/training/army_security/submit", headers=headers(member), json={"answers": answers}).json()["passed"] is True

catalog = client.get("/v95/army/operations/catalog", headers=headers(leader))
assert catalog.status_code == 200, catalog.text
base_security = next(row for row in catalog.json()["operations"] if row["id"] == "base_security")
assert base_security["eligible"] is True
assert len(catalog.json()["operations"]) == 5

# No member can start a mission while off duty or without the required qualification.
with SessionLocal() as db:
    db.execute(update(FactionMembership).where(FactionMembership.account_id == leader_id).values(on_duty=False))
    db.commit()
    assert db.get(FactionMembership, leader_id).on_duty is False
off_duty_response = client.post("/v95/army/operations", headers=headers(leader), json={"mission_id":"base_security","briefing":"تأمين محيط القاعدة خلال الوردية"})
assert off_duty_response.status_code == 403, f"off-duty operation was not rejected: {off_duty_response.status_code} {off_duty_response.text}"
with SessionLocal() as db:
    db.execute(update(FactionMembership).where(FactionMembership.account_id == leader_id).values(on_duty=True))
    db.query(V23FactionTraining).filter_by(account_id=leader_id, course_id="army_security").delete()
    db.commit()
assert client.post("/v95/army/operations", headers=headers(leader), json={"mission_id":"base_security","briefing":"تأمين محيط القاعدة خلال الوردية"}).status_code == 403
with SessionLocal() as db:
    db.add(V23FactionTraining(account_id=leader_id, faction_id="army", course_id="army_security", score=2, passed=True))
    db.commit()

start = client.post("/v95/army/operations", headers=headers(leader), json={"mission_id":"base_security","briefing":"تأمين محيط القاعدة وتوثيق حركة البوابة"})
assert start.status_code == 200, start.text
operation_id = start.json()["operation_id"]
assert start.json()["next_stage"] == "briefing"

# Outsiders and different-unit members cannot join the operation.
assert client.post(f"/v95/army/operations/{operation_id}/join", headers=headers(outsider)).status_code == 403
# A qualified Army member on another server cannot join this operation.
with SessionLocal() as db:
    foreign_account = db.get(Account, outsider_id)
    foreign_account.server_id = "server-2"
    foreign_profile = db.scalar(select(Profile).where(Profile.account_id == outsider_id))
    foreign_profile.faction = "army"
    db.add(FactionMembership(account_id=outsider_id, faction_id="army", rank=2, on_duty=True))
    db.add(FactionMemberUnit(account_id=outsider_id, unit_id="base_security"))
    db.add(V23FactionTraining(account_id=outsider_id, faction_id="army", course_id="army_security", score=2, passed=True))
    db.commit()
foreign_join = client.post(f"/v95/army/operations/{operation_id}/join", headers=headers(outsider))
assert foreign_join.status_code == 404, foreign_join.text
with SessionLocal() as db:
    db.get(FactionMemberUnit, member_id).unit_id = "logistics"
    db.commit()
assert client.post(f"/v95/army/operations/{operation_id}/join", headers=headers(member)).status_code == 403
with SessionLocal() as db:
    db.get(FactionMemberUnit, member_id).unit_id = "base_security"
    db.commit()
joined = client.post(f"/v95/army/operations/{operation_id}/join", headers=headers(member))
assert joined.status_code == 200, joined.text
assert joined.json()["members"] == 2

# Stage order is server-owned; skipped stages and non-participants are denied.
assert client.post(f"/v95/army/operations/{operation_id}/stage", headers=headers(leader), json={"stage_id":"perimeter_patrol","note":"تم تنفيذ المرحلة بشكل موثق"}).status_code == 409
# The outsider was moved to server-2 above; cross-server operations deliberately return 404.
assert client.post(f"/v95/army/operations/{operation_id}/stage", headers=headers(outsider), json={"stage_id":"briefing","note":"محاولة غير مصرح بها"}).status_code == 404

stages = ["briefing", "checkpoint", "perimeter_patrol", "debrief"]
for stage in stages:
    response = client.post(f"/v95/army/operations/{operation_id}/stage", headers=headers(leader), json={"stage_id":stage,"note":"تم تنفيذ المرحلة والتحقق من نتيجتها ميدانياً"})
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        operation = db.get(V23ArmyOperation, operation_id)
        operation.last_stage_at = 0
        db.commit()

# A report cannot be filed before all stages; after completion it enters command review.
second_start = client.post("/v95/army/operations", headers=headers(member), json={"mission_id":"base_security","briefing":"محاولة إنشاء عملية ثانية أثناء المشاركة"})
assert second_start.status_code == 409
report = client.post(f"/v95/army/operations/{operation_id}/report", headers=headers(member), json={"report":"تم تأمين البوابة وتنفيذ الدورية وإعادة تسليم الموقع والمعدات إلى مسؤول الوردية."})
assert report.status_code == 200 and report.json()["status"] == "pending_review", report.text
assert client.get("/v95/army/operations/pending", headers=headers(leader)).status_code == 403

# The commander can review, but the operation leader cannot approve their own report.
assert client.post(f"/v95/army/operations/{operation_id}/review", headers=headers(leader), json={"decision":"approve","note":"تمت المراجعة والتأكد من التقرير"}).status_code == 403
pending = client.get("/v95/army/operations/pending", headers=headers(commander))
assert pending.status_code == 200 and any(row["id"] == operation_id for row in pending.json())
foreign_pending = client.get("/v95/army/operations/pending", headers=headers(foreign_commander))
assert foreign_pending.status_code == 200 and all(row["id"] != operation_id for row in foreign_pending.json())
foreign_review = client.post(f"/v95/army/operations/{operation_id}/review", headers=headers(foreign_commander), json={"decision":"approve","note":"مراجعة من خادم مختلف"})
assert foreign_review.status_code == 404, foreign_review.text
service_ledger = Base.metadata.tables["v41_faction_service_point_ledger"]
with SessionLocal() as db:
    leader_points_before = int(db.execute(select(func.coalesce(func.sum(service_ledger.c.points), 0)).where(
        service_ledger.c.account_id == leader_id, service_ledger.c.faction_id == "army"
    )).scalar_one())
    member_points_before = int(db.execute(select(func.coalesce(func.sum(service_ledger.c.points), 0)).where(
        service_ledger.c.account_id == member_id, service_ledger.c.faction_id == "army"
    )).scalar_one())
review = client.post(f"/v95/army/operations/{operation_id}/review", headers=headers(commander), json={"decision":"approve","note":"تم التحقق من التقرير وسجل مراحل العملية"})
assert review.status_code == 200 and review.json()["status"] == "approved", review.text
assert review.json()["points_per_member"] == 40
with SessionLocal() as db:
    leader_points_after = int(db.execute(select(func.coalesce(func.sum(service_ledger.c.points), 0)).where(
        service_ledger.c.account_id == leader_id, service_ledger.c.faction_id == "army"
    )).scalar_one())
    member_points_after = int(db.execute(select(func.coalesce(func.sum(service_ledger.c.points), 0)).where(
        service_ledger.c.account_id == member_id, service_ledger.c.faction_id == "army"
    )).scalar_one())
    assert leader_points_after == leader_points_before + 40
    assert member_points_after == member_points_before + 40

# A fresh operation can be cancelled by its own leader and leaves a durable terminal state.
cancel_start = client.post("/v95/army/operations", headers=headers(leader), json={"mission_id":"base_security","briefing":"دورية ثانية لتجربة مسار الإلغاء"})
assert cancel_start.status_code == 200, cancel_start.text
cancel_id = cancel_start.json()["operation_id"]
cancel = client.post(f"/v95/army/operations/{cancel_id}/cancel", headers=headers(leader))
assert cancel.status_code == 200 and cancel.json()["status"] == "cancelled", cancel.text

history = client.get("/v95/army/operations/me", headers=headers(leader))
assert history.status_code == 200 and any(row["id"] == operation_id and row["status"] == "approved" for row in history.json())
print("PASS V95 Army operations: server-side eligibility, specialist training, duty checks, squad membership, ordered stages, report submission, independent command review and persistent history")

os.unlink(dbpath)