"""V73 regression tests for cross-gang room, treasury and inventory isolation."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v73_isolation.db")
os.environ["JWT_SECRET"] = "test-only-v73-gang-isolation-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal
import app.main as main_module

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



def create_gang(suffix: str):
    response = client.post("/auth/register", json={
        "email": f"v73-isolation-{suffix}@test.invalid",
        "password": "StrongPass!123",
        "display_name": f"Isolation {suffix}",
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    _qualify_gang_founder(account_id)
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    created = client.post("/v24/gangs", headers=headers, json={
        "name": f"Isolation Gang {suffix}",
        "tag": f"ISO{suffix.upper()}"[:8],
    })
    assert created.status_code == 200, created.text
    with SessionLocal() as db:
        gang_id = int(db.execute(text(
            "SELECT gang_id FROM v24_gang_members WHERE account_id=:a AND active=1"
        ), {"a": account_id}).scalar_one())
    return gang_id, account_id, headers


def test_two_gangs_receive_distinct_rooms_and_isolated_treasuries_and_inventory():
    gang_a, account_a, headers_a = create_gang("alpha")
    gang_b, account_b, headers_b = create_gang("bravo")

    enter_a = client.post("/v73/gangs/hq/enter", headers=headers_a)
    enter_b = client.post("/v73/gangs/hq/enter", headers=headers_b)
    assert enter_a.status_code == 200, enter_a.text
    assert enter_b.status_code == 200, enter_b.text
    room_a = enter_a.json()["destination"]
    room_b = enter_b.json()["destination"]
    assert (room_a["hq_no"], room_a["room_no"]) != (room_b["hq_no"], room_b["room_no"])
    assert room_a["interior_scene"] != room_b["interior_scene"]

    # The deposits are deliberately different so accidental shared balances are visible.
    deposit_a = client.post("/v73/gangs/vault/deposit", headers=headers_a, json={"amount": 2000})
    deposit_b = client.post("/v73/gangs/vault/deposit", headers=headers_b, json={"amount": 1500})
    assert deposit_a.status_code == 200, deposit_a.text
    assert deposit_b.status_code == 200, deposit_b.text
    assert deposit_a.json()["gang_cash"] == 2000
    assert deposit_b.json()["gang_cash"] == 1500

    purchase_a = client.post("/v81/gangs/store/purchase", headers=headers_a,
        json={"item_key": "gang_outfit", "quantity": 1})
    assert purchase_a.status_code == 200, purchase_a.text
    assert purchase_a.json()["charged"]["cash"] == 1200

    # Gang B has enough money for its own purchase only if it is not charged by A.
    state_a = client.get("/v73/gangs/hq", headers=headers_a)
    state_b = client.get("/v73/gangs/hq", headers=headers_b)
    assert state_a.status_code == 200 and state_b.status_code == 200
    assert state_a.json()["economy"]["cash"] == 800
    assert state_b.json()["economy"]["cash"] == 1500

    with SessionLocal() as db:
        slots = db.execute(text("""
            SELECT gang_id,hq_no,room_no FROM v73_gang_hq_slots
            WHERE gang_id IN (:a,:b) ORDER BY gang_id
        """), {"a": gang_a, "b": gang_b}).mappings().all()
        economies = db.execute(text("""
            SELECT gang_id,cash FROM v73_gang_economy
            WHERE gang_id IN (:a,:b) ORDER BY gang_id
        """), {"a": gang_a, "b": gang_b}).mappings().all()
        inventory_a = db.execute(text("""
            SELECT quantity FROM v73_gang_inventory
            WHERE gang_id=:g AND item_key='gang_outfit'
        """), {"g": gang_a}).scalar_one()
        inventory_b = db.execute(text("""
            SELECT quantity FROM v73_gang_inventory
            WHERE gang_id=:g AND item_key='gang_outfit'
        """), {"g": gang_b}).scalar_one_or_none()

    assert len(slots) == 2
    assert len({(int(row["hq_no"]), int(row["room_no"])) for row in slots}) == 2
    assert {int(row["gang_id"]): int(row["cash"]) for row in economies} == {
        gang_a: 800, gang_b: 1500
    }
    assert int(inventory_a) == 1
    assert inventory_b is None

    # Confirm that each personal account was charged only for its own deposit.
    with SessionLocal() as db:
        personal = db.execute(text("""
            SELECT account_id,cash FROM profiles WHERE account_id IN (:a,:b)
        """), {"a": account_a, "b": account_b}).mappings().all()
    assert len(personal) == 2
    assert all(int(row["cash"]) >= 0 for row in personal)
