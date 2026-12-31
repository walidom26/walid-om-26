"""V53 player business ownership, staff permissions and payroll tests."""
import os
import tempfile
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v53_business.db")
os.environ["JWT_SECRET"] = "test-only-v53-business-secret"

from fastapi.testclient import TestClient
import time
from app.main import app, SessionLocal, Profile, Account, live_world

client = TestClient(app)


class MemoryBusinessSocket:
    async def send_text(self, raw):
        return None


def install_customer_storefront_session(account_id: int, server_id: str, x: float, z: float):
    room = f"{server_id}:v53-customer-storefront-{account_id}"
    ws = MemoryBusinessSocket()
    state = {"x": float(x), "y": 0.15, "z": float(z), "heading": 0.0}
    entry = {
        "ws": ws,
        "joined": 0.0,
        "session_epoch": 1,
        "last_seq": 1,
        "last_pose_at": 0.0,
        "last_input_at": 0.0,
        "last_chat": 0.0,
        "rtt_ms": None,
        "state": state,
        "avatar": {},
        "visible_players": set(),
        "interior_id": "",
        "interior_return_pose": None,
        "interior_floor": 0,
    }
    live_world.rooms.setdefault(room, {})[account_id] = entry
    live_world.by_account[account_id] = (room, ws)
    live_world._index_pose(room, account_id, entry, state)
    live_world.last_pose[account_id] = (state["x"], state["y"], state["z"], time.monotonic(), 1)
    return room, ws


def clear_customer_storefront_session(account_id: int, room: str, ws) -> None:
    live_world.rooms.get(room, {}).pop(account_id, None)
    live_world.by_account.pop(account_id, None)
    if not live_world.rooms.get(room):
        live_world.rooms.pop(room, None)


def register(email, name):
    r = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert r.status_code == 200, r.text
    token = r.json().get("access_token") or r.json().get("token")
    assert token
    return {"Authorization": "Bearer " + token}


def test_business_purchase_staff_contract_and_payroll():
    owner = register("owner-v53@test.invalid", "OwnerV53")
    worker = register("worker-v53@test.invalid", "WorkerV53")
    stranger = register("stranger-v53@test.invalid", "StrangerV53")
    worker_id = client.get("/me", headers=worker).json()["account_id"]

    with SessionLocal() as db:
        owner_id = db.query(Account).filter_by(email="owner-v53@test.invalid").one().id
        profile = db.query(Profile).filter_by(account_id=owner_id).one()
        profile.bank = 100000
        stranger_id = db.query(Account).filter_by(email="stranger-v53@test.invalid").one().id
        stranger_profile = db.query(Profile).filter_by(account_id=stranger_id).one()
        stranger_profile.bank = 100000
        db.commit()

    catalog = client.get("/v53/businesses/catalog")
    assert catalog.status_code == 200 and len(catalog.json()) == 3
    bought = client.post("/v53/businesses/buy", headers=owner,
                         json={"business_key": "corner_cafe"})
    assert bought.status_code == 200, bought.text
    business_id = bought.json()["business"]["id"]
    first_location = bought.json()["business"]["location"]
    assert first_location["key"] == "cafe_01"
    assert first_location["x"] == 36.0 and first_location["z"] == 36.0
    assert bought.json()["bank"] == 72000

    occupied_plot = client.post("/v53/businesses/buy", headers=stranger,
                                json={"business_key": "corner_cafe", "location_key": first_location["key"]})
    assert occupied_plot.status_code == 409

    duplicate = client.post("/v53/businesses/buy", headers=owner,
                            json={"business_key": "corner_cafe"})
    assert duplicate.status_code == 409

    # Business categories are not globally monopolized: another player may
    # own a separate business of the same category.
    second_owner_purchase = client.post(
        "/v53/businesses/buy", headers=stranger,
        json={"business_key": "corner_cafe"}
    )
    assert second_owner_purchase.status_code == 200, second_owner_purchase.text
    second_location = second_owner_purchase.json()["business"]["location"]
    assert second_location["key"] == "cafe_02"
    assert second_location["key"] != first_location["key"]
    locations = client.get("/v53/businesses/locations", headers=owner)
    assert locations.status_code == 200, locations.text
    cafe_plots = [x for x in locations.json()["locations"] if x["business_key"] == "corner_cafe"]
    assert len(cafe_plots) == 3
    assert sum(1 for x in cafe_plots if x["occupied"]) == 2
    assert any(x["owned_by_you"] and x["location_key"] == first_location["key"] for x in cafe_plots)
    public = client.get("/v53/businesses/public", headers=worker)
    assert public.status_code == 200
    public_first = next(x for x in public.json()["businesses"] if x["id"] == business_id)
    assert public_first["location"]["key"] == first_location["key"]

    forbidden = client.post(f"/v53/businesses/{business_id}/employees/invite",
                            headers=stranger, json={"employee_account_id": worker_id})
    assert forbidden.status_code == 403

    invite = client.post(f"/v53/businesses/{business_id}/employees/invite",
                         headers=owner, json={"employee_account_id": worker_id})
    assert invite.status_code == 200, invite.text
    invitation_id = invite.json()["invitation_id"]

    # A pending invitation is not payroll-eligible yet.
    payroll_without_active_staff = client.post(
        f"/v53/businesses/{business_id}/payroll", headers=owner
    )
    assert payroll_without_active_staff.status_code == 409

    accepted = client.post(f"/v53/businesses/invitations/{invitation_id}/accept", headers=worker)
    assert accepted.status_code == 200, accepted.text

    # Once staff is active, payroll must reject an underfunded business.
    payroll_before_funding = client.post(f"/v53/businesses/{business_id}/payroll", headers=owner)
    assert payroll_before_funding.status_code == 400

    deposited = client.post(f"/v53/businesses/{business_id}/deposit",
                            headers=owner, json={"amount": 2000})
    assert deposited.status_code == 200

    paid = client.post(f"/v53/businesses/{business_id}/payroll", headers=owner)
    assert paid.status_code == 200, paid.text
    assert paid.json()["paid_employees"] == 1
    assert paid.json()["total_paid"] == 450

    duplicate_payroll = client.post(f"/v53/businesses/{business_id}/payroll", headers=owner)
    assert duplicate_payroll.status_code == 409

    owner_view = client.get("/v53/businesses/mine", headers=owner).json()
    assert owner_view["owned"][0]["balance"] == 1550
    worker_view = client.get("/v53/businesses/mine", headers=worker).json()
    assert worker_view["employment"][0]["status"] == "active"

    removed = client.delete(f"/v53/businesses/{business_id}/employees/{worker_id}", headers=owner)
    assert removed.status_code == 200
    rehired = client.post(f"/v53/businesses/{business_id}/employees/invite",
                          headers=owner, json={"employee_account_id": worker_id})
    assert rehired.status_code == 200


def test_business_api_requires_authentication():
    assert client.get("/v53/businesses/mine").status_code in (401, 403)


if __name__ == "__main__":
    test_business_purchase_staff_contract_and_payroll()
    test_business_api_requires_authentication()
    print("V53_BUSINESS_TESTS_PASSED")


def test_business_restock_customer_purchase_and_owner_sales_history():
    owner = register("owner-v53-sales@test.invalid", "OwnerSales")
    buyer = register("buyer-v53-sales@test.invalid", "BuyerSales")
    with SessionLocal() as db:
        owner_id = db.query(Account).filter_by(email="owner-v53-sales@test.invalid").one().id
        buyer_id = db.query(Account).filter_by(email="buyer-v53-sales@test.invalid").one().id
        owner_profile = db.query(Profile).filter_by(account_id=owner_id).one()
        buyer_profile = db.query(Profile).filter_by(account_id=buyer_id).one()
        owner_profile.bank = 100000
        buyer_profile.cash = 1000
        db.commit()
    bought = client.post("/v53/businesses/buy", headers=owner, json={"business_key":"corner_cafe"})
    assert bought.status_code == 200, bought.text
    business_id = bought.json()["business"]["id"]
    deposit = client.post(f"/v53/businesses/{business_id}/deposit", headers=owner, json={"amount":1000})
    assert deposit.status_code == 200, deposit.text
    restock = client.post(f"/v53/businesses/{business_id}/restock", headers=owner,
                          json={"product_key":"coffee","quantity":5})
    assert restock.status_code == 200, restock.text
    buyer_account = client.get("/me", headers=buyer).json()
    buyer_id = int(buyer_account["account_id"])
    location = bought.json()["business"]["location"]
    refused_remote_purchase = client.post(
        f"/v53/businesses/{business_id}/purchase", headers=buyer,
        json={"product_key":"coffee","quantity":1}
    )
    assert refused_remote_purchase.status_code == 409, refused_remote_purchase.text
    room, ws = install_customer_storefront_session(
        buyer_id, str(buyer_account.get("server_id") or "main"),
        float(location["x"]) + 2.0, float(location["z"]) + 4.5,
    )
    try:
        entered = client.post(f"/v291/businesses/{business_id}/enter", headers=buyer)
        assert entered.status_code == 200, entered.text
        assert entered.json()["interior_id"] == f"business:{business_id}"
        assert entered.json()["interior_floor"] == 0
        purchase = client.post(f"/v53/businesses/{business_id}/purchase", headers=buyer,
                               json={"product_key":"coffee","quantity":2})
        assert purchase.status_code == 200, purchase.text
        assert purchase.json()["total"] == 50
        assert purchase.json()["remaining_stock"] == 3
        history = client.get(f"/v53/businesses/{business_id}/sales", headers=owner)
        assert history.status_code == 200 and len(history.json()["sales"]) == 1
        assert history.json()["sales"][0]["total"] == 50
        denied = client.get(f"/v53/businesses/{business_id}/sales", headers=buyer)
        assert denied.status_code == 403
        empty = client.post(f"/v53/businesses/{business_id}/purchase", headers=buyer,
                            json={"product_key":"coffee","quantity":4})
        assert empty.status_code == 409
    finally:
        live_world.rooms.get(room, {}).pop(buyer_id, None)
        live_world.by_account.pop(buyer_id, None)
        live_world.last_pose.pop(buyer_id, None)
        live_world.last_persist_at.pop(buyer_id, None)
        if not live_world.rooms.get(room):
            live_world.rooms.pop(room, None)
            live_world.spatial_rooms.pop(room, None)
            live_world.watchers.pop(room, None)


def test_public_business_directory_hides_financial_and_staff_private_fields():
    owner = register("owner-v53-directory@test.invalid", "DirectoryOwner")
    visitor = register("visitor-v53-directory@test.invalid", "DirectoryVisitor")
    with SessionLocal() as db:
        owner_id = db.query(Account).filter_by(email="owner-v53-directory@test.invalid").one().id
        db.query(Profile).filter_by(account_id=owner_id).one().bank = 100000
        db.commit()
    bought = client.post("/v53/businesses/buy", headers=owner, json={"business_key":"market_store"})
    assert bought.status_code == 200, bought.text
    business_id = bought.json()["business"]["id"]
    directory = client.get("/v53/businesses/public", headers=visitor)
    assert directory.status_code == 200, directory.text
    item = next(x for x in directory.json()["businesses"] if x["id"] == business_id)
    assert item["is_owner"] is False
    assert "balance" not in item and "owner_account_id" not in item and "employees" not in item
    own_directory = client.get("/v53/businesses/public", headers=owner).json()
    own_item = next(x for x in own_directory["businesses"] if x["id"] == business_id)
    assert own_item["is_owner"] is True
    assert len(item["products"]) == 3
    assert all(product["quantity"] == 0 for product in item["products"])
    forbidden_inventory = client.get(f"/v53/businesses/{business_id}/inventory", headers=visitor)
    assert forbidden_inventory.status_code == 403
    owner_inventory = client.get(f"/v53/businesses/{business_id}/inventory", headers=owner)
    assert owner_inventory.status_code == 200 and len(owner_inventory.json()["items"]) == 3


def test_player_businesses_and_employment_are_isolated_by_server():
    owner = register("owner-v53-isolation@test.invalid", "OwnerIsolation")
    worker = register("worker-v53-isolation@test.invalid", "WorkerIsolation")
    buyer = register("buyer-v53-isolation@test.invalid", "BuyerIsolation")
    with SessionLocal() as db:
        owner_id = db.query(Account).filter_by(email="owner-v53-isolation@test.invalid").one().id
        worker_id = db.query(Account).filter_by(email="worker-v53-isolation@test.invalid").one().id
        buyer_id = db.query(Account).filter_by(email="buyer-v53-isolation@test.invalid").one().id
        db.get(Account, owner_id).server_id = "v53-owner-isolation"
        db.query(Profile).filter_by(account_id=owner_id).one().bank = 100000
        db.query(Profile).filter_by(account_id=buyer_id).one().cash = 1000
        db.get(Account, worker_id).server_id = "elite"
        db.get(Account, buyer_id).server_id = "elite"
        db.commit()

    bought = client.post("/v53/businesses/buy", headers=owner,
                         json={"business_key": "corner_cafe"})
    assert bought.status_code == 200, bought.text
    business_id = bought.json()["business"]["id"]

    public_remote = client.get("/v53/businesses/public", headers=buyer)
    assert public_remote.status_code == 200, public_remote.text
    assert all(row["id"] != business_id for row in public_remote.json()["businesses"])

    locations_remote = client.get("/v53/businesses/locations", headers=buyer)
    assert locations_remote.status_code == 200, locations_remote.text
    assert not any(row["occupied"] for row in locations_remote.json()["locations"]
                   if row["location_key"] == bought.json()["business"]["location"]["key"])

    cross_server_invite = client.post(
        f"/v53/businesses/{business_id}/employees/invite",
        headers=owner, json={"employee_account_id": worker_id}
    )
    assert cross_server_invite.status_code == 404, cross_server_invite.text

    cross_server_purchase = client.post(
        f"/v53/businesses/{business_id}/purchase", headers=buyer,
        json={"product_key": "coffee", "quantity": 1}
    )
    assert cross_server_purchase.status_code == 404, cross_server_purchase.text

    cross_server_owner_view = client.get(f"/v53/businesses/{business_id}/inventory", headers=buyer)
    assert cross_server_owner_view.status_code == 404, cross_server_owner_view.text


def test_storefront_locations_are_independent_per_server():
    local = register("v53-location-local@test.invalid", "Local Store Owner")
    remote = register("v53-location-remote@test.invalid", "Remote Store Owner")
    local_id = client.get("/me", headers=local).json()["account_id"]
    remote_id = client.get("/me", headers=remote).json()["account_id"]
    with SessionLocal() as db:
        db.get(Account, local_id).server_id = "v53-location-local"
        db.get(Account, remote_id).server_id = "v53-location-remote"
        db.get(Profile, local_id).bank = 100000
        db.get(Profile, remote_id).bank = 100000
        db.commit()

    local_buy = client.post("/v53/businesses/buy", headers=local,
                            json={"business_key":"corner_cafe"})
    remote_buy = client.post("/v53/businesses/buy", headers=remote,
                             json={"business_key":"corner_cafe"})
    assert local_buy.status_code == 200, local_buy.text
    assert remote_buy.status_code == 200, remote_buy.text
    local_business = local_buy.json()["business"]
    remote_business = remote_buy.json()["business"]
    assert local_business["location"]["key"] == "cafe_01"
    assert remote_business["location"]["key"] == "cafe_01"
    assert local_business["id"] != remote_business["id"]

    local_locations = client.get("/v53/businesses/locations", headers=local).json()["locations"]
    remote_locations = client.get("/v53/businesses/locations", headers=remote).json()["locations"]
    local_plot = next(x for x in local_locations if x["location_key"] == "cafe_01")
    remote_plot = next(x for x in remote_locations if x["location_key"] == "cafe_01")
    assert local_plot["occupied"] and remote_plot["occupied"]
    assert local_plot["owned_by_you"] and remote_plot["owned_by_you"]

    cross_view = client.get(f"/v53/businesses/{local_business['id']}/inventory", headers=remote)
    assert cross_view.status_code == 404, cross_view.text
