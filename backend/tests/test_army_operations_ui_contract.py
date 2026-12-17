from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
ARMY = (ROOT / "scripts/systems/army_faction_system.gd").read_text(encoding="utf-8")
V23 = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
GUARD = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")


def test_army_training_uses_server_scored_courses():
    window = MAIN.split("func _show_army_training_window() -> void:", 1)[1].split("func _show_army_vehicle_window()", 1)[0]
    for course in ("army_basic", "army_logistics", "army_security", "army_field_first_aid", "army_operations"):
        assert f'"{course}"' in window
    assert "ApiClient.fetch_v23_training_exam" in window
    assert "ArmyFactionSystem.complete_training(" not in window


def test_army_daily_tasks_and_operations_are_server_authoritative():
    window = MAIN.split("func _show_army_missions_window() -> void:", 1)[1].split("func _show_army_armory_window()", 1)[0]
    assert "ApiClient.fetch_v27_faction_tasks()" in window
    assert "ApiClient.fetch_v95_army_operations_catalog()" in window
    assert "ApiClient.start_v95_army_operation(" in window
    assert "ApiClient.join_v95_army_operation(" in window
    assert "ApiClient.advance_v95_army_operation(" in window
    assert "ApiClient.report_v95_army_operation(" in window
    assert "ApiClient.review_v95_army_operation(" in window
    assert "report_input.text" in window and "stage_note.text" in window
    assert "يجب تسجيل الدخول أولاً" in window
    assert "ArmyFactionSystem.claim_mission(" not in window
    assert "ArmyFactionSystem.complete_mission(" not in window


def test_army_operation_api_client_covers_full_lifecycle():
    for method in (
        "fetch_v95_army_operations_catalog", "start_v95_army_operation",
        "join_v95_army_operation", "advance_v95_army_operation",
        "report_v95_army_operation", "cancel_v95_army_operation",
        "fetch_v95_army_operations_me", "fetch_v95_army_operations_pending",
        "review_v95_army_operation",
    ):
        assert f"func {method}(" in API


def test_server_checks_duty_training_unit_and_independent_command_review():
    assert 'require_v23_capability(account, db, "army.mission", "army")' in V23
    assert "if require_duty and not member.on_duty:" in V23
    assert "unit_id != operation.unit_id" in V23
    assert "V23ArmyOperationMember.account_id == account.id" in V23
    assert 'if not operation or operation.status != "pending_review"' in V23
    assert "if operation.leader_account_id == account.id:" in V23
    assert "points_per_member = rewards.get(operation.mission_id, 0)" in V23
    assert 'award_task_points(' in V23
    assert '"army_operation:" + operation.mission_id' in V23


def test_guard_custody_geometry_creates_distinct_collidable_front_bars():
    assert 'var bar_name := wing_name + "CustodyFrontBar_%02d" % bar_index' in GUARD
    assert "if bar_index == 3 or bar_index == 12:" in GUARD
    assert "var collision_shape := CollisionShape3D.new()" in GUARD
    assert "body.add_child(collision_shape)" in GUARD
