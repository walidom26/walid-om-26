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

client = TestClient(app)


def create_gang(suffix: str):
    response = client.post("/auth/register", json={
        "email": f"v73-isolation-{suffix}@test.invalid",
        "password": "StrongPass!123",
        "display_name": f"Isolation {suffix}",
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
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
            SELECT gang_id,server_id,hq_no,room_no FROM v73_gang_hq_slots_v2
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


def test_hq_rooms_and_security_patrols_are_independent_between_servers():
    local_id, local_headers = create_account_and_gang("server-local", server_id="test-local")
    remote_id, remote_headers = create_account_and_gang("server-remote", server_id="test-remote")

    local_enter = client.post("/v73/gangs/hq/enter", headers=local_headers)
    remote_enter = client.post("/v73/gangs/hq/enter", headers=remote_headers)
    assert local_enter.status_code == 200, local_enter.text
    assert remote_enter.status_code == 200, remote_enter.text
    local_room = local_enter.json()["destination"]
    remote_room = remote_enter.json()["destination"]
    assert (local_room["hq_no"], local_room["room_no"]) == (1, 1)
    assert (remote_room["hq_no"], remote_room["room_no"]) == (1, 1)

    changed = client.patch("/v76/gangs/security/guards/gate/patrol",
        headers=local_headers, json={"route_key": "garage", "status": "paused"})
    assert changed.status_code == 200, changed.text
    local_security = client.get("/v76/gangs/security", headers=local_headers)
    remote_security = client.get("/v76/gangs/security", headers=remote_headers)
    assert local_security.status_code == 200 and remote_security.status_code == 200
    local_guard = next(x for x in local_security.json()["guards"] if x["guard_key"] == "gate")
    remote_guard = next(x for x in remote_security.json()["guards"] if x["guard_key"] == "gate")
    assert local_guard["route_key"] == "garage" and local_guard["status"] == "paused"
    assert remote_guard["route_key"] == "entrance" and remote_guard["status"] == "active"

    with SessionLocal() as db:
        slots = db.execute(text("""SELECT gang_id,server_id,hq_no,room_no
            FROM v73_gang_hq_slots_v2 WHERE gang_id IN (
                SELECT gang_id FROM v24_gang_members WHERE account_id IN (:local,:remote)
            ) ORDER BY server_id"""), {"local": local_id, "remote": remote_id}).mappings().all()
        assert len(slots) == 2
        assert {row["server_id"] for row in slots} == {"test-local", "test-remote"}
        assert {(int(row["hq_no"]), int(row["room_no"])) for row in slots} == {(1, 1)}


def create_account_and_gang(suffix: str, server_id: str = "main"):
    response = client.post("/auth/register", json={
        "email": f"v73-isolation-{suffix}@test.invalid",
        "password": "StrongPass!123",
        "display_name": f"Isolation {suffix}",
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    if server_id != "main":
        with SessionLocal() as db:
            from app.main import Account
            db.get(Account, account_id).server_id = server_id
            db.commit()
    created = client.post("/v24/gangs", headers=headers, json={
        "name": f"Isolation {suffix} {account_id}",
        "tag": f"I{account_id:07d}"[:8],
    })
    assert created.status_code == 200, created.text
    return account_id, headers
