import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "police-v32.db")
os.environ["JWT_SECRET"] = "test-only-police-v32-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, Profile, FactionMembership, FactionMemberUnit, WalletTransaction, CourtCase

client = TestClient(app)


def register(email: str, name: str):
    response = client.post("/auth/register", json={"email": email, "password": "StrongPass123!", "display_name": name})
    assert response.status_code == 200, response.text
    return response.json()["access_token"], response.json()["account_id"]


def headers(token: str):
    return {"Authorization": "Bearer " + token}


police_token, police_id = register("police-v32@test.invalid", "PoliceV32")
citizen_token, citizen_id = register("citizen-v32@test.invalid", "CitizenV32")
reviewer_token, reviewer_id = register("police-v32-reviewer@test.invalid", "PoliceReviewerV32")
police_headers = headers(police_token)
citizen_headers = headers(citizen_token)
reviewer_headers = headers(reviewer_token)

with SessionLocal() as db:
    police_profile = db.scalar(select(Profile).where(Profile.account_id == police_id))
    police_profile.faction = "police"
    db.add(FactionMembership(account_id=police_id, faction_id="police", rank=6, on_duty=True))
    db.add(FactionMemberUnit(account_id=police_id, unit_id="patrol"))
    reviewer_profile = db.scalar(select(Profile).where(Profile.account_id == reviewer_id))
    reviewer_profile.faction = "police"
    db.add(FactionMembership(account_id=reviewer_id, faction_id="police", rank=12, on_duty=True))
    db.commit()

# A patrol report is queued for leadership review; points are awarded only after approval.
board = client.get("/v27/factions/tasks", headers=police_headers)
assert board.status_code == 200, board.text
patrol = next(task for task in board.json()["tasks"] if task["title"] == "دورية ميدانية")
assert patrol["available"] is True
assert client.post("/v27/factions/tasks/claim", headers=police_headers, json={"task_id": patrol["id"]}).status_code == 200
patrol_action = client.post("/v23/police/actions", headers=police_headers, json={"action": "report", "details": "تقرير دورية موثق بعد حجز المهمة."})
assert patrol_action.status_code == 200, patrol_action.text
completed = client.post("/v27/factions/tasks/complete", headers=police_headers, json={"task_id": patrol["id"], "report": "تمت الدورية وتوثيق الملاحظات."})
assert completed.status_code == 200, completed.text
completion_payload = completed.json()
assert completion_payload["status"] == "pending_review"
assert completion_payload["service_points_awarded"] == 0
assert completion_payload["review_required"] is True
assert client.post("/v27/factions/tasks/complete", headers=police_headers, json={"task_id": patrol["id"], "report": "محاولة التكرار."}).status_code == 403
points_before_review = client.get("/v23/police/points", headers=police_headers)
assert points_before_review.status_code == 200 and points_before_review.json()["points"] == 0, points_before_review.text
reviewed = client.post("/v27/factions/tasks/review", headers=reviewer_headers, json={
    "task_id": patrol["id"],
    "decision": "approve",
    "reason": "تم التحقق من سجل الدورية واعتماد الدليل."
})
assert reviewed.status_code == 200 and reviewed.json()["status"] == "completed" and reviewed.json()["points_awarded"] == 20, reviewed.text
assert client.post("/v27/factions/tasks/review", headers=reviewer_headers, json={
    "task_id": patrol["id"],
    "decision": "approve",
    "reason": "محاولة اعتماد مكرر."
}).status_code == 409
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

# Warrant, surrender, custody booking and authorized release are persisted and role checked.
with SessionLocal() as db:
    member = db.get(FactionMembership, police_id)
    member.on_duty = True
    db.get(FactionMemberUnit, police_id).unit_id = "investigations"
    db.commit()
warrant = client.post("/v23/police/warrants", headers=police_headers, json={"target_account_id": citizen_id, "reason": "بلاغ جنائي موثق", "severity": 3, "action": "issue"})
assert warrant.status_code == 200 and warrant.json()["active"] is True, warrant.text
assert client.get("/v23/police/warrants", headers=police_headers).status_code == 200
surrender = client.post("/v23/police/custody/surrender", headers=citizen_headers)
assert surrender.status_code == 200 and surrender.json()["active"] is True, surrender.text
assert client.get("/v23/police/custody/me", headers=citizen_headers).json()["active"] is True
roster = client.get("/v23/police/custody", headers=police_headers)
assert roster.status_code == 200 and any(row["target_account_id"] == citizen_id for row in roster.json())
release = client.post(f"/v23/police/custody/{citizen_id}/release", headers=police_headers)
assert release.status_code == 200, release.text
assert client.get("/v23/police/custody/me", headers=citizen_headers).json()["active"] is False

booking = client.post("/v23/police/custody", headers=police_headers, json={"target_account_id": citizen_id, "reason": "إجراء ضبط موثق", "duration_seconds": 300})
assert booking.status_code == 200 and booking.json()["duration_seconds"] == 300, booking.text
assert client.post("/v23/police/custody", headers=police_headers, json={"target_account_id": citizen_id, "reason": "محاولة توقيف مكرر", "duration_seconds": 300}).status_code == 409
assert client.post(f"/v23/police/custody/{citizen_id}/release", headers=citizen_headers).status_code == 403
with client.websocket_connect("/ws/world/main", headers=citizen_headers) as socket:
    welcome = socket.receive_json()
    assert welcome["type"] == "welcome"
    cell = welcome["resume"]["position"]
    assert cell == {"x": 10.5, "y": -145.15, "z": -10.4, "heading": 0.0}, cell
    socket.send_json({"type": "input", "seq": 1, "x": 1.0, "z": 0.0, "run": False})
    blocked = socket.receive_json()
    assert blocked["type"] == "input_rejected" and blocked["reason"] == "in_custody", blocked

# Investigation records are restricted to the investigation unit, then store case/evidence server-side.
case = client.post("/court/cases", headers=police_headers, json={"defendant_id": citizen_id, "charge": "مخالفة موثقة", "details": "تفاصيل تحقيق موثقة في السجل."})
assert case.status_code == 200, case.text
case_id = case.json()["case_id"]
evidence = client.post(f"/court/cases/{case_id}/evidence", headers=police_headers, json={"evidence_type": "إفادة", "description": "إفادة شاهد محفوظة مع مصدرها."})
assert evidence.status_code == 200, evidence.text
cases = client.get("/court/cases", headers=police_headers)
assert cases.status_code == 200 and any(row["id"] == case_id for row in cases.json())
# Evidence review is available to the investigation unit and case parties, with provenance intact.
evidence_list = client.get(f"/court/cases/{case_id}/evidence", headers=police_headers)
assert evidence_list.status_code == 200 and len(evidence_list.json()) == 1, evidence_list.text
assert evidence_list.json()[0]["submitted_by"] == police_id
assert evidence_list.json()[0]["evidence_type"] == "إفادة"
assert evidence_list.json()[0]["description"] == "إفادة شاهد محفوظة مع مصدرها."
assert client.get(f"/court/cases/{case_id}/evidence", headers=citizen_headers).status_code == 200
outsider_token, outsider_id = register("outsider-v32@test.invalid", "OutsiderV32")
assert client.get(f"/court/cases/{case_id}/evidence", headers=headers(outsider_token)).status_code == 404

# Court fines are atomic: reject insufficient total cash+bank without changing case or wallet.
admin_token, admin_id = register("court-admin-v32@test.invalid", "CourtAdminV32")
with SessionLocal() as db:
    db.get(Account, admin_id).role = "administrator"
    defendant_profile = db.scalar(select(Profile).where(Profile.account_id == citizen_id))
    defendant_profile.cash = 5
    defendant_profile.bank = 7
    db.commit()
court_case = client.post("/court/cases", headers=police_headers, json={"defendant_id": citizen_id, "charge": "اختبار غرامة قضائية", "details": "التحقق من عدم خصم غرامة تتجاوز الرصيد."})
assert court_case.status_code == 200, court_case.text
court_case_id = court_case.json()["case_id"]
rejected_decision = client.patch(f"/admin/court/cases/{court_case_id}", headers=headers(admin_token), json={"decision":"guilty","fine":20,"jail_seconds":0})
assert rejected_decision.status_code == 409, rejected_decision.text
with SessionLocal() as db:
    unchanged_profile = db.scalar(select(Profile).where(Profile.account_id == citizen_id))
    unchanged_case = db.get(CourtCase, court_case_id)
    assert (unchanged_profile.cash, unchanged_profile.bank) == (5, 7)
    assert unchanged_case.status == "pending"
    assert db.scalar(select(WalletTransaction).where(WalletTransaction.account_id == citizen_id, WalletTransaction.kind == "court_fine")) is None
    unchanged_profile.cash = 10
    unchanged_profile.bank = 15
    db.commit()
accepted_decision = client.patch(f"/admin/court/cases/{court_case_id}", headers=headers(admin_token), json={"decision":"guilty","fine":20,"jail_seconds":0})
assert accepted_decision.status_code == 200, accepted_decision.text
with SessionLocal() as db:
    paid_profile = db.scalar(select(Profile).where(Profile.account_id == citizen_id))
    fine_tx = db.scalar(select(WalletTransaction).where(WalletTransaction.account_id == citizen_id, WalletTransaction.kind == "court_fine", WalletTransaction.reason == f"Case #{court_case_id}"))
    assert (paid_profile.cash, paid_profile.bank) == (0, 5)
    assert fine_tx is not None and fine_tx.amount == -20

print("PASS V32 police: eligible-task points are one-time/server-scored; points shop/stock/leases and automatic duty return; warrant/surrender/custody/release permissions and persistence; investigation-only cases and evidence")
_tmp.cleanup()
