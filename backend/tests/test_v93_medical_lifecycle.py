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



def test_ems_dispatch_ids_are_created_only_from_server_confirmation():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    request = ems.split("func _request_help() -> void:", 1)[1].split("func _apply_job()", 1)[0]
    create_result = ems.split('elif operation == "rp_emergency_create":', 1)[1].split('elif operation == "rp_emergency_list":', 1)[0]
    assert "var incident_create_pending := false" in ems
    assert "var incident_claim_pending := false" in ems
    assert "incident_create_pending" in ems
    assert "ApiClient.create_rp_emergency_incident(" in request
    assert "Time.get_unix_time_from_system() * 1000" not in request
    assert "calls.append(" not in request
    assert 'var confirmed_id := int(incident.get("id",0))' in create_result
    assert "calls.push_front(confirmed_call)" in create_result
    assert 'if confirmed_id <= 0 or position.is_empty():' in create_result


def test_ems_claim_and_field_care_wait_for_server_confirmation():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    claim = ems.split("func _accept_call() -> void:", 1)[1].split("func _navigate_call()", 1)[0]
    first_aid = ems.split("func _first_aid() -> void:", 1)[1].split("func _use_kit()", 1)[0]
    kit = ems.split("func _use_kit() -> void:", 1)[1].split("func _load_patient()", 1)[0]
    transport = ems.split("func _load_patient() -> void:", 1)[1].split("func _complete_mission()", 1)[0]
    assert "incident_claim_pending = true" in claim
    assert 'active_call["status"] = "accepted"' not in claim
    assert "ApiClient.claim_rp_emergency_incident" in claim
    assert "ApiClient.treat_rp_emergency_patient" in first_aid
    assert "patient_hp = mini" not in first_aid
    assert "ApiClient.treat_rp_emergency_patient" in kit
    assert "GameCore.use_inventory_item" not in kit
    assert "ApiClient.update_rp_emergency_incident" in transport
    assert 'mission_stage = "transport"' not in transport



def test_hospital_treatment_button_updates_real_player_health_through_backend():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    treatment = ems.split("func _treat_hospital() -> void:", 1)[1].split("func _set_call_marker", 1)[0]
    callback = ems.split('elif operation == "hospital_treatment":', 1)[1].split('elif operation == "rp_emergency_create":', 1)[0]
    assert "ApiClient.request_hospital_treatment()" in treatment
    assert "patient_hp = 100" not in treatment
    assert "patient_condition = \"متعافٍ\"" not in treatment
    assert "ApiClient.fetch_medical_status()" in callback
    assert 'payload.get("health",100)' in callback
    assert 'payload.get("cost",0)' in callback
    assert 'payload.get("cash",0)' in callback


def test_hospital_respawn_updates_the_live_world_pose_and_broadcasts_to_nearby_players():
    source = source_for("medical_respawn")
    assert "session = live_world.by_account.get(account.id)" in source
    assert 'current = live_world.rooms.get(room, {}).get(account.id)' in source
    assert 'current["state"] = pose' in source
    assert "live_world._index_pose(room, account.id, current, pose)" in source
    assert 'live_world.last_pose[account.id] = (pose["x"], pose["y"], pose["z"], now_mono, seq)' in source
    assert "await live_world.broadcast_pose(room, account.id" in source
    assert '"type": "player_position"' in source



def test_ems_reconnect_restores_only_the_call_assigned_to_the_current_character():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    listing = ems.split('elif operation == "rp_emergency_list":', 1)[1].split('elif operation == "rp_emergency_claim":', 1)[0]
    assert 'int(call.get("assigned_to",0)) == ApiClient.current_account_id' in listing
    assert 'call_status in ["accepted","enroute","on_scene","transporting"]' in listing
    assert 'mission_stage = "enroute"' in listing
    assert 'mission_stage = "scene"' in listing
    assert 'mission_stage = "transport"' in listing
    assert 'int(call.get("assigned_to",0)) == 0' in listing
    assert 'existing.merge(server_call,true)' in listing



def test_emergency_proximity_uses_current_authenticated_world_pose_before_durable_snapshot():
    live = source_for("_rp_live_world_position")
    resolver = source_for("_rp_player_position")
    hospital = source_for("hospital_treatment")
    assert "live_world.by_account.get(int(account_id))" in live
    assert 'live_world.rooms.get(room, {}).get(int(account_id))' in live
    assert 'entry.get("ws") is not websocket' in live
    assert 'entry.get("state")' in live
    assert "live_position = _rp_live_world_position(account_id)" in resolver
    assert "if live_position is not None:" in resolver
    assert "live_position = _rp_live_world_position(account.id)" in hospital
    assert "if live_position is None and not durable_position:" in hospital



def test_ems_handoff_requires_field_care_before_transport_and_completes_patient_recovery():
    source = source_for("rp_update_emergency_status")
    transport = source.split('elif data.status == "transporting":', 1)[1].split('elif data.status == "resolved":', 1)[0]
    handoff = source.split('elif data.status == "resolved":', 1)[1].split('row.status = data.status', 1)[0]
    assert "care_exists = db.scalar(select(RpMedicalCareLog.id)" in transport
    assert "if not care_exists:" in transport
    assert "timer.death_at = max(int(timer.death_at), now + 180)" in transport
    assert "care_exists = db.scalar(select(RpMedicalCareLog.id)" in handoff
    assert 'patient.health = max(75, min(100, health_before_handoff))' in handoff
    assert "patient.is_down = False" in handoff
    assert 'timer.state = "hospitalized"' in handoff
    assert 'treatment="hospital_handoff"' in handoff
    assert 'patient_state.x = hospital_position["x"]' in handoff
    assert 'patient_profile.last_x = hospital_position["x"]' in handoff
    assert "session = live_world.by_account.get(patient_to_handoff)" in source
    assert '"type": "player_teleported"' in source
    assert "await live_world.broadcast_pose(room, patient_to_handoff" in source


def test_ems_hospital_handoff_teleport_is_applied_to_the_local_character():
    api = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert "signal player_teleported(position: Vector3, reason: String)" in api
    assert 'elif kind == "player_teleported":' in api
    assert "ApiClient.player_teleported.connect(_on_player_teleported)" in main
    assert "func _on_player_teleported(position: Vector3, reason: String = \"\") -> void:" in main
    assert "player.global_position = position" in main
    assert "body.velocity = Vector3.ZERO" in main



def test_ems_dashboard_displays_server_confirmed_hospital_handoff_health():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    status_handler = ems.split('elif operation == "rp_emergency_status":', 1)[1].split('elif operation == "rp_emergency_treat":', 1)[0]
    resolved = status_handler.split('"resolved":', 1)[1].split('_finalize_mission_completion()', 1)[0]
    assert 'payload.get("patient_health",75)' in resolved
    assert 'patient_condition = "تم تسليم المصاب إلى المستشفى واستعاد وعيه"' in resolved



def test_ems_lifecycle_emits_server_verified_faction_task_evidence():
    status = source_for("rp_update_emergency_status")
    care = source_for("rp_treat_emergency_patient")
    on_scene = status.split('if row.service == "ems" and data.status == "on_scene":', 1)[1].split(
        'row.status = data.status', 1
    )[0]
    handoff = status.split('event="hospital_handoff"', 1)[1].split("patient_to_handoff = row.caller_id", 1)[0]
    assert 'action_key="ems.patient_intake"' in on_scene
    assert 'action_key="ems.transport"' in handoff
    assert 'evidence_action = "ems.revive" if data.treatment == "revive" else "ems.treat"' in care
    assert "FactionActionLog(" in care
    assert "details=f\"incident={row.id};treatment={data.treatment}" in care


def test_ems_task_evidence_is_written_inside_the_verified_medical_transaction():
    status = source_for("rp_update_emergency_status")
    care = source_for("rp_treat_emergency_patient")
    assert status.index('action_key="ems.patient_intake"') < status.index("db.commit()")
    assert status.index('action_key="ems.transport"') < status.index("db.commit()")
    assert care.index("evidence_action =") < care.index("db.commit()")
