"""V40 authoritative faction profile, appointment, uniform and leave guards."""
import os, tempfile, time
from pathlib import Path
_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v40.db")
os.environ["JWT_SECRET"] = "test-only-secret-not-for-production-000000000000"
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, Account, FactionMembership, FactionMemberUnit, FactionLeave, V23FactionRecord, SessionLocal

client = TestClient(app)


def register(email, name):
    response = client.post("/auth/register", json={"email": email, "password": "StrongPass!123", "display_name": name})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def account_id(email):
    with SessionLocal() as db:
        return db.scalar(select(Account).where(Account.email == email)).id


def test_v40_four_factions_profile_appointment_uniform_and_leave_guard():
    headers = {}
    for faction in ("police", "army", "ems", "republican_guard"):
        email = f"v40-{faction}@test.invalid"
        headers[faction] = register(email, faction)
        aid = account_id(email)
        with SessionLocal() as db:
            db.add(FactionMembership(account_id=aid, faction_id=faction, rank=1, on_duty=True))
            db.commit()
        profile = client.get("/v40/factions/profile", headers=headers[faction])
        assert profile.status_code == 200, profile.text
        assert profile.json()["faction_id"] == faction

    # SWAT/FTO/UFS remain police units, not catalogued factions.
    catalog = client.get("/v40/factions/catalog")
    assert catalog.status_code == 200
    assert set(("police", "army", "ems", "republican_guard")).issubset(catalog.json()["factions"])
    assert "swat" not in catalog.json()["factions"]
    assert "swat" in catalog.json()["factions"]["police"]["units"]

    police_id = account_id("v40-police@test.invalid")
    target_id = account_id("v40-army@test.invalid")
    with SessionLocal() as db:
        # Public rank 10 is not command; public rank 11 (stored 12) is.
        db.get(FactionMembership, police_id).rank = 11
        db.commit()
    below_command = client.post("/v40/factions/members/appoint", headers=headers["police"], json={"account_id": target_id, "rank": 5, "unit_id": "patrol", "reason": "رتبة غير مخولة"})
    assert below_command.status_code == 403
    with SessionLocal() as db:
        db.get(FactionMembership, police_id).rank = 12
        db.commit()
    # A police commander cannot appoint outside their faction.
    denied = client.post("/v40/factions/members/appoint", headers=headers["police"], json={"account_id": target_id, "rank": 5, "unit_id": "patrol", "reason": "اختبار تعيين"})
    assert denied.status_code == 404

    with SessionLocal() as db:
        target = db.get(FactionMembership, target_id)
        target.faction_id = "police"
        target.on_duty = True
        db.commit()
    appointed = client.post("/v40/factions/members/appoint", headers=headers["police"], json={"account_id": target_id, "rank": 5, "unit_id": "patrol", "reason": "تعيين رسمي للوحدة"})
    assert appointed.status_code == 200, appointed.text
    with SessionLocal() as db:
        assert db.get(FactionMemberUnit, target_id).unit_id == "patrol"
        assert db.scalar(select(V23FactionRecord).where(V23FactionRecord.action_key == "command.appointment")) is not None

    # Uniform issuance is server-authoritative and requires duty.
    assert client.post("/v40/factions/uniform/refresh", headers=headers["police"], json={}).status_code == 200
    with SessionLocal() as db:
        member = db.get(FactionMembership, police_id)
        member.on_duty = False
        now = int(time.time())
        db.add(FactionLeave(account_id=police_id, faction_id="police", status="approved", starts_at=now - 10, ends_at=now + 1000))
        db.commit()
    assert client.post("/v40/factions/uniform/refresh", headers=headers["police"], json={}).status_code == 403

def test_v40_registration_receives_account_model_dependency():
    source = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    start = source.index("register_v40(app,")
    end = source.index("\n\n", start)
    registration = source[start:end]
    assert '"Account": Account' in registration

def test_v109_changelog_documents_the_v40_account_dependency_regression():
    changelog = Path(__file__).resolve().parents[2] / "CHANGELOG_V109_V40_ACCOUNT_DEPENDENCY_FIX_AR.md"
    text = changelog.read_text(encoding="utf-8")
    assert "KeyError: 'Account'" in text
    assert "register_v40" in text

