
"""V84 regression tests: gang facility consent, rank gates and access audit."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v84_facilities.db")
os.environ["JWT_SECRET"] = "test-only-v84-gang-facility-secret"
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, OwnedProperty
import app.main as main_module
main_module._AUTH_WINDOWS["/auth/register"] = (100, 3600)
client = TestClient(app)
_case = 0


def register(email, name):
    response = client.post("/auth/register", json={"email": email, "password": "StrongPass!123", "display_name": name})
    assert response.status_code == 200, response.text
    return int(response.json()["account_id"]), {"Authorization": "Bearer " + response.json()["access_token"]}


def setup_facility():
    global _case
    _case += 1
    suffix = str(_case)
    leader_id, leader = register(f"v84-leader-{suffix}@test.invalid", "V84 Leader")
    created = client.post("/v24/gangs", headers=leader, json={"name": f"V84 Facility Gang {suffix}", "tag": f"F{_case:03d}"})
    assert created.status_code == 200, created.text
    gang_id = int(created.json()["gang_id"])
    member_id, member_headers = register(f"v84-member-{suffix}@test.invalid", "V84 Member")
    outsider_id, outsider = register(f"v84-outsider-{suffix}@test.invalid", "V84 Outsider")
    with SessionLocal() as db:
        now = int(time.time())
        db.execute(text("""INSERT INTO v24_gang_members (gang_id,account_id,rank,joined_at,active)
            VALUES(:gang,:member,'member',:now,1)"""), {"gang": gang_id, "member": member_id, "now": now})
        db.execute(text("""INSERT INTO v73_gang_rank_assignments (account_id,gang_id,rank_key,updated_at)
            VALUES(:member,:gang,'captain',:now)"""), {"member": member_id, "gang": gang_id, "now": now})
        prop = OwnedProperty(owner_account_id=leader_id, property_key=f"v84_house_{suffix}",
            display_name="Gang Facility Test House")
        db.add(prop)
        db.commit()
        db.refresh(prop)
        property_id = int(prop.id)
    return leader_id, leader, member_id, member_headers, outsider_id, outsider, gang_id, property_id


def request_and_approve(leader, property_id):
    requested = client.post("/v84/gangs/property-facilities/register", headers=leader, json={"property_id": property_id})
    assert requested.status_code == 200, requested.text
    approved = client.post("/v84/gangs/property-facilities/approve", headers=leader,
        json={"property_id": property_id, "reason": "Owner consent and facility review"})
    assert approved.status_code == 200, approved.text


def test_owner_consent_and_leadership_approval_required():
    leader_id, leader, _, _, _, _, _, property_id = setup_facility()
    response = client.post("/v84/gangs/property-facilities/register", headers=leader, json={"property_id": property_id})
    assert response.status_code == 200 and response.json()["status"] == "pending"
    listed = client.get("/v84/gangs/property-facilities", headers=leader)
    assert listed.status_code == 200 and listed.json()["facilities"][0]["status"] == "pending"
    approved = client.post("/v84/gangs/property-facilities/approve", headers=leader,
        json={"property_id": property_id, "reason": "Approved after owner consent"})
    assert approved.status_code == 200 and approved.json()["status"] == "active"


def test_non_owner_cannot_register_someone_elses_property():
    _, _, _, member, _, outsider, _, property_id = setup_facility()
    response = client.post("/v84/gangs/property-facilities/register", headers=outsider, json={"property_id": property_id})
    assert response.status_code == 403
    response = client.post("/v84/gangs/property-facilities/register", headers=member, json={"property_id": property_id})
    assert response.status_code == 404


def test_non_leader_cannot_approve_facility():
    _, leader, _, member, _, _, _, property_id = setup_facility()
    client.post("/v84/gangs/property-facilities/register", headers=leader, json={"property_id": property_id})
    response = client.post("/v84/gangs/property-facilities/approve", headers=member,
        json={"property_id": property_id, "reason": "Unauthorized approval attempt"})
    assert response.status_code == 403


def test_member_access_and_nonmember_denial_are_audited():
    _, leader, member_id, member, outsider_id, outsider, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    allowed = client.post("/v84/gangs/property-facilities/access", headers=member,
        json={"property_id": property_id, "door_key": "main_gate", "action": "enter"})
    denied = client.post("/v84/gangs/property-facilities/access", headers=outsider,
        json={"property_id": property_id, "door_key": "main_gate", "action": "enter"})
    assert allowed.status_code == 200 and allowed.json()["allowed"] is True
    assert denied.status_code == 200 and denied.json()["allowed"] is False
    logs = client.get(f"/v84/gangs/property-facilities/logs?property_id={property_id}", headers=leader)
    assert logs.status_code == 200
    assert {int(x["account_id"]) for x in logs.json()["events"]} >= {member_id, outsider_id}


def test_ranked_door_lock_blocks_entry_until_captain_unlocks():
    _, leader, _, member, _, _, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    locked = client.post("/v84/gangs/property-facilities/door", headers=member, json={
        "property_id": property_id, "door_key": "armory", "locked": True,
        "reason": "Secure the armory entrance"
    })
    assert locked.status_code == 200 and locked.json()["locked"] is True
    denied = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "armory", "action": "enter"})
    assert denied.status_code == 200 and denied.json()["allowed"] is False
    unlocked = client.post("/v84/gangs/property-facilities/door", headers=member, json={
        "property_id": property_id, "door_key": "armory", "locked": False,
        "reason": "Approved armory access window"
    })
    assert unlocked.status_code == 200
    allowed = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "armory", "action": "enter"})
    assert allowed.json()["allowed"] is True


def test_removed_member_loses_access_and_safe_exit_remains_available():
    _, leader, _, member, _, _, gang_id, property_id = setup_facility()
    request_and_approve(leader, property_id)
    # Establish a legitimate active entry before revocation. A safe exit is
    # permitted only to close this previously authorized entry session.
    entered = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"})
    assert entered.json()["allowed"] is True
    with SessionLocal() as db:
        member_id = int(db.execute(text("SELECT account_id FROM v24_gang_members WHERE gang_id=:gang AND rank='member'"),
            {"gang": gang_id}).scalar_one())
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE gang_id=:gang AND account_id=:member"),
            {"gang": gang_id, "member": member_id})
        db.commit()
    denied = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"})
    safe_exit = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "exit"})
    assert denied.json()["allowed"] is False
    assert safe_exit.json()["allowed"] is True


def test_owner_leaving_gang_suspends_facility():
    _, leader, _, _, _, _, gang_id, property_id = setup_facility()
    request_and_approve(leader, property_id)
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE gang_id=:gang AND rank='leader'"),
            {"gang": gang_id})
        db.commit()
    result = client.get("/v84/gangs/property-facilities", headers=leader)
    assert result.status_code == 403
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v84_property_gang_facilities WHERE property_id=:property"),
            {"property": property_id}).scalar_one()
        assert status == "active"  # listing requires membership; access path performs suspension
    denied = client.post("/v84/gangs/property-facilities/access", headers=leader, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"})
    assert denied.json()["allowed"] is False
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v84_property_gang_facilities WHERE property_id=:property"),
            {"property": property_id}).scalar_one()
        assert status == "suspended"


def test_facility_owner_can_retire_designation_without_transferring_property():
    owner_id, owner, _, _, _, _, _, property_id = setup_facility()
    request_and_approve(owner, property_id)
    retired = client.post("/v84/gangs/property-facilities/retire", headers=owner, json={
        "property_id": property_id, "reason": "Owner withdraws facility consent"
    })
    assert retired.status_code == 200 and retired.json()["status"] == "retired"
    with SessionLocal() as db:
        prop = db.get(OwnedProperty, property_id)
        assert prop.owner_account_id == owner_id


def test_inactive_facility_denies_entry():
    _, leader, _, member, _, _, _, property_id = setup_facility()
    client.post("/v84/gangs/property-facilities/register", headers=leader, json={"property_id": property_id})
    response = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"})
    assert response.json()["allowed"] is False


def test_legacy_guest_key_cannot_bypass_active_gang_facility_gate():
    _, leader, _, _, outsider_id, outsider, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    with SessionLocal() as db:
        from app.main import PropertyAccess
        db.add(PropertyAccess(property_id=property_id, account_id=outsider_id, access_level="resident"))
        db.commit()
    response = client.get(f"/v22/properties/{property_id}/doors", headers=outsider)
    assert response.status_code == 403


def test_legacy_door_management_checks_facility_owner_and_rank():
    _, leader, member_id, captain, _, _, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    allowed = client.post(f"/v22/properties/{property_id}/doors", headers=captain, json={
        "door_key": "side_gate", "locked": False
    })
    assert allowed.status_code == 200, allowed.text
    with SessionLocal() as db:
        db.execute(text("UPDATE v73_gang_rank_assignments SET rank_key='recruit' WHERE account_id=:member"),
            {"member": member_id})
        db.commit()
    denied = client.post(f"/v22/properties/{property_id}/doors", headers=captain, json={
        "door_key": "vault", "locked": True
    })
    assert denied.status_code == 403, denied.text


def test_recruit_cannot_manage_facility_door_or_audit():
    _, leader, member_id, member_headers, _, _, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    with SessionLocal() as db:
        db.execute(text("UPDATE v73_gang_rank_assignments SET rank_key='recruit' WHERE account_id=:member"),
            {"member": member_id})
        db.commit()
    door = client.post("/v84/gangs/property-facilities/door", headers=member_headers, json={
        "property_id": property_id, "door_key": "vault", "locked": False,
        "reason": "Attempted unauthorized door operation"
    })
    logs = client.get(f"/v84/gangs/property-facilities/logs?property_id={property_id}", headers=member_headers)
    assert door.status_code == 403
    assert logs.status_code == 403


def test_property_title_change_suspends_facility_and_revokes_legacy_door_listing():
    _, leader, _, _, outsider_id, outsider, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    with SessionLocal() as db:
        prop = db.get(OwnedProperty, property_id)
        prop.owner_account_id = outsider_id
        db.commit()
    denied = client.post("/v84/gangs/property-facilities/access", headers=leader, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"})
    legacy = client.get(f"/v22/properties/{property_id}/doors", headers=leader)
    assert denied.json()["allowed"] is False
    assert legacy.status_code == 403
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v84_property_gang_facilities WHERE property_id=:property"),
            {"property": property_id}).scalar_one()
        assert status == "suspended"


def test_exit_action_cannot_bypass_entry_but_allows_a_previously_authorized_member_to_leave():
    _, leader, member_id, member, _, outsider, _, property_id = setup_facility()
    request_and_approve(leader, property_id)

    outsider_exit = client.post("/v84/gangs/property-facilities/access", headers=outsider, json={
        "property_id": property_id, "door_key": "main_gate", "action": "exit"
    })
    assert outsider_exit.status_code == 200
    assert outsider_exit.json()["allowed"] is False

    entered = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"
    })
    assert entered.status_code == 200 and entered.json()["allowed"] is True

    # A member removed after entering must still be able to leave safely.
    with SessionLocal() as db:
        db.execute(text("UPDATE v24_gang_members SET active=0 WHERE account_id=:member"),
                   {"member": member_id})
        db.commit()

    exited = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "exit"
    })
    assert exited.status_code == 200 and exited.json()["allowed"] is True

    repeated_exit = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "exit"
    })
    assert repeated_exit.status_code == 200 and repeated_exit.json()["allowed"] is False

def test_member_moved_to_another_server_cannot_enter_gang_facility():
    _, leader, member_id, member, _, _, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id": member_id})
        db.commit()
    denied = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"
    })
    assert denied.status_code == 200, denied.text
    assert denied.json()["allowed"] is False
    assert denied.json()["reason"] == "Facility belongs to another server"


def test_facility_owner_moved_to_another_server_suspends_gang_access():
    owner_id, leader, _, member, _, _, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id": owner_id})
        db.commit()
    denied = client.post("/v84/gangs/property-facilities/access", headers=member, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"
    })
    assert denied.status_code == 200, denied.text
    assert denied.json()["allowed"] is False
    assert denied.json()["reason"] == "Facility belongs to another server"
    # The property and gang owner moved together; the facility follows its
    # owner's server and remains active rather than being incorrectly suspended.
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v84_property_gang_facilities WHERE property_id=:id"),
            {"id": property_id}).scalar_one()
    assert status == "active"

def test_cross_server_outsider_cannot_suspend_another_servers_facility():
    _, leader, _, _, outsider_id, outsider, _, property_id = setup_facility()
    request_and_approve(leader, property_id)
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='secondary' WHERE id=:id"), {"id": outsider_id})
        db.commit()
    denied = client.post("/v84/gangs/property-facilities/access", headers=outsider, json={
        "property_id": property_id, "door_key": "main_gate", "action": "enter"
    })
    assert denied.status_code == 200, denied.text
    assert denied.json()["allowed"] is False
    assert denied.json()["reason"] == "Facility belongs to another server"
    with SessionLocal() as db:
        status = db.execute(text("SELECT status FROM v84_property_gang_facilities WHERE property_id=:id"),
            {"id": property_id}).scalar_one()
    assert status == "active"
