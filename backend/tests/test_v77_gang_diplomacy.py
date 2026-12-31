"""V77 gang diplomacy regression tests. Weekly seasons have their own V77 test module."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v77_gang_diplomacy.db")
os.environ["JWT_SECRET"] = "test-only-v77-gang-diplomacy-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, _AUTH_HITS, _AUTH_LOCK
import app.main as main_module
from sqlalchemy import text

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
    # Keep this multi-account fixture independent from the production per-IP throttle.
    with _AUTH_LOCK:
        _AUTH_HITS.clear()
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    _qualify_gang_founder(account_id)
    return account_id, {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def create_gang(suffix):
    account_id, headers = register(f"v77-dip-{suffix}@test.invalid", f"Leader {suffix}")
    response = client.post("/v24/gangs", headers=headers, json={
        "name": f"V77 Diplomacy {suffix}", "tag": f"G{account_id % 10000000:07d}"
    })
    assert response.status_code == 200, response.text
    with SessionLocal() as db:
        gang_id = db.execute(text(
            "SELECT gang_id FROM v24_gang_members WHERE account_id=:a AND active=1"
        ), {"a": account_id}).scalar_one()
    return int(gang_id), account_id, headers


def test_alliance_requires_both_gang_leaders_and_can_be_ended():
    gang_a, _, headers_a = create_gang("alpha")
    gang_b, _, headers_b = create_gang("bravo")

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


def test_alliance_cap_applies_to_both_gangs_and_war_respects_alliance():
    gang_a, _, headers_a = create_gang("cap-a")
    targets = [create_gang(f"cap-{i}") for i in range(1, 5)]
    for target_id, _, target_headers in targets[:3]:
        proposal = client.post("/v77/gangs/alliances/propose", headers=headers_a,
            json={"target_gang_id": target_id})
        assert proposal.status_code == 200, proposal.text
        assert client.post(f"/v77/gangs/alliances/{proposal.json()['alliance_id']}/accept",
            headers=target_headers).status_code == 200

    capped = client.post("/v77/gangs/alliances/propose", headers=headers_a,
        json={"target_gang_id": targets[3][0]})
    assert capped.status_code == 409

    war_blocked = client.post("/v77/gangs/wars/propose", headers=headers_a,
        json={"target_gang_id": targets[0][0]})
    assert war_blocked.status_code == 409


def test_expired_pending_alliances_do_not_consume_alliance_capacity():
    gang_a, _, headers_a = create_gang("expired-cap-a")
    target_gangs = [create_gang(f"expired-cap-{i}") for i in range(1, 5)]
    expired_at = int(__import__("time").time()) - 60
    with SessionLocal() as db:
        for target_id, _, _ in target_gangs[:3]:
            left, right = sorted((gang_a, target_id))
            db.execute(text("""INSERT INTO v77_gang_alliances
                (left_gang_id,right_gang_id,active_pair_key,status,proposed_by,
                 created_at,expires_at)
                VALUES(:l,:r,:pair,'pending',:actor,:created,:expires)"""),
                {"l": left, "r": right, "pair": f"{left}:{right}",
                 "actor": 1, "created": expired_at - 3600,
                 "expires": expired_at})
        db.commit()

    proposal = client.post("/v77/gangs/alliances/propose", headers=headers_a,
        json={"target_gang_id": target_gangs[3][0]})
    assert proposal.status_code == 200, proposal.text
    with SessionLocal() as db:
        stale = db.execute(text("""SELECT COUNT(*) FROM v77_gang_alliances
            WHERE (left_gang_id=:g OR right_gang_id=:g)
              AND status='pending' AND expires_at<=:now"""),
            {"g": gang_a, "now": int(__import__("time").time())}).scalar_one()
        assert int(stale) == 3


def test_alliance_accept_rechecks_capacity_for_both_gangs():
    gang_a, _, headers_a = create_gang("accept-cap-a")
    gang_b, _, headers_b = create_gang("accept-cap-b")
    partners = [create_gang(f"accept-cap-p{i}") for i in range(1, 4)]

    for partner_id, _, partner_headers in partners[:2]:
        proposed = client.post("/v77/gangs/alliances/propose", headers=headers_b,
            json={"target_gang_id": partner_id})
        assert proposed.status_code == 200, proposed.text
        accepted = client.post(f"/v77/gangs/alliances/{proposed.json()['alliance_id']}/accept",
            headers=partner_headers)
        assert accepted.status_code == 200, accepted.text

    incoming = client.post("/v77/gangs/alliances/propose", headers=headers_a,
        json={"target_gang_id": gang_b})
    assert incoming.status_code == 200, incoming.text

    # Simulate another concurrently accepted/queued agreement arriving after proposal.
    with SessionLocal() as db:
        left, right = sorted((gang_b, partners[2][0]))
        db.execute(text("""INSERT INTO v77_gang_alliances
            (left_gang_id,right_gang_id,active_pair_key,status,proposed_by,created_at,expires_at,accepted_at)
            VALUES(:l,:r,:pair,'active',:actor,:now,:expires,:now)"""),
            {"l": left, "r": right, "pair": f"{left}:{right}",
             "actor": partners[2][1], "now": int(__import__("time").time()),
             "expires": int(__import__("time").time()) + 86400})
        db.commit()

    accepted = client.post(f"/v77/gangs/alliances/{incoming.json()['alliance_id']}/accept",
        headers=headers_b)
    assert accepted.status_code == 409
    with SessionLocal() as db:
        state = db.execute(text("SELECT status FROM v77_gang_alliances WHERE id=:i"),
            {"i": incoming.json()["alliance_id"]}).scalar_one()
        assert state == "pending"


def test_war_requires_target_leadership_acceptance_and_has_fixed_term():
    gang_a, _, headers_a = create_gang("war-a")
    gang_b, _, headers_b = create_gang("war-b")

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


def test_war_proposal_can_be_rejected_and_pair_lock_is_released():
    gang_a, _, headers_a = create_gang("reject-a")
    gang_b, _, headers_b = create_gang("reject-b")
    proposed = client.post("/v77/gangs/wars/propose", headers=headers_a,
        json={"target_gang_id": gang_b})
    war_id = proposed.json()["war_id"]
    rejected = client.post(f"/v77/gangs/wars/{war_id}/reject", headers=headers_b)
    assert rejected.status_code == 200 and rejected.json()["status"] == "rejected"
    again = client.post(f"/v77/gangs/wars/{war_id}/accept", headers=headers_b)
    assert again.status_code == 409
    retry = client.post("/v77/gangs/wars/propose", headers=headers_b,
        json={"target_gang_id": gang_a})
    assert retry.status_code == 200


def test_diplomacy_endpoints_require_active_gang_membership():
    _, headers = register("v77-dip-outsider@test.invalid", "Civilian")
    assert client.get("/v77/gangs/diplomacy", headers=headers).status_code == 403
    assert client.post("/v77/gangs/alliances/propose", headers=headers,
        json={"target_gang_id": 1}).status_code == 403

def test_each_gang_can_participate_in_only_one_pending_or_active_war():
    gang_a, _, headers_a = create_gang("exclusive-a")
    gang_b, _, headers_b = create_gang("exclusive-b")
    gang_c, _, _ = create_gang("exclusive-c")
    proposal = client.post("/v77/gangs/wars/propose", headers=headers_a,
        json={"target_gang_id": gang_b})
    assert proposal.status_code == 200, proposal.text
    accepted = client.post(f"/v77/gangs/wars/{proposal.json()['war_id']}/accept",
        headers=headers_b)
    assert accepted.status_code == 200, accepted.text

    source_busy = client.post("/v77/gangs/wars/propose", headers=headers_a,
        json={"target_gang_id": gang_c})
    target_busy = client.post("/v77/gangs/wars/propose", headers=headers_b,
        json={"target_gang_id": gang_c})
    assert source_busy.status_code == 409
    assert target_busy.status_code == 409

