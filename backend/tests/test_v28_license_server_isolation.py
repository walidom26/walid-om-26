"""V28 driver-license rows are isolated by the selected game server."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_test_db = tempfile.TemporaryDirectory(prefix="wise-v28-license-shards-")
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_db.name) / "licenses.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-v28-license-shards-secret-0000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, FactionMembership

client = TestClient(app)


def _register(email: str, name: str) -> tuple[str, int]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "V28License!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["access_token"], int(payload["account_id"])


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


def test_driver_license_application_exam_and_approval_are_server_scoped():
    applicant_token, applicant_id = _register(
        "v28-shard-applicant@test.invalid", "LicenseApplicant"
    )
    official_token, official_id = _register(
        "v28-shard-official@test.invalid", "LicenseOfficial"
    )
    applicant_headers = _headers(applicant_token)
    official_headers = _headers(official_token)

    with SessionLocal() as db:
        applicant = db.get(Account, applicant_id)
        official = db.get(Account, official_id)
        assert applicant is not None and official is not None
        applicant.server_id = "elite"
        official.server_id = "main"
        db.add(FactionMembership(
            account_id=official_id,
            faction_id="government",
            rank=2,
            on_duty=True,
        ))
        db.commit()

    application = client.post(
        "/rp/civic/licenses/apply",
        headers=applicant_headers,
        json={"license_type": "car"},
    )
    assert application.status_code == 200, application.text
    application_id = int(application.json()["application_id"])

    # An on-duty government official in another shard cannot approve the row.
    cross_shard_decision = client.post(
        f"/rp/civic/licenses/{application_id}/decision",
        headers=official_headers,
        json={"decision": "approve", "reason": "Wrong server must not see this application"},
    )
    assert cross_shard_decision.status_code == 404, cross_shard_decision.text

    questions = client.get("/rp/civic/licenses/exam/questions", headers=applicant_headers)
    assert questions.status_code == 200, questions.text
    answers = [1, 2, 0, 3, 1]
    exam = client.post(
        f"/rp/civic/licenses/{application_id}/written-exam",
        headers=applicant_headers,
        json={"answers": answers},
    )
    assert exam.status_code == 200 and exam.json()["passed"] is True, exam.text

    with SessionLocal() as db:
        official = db.get(Account, official_id)
        assert official is not None
        official.server_id = "elite"
        db.commit()

    decision = client.post(
        f"/rp/civic/licenses/{application_id}/decision",
        headers=official_headers,
        json={"decision": "approve", "reason": "اجتاز الاختبار الكتابي وتم التحقق من الطلب"},
    )
    assert decision.status_code == 200 and decision.json()["status"] == "active", decision.text

    elite_identity = client.get("/rp/civic/identity", headers=applicant_headers)
    assert elite_identity.status_code == 200, elite_identity.text
    assert any(
        row["license_type"] == "car" and row["status"] == "active"
        for row in elite_identity.json()["licenses"]
    )

    # Switching the same character to the main shard must not expose the elite license.
    with SessionLocal() as db:
        applicant = db.get(Account, applicant_id)
        assert applicant is not None
        applicant.server_id = "main"
        db.commit()

    main_identity = client.get("/rp/civic/identity", headers=applicant_headers)
    assert main_identity.status_code == 200, main_identity.text
    assert not any(
        row["license_type"] == "car"
        for row in main_identity.json()["licenses"]
    )
    cross_shard_exam = client.post(
        f"/rp/civic/licenses/{application_id}/written-exam",
        headers=applicant_headers,
        json={"answers": answers},
    )
    assert cross_shard_exam.status_code == 404, cross_shard_exam.text
