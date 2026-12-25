"""Public leadership ranks 10–13 map to one-based database ranks 11–14."""
from app.faction_recruitment_v65 import AUTHORITY_RANKS


def test_recruitment_interview_authority_matches_public_rank_ladder():
    assert AUTHORITY_RANKS == frozenset({11, 12, 13, 14})
    assert 10 not in AUTHORITY_RANKS
    assert 15 not in AUTHORITY_RANKS
