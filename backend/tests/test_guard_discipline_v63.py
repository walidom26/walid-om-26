"""V63 functional checks for Republican Guard discipline and interview access."""
import os
import tempfile
import time
from pathlib import Path

# The follow-up pytest step runs from the repository root, so its imports must
# explicitly include the backend package directory.
_guard_workflow = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "v63-guard-tests.yml"
_guard_workflow_text = _guard_workflow.read_text(encoding="utf-8")
_guard_static_step = _guard_workflow_text.split("Run V61/V63 guard static contracts", 1)[1].split("Run complete isolated backend suite", 1)[0]
assert "PYTHONPATH: backend" in _guard_static_step, "V61/V63 static contract pytest step must expose backend package path"

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "guard-v63.db")
os.environ["JWT_SECRET"] = "test-only-guard-v63-secret-000000000000000000"
os.environ["APP_ENV"] = "test"

from fastapi.testclient import TestClient
from sqlalchemy import select, func
from app.main import (
    app, SessionLocal, Account, Punishment, GuardDisciplineEvent,
    GuardPermanentExclusion, FactionApplication, Profile, live_world,
    _guard_record_discipline_event, _v100_civic,
)

client = TestClient(app)
from app.faction_recruitment_v65 import TOURS


def place_at_guard_gate(account_id: int) -> None:
    with SessionLocal() as db:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        assert profile is not None
        profile.level = 11
        db.commit()
    room = f"guard-recruitment-{account_id}"
    ws = object()
    gate = TOURS["republican_guard"]["gate"]
    live_world.by_account[account_id] = (room, ws)
    live_world.rooms.setdefault(room, {})[account_id] = {
        "ws": ws,
        "state": {"x": gate["x"], "y": gate["y"], "z": gate["z"]},
    }


def make(email, display_name):
    response = client.post("/auth/register", json={
        "email": email,
        "password": "GuardPass!123",
    })
    assert response.status_code == 200, response.text
    global_token = response.json()["access_token"]
    character = client.post(
        "/account/characters",
        headers={"Authorization": "Bearer " + global_token},
        json={"server_id": "main", "display_name": display_name},
    )
    assert character.status_code == 200, character.text
    account_id = int(character.json()["account_id"])
    with SessionLocal() as db:
        profile = db.get(Profile, account_id)
        assert profile is not None
        display = str(profile.display_name or display_name)
        card = _v100_civic["CivicIdentityCard"]
        license_model = _v100_civic["CivicLicense"]
        db.add(card(account_id=account_id, card_number=f"WC-GUARD-{account_id:08d}",
            display_name=display, signature=display, issued_at=int(time.time())))
        db.add(license_model(account_id=account_id, license_type="driving",
            issued_at=int(time.time()), training_session_id=0))
        db.add(license_model(account_id=account_id, license_type="weapon",
            issued_at=int(time.time()), training_session_id=0))
        db.commit()
    return {
        "global_token": global_token,
        "access_token": character.json()["access_token"],
        "account_id": account_id,
    }


applicant = make("guard-applicant@test.invalid", "Applicant")
place_at_guard_gate(applicant["account_id"])
legacy_response = client.post(
    "/factions/apply",
    headers={"Authorization": "Bearer " + applicant["access_token"]},
    json={"faction_id": "republican_guard", "note": "legacy bypass"},
)
assert legacy_response.status_code == 410, legacy_response.text
response = client.post(
    "/factions/recruitment/sign",
    headers={"Authorization": "Bearer " + applicant["access_token"]},
    json={"faction_id": "republican_guard", "contract_accepted": True},
)
assert response.status_code == 200, response.text
assert response.json()["status"] == "trainee"

admin = make("guard-admin@test.invalid", "Admin")
excluded = make("guard-excluded@test.invalid", "Excluded")
place_at_guard_gate(excluded["account_id"])
with SessionLocal() as db:
    admin_account = db.get(Account, admin["account_id"])
    admin_account.role = "administrator"
    db.add(GuardPermanentExclusion(
        account_id=excluded["account_id"],
        reason="Permanent dismissal",
        dismissed_by=admin["account_id"],
        created_at=int(time.time()),
    ))
    blocked_application = FactionApplication(
        account_id=excluded["account_id"],
        faction_id="republican_guard",
        note="Should never be accepted",
        status="pending",
    )
    db.add(blocked_application)
    db.commit()
    blocked_application_id = blocked_application.id

excluded_apply = client.post(
    "/factions/recruitment/sign",
    headers={"Authorization": "Bearer " + excluded["access_token"]},
    json={"faction_id": "republican_guard", "contract_accepted": True},
)
assert excluded_apply.status_code == 403, excluded_apply.text
excluded_approval = client.patch(
    f"/admin/faction-applications/{blocked_application_id}",
    headers={"Authorization": "Bearer " + admin["access_token"]},
    json={"status": "approved"},
)
assert excluded_approval.status_code == 410, excluded_approval.text

actor = make("guard-officer@test.invalid", "Officer")
jail_target = make("guard-jail-target@test.invalid", "JailTarget")
fine_target = make("guard-fine-target@test.invalid", "FineTarget")
now = int(time.time())

with SessionLocal() as db:
    # Future-dated records must not inflate a current rolling week or UTC day.
    db.add(GuardDisciplineEvent(
        account_id=jail_target["account_id"], event_type="guard_jail",
        source_id="future-jail-event", month_key=time.strftime("%Y-%m", time.gmtime(now)),
        created_at=now + 86400,
    ))
    db.add(GuardDisciplineEvent(
        account_id=fine_target["account_id"], event_type="guard_fine",
        source_id="future-fine-event", month_key=time.strftime("%Y-%m", time.gmtime(now)),
        created_at=now + 86400,
    ))
    db.commit()

with SessionLocal() as db:
    for index in range(1, 6):
        result = _guard_record_discipline_event(
            db, jail_target["account_id"], "guard_jail", f"jail-{index}", actor["account_id"], now
        )
        assert result["weekly_guard_jail_count"] == index
        assert result["banned"] is False
        db.commit()

    sixth = _guard_record_discipline_event(
        db, jail_target["account_id"], "guard_jail", "jail-6", actor["account_id"], now
    )
    assert sixth["weekly_guard_jail_count"] == 6
    assert sixth["banned"] is True
    db.commit()

    repeated = _guard_record_discipline_event(
        db, jail_target["account_id"], "guard_jail", "jail-6", actor["account_id"], now
    )
    assert repeated["duplicate"] is True
    assert repeated["weekly_guard_jail_count"] == 6
    assert repeated["banned"] is False
    db.commit()

    ban = db.scalar(select(Punishment).where(
        Punishment.target_account_id == jail_target["account_id"],
        Punishment.action == "ban",
        Punishment.active == True,
    ))
    assert ban is not None
    assert ban.expires_at - now == 10 * 3600

    for index in range(1, 6):
        result = _guard_record_discipline_event(
            db, fine_target["account_id"], "guard_fine", f"fine-{index}", actor["account_id"], now
        )
        assert result["daily_guard_fine_count"] == index
        assert result["banned"] is False
        db.commit()

    sixth_fine = _guard_record_discipline_event(
        db, fine_target["account_id"], "guard_fine", "fine-6", actor["account_id"], now
    )
    assert sixth_fine["daily_guard_fine_count"] == 6
    assert sixth_fine["banned"] is True
    db.commit()

    repeated_fine = _guard_record_discipline_event(
        db, fine_target["account_id"], "guard_fine", "fine-6", actor["account_id"], now
    )
    assert repeated_fine["duplicate"] is True
    assert repeated_fine["daily_guard_fine_count"] == 6
    assert repeated_fine["banned"] is False
    db.commit()

login = client.post("/auth/login", json={
    "email": "guard-jail-target@test.invalid",
    "password": "GuardPass!123",
})
assert login.status_code == 200, login.text
blocked_character = client.post(
    "/account/characters/select",
    headers={"Authorization": "Bearer " + login.json()["access_token"]},
    json={"server_id": "main"},
)
assert blocked_character.status_code == 403, blocked_character.text

with SessionLocal() as db:
    jail_events = db.scalar(select(func.count(GuardDisciplineEvent.id)).where(
        GuardDisciplineEvent.account_id == jail_target["account_id"],
        GuardDisciplineEvent.event_type == "guard_jail",
        GuardDisciplineEvent.created_at <= now,
    ))
    fine_events = db.scalar(select(func.count(GuardDisciplineEvent.id)).where(
        GuardDisciplineEvent.account_id == fine_target["account_id"],
        GuardDisciplineEvent.event_type == "guard_fine",
        GuardDisciplineEvent.created_at <= now,
    ))
    assert jail_events == 6
    assert fine_events == 6

print("PASS: staged guard recruitment, permanent-exclusion enforcement, retired legacy approval, 6th jail/fine auto-ban, duplicate-event idempotency, 10-hour ban, and login rejection")
