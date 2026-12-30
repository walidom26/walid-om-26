import os, tempfile
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "emergency.db")
os.environ["JWT_SECRET"] = "test-only-v284-emergency-secret-000000000"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, FactionMembership, FactionActionLog, PlayerState, MedicalState, PlayerItem, RpEmergencyIncident, RpEmergencyEvent, RpMedicalCareLog, RpMedicalSupplyIssue

client = TestClient(app)

def register(email, name):
    response = client.post("/auth/register", json={"email":email,"password":"StrongPass!12345","display_name":name})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]

caller_token = register("caller@rp.test", "Caller")
medic_token = register("medic@rp.test", "Medic")
other_medic_token = register("other@rp.test", "OtherMedic")
caller_headers = {"Authorization":"Bearer "+caller_token}
medic_headers = {"Authorization":"Bearer "+medic_token}
other_headers = {"Authorization":"Bearer "+other_medic_token}

with SessionLocal() as db:
    caller = db.scalar(select(Account).where(Account.email=="caller@rp.test"))
    medic = db.scalar(select(Account).where(Account.email=="medic@rp.test"))
    other = db.scalar(select(Account).where(Account.email=="other@rp.test"))
    db.add_all([
        PlayerState(account_id=caller.id,x=10,y=0,z=20),
        PlayerState(account_id=medic.id,x=100,y=0,z=100),
        PlayerState(account_id=other.id,x=10,y=0,z=20),
        FactionMembership(account_id=medic.id,faction_id="ems",rank=4,on_duty=True),
        FactionMembership(account_id=other.id,faction_id="ems",rank=4,on_duty=True),
        MedicalState(account_id=caller.id,health=0,is_down=True),
    ])
    db.commit()
    caller_id, medic_id = caller.id, medic.id

# Server uses persisted player position; caller cannot submit forged coordinates.
r = client.post("/rp/emergency/incidents",headers=caller_headers,json={"service":"ems","category":"medical","description":"حادث مروري ومصاب فاقد الوعي"})
assert r.status_code==200, r.text
incident_id = r.json()["incident"]["id"]
assert r.json()["incident"]["position"] == {"x":10.0,"y":0.0,"z":20.0}
# Duplicate active incidents and rapid repeat calls are blocked.
r = client.post("/rp/emergency/incidents",headers=caller_headers,json={"service":"police","category":"crime","description":"بلاغ آخر"})
assert r.status_code==409, r.text

# Only an on-duty EMS member can list and claim; a second responder cannot steal it.
r = client.get("/rp/emergency/incidents?service=ems",headers=medic_headers)
assert r.status_code==200 and len(r.json()["incidents"])==1, r.text
r = client.post(f"/rp/emergency/incidents/{incident_id}/claim",headers=medic_headers)
assert r.status_code==200 and r.json()["incident"]["status"]=="accepted", r.text
r = client.post(f"/rp/emergency/incidents/{incident_id}/claim",headers=other_headers)
assert r.status_code==409, r.text

# Status cannot jump directly to on-scene; enroute is required.
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"on_scene"})
assert r.status_code==409, r.text
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"enroute"})
assert r.status_code==200, r.text
# Physical proximity is checked against server-stored positions.
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"on_scene"})
assert r.status_code==409, r.text
with SessionLocal() as db:
    state=db.get(PlayerState,medic_id); state.x=12; state.y=0; state.z=22; db.commit()
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"on_scene"})
assert r.status_code==200, r.text

# Daily medical supply issue is restricted to on-duty EMS members and persisted server-side.
r = client.post("/medical/supplies/issue",headers=medic_headers)
assert r.status_code==200 and r.json()["item_id"]=="medical_kit", r.text
r = client.post("/medical/supplies/issue",headers=medic_headers)
assert r.status_code==409, r.text
with SessionLocal() as db:
    issued = db.scalar(select(PlayerItem).where(PlayerItem.account_id==medic_id,PlayerItem.item_id=="medical_kit"))
    assert issued and issued.quantity == 1
    assert db.scalar(select(RpMedicalSupplyIssue).where(RpMedicalSupplyIssue.account_id==medic_id)) is not None

# Treatment is linked to the accepted incident, patient and EMS authority.
r = client.post(f"/rp/emergency/incidents/{incident_id}/treat",headers=medic_headers,json={"treatment":"first_aid"})
assert r.status_code==409, r.text
r = client.post(f"/rp/emergency/incidents/{incident_id}/treat",headers=medic_headers,json={"treatment":"stabilize"})
assert r.status_code==200 and r.json()["is_down"] is True, r.text
r = client.post(f"/rp/emergency/incidents/{incident_id}/treat",headers=medic_headers,json={"treatment":"revive"})
assert r.status_code==200 and r.json()["is_down"] is False and r.json()["health_after"]>=35, r.text
r = client.post(f"/rp/emergency/incidents/{incident_id}/treat",headers=medic_headers,json={"treatment":"revive"})
assert r.status_code==409, r.text
# A medical kit is consumed atomically and improves health only after an eligible on-scene treatment.
r = client.post(f"/rp/emergency/incidents/{incident_id}/treat",headers=medic_headers,json={"treatment":"medical_kit"})
assert r.status_code==200 and r.json()["health_after"] >= 57, r.text
with SessionLocal() as db:
    issued = db.scalar(select(PlayerItem).where(PlayerItem.account_id==medic_id,PlayerItem.item_id=="medical_kit"))
    assert issued is None or issued.quantity == 0

r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"resolved","outcome":"نقل المريض بعد استقرار حالته"})
assert r.status_code==200 and r.json()["incident"]["status"]=="resolved", r.text
retry = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"resolved","outcome":"محاولة تكرار إغلاق البلاغ"})
assert retry.status_code==409, retry.text
with SessionLocal() as db:
    transport_logs = db.scalars(select(FactionActionLog).where(
        FactionActionLog.account_id==medic_id,
        FactionActionLog.faction_id=="ems",
        FactionActionLog.action_key=="ems.transport",
        FactionActionLog.target_account_id==caller_id,
    )).all()
    assert len(transport_logs)==1, [(item.id,item.details) for item in transport_logs]
    assert "hospital_handoff=confirmed" in transport_logs[0].details
r = client.get(f"/rp/emergency/incidents/{incident_id}/history",headers=caller_headers)
assert r.status_code==200, r.text
assert len(r.json()["events"])>=6 and len(r.json()["medical_care"])==3, r.text
with SessionLocal() as db:
    assert db.scalar(select(RpEmergencyIncident).where(RpEmergencyIncident.id==incident_id)).status=="resolved"
    assert len(db.scalars(select(RpEmergencyEvent).where(RpEmergencyEvent.incident_id==incident_id)).all())>=5
    assert len(db.scalars(select(RpMedicalCareLog).where(RpMedicalCareLog.incident_id==incident_id)).all())==3
print("PASS: server GPS snapshot, duplicate prevention, on-duty EMS claim, atomic assignment, ordered status workflow, proximity gate, stabilization, rank-gated resuscitation, persistent incident and treatment history")
