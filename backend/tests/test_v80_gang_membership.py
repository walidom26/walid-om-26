"""V80 gang membership lifecycle, rank authority, discipline and audit tests."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v80_membership.db")
os.environ["JWT_SECRET"] = "test-only-v80-gang-membership-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal
import app.main as main_module

# Membership tests create several accounts in one isolated suite; auth throttling
# has separate coverage and is raised here to avoid coupling tests to request count.
main_module._AUTH_WINDOWS["/auth/register"] = (100, 3600)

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

_case = 0


def register(email, display_name):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": display_name
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    with SessionLocal() as db:
        profile = db.get(main_module.Profile, account_id)
        assert profile is not None
        profile.level = max(8, int(profile.level or 1))
        identity_model = main_module._v100_civic["CivicIdentityCard"]
        license_model = main_module._v100_civic["CivicLicense"]
        now = 1_800_000_000
        db.add(identity_model(account_id=account_id, card_number=f"WC-TEST-{account_id:08d}",
            display_name=display_name[:24], signature=display_name[:24], issued_at=now))
        db.add(license_model(account_id=account_id, license_type="driving", issued_at=now, training_session_id=0))
        db.add(license_model(account_id=account_id, license_type="weapon", issued_at=now, training_session_id=0))
        db.commit()
    return account_id, {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def setup_gang():
    global _case
    _case += 1
    suffix = str(_case)
    leader_id, leader_headers = register(f"v80-leader-{suffix}@test.invalid", "V80 Leader")
    _qualify_gang_founder(leader_id if "leader_id" in locals() else account_id)
    created = client.post("/v24/gangs", headers=leader_headers, json={
        "name": f"V80 Governance Gang {suffix}", "tag": f"V8{suffix}"
    })
    assert created.status_code == 200, created.text
    gang_id = int(created.json()["gang_id"])
    member_id, member_headers = register(f"v80-member-{suffix}@test.invalid", "V80 Member")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:member,'member',0,1)"""),
            {"gang": gang_id, "member": member_id})
        db.commit()
    return gang_id, leader_id, leader_headers, member_id, member_headers


def test_invite_acceptance_and_duplicate_invitation_are_atomic():
    _, _, leader_headers, _, _ = setup_gang()
    target_id, target_headers = register("v80-invitee@test.invalid", "V80 Invitee")
    first = client.post("/v80/gangs/invites", headers=leader_headers, json={"account_id": target_id})
    assert first.status_code == 200, first.text
    duplicate = client.post("/v80/gangs/invites", headers=leader_headers, json={"account_id": target_id})
    assert duplicate.status_code == 409
    inbox = client.get("/v80/gangs/invites", headers=target_headers)
    assert inbox.status_code == 200 and len(inbox.json()["invites"]) == 1
    accepted = client.post("/v80/gangs/invites/accept", headers=target_headers,
        json={"invite_id": first.json()["invite_id"]})
    assert accepted.status_code == 200, accepted.text
    repeated = client.post("/v80/gangs/invites/accept", headers=target_headers,
        json={"invite_id": first.json()["invite_id"]})
    assert repeated.status_code == 409
    members = client.get("/v80/gangs/members", headers=leader_headers)
    assert members.status_code == 200 and members.json()["member_count"] == 3


def test_gang_capacity_is_hard_limited_to_25_under_invite_acceptance():
    gang_id, _, leader_headers, _, _ = setup_gang()
    with SessionLocal() as db:
        existing = db.execute(text(
            "SELECT COUNT(*) FROM v24_gang_members WHERE gang_id=:gang AND active=1"
        ), {"gang": gang_id}).scalar_one()
    # Fill the roster to 24, leaving exactly one available place.
    for index in range(24 - int(existing)):
        member_id, _ = register(
            f"v80-capacity-{_case}-{index}@test.invalid", "V80 Capacity Member"
        )
        with SessionLocal() as db:
            db.execute(text("""INSERT INTO v24_gang_members
                (gang_id,account_id,rank,joined_at,active)
                VALUES(:gang,:member,'member',:joined,1)"""),
                {"gang": gang_id, "member": member_id, "joined": index})
            db.commit()

    first_id, first_headers = register("v80-capacity-first@test.invalid", "V80 First Invite")
    second_id, second_headers = register("v80-capacity-second@test.invalid", "V80 Second Invite")
    first_invite = client.post("/v80/gangs/invites", headers=leader_headers,
        json={"account_id": first_id})
    second_invite = client.post("/v80/gangs/invites", headers=leader_headers,
        json={"account_id": second_id})
    assert first_invite.status_code == 200, first_invite.text
    assert second_invite.status_code == 200, second_invite.text

    accepted = client.post("/v80/gangs/invites/accept", headers=first_headers,
        json={"invite_id": first_invite.json()["invite_id"]})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["member_count"] == 25
    assert accepted.json()["member_limit"] == 25

    blocked = client.post("/v80/gangs/invites/accept", headers=second_headers,
        json={"invite_id": second_invite.json()["invite_id"]})
    assert blocked.status_code == 409
    roster = client.get("/v80/gangs/members", headers=leader_headers)
    assert roster.status_code == 200
    assert roster.json()["member_count"] == 25
    assert roster.json()["member_limit"] == 25
    third_id, _ = register("v80-capacity-third@test.invalid", "V80 Third Invite")
    full_invite = client.post("/v80/gangs/invites", headers=leader_headers,
        json={"account_id": third_id})
    assert full_invite.status_code == 409


def test_rank_authority_and_member_removal_are_enforced():
    _, _, leader_headers, member_id, member_headers = setup_gang()
    promoted = client.post("/v80/gangs/members/rank", headers=leader_headers,
        json={"account_id": member_id, "rank": "captain"})
    assert promoted.status_code == 200 and promoted.json()["rank"] == "captain"
    forbidden = client.post("/v80/gangs/members/rank", headers=member_headers,
        json={"account_id": member_id, "rank": "recruit"})
    assert forbidden.status_code == 403
    removed = client.post("/v80/gangs/members/remove", headers=leader_headers,
        json={"account_id": member_id, "reason": "مخالفة قواعد العصابة بشكل متكرر"})
    assert removed.status_code == 200
    assert client.get("/v80/gangs/members", headers=member_headers).status_code == 403


def test_member_removal_immediately_revokes_active_hq_session():
    _, _, leader_headers, member_id, member_headers = setup_gang()
    entered = client.post("/v73/gangs/hq/enter", headers=member_headers)
    assert entered.status_code == 200, entered.text
    token = entered.json()["session_token"]

    removed = client.post("/v80/gangs/members/remove", headers=leader_headers,
        json={"account_id": member_id, "reason": "إزالة العضو بعد مخالفة قواعد العصابة"})
    assert removed.status_code == 200, removed.text

    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=member_headers,
        json={"session_token": token})
    assert heartbeat.status_code == 404
    with SessionLocal() as db:
        session = db.execute(text("""SELECT status,end_reason FROM v85_gang_hq_sessions
            WHERE account_id=:account"""), {"account": member_id}).mappings().one()
        event = db.execute(text("""SELECT action,reason FROM v85_gang_hq_access_log
            WHERE account_id=:account AND action='session_revoked'
            ORDER BY id DESC LIMIT 1"""), {"account": member_id}).mappings().one()
    assert session["status"] == "revoked"
    assert session["end_reason"] == "membership_removed"
    assert event["reason"] == "membership_removed"


def test_voluntary_leave_immediately_revokes_active_hq_session():
    _, _, _, member_id, member_headers = setup_gang()
    entered = client.post("/v73/gangs/hq/enter", headers=member_headers)
    assert entered.status_code == 200, entered.text
    token = entered.json()["session_token"]
    left = client.post("/v80/gangs/leave", headers=member_headers,
        json={"reason": "مغادرة العصابة بطلب شخصي من العضو"})
    assert left.status_code == 200, left.text
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=member_headers,
        json={"session_token": token})
    assert heartbeat.status_code == 404
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v85_gang_hq_sessions WHERE account_id=:a"),
            {"a": member_id}).scalar_one()
    assert status == "revoked"


def test_three_warning_removal_immediately_revokes_active_hq_session():
    _, _, leader_headers, member_id, member_headers = setup_gang()
    entered = client.post("/v73/gangs/hq/enter", headers=member_headers)
    assert entered.status_code == 200, entered.text
    token = entered.json()["session_token"]
    for reason in ("ترك الحراسة دون إذن", "إفشاء معلومات العصابة", "تكرار مخالفة التعليمات"):
        response = client.post("/v80/gangs/members/warnings", headers=leader_headers,
            json={"account_id": member_id, "reason": reason})
        assert response.status_code == 200, response.text
    heartbeat = client.post("/v85/gangs/hq/heartbeat", headers=member_headers,
        json={"session_token": token})
    assert heartbeat.status_code == 404
    with SessionLocal() as db:
        session = db.execute(text("""SELECT status,end_reason FROM v85_gang_hq_sessions
            WHERE account_id=:a"""), {"a": member_id}).mappings().one()
    assert session["status"] == "revoked"
    assert session["end_reason"] == "three_active_warnings"


def test_leader_self_rank_is_blocked_and_deputy_cannot_appoint_deputy():
    gang_id, leader_id, leader_headers, member_id, member_headers = setup_gang()
    self_change = client.post("/v80/gangs/members/rank", headers=leader_headers,
        json={"account_id": leader_id, "rank": "recruit"})
    assert self_change.status_code == 403
    appointed = client.post("/v80/gangs/members/rank", headers=leader_headers,
        json={"account_id": member_id, "rank": "deputy"})
    assert appointed.status_code == 200 and appointed.json()["rank"] == "deputy"

    second_id, second_headers = register("v80-second-member@test.invalid", "V80 Second")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:member,'member',0,1)"""),
            {"gang": gang_id, "member": second_id})
        db.commit()
    blocked = client.post("/v80/gangs/members/rank", headers=member_headers,
        json={"account_id": second_id, "rank": "deputy"})
    assert blocked.status_code == 403
    allowed = client.post("/v80/gangs/members/rank", headers=member_headers,
        json={"account_id": second_id, "rank": "captain"})
    assert allowed.status_code == 200 and allowed.json()["rank"] == "captain"


def test_three_active_warnings_remove_member_and_record_audit():
    _, _, leader_headers, member_id, member_headers = setup_gang()
    results = []
    for reason in (
        "ترك موقع الحراسة دون إذن",
        "إفشاء معلومات داخلية للفريق",
        "تكرار مخالفة تعليمات القيادة",
    ):
        response = client.post("/v80/gangs/members/warnings", headers=leader_headers,
            json={"account_id": member_id, "reason": reason})
        assert response.status_code == 200, response.text
        results.append(response.json())
    assert [item["active_warnings"] for item in results] == [1, 2, 3]
    assert results[-1]["member_removed"] is True
    assert client.get("/v80/gangs/members", headers=member_headers).status_code == 403
    audit = client.get("/v80/gangs/audit", headers=leader_headers)
    assert audit.status_code == 200
    assert any(row["action"] == "member_removed_three_warnings" for row in audit.json()["events"])


def test_legacy_rank_mutation_is_disabled():
    _, _, leader_headers, member_id, _ = setup_gang()
    response = client.post("/v73/gangs/members/rank", headers=leader_headers,
        json={"account_id": member_id, "rank": "captain"})
    assert response.status_code == 410


def test_legacy_invite_mutations_are_disabled():
    _, _, leader_headers, _, _ = setup_gang()
    invite = client.post("/v24/gangs/invites", headers=leader_headers, json={"account_id": 999999})
    accept = client.post("/v24/gangs/invites/accept", headers=leader_headers, json={"invite_id": 1})
    assert invite.status_code == 410
    assert accept.status_code == 410


def test_leader_cannot_leave_without_transferring_leadership():
    _, _, leader_headers, _, _ = setup_gang()
    response = client.post("/v80/gangs/leave", headers=leader_headers,
        json={"reason": "طلب مغادرة العصابة لأسباب شخصية"})
    assert response.status_code == 409


def test_cross_server_account_cannot_be_invited_to_gang():
    _, _, leader_headers, _, _ = setup_gang()
    target_id, _ = register("v80-cross-server@test.invalid", "V80 Other Server")
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id": target_id})
        db.commit()
    response = client.post("/v80/gangs/invites", headers=leader_headers,
        json={"account_id": target_id})
    assert response.status_code == 404
    with SessionLocal() as db:
        count = db.execute(text("SELECT COUNT(*) FROM v24_gang_invites WHERE invitee_id=:id"),
            {"id": target_id}).scalar_one()
    assert count == 0


def test_legacy_cross_server_pending_invite_cannot_be_listed_or_accepted():
    gang_id, leader_id, leader_headers, _, _ = setup_gang()
    target_id, target_headers = register("v80-legacy-cross-server@test.invalid", "V80 Other Server")
    now = 1_900_000_000
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id": target_id})
        db.execute(text("""INSERT INTO v24_gang_invites
            (gang_id,inviter_id,invitee_id,status,expires_at,created_at)
            VALUES(:gang,:leader,:target,'pending',:expires,:now)"""),
            {"gang": gang_id, "leader": leader_id, "target": target_id,
             "expires": now + 86400, "now": now})
        db.commit()
    inbox = client.get("/v80/gangs/invites", headers=target_headers)
    assert inbox.status_code == 200 and inbox.json()["invites"] == []
    with SessionLocal() as db:
        invite_id = db.execute(text("SELECT id FROM v24_gang_invites WHERE invitee_id=:id"),
            {"id": target_id}).scalar_one()
    accepted = client.post("/v80/gangs/invites/accept", headers=target_headers,
        json={"invite_id": invite_id})
    assert accepted.status_code == 404
    with SessionLocal() as db:
        membership = db.execute(text("SELECT 1 FROM v24_gang_members WHERE account_id=:id AND active=1"),
            {"id": target_id}).first()
    assert membership is None


def test_cross_server_member_cannot_be_managed_or_listed():
    _, _, leader_headers, member_id, _ = setup_gang()
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id": member_id})
        db.commit()

    assert client.get("/v80/gangs/members", headers=leader_headers).json()["member_count"] == 1
    rank = client.post("/v80/gangs/members/rank", headers=leader_headers,
        json={"account_id": member_id, "rank": "captain"})
    warning = client.post("/v80/gangs/members/warnings", headers=leader_headers,
        json={"account_id": member_id, "reason": "محاولة تعديل عضو من خادم آخر"})
    removal = client.post("/v80/gangs/members/remove", headers=leader_headers,
        json={"account_id": member_id, "reason": "محاولة إزالة عضو من خادم آخر"})
    assert rank.status_code == 404
    assert warning.status_code == 404
    assert removal.status_code == 404
