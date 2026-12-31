"""V290 server-authoritative faction interior instance integration tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v290_interiors.db")
os.environ["JWT_SECRET"] = "test-only-v290-interior-secret-000000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import (
    app,
    SessionLocal,
    Account,
    FactionMembership,
    FactionMemberUnit,
    Profile,
    live_world,
)


class MemoryWebSocket:
    def __init__(self):
        self.sent = []

    async def send_text(self, raw):
        self.sent.append(raw)


client = TestClient(app)


_registration_index = 0


def _register_police_member():
    global _registration_index
    _registration_index += 1
    email = f"v290-police-member-{_registration_index}@test.invalid"
    display_name = f"V290Police{_registration_index}"
    response = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "V290InteriorPass!123",
            "display_name": display_name,
        },
    )
    assert response.status_code == 200, response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    with SessionLocal() as db:
        account = db.scalar(
            select(Account).where(Account.email == email)
        )
        assert account is not None
        account_id = account.id
        server_id = account.server_id or "main"
        db.add(
            FactionMembership(
                account_id=account_id,
                faction_id="police",
                rank=5,
                on_duty=True,
            )
        )
        db.add(FactionMemberUnit(account_id=account_id, unit_id="general"))
        db.commit()
    return headers, account_id, server_id


def _install_world_session(account_id, server_id, x=-2800.0, z=2800.0):
    room = f"{server_id}:v290-interior-test-{account_id}"
    ws = MemoryWebSocket()
    entry = {
        "ws": ws,
        "joined": 0.0,
        "session_epoch": 1,
        "last_seq": 1,
        "last_pose_at": 0.0,
        "last_input_at": 0.0,
        "last_chat": 0.0,
        "rtt_ms": None,
        "state": {"x": x, "y": 0.15, "z": z, "heading": 17.0},
        "avatar": {"display_name": f"V290Player{account_id}"},
        "visible_players": set(),
        "interior_id": "",
        "interior_return_pose": None,
        "interior_floor": 0,
    }
    live_world.rooms.setdefault(room, {})[account_id] = entry
    live_world.by_account[account_id] = (room, ws)
    live_world._index_pose(room, account_id, entry, entry["state"])
    live_world.last_pose[account_id] = (x, 0.15, z, 0.0, 1)
    return room, ws, entry


def _cleanup_session(account_id, room, ws):
    entry = live_world.rooms.get(room, {}).get(account_id)
    if entry:
        cell = entry.get("spatial_cell")
        if cell is not None:
            members = live_world.spatial_rooms.get(room, {}).get(cell, set())
            members.discard(account_id)
            if not members:
                live_world.spatial_rooms.get(room, {}).pop(cell, None)
        live_world.rooms.get(room, {}).pop(account_id, None)
    if not live_world.rooms.get(room):
        live_world.rooms.pop(room, None)
        live_world.spatial_rooms.pop(room, None)
        live_world.watchers.pop(room, None)
    live_world.by_account.pop(account_id, None)
    live_world.send_locks.pop(id(ws), None)
    live_world.last_pose.pop(account_id, None)
    live_world.last_persist_at.pop(account_id, None)
    live_world.rate.pop(account_id, None)


def test_official_hq_entry_floor_change_and_exit_are_server_authoritative():
    headers, account_id, server_id = _register_police_member()
    room, ws, entry = _install_world_session(account_id, server_id)
    try:
        entered = client.post(
            "/v290/interiors/enter",
            headers=headers,
            json={"interior_id": "police_hq"},
        )
        assert entered.status_code == 200, entered.text
        payload = entered.json()
        assert payload["success"] is True
        assert payload["interior_id"] == "police_hq"
        assert payload["position"] == {
            "x": 0.0,
            "y": -149.75,
            "z": 5.5,
            "heading": 0.0,
        }
        assert entry["interior_id"] == "police_hq"
        assert entry["interior_return_pose"] == {
            "x": -2800.0,
            "y": 0.15,
            "z": 2800.0,
            "heading": 17.0,
        }

        floor = client.post(
            "/v290/interiors/floor",
            headers=headers,
            json={
                "faction_id": "police",
                "room_id": "traffic_office",
                "floor_index": 1,
            },
        )
        assert floor.status_code == 200, floor.text
        assert floor.json()["floor_index"] == 1
        assert floor.json()["position"]["y"] == -145.45
        assert entry["interior_floor"] == 1
        assert entry["state"]["x"] == 12.2
        assert entry["state"]["y"] == -145.45

        wrong_floor = client.post(
            "/v290/interiors/floor",
            headers=headers,
            json={
                "faction_id": "police",
                "room_id": "chief_office",
                "floor_index": 1,
            },
        )
        assert wrong_floor.status_code == 403, wrong_floor.text

        wrong_building = client.post(
            "/v290/interiors/floor",
            headers=headers,
            json={
                "faction_id": "army",
                "room_id": "base_hall",
                "floor_index": 1,
            },
        )
        assert wrong_building.status_code == 403, wrong_building.text

        exited = client.post("/v290/interiors/exit", headers=headers)
        assert exited.status_code == 200, exited.text
        assert exited.json()["interior_id"] == ""
        assert exited.json()["position"] == {
            "x": -2800.0,
            "y": 0.15,
            "z": 2800.0,
            "heading": 17.0,
        }
        assert entry["interior_id"] == ""
        assert "interior_return_pose" not in entry
        assert entry["state"]["x"] == -2800.0
        assert entry["state"]["z"] == 2800.0
        assert any('"action":"enter"' in raw for raw in ws.sent)
        assert any('"action":"floor"' in raw for raw in ws.sent)
        assert any('"action":"exit"' in raw for raw in ws.sent)
    finally:
        _cleanup_session(account_id, room, ws)


def test_civilian_can_enter_each_public_official_reception_only_at_its_real_site():
    response = client.post(
        "/auth/register",
        json={
            "email": "v290-public-doors@test.invalid",
            "password": "V290PublicPass!123",
            "display_name": "V290Visitor",
        },
    )
    assert response.status_code == 200, response.text
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    with SessionLocal() as db:
        account = db.scalar(
            select(Account).where(Account.email == "v290-public-doors@test.invalid")
        )
        assert account is not None
        account_id = account.id
        server_id = account.server_id or "main"
    room, ws, entry = _install_world_session(account_id, server_id)
    public_doors = (
        ("police", "police_hq", -2800.0, 2800.0),
        ("army", "army_hq", -2800.0, -2800.0),
        ("republican_guard", "republican_guard_hq", 2750.0, -4075.0),
        ("ems", "ems_hospital", 90.0, -1362.0),
    )
    try:
        for faction_id, interior_id, x, z in public_doors:
            update = live_world.set_authoritative_pose(account_id, x, 0.15, z)
            assert update is not None
            entered = client.post(
                "/v290/interiors/enter",
                headers=headers,
                json={"interior_id": interior_id},
            )
            assert entered.status_code == 200, f"{interior_id}: {entered.text}"
            assert entry["interior_id"] == interior_id
            expected_floor = 1 if interior_id == "ems_hospital" else 0
            assert entered.json()["interior_floor"] == expected_floor
            assert entry["interior_floor"] == expected_floor
            exited = client.post("/v290/interiors/exit", headers=headers)
            assert exited.status_code == 200, f"{interior_id}: {exited.text}"
            assert exited.json()["position"]["x"] == x
            assert exited.json()["position"]["z"] == z
            assert entry["interior_id"] == ""
    finally:
        _cleanup_session(account_id, room, ws)


def test_winter_palace_cannot_be_opened_through_the_guard_hq_proximity_anchor():
    headers, account_id, server_id = _register_police_member()
    room, ws, entry = _install_world_session(account_id, server_id)
    try:
        response = client.post(
            "/v290/interiors/enter",
            headers=headers,
            json={"interior_id": "republican_guard_palace"},
        )
        assert response.status_code == 404, response.text
        assert entry["interior_id"] == ""
        assert entry["interior_return_pose"] is None
    finally:
        _cleanup_session(account_id, room, ws)


def test_official_hq_entry_rejects_players_outside_the_server_verified_site():
    headers, account_id, server_id = _register_police_member()
    room, ws, entry = _install_world_session(account_id, server_id, x=0.0, z=0.0)
    try:
        response = client.post(
            "/v290/interiors/enter",
            headers=headers,
            json={"interior_id": "police_hq"},
        )
        assert response.status_code == 403, response.text
        assert entry["interior_id"] == ""
        assert entry["interior_return_pose"] is None
        assert entry["state"]["x"] == 0.0
    finally:
        _cleanup_session(account_id, room, ws)


def test_custody_cannot_be_bypassed_by_using_the_shared_building_exit():
    headers, account_id, server_id = _register_police_member()
    room, ws, entry = _install_world_session(account_id, server_id)
    try:
        entered = client.post(
            "/v290/interiors/enter",
            headers=headers,
            json={"interior_id": "police_hq"},
        )
        assert entered.status_code == 200, entered.text
        with SessionLocal() as db:
            profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
            assert profile is not None
            profile.jail_until = int(time.time()) + 3600
            db.commit()
        blocked_exit = client.post("/v290/interiors/exit", headers=headers)
        assert blocked_exit.status_code == 403, blocked_exit.text
        assert entry["interior_id"] == "police_hq"
        assert entry["interior_return_pose"] is not None
    finally:
        with SessionLocal() as db:
            profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
            if profile:
                profile.jail_until = 0
                db.commit()
        _cleanup_session(account_id, room, ws)


def test_ems_elevator_contract_matches_the_real_three_level_hospital_layout():
    root = Path(__file__).resolve().parents[2]
    interior_source = (root / "backend" / "app" / "v290_faction_interiors.py").read_text(encoding="utf-8")
    faction_source = (root / "backend" / "app" / "factions_v27.py").read_text(encoding="utf-8")
    client_source = (root / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert '"room_ids": ["medical_supply_store", "reception", "patient_ward"]' in interior_source
    assert '"spawn_floor": 1' in interior_source
    assert 'spawn_floor = int(spec.get("spawn_floor", 0))' in interior_source
    assert '"interior_floor": spawn_floor' in interior_source
    assert 'var room_ids := ["medical_supply_store", "reception", "patient_ward"]' in client_source
    assert 'active_interior_floor = int(payload.get("interior_floor", 0))' in client_source
    for room_id in ("medical_supply_store", "reception", "patient_ward"):
        assert f'"id":"{room_id}"' in faction_source
    assert '"id":"medical_supply_store","name":"مخزن المستلزمات الطبية","floor":0' in faction_source
    assert '"id":"reception","name":"الاستقبال والفرز","floor":1' in faction_source
    assert '"id":"triage","name":"فرز الحالات","floor":1' in faction_source
    assert '"id":"patient_ward","name":"جناح المرضى","floor":2' in faction_source
    assert '"position": lambda floor: (0.0, [-604.7, -599.7, -595.1][floor], 8.0)' in interior_source
    assert '"room_ids": ["public_lobby", "traffic_office", "operations_command", "chief_office"]' in interior_source
    assert '"room_ids": ["gate", "base_hall", "command_hall"]' in interior_source
    assert '"room_ids": ["reception", "service_hall", "upper_hall"]' in interior_source
    assert 'var floor_room_ids := ["public_lobby", "traffic_office", "operations_command", "chief_office"]' in client_source
    assert 'var room_ids := ["gate", "base_hall", "command_hall"]' in client_source
    assert 'var room_ids := ["reception", "service_hall", "upper_hall"]' in client_source
    assert 'var captured_floor := floor_index' in client_source


def test_interior_presence_never_leaks_into_exterior_nearby_visibility_or_chat():
    source = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    broadcast = source[source.index("async def broadcast_pose"):source.index("async def broadcast_leave")]
    assert 'str(entry.get("interior_id") or "") != str(source_entry.get("interior_id") or "")' in broadcast
    assert 'int(entry.get("interior_floor", 0)) != int(source_entry.get("interior_floor", 0))' in broadcast
    assert 'outgoing["interior_id"] = str(source_entry.get("interior_id") or "")' in broadcast
    assert 'outgoing["interior_floor"] = int(source_entry.get("interior_floor", 0))' in broadcast
    assert 'str(entry.get("interior_id") or "") != str(current.get("interior_id") or "")' in source
    assert '"interior_id": str(target.get("interior_id") or "")' in source
    assert 'entry.get("interior_return_pose") if entry.get("interior_id") else entry.get("state")' in source
    assert 'if not current.get("interior_id") and now-live_world.last_persist_at' in source
    assert 'if str(other.get("interior_id") or "") != str(current.get("interior_id") or ""): continue' in source
    assert 'if int(entry.get("interior_floor", 0)) != int(current.get("interior_floor", 0)):' in source
    assert 'if int(other.get("interior_floor", 0)) != int(current.get("interior_floor", 0)): continue' in source
    assert '"action":"custody_exit"' in source
    assert '"position":cell' in source
    assert '"position":pinned' in source
    assert 'entry.get("custody_position", POLICE_CUSTODY_POSITION)' in source
    voice_source = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "voice_interview_system.gd").read_text(encoding="utf-8")
    assert 'distance >= 35.0' in voice_source
    assert 'position_age_ms > 1500' in voice_source
    assert 'position_packet' in voice_source
    assert '"interior_id": local_voice_interior_id' in voice_source
    assert '"interior_floor": local_voice_interior_floor' in voice_source
    assert 'if not same_interior or not same_floor:' in voice_source
    assert '"interior_id": str(parsed.get("interior_id", ""))' in voice_source
    assert '"interior_floor": int(parsed.get("interior_floor", -1))' in voice_source
    client_source = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert 'active_interior_id, active_interior_floor' in client_source
    interior_source = (Path(__file__).resolve().parents[1] / "app" / "v290_faction_interiors.py").read_text(encoding="utf-8")
    assert 'int(other.get("interior_floor", 0)) != int(entry.get("interior_floor", 0))' in interior_source
    assert '"interior_floor": int(other.get("interior_floor", 0))' in interior_source
    assert 'await send_existing_peers(room, account, ws, entry)' in interior_source


print("PASS V290: server-authorized HQ entry, server-synchronized elevator, exact room/building validation, safe exterior return, and separate interior/exterior multiplayer visibility.")
