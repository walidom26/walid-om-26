"""The recruitment authority labels must match the configured 0–13 faction ladder."""
from app.faction_recruitment_v65 import AUTHORITY_RANKS


def test_recruitment_authority_uses_public_ranks_11_through_13_with_one_based_storage():
    assert AUTHORITY_RANKS == {
        12: "النائب الثاني",
        13: "النائب الأول",
        14: "قائد الفصيل",
    }
