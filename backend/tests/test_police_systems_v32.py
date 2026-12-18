import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "police-v32.db")
os.environ["JWT_SECRET"] = "test-only-police-v32-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, Profile, FactionMembership, FactionMemberUnit

client = TestClient(app)


def register(email: str, name: str):
    response = client.post("/auth/register", json={"email": email, "password": "StrongPass123!", "display_name": name})
    assert response.status_code == 200, response.text
    return response.json()["access_token"], response.json()["account_id"]


def headers(token: str):
    return {"Authorization": "Bearer " + token}


police_token, police_id = register("police-v32@test.invalid", "PoliceV32")
citizen_token, citizen_id = register("citizen-v32@test.invalid", "CitizenV32")
police_headers = headers(police_token)
citizen_headers = headers(citizen_token)

with SessionLocal() as db:
    police_profile = db.scalar(select(Profile).where(Profile.account_id == police_id))
    police_profile.faction = "police"
    db.add(FactionMembership(account_id=police_id, faction_id="police", rank=6, on_duty=True))
    db.add(FactionMemberUnit(account_id=police_id, unit_id="patrol"))
    db.commit()

# A pre-authorized server-seeded patrol mission awards points once, only on server-recorded completion.
board = client.get("/v27/factions/tasks", headers=police_headers)
assert board.status_code == 200, board.text
patrol = next(task for task in board.json()["tasks"] if task["title"] == "دورية ميدانية")
assert patrol["available"] is True
assert client.post("/v27/factions/tasks/claim", headers=police_headers, json={"task_id": patrol["id"]}).status_code == 200
completed = client.post("/v27/factions/tasks/complete", headers=police_headers, json={"task_id": patrol["id"], "report": "تمت الدورية وتوثيق الملاحظات."})
assert completed.status_code == 200 and completed.json()["police_points_awarded"] == 20, completed.text
assert client.post("/v27/factions/tasks/complete", headers=police_headers, json={"task_id": patrol["id"], "report": "محاولة التكرار."}).status_code == 403
points = client.get("/v23/police/points", headers=police_headers)
assert points.status_code == 200 and points.json()["points"] == 20, points.text

# Purchase is charged from the server balance; issued equipment is an on-duty lease and returns at duty end.
catalog = client.get("/v23/police/equipment/catalog", headers=police_headers)
assert catalog.status_code == 200 and catalog.json()["points"] == 20
purchase = client.post("/v23/police/equipment/purchase", headers=police_headers, json={"item_id": "radio", "quantity": 1})
assert purchase.status_code == 200 and purchase.json()["points"] == 10, purchase.text
assert client.post("/v23/police/equipment/purchase", headers=police_headers, json={"item_id": "radio", "quantity": 1}).status_code == 409
issued = client.post("/v23/police/equipment/issue", headers=police_headers, json={"item_id": "radio", "quantity": 1})
assert issued.status_code == 200 and issued.json()["quantity"] == 1, issued.text
assert client.post("/v27/factions/duty/end", headers=police_headers).status_code == 200
catalog_after_duty = client.get("/v23/police/equipment/catalog", headers=police_headers)
assert catalog_after_duty.status_code == 200
radio = next(item for item in catalog_after_duty.json()["items"] if item["item_id"] == "radio")
assert radio["issued_quantity"] == 0
assert catalog_after_duty.json()["points"] == 10

# A task completion with the wrong account cannot collect another member's points.
assert client.post("/v27/factions/tasks/complete", headers=citizen_headers, json={"task_id": patrol["id"], "report": "غير مخول"}).status_code in (403, 404)

# Warrant remains in the legacy investigation ledger; all detention now uses one cell-aware service.
with SessionLocal() as db:
    member = db.get(FactionMembership, police_id)
    member.on_duty = True
    db.get(FactionMemberUnit, police_id).unit_id = "investigations"
    db.commit()
warrant = client.post("/v23/police/warrants", headers=police_headers, json={"target_account_id": citizen_id, "reason": "بلاغ جنائي موثق", "severity": 3, "action": "issue"})
assert warrant.status_code == 200 and warrant.json()["active"] is True, warrant.text
assert client.get("/v23/police/warrants", headers=police_headers).status_code == 200
assert client.post("/v23/police/custody/surrender", headers=citizen_headers).status_code == 410
assert client.post("/v23/police/custody", headers=police_headers, json={"target_account_id": citizen_id, "reason": "مسار قديم", "duration_seconds": 300}).status_code == 410

booking_payload = {"target_account_id": citizen_id, "prison_type": "civilian", "reason": "إجراء ضبط موثق", "duration_minutes": 5}
assert client.post("/police/custody", headers=police_headers, json=booking_payload).status_code == 409
cuff = client.post("/police/restraints", headers=police_headers, json={"target_account_id": citizen_id, "action": "cuff", "reason": "تقييد قبل الإيداع"})
assert cuff.status_code == 200 and cuff.json()["restrained"] is True, cuff.text
booking = client.post("/police/custody", headers=police_headers, json=booking_payload)
assert booking.status_code == 200 and booking.json()["cell_number"] == 1, booking.text
assert client.post("/police/custody", headers=police_headers, json=booking_payload).status_code == 409
status = client.get("/police/custody/status", headers=citizen_headers)
assert status.status_code == 200 and status.json()["in_custody"] is True, status.text
assert status.json()["cell_number"] == 1 and status.json()["floor_number"] == 1, status.json()
roster = client.get("/police/custody", headers=police_headers)
assert roster.status_code == 200 and any(row["target_account_id"] == citizen_id for row in roster.json()["items"]), roster.text
with client.websocket_connect("/ws/world/main", headers=citizen_headers) as socket:
    welcome = socket.receive_json()
    assert welcome["type"] == "welcome"
    cell = welcome["resume"]["position"]
    assert cell == {"x": 29.0, "y": -149.75, "z": -53.0, "heading": 0.0}, cell
    socket.send_json({"type": "input", "seq": 1, "x": 1.0, "z": 0.0, "run": False})
    blocked = socket.receive_json()
    assert blocked["type"] == "input_rejected" and blocked["reason"] == "in_custody", blocked
release = client.post(f"/police/custody/{citizen_id}/release", headers=police_headers)
assert release.status_code == 200 and release.json()["success"] is True, release.text
assert client.get("/police/custody/status", headers=citizen_headers).json()["in_custody"] is False
assert client.post(f"/police/custody/{citizen_id}/release", headers=police_headers).status_code == 409

# Investigation records are restricted to the investigation unit, then store case/evidence server-side.
case = client.post("/court/cases", headers=police_headers, json={"defendant_id": citizen_id, "charge": "مخالفة موثقة", "details": "تفاصيل تحقيق موثقة في السجل."})
assert case.status_code == 200, case.text
case_id = case.json()["case_id"]
evidence = client.post(f"/court/cases/{case_id}/evidence", headers=police_headers, json={"evidence_type": "إفادة", "description": "إفادة شاهد محفوظة مع مصدرها."})
assert evidence.status_code == 200, evidence.text
cases = client.get("/court/cases", headers=police_headers)
assert cases.status_code == 200 and any(row["id"] == case_id for row in cases.json())

print("PASS V32 police: eligible-task points are one-time/server-scored; points shop/stock/leases and automatic duty return; warrant/surrender/custody/release permissions and persistence; investigation-only cases and evidence")
_tmp.cleanup()
