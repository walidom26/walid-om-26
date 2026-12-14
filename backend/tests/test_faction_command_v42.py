from app.faction_command_v42 import allowed_member_actions, can_manage_rank, canonical_rank


def test_legacy_rank_is_exposed_as_zero_based():
    assert canonical_rank(1) == 0
    assert canonical_rank(14) == 13
    assert canonical_rank(18) == 13


def test_commander_and_deputy_hierarchy():
    assert can_manage_rank(13, 12)
    assert can_manage_rank(13, 0)
    assert not can_manage_rank(13, 13)
    assert can_manage_rank(12, 10)
    assert can_manage_rank(12, 0)
    assert not can_manage_rank(12, 11)
    assert can_manage_rank(11, 10)
    assert not can_manage_rank(11, 11)


def test_rank_ten_can_add_expel_and_reprimand_but_not_promote():
    assert allowed_member_actions(10, 9) == ["reprimand", "expel"]
    assert allowed_member_actions(10, 10) == []
    assert allowed_member_actions(10, 11) == []


def test_rank_nine_can_only_reprimand_lower_members():
    assert allowed_member_actions(9, 8) == ["reprimand"]
    assert allowed_member_actions(9, 9) == []
    assert allowed_member_actions(9, 10) == []


def test_ranks_eleven_to_thirteen_have_expected_controls():
    assert allowed_member_actions(11, 10) == ["demote", "reprimand", "expel"]
    assert allowed_member_actions(12, 10) == ["demote", "reprimand", "expel"]
    assert allowed_member_actions(13, 12) == ["demote", "reprimand", "expel"]
    assert allowed_member_actions(13, 11) == ["promote", "demote", "reprimand", "expel"]


def test_rank_nine_and_ten_cannot_change_rank():
    assert can_manage_rank(10, 9)
    assert "promote" not in allowed_member_actions(10, 9)
    assert "demote" not in allowed_member_actions(9, 8)
