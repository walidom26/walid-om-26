"""V56 faction facility and professional certification tests."""
import os, tempfile
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v56.db")
os.environ["JWT_SECRET"] = "test-only-secret-not-for-production-000000000000"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, Account, FactionMembership, SessionLocal

client = TestClient(app)

def register(email, name):
    response = client.post("/auth/register", json={"email":email,"password":"StrongPass!123","display_name":name})
    assert response.status_code == 200, response.text
    return {"Authorization":"Bearer "+response.json()["access_token"]}

def aid(email):
    with SessionLocal() as db:
        return db.scalar(select(Account).where(Account.email==email)).id

def set_member(account_id, faction, rank, duty=True):
    with SessionLocal() as db:
        db.add(FactionMembership(account_id=account_id,faction_id=faction,rank=rank,on_duty=duty))
        db.commit()

def test_v56_facility_room_access_requires_faction_duty_rank_and_unit():
    member_headers=register("v56-officer@test.invalid","officer")
    member_id=aid("v56-officer@test.invalid")
    set_member(member_id,"police",2,True)
    catalog=client.get("/v56/facilities",headers=member_headers)
    assert catalog.status_code==200
    police=next(x for x in catalog.json()["facilities"] if x["key"]=="police_hq")
    assert len(police["floors"])==3
    allowed=client.post("/v56/facilities/police_hq/rooms/dispatch/enter",headers=member_headers)
    assert allowed.status_code==200,allowed.text
    denied=client.post("/v56/facilities/police_hq/rooms/command_suite/enter",headers=member_headers)
    assert denied.status_code==403
    with SessionLocal() as db:
        db.get(FactionMembership,member_id).on_duty=False
        db.commit()
    off_duty=client.post("/v56/facilities/police_hq/rooms/dispatch/enter",headers=member_headers)
    assert off_duty.status_code==403

def test_v56_training_is_rank_gated_and_command_reviewed():
    member_headers=register("v56-trainee@test.invalid","trainee")
    leader_headers=register("v56-chief@test.invalid","chief")
    member_id=aid("v56-trainee@test.invalid")
    leader_id=aid("v56-chief@test.invalid")
    set_member(member_id,"police",2,True)
    set_member(leader_id,"police",12,True)
    catalog=client.get("/v56/training/catalog",headers=member_headers).json()
    assert next(c for c in catalog["courses"] if c["key"]=="field_first_aid")["eligible"] is True
    denied=client.post("/v56/training/enroll",headers=member_headers,json={"course_key":"evidence_chain"})
    assert denied.status_code==403
    enrolled=client.post("/v56/training/enroll",headers=member_headers,json={"course_key":"field_first_aid"})
    assert enrolled.status_code==200,enrolled.text
    enrollment_id=enrolled.json()["enrollment_id"]
    self_review=client.post(f"/v56/training/{enrollment_id}/review",headers=member_headers,json={"decision":"approve","note":"اختبار اعتماد ذاتي"})
    assert self_review.status_code==403
    pending=client.get("/v56/training/pending",headers=leader_headers)
    assert pending.status_code==200 and pending.json()["requests"][0]["id"]==enrollment_id
    approved=client.post(f"/v56/training/{enrollment_id}/review",headers=leader_headers,json={"decision":"approve","note":"اجتاز التدريب العملي"})
    assert approved.status_code==200,approved.text
    assert approved.json()["status"]=="scheduled"
    assessed=client.post(f"/v56/training/{enrollment_id}/assess",headers=leader_headers,json={"result":"passed","note":"اجتاز الاختبار النظري والتطبيقي"})
    assert assessed.status_code==200,assessed.text
    assert assessed.json()["status"]=="certified"
    mine=client.get("/v56/training/me",headers=member_headers)
    assert mine.json()["enrollments"][0]["status"]=="certified"


def test_v56_government_media_and_gang_facilities_are_real_faction_scoped():
    cases = [
        ("v56-gov@test.invalid", "government", "government_hall", "citizen_services", "executive_suite", 1),
        ("v56-media@test.invalid", "media", "media_center", "newsroom", "editor_office", 1),
        ("v56-gang@test.invalid", "gang", "gang_hq", "common_room", "leader_suite", 1),
    ]
    for email, faction, facility, public_room, restricted_room, rank in cases:
        headers = register(email, faction)
        set_member(aid(email), faction, rank, True)
        catalog = client.get("/v56/facilities", headers=headers)
        assert catalog.status_code == 200
        keys = {item["key"] for item in catalog.json()["facilities"]}
        assert facility in keys
        assert len(keys) == 1
        allowed = client.post(f"/v56/facilities/{facility}/rooms/{public_room}/enter", headers=headers)
        assert allowed.status_code == 200, allowed.text
        denied = client.post(f"/v56/facilities/{facility}/rooms/{restricted_room}/enter", headers=headers)
        assert denied.status_code == 403


def test_v56_training_reviews_are_isolated_by_server():
    leader_headers = register("v56-isolation-chief@test.invalid", "Local Chief")
    remote_headers = register("v56-isolation-trainee@test.invalid", "Remote Trainee")
    leader_id = aid("v56-isolation-chief@test.invalid")
    remote_id = aid("v56-isolation-trainee@test.invalid")
    with SessionLocal() as db:
        db.get(Account, remote_id).server_id = "elite"
        db.commit()
    set_member(leader_id, "police", 12, True)
    set_member(remote_id, "police", 2, True)
    enrolled = client.post("/v56/training/enroll", headers=remote_headers,
                           json={"course_key":"field_first_aid"})
    assert enrolled.status_code == 200, enrolled.text
    enrollment_id = enrolled.json()["enrollment_id"]

    pending = client.get("/v56/training/pending", headers=leader_headers)
    assert pending.status_code == 200
    assert all(row["id"] != enrollment_id for row in pending.json()["requests"])
    review = client.post(f"/v56/training/{enrollment_id}/review", headers=leader_headers,
                         json={"decision":"approve","note":"cross-server review must fail"})
    assert review.status_code == 404, review.text
    with SessionLocal() as db:
        status = db.execute(__import__("sqlalchemy").text(
            "SELECT status FROM v56_training_enrollments WHERE id=:id"
        ), {"id": enrollment_id}).scalar_one()
        assert status == "pending"
