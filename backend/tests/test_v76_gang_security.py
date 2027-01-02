"""V76 gang HQ security API, lockdown and intrusion audit integration tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v76_gang_security.db")
os.environ["JWT_SECRET"] = "test-only-v76-gang-security-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal, gang_security_presence_check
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
    account_id, headers = register(f"v76-{suffix}@test.invalid", "Security leader")
    response = client.post("/v24/gangs", headers=headers, json={
        "name": f"V76 Security {suffix}", "tag": ("S" + suffix.upper())[:8]
    })
    assert response.status_code == 200, response.text
    entered = client.post("/v73/gangs/hq/enter", headers=headers)
    assert entered.status_code == 200, entered.text
    return account_id, headers, int(entered.json()["destination"]["hq_no"])


def test_security_overview_camera_view_controls_and_audit_are_server_owned():
    account_id, headers, hq_no = create_gang("alpha")
    overview = client.get("/v76/gangs/security", headers=headers)
    assert overview.status_code == 200, overview.text
    data = overview.json()
    assert data["version"] == "V76"
    assert data["hq_no"] == hq_no
    assert data["lockdown"] is False
    assert {item["camera_key"] for item in data["cameras"]} == {
        "gate_west", "gate_east", "perimeter_north", "garage"
    }
    assert {item["guard_key"] for item in data["guards"]} == {"gate", "perimeter"}
    assert data["permissions"]["view_cameras"] is True

    view = client.post("/v76/gangs/security/cameras/gate_west/view", headers=headers)
    assert view.status_code == 200, view.text
    assert view.json()["live"] is True and view.json()["recording"] is False
    assert view.json()["hq_no"] == hq_no

    configured = client.patch("/v76/gangs/security/cameras/gate_west", headers=headers,
        json={"pan": 32.0, "tilt": -8.0, "fov": 48.0})
    assert configured.status_code == 200, configured.text
    assert configured.json()["pan"] == 32.0
    assert configured.json()["tilt"] == -8.0
    assert configured.json()["fov"] == 48.0

    disabled = client.patch("/v76/gangs/security/cameras/gate_west", headers=headers,
        json={"enabled": False})
    assert disabled.status_code == 200 and disabled.json()["enabled"] is False
    offline_view = client.post("/v76/gangs/security/cameras/gate_west/view", headers=headers)
    assert offline_view.status_code == 409

    invalid_camera = client.patch("/v76/gangs/security/cameras/gate_east", headers=headers,
        json={"pan": 181})
    assert invalid_camera.status_code == 422

    events = client.get("/v76/gangs/security/events?limit=100", headers=headers)
    assert events.status_code == 200
    event_types = [row["event_type"] for row in events.json()["events"]]
    assert "camera_view" in event_types and "camera_config" in event_types
    assert "account_id" not in events.json()["events"][0]


def test_patrol_assignments_validate_routes_and_are_persisted():
    _, headers, hq_no = create_gang("bravo")
    _, shared_hq_headers, shared_hq_no = create_gang("bravo2")
    assert shared_hq_no == hq_no
    assigned = client.patch("/v76/gangs/security/guards/gate/patrol", headers=headers,
        json={"route_key": "entrance", "status": "paused"})
    assert assigned.status_code == 200, assigned.text
    assert assigned.json() == {
        "success": True, "hq_no": hq_no, "guard_key": "gate",
        "route_key": "entrance", "status": "paused"
    }
    invalid_route = client.patch("/v76/gangs/security/guards/perimeter/patrol", headers=headers,
        json={"route_key": "teleport", "status": "active"})
    assert invalid_route.status_code == 400
    overview = client.get("/v76/gangs/security", headers=headers).json()
    guard = next(item for item in overview["guards"] if item["guard_key"] == "gate")
    assert guard["route_key"] == "entrance" and guard["status"] == "paused"
    shared_overview = client.get("/v76/gangs/security", headers=shared_hq_headers).json()
    shared_guard = next(item for item in shared_overview["guards"] if item["guard_key"] == "gate")
    assert shared_guard["route_key"] == "entrance" and shared_guard["status"] == "paused"
    assert any(item["event_type"] == "patrol_assignment" for item in overview["recent_events"])


def test_lockdown_blocks_authoritative_hq_entry_until_leader_releases_it():
    _, headers, _ = create_gang("charlie")
    enabled = client.post("/v76/gangs/security/lockdown", headers=headers, json={"enabled": True})
    assert enabled.status_code == 200 and enabled.json()["lockdown"] is True
    blocked = client.post("/v73/gangs/hq/enter", headers=headers)
    assert blocked.status_code == 423
    state = client.get("/v76/gangs/security", headers=headers)
    assert state.status_code == 200 and state.json()["lockdown"] is True
    released = client.post("/v76/gangs/security/lockdown", headers=headers, json={"enabled": False})
    assert released.status_code == 200 and released.json()["lockdown"] is False
    allowed = client.post("/v73/gangs/hq/enter", headers=headers)
    assert allowed.status_code == 200, allowed.text


def test_intrusion_alert_uses_server_accepted_position_and_is_rate_limited():
    leader_id, leader_headers, hq_no = create_gang("delta")
    shared_member_id, _, shared_hq_no = create_gang("delta2")
    assert shared_hq_no == hq_no
    stranger_id, stranger_headers = register("v76-intruder@test.invalid", "Intruder")
    target_gang_id = client.get("/v76/gangs/security", headers=leader_headers).json()["gang_id"]
    from app.v76_gang_security import HQ_ENTRANCES
    target_x, target_z = HQ_ENTRANCES[hq_no]

    # Members of any private gang room assigned to this same physical HQ share the outer entrance.
    assert gang_security_presence_check(leader_id, target_x, 0.8, target_z) is None
    assert gang_security_presence_check(shared_member_id, target_x, 0.8, target_z) is None

    alert = gang_security_presence_check(stranger_id, target_x, 0.8, target_z)
    assert alert is not None and alert["hq_no"] == hq_no
    target_alerts = [item for item in alert["alerts"] if item["gang_id"] == target_gang_id]
    assert len(target_alerts) == 1 and leader_id in target_alerts[0]["member_account_ids"]
    assert alert["actor_name"] == "Intruder"
    # Same account cannot flood the alarm log on every movement packet or after the process throttle expires.
    assert gang_security_presence_check(stranger_id, target_x, 0.8, target_z) is None
    time.sleep(1.05)
    assert gang_security_presence_check(stranger_id, target_x, 0.8, target_z) is None

    events = client.get("/v76/gangs/security/events", headers=leader_headers).json()["events"]
    intrusion = [item for item in events if item["event_type"] == "intrusion"]
    assert len(intrusion) == 1
    assert intrusion[0]["subject_key"] == "main_entrance"
    assert intrusion[0]["actor_account_id"] == stranger_id


def test_security_isolation_and_membership_authorization():
    _, alpha_headers, _ = create_gang("foxtrot")
    _, bravo_headers, _ = create_gang("golf")
    outsider_id, outsider_headers = register("v76-outsider@test.invalid", "Outsider")

    denied = client.get("/v76/gangs/security", headers=outsider_headers)
    assert denied.status_code == 403
    client.post("/v76/gangs/security/cameras/garage/view", headers=alpha_headers)
    alpha_events = client.get("/v76/gangs/security/events", headers=alpha_headers).json()["events"]
    bravo_events = client.get("/v76/gangs/security/events", headers=bravo_headers).json()["events"]
    assert any(item["event_type"] == "camera_view" for item in alpha_events)
    assert not any(item["event_type"] == "camera_view" for item in bravo_events)


def test_intrusion_presence_requires_valid_server_vertical_coordinate():
    _, leader_headers, hq_no = create_gang("vertical")
    stranger_id, _ = register("v76-vertical-intruder@test.invalid", "Vertical Intruder")
    from app.v76_gang_security import HQ_ENTRANCES
    target_x, target_z = HQ_ENTRANCES[hq_no]

    # A matching X/Z point on another floor must not trigger the ground entrance alarm.
    assert gang_security_presence_check(stranger_id, target_x, 100.0, target_z) is None
    # Non-finite coordinates must be ignored before any database work.
    assert gang_security_presence_check(stranger_id, target_x, float("nan"), target_z) is None

    alert = gang_security_presence_check(stranger_id, target_x, 0.8, target_z)
    assert alert is not None and alert["hq_no"] == hq_no
    events = client.get("/v76/gangs/security/events", headers=leader_headers).json()["events"]
    assert len([item for item in events if item["event_type"] == "intrusion"]) == 1
