from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_capture_rewards_only_include_players_still_inside_the_zone():
    source = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
    exit_body = source.split("func player_exit_zone", 1)[1].split("func _remove_capture_participant", 1)[0]
    assert 'state["account_by_peer"].erase(player_id)' in exit_body
    assert "_remove_capture_participant(state, team_key, account_id)" in exit_body
    assert "seconds.erase(account_id)" in source


def test_capture_participation_clock_starts_before_first_tick_is_counted():
    source = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
    step = source.split("func _step_zone", 1)[1].split("func _capture_rate_multiplier", 1)[0]
    assert step.index('state["progress_team"] = active_team') < step.index('participant_seconds[active_team][account_id] =')
    assert 'MIN_CAPTURE_PARTICIPATION_SECONDS := 5.0' in source


def test_team_switch_removes_old_team_reward_eligibility():
    source = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
    enter = source.split("func player_enter_zone", 1)[1].split("func player_exit_zone", 1)[0]
    assert "previous_team != team_key" in enter
    assert "_remove_capture_participant(state, previous_team, account_id)" in enter
