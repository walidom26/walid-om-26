import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "medical_supply.db")
os.environ["JWT_SECRET"] = "test-only-v57-medical-supply-secret-000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, FactionMembership, PlayerState, MedicalState, PlayerItem, RpMedicalSupplyIssue, RpMedicalCareLog

client = TestClient(app, client=("127.0.0.57", 8000))


def register(email, name):
    response = client.post("/auth/register", json={
        "email": email,
        "password": "StrongPass!12345",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


caller_headers = register("patient@medical-v57.test", "Patient")
medic_headers = register("medic@medical-v57.test", "Medic")

with SessionLocal() as db:
    caller = db.scalar(select(Account).where(Account.email == "patient@medical-v57.test"))
    medic = db.scalar(select(Account).where(Account.email == "medic@medical-v57.test"))
    db.add_all([
        PlayerState(account_id=caller.id, x=10, y=0, z=20),
        PlayerState(account_id=medic.id, x=11, y=0, z=20),
        FactionMembership(account_id=medic.id, faction_id="ems", rank=6, on_duty=True),
        MedicalState(account_id=caller.id, health=50, is_down=False),
    ])
    db.commit()
    caller_id, medic_id = caller.id, medic.id

# Supply issue is server-authoritative, requires on-duty EMS membership and is daily-limited.
r = client.post("/medical/supplies/issue", headers=medic_headers)
assert r.status_code == 200 and r.json()["item_id"] == "medical_kit", r.text
r = client.post("/medical/supplies/issue", headers=medic_headers)
assert r.status_code == 409, r.text
with SessionLocal() as db:
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == medic_id, PlayerItem.item_id == "medical_kit"))
    assert item is not None and item.quantity == 1
    assert db.scalar(select(RpMedicalSupplyIssue).where(RpMedicalSupplyIssue.account_id == medic_id)) is not None

# A separate caller creates an incident; the medic must claim it and arrive before treatment.
r = client.post("/rp/emergency/incidents", headers=caller_headers, json={
    "service": "ems", "category": "medical", "description": "Patient needs medical assistance"
})
assert r.status_code == 200, r.text
incident_id = r.json()["incident"]["id"]
r = client.post(f"/rp/emergency/incidents/{incident_id}/claim", headers=medic_headers)
assert r.status_code == 200, r.text
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status", headers=medic_headers, json={"status": "enroute"})
assert r.status_code == 200, r.text
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status", headers=medic_headers, json={"status": "on_scene"})
assert r.status_code == 200, r.text

# Kit treatment consumes one server inventory item and records the health change exactly once.
r = client.post(f"/rp/emergency/incidents/{incident_id}/treat", headers=medic_headers, json={"treatment": "medical_kit"})
assert r.status_code == 200 and r.json()["health_after"] == 72, r.text
r = client.post(f"/rp/emergency/incidents/{incident_id}/treat", headers=medic_headers, json={"treatment": "medical_kit"})
assert r.status_code == 409, r.text
with SessionLocal() as db:
    item = db.scalar(select(PlayerItem).where(PlayerItem.account_id == medic_id, PlayerItem.item_id == "medical_kit"))
    assert item is None or item.quantity == 0
    care = db.scalar(select(RpMedicalCareLog).where(RpMedicalCareLog.incident_id == incident_id, RpMedicalCareLog.treatment == "medical_kit"))
    assert care is not None and care.health_before == 50 and care.health_after == 72

# The incident cannot be closed at the scene or midway through transport.
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status", headers=medic_headers, json={"status": "resolved", "outcome": "Premature close"})
assert r.status_code == 409, r.text
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status", headers=medic_headers, json={"status": "transporting", "outcome": "Patient loaded"})
assert r.status_code == 200 and r.json()["incident"]["status"] == "transporting", r.text
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status", headers=medic_headers, json={"status": "resolved", "outcome": "Premature hospital handoff"})
assert r.status_code == 409, r.text
with SessionLocal() as db:
    medic_state = db.get(PlayerState, medic_id)
    medic_state.x, medic_state.y, medic_state.z = 0, -149.75, 9.5
    db.commit()
r = client.patch(f"/rp/emergency/incidents/{incident_id}/status", headers=medic_headers, json={"status": "resolved", "outcome": "Patient handed over at hospital"})
assert r.status_code == 200 and r.json()["incident"]["status"] == "resolved", r.text

print("PASS: daily EMS stockroom issue, on-duty authorization, duplicate prevention, assigned on-scene treatment, inventory consumption and persistent medical care log and verified hospital handoff")
