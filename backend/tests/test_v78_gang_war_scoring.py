"""V78 verified gang-war score and finalization tests."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v78_gang_war.db")
os.environ["JWT_SECRET"] = "test-only-v78-gang-war-scoring-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal
import app.main as main_module
from app.v78_gang_war_scoring import record_verified_activity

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
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    _qualify_gang_founder(account_id)
    return account_id, {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def create_gang(suffix, prefix):
    account_id, headers = register(f"v78-war-{prefix}-{suffix}@test.invalid", f"War {prefix[:5]} {suffix[:5]}")
    response = client.post("/v24/gangs", headers=headers, json={
        "name": f"V78 War {prefix} {suffix}", "tag": ("W" + prefix[:3].upper() + suffix.upper().replace("-", ""))[:8]
    })
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        gang_id = db.execute(text(
            "SELECT gang_id FROM v24_gang_members WHERE account_id=:a AND active=1"
        ), {"a": account_id}).scalar_one()
    return int(gang_id), account_id, headers


def start_war(prefix):
    left_id, left_account, left_headers = create_gang("left", prefix)
    right_id, right_account, right_headers = create_gang("right", prefix)
    proposal = client.post("/v77/gangs/wars/propose", headers=left_headers,
        json={"target_gang_id": right_id})
    assert proposal.status_code == 200, proposal.text
    war_id = proposal.json()["war_id"]
    accepted = client.post(f"/v77/gangs/wars/{war_id}/accept", headers=right_headers)
    assert accepted.status_code == 200, accepted.text
    return war_id, (left_id, left_account, left_headers), (right_id, right_account, right_headers)


def test_only_server_verified_completed_activity_creates_one_score_event():
    war_id, left, right = start_war("score")
    left_id, left_account, _ = left
    with SessionLocal() as db:
        result = record_verified_activity(db, activity_id=88001, gang_id=left_id,
            account_id=left_account, activity_key="industrial", completed_at=accepted_now(db, war_id))
        db.commit()
        assert result == {"war_id": war_id, "points_added": 100, "duplicate": False}
        duplicate = record_verified_activity(db, activity_id=88001, gang_id=left_id,
            account_id=left_account, activity_key="industrial", completed_at=accepted_now(db, war_id))
        db.commit()
        assert duplicate == {"war_id": war_id, "points_added": 0, "duplicate": True}
    score = client.get(f"/v78/gangs/wars/{war_id}/score", headers=left[2])
    assert score.status_code == 200, score.text
    payload = score.json()
    assert payload["left"]["points"] == 100
    assert payload["left"]["verified_activities"] == 1
    assert payload["right"]["points"] == 0
    assert payload["scoring_policy"]["client_submitted_scores"] is False
    assert payload["scoring_policy"]["training_attendance_counts"] is False


def accepted_now(db, war_id):
    return int(db.execute(text("SELECT accepted_at FROM v77_gang_wars WHERE id=:w"),
                          {"w": war_id}).scalar_one())


def test_activity_completed_before_war_acceptance_cannot_score():
    war_id, left, _ = start_war("prewar")
    left_id, left_account, _ = left
    with SessionLocal() as db:
        accepted_at = accepted_now(db, war_id)
        result = record_verified_activity(db, activity_id=88003, gang_id=left_id,
            account_id=left_account, activity_key="industrial",
            completed_at=accepted_at - 1)
        db.commit()
        assert result is None
        event_count = db.execute(text(
            "SELECT COUNT(*) FROM v78_gang_war_score_events WHERE war_id=:w"
        ), {"w": war_id}).scalar_one()
        score_count = db.execute(text(
            "SELECT COUNT(*) FROM v78_gang_war_scores WHERE war_id=:w"
        ), {"w": war_id}).scalar_one()
        assert int(event_count) == 0
        assert int(score_count) == 0


def test_war_finalization_requires_expiry_and_is_idempotent():
    war_id, left, right = start_war("finalize")
    left_id, left_account, left_headers = left
    with SessionLocal() as db:
        record_verified_activity(db, activity_id=88002, gang_id=left_id,
            account_id=left_account, activity_key="smuggling", completed_at=accepted_now(db, war_id))
        db.execute(text("UPDATE v77_gang_wars SET ends_at=0 WHERE id=:w"), {"w": war_id})
        db.commit()

    finalized = client.post(f"/v78/gangs/wars/{war_id}/finalize", headers=left_headers)
    assert finalized.status_code == 200, finalized.text
    assert finalized.json()["result"]["status"] == "decided"
    assert finalized.json()["result"]["winner_gang_id"] == left_id

    repeated = client.post(f"/v78/gangs/wars/{war_id}/finalize", headers=right[2])
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["already_finalized"] is True
    assert repeated.json()["result"]["winner_gang_id"] == left_id


def test_finalization_rejects_early_and_nonmember_cannot_read_score():
    war_id, left, right = start_war("early")
    early = client.post(f"/v78/gangs/wars/{war_id}/finalize", headers=left[2])
    assert early.status_code == 409

    _, outsider_headers = register("v78-war-early-outsider@test.invalid", "Outsider")
    hidden = client.get(f"/v78/gangs/wars/{war_id}/score", headers=outsider_headers)
    assert hidden.status_code == 403
