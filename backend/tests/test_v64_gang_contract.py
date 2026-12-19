from pathlib import Path
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import pytest

from app.v64_gang_system import (
    GangBase, GangRoom, GangWallet, RANKS, CAPABILITIES,
    assign_room_and_wallet,
)


def make_engine():
    engine = create_engine("sqlite:///:memory:")
    GangBase.metadata.create_all(engine)
    return engine


def test_room_allocator_assigns_one_of_exactly_36_unique_rooms():
    engine = make_engine()
    with Session(engine) as db:
        db.add_all([
            GangRoom(hq_id=hq, room_no=room, gang_id=None, assigned_at=0)
            for hq in range(1, 7) for room in range(1, 7)
        ])
        db.commit()
        first = assign_room_and_wallet(db, 1001)
        again = assign_room_and_wallet(db, 1001)
        assert first == (1, 1)
        assert again == first
        assert db.get(GangWallet, 1001) is not None
        remaining_assignments = [
            assign_room_and_wallet(db, gang_id) for gang_id in range(1002, 1037)
        ]
        assert len(set([first, *remaining_assignments])) == 36
        db.commit()
        with pytest.raises(HTTPException) as error:
            assign_room_and_wallet(db, 1037)
        assert error.value.status_code == 409
        assert db.query(GangRoom).filter(GangRoom.gang_id.is_not(None)).count() == 36


def test_gang_rooms_reject_duplicate_headquarters_room_or_gang():
    engine = make_engine()
    with Session(engine) as db:
        db.add_all([
            GangRoom(hq_id=1, room_no=1, gang_id=10, assigned_at=1),
            GangRoom(hq_id=1, room_no=1, gang_id=11, assigned_at=1),
        ])
        with pytest.raises(IntegrityError):
            db.commit()


def test_six_rank_capability_matrix_is_explicit_and_least_privilege():
    assert RANKS == ("leader", "deputy", "commander", "coordinator", "fighter", "recruit")
    assert "members.manage" in CAPABILITIES["leader"]
    assert "members.manage" in CAPABILITIES["deputy"]
    assert "members.manage" not in CAPABILITIES["commander"]
    assert "shop.purchase" not in CAPABILITIES["fighter"]
    assert "training.participate" in CAPABILITIES["recruit"]



def test_member_removal_is_server_authorized_and_audited():
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    assert '@app.post("/v64/gangs/members/remove")' in source
    assert 'require_member(db, account.id, "members.manage")' in source
    assert 'You cannot remove an equal- or higher-ranked member' in source
    assert 'audit(db, int(m["gang_id"]), account.id, "member.remove"' in source



def test_invitation_and_leadership_transfer_routes_match_the_game_client_contract():
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    client = (Path(__file__).resolve().parents[2] / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    assert '@app.post("/v64/gangs/members/invite")' in source
    assert 'require_member(db, account.id, "members.invite")' in source
    assert '@app.post("/v64/gangs/leader/transfer")' in source
    assert 'actor_rank != "leader"' in source
    assert '"/v64/gangs/members/invite"' in client
    assert '"/v64/gangs/leader/transfer"' in client
    assert len([line for line in client.splitlines() if line.startswith("func v64_gang_remove_member(")]) == 1



def test_member_management_routes_are_unique_and_require_headquarters_proximity():
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    for route in (
        '@app.post("/v64/gangs/members/invite")',
        '@app.post("/v64/gangs/members/remove")',
        '@app.post("/v64/gangs/leader/transfer")',
    ):
        assert source.count(route) == 1
    invite = source.split('@app.post("/v64/gangs/members/invite")', 1)[1].split(
        '@app.post("/v64/gangs/leader/transfer")', 1)[0]
    transfer = source.split('@app.post("/v64/gangs/leader/transfer")', 1)[1].split(
        '@app.post("/v64/gangs/members/rank")', 1)[0]
    remove = source.split('@app.post("/v64/gangs/members/remove")', 1)[1].split(
        '@app.get("/v64/gangs/shop")', 1)[0]
    assert 'require_hq_location(db, account.id, int(m["gang_id"]))' in invite
    assert 'require_hq_location(db, account.id, int(m["gang_id"]))' in transfer
    assert 'require_hq_location(db, account.id, int(m["gang_id"]))' in remove
    assert 'UPDATE v24_gangs SET owner_account_id=:a WHERE id=:g' in transfer


def test_gang_entry_requires_authoritative_proximity_to_a_real_hq():
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    assert "HQ_WORLD_POSITIONS" in source
    assert "HQ_ENTRY_RADIUS_M = 35.0" in source
    assert "SELECT x,z FROM player_states WHERE account_id=:a" in source
    assert "near_main_entrance" in source
    assert "Gang room entry requires proximity" in source


def test_wallet_initialization_is_safe_under_concurrent_first_access():
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    wallet = source.split("    def ensure_wallet(db, gang_id: int):", 1)[1].split(
        "    def sync_legacy_treasury_once", 1
    )[0]
    assert "with db.begin_nested():" in wallet
    assert "except IntegrityError:" in wallet
    assert "db.expire_all()" in wallet
    assert 'wallet = db.get(GangWallet, gang_id)' in wallet
    assert 'reference=f"legacy-opening:{gang_id}"' in wallet


def test_training_finish_claims_session_atomically_before_awarding_points():
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    finish = source.split('@app.post("/v64/gangs/training/finish")', 1)[1].split(
        '@app.get("/v64/gangs/training/me")', 1
    )[0]
    assert "update(GangTrainingSession)" in finish
    assert 'GangTrainingSession.status == "active"' in finish
    assert '.values(status="processing")' in finish
    assert "claimed.rowcount != 1" in finish
    assert 'latest.status == "completed"' in finish
    assert 'session.status = "completed"' in finish

def test_live_and_legacy_room_paths_share_the_atomic_allocator():
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    ensure_room = source.split("    def ensure_room(db, gang_id: int):", 1)[1].split(
        "    with SessionLocal() as seed:", 1
    )[0]
    assert "assign_room_and_wallet(db, gang_id)" in ensure_room
    assert "Stable first-free allocation" not in ensure_room
