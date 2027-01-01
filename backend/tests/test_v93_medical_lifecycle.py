"""V93 medical lifecycle, treatment and server-bound EMS contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "main.py"
TEXT = SOURCE.read_text(encoding="utf-8")


def source_for(name: str) -> str:
    start = TEXT.index(f"def {name}(")
    next_route = TEXT.find("\n@app.", start)
    return TEXT[start: next_route if next_route >= 0 else len(TEXT)]


def test_medical_status_is_read_only_and_defaults_to_healthy():
    source = source_for("medical_status")
    assert '"health": 100, "is_down": False' in source
    assert "db.add(" not in source
    assert "db.commit()" not in source
    assert 'expired = bool(timer and timer.state == "waiting" and now_ts >= timer.death_at)' in source
    assert '"respawn_available": dead' in source


def test_damage_serializes_medical_state_creation_and_updates():
    source = source_for("medical_damage")
    assert "Depends(serialized_write_db_dep)" in source
    assert "death_at=now_ts + 40" in source
    assert "row.is_down = row.health == 0" in source
    assert "row.health = max(0, row.health - amount)" in source
    assert "select(Account).where(Account.id == account.id).with_for_update()" in source
    assert "select(MedicalState).where(MedicalState.account_id == account.id).with_for_update()" in source
    assert "row.health = max(0, row.health - amount)" in source
    assert "row.is_down = row.health == 0" in source


def test_down_state_has_server_timed_ems_rescue_and_death_choice():
    assert "class MedicalDownTimer(Base):" in TEXT
    assert 'def medical_call_ems(' in TEXT
    assert 'def medical_choose_death(' in TEXT
    assert "death_at=now_ts + 40" in TEXT
    assert "RpEmergencyIncident(" in TEXT
    assert 'timer.state = "dead"' in TEXT
    assert 'timer.state = "revived"' in TEXT
    assert '"/medical/call-ems"' in (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert '"/medical/choose-death"' in (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    overlay = (ROOT / "scripts" / "systems" / "medical_down_overlay.gd").read_text(encoding="utf-8")
    assert "40 ثانية حتى الوفاة" in overlay
    assert "اتصال بالإسعاف" in overlay
    assert "اختيار الموت" in overlay


def test_hospital_treatment_locks_wallet_and_health_and_prevents_repeat_charge():
    source = source_for("hospital_treatment")
    assert "Depends(serialized_write_db_dep)" in source
    assert "select(Profile).where(Profile.account_id == account.id).with_for_update()" in source
    assert "select(MedicalState).where(MedicalState.account_id == account.id).with_for_update()" in source
    assert 'if row.health >= 100 and not row.is_down:' in source
    assert '"cost": 0' in source
    assert 'kind="hospital"' in source
    assert "db.commit()" in source
    assert "select(PlayerState).where(PlayerState.account_id == account.id).with_for_update()" in source
    assert "hospital_distance > 30.0 and not inside_hospital_interior" in source


def test_ems_revive_is_limited_to_same_server_and_downed_players():
    source = source_for("revive_player")
    assert "Depends(serialized_write_db_dep)" in source
    assert "target.server_id != actor.server_id" in source
    assert "if not row or not row.is_down:" in source
    assert 'raise HTTPException(409, "Player is not down and does not need revival")' in source
    assert 'action="medical_revive"' in source
    assert "now_ts >= timer.death_at" in source


def test_medical_damage_rejects_invalid_amounts_and_down_players_cannot_be_damaged_again():
    source = source_for("medical_damage")
    assert "if amount < 1 or amount > 50:" in source
    assert 'raise HTTPException(409, "Player is already down")' in source


def test_death_timeout_can_be_recovered_only_through_server_hospital_respawn():
    source = source_for("medical_respawn")
    assert "Depends(serialized_write_db_dep)" in source
    assert 'timer.state == "dead" or expired' in source
    assert 'spawn = {"x": 14.0, "y": 0.15, "z": -14.0}' in source
    assert 'timer.state = "respawned"' in source
    assert "row.health = 75" in source
    assert 'state.x, state.y, state.z = spawn["x"], spawn["y"], spawn["z"]' in source


def test_fall_damage_is_reported_on_landing_and_uses_the_server_medical_endpoint():
    player = (ROOT / "scripts" / "player.gd").read_text(encoding="utf-8")
    api = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert "FALL_SAFE_HEIGHT := 4.5" in player
    assert "_apply_fall_damage(_fall_start_y - global_position.y)" in player
    assert "ApiClient.report_medical_damage(damage)" in player
    assert '"/medical/damage?amount=%d"' in api
    assert "func respawn_medical_player()" in api


def test_ems_resuscitation_closes_the_same_server_down_timer():
    source = source_for("rp_treat_emergency_patient")
    assert 'patient_timer.state = "revived"' in source
    assert "patient_timer.death_at = max(int(patient_timer.death_at), now + 90)" in source
    assert "now >= patient_timer.death_at" in source



def test_ems_roster_membership_and_progression_are_server_authoritative():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    roster = (ROOT / "scripts" / "ui" / "faction_roster_panel.gd").read_text(encoding="utf-8")
    assert "func _open_server_roster() -> void:" in ems
    assert 'game.faction_roster_panel.call("open_panel")' in ems
    assert "func open_panel() -> void:" in roster
    assert "ApiClient.fetch_v41_faction_progression()" in ems
    assert "ApiClient.fetch_v41_faction_service_points_ledger(20)" in ems
    assert "ApiClient.fetch_v23_faction_records(20)" in ems
    assert "func _hire()" not in ems
    assert "func _promote()" not in ems
    assert "func _leave()" not in ems
    assert "employees" not in ems
    assert "wages" not in ems


def test_ems_mission_completion_never_grants_local_pay_or_rank():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    finish = ems.split("func _finalize_mission_completion() -> void:", 1)[1].split("func _examine()", 1)[0]
    assert "career_rank" not in finish
    assert "reward" not in finish
    assert "wages" not in finish
    assert "ApiClient.fetch_v41_faction_progression()" in finish
    assert "ApiClient.fetch_v41_faction_service_points_ledger(20)" in finish
    assert "ApiClient.fetch_v23_faction_records(20)" in finish
