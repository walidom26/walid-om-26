from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.v65_gang_rewards import (
    RewardBase, CaptureEvent, RewardClaim, DailySurprise, GangDailyActivityClaim,
    PUBLIC_CAPTURE_POINTS, PUBLIC_CAPTURE_REWARDS, ACTIVITY_SITE_REWARDS,
    GOVERNMENT_FACTIONS, SURPRISE_TYPES,
)


def test_public_capture_geometry_matches_the_three_fixed_world_circles():
    assert PUBLIC_CAPTURE_POINTS == {
        "mountain": (-3500.0, -2700.0, 45.0),
        "city": (0.0, 0.0, 37.5),
        "port": (-4200.0, 0.0, 50.0),
    }
    assert set(PUBLIC_CAPTURE_POINTS) == {"mountain", "city", "port"}


def test_public_capture_base_rewards_and_surprises_match_the_game_contract():
    assert PUBLIC_CAPTURE_REWARDS == {
        "mountain": {"cash": 15000, "influence": 5, "periodic_cash": 1500},
        "city": {"cash": 10000, "influence": 3, "periodic_cash": 1000},
        "port": {"cash": 20000, "influence": 7, "periodic_cash": 2000},
    }
    assert set(SURPRISE_TYPES) == {"double", "special", "gold"}
    assert GOVERNMENT_FACTIONS == {"police", "army", "republican_guard", "ems"}


def test_gang_pve_sites_are_separate_from_public_capture_zones():
    assert set(ACTIVITY_SITE_REWARDS) == {
        "industrial_complex", "smuggling_route", "resource_yard"
    }
    assert not (set(ACTIVITY_SITE_REWARDS) & set(PUBLIC_CAPTURE_POINTS))


def test_reward_and_event_tables_enforce_idempotency_constraints():
    engine = create_engine("sqlite:///:memory:")
    RewardBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaptureEvent(event_id="capture:mountain:1:nonce", zone_id="mountain",
                            owner_kind="gang", owner_key="gang:1", gang_id=1, captured_at=100))
        db.commit()
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(CaptureEvent(event_id="capture:mountain:1:nonce", zone_id="mountain",
                                    owner_kind="gang", owner_key="gang:1", gang_id=1, captured_at=101))
                db.flush()

        db.add(RewardClaim(reference="periodic:mountain:100:10", zone_id="mountain",
                           gang_id=1, account_id=10, currency="cash", amount=1500,
                           reward_kind="periodic", created_at=100))
        db.commit()
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(RewardClaim(reference="periodic:mountain:100:10", zone_id="mountain",
                                   gang_id=1, account_id=10, currency="cash", amount=1500,
                                   reward_kind="periodic", created_at=101))
                db.flush()


def test_surprises_and_daily_member_claims_have_unique_daily_keys():
    engine = create_engine("sqlite:///:memory:")
    RewardBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(DailySurprise(zone_id="mountain", day_key="2026-12-18",
                             surprise_type="double", due_at=100, fired_at=0, status="pending"))
        db.add(GangDailyActivityClaim(account_id=7, gang_id=2, day_key="2026-12-18", created_at=100))
        db.commit()
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(DailySurprise(zone_id="mountain", day_key="2026-12-18",
                                     surprise_type="double", due_at=200, fired_at=0, status="pending"))
                db.flush()
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(GangDailyActivityClaim(account_id=7, gang_id=2,
                                              day_key="2026-12-18", created_at=200))
                db.flush()


def test_v65_reward_worker_is_registered_in_the_live_backend():
    root = Path(__file__).resolve().parents[1]
    economy = (root / "app" / "v57_economy_and_race_prizes.py").read_text(encoding="utf-8")
    rewards = (root / "app" / "v65_gang_rewards.py").read_text(encoding="utf-8")
    assert "from app.v65_gang_rewards import register_v65_gang_rewards" in economy
    assert "register_v65_gang_rewards(app, engine, SessionLocal" in economy
    assert "class RewardWorkerLease" in rewards
    assert "UPDATE v65_reward_worker_lease SET lease_until=:until" in rewards
    assert 'app.add_event_handler("startup", start_reward_worker)' in rewards
    assert 'app.add_event_handler("shutdown", stop_reward_worker)' in rewards



def test_raw_diamond_smuggling_loot_and_dangerous_buyer_are_end_to_end_wired():
    project_root = Path(__file__).resolve().parents[2]
    backend_root = project_root / "backend"
    backend = (backend_root / "app" / "v64_gang_system.py").read_text(encoding="utf-8")
    rewards = (backend_root / "app" / "v65_gang_rewards.py").read_text(encoding="utf-8")
    client = (project_root / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    main = (project_root / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert "item_id='raw_diamond'" in rewards
    assert "player_states WHERE account_id=:a" in backend
    assert "item_id='raw_diamond'" in backend
    assert 'reason="raw_diamond_sale"' in backend
    assert "func v64_gang_sell_raw_diamonds" in client
    assert '"gang_diamond_sale"' in main
    assert '"v64_gang_diamond_sale"' in main



def test_backend_game_and_world_share_one_coordinate_for_each_pve_site():
    project_root = Path(__file__).resolve().parents[2]
    backend = (project_root / "backend" / "app" / "v64_gang_system.py").read_text(encoding="utf-8")
    world = (project_root / "scripts" / "world_expansion.gd").read_text(encoding="utf-8")
    main = (project_root / "scripts" / "main.gd").read_text(encoding="utf-8")
    for x, z in [("-2600.0", "900.0"), ("-3400.0", "2400.0"), ("1800.0", "-1800.0")]:
        assert f'"world_position": [{x}, {z}]' in backend
        assert f"Vector3({x},0.0,{z})" in world
        assert f"Vector3({x}, 0.04, {z})" in main
    assert '"gang_diamond_sale"' in world
    assert 'if action_key == &"gang_diamond_sale":' in main



def test_daily_gang_activity_rewards_replenish_shared_ammo_and_attachment_stock():
    root = Path(__file__).resolve().parents[2]
    rewards = (root / "backend" / "app" / "v65_gang_rewards.py").read_text(encoding="utf-8")
    assert "ammo.quantity += 5" in rewards
    assert 'item_key == "weapon_attachment_slot_token"' in rewards
    assert "attachment.quantity += 1" in rewards
    assert "per_gang_daily_count.get(gang_id, 0) >= 20" in rewards



def test_production_requires_dedicated_game_server_secret():
    root = Path(__file__).resolve().parents[2]
    main = (root / "backend/app/main.py").read_text(encoding="utf-8")
    compose = (root / "backend/docker-compose.yml").read_text(encoding="utf-8")
    preflight = (root / "tools/production_preflight.py").read_text(encoding="utf-8")
    assert "WISE_CITY_GAME_SERVER_TOKEN" in main
    assert "len(_configured_game_server_token) < 32" in main
    assert "WISE_CITY_GAME_SERVER_TOKEN" in compose
    assert 'os.getenv("WISE_CITY_GAME_SERVER_TOKEN", "")' in preflight
