from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EMS = (ROOT / "scripts/systems/ems_hospital.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
V27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")


def test_ems_staff_actions_use_the_shared_server_roster():
    assert 'func _open_server_roster() -> void:' in EMS
    assert 'roster_panel.call("open_panel")' in EMS
    assert 'ApiClient.fetch_v41_faction_members("", "all", "rank_desc", 1, 25)' in EMS
    assert 'func _hire()' not in EMS
    assert 'func _promote()' not in EMS
    assert 'func _leave()' not in EMS


def test_ems_duty_and_payroll_are_never_simulated_locally():
    duty = EMS.split("func _toggle_duty() -> void:", 1)[1].split("\nfunc ", 1)[0]
    finalize = EMS.split("func _finalize_mission_completion() -> void:", 1)[1].split("\nfunc ", 1)[0]
    assert "ApiClient.toggle_faction_duty()" in duty
    assert 'ApiClient.access_token.is_empty()' in duty
    assert "on_duty = not on_duty" not in duty
    assert "wages" not in EMS
    assert "employees" not in EMS
    assert "career_rank" not in finalize
    assert "reward" not in finalize
    assert "fetch_v41_faction_progression()" in finalize
    assert "fetch_v41_faction_service_points_ledger(20)" in finalize


def test_ems_transport_proof_is_written_after_server_verified_hospital_handoff():
    route = MAIN.split('@app.patch("/rp/emergency/incidents/{incident_id}/status")', 1)[1].split('@app.post("/medical/supplies/issue")', 1)[0]
    assert 'hospital_distance > 30.0' in route
    assert 'inside_hospital_interior' in route
    assert 'if data.status == "resolved" and row.service == "ems":' in route
    assert 'action_key="ems.transport"' in route
    assert 'hospital_handoff=confirmed' in route
    assert 'record_model.action_key == "ems.transport"' in route


def test_transport_action_matches_the_faction_task_evidence_contract():
    task_evidence_rules = V27.split("TASK_EVIDENCE_RULES =", 1)[1]
    ems_task_evidence = task_evidence_rules.split('("ems","نقل مريض")', 1)[1].split("\n", 1)[0]
    assert '"ems.transport"' in ems_task_evidence
    assert 'func _open_faction_tasks() -> void:' in EMS
    assert 'ApiClient.fetch_v27_faction_tasks()' in EMS
    assert 'ApiClient.fetch_v23_faction_records(20)' in EMS


def test_ems_incident_creation_never_invents_a_local_dispatch_id_or_ghost_call():
    request = EMS.split("func _request_help() -> void:", 1)[1].split("\nfunc ", 1)[0]
    response = EMS.split('elif operation == "rp_emergency_create":', 1)[1].split('elif operation == "rp_emergency_list":', 1)[0]
    assert "incident_create_pending" in EMS
    assert "Time.get_unix_time_from_system() * 1000" not in request
    assert "active_call = {" not in request
    assert "calls.append(active_call)" not in request
    assert "incident_create_pending = false" in response
    assert 'var confirmed_id := int(incident.get("id", 0))' in response
    assert "if confirmed_id <= 0 or position.is_empty():" in response
    assert "calls.push_front(confirmed_call)" in response
    assert "active_call = {}" in response
