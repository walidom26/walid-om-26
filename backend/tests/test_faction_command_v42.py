from app.faction_command_v42 import can_manage_rank, canonical_rank


def test_legacy_rank_is_exposed_as_zero_based():
    assert canonical_rank(1) == 0
    assert canonical_rank(14) == 13
    assert canonical_rank(18) == 13


def test_commander_can_manage_every_lower_rank_but_not_equal_or_higher():
    assert can_manage_rank(13, 12)
    assert can_manage_rank(13, 0)
    assert not can_manage_rank(13, 13)


def test_deputies_can_manage_only_ranks_below_ten():
    assert can_manage_rank(12, 10)
    assert can_manage_rank(12, 9)
    assert not can_manage_rank(12, 11)
    assert can_manage_rank(11, 0)
    assert not can_manage_rank(11, 11)
    assert not can_manage_rank(10, 0)
