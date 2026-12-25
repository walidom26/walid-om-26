"""Recruitment interview authority matches the game's rank 10–13 leadership rule."""
from app.faction_recruitment_v65 import AUTHORITY_RANKS


def test_recruitment_interview_authority_is_limited_to_ranks_10_through_13():
    assert AUTHORITY_RANKS == frozenset({10, 11, 12, 13})
    assert 9 not in AUTHORITY_RANKS
    assert 14 not in AUTHORITY_RANKS
