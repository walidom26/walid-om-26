from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.v64_gang_system import (
    GangBase, GangRoom, GangWallet, GangLedger, GangStock, GangStockWithdrawal,
    GangCrateEvent, GangTrainingActive, StockWithdrawInput, SHOP, RANKS, CAPABILITIES, ACTIVITY_SITES,
    HEADQUARTERS_LAYOUT, ROOM_FEATURES, assign_room_and_wallet, calculate_training_award, DIAMOND_BUYER_POSITION,
)


def make_db():
    engine = create_engine("sqlite:///:memory:")
    GangBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(GangRoom(hq_id=hq, room_no=room, gang_id=None, assigned_at=0)
                   for hq in range(1, 7) for room in range(1, 7))
        db.commit()
    return engine


def test_exactly_36_unique_gang_rooms_and_overflow_rejected():
    engine = make_db()
    with Session(engine) as db:
        assignments = [assign_room_and_wallet(db, gang_id) for gang_id in range(1, 37)]
        db.commit()
        assert len(set(assignments)) == 36
        assert db.scalar(select(GangRoom.id).where(GangRoom.gang_id == 1)) is not None
        with pytest.raises(HTTPException) as error:
            assign_room_and_wallet(db, 37)
        assert error.value.status_code == 409


def test_room_assignment_is_idempotent_for_existing_gang():
    engine = make_db()
    with Session(engine) as db:
        first = assign_room_and_wallet(db, 14)
        second = assign_room_and_wallet(db, 14)
        db.commit()
        assert first == second
        assert db.scalar(select(GangWallet).where(GangWallet.gang_id == 14)) is not None
        assert db.scalar(select(GangRoom.id).where(GangRoom.gang_id == 14)) is not None


def test_gang_ledger_rejects_duplicate_idempotency_reference():
    engine = make_db()
    with Session(engine) as db:
        db.add(GangLedger(gang_id=1, actor_account_id=9, currency="influence",
                          amount=5, reason="test", reference="capture:mountain:cycle-1", created_at=1))
        db.commit()
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(GangLedger(gang_id=1, actor_account_id=9, currency="influence",
                                  amount=5, reason="duplicate", reference="capture:mountain:cycle-1", created_at=2))
                db.flush()


def test_six_rank_capabilities_and_separate_activity_sites():
    assert len(RANKS) == 6
    assert RANKS[0] == "leader" and RANKS[-1] == "recruit"
    assert "treasury.manage" in CAPABILITIES["leader"]
    assert "treasury.manage" not in CAPABILITIES["recruit"]
    assert set(ACTIVITY_SITES) == {"industrial_complex", "smuggling_route", "resource_yard"}
    assert not (set(ACTIVITY_SITES) & {"mountain", "city", "port"})



def test_training_award_is_time_bounded_and_daily_cap_is_enforced():
    assert calculate_training_award(60, 0) == (1, 0)
    assert calculate_training_award(600, 4) == (10, 2)
    assert calculate_training_award(1800, 18) == (2, 1)
    assert calculate_training_award(1200, 20) == (0, 0)
    with pytest.raises(ValueError):
        calculate_training_award(29, 0)



def test_six_headquarters_each_have_six_private_rooms_and_all_required_features():
    assert len(HEADQUARTERS_LAYOUT) == 6
    assert all(len(hq["rooms"]) == 6 for hq in HEADQUARTERS_LAYOUT)
    assert all(room["access"] == "assigned_gang_members_only"
               for hq in HEADQUARTERS_LAYOUT for room in hq["rooms"])
    assert {
        "leader_office", "secure_treasury", "operations_board", "gang_shop",
        "weapon_storage", "wardrobe", "training_room", "leaderboards", "trophy_gallery",
    }.issubset(set(ROOM_FEATURES))



def test_gang_stock_is_shared_and_has_unique_item_row_per_gang():
    engine = make_db()
    with Session(engine) as db:
        db.add(GangStock(gang_id=14, item_key="smg_ammo", quantity=120, updated_at=1))
        db.commit()
        row = db.scalar(select(GangStock).where(
            GangStock.gang_id == 14, GangStock.item_key == "smg_ammo"))
        assert row.quantity == 120
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(GangStock(gang_id=14, item_key="smg_ammo", quantity=1, updated_at=2))
                db.flush()


def test_every_gang_rank_can_train_but_recruits_cannot_withdraw_stock():
    assert all("training.participate" in CAPABILITIES[rank] for rank in RANKS)
    assert "stock.withdraw" not in CAPABILITIES["recruit"]
    assert all("stock.withdraw" in CAPABILITIES[rank] for rank in RANKS[:-1])



def test_stock_withdrawal_reference_is_unique_and_payload_requires_reference():
    engine = make_db()
    with Session(engine) as db:
        db.add(GangStockWithdrawal(reference="gangstock:cycle:account:001",
            gang_id=14, account_id=77, item_key="smg_ammo", quantity=30, created_at=100))
        db.commit()
        with pytest.raises(IntegrityError):
            db.add(GangStockWithdrawal(reference="gangstock:cycle:account:001",
                gang_id=14, account_id=77, item_key="smg_ammo", quantity=30, created_at=101))
            db.commit()
    with pytest.raises(Exception):
        StockWithdrawInput(item_key="smg_ammo", quantity=1)
    valid = StockWithdrawInput(item_key="smg_ammo", quantity=1, reference="gangstock:valid:account:002")
    assert valid.reference.startswith("gangstock:")



def test_all_non_room_gang_shop_items_are_delivered_to_shared_stock():
    for key in ("diamond_crate_small", "smg_ammo_box", "rifle_ammo_box",
                "medical_kit_crate", "armor_vest_crate", "weapon_attachment_slot",
                "gang_uniform_pack", "vehicle_livery_pack"):
        assert SHOP[key].get("stock_item")
        assert int(SHOP[key].get("stock_quantity", 0)) > 0



def test_diamond_crate_events_are_idempotent():
    engine = make_db()
    with Session(engine) as db:
        db.add(GangCrateEvent(reference="crate:gang14:member7:one",
            gang_id=14, account_id=7, reward_item="raw_diamond", quantity=4, created_at=1))
        db.commit()
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(GangCrateEvent(reference="crate:gang14:member7:one",
                    gang_id=14, account_id=7, reward_item="raw_diamond", quantity=4, created_at=2))
                db.flush()



def test_training_rewards_require_the_exact_assigned_room_station():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app/v64_gang_system.py").read_text(encoding="utf-8")
    assert "def require_training_station(db, account_id: int, gang_id: int):" in source
    assert "Training is only available at your assigned room's training station" in source
    start = source.split('@app.post("/v64/gangs/training/start")', 1)[1].split(
        '@app.post("/v64/gangs/training/finish")', 1)[0]
    finish = source.split('@app.post("/v64/gangs/training/finish")', 1)[1].split(
        '@app.get("/v64/gangs/training/me")', 1)[0]
    assert "require_training_station(db, account.id, int(m[\"gang_id\"]))" in start
    assert "require_training_station(db, account.id, int(m[\"gang_id\"]))" in finish



def test_raw_diamond_buyer_is_at_the_smuggling_activity_site():
    assert DIAMOND_BUYER_POSITION == ACTIVITY_SITES["smuggling_route"]["world_position"]
    assert DIAMOND_BUYER_POSITION == [-3400.0, 2400.0]



def test_only_one_active_training_session_per_account():
    engine = make_db()
    with Session(engine) as db:
        db.add(GangTrainingActive(account_id=7, session_id="training-session-0001", started_at=1))
        db.commit()
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(GangTrainingActive(account_id=7, session_id="training-session-0002", started_at=2))
                db.flush()



def test_room_allocation_remains_unique_across_independent_request_sessions():
    engine = make_db()
    assignments = []
    for gang_id in range(1, 37):
        with Session(engine) as db:
            assignments.append(assign_room_and_wallet(db, gang_id))
            db.commit()
    assert len(set(assignments)) == 36
    with Session(engine) as db:
        rows = db.scalars(select(GangRoom).order_by(GangRoom.hq_id, GangRoom.room_no)).all()
        assert len(rows) == 36
        assert {row.gang_id for row in rows} == set(range(1, 37))
        with pytest.raises(HTTPException) as error:
            assign_room_and_wallet(db, 37)
        assert error.value.status_code == 409
