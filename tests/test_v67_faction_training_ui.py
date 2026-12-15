from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
V23 = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
V27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")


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
        "army_basic", "army_logistics", "guard_security", "guard_convoy",
        "ems_first_aid", "ems_advanced",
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
