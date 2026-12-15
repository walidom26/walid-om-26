from datetime import datetime, timedelta, timezone
import pytest
from app.v57_friday_championship import (
    ROUND_RULES, FINALIST_REWARD, ENTRY_FEE_CASH, PODIUM_REWARDS,
    registration_opens_at, registration_is_open, evaluate_round, final_prizes,
)

def test_registration_window_is_exactly_15_minutes():
    start = datetime(2026, 12, 18, 20, 0, tzinfo=timezone(timedelta(hours=1)))
    assert registration_opens_at(start) == start - timedelta(minutes=15)
    assert registration_is_open(start - timedelta(minutes=15), start)
    assert registration_is_open(start - timedelta(seconds=1), start)
    assert not registration_is_open(start, start)

def test_entry_fee_and_reward_configuration():
    assert ENTRY_FEE_CASH == 30_000
    assert FINALIST_REWARD == {"cash": 100_000, "gold": 0}
    assert PODIUM_REWARDS == {
        1: {"cash": 800_000, "gold": 30},
        2: {"cash": 500_000, "gold": 20},
        3: {"cash": 300_000, "gold": 10},
    }

def test_round_progression_counts():
    assert [(r["entrants"], r["advance"]) for r in ROUND_RULES] == [(100,80),(80,50),(50,30),(30,20),(20,10),(10,3)]

@pytest.mark.parametrize("n,q", [(1,80),(2,50),(3,30),(4,20),(5,10),(6,3)])
def test_round_closes_exactly_when_qualifier_target_is_reached(n, q):
    entrants = list(range(1, ROUND_RULES[n-1]["entrants"] + 1))
    now = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)
    assert not evaluate_round(n, entrants, entrants[:q-1], now)["closed"]
    result = evaluate_round(n, entrants, entrants[:q], now)
    assert result["closed"] and len(result["qualified_ids"]) == q
    assert len(result["eliminated_ids"]) == len(entrants)-q

def test_three_minute_break():
    now = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)
    result = evaluate_round(1, range(1,101), range(1,81), now)
    assert datetime.fromisoformat(result["next_round_at"]) == now + timedelta(minutes=3)
    assert result["break_seconds"] == 180

def test_invalid_and_duplicate_finishers_are_ignored():
    result = evaluate_round(6, range(1,11), [99,1,1,2,2,3,4], datetime.now(timezone.utc))
    assert result["qualified_ids"] == [1,2,3]
    assert result["eliminated_ids"] == list(range(4,11))

def test_top_ten_cash_and_only_podium_gets_gold():
    rows = {r["account_id"]: r for r in final_prizes(range(1,11), [7,2,9])}
    assert len(rows) == 10
    assert all(r["cash"] >= 100_000 for r in rows.values())
    assert all(r["gold"] == 0 for pid, r in rows.items() if pid not in (7,2,9))
    assert (rows[7]["cash"], rows[7]["gold"]) == (900_000,30)
    assert (rows[2]["cash"], rows[2]["gold"]) == (600_000,20)
    assert (rows[9]["cash"], rows[9]["gold"]) == (400_000,10)
    assert (rows[1]["cash"], rows[1]["gold"]) == (100_000,0)

def test_final_requires_ten_finalists_and_three_unique_podium_finishers():
    with pytest.raises(ValueError):
        final_prizes(range(1,10), [1,2,3])
    with pytest.raises(ValueError):
        final_prizes(range(1,11), [1,1,2])
