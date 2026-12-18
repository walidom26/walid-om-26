"""V77 gang diplomacy and weekly season settlement regression tests."""
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v77_gang_diplomacy.db")
os.environ["JWT_SECRET"] = "test-only-v77-gang-diplomacy-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal
from sqlalchemy import text

client = TestClient(app)


def register(email, name):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    return response.json()["account_id"], {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def create_gang(suffix):
    account_id, headers = register(f"v77-{suffix}@test.invalid", f"Leader {suffix}")
    response = client.post("/v24/gangs", headers=headers, json={
        "name": f"V77 Gang {suffix}", "tag": ("D" + suffix.upper())[:8]
    })
    assert response.status_code == 200, response.text
    gang_id = response.json().get("gang_id", response.json().get("id"))
    if not gang_id:
        with SessionLocal() as db:
            gang_id = db.execute(text(
                "SELECT gang_id FROM v24_gang_members WHERE account_id=:a"
            ), {"a": account_id}).scalar_one()
    return int(gang_id), account_id, headers


def test_alliance_requires_both_gang_leaders_and_can_be_ended():
    gang_a, leader_a, headers_a = create_gang("alpha")
    gang_b, leader_b, headers_b = create_gang("bravo")

    proposed = client.post("/v77/gangs/alliances/propose", headers=headers_a,
        json={"target_gang_id": gang_b})
    assert proposed.status_code == 200, proposed.text
    alliance_id = proposed.json()["alliance_id"]
    assert proposed.json()["status"] == "pending"

    own_accept = client.post(f"/v77/gangs/alliances/{alliance_id}/accept", headers=headers_a)
    assert own_accept.status_code == 403

    accepted = client.post(f"/v77/gangs/alliances/{alliance_id}/accept", headers=headers_b)
    assert accepted.status_code == 200 and accepted.json()["status"] == "active"

    duplicate = client.post("/v77/gangs/alliances/propose", headers=headers_b,
        json={"target_gang_id": gang_a})
    assert duplicate.status_code == 409

    ended = client.post(f"/v77/gangs/alliances/{alliance_id}/end", headers=headers_b)
    assert ended.status_code == 200 and ended.json()["status"] == "ended"

    new_proposal = client.post("/v77/gangs/alliances/propose", headers=headers_b,
        json={"target_gang_id": gang_a})
    assert new_proposal.status_code == 200


def test_alliance_cap_and_war_alliance_exclusion():
    gang_a, _, headers_a = create_gang("cap-a")
    targets = [create_gang(f"cap-{i}") for i in range(1, 5)]
    for target_id, _, target_headers in targets[:3]:
        proposal = client.post("/v77/gangs/alliances/propose", headers=headers_a,
            json={"target_gang_id": target_id})
        assert proposal.status_code == 200
        assert client.post(f"/v77/gangs/alliances/{proposal.json()['alliance_id']}/accept",
            headers=target_headers).status_code == 200

    capped = client.post("/v77/gangs/alliances/propose", headers=headers_a,
        json={"target_gang_id": targets[3][0]})
    assert capped.status_code == 409

    target_id, _, target_headers = targets[0]
    war_blocked = client.post("/v77/gangs/wars/propose", headers=headers_a,
        json={"target_gang_id": target_id})
    assert war_blocked.status_code == 409


def test_war_requires_target_leadership_acceptance_and_has_fixed_term():
    gang_a, leader_a, headers_a = create_gang("war-a")
    gang_b, leader_b, headers_b = create_gang("war-b")

    proposed = client.post("/v77/gangs/wars/propose", headers=headers_a,
        json={"target_gang_id": gang_b})
    assert proposed.status_code == 200, proposed.text
    war_id = proposed.json()["war_id"]

    self_accept = client.post(f"/v77/gangs/wars/{war_id}/accept", headers=headers_a)
    assert self_accept.status_code == 403

    accepted = client.post(f"/v77/gangs/wars/{war_id}/accept", headers=headers_b)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "active"
    assert accepted.json()["ends_at"] - accepted.json()["starts_at"] == 48 * 3600
    assert accepted.json()["scoring"].startswith("disabled_until_server_verified")

    duplicate = client.post("/v77/gangs/wars/propose", headers=headers_b,
        json={"target_gang_id": gang_a})
    assert duplicate.status_code == 409


def test_war_proposal_can_be_rejected_by_target_leadership():
    gang_a, _, headers_a = create_gang("reject-a")
    gang_b, _, headers_b = create_gang("reject-b")
    proposed = client.post("/v77/gangs/wars/propose", headers=headers_a,
        json={"target_gang_id": gang_b})
    war_id = proposed.json()["war_id"]
    rejected = client.post(f"/v77/gangs/wars/{war_id}/reject", headers=headers_b)
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    again = client.post(f"/v77/gangs/wars/{war_id}/accept", headers=headers_b)
    assert again.status_code == 409
    # Rejected proposal releases the pair lock, allowing a new formal proposal.
    retry = client.post("/v77/gangs/wars/propose", headers=headers_b,
        json={"target_gang_id": gang_a})
    assert retry.status_code == 200


def test_weekly_season_is_derived_from_persisted_activity_and_claim_is_idempotent():
    gang_a, _, headers_a = create_gang("season-a")
    gang_b, _, headers_b = create_gang("season-b")

    now = datetime.now(timezone.utc)
    current_start = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0)
    previous_start = int((current_start - timedelta(days=7)).timestamp())

    with SessionLocal() as db:
        for gang_id, count, influence in ((gang_a, 3, 300), (gang_b, 1, 80)):
            for index in range(count):
                db.execute(text("""INSERT INTO v73_gang_activities
                    (gang_id,account_id,activity_key,started_at,completed_at,status,
                     influence_reward,cash_reward,diamond_reward)
                    VALUES(:g,:a,'resources',:s,:c,'completed',:i,100,1)"""),
                    {"g": gang_id, "a": 1, "s": previous_start + index * 600,
                     "c": previous_start + index * 600 + 100,
                     "i": influence // count})
        db.commit()

    current = client.get("/v77/gangs/seasons/current", headers=headers_a)
    assert current.status_code == 200, current.text
    assert current.json()["state"] == "live"

    history = client.get("/v77/gangs/seasons/history", headers=headers_a)
    assert history.status_code == 200
    previous = history.json()["seasons"][0]
    assert previous["standings"][0]["gang_id"] == gang_a
    assert previous["standings"][0]["rank"] == 1

    claim = client.post("/v77/gangs/seasons/previous/claim", headers=headers_a)
    assert claim.status_code == 200, claim.text
    assert claim.json()["rank"] == 1
    assert claim.json()["rewards"] == {"cash": 2500, "diamonds": 30, "influence": 1000}
    duplicate = client.post("/v77/gangs/seasons/previous/claim", headers=headers_a)
    assert duplicate.status_code == 409

    with SessionLocal() as db:
        economy = db.execute(text(
            "SELECT cash,diamonds,influence FROM v73_gang_economy WHERE gang_id=:g"
        ), {"g": gang_a}).mappings().one()
        claim_count = db.execute(text(
            "SELECT COUNT(*) FROM v77_gang_season_claims WHERE gang_id=:g"
        ), {"g": gang_a}).scalar_one()
        assert economy["cash"] == 2500
        assert economy["diamonds"] == 30
        assert economy["influence"] == 1000
        assert claim_count == 1


def test_diplomacy_and_season_endpoints_require_active_gang_membership():
    _, headers = register("v77-outsider@test.invalid", "Civilian")
    assert client.get("/v77/gangs/diplomacy", headers=headers).status_code == 403
    assert client.get("/v77/gangs/seasons/current", headers=headers).status_code == 403
