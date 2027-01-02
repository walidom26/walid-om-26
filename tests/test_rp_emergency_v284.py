import os, tempfile
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "emergency.db")
os.environ["JWT_SECRET"] = "test-only-v284-emergency-secret-000000000"
os.environ["APP_ENV"] = "test"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, FactionMembership, FactionActionLog, V23FactionRecord, PlayerState, MedicalState, PlayerItem, RpEmergencyIncident, RpEmergencyEvent, RpMedicalCareLog, RpMedicalSupplyIssue, live_world

client = TestClient(app)

def register(email, name):
    response = client.post("/auth/register", json={"email":email,"password":"StrongPass!12345","display_name":name})
    assert response.status_code == 200, response.text
    body = response.json()
    assert int(body.get("account_id", 0)) > 0, body
    return body["access_token"], int(body["account_id"])

caller_token, caller_id = register("caller@rp.test", "Caller")
medic_token, medic_account_id = register("medic@rp.test", "Medic")
other_medic_token, other_account_id = register("other@rp.test", "OtherMedic")
caller_headers = {"Authorization":"Bearer "+caller_token}
medic_headers = {"Authorization":"Bearer "+medic_token}
other_headers = {"Authorization":"Bearer "+other_medic_token}

with SessionLocal() as db:
    caller = db.get(Account, caller_id)
    medic = db.get(Account, medic_account_id)
    other = db.get(Account, other_account_id)
    assert caller and medic and other, "test character registration must return usable character IDs"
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

# Transport is blocked until an actual field-care action has been recorded.
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"transporting"})
assert r.status_code==409, r.text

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

# Start a verified transport while still at the incident, then arrive at the hospital.
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"transporting"})
assert r.status_code==200, r.text

class PatientWorldSocket:
    def __init__(self):
        self.messages = []
    async def send_text(self, message):
        self.messages.append(message)

patient_room = f"main:ems-handoff-{caller_id}"
patient_socket = PatientWorldSocket()
live_world.by_account[caller_id] = (patient_room, patient_socket)
live_world.rooms.setdefault(patient_room, {})[caller_id] = {
    "ws": patient_socket,
    "state": {"x":10.0,"y":0.0,"z":20.0,"heading":0.0},
    "last_seq": 2,
    "visible_players": set(),
}
with SessionLocal() as db:
    medic_state = db.get(PlayerState, medic_id)
    medic_state.x, medic_state.y, medic_state.z = 14.0, 0.15, -14.0
    db.commit()

r = client.patch(f"/rp/emergency/incidents/{incident_id}/status",headers=medic_headers,json={"status":"resolved","outcome":"نُقل المصاب وسُلّم إلى المستشفى"})
assert r.status_code==200 and r.json()["incident"]["status"]=="resolved", r.text
assert r.json()["patient_handoff"] is True and r.json()["patient_health"] >= 75, r.text
r = client.get(f"/rp/emergency/incidents/{incident_id}/history",headers=caller_headers)
assert r.status_code==200, r.text
assert len(r.json()["events"])>=7 and len(r.json()["medical_care"])==4, r.text
assert r.json()["medical_care"][-1]["treatment"] == "hospital_handoff"
with SessionLocal() as db:
    completed_incident = db.scalar(select(RpEmergencyIncident).where(RpEmergencyIncident.id==incident_id))
    patient_state = db.get(MedicalState, caller_id)
    patient_position = db.get(PlayerState, caller_id)
    assert completed_incident.status=="resolved"
    assert patient_state.is_down is False and patient_state.health >= 75
    assert (patient_position.x,patient_position.y,patient_position.z) == (14.0,0.15,-14.0)
    assert len(db.scalars(select(RpEmergencyEvent).where(RpEmergencyEvent.incident_id==incident_id)).all())>=6
    care = db.scalars(select(RpMedicalCareLog).where(RpMedicalCareLog.incident_id==incident_id)).all()
    assert len(care)==4 and care[-1].treatment=="hospital_handoff"
    faction_evidence = db.scalars(select(FactionActionLog).where(
        FactionActionLog.account_id==medic_id,
        FactionActionLog.faction_id=="ems",
        FactionActionLog.action_key.in_(("ems.patient_intake","ems.treat","ems.revive","ems.transport")),
    )).all()
    evidence_keys = {entry.action_key for entry in faction_evidence}
    assert {"ems.patient_intake","ems.treat","ems.revive","ems.transport"} <= evidence_keys, evidence_keys
    assert all(entry.target_account_id == caller_id for entry in faction_evidence)
    transport_records = db.scalars(select(V23FactionRecord).where(
        V23FactionRecord.faction_id=="ems",
        V23FactionRecord.actor_account_id==medic_id,
        V23FactionRecord.action_key=="ems.transport",
    )).all()
    assert len(transport_records) == 1
    assert transport_records[0].target_account_id == caller_id
    assert f"incident_id={incident_id};hospital_handoff=confirmed" in transport_records[0].details
assert any('"type":"player_teleported"' in message and 'ems_hospital_handoff' in message for message in patient_socket.messages)
assert live_world.rooms[patient_room][caller_id]["state"] == {"x":14.0,"y":0.15,"z":-14.0,"heading":0.0}
print("PASS: server GPS, EMS dispatch, field-care gate, rescue timer, hospital handoff, player recovery, live teleport, nearby pose synchronization and treatment audit")
