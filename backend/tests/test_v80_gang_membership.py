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
_case = 0


def register(email, display_name):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": display_name
    })
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def setup_gang():
    global _case
    _case += 1
    suffix = str(_case)
    leader_id, leader_headers = register(f"v80-leader-{suffix}@test.invalid", "V80 Leader")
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


def test_leave_and_rejoin_clears_previous_custom_rank():
    gang_id, _, leader_headers, member_id, member_headers = setup_gang()
    promoted = client.post("/v80/gangs/members/rank", headers=leader_headers,
        json={"account_id": member_id, "rank": "captain"})
    assert promoted.status_code == 200, promoted.text

    left = client.post("/v80/gangs/leave", headers=member_headers,
        json={"reason": "مغادرة العصابة ثم العودة بعضوية جديدة"})
    assert left.status_code == 200, left.text
    with SessionLocal() as db:
        stale_rank = db.execute(text("""SELECT 1 FROM v73_gang_rank_assignments
            WHERE account_id=:member AND gang_id=:gang"""),
            {"member": member_id, "gang": gang_id}).first()
    assert stale_rank is None

    invite = client.post("/v80/gangs/invites", headers=leader_headers,
        json={"account_id": member_id})
    assert invite.status_code == 200, invite.text
    accepted = client.post("/v80/gangs/invites/accept", headers=member_headers,
        json={"invite_id": invite.json()["invite_id"]})
    assert accepted.status_code == 200, accepted.text
    roster = client.get("/v80/gangs/members", headers=leader_headers)
    assert roster.status_code == 200, roster.text
    rejoined = next(row for row in roster.json()["members"]
                    if row["account_id"] == member_id)
    assert rejoined["effective_rank"] == "recruit"


def test_old_disciplinary_warnings_do_not_carry_into_rejoined_membership():
    gang_id, _, leader_headers, member_id, member_headers = setup_gang()
    for reason in ("ترك موقع الحراسة دون إذن", "تكرار مخالفة تعليمات العصابة"):
        warning = client.post("/v80/gangs/members/warnings", headers=leader_headers,
            json={"account_id": member_id, "reason": reason})
        assert warning.status_code == 200, warning.text
        assert warning.json()["active_warnings"] in (1, 2)

    with SessionLocal() as db:
        old_generation = db.execute(text("""SELECT membership_generation
            FROM v24_gang_members WHERE gang_id=:gang AND account_id=:member"""),
            {"gang": gang_id, "member": member_id}).scalar_one()

    left = client.post("/v80/gangs/leave", headers=member_headers,
        json={"reason": "مغادرة العصابة وإنهاء العضوية السابقة"})
    assert left.status_code == 200, left.text
    invite = client.post("/v80/gangs/invites", headers=leader_headers,
        json={"account_id": member_id})
    assert invite.status_code == 200, invite.text
    accepted = client.post("/v80/gangs/invites/accept", headers=member_headers,
        json={"invite_id": invite.json()["invite_id"]})
    assert accepted.status_code == 200, accepted.text

    with SessionLocal() as db:
        new_generation = db.execute(text("""SELECT membership_generation
            FROM v24_gang_members WHERE gang_id=:gang AND account_id=:member"""),
            {"gang": gang_id, "member": member_id}).scalar_one()
    assert new_generation > old_generation

    fresh_warning = client.post("/v80/gangs/members/warnings", headers=leader_headers,
        json={"account_id": member_id, "reason": "مخالفة جديدة بعد إعادة الانضمام"})
    assert fresh_warning.status_code == 200, fresh_warning.text
    assert fresh_warning.json()["active_warnings"] == 1
    assert fresh_warning.json()["member_removed"] is False

    roster = client.get("/v80/gangs/members", headers=leader_headers)
    assert roster.status_code == 200, roster.text
    rejoined_row = next(row for row in roster.json()["members"] if row["account_id"] == member_id)
    assert rejoined_row["active_warnings"] == 1
    with SessionLocal() as db:
        history = db.execute(text("""SELECT membership_generation,status
            FROM v80_gang_member_warnings
            WHERE gang_id=:gang AND target_id=:member
            ORDER BY id"""), {"gang": gang_id, "member": member_id}).mappings().all()
    assert len(history) == 3
    assert history[0]["membership_generation"] == old_generation
    assert history[1]["membership_generation"] == old_generation
    assert history[2]["membership_generation"] == new_generation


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


def test_leader_can_transfer_leadership_atomically_and_become_deputy():
    gang_id, leader_id, leader_headers, member_id, member_headers = setup_gang()
    with SessionLocal() as db:
        db.execute(text("""UPDATE v24_gang_members SET rank='member'
            WHERE gang_id=:gang AND account_id=:member"""),
            {"gang": gang_id, "member": member_id})
        db.commit()

    transferred = client.post("/v80/gangs/leadership/transfer", headers=leader_headers,
        json={"account_id": member_id, "reason": "تسليم القيادة للعضو الجديد بعد الاتفاق"})
    assert transferred.status_code == 200, transferred.text
    assert transferred.json()["previous_leader_rank"] == "deputy"
    assert transferred.json()["new_leader_rank"] == "leader"

    with SessionLocal() as db:
        gang = db.execute(text("SELECT owner_account_id FROM v24_gangs WHERE id=:gang"),
            {"gang": gang_id}).scalar_one()
        ranks = db.execute(text("""SELECT account_id,rank FROM v24_gang_members
            WHERE gang_id=:gang AND active=1"""), {"gang": gang_id}).mappings().all()
        assigned = db.execute(text("""SELECT account_id,rank_key FROM v73_gang_rank_assignments
            WHERE gang_id=:gang AND account_id IN (:old,:new)"""),
            {"gang": gang_id, "old": leader_id, "new": member_id}).mappings().all()
        actions = db.execute(text("""SELECT action FROM v80_gang_member_actions
            WHERE gang_id=:gang AND action IN ('leadership_transferred','former_leader_demoted')"""),
            {"gang": gang_id}).scalars().all()
    assert gang == member_id
    assert {row["account_id"]: row["rank"] for row in ranks} == {
        leader_id: "member", member_id: "leader"}
    assert {row["account_id"]: row["rank_key"] for row in assigned} == {
        leader_id: "deputy", member_id: "leader"}
    assert set(actions) == {"leadership_transferred", "former_leader_demoted"}

    # The former leader is now a deputy and cannot manage ordinary members
    # or appoint another deputy. The new leader retains full governance rights.
    third_id, _ = register("v80-transfer-third@test.invalid", "V80 Transfer Third")
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:target,'member',0,1)"""),
            {"gang": gang_id, "target": third_id})
        db.commit()
    former_leader_attempt = client.post("/v80/gangs/members/rank", headers=leader_headers,
        json={"account_id": third_id, "rank": "deputy"})
    assert former_leader_attempt.status_code == 403
    new_leader_appointment = client.post("/v80/gangs/members/rank", headers=member_headers,
        json={"account_id": third_id, "rank": "deputy"})
    assert new_leader_appointment.status_code == 200, new_leader_appointment.text
    former_leader_warning = client.post("/v80/gangs/members/warnings", headers=leader_headers,
        json={"account_id": third_id, "reason": "محاولة إصدار إنذار بعد فقدان القيادة"})
    assert former_leader_warning.status_code == 403
    warning = client.post("/v80/gangs/members/warnings", headers=member_headers,
        json={"account_id": third_id, "reason": "مخالفة تعليمات العمل الميداني"})
    assert warning.status_code == 200, warning.text
    old_leader_clear = client.post("/v80/gangs/members/warnings/clear",
        headers=leader_headers, json={"warning_id": warning.json()["warning_id"],
        "reason": "محاولة مسح تحذير بعد فقدان القيادة"})
    assert old_leader_clear.status_code == 403
    new_leader_clear = client.post("/v80/gangs/members/warnings/clear",
        headers=member_headers, json={"warning_id": warning.json()["warning_id"],
        "reason": "مراجعة القرار من القائد الجديد"})
    assert new_leader_clear.status_code == 200, new_leader_clear.text


def test_leadership_transfer_rejects_member_from_another_server():
    gang_id, leader_id, leader_headers, member_id, _ = setup_gang()
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id=2 WHERE id=:member"),
            {"member": member_id})
        db.commit()
    response = client.post("/v80/gangs/leadership/transfer", headers=leader_headers,
        json={"account_id": member_id, "reason": "محاولة نقل القيادة إلى خادم آخر"})
    assert response.status_code == 404
    with SessionLocal() as db:
        owner = db.execute(text("SELECT owner_account_id FROM v24_gangs WHERE id=:gang"),
            {"gang": gang_id}).scalar_one()
        old_rank = db.execute(text("""SELECT rank FROM v24_gang_members
            WHERE gang_id=:gang AND account_id=:leader"""),
            {"gang": gang_id, "leader": leader_id}).scalar_one()
    assert owner == leader_id
    assert old_rank == "leader"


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

def test_warning_history_archives_old_membership_and_paginates():
    _, _, leader_headers, member_id, member_headers = setup_gang()
    issued = client.post("/v80/gangs/members/warnings", headers=leader_headers,
        json={"account_id": member_id, "reason": "تكرار مخالفة تعليمات العصابة"})
    assert issued.status_code == 200, issued.text

    current = client.get("/v80/gangs/warnings?limit=10&offset=0", headers=leader_headers)
    assert current.status_code == 200, current.text
    assert current.json()["total"] == 1
    warning = current.json()["warnings"][0]
    assert warning["target_id"] == member_id
    assert warning["belongs_to_current_membership"] is True
    assert warning["effective_status"] == "active"

    left = client.post("/v80/gangs/leave", headers=member_headers,
        json={"reason": "مغادرة العصابة بطلب شخصي"})
    assert left.status_code == 200, left.text

    archived = client.get("/v80/gangs/warnings?limit=1&offset=0", headers=leader_headers)
    assert archived.status_code == 200, archived.text
    assert archived.json()["total"] == 1
    assert len(archived.json()["warnings"]) == 1
    warning = archived.json()["warnings"][0]
    assert warning["belongs_to_current_membership"] is False
    assert warning["effective_status"] == "archived"

    invalid_page = client.get("/v80/gangs/warnings?limit=1000&offset=-5", headers=leader_headers)
    assert invalid_page.status_code == 200
    assert invalid_page.json()["limit"] == 100
    assert invalid_page.json()["offset"] == 0




def test_archived_warning_cannot_be_cleared_after_member_leaves():
    _, _, leader_headers, member_id, member_headers = setup_gang()
    issued = client.post("/v80/gangs/members/warnings", headers=leader_headers,
        json={"account_id": member_id, "reason": "مخالفة قواعد الانضباط داخل العصابة"})
    assert issued.status_code == 200, issued.text
    warning_id = issued.json()["warning_id"]

    left = client.post("/v80/gangs/leave", headers=member_headers,
        json={"reason": "مغادرة العصابة بطلب شخصي"})
    assert left.status_code == 200, left.text

    clear = client.post("/v80/gangs/members/warnings/clear", headers=leader_headers,
        json={"warning_id": warning_id, "reason": "محاولة تعديل سجل عضوية منتهية"})
    assert clear.status_code == 409, clear.text

    with SessionLocal() as db:
        status = db.execute(text("""SELECT status FROM v80_gang_member_warnings
            WHERE id=:id"""), {"id": warning_id}).scalar_one()
    assert status == "active"

    history = client.get("/v80/gangs/warnings?limit=10&offset=0", headers=leader_headers)
    assert history.status_code == 200, history.text
    archived = next(item for item in history.json()["warnings"] if item["id"] == warning_id)
    assert archived["effective_status"] == "archived"
    assert archived["status"] == "active"



def test_warning_history_uses_stable_order_and_returns_every_page_without_gaps():
    gang_id, leader_id, leader_headers, member_id, _ = setup_gang()
    with SessionLocal() as db:
        generation = db.execute(text("""SELECT membership_generation
            FROM v24_gang_members WHERE gang_id=:gang AND account_id=:member AND active=1"""),
            {"gang": gang_id, "member": member_id}).scalar_one()
        for index in range(35):
            db.execute(text("""INSERT INTO v80_gang_member_warnings
                (gang_id,target_id,issued_by,reason,severity,status,created_at,resolved_at,membership_generation)
                VALUES(:gang,:target,:issuer,:reason,'normal','active',:created,NULL,:generation)"""),
                {"gang": gang_id, "target": member_id, "issuer": leader_id,
                 "reason": f"اختبار ترقيم السجل {index:02d}", "created": 1000 + index,
                 "generation": generation})
        db.commit()

    first = client.get("/v80/gangs/warnings?limit=30&offset=0", headers=leader_headers)
    second = client.get("/v80/gangs/warnings?limit=30&offset=30", headers=leader_headers)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    first_ids = [item["id"] for item in first.json()["warnings"]]
    second_ids = [item["id"] for item in second.json()["warnings"]]
    assert first.json()["total"] == 35
    assert second.json()["total"] == 35
    assert len(first_ids) == 30
    assert len(second_ids) == 5
    assert len(set(first_ids).intersection(second_ids)) == 0
    assert first.json()["warnings"][0]["created_at"] > first.json()["warnings"][-1]["created_at"]
    assert second.json()["warnings"][0]["created_at"] > second.json()["warnings"][-1]["created_at"]


def test_postgresql_membership_admin_locks_authority_before_rank_checks():
    source = (Path(__file__).resolve().parents[1] / "app/v80_gang_membership.py").read_text(encoding="utf-8")
    assert 'lock_clause = " FOR UPDATE OF m,g" if lock and db.get_bind().dialect.name == "postgresql" else ""' in source
    for endpoint in ["v80_invite", "v80_change_rank", "v80_remove_member",
                     "v80_transfer_leadership", "v80_leave_gang",
                     "v80_issue_warning", "v80_clear_warning"]:
        start = source.index("def " + endpoint + "(")
        end = source.find("\n    @app.", start + 10)
        if end < 0:
            end = len(source)
        assert "actor_gang(db, account.id, lock=True)" in source[start:end], endpoint
    # Read-only roster/history endpoints must not request write locks.
    for endpoint in ["v80_members", "v80_warning_history"]:
        start = source.index("def " + endpoint + "(")
        end = source.find("\n    @app.", start + 10)
        if end < 0:
            end = len(source)
        assert "actor_gang(db, account.id, lock=True)" not in source[start:end], endpoint
