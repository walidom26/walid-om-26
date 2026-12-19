"""V84 gang facility access, rank policy, temporary grants and door audit tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v84_facility_access.db")
os.environ["JWT_SECRET"] = "test-only-v84-facility-access-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal
import app.main as main_module

main_module._AUTH_WINDOWS["/auth/register"] = (100, 3600)
client = TestClient(app)
_case = 0


def register(email, name):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {
        "Authorization": "Bearer " + response.json()["access_token"]
    }


def setup():
    global _case
    _case += 1
    leader_id, leader = register(f"v84-leader-{_case}@test.invalid", "V84 Leader")
    created = client.post("/v24/gangs", headers=leader,
        json={"name": f"V84 Facility Gang {_case}", "tag": f"F{_case:03d}"})
    assert created.status_code == 200, created.text
    gang_id = int(created.json()["gang_id"])
    member_id, member = register(f"v84-member-{_case}@test.invalid", "V84 Member")
    deputy_id, deputy = register(f"v84-deputy-{_case}@test.invalid", "V84 Deputy")
    with SessionLocal() as db:
        now = int(time.time())
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:member,'member',:now,1),(:gang,:deputy,'officer',:now,1)"""),
            {"gang":gang_id,"member":member_id,"deputy":deputy_id,"now":now})
        db.execute(text("""INSERT INTO v73_gang_rank_assignments
            (account_id,gang_id,rank_key,updated_at)
            VALUES(:deputy,:gang,'deputy',:now)"""),
            {"deputy":deputy_id,"gang":gang_id,"now":now})
        db.commit()
    initialized = client.get("/v73/gangs/hq", headers=leader)
    assert initialized.status_code == 200, initialized.text
    return gang_id, leader_id, leader, member_id, member, deputy_id, deputy


def authorize(headers, facility="hq_entry", door=None):
    door = door or "door_" + facility
    return client.post("/v84/gangs/facilities/authorize-door", headers=headers,
        json={"facility_key":facility,"door_key":door})


def test_facility_registry_bootstraps_from_real_v73_private_hq_slot():
    _, _, leader, _, _, _, _ = setup()
    response = client.get("/v84/gangs/facilities", headers=leader)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["version"] == "V84"
    assert data["hq_no"] > 0 and data["room_no"] > 0
    keys = {item["facility_key"] for item in data["facilities"]}
    assert keys == {"hq_entry","briefing","garage","armory","vault","command_room"}
    assert data["property_title_transferred"] is False


def test_member_can_enter_common_spaces_but_not_restricted_facilities():
    _, _, _, _, member, _, _ = setup()
    assert authorize(member, "hq_entry").json()["allowed"] is True
    assert authorize(member, "briefing").json()["allowed"] is True
    assert authorize(member, "armory").json()["allowed"] is False
    assert authorize(member, "vault").json()["allowed"] is False


def test_captain_rank_unlocks_armory_but_not_leadership_vault():
    _, _, _, member_id, member, _, _ = setup()
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v73_gang_rank_assignments
            (account_id,gang_id,rank_key,updated_at)
            SELECT :account,id,'captain',:now FROM v24_gangs
            WHERE name LIKE 'V84 Facility Gang %' ORDER BY id DESC LIMIT 1"""),
            {"account":member_id,"now":int(time.time())})
        db.commit()
    assert authorize(member, "armory").json()["allowed"] is True
    assert authorize(member, "vault").json()["allowed"] is False


def test_leader_can_issue_and_revoke_temporary_member_facility_grant():
    _, _, leader, member_id, member, _, _ = setup()
    grant = client.post("/v84/gangs/facilities/grant", headers=leader, json={
        "facility_key":"vault","account_id":member_id,"duration_hours":12,
        "reason":"مهمة مخولة داخل الخزينة"
    })
    assert grant.status_code == 200, grant.text
    assert authorize(member, "vault").json()["allowed"] is True
    revoked = client.post("/v84/gangs/facilities/revoke", headers=leader, json={
        "grant_id":grant.json()["grant_id"],"reason":"انتهت المهمة المصرح بها"
    })
    assert revoked.status_code == 200, revoked.text
    assert authorize(member, "vault").json()["allowed"] is False


def test_expired_temporary_grant_is_not_authorized():
    _, _, leader, member_id, member, _, _ = setup()
    grant = client.post("/v84/gangs/facilities/grant", headers=leader, json={
        "facility_key":"vault","account_id":member_id,"duration_hours":1,
        "reason":"مهمة قصيرة معتمدة"
    })
    assert grant.status_code == 200, grant.text
    with SessionLocal() as db:
        db.execute(text("UPDATE v84_gang_facility_grants SET expires_at=:past WHERE id=:id"),
            {"past":int(time.time())-1,"id":grant.json()["grant_id"]})
        db.commit()
    assert authorize(member, "vault").json()["allowed"] is False


def test_non_leader_cannot_change_facility_policy_or_grant_access():
    _, _, _, member_id, member, _, _ = setup()
    policy = client.post("/v84/gangs/facilities/policy", headers=member, json={
        "facility_key":"vault","access_policy":"member","reason":"محاولة تغيير غير مصرح"
    })
    assert policy.status_code == 403
    grant = client.post("/v84/gangs/facilities/grant", headers=member, json={
        "facility_key":"vault","account_id":member_id,"duration_hours":1,
        "reason":"منح ذاتي غير مسموح"
    })
    assert grant.status_code == 403


def test_deputy_can_tighten_policy_but_cannot_weaken_security():
    _, _, _, _, _, _, deputy = setup()
    weaken = client.post("/v84/gangs/facilities/policy", headers=deputy, json={
        "facility_key":"vault","access_policy":"member","reason":"محاولة توسيع الوصول"
    })
    assert weaken.status_code == 403
    tighten = client.post("/v84/gangs/facilities/policy", headers=deputy, json={
        "facility_key":"hq_entry","access_policy":"leadership","reason":"إغلاق مؤقت للمقر"
    })
    assert tighten.status_code == 200, tighten.text


def test_leader_can_change_policy_and_rank_gate_is_applied_immediately():
    _, _, leader, _, member, _, _ = setup()
    updated = client.post("/v84/gangs/facilities/policy", headers=leader, json={
        "facility_key":"briefing","access_policy":"captain","reason":"اجتماع قيادي خاص"
    })
    assert updated.status_code == 200, updated.text
    assert authorize(member, "briefing").json()["allowed"] is False


def test_every_door_decision_is_audited_and_audit_is_leadership_only():
    _, _, leader, _, member, _, _ = setup()
    authorize(member, "vault", "door_vault")
    authorize(member, "hq_entry", "door_hq_entry")
    member_audit = client.get("/v84/gangs/facilities/audit", headers=member)
    assert member_audit.status_code == 403
    audit = client.get("/v84/gangs/facilities/audit?limit=20", headers=leader)
    assert audit.status_code == 200, audit.text
    events = audit.json()["events"]
    assert any(e["decision"] == "denied" and e["door_key"] == "door_vault" for e in events)
    assert any(e["decision"] == "allowed" and e["door_key"] == "door_hq_entry" for e in events)


def test_removed_member_loses_all_facility_access_even_with_active_grant():
    _, _, leader, member_id, member, _, _ = setup()
    grant = client.post("/v84/gangs/facilities/grant", headers=leader, json={
        "facility_key":"vault","account_id":member_id,"duration_hours":12,
        "reason":"وصول مؤقت لمهمة محددة"
    })
    assert grant.status_code == 200, grant.text
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:id"), {"id":member_id})
        db.commit()
    denied = authorize(member, "vault")
    assert denied.status_code == 403


def test_member_from_another_gang_cannot_receive_facility_grant():
    _, _, leader, _, _, _, _ = setup()
    outsider_id, _ = register(f"v84-outsider-{_case}@test.invalid", "V84 Outsider")
    response = client.post("/v84/gangs/facilities/grant", headers=leader, json={
        "facility_key":"vault","account_id":outsider_id,"duration_hours":12,
        "reason":"لا يمكن منح عضو من خارج العصابة"
    })
    assert response.status_code == 404


def test_unknown_facility_and_nonmember_requests_fail_closed():
    _, _, _, _, member, _, _ = setup()
    unknown = authorize(member, "secret_lab")
    assert unknown.status_code == 404
    outsider_id, outsider = register(f"v84-outsider2-{_case}@test.invalid", "V84 Outsider")
    denied = authorize(outsider, "hq_entry")
    assert denied.status_code == 403

def test_facility_policy_cannot_be_reused_to_authorize_a_different_physical_door():
    _, _, _, _, member, _, _ = setup()
    denied = authorize(member, "briefing", "door_vault")
    assert denied.status_code == 200, denied.text
    assert denied.json()["allowed"] is False
    assert denied.json()["decision"] == "door_facility_mismatch"


def test_rejoining_member_does_not_reactivate_a_grant_from_the_previous_membership():
    _, _, leader, member_id, member, _, _ = setup()
    grant = client.post("/v84/gangs/facilities/grant", headers=leader, json={
        "facility_key":"vault","account_id":member_id,"duration_hours":12,
        "reason":"وصول مؤقت لمهمة محددة"
    })
    assert grant.status_code == 200, grant.text
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:id"), {"id":member_id})
        db.commit()
        db.execute(text("""UPDATE v24_gang_members SET active=1,joined_at=:joined,
            membership_generation=membership_generation+1 WHERE account_id=:id"""),
            {"id":member_id,"joined":int(time.time())})
        db.commit()
    assert authorize(member, "vault", "door_vault").json()["allowed"] is False

def test_governance_rejects_whitespace_only_reasons():
    _, _, leader, member_id, _, _, _ = setup()
    policy = client.post("/v84/gangs/facilities/policy", headers=leader, json={
        "facility_key":"vault","access_policy":"leadership","reason":"        "
    })
    assert policy.status_code == 422
    grant = client.post("/v84/gangs/facilities/grant", headers=leader, json={
        "facility_key":"vault","account_id":member_id,"duration_hours":12,"reason":"        "
    })
    assert grant.status_code == 422

def test_v73_hq_teleport_endpoint_enforces_v84_entry_policy():
    _, _, leader, _, member, _, _ = setup()
    changed = client.post("/v84/gangs/facilities/policy", headers=leader, json={
        "facility_key":"hq_entry","access_policy":"leadership","reason":"حصر دخول المقر بالقيادة"
    })
    assert changed.status_code == 200, changed.text
    denied = client.post("/v73/gangs/hq/enter", headers=member, json={})
    assert denied.status_code == 403
    allowed = client.post("/v73/gangs/hq/enter", headers=leader, json={})
    assert allowed.status_code == 200, allowed.text

def test_physical_godot_doors_are_wired_to_v84_authorization_before_opening():
    root = Path(__file__).resolve().parents[2]
    world_source = (root / "scripts" / "world_expansion.gd").read_text(encoding="utf-8")
    main_source = (root / "scripts" / "main.gd").read_text(encoding="utf-8")
    door_source = (root / "scripts" / "systems" / "gang_facility_door.gd").read_text(encoding="utf-8")
    v73_source = (root / "backend" / "app" / "v73_gang_headquarters.py").read_text(encoding="utf-8")
    for door_key in ("door_briefing", "door_garage", "door_armory", "door_vault", "door_command_room"):
        assert door_key in world_source
    assert "AnimatableBody3D.new()" in world_source
    assert "body.sync_to_physics = true" in world_source
    assert "_create_gang_facility_door_markers()" in main_source
    assert "ApiClient.authorize_v84_gang_door(facility_key, door_key)" in main_source
    assert "if not bool(payload.get(\"allowed\", false)):" in main_source
    assert 'door.call("open_authorized")' in main_source
    assert "func open_authorized()" in door_source
    assert "tween_interval(auto_close_seconds)" in door_source
    assert "authorize_facility_access(db, gang[\"gang_id\"], account.id" in v73_source
