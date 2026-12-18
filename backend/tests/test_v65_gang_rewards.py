from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
import pytest

from app.v65_gang_rewards import (
    RewardBase, CaptureEvent, CaptureState, RewardClaim, DailySurprise,
    GangActivityEvent, GangDailyActivityClaim, PUBLIC_CAPTURE_REWARDS, ACTIVITY_SITE_REWARDS,
    SURPRISE_TYPES, GOVERNMENT_FACTIONS,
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
