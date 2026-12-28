from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
V23 = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
V27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
EXPERIENCE = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")


def test_army_training_uses_server_exams_not_fixed_local_scores():
    assert 'func _show_army_training_window()' in MAIN
    assert '"id":"army_basic"' in MAIN
    assert '"id":"army_logistics"' in MAIN
    assert 'ApiClient.fetch_v23_training_exam(captured_course)' in MAIN
    assert 'ArmyFactionSystem.complete_training(course, 85)' not in MAIN


def test_guard_training_uses_real_server_course_ids():
    assert '"id":"guard_security"' in MAIN
    assert '"id":"guard_convoy"' in MAIN
    assert '"guard_basic"' not in MAIN
    assert '"guard_palace_security"' not in MAIN


def test_training_exam_ui_is_faction_neutral():
    assert '"v23_training_exam": _show_faction_training_exam(payload)' in MAIN
    assert 'func _show_faction_training_exam(payload: Dictionary)' in MAIN
    assert 'اختبار الفصيل:' in MAIN


def test_training_catalog_matches_authoritative_course_registry():
    course_ids = (
        "police_basic", "police_traffic", "swat_qualification",
        "army_basic", "army_logistics", "guard_security", "guard_convoy", "guard_operations",
        "ems_first_aid", "ems_advanced", "ems_emergency", "ems_surgery",
    )
    for course_id in course_ids:
        assert f'"{course_id}":' in V23
        assert f'"id":"{course_id}"' in V27


def test_api_and_backend_persist_exam_results():
    assert 'func fetch_v23_training_exam(course_id: String)' in API
    assert 'func submit_v23_training_exam(course_id: String, answers: Dictionary)' in API
    assert '@app.get("/v23/factions/training/{course_id}")' in V23
    assert '@app.post("/v23/factions/training/{course_id}/submit")' in V23
    assert 'row.score, row.passed, row.completed_at = score, passed, datetime.now(timezone.utc)' in V23


def test_army_missions_use_authoritative_v27_task_board():
    assert 'func _show_army_missions_window() -> void:' in MAIN
    army_window = MAIN.split('func _show_army_missions_window() -> void:', 1)[1].split('func _show_army_armory_window()', 1)[0]
    assert 'ApiClient.fetch_v27_faction_tasks()' in army_window
    assert 'ArmyFactionSystem.claim_mission(' not in army_window
    assert 'ArmyFactionSystem.complete_mission(' not in army_window
    assert 'func fetch_v27_faction_tasks()' in API


def test_server_task_completion_checks_assignment_and_awards_army_service_points():
    assert '@app.get("/v27/factions/tasks")' in V27
    assert '@app.post("/v27/factions/tasks/claim")' in V27
    assert '@app.post("/v27/factions/tasks/complete")' in V27
    assert 'row["assigned_account_id"]!=account.id' in V27
    assert '("army", "حراسة المحيط"): 20' in V27
    assert '("army", "جولة إمداد"): 30' in V27
    assert '("army", "تدريب الوحدة"): 25' in V27


def test_army_operations_dashboard_requires_server_and_submits_real_reports():
    army_window = MAIN.split('func _show_army_missions_window() -> void:', 1)[1].split('func _show_army_armory_window()', 1)[0]
    assert 'يجب تسجيل الدخول أولاً' in army_window
    assert 'report_input.text' in army_window
    assert 'stage_note.text' in army_window
    assert 'ArmyFactionSystem.complete_mission(' not in army_window
    assert '"v95_army_operation_join":' in MAIN


def test_guard_and_ems_milestone_courses_are_reachable_from_the_faction_ui():
    for course_id in ("guard_operations", "ems_advanced", "ems_emergency", "ems_surgery"):
        assert f'ApiClient.fetch_v23_training_exam("{course_id}")' in EXPERIENCE
