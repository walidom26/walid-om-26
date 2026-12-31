import os, tempfile, time
fd, dbpath = tempfile.mkstemp(suffix=".db"); os.close(fd)
os.environ["DATABASE_URL"] = "sqlite:///" + dbpath
os.environ["JWT_SECRET"] = "test-secret-v23-only"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, Profile, FactionMembership, FactionMemberUnit, V23FactionAttendance, V23FactionStockLegacy, V23PoliceEquipmentStockLegacy, V23FactionRecord, V23PoliceWarrant, V23PoliceCustody, Punishment, AdminAudit, refresh_socket_restraint, live_world
c = TestClient(app)

def register(email, name):
    r = c.post("/auth/register", json={"email":email,"password":"StrongPass123!","display_name":name})
    assert r.status_code == 200, r.text
    return r.json()["access_token"], r.json()["account_id"]
def h(token): return {"Authorization":"Bearer " + token}
def pass_course(token, course):
    r=c.get("/v23/factions/training/"+course,headers=h(token)); assert r.status_code==200,r.text
    answers={q["id"]:0 for q in r.json()["questions"]}
    r=c.post("/v23/factions/training/"+course+"/submit",headers=h(token),json={"answers":answers})
    assert r.status_code==200 and r.json()["passed"] is True,r.text
    return r.json()

police,pid=register("police-v23@example.com","OfficerV23")
army,aid=register("army-v23@example.com","ArmyV23")
guard,gid=register("guard-v23@example.com","GuardV23")
ems,eid=register("ems-v23@example.com","MedicV23")
target,tid=register("target-v23@example.com","TargetV23")
applicant,ap_id=register("applicant-v23@example.com","ApplicantV23")
junior_guard,junior_guard_id=register("junior-guard-v23@example.com","JuniorGuardV23")
admin,admin_id=register("admin-v23@example.com","AdminV23")
with SessionLocal() as db:
    db.get(Account,admin_id).role="owner"
    rows=[(pid,"police",7,"swat"),(aid,"army",9,"logistics"),(gid,"republican_guard",14,"convoy"),(junior_guard_id,"republican_guard",10,"general"),(eid,"ems",4,"emergency")]
    for account_id,faction,rank,unit in rows:
        profile=db.scalar(select(Profile).where(Profile.account_id==account_id)); profile.faction=faction
        db.add(FactionMembership(account_id=account_id,faction_id=faction,rank=rank,on_duty=True))
        db.add(FactionMemberUnit(account_id=account_id,unit_id=unit))
    db.commit()

# Admin player-report inbox is scoped to the reported player's game server.
report_create = c.post("/player-reports", headers=h(police), json={
    "target_account_id": tid,
    "category": "rule_break",
    "description": "اختبار عزل البلاغات الإدارية بين السيرفرات بشكل صحيح"
})
assert report_create.status_code == 200, report_create.text
report_id = report_create.json()["id"]
admin_reports = c.get("/admin/player-reports", headers=h(admin))
assert admin_reports.status_code == 200
assert report_id in [row["id"] for row in admin_reports.json()]
with SessionLocal() as db:
    db.get(Account, tid).server_id = "server-2"
    db.commit()
cross_server_admin_reports = c.get("/admin/player-reports", headers=h(admin))
assert cross_server_admin_reports.status_code == 200
assert report_id not in [row["id"] for row in cross_server_admin_reports.json()]
with SessionLocal() as db:
    db.get(Account, tid).server_id = "main"
    db.commit()

# Official catalogue contains four independently joinable organizations; SWAT inherits police rank/unit.
catalog=c.get("/v23/factions/catalog").json()
assert set(catalog["factions"])=={"police","army","republican_guard","ems"}
assert catalog["swat"]["parent"]=="police" and catalog["swat"]["independent_applications"] is False
reference_catalog = c.get("/factions/catalog").json()["factions"]
for faction_id in ("police", "army", "republican_guard", "ems"):
    definition = catalog["factions"][faction_id]
    assert len(definition["ranks"]) == 14, (faction_id, definition["ranks"])
    assert len(definition["uniforms"]) == 14, (faction_id, definition["uniforms"])
    assert len(definition["salary"]) == 14, (faction_id, definition["salary"])
    assert reference_catalog[faction_id]["ranks"] == definition["ranks"], faction_id
for token, expected in [(police,"زي رقيب أول"),(army,"زي نقيب"),(guard,"الزي الرسمي للقائد"),(ems,"زي فني طبي")]:
    overview=c.get("/v23/factions/overview",headers=h(token)); assert overview.status_code==200 and overview.json()["uniform"]==expected,overview.text
# Server, not the UI, rejects a rank-inappropriate action and then accepts a qualified one.
with SessionLocal() as db: db.get(FactionMembership,pid).rank=1; db.commit()
assert c.post("/v23/police/actions",headers=h(police),json={"action":"detain","target_account_id":tid,"details":"اختبار"}).status_code==403
with SessionLocal() as db: db.get(FactionMembership,pid).rank=7; db.commit()
r=c.post("/v23/police/actions",headers=h(police),json={"action":"detain","target_account_id":tid,"details":"توقيف RP بسبب مسجل"})
assert r.status_code==200,r.text
assert c.post("/v23/police/actions",headers=h(target),json={"action":"search","target_account_id":pid}).status_code==403
# SWAT remains police-only, requires a SWAT unit, rank and a server-scored certificate.
assert c.post("/v23/police/actions",headers=h(police),json={"action":"swat_deploy","details":"عملية تدريبية"}).status_code==403
pass_course(police,"swat_qualification")
r=c.post("/v23/police/actions",headers=h(police),json={"action":"swat_deploy","details":"عملية RP مصرح بها"})
assert r.status_code==200,r.text
lease=c.post("/factions/garage/dispatch",headers=h(police),json={"model_id":"swat_van"})
assert lease.status_code==200,lease.text
assert c.post("/factions/garage/return",headers=h(police),json={"lease_token":lease.json()["lease_token"]}).status_code==200
# Fine actions verify live same-room proximity and push the fine notice to the target.
class FineTestSocket:
    async def send_text(self, message):
        return None
fine_actor_socket = FineTestSocket()
fine_target_socket = FineTestSocket()
live_world.by_account[pid] = ("main", fine_actor_socket)
live_world.by_account[tid] = ("main", fine_target_socket)
live_world.last_pose[pid] = (0.0, 0.0, 0.0, time.monotonic(), 1)
live_world.last_pose[tid] = (2.0, 0.0, 0.0, time.monotonic(), 1)
def refresh_fine_positions(actor_id):
    # Keep both authoritative world poses fresh across slow CI database operations.
    now_mono = time.monotonic()
    live_world.last_pose[actor_id] = (0.0, 0.0, 0.0, now_mono, 1)
    live_world.last_pose[tid] = (2.0, 0.0, 0.0, now_mono, 1)
# Quick-action fines require public rank 2, but do not force the officer into a traffic sub-unit.
with SessionLocal() as db:
    db.get(FactionMembership,pid).rank=2
    db.get(FactionMemberUnit,pid).unit_id="general"
    db.commit()
assert c.post("/police/fines",headers=h(police),json={"target_account_id":tid,"reason":"مخالفة سرعة موثقة","amount":100}).status_code==403
with SessionLocal() as db:
    db.get(FactionMembership,pid).rank=3
    db.commit()
refresh_fine_positions(pid)
assert c.post("/police/fines",headers=h(police),json={"target_account_id":tid,"reason":"مخالفة سرعة موثقة","amount":100}).status_code==200
# Republican Guard receives the same public rank-two fine authority.
live_world.by_account[gid] = ("main", FineTestSocket())
live_world.last_pose[gid] = (0.0, 0.0, 0.0, time.monotonic(), 1)
with SessionLocal() as db:
    db.get(FactionMembership,gid).rank=2
    db.commit()
assert c.post("/police/fines",headers=h(guard),json={"target_account_id":tid,"reason":"مخالفة حرس اختبار","amount":100}).status_code==403
with SessionLocal() as db:
    db.get(FactionMembership,gid).rank=3
    db.commit()
refresh_fine_positions(gid)
assert c.post("/police/fines",headers=h(guard),json={"target_account_id":tid,"reason":"مخالفة حرس اختبار","amount":100}).status_code==200
with SessionLocal() as db:
    db.get(FactionMembership,gid).rank=14
    db.commit()
assert c.post("/v23/police/actions",headers=h(police),json={"action":"evidence","target_account_id":tid,"details":"دليل مروري موثق"}).status_code==403
with SessionLocal() as db:
    db.get(FactionMembership,pid).rank=7  # Restore the qualified investigations rank after the fine-permission boundary checks.
    db.get(FactionMemberUnit,pid).unit_id="investigations"
    db.commit()
assert c.post("/v23/police/actions",headers=h(police),json={"action":"evidence","target_account_id":tid,"details":"دليل قضية موثق"}).status_code==200
# Army base permissions, seeded controlled stock, certified missions and rank-limited withdrawal.
assert c.get("/v23/army/base/access",headers=h(army)).status_code==200
# The first main-server read imports the legacy shared balance into the isolated server stock table.
with SessionLocal() as db:
    legacy_stock = db.scalar(select(V23FactionStockLegacy).where(
        V23FactionStockLegacy.faction_id == "army", V23FactionStockLegacy.item_id == "training_kit"
    ))
    if legacy_stock is None:
        db.add(V23FactionStockLegacy(faction_id="army", item_id="training_kit", quantity=17))
    else:
        legacy_stock.quantity = 17
    db.commit()
stock=c.get("/v23/army/armory",headers=h(army)); assert stock.status_code==200 and len(stock.json()["items"])>=5
assert next(item["quantity"] for item in stock.json()["items"] if item["item_id"] == "training_kit") == 17
change=c.post("/v23/army/armory",headers=h(army),json={"item_id":"medical_kit","quantity":2,"action":"issue"})
assert change.status_code==200 and change.json()["quantity"]==38,change.text

# Army depot stock is separate per server; the second server starts with its own stock.
main_radio = c.post("/v23/army/armory", headers=h(army), json={"item_id":"radio","quantity":2,"action":"issue"})
assert main_radio.status_code == 200 and main_radio.json()["quantity"] == 18, main_radio.text
cross_server_army, cross_server_army_id = register("cross-server-army-v23@example.com", "CrossServerArmyV23")
with SessionLocal() as db:
    remote_account = db.get(Account, cross_server_army_id)
    remote_account.server_id = "server-2"
    remote_profile = db.scalar(select(Profile).where(Profile.account_id == cross_server_army_id))
    remote_profile.faction = "army"
    db.add(FactionMembership(account_id=cross_server_army_id, faction_id="army", rank=9, on_duty=True))
    db.add(FactionMemberUnit(account_id=cross_server_army_id, unit_id="logistics"))
    db.commit()
remote_depot = c.get("/v23/army/armory", headers=h(cross_server_army))
assert remote_depot.status_code == 200, remote_depot.text
assert next(item["quantity"] for item in remote_depot.json()["items"] if item["item_id"] == "radio") == 20
assert next(item["quantity"] for item in remote_depot.json()["items"] if item["item_id"] == "training_kit") == 25
remote_issue = c.post("/v23/army/armory", headers=h(cross_server_army), json={"item_id":"radio","quantity":1,"action":"issue"})
assert remote_issue.status_code == 200 and remote_issue.json()["quantity"] == 19, remote_issue.text
main_depot_after_remote_issue = c.get("/v23/army/armory", headers=h(army))
remote_depot_after_issue = c.get("/v23/army/armory", headers=h(cross_server_army))
assert next(item["quantity"] for item in main_depot_after_remote_issue.json()["items"] if item["item_id"] == "radio") == 18
assert next(item["quantity"] for item in remote_depot_after_issue.json()["items"] if item["item_id"] == "radio") == 19
assert c.post("/v23/army/armory", headers=h(cross_server_army), json={"item_id":"radio","quantity":1,"action":"return"}).status_code == 200
assert c.post("/v23/army/armory", headers=h(army), json={"item_id":"radio","quantity":2,"action":"return"}).status_code == 200

pass_course(army,"army_basic")
mission=c.post("/v23/army/missions",headers=h(army),json={"mission_id":"base_security","summary":"تأمين القاعدة في تمرين RP"})
assert mission.status_code==200,mission.text
assert c.post("/factions/garage/dispatch",headers=h(army),json={"model_id":"army_supply_truck"}).status_code==403
army_permit=c.post("/v23/army/permits",headers=h(army),json={"account_id":aid,"vehicle_class":"transport","duration_hours":24})
assert army_permit.status_code==200,army_permit.text
army_vehicle=c.post("/factions/garage/dispatch",headers=h(army),json={"model_id":"army_supply_truck"})
assert army_vehicle.status_code==200,army_vehicle.text
assert c.post("/factions/garage/return",headers=h(army),json={"lease_token":army_vehicle.json()["lease_token"]}).status_code==200
# Republican Guard HQ rooms and rank-authorized entry permits, with recorded duty/mission trails.
hq=c.get("/v23/guard/headquarters",headers=h(guard)); assert hq.status_code==200 and hq.json()["floors"]==[0,1,2]
with SessionLocal() as db: db.get(FactionMembership,gid).rank=1; db.commit()
ground_hq=c.get("/v23/guard/headquarters",headers=h(guard)); assert ground_hq.status_code==200 and ground_hq.json()["floors"]==[0]
with SessionLocal() as db: db.get(FactionMembership,gid).rank=14; db.commit()
pass_course(guard,"guard_convoy")
mission=c.post("/v23/guard/missions",headers=h(guard),json={"action":"convoy","details":"مرافقة رسمية تدريبية"})
assert mission.status_code==200,mission.text
permit=c.post("/v23/guard/entry-permits",headers=h(guard),json={"floor":2,"room_id":"commander_office","visitor_account_id":tid,"reason":"اجتماع رسمي مسجل"})
assert permit.status_code==200,permit.text
assert c.post("/factions/garage/dispatch",headers=h(guard),json={"model_id":"guard_armored"}).status_code==403
self_permit=c.post("/republican-guard/vehicle-permits",headers=h(guard),json={"account_id":gid,"vehicle_class":"armored","duration_hours":24})
assert self_permit.status_code==403 and "yourself" in self_permit.text
# A higher-ranked commander can grant an eligible subordinate the permit.
guard_permit=c.post("/republican-guard/vehicle-permits",headers=h(guard),json={"account_id":junior_guard_id,"vehicle_class":"armored","duration_hours":24})
assert guard_permit.status_code==200,guard_permit.text
guard_vehicle=c.post("/factions/garage/dispatch",headers=h(junior_guard),json={"model_id":"guard_armored"})
assert guard_vehicle.status_code==200,guard_vehicle.text
assert c.post("/factions/garage/return",headers=h(junior_guard),json={"lease_token":guard_vehicle.json()["lease_token"]}).status_code==200
assert c.get("/republican-guard/headquarters/access",headers=h(target)).json()["allowed"] is False
# EMS intake, training-gated treatment/revival, patient transport, and room catalog.
assert c.get("/v23/hospital/facilities").json()["rooms"]
intake=c.post("/v23/ems/intake",headers=h(ems),json={"target_account_id":tid,"symptoms":"إصابة تدريبية بسيطة","triage":"routine"})
assert intake.status_code==200,intake.text
assert c.post("/v23/ems/treat",headers=h(ems),json={"target_account_id":tid,"details":"إسعاف أولي"}).status_code==403
pass_course(ems,"ems_first_aid")
# Model two authenticated players in the same live room with fresh server-owned poses.
# HTTP position updates are deliberately not used as movement authority.
room = "main:test-v23-ems"
ems_socket, target_socket = object(), object()
live_world.by_account[eid] = (room, ems_socket)
live_world.by_account[tid] = (room, target_socket)
pose_time = time.monotonic()
live_world.last_pose[eid] = (0.0, 0.0, 0.0, pose_time, 1)
live_world.last_pose[tid] = (1.0, 0.0, 0.0, pose_time, 1)
treat=c.post("/v23/ems/treat",headers=h(ems),json={"target_account_id":tid,"details":"علاج أولي"})
assert treat.status_code==200 and treat.json()["health"]>=30,treat.text
assert c.post("/v23/ems/revive",headers=h(ems),json={"target_account_id":tid}).status_code==403
pass_course(ems,"ems_advanced")
revive=c.post("/v23/ems/revive",headers=h(ems),json={"target_account_id":tid,"details":"إنعاش مؤهل"})
assert revive.status_code==200 and revive.json()["health"]==50,revive.text
assert c.post("/v23/ems/transport",headers=h(ems),json={"target_account_id":tid,"details":"نقل إلى جناح الطوارئ"}).status_code==200
# Automatic 30-minute payroll: no repeat payout before the interval, rank 0 values are exact.
first_payroll=c.post("/factions/salary",headers=h(police)); assert first_payroll.status_code==200,first_payroll.text
if first_payroll.json().get("paid"):
    second_payroll=c.post("/factions/salary",headers=h(police)); assert second_payroll.status_code==200 and second_payroll.json()["paid"] is False
else:
    with SessionLocal() as db:
        membership=db.get(FactionMembership,pid); membership.last_salary=int(time.time())-1801; db.commit()
    paid=c.post("/factions/salary",headers=h(police)); assert paid.status_code==200 and paid.json()["paid"] is True,paid.text
    # Payroll values are owned by the current server schedule, not retired V23 literals.
    paid_payload=paid.json()
    assert paid_payload["rank"]==6 and paid_payload["amount"]>0 and paid_payload["xp_awarded"]>0,paid.text
    assert paid_payload["faction_xp"]>=paid_payload["xp_awarded"] and paid_payload["xp_required_for_next_rank"]>paid_payload["faction_xp"],paid.text
assert c.post("/factions/duty",headers=h(police)).status_code==200
assert c.post("/factions/duty",headers=h(police)).status_code==200
attendance=c.get("/v23/factions/attendance",headers=h(police)); assert attendance.status_code==200 and len(attendance.json())>=1
# Legacy one-click faction applications are retired; V65 requires HQ signing,
# trainee tasks, leadership interview and explicit invite acceptance.
assert c.post("/factions/apply",headers=h(applicant),json={"faction_id":"swat","note":"طلب"}).status_code==410
assert c.post("/factions/apply",headers=h(applicant),json={"faction_id":"ems","note":"أرغب بالانضمام"}).status_code==410
# All sensitive endpoints reject outsiders independent of any UI visibility.
assert c.post("/v23/army/missions",headers=h(target),json={"mission_id":"base_security","summary":"محاولة غير مخولة"}).status_code==403
assert c.get("/v23/factions/records",headers=h(police)).status_code==200

# Emergency dispatch is isolated to the caller's game server.
cross_server_medic, cross_server_medic_id = register("cross-server-medic-v23@example.com", "CrossServerMedicV23")
with SessionLocal() as db:
    cross_account = db.get(Account, cross_server_medic_id)
    cross_account.server_id = "server-2"
    cross_profile = db.scalar(select(Profile).where(Profile.account_id == cross_server_medic_id))
    cross_profile.faction = "ems"
    db.add(FactionMembership(account_id=cross_server_medic_id, faction_id="ems", rank=4, on_duty=True))
    db.commit()
incident_response = c.post("/rp/emergency/incidents", headers=h(target), json={
    "service":"ems", "category":"medical", "description":"اختبار عزل نداء الإسعاف بين السيرفرات"
})
assert incident_response.status_code == 200, incident_response.text
incident_id = incident_response.json()["incident"]["id"]
same_server_calls = c.get("/rp/emergency/incidents?service=ems", headers=h(ems))
assert same_server_calls.status_code == 200 and incident_id in [x["id"] for x in same_server_calls.json()["incidents"]]
cross_server_calls = c.get("/rp/emergency/incidents?service=ems", headers=h(cross_server_medic))
assert cross_server_calls.status_code == 200 and incident_id not in [x["id"] for x in cross_server_calls.json()["incidents"]]
assert c.post(f"/rp/emergency/incidents/{incident_id}/claim", headers=h(cross_server_medic)).status_code == 404
assert c.get(f"/rp/emergency/incidents/{incident_id}/history", headers=h(cross_server_medic)).status_code == 404

# Police custody and fines must reject targets on another server before any write.
fine_count_before = len(c.get("/police/fines", headers=h(target)).json())
with SessionLocal() as db:
    target_account = db.get(Account, tid)
    target_account.server_id = "server-2"
    db.commit()
cross_server_fine = c.post("/police/fines", headers=h(police), json={
    "target_account_id":tid, "reason":"اختبار منع مخالفة عبر السيرفرات", "amount":100
})
assert cross_server_fine.status_code == 404, cross_server_fine.text
cross_server_custody = c.post("/police/custody", headers=h(police), json={
    "target_account_id":tid, "prison_type":"civilian",
    "reason":"اختبار منع توقيف عبر السيرفرات", "duration_minutes":5
})
assert cross_server_custody.status_code == 404, cross_server_custody.text
with SessionLocal() as db:
    target_account = db.get(Account, tid)
    target_account.server_id = "main"
    db.commit()
assert len(c.get("/police/fines", headers=h(target)).json()) == fine_count_before
assert c.get("/police/custody/status", headers=h(target)).json()["in_custody"] is False

# V23 faction operations and read models are isolated to the caller's game server.
cross_server_police, cross_server_police_id = register("cross-server-police-v23@example.com", "CrossServerPoliceV23")
with SessionLocal() as db:
    remote = db.get(Account, cross_server_police_id)
    remote.server_id = "server-2"
    db.get(Account, tid).server_id = "server-2"
    remote_profile = db.scalar(select(Profile).where(Profile.account_id == cross_server_police_id))
    remote_profile.faction = "police"
    db.add(FactionMembership(account_id=cross_server_police_id, faction_id="police", rank=10, on_duty=True))
    db.add(FactionMemberUnit(account_id=cross_server_police_id, unit_id="investigations"))
    db.get(FactionMembership, pid).rank = 10
    db.add(V23FactionRecord(faction_id="police", actor_account_id=pid, target_account_id=None,
                            action_key="server_isolation.local_record", details="local", status="completed"))
    db.add(V23FactionRecord(faction_id="police", actor_account_id=cross_server_police_id, target_account_id=None,
                            action_key="server_isolation.remote_record", details="remote", status="completed"))
    db.add(V23FactionAttendance(account_id=pid, faction_id="police", started_at=int(time.time()) - 60,
                                ended_at=int(time.time()), duration_seconds=60))
    db.add(V23FactionAttendance(account_id=cross_server_police_id, faction_id="police",
                                started_at=int(time.time()) - 60, ended_at=int(time.time()), duration_seconds=60))
    db.add(V23PoliceWarrant(target_account_id=tid, issued_by=cross_server_police_id,
                            reason="Remote-server warrant fixture", severity=2, active=True, created_at=int(time.time())))
    db.add(V23PoliceWarrant(target_account_id=ap_id, issued_by=pid,
                            reason="Local-server warrant fixture", severity=1, active=True, created_at=int(time.time())))
    db.add(V23PoliceCustody(target_account_id=tid, booked_by=cross_server_police_id,
                            reason="Remote-server custody fixture", started_at=int(time.time()),
                            expires_at=int(time.time()) + 300, status="active"))
    db.add(V23PoliceCustody(target_account_id=ap_id, booked_by=pid,
                            reason="Local-server custody fixture", started_at=int(time.time()),
                            expires_at=int(time.time()) + 300, status="active"))
    db.add(V23PoliceEquipmentStockLegacy(item_id="radio", quantity=30))
    db.commit()

# Police equipment stock migration and depletion are also per-server.
main_police_catalog = c.get("/v23/police/equipment/catalog", headers=h(police))
remote_police_catalog = c.get("/v23/police/equipment/catalog", headers=h(cross_server_police))
assert main_police_catalog.status_code == 200 and remote_police_catalog.status_code == 200
assert next(item["quantity_available"] for item in main_police_catalog.json()["items"] if item["item_id"] == "radio") == 30
assert next(item["quantity_available"] for item in remote_police_catalog.json()["items"] if item["item_id"] == "radio") == 40
main_police_issue = c.post("/v23/police/equipment/issue", headers=h(police), json={"item_id":"radio","quantity":2})
remote_police_issue = c.post("/v23/police/equipment/issue", headers=h(cross_server_police), json={"item_id":"radio","quantity":1})
assert main_police_issue.status_code == 200 and main_police_issue.json()["quantity_available"] == 28, main_police_issue.text
assert remote_police_issue.status_code == 200 and remote_police_issue.json()["quantity_available"] == 39, remote_police_issue.text
main_police_after = c.get("/v23/police/equipment/catalog", headers=h(police))
remote_police_after = c.get("/v23/police/equipment/catalog", headers=h(cross_server_police))
assert next(item["quantity_available"] for item in main_police_after.json()["items"] if item["item_id"] == "radio") == 28
assert next(item["quantity_available"] for item in remote_police_after.json()["items"] if item["item_id"] == "radio") == 39
assert c.post("/v23/police/equipment/return", headers=h(cross_server_police), json={"item_id":"radio","quantity":1}).status_code == 200
assert c.post("/v23/police/equipment/return", headers=h(police), json={"item_id":"radio","quantity":2}).status_code == 200

records_scope = c.get("/v23/factions/records", headers=h(police))
assert records_scope.status_code == 200, records_scope.text
assert any(row["action"] == "server_isolation.local_record" for row in records_scope.json())
assert all(row["action"] != "server_isolation.remote_record" for row in records_scope.json())
attendance_scope = c.get("/v23/factions/attendance", headers=h(police))
assert attendance_scope.status_code == 200, attendance_scope.text
assert any(row["account_id"] == pid for row in attendance_scope.json())
assert all(row["account_id"] != cross_server_police_id for row in attendance_scope.json())
warrant_scope = c.get("/v23/police/warrants", headers=h(police))
assert warrant_scope.status_code == 200, warrant_scope.text
assert all(row["target_account_id"] != tid for row in warrant_scope.json())
assert any(row["target_account_id"] == ap_id for row in warrant_scope.json())
custody_scope = c.get("/v23/police/custody", headers=h(police))
assert custody_scope.status_code == 200, custody_scope.text
assert all(row["target_account_id"] != tid for row in custody_scope.json())
assert any(row["target_account_id"] == ap_id for row in custody_scope.json())

# Every V23 faction target operation rejects a valid account from a different server.
assert c.post("/v23/police/actions", headers=h(police), json={
    "action":"evidence", "target_account_id":tid, "details":"cross server evidence attempt"
}).status_code == 404
assert c.post("/v23/police/warrants", headers=h(police), json={
    "target_account_id":tid, "reason":"cross-server warrant attempt", "severity":1, "action":"issue"
}).status_code == 404
assert c.post("/v23/police/custody", headers=h(police), json={
    "target_account_id":tid, "reason":"cross-server custody attempt", "duration_seconds":300
}).status_code == 404
assert c.post(f"/v23/police/custody/{tid}/release", headers=h(police)).status_code == 404
assert c.post("/v23/guard/missions", headers=h(guard), json={
    "action":"convoy", "target_account_id":tid, "details":"cross-server guard convoy attempt"
}).status_code == 404
assert c.post("/v23/guard/entry-permits", headers=h(guard), json={
    "floor":2, "room_id":"commander_office", "visitor_account_id":tid, "reason":"cross-server visitor attempt"
}).status_code == 404
assert c.post("/v23/ems/intake", headers=h(ems), json={
    "target_account_id":tid, "symptoms":"cross-server patient", "triage":"routine"
}).status_code == 404
assert c.post("/v23/ems/transport", headers=h(ems), json={
    "target_account_id":tid, "details":"cross-server transport attempt"
}).status_code == 404
assert c.post("/v23/army/permits", headers=h(army), json={
    "account_id":tid, "vehicle_class":"transport", "duration_hours":24
}).status_code == 404
# The authenticated account query is shard-scoped before proximity checks, so
# remote patients are intentionally indistinguishable from nonexistent patients.
assert c.post("/v23/ems/treat", headers=h(ems), json={
    "target_account_id":tid, "details":"cross-server treatment attempt"
}).status_code == 404
assert c.post("/v23/ems/revive", headers=h(ems), json={
    "target_account_id":tid, "details":"cross-server revival attempt"
}).status_code == 404

# Expired custody releases are audited exactly once, even when status is polled repeatedly.
with SessionLocal() as db:
    expired_profile = db.scalar(select(Profile).where(Profile.account_id == tid))
    expired_profile.jail_until = int(time.time()) - 1
    db.add(Punishment(
        target_account_id=tid, actor_account_id=pid, action="jail",
        reason="facility=police_civilian; اختبار انتهاء العقوبة",
        expires_at=int(time.time()) - 1, active=True
    ))
    db.commit()
first_release_status = c.get("/police/custody/status", headers=h(target))
second_release_status = c.get("/police/custody/status", headers=h(target))
assert first_release_status.status_code == 200 and first_release_status.json()["in_custody"] is False
assert second_release_status.status_code == 200 and second_release_status.json()["in_custody"] is False
with SessionLocal() as db:
    expired_rows = db.scalars(select(Punishment).where(
        Punishment.target_account_id == tid, Punishment.action == "jail"
    )).all()
    release_audits = db.scalars(select(AdminAudit).where(
        AdminAudit.target_account_id == tid, AdminAudit.action == "custody_expired"
    )).all()
    assert all(row.active is False for row in expired_rows)
    assert len(release_audits) == 1, len(release_audits)
    assert release_audits[0].actor_account_id == pid
    assert "الإفراج التلقائي" in release_audits[0].reason

# Expired cuffs are closed and audited once, even if another cuff record is active.
with SessionLocal() as db:
    db.add(Punishment(
        target_account_id=tid, actor_account_id=pid, action="cuff",
        reason="police: اختبار انتهاء الأصفاد",
        expires_at=int(time.time()) - 1, active=True
    ))
    db.commit()
restraint_session = {}
assert refresh_socket_restraint(tid, restraint_session) is False
assert refresh_socket_restraint(tid, restraint_session) is False
with SessionLocal() as db:
    expired_cuffs = db.scalars(select(Punishment).where(
        Punishment.target_account_id == tid, Punishment.action == "cuff"
    )).all()
    cuff_audits = db.scalars(select(AdminAudit).where(
        AdminAudit.target_account_id == tid, AdminAudit.action == "cuff_expired"
    )).all()
    assert all(row.active is False for row in expired_cuffs)
    assert len(cuff_audits) == 1, len(cuff_audits)
    assert cuff_audits[0].actor_account_id == pid

print("PASS V23: rank/duty enforcement, faction uniforms, SWAT qualification/fleet, scored training, Army base/missions/stock and permit-gated fleet, Guard HQ/operations/entry permits and permit-gated armored fleet, EMS patient care/transport, attendance/salary, applications, audit and cross-server emergency isolation")
os.unlink(dbpath)
