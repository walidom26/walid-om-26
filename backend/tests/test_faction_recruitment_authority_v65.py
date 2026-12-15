"""The recruitment authority labels must match the configured 0–13 faction ladder."""
from app.faction_recruitment_v65 import AUTHORITY_RANKS


def test_recruitment_authority_uses_top_three_faction_ranks():
    assert AUTHORITY_RANKS == {
        11: "النائب الثاني",
        12: "النائب الأول",
        13: "قائد الفصيل",
    }
