from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
import pytest

from app.v65_gang_rewards import (
    RewardBase, CaptureEvent, CaptureState, RewardClaim, DailySurprise,
    GangActivityEvent, GangDailyActivityClaim, PUBLIC_CAPTURE_REWARDS, ACTIVITY_SITE_REWARDS,
    SURPRISE_TYPES, GOVERNMENT_FACTIONS, calculate_public_surprise_reward,
    is_valid_government_capture_participant,
)


def test_v65_reward_schema_creates_all_durable_tables():
    engine = create_engine("sqlite:///:memory:")
    RewardBase.metadata.create_all(engine)
    names = set(inspect(engine).get_table_names())
    assert {
        "v65_capture_events", "v65_capture_state", "v65_reward_claims",
        "v65_daily_surprises", "v65_gang_activity_events", "v65_gang_daily_activity_claims",
    }.issubset(names)


def test_public_capture_rewards_are_fixed_and_distinct_from_activity_sites():
    assert PUBLIC_CAPTURE_REWARDS["mountain"]["cash"] == 15000
    assert PUBLIC_CAPTURE_REWARDS["mountain"]["influence"] == 5
    assert PUBLIC_CAPTURE_REWARDS["city"]["cash"] == 10000
    assert PUBLIC_CAPTURE_REWARDS["city"]["influence"] == 3
    assert PUBLIC_CAPTURE_REWARDS["port"]["cash"] == 20000
    assert PUBLIC_CAPTURE_REWARDS["port"]["influence"] == 7
    assert set(ACTIVITY_SITE_REWARDS) == {
        "industrial_complex", "smuggling_route", "resource_yard"
    }
    assert not set(ACTIVITY_SITE_REWARDS).intersection(PUBLIC_CAPTURE_REWARDS)


def test_daily_surprises_are_exactly_three_types_and_can_share_time():
    assert set(SURPRISE_TYPES) == {"double", "special", "gold"}
    engine = create_engine("sqlite:///:memory:")
    RewardBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            DailySurprise(zone_id="mountain", day_key="2026-12-18",
                          surprise_type=kind, due_at=1000, status="pending")
            for kind in SURPRISE_TYPES
        ])
        db.commit()
        assert db.query(DailySurprise).filter_by(zone_id="mountain").count() == 3


def test_capture_event_keeps_historical_gang_owner():
    engine = create_engine("sqlite:///:memory:")
    RewardBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(CaptureEvent(event_id="mountain:seq-1:randomnonce",
            zone_id="mountain", owner_kind="gang", owner_key="gang:14",
            gang_id=14, captured_at=100))
        db.commit()
        row = db.get(CaptureEvent, "mountain:seq-1:randomnonce")
        assert row.gang_id == 14
        assert row.owner_key == "gang:14"


def test_government_capture_allowlist_excludes_gang_activity_sites():
    assert GOVERNMENT_FACTIONS == {"police", "army", "republican_guard", "ems"}
    assert "mountain" not in GOVERNMENT_FACTIONS
    assert "industrial_complex" not in PUBLIC_CAPTURE_REWARDS



def test_daily_activity_reward_claim_is_unique_per_member_and_game_day():
    engine = create_engine("sqlite:///:memory:")
    RewardBase.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(GangDailyActivityClaim(account_id=77, gang_id=14,
                                      day_key="2026-12-18", created_at=100))
        db.commit()
        with pytest.raises(IntegrityError):
            db.add(GangDailyActivityClaim(account_id=77, gang_id=14,
                                          day_key="2026-12-18", created_at=200))
            db.commit()



@pytest.mark.parametrize(
    ("zone", "kind", "expected"),
    [
        ("mountain", "double", {"cash": 30000, "gold": 0, "influence": 10}),
        ("city", "double", {"cash": 20000, "gold": 0, "influence": 6}),
        ("port", "double", {"cash": 40000, "gold": 0, "influence": 14}),
        ("mountain", "special", {"cash": 15000, "gold": 5, "influence": 5}),
        ("city", "special", {"cash": 10000, "gold": 5, "influence": 3}),
        ("port", "special", {"cash": 20000, "gold": 5, "influence": 7}),
        ("mountain", "gold", {"cash": 0, "gold": 20, "influence": 0}),
        ("city", "gold", {"cash": 0, "gold": 20, "influence": 0}),
        ("port", "gold", {"cash": 0, "gold": 20, "influence": 0}),
    ],
)
def test_surprise_payout_amounts_follow_the_spec(zone, kind, expected):
    assert calculate_public_surprise_reward(zone, kind) == expected


def test_surprise_calculation_rejects_non_public_zone_and_unknown_type():
    with pytest.raises(ValueError):
        calculate_public_surprise_reward("industrial_complex", "double")
    with pytest.raises(ValueError):
        calculate_public_surprise_reward("mountain", "jackpot")



def test_surprise_rewards_match_the_three_public_capture_zones():
    assert calculate_public_surprise_reward("mountain", "double") == {
        "cash": 30000, "gold": 0, "influence": 10
    }
    assert calculate_public_surprise_reward("city", "special") == {
        "cash": 10000, "gold": 5, "influence": 3
    }
    assert calculate_public_surprise_reward("port", "special") == {
        "cash": 20000, "gold": 5, "influence": 7
    }
    assert calculate_public_surprise_reward("port", "gold") == {
        "cash": 0, "gold": 20, "influence": 0
    }



def test_three_daily_surprise_reward_types_match_the_requested_rules():
    assert calculate_public_surprise_reward("mountain", "double") == {
        "cash": 30000, "gold": 0, "influence": 10
    }
    assert calculate_public_surprise_reward("city", "special") == {
        "cash": 10000, "gold": 5, "influence": 3
    }
    assert calculate_public_surprise_reward("port", "gold") == {
        "cash": 0, "gold": 20, "influence": 0
    }



def test_surprise_rewards_match_the_exact_three_daily_modes():
    assert calculate_public_surprise_reward("mountain", "double") == {
        "cash": 30000, "gold": 0, "influence": 10}
    assert calculate_public_surprise_reward("city", "special") == {
        "cash": 10000, "gold": 5, "influence": 3}
    assert calculate_public_surprise_reward("port", "gold") == {
        "cash": 0, "gold": 20, "influence": 0}
    with pytest.raises(ValueError):
        calculate_public_surprise_reward("industrial_complex", "double")


def test_government_capture_pays_only_current_members_in_verified_participant_set():
    from types import SimpleNamespace
    assert is_valid_government_capture_participant(
        SimpleNamespace(faction_id="police", on_duty=False), "police")
    assert is_valid_government_capture_participant(
        SimpleNamespace(faction_id="republican_guard", on_duty=True), "republican_guard")
    assert not is_valid_government_capture_participant(
        SimpleNamespace(faction_id="army", on_duty=True), "police")
    assert not is_valid_government_capture_participant(None, "police")



def test_smuggling_activity_grants_raw_diamonds_for_sale_not_direct_diamond_currency():
    assert ACTIVITY_SITE_REWARDS["smuggling_route"]["diamonds"] == 0
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "app/v65_gang_rewards.py").read_text(encoding="utf-8")
    assert "quantity=quantity+3" not in source
    assert "quantity=quantity+3" not in source
    assert "VALUES(:a,'raw_diamond',3)" in source
