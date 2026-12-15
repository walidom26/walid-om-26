"""Pure rules engine for the twice-weekly elimination championship."""
from __future__ import annotations
from datetime import datetime, timedelta
from typing import Iterable

ROUND_BREAK_SECONDS = 180
REGISTRATION_LEAD_SECONDS = 900
ENTRY_FEE_CASH = 30_000
FINALIST_REWARD = {"cash": 100_000, "gold": 0}
PODIUM_REWARDS = {
    1: {"cash": 800_000, "gold": 30},
    2: {"cash": 500_000, "gold": 20},
    3: {"cash": 300_000, "gold": 10},
}
ROUND_RULES = (
    {"number": 1, "name": "التصفيات الأولى", "entrants": 100, "advance": 80},
    {"number": 2, "name": "التصفيات الثانية", "entrants": 80, "advance": 50},
    {"number": 3, "name": "التصفيات الثالثة", "entrants": 50, "advance": 30},
    {"number": 4, "name": "نصف النهائي", "entrants": 30, "advance": 20},
    {"number": 5, "name": "ما قبل النهائي", "entrants": 20, "advance": 10},
    {"number": 6, "name": "النهائي الكبير", "entrants": 10, "advance": 3},
)

def registration_opens_at(start_at: datetime) -> datetime:
    if start_at.tzinfo is None:
        raise ValueError("start_at must be timezone-aware")
    return start_at - timedelta(seconds=REGISTRATION_LEAD_SECONDS)

def registration_is_open(now: datetime, start_at: datetime) -> bool:
    if now.tzinfo is None or start_at.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return registration_opens_at(start_at) <= now < start_at

def round_rule(round_number: int) -> dict:
    if not 1 <= round_number <= len(ROUND_RULES):
        raise ValueError("round_number must be between 1 and 6")
    return dict(ROUND_RULES[round_number - 1])

def evaluate_round(round_number: int, entrants: Iterable[int], finish_order: Iterable[int], now: datetime) -> dict:
    """Close once the qualifier threshold is reached using server finish order."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    rule = round_rule(round_number)
    entrant_ids = list(dict.fromkeys(int(x) for x in entrants))
    if len(entrant_ids) != rule["entrants"]:
        raise ValueError("incorrect entrant count for round")
    allowed, ordered, seen = set(entrant_ids), [], set()
    for raw_id in finish_order:
        player_id = int(raw_id)
        if player_id in allowed and player_id not in seen:
            ordered.append(player_id)
            seen.add(player_id)
            if len(ordered) == rule["advance"]:
                break
    closed = len(ordered) == rule["advance"]
    eliminated = [p for p in entrant_ids if p not in set(ordered)] if closed else []
    next_at = now + timedelta(seconds=ROUND_BREAK_SECONDS) if closed and round_number < 6 else None
    return {
        "round": round_number, "name": rule["name"], "entrants": len(entrant_ids),
        "finishers_recorded": len(ordered), "required_qualifiers": rule["advance"],
        "qualified_ids": ordered, "eliminated_ids": eliminated, "closed": closed,
        "next_round_at": next_at.isoformat() if next_at else None,
        "break_seconds": ROUND_BREAK_SECONDS if next_at else 0,
        "championship_complete": bool(closed and round_number == 6),
    }

def final_prizes(finalist_ids: Iterable[int], podium_order: Iterable[int]) -> list[dict]:
    """Top ten receive $100k; podium adds cash and Gold, never a shared Gold grant."""
    finalists = list(dict.fromkeys(int(x) for x in finalist_ids))
    if len(finalists) != 10:
        raise ValueError("the final must contain exactly 10 finalists")
    podium, seen = [], set()
    for raw_id in podium_order:
        player_id = int(raw_id)
        if player_id in finalists and player_id not in seen:
            podium.append(player_id)
            seen.add(player_id)
            if len(podium) == 3:
                break
    if len(podium) != 3:
        raise ValueError("three valid podium finishers are required")
    places = {pid: place for place, pid in enumerate(podium, 1)}
    results = []
    for pid in finalists:
        place = places.get(pid)
        bonus = PODIUM_REWARDS.get(place, {"cash": 0, "gold": 0})
        results.append({
            "account_id": pid, "place": place,
            "cash": FINALIST_REWARD["cash"] + bonus["cash"],
            "gold": bonus["gold"],
            "finalist_cash": FINALIST_REWARD["cash"],
            "finalist_gold": 0,
        })
    return results
