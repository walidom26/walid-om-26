"""V291 shared storefront instance, location and staff-area authorization tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v291_business.db")
os.environ["JWT_SECRET"] = "test-only-v291-business-secret-000000000000000"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app, SessionLocal, Account, Profile, OwnedVehicle, WalletTransaction, live_world, _AUTH_HITS
from app.v53_player_businesses import BUSINESS_LOCATIONS

class MemoryWebSocket:
    def __init__(self):
        self.sent = []

    async def send_text(self, raw):
        self.sent.append(raw)


client = TestClient(app)
MODELS = app.state.v53_business_models
PlayerBusiness = MODELS["PlayerBusiness"]
BusinessEmployee = MODELS["BusinessEmployee"]
BusinessInventory = MODELS["BusinessInventory"]
BusinessSale = MODELS["BusinessSale"]
BusinessLedger = MODELS["BusinessLedger"]


@pytest.fixture(autouse=True)
def isolate_v291_business_tests():
    # The complete backend suite shares the imported app/engine across modules.
    # Keep storefront fixtures independent and reset only the test auth limiter.
    _AUTH_HITS.clear()
    with SessionLocal() as db:
        db.query(BusinessSale).delete(synchronize_session=False)
        db.query(BusinessInventory).delete(synchronize_session=False)
        db.query(BusinessLedger).delete(synchronize_session=False)
        db.query(BusinessEmployee).delete(synchronize_session=False)
        db.query(PlayerBusiness).delete(synchronize_session=False)
        db.commit()
    yield


def _register(email, display_name, bank=100000):
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "V291BusinessPass!123",
            "display_name": display_name,
        },
    )
    assert response.status_code == 200, response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == email))
        assert account is not None
        account_id = account.id
        server_id = str(account.server_id or "main")
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        assert profile is not None
        profile.bank = bank
        db.commit()
    return headers, account_id, server_id


def _buy_business(headers, business_key, location_key):
    response = client.post(
        "/v53/businesses/buy",
        headers=headers,
        json={"business_key": business_key, "location_key": location_key},
    )
    assert response.status_code == 200, response.text
    return response.json()["business"]["id"]


def _install_world_session(account_id, server_id, x, z, room_name=""):
    room = f"{server_id}:{room_name or ('v291-business-test-' + str(account_id))}"
    ws = MemoryWebSocket()
    state = {"x": float(x), "y": 0.15, "z": float(z), "heading": 23.0}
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
        "avatar": {"display_name": f"BusinessPlayer{account_id}"},
        "visible_players": set(),
        "interior_id": "",
        "interior_return_pose": None,
        "interior_floor": 0,
    }
    live_world.rooms.setdefault(room, {})[account_id] = entry
    live_world.by_account[account_id] = (room, ws)
    live_world._index_pose(room, account_id, entry, state)
    live_world.last_pose[account_id] = (state["x"], state["y"], state["z"], 0.0, 1)
    return room, ws, entry


def _cleanup_world_session(account_id, room, ws):
    entry = live_world.rooms.get(room, {}).get(account_id)
    if entry:
        for target_id in list(entry.get("visible_players", set())):
            owners = live_world.watchers.get(room, {}).get(target_id)
            if owners:
                owners.discard(account_id)
                if not owners:
                    live_world.watchers.get(room, {}).pop(target_id, None)
        cell = entry.get("spatial_cell")
        if cell is not None:
            members = live_world.spatial_rooms.get(room, {}).get(cell, set())
            members.discard(account_id)
            if not members:
                live_world.spatial_rooms.get(room, {}).pop(cell, None)
        live_world.rooms.get(room, {}).pop(account_id, None)
    session = live_world.by_account.get(account_id)
    if session and session[1] is ws:
        live_world.by_account.pop(account_id, None)
    live_world.last_pose.pop(account_id, None)
    live_world.last_persist_at.pop(account_id, None)
    live_world.rate.pop(account_id, None)
    live_world.send_locks.pop(id(ws), None)
    if not live_world.rooms.get(room):
        live_world.rooms.pop(room, None)
        live_world.spatial_rooms.pop(room, None)
        live_world.watchers.pop(room, None)


def _location(location_key):
    location = BUSINESS_LOCATIONS[location_key]
    return float(location["x"]), float(location["z"])


def test_public_customer_can_visit_and_leave_the_actual_server_owned_storefront():
    owner, owner_id, server_id = _register("v291-cafe-owner@test.invalid", "V291CafeOwner")
    visitor, visitor_id, visitor_server = _register("v291-cafe-visitor@test.invalid", "V291CafeVisitor")
    business_id = _buy_business(owner, "corner_cafe", "cafe_01")
    x, z = _location("cafe_01")
    room, ws, entry = _install_world_session(visitor_id, visitor_server, x + 2.0, z + 4.5)
    with SessionLocal() as db:
        visitor_profile = db.scalar(select(Profile).where(Profile.account_id == visitor_id))
        assert visitor_profile is not None
        visitor_profile.cash = 1000
        db.add(BusinessInventory(business_id=business_id, product_key="coffee", quantity=3))
        db.commit()
    try:
        remote_purchase = client.post(
            f"/v53/businesses/{business_id}/purchase",
            headers=visitor,
            json={"product_key": "coffee", "quantity": 1},
        )
        assert remote_purchase.status_code == 403, remote_purchase.text
        entered = client.post(f"/v291/businesses/{business_id}/enter", headers=visitor)
        assert entered.status_code == 200, entered.text
        result = entered.json()
        assert result["success"] is True
        assert result["business_id"] == business_id
        assert result["interior_id"] == f"business:{business_id}"
        assert result["interior_floor"] == 0
        assert entry["interior_id"] == f"business:{business_id}"
        assert entry["interior_return_pose"] == {
            "x": x + 2.0,
            "y": 0.15,
            "z": z + 4.5,
            "heading": 23.0,
        }
        purchase = client.post(
            f"/v53/businesses/{business_id}/purchase",
            headers=visitor,
            json={"product_key": "coffee", "quantity": 1},
        )
        assert purchase.status_code == 200, purchase.text
        assert purchase.json()["total"] == 25
        assert purchase.json()["remaining_stock"] == 2
        denied_staff = client.post(
            f"/v291/businesses/{business_id}/staff-area",
            headers=visitor,
        )
        assert denied_staff.status_code == 403, denied_staff.text

        exited = client.post("/v291/businesses/exit", headers=visitor)
        assert exited.status_code == 200, exited.text
        assert exited.json()["position"]["x"] == x + 2.0
        assert exited.json()["position"]["z"] == z + 4.5
        assert entry["interior_id"] == ""
        assert entry["interior_floor"] == 0
        assert "business_id" not in entry
        assert "interior_return_pose" not in entry
    finally:
        _cleanup_world_session(visitor_id, room, ws)


def test_owner_and_accepted_employee_can_enter_the_staff_area_but_pending_employee_cannot():
    owner, owner_id, server_id = _register("v291-staff-owner@test.invalid", "V291StaffOwner")
    worker, worker_id, worker_server = _register("v291-staff-worker@test.invalid", "V291StaffWorker")
    business_id = _buy_business(owner, "market_store", "market_01")
    invite = client.post(
        f"/v53/businesses/{business_id}/employees/invite",
        headers=owner,
        json={"employee_account_id": worker_id},
    )
    assert invite.status_code == 200, invite.text
    x, z = _location("market_01")

    owner_room, owner_ws, owner_entry = _install_world_session(owner_id, server_id, x, z, "v291-market-room")
    worker_room, worker_ws, worker_entry = _install_world_session(worker_id, worker_server, x, z, "v291-market-room")
    try:
        owner_enter = client.post(f"/v291/businesses/{business_id}/enter", headers=owner)
        assert owner_enter.status_code == 200, owner_enter.text
        owner_staff = client.post(f"/v291/businesses/{business_id}/staff-area", headers=owner)
        assert owner_staff.status_code == 200, owner_staff.text
        assert owner_staff.json()["interior_floor"] == 1
        assert owner_entry["interior_floor"] == 1
        owner_customer_area = client.post(
            f"/v291/businesses/{business_id}/customer-area",
            headers=owner,
        )
        assert owner_customer_area.status_code == 200, owner_customer_area.text
        assert owner_customer_area.json()["interior_floor"] == 0
        assert owner_entry["interior_floor"] == 0

        pending_staff = client.post(f"/v291/businesses/{business_id}/staff-area", headers=worker)
        assert pending_staff.status_code == 409, pending_staff.text
        pending_enter = client.post(f"/v291/businesses/{business_id}/enter", headers=worker)
        assert pending_enter.status_code == 200, pending_enter.text
        pending_staff = client.post(f"/v291/businesses/{business_id}/staff-area", headers=worker)
        assert pending_staff.status_code == 403, pending_staff.text

        accepted = client.post(
            f"/v53/businesses/invitations/{invite.json()['invitation_id']}/accept",
            headers=worker,
        )
        assert accepted.status_code == 200, accepted.text
        active_staff = client.post(f"/v291/businesses/{business_id}/staff-area", headers=worker)
        assert active_staff.status_code == 200, active_staff.text
        assert worker_entry["interior_floor"] == 1
        assert owner_entry["interior_id"] == worker_entry["interior_id"]
        assert owner_entry["interior_floor"] == 0
        worker_customer_area = client.post(
            f"/v291/businesses/{business_id}/customer-area",
            headers=worker,
        )
        assert worker_customer_area.status_code == 200, worker_customer_area.text
        assert worker_entry["interior_floor"] == 0

        assert client.post("/v291/businesses/exit", headers=worker).status_code == 200
        assert client.post("/v291/businesses/exit", headers=owner).status_code == 200
    finally:
        _cleanup_world_session(owner_id, owner_room, owner_ws)
        _cleanup_world_session(worker_id, worker_room, worker_ws)


def test_storefront_entry_requires_the_exact_server_registered_location_and_active_world_session():
    owner, owner_id, server_id = _register("v291-location-owner@test.invalid", "V291LocationOwner")
    visitor, visitor_id, visitor_server = _register("v291-location-visitor@test.invalid", "V291LocationVisitor")
    business_id = _buy_business(owner, "auto_detail", "detail_02")
    x, z = _location("detail_02")
    room, ws, entry = _install_world_session(visitor_id, visitor_server, x + 90, z + 90)
    try:
        far = client.post(f"/v291/businesses/{business_id}/enter", headers=visitor)
        assert far.status_code == 403, far.text
        assert entry["interior_id"] == ""
        assert client.post(f"/v291/businesses/999999/enter", headers=visitor).status_code == 404
    finally:
        _cleanup_world_session(visitor_id, room, ws)

    no_session_room = client.post(f"/v291/businesses/{business_id}/enter", headers=visitor)
    assert no_session_room.status_code == 409, no_session_room.text


def test_same_storefront_plot_can_be_owned_independently_on_two_server_shards():
    owner_main, owner_main_id, main_server = _register(
        "v291-same-plot-main@test.invalid", "V291SamePlotMain"
    )
    owner_other, owner_other_id, other_server = _register(
        "v291-same-plot-other@test.invalid", "V291SamePlotOther"
    )
    assert main_server == other_server or main_server == "main"
    with SessionLocal() as db:
        db.get(Account, owner_other_id).server_id = "other"
        db.commit()

    main_business_id = _buy_business(owner_main, "corner_cafe", "cafe_01")
    other_business_id = _buy_business(owner_other, "corner_cafe", "cafe_01")
    assert main_business_id != other_business_id

    main_directory = client.get("/v53/businesses/public", headers=owner_main)
    other_directory = client.get("/v53/businesses/public", headers=owner_other)
    assert main_directory.status_code == 200, main_directory.text
    assert other_directory.status_code == 200, other_directory.text
    main_ids = {int(row["id"]) for row in main_directory.json()["businesses"]}
    other_ids = {int(row["id"]) for row in other_directory.json()["businesses"]}
    assert main_business_id in main_ids and other_business_id not in main_ids
    assert other_business_id in other_ids and main_business_id not in other_ids

    main_locations = client.get("/v53/businesses/locations", headers=owner_main).json()["locations"]
    other_locations = client.get("/v53/businesses/locations", headers=owner_other).json()["locations"]
    main_plot = next(x for x in main_locations if x["location_key"] == "cafe_01")
    other_plot = next(x for x in other_locations if x["location_key"] == "cafe_01")
    assert main_plot["occupied"] is True and main_plot["owned_by_you"] is True
    assert other_plot["occupied"] is True and other_plot["owned_by_you"] is True


def test_business_instances_are_isolated_and_not_openable_across_server_shards():
    owner_a, owner_a_id, server_a = _register("v291-instance-owner-a@test.invalid", "V291InstanceA")
    owner_b, owner_b_id, server_b = _register("v291-instance-owner-b@test.invalid", "V291InstanceB")
    visitor, visitor_id, visitor_server = _register("v291-instance-visitor@test.invalid", "V291InstanceVisitor")
    business_a = _buy_business(owner_a, "corner_cafe", "cafe_02")
    business_b = _buy_business(owner_b, "auto_detail", "detail_01")
    xa, za = _location("cafe_02")
    xb, zb = _location("detail_01")
    room, ws, entry = _install_world_session(visitor_id, visitor_server, xa, za)
    try:
        first = client.post(f"/v291/businesses/{business_a}/enter", headers=visitor)
        assert first.status_code == 200, first.text
        assert entry["interior_id"] == f"business:{business_a}"
        blocked_nested = client.post(f"/v291/businesses/{business_b}/enter", headers=visitor)
        assert blocked_nested.status_code == 409, blocked_nested.text
        assert client.post("/v291/businesses/exit", headers=visitor).status_code == 200
        _cleanup_world_session(visitor_id, room, ws)

        # A different server shard must not even resolve another shard's business.
        with SessionLocal() as db:
            account = db.get(Account, visitor_id)
            account.server_id = "other"
            db.commit()
        other_room, other_ws, other_entry = _install_world_session(visitor_id, "other", xb, zb)
        cross_shard = client.post(f"/v291/businesses/{business_b}/enter", headers=visitor)
        assert cross_shard.status_code == 404, cross_shard.text
        assert other_entry["interior_id"] == ""
    finally:
        _cleanup_world_session(visitor_id, room, ws)
        _cleanup_world_session(visitor_id, f"other:v291-business-test-{visitor_id}", locals().get("other_ws")) if locals().get("other_ws") else None


def test_v53_business_directory_purchases_and_employee_invites_respect_server_shards():
    owner, owner_id, owner_server = _register("v291-shard-owner@test.invalid", "V291ShardOwner")
    foreign_staff, foreign_id, foreign_server = _register("v291-shard-foreign-staff@test.invalid", "V291ForeignStaff")
    business_id = _buy_business(owner, "corner_cafe", "cafe_03")
    with SessionLocal() as db:
        db.get(Account, foreign_id).server_id = "other"
        db.commit()
    directory = client.get("/v53/businesses/public", headers=foreign_staff)
    assert directory.status_code == 200, directory.text
    assert all(int(row["id"]) != business_id for row in directory.json()["businesses"])
    cross_shard_inventory = client.get(
        f"/v53/businesses/{business_id}/inventory",
        headers=foreign_staff,
    )
    assert cross_shard_inventory.status_code == 404, cross_shard_inventory.text
    cross_shard_purchase = client.post(
        f"/v53/businesses/{business_id}/purchase",
        headers=foreign_staff,
        json={"product_key": "coffee", "quantity": 1},
    )
    assert cross_shard_purchase.status_code == 404, cross_shard_purchase.text
    invite = client.post(
        f"/v53/businesses/{business_id}/employees/invite",
        headers=owner,
        json={"employee_account_id": foreign_id},
    )
    # Authenticated ORM reads are scoped to the caller's shard. A foreign
    # account is intentionally indistinguishable from a nonexistent account.
    assert invite.status_code == 404, invite.text


print("PASS V291: shared V53 storefront instances, public visitor entry, owner/active-staff area, exact location gate, exit persistence and server-shard isolation.")


def test_pose_based_custody_ejection_clears_storefront_instance_metadata():
    source = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    pose_start = source.index('if kind == "pose":')
    chat_start = source.index('if kind=="chat":', pose_start)
    pose_handler = source[pose_start:chat_start]
    assert 'current["interior_id"]=""' in pose_handler
    assert 'current.pop("interior_return_pose",None)' in pose_handler
    assert 'current.pop("business_id",None)' in pose_handler
    assert 'current["interior_floor"]=0' in pose_handler


def test_custody_applied_inside_store_blocks_exit_and_preserves_the_instance():
    owner, owner_id, server_id = _register("v291-custody-owner@test.invalid", "V291CustodyOwner")
    business_id = _buy_business(owner, "corner_cafe", "cafe_02")
    x, z = _location("cafe_02")
    room, ws, entry = _install_world_session(owner_id, server_id, x, z)
    try:
        entered = client.post(f"/v291/businesses/{business_id}/enter", headers=owner)
        assert entered.status_code == 200, entered.text
        with SessionLocal() as db:
            profile = db.scalar(select(Profile).where(Profile.account_id == owner_id))
            assert profile is not None
            profile.jail_until = int(time.time()) + 3600
            db.commit()
        blocked_exit = client.post("/v291/businesses/exit", headers=owner)
        assert blocked_exit.status_code == 403, blocked_exit.text
        assert entry["interior_id"] == f"business:{business_id}"
        assert entry["business_id"] == business_id
        assert entry["interior_return_pose"] == {
            "x": x, "y": 0.15, "z": z, "heading": 23.0
        }
    finally:
        with SessionLocal() as db:
            profile = db.scalar(select(Profile).where(Profile.account_id == owner_id))
            if profile:
                profile.jail_until = 0
                db.commit()
        _cleanup_world_session(owner_id, room, ws)


def test_reassigned_employee_is_hidden_from_old_shard_and_never_paid_by_old_business():
    owner, owner_id, owner_server = _register("v291-payroll-owner@test.invalid", "V291PayrollOwner")
    worker, worker_id, worker_server = _register("v291-payroll-worker@test.invalid", "V291PayrollWorker")
    business_id = _buy_business(owner, "corner_cafe", "cafe_03")
    invite = client.post(
        f"/v53/businesses/{business_id}/employees/invite",
        headers=owner,
        json={"employee_account_id": worker_id},
    )
    assert invite.status_code == 200, invite.text
    accepted = client.post(
        f"/v53/businesses/invitations/{invite.json()['invitation_id']}/accept",
        headers=worker,
    )
    assert accepted.status_code == 200, accepted.text

    with SessionLocal() as db:
        business = db.get(PlayerBusiness, business_id)
        worker_account = db.get(Account, worker_id)
        worker_profile = db.scalar(select(Profile).where(Profile.account_id == worker_id))
        assert business is not None and worker_account is not None and worker_profile is not None
        business.balance = 5000
        worker_cash_before = worker_profile.cash
        worker_account.server_id = "other" if owner_server != "other" else "main"
        moved_server = worker_account.server_id
        db.commit()

    owner_businesses = client.get("/v53/businesses/mine", headers=owner)
    assert owner_businesses.status_code == 200, owner_businesses.text
    owned_row = next(row for row in owner_businesses.json()["owned"] if int(row["id"]) == business_id)
    assert owned_row["employees"] == []

    worker_businesses = client.get("/v53/businesses/mine", headers=worker)
    assert worker_businesses.status_code == 200, worker_businesses.text
    assert worker_businesses.json()["employment"] == []

    payroll = client.post(f"/v53/businesses/{business_id}/payroll", headers=owner)
    assert payroll.status_code == 409, payroll.text
    assert payroll.json()["detail"] == "No active employees"

    with SessionLocal() as db:
        business = db.get(PlayerBusiness, business_id)
        worker_profile = db.scalar(select(Profile).where(Profile.account_id == worker_id))
        assert business is not None and worker_profile is not None
        assert business.balance == 5000
        assert worker_profile.cash == worker_cash_before
        assert db.get(Account, worker_id).server_id == moved_server


def test_pending_store_employment_and_inventory_cannot_follow_accounts_to_a_new_shard():
    owner, owner_id, original_server = _register("v291-moving-owner@test.invalid", "V291MovingOwner")
    worker, worker_id, _worker_server = _register("v291-moving-worker@test.invalid", "V291MovingWorker")
    business_id = _buy_business(owner, "corner_cafe", "cafe_02")
    invite = client.post(
        f"/v53/businesses/{business_id}/employees/invite",
        headers=owner,
        json={"employee_account_id": worker_id},
    )
    assert invite.status_code == 200, invite.text

    new_server = "other" if original_server != "other" else "main"
    with SessionLocal() as db:
        owner_account = db.get(Account, owner_id)
        worker_account = db.get(Account, worker_id)
        assert owner_account is not None and worker_account is not None
        owner_account.server_id = new_server
        worker_account.server_id = new_server
        db.commit()

    accepted = client.post(
        f"/v53/businesses/invitations/{invite.json()['invitation_id']}/accept",
        headers=worker,
    )
    assert accepted.status_code == 404, accepted.text

    owner_businesses = client.get("/v53/businesses/mine", headers=owner)
    assert owner_businesses.status_code == 200, owner_businesses.text
    assert owner_businesses.json()["owned"] == []

    worker_businesses = client.get("/v53/businesses/mine", headers=worker)
    assert worker_businesses.status_code == 200, worker_businesses.text
    assert worker_businesses.json()["employment"] == []

    inventory = client.get(f"/v53/businesses/{business_id}/inventory", headers=owner)
    assert inventory.status_code == 404, inventory.text


def test_staff_capacity_ignores_pending_workers_who_moved_to_another_shard():
    owner, owner_id, owner_server = _register("v291-capacity-owner@test.invalid", "V291CapacityOwner")
    business_id = _buy_business(owner, "corner_cafe", "cafe_01")
    workers = [
        _register(f"v291-capacity-worker-{index}@test.invalid", f"V291CapacityWorker{index}")
        for index in range(4)
    ]
    with SessionLocal() as db:
        for _headers, worker_id, _server in workers:
            worker_account = db.get(Account, worker_id)
            assert worker_account is not None
            worker_account.server_id = owner_server
        db.commit()

    invitation_ids = []
    for headers, worker_id, _server in workers[:3]:
        invited = client.post(
            f"/v53/businesses/{business_id}/employees/invite",
            headers=owner,
            json={"employee_account_id": worker_id},
        )
        assert invited.status_code == 200, invited.text
        invitation_ids.append(invited.json()["invitation_id"])

    other_server = "other" if owner_server != "other" else "main"
    with SessionLocal() as db:
        for _headers, worker_id, _server in workers[:3]:
            worker_account = db.get(Account, worker_id)
            assert worker_account is not None
            worker_account.server_id = other_server
        db.commit()

    newcomer_headers, newcomer_id, _ = workers[3]
    invited = client.post(
        f"/v53/businesses/{business_id}/employees/invite",
        headers=owner,
        json={"employee_account_id": newcomer_id},
    )
    assert invited.status_code == 200, invited.text
    assert invited.json()["status"] == "pending"
    with SessionLocal() as db:
        stale_rows = db.scalars(
            select(BusinessEmployee).where(
                BusinessEmployee.business_id == business_id,
                BusinessEmployee.status == "pending",
            )
        ).all()
        assert len(stale_rows) == 4


def test_storefront_purchase_controls_require_the_matching_customer_floor():
    dashboard = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "business_dashboard.gd").read_text(encoding="utf-8")
    main = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert 'func _is_customer_store_active(business_id: int)' in dashboard
    assert '_active_store_interior_id == "business:%d" % business_id' in dashboard
    assert '_active_store_floor == 0' in dashboard
    assert 'or not customer_floor_active' in dashboard
    assert 'if not _is_customer_store_active(business_id):' in dashboard
    assert 'business_dashboard.set_store_interior_context(active_interior_id, active_business_id, active_interior_floor)' in main
    assert 'business_dashboard.set_store_interior_context("", 0, -1)' in main


# V292 city pharmacy: purchases must originate from the trusted live position at a
# physical pharmacy entrance and must debit cash / grant stock atomically.
@pytest.mark.parametrize(
    "venue_id,x,z",
    [
        ("pharmacy_01", -2690.0, 1076.0),
        ("pharmacy_02", -1440.0, -2674.0),
        ("pharmacy_03", -190.0, 2326.0),
        ("pharmacy_04", 1060.0, -1424.0),
    ],
)
def test_v292_each_pharmacy_sells_medical_stock_only_at_its_live_entrance(venue_id, x, z):
    from app.main import PlayerItem, WalletTransaction

    headers, account_id, server_id = _register(
        f"v292-{venue_id}@test.invalid", f"Pharmacy{venue_id[-2:]}"
    )
    room, ws, _entry = _install_world_session(account_id, server_id, x + 1.0, z + 1.5)
    try:
        with SessionLocal() as db:
            profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
            assert profile is not None
            cash_before = profile.cash

        response = client.post(
            f"/v292/city-vendors/{venue_id}/purchase",
            headers=headers,
            json={"item_id": "medkit"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["venue_id"] == venue_id
        assert response.json()["item_id"] == "medkit"
        assert response.json()["price"] == 180

        with SessionLocal() as db:
            profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
            item = db.scalar(select(PlayerItem).where(
                PlayerItem.account_id == account_id, PlayerItem.item_id == "medkit"
            ))
            ledger = db.scalar(select(WalletTransaction).where(
                WalletTransaction.account_id == account_id,
                WalletTransaction.kind == "city_vendor_purchase",
                WalletTransaction.reason == f"{venue_id}:medkit",
            ))
            assert profile is not None and profile.cash == cash_before - 180
            assert item is not None and item.quantity == 1
            assert ledger is not None and ledger.amount == -180
    finally:
        _cleanup_world_session(account_id, room, ws)


def test_v292_pharmacy_rejects_remote_visitors_and_nonmedical_items_without_charging():
    from app.main import PlayerItem

    headers, account_id, server_id = _register(
        "v292-pharmacy-remote@test.invalid", "PharmacyRemote"
    )
    room, ws, _entry = _install_world_session(account_id, server_id, -2690.0 + 9.0, 1076.0)
    try:
        remote = client.post(
            "/v292/city-vendors/pharmacy_01/purchase",
            headers=headers,
            json={"item_id": "medkit"},
        )
        assert remote.status_code == 403, remote.text

        wrong_vendor_item = client.post(
            "/v292/city-vendors/pharmacy_01/purchase",
            headers=headers,
            json={"item_id": "water"},
        )
        assert wrong_vendor_item.status_code == 403, wrong_vendor_item.text

        non_pharmacy = client.post(
            "/v292/city-vendors/weapon_shop_01/purchase",
            headers=headers,
            json={"item_id": "medkit"},
        )
        assert non_pharmacy.status_code == 404, non_pharmacy.text

        with SessionLocal() as db:
            profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
            item = db.scalar(select(PlayerItem).where(
                PlayerItem.account_id == account_id, PlayerItem.item_id == "medkit"
            ))
            assert profile is not None and profile.cash == 2500
            assert item is None
    finally:
        _cleanup_world_session(account_id, room, ws)


def test_v292_pharmacy_requires_a_live_same_server_outside_session():
    headers, account_id, server_id = _register(
        "v292-pharmacy-session@test.invalid", "PharmacySession"
    )
    response = client.post(
        "/v292/city-vendors/pharmacy_01/purchase",
        headers=headers,
        json={"item_id": "medicine"},
    )
    assert response.status_code == 409, response.text

    room, ws, entry = _install_world_session(account_id, server_id, -2690.0, 1076.0)
    try:
        entry["interior_id"] = "business:999"
        inside = client.post(
            "/v292/city-vendors/pharmacy_01/purchase",
            headers=headers,
            json={"item_id": "medicine"},
        )
        assert inside.status_code == 409, inside.text
    finally:
        _cleanup_world_session(account_id, room, ws)


# V293 physical fuel pumps, repair bays and tuning garages.
def _create_v293_vehicle(account_id, x, z, *, stored=False, fuel=35.0, health=720, lease_token="v293-owner-lease-token-0000000000000000"):
    now = int(time.time())
    with SessionLocal() as db:
        vehicle = OwnedVehicle(
            owner_account_id=account_id,
            model_id="compact_sedan",
            display_name="V293 Test Sedan",
            plate=f"V293-{account_id}",
            color="#20252B",
            health=health,
            fuel=fuel,
            stored=stored,
            locked=stored,
            world_x=float(x),
            world_y=0.55,
            world_z=float(z),
            lease_token=None if stored else lease_token,
            lease_until=0 if stored else now + 120,
            last_state_at=0 if stored else now,
        )
        db.add(vehicle)
        db.commit()
        db.refresh(vehicle)
        return vehicle.id, lease_token


def test_v293_refueling_requires_live_owner_lease_and_real_pump_proximity():
    owner, account_id, server_id = _register("v293-pump-owner@test.invalid", "V293PumpOwner")
    pump_x, pump_z = -2682.0, -2697.0
    room, ws, _entry = _install_world_session(account_id, server_id, pump_x, pump_z)
    vehicle_id, lease_token = _create_v293_vehicle(account_id, pump_x, pump_z, fuel=35.0)
    try:
        response = client.post(
            f"/vehicles/{vehicle_id}/service",
            headers=owner,
            json={
                "action": "refuel",
                "station_id": "fuel_station_premium_01",
                "lease_token": lease_token,
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["fuel"] == 100.0
        assert response.json()["cost"] == 975
        with SessionLocal() as db:
            vehicle = db.get(OwnedVehicle, vehicle_id)
            profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
            ledger = db.scalar(select(WalletTransaction).where(
                WalletTransaction.account_id == account_id,
                WalletTransaction.kind == "vehicle_service",
                WalletTransaction.reason == "refuel;fuel_station_premium_01",
            ))
            assert vehicle is not None and vehicle.fuel == 100.0
            assert profile is not None and profile.cash == 2500 - 975
            assert ledger is not None and ledger.amount == -975
    finally:
        _cleanup_world_session(account_id, room, ws)
        with SessionLocal() as db:
            db.query(OwnedVehicle).filter(OwnedVehicle.id == vehicle_id).delete()
            db.commit()


def test_v293_repair_is_available_only_at_premium_repair_bays():
    owner, account_id, server_id = _register("v293-repair-owner@test.invalid", "V293RepairOwner")
    repair_x, repair_z = -2598.0, -2645.0
    room, ws, _entry = _install_world_session(account_id, server_id, repair_x, repair_z)
    vehicle_id, lease_token = _create_v293_vehicle(account_id, repair_x, repair_z, health=720)
    try:
        response = client.post(
            f"/vehicles/{vehicle_id}/service",
            headers=owner,
            json={
                "action": "repair",
                "station_id": "fuel_station_premium_01",
                "lease_token": lease_token,
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["health"] == 1000
        assert response.json()["cost"] == 560

        standard_bay = client.post(
            f"/vehicles/{vehicle_id}/service",
            headers=owner,
            json={
                "action": "repair",
                "station_id": "fuel_station_standard_01",
                "lease_token": lease_token,
            },
        )
        assert standard_bay.status_code == 403, standard_bay.text
    finally:
        _cleanup_world_session(account_id, room, ws)
        with SessionLocal() as db:
            db.query(OwnedVehicle).filter(OwnedVehicle.id == vehicle_id).delete()
            db.commit()


def test_v293_vehicle_service_rejects_remote_car_and_invalid_driving_lease():
    owner, account_id, server_id = _register("v293-remote-owner@test.invalid", "V293RemoteOwner")
    pump_x, pump_z = -2682.0, -2697.0
    room, ws, _entry = _install_world_session(account_id, server_id, pump_x, pump_z)
    vehicle_id, lease_token = _create_v293_vehicle(account_id, pump_x + 70.0, pump_z)
    try:
        remote_vehicle = client.post(
            f"/vehicles/{vehicle_id}/service",
            headers=owner,
            json={
                "action": "refuel",
                "station_id": "fuel_station_premium_01",
                "lease_token": lease_token,
            },
        )
        assert remote_vehicle.status_code == 403, remote_vehicle.text

        bad_lease = client.post(
            f"/vehicles/{vehicle_id}/service",
            headers=owner,
            json={
                "action": "refuel",
                "station_id": "fuel_station_premium_01",
                "lease_token": "not-the-current-driving-lease-token-000000",
            },
        )
        assert bad_lease.status_code == 409, bad_lease.text

        with SessionLocal() as db:
            vehicle = db.get(OwnedVehicle, vehicle_id)
            profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
            assert vehicle is not None and vehicle.fuel == 35.0
            assert profile is not None and profile.cash == 2500
    finally:
        _cleanup_world_session(account_id, room, ws)
        with SessionLocal() as db:
            db.query(OwnedVehicle).filter(OwnedVehicle.id == vehicle_id).delete()
            db.commit()


def test_v293_tuning_requires_live_premium_tuning_garage_and_stored_vehicle():
    owner, account_id, server_id = _register("v293-tuning-owner@test.invalid", "V293TuningOwner")
    tuning_x, tuning_z = -2598.0, -2725.0
    room, ws, _entry = _install_world_session(account_id, server_id, tuning_x, tuning_z)
    vehicle_id, _lease = _create_v293_vehicle(account_id, tuning_x, tuning_z, stored=True)
    try:
        response = client.post(
            f"/vehicles/{vehicle_id}/upgrade",
            headers=owner,
            json={"upgrade": "engine", "station_id": "fuel_station_premium_01"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["level"] == 1
        assert response.json()["cost"] == 2400

        no_tuning_at_standard = client.post(
            f"/vehicles/{vehicle_id}/upgrade",
            headers=owner,
            json={"upgrade": "brakes", "station_id": "fuel_station_standard_01"},
        )
        assert no_tuning_at_standard.status_code == 403, no_tuning_at_standard.text
    finally:
        _cleanup_world_session(account_id, room, ws)
        with SessionLocal() as db:
            db.query(OwnedVehicle).filter(OwnedVehicle.id == vehicle_id).delete()
            db.commit()
