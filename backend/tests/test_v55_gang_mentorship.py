"""V55 mentorship assignment, server-derived progress and reward security tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v55_mentorship.db")
os.environ["JWT_SECRET"] = "test-only-v55-mentorship-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, Account, JobRun
import app.main as main_module
client = TestClient(app)

def _qualify_gang_founder(account_id: int) -> None:
    """Keep legacy gang-system fixtures aligned with current lawful entry rules."""
    with SessionLocal() as db:
        profile = db.get(main_module.Profile, int(account_id))
        assert profile is not None
        profile.level = max(8, int(profile.level or 1))
        civic = main_module._v100_civic
        card_model = civic["CivicIdentityCard"]
        license_model = civic["CivicLicense"]
        display_name = str(profile.display_name or f"Test {account_id}")
        if db.get(card_model, int(account_id)) is None:
            db.add(card_model(
                account_id=int(account_id),
                card_number=f"WC-TEST-{int(account_id):08d}",
                display_name=display_name[:48],
                signature=display_name[:48],
                issued_at=1_800_000_000,
            ))
        for license_type in ("driving", "weapon"):
            existing = db.query(license_model).filter_by(
                account_id=int(account_id), license_type=license_type
            ).first()
            if existing is None:
                db.add(license_model(
                    account_id=int(account_id), license_type=license_type,
                    issued_at=1_800_000_000, training_session_id=0,
                ))
        db.commit()



def register(email, name):
    response = client.post("/auth/register", json={"email": email, "password": "StrongPass!123", "display_name": name})
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    _qualify_gang_founder(account_id)
    return account_id, {"Authorization": "Bearer " + response.json()["access_token"]}


def setup_gang(suffix):
    leader_id, leader = register(f"leader-{suffix}-v55@test.invalid", "Leader")
    mentor_id, mentor = register(f"mentor-{suffix}-v55@test.invalid", "Mentor")
    mentee_id, mentee = register(f"mentee-{suffix}-v55@test.invalid", "Mentee")
    assert client.post("/v24/gangs", headers=leader, json={"name":f"V55 Mentors {suffix}","tag":"M" + suffix.upper()}).status_code == 200
    invite = client.post("/v80/gangs/invites", headers=leader, json={"account_id":mentor_id})
    assert invite.status_code == 200, invite.text
    invite_id = client.get("/v80/gangs/invites", headers=mentor).json()["invites"][0]["id"]
    assert client.post("/v80/gangs/invites/accept", headers=mentor, json={"invite_id":invite_id}).status_code == 200
    invite = client.post("/v80/gangs/invites", headers=leader, json={"account_id":mentee_id})
    assert invite.status_code == 200, invite.text
    invite_id = client.get("/v80/gangs/invites", headers=mentee).json()["invites"][0]["id"]
    assert client.post("/v80/gangs/invites/accept", headers=mentee, json={"invite_id":invite_id}).status_code == 200
    with SessionLocal() as db:
        db.execute(__import__("sqlalchemy").text("UPDATE v24_gang_members SET rank='officer' WHERE account_id=:a"), {"a":mentor_id})
        db.commit()
    return leader_id, leader, mentor_id, mentor, mentee_id, mentee


def test_mentorship_rewards_require_verified_jobs_and_pay_both_roles():
    _, leader, mentor_id, mentor, mentee_id, mentee = setup_gang("one")
    assigned = client.post("/v55/mentorship", headers=leader, json={"mentor_account_id":mentor_id,"mentee_account_id":mentee_id})
    assert assigned.status_code == 200, assigned.text
    mentorship_id = assigned.json()["mentorship"]["id"]
    locked = client.post(f"/v55/mentorship/{mentorship_id}/claim/1", headers=mentee)
    assert locked.status_code == 409
    with SessionLocal() as db:
        now = int(time.time())
        db.execute(__import__("sqlalchemy").text("UPDATE v55_gang_mentorships SET assigned_at=:assigned WHERE id=:mid"), {"assigned": now - 120, "mid": mentorship_id})
        db.add_all([JobRun(account_id=mentee_id, job_id="taxi_driver", started_at=now-60,
                           completed_at=now+10+i, reward=10, status="completed") for i in range(5)])
        db.commit()
    state = client.get("/v55/mentorship", headers=mentee).json()["mentorships"][0]
    assert state["progress"] == 5
    reward = client.post(f"/v55/mentorship/{mentorship_id}/claim/5", headers=mentee)
    assert reward.status_code == 200 and reward.json()["reward"] == {"cash":350,"xp":50}
    duplicate = client.post(f"/v55/mentorship/{mentorship_id}/claim/5", headers=mentee)
    assert duplicate.status_code == 409
    mentor_reward = client.post(f"/v55/mentorship/{mentorship_id}/claim/5", headers=mentor)
    assert mentor_reward.status_code == 200 and mentor_reward.json()["reward"] == {"cash":250,"xp":35}


def test_mentorship_rejects_non_leader_and_non_member():
    _, leader, mentor_id, mentor, mentee_id, mentee = setup_gang("two")
    # The mentor cannot assign another mentor: only leader/deputy may manage onboarding.
    bad = client.post("/v55/mentorship", headers=mentor, json={"mentor_account_id":mentor_id,"mentee_account_id":mentee_id})
    assert bad.status_code == 403


if __name__ == "__main__":
    test_mentorship_rewards_require_verified_jobs_and_pay_both_roles()
    test_mentorship_rejects_non_leader_and_non_member()
    print("V55_MENTORSHIP_TESTS_PASSED")

def test_faction_duty_does_not_count_as_civilian_mentorship_progress():
    _, leader, mentor_id, _, mentee_id, mentee = setup_gang("three")
    assigned = client.post("/v55/mentorship", headers=leader, json={
        "mentor_account_id":mentor_id,"mentee_account_id":mentee_id
    })
    assert assigned.status_code == 200, assigned.text
    mentorship_id = assigned.json()["mentorship"]["id"]
    with SessionLocal() as db:
        now = int(time.time())
        db.execute(__import__("sqlalchemy").text(
            "UPDATE v55_gang_mentorships SET assigned_at=:assigned WHERE id=:mid"
        ), {"assigned":now-120,"mid":mentorship_id})
        db.add_all([
            JobRun(account_id=mentee_id, job_id="taxi_driver", started_at=now-60, completed_at=now, reward=10, status="completed"),
            JobRun(account_id=mentee_id, job_id="police_patrol", started_at=now-60, completed_at=now, reward=0, status="completed")
        ])
        db.commit()
    state = client.get("/v55/mentorship", headers=mentee).json()["mentorships"][0]
    assert state["progress"] == 1
