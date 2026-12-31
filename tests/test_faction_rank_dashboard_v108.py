"""V108 faction rank ladder presentation contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")


def test_rank_ladder_displays_server_rank_population_and_requirements():
    assert 'payload.get("rank_distribution", [])' in PANEL
    assert 'distribution_row.get("rank_number", -1)' in PANEL
    assert 'distribution_row.get("members", 0)' in PANEL
    assert 'rank_row.get("required_points", null)' in PANEL
    assert 'rank_row.get("required_unique_tasks", 0)' in PANEL
    assert 'rank_row.get("required_xp", 0)' in PANEL


def test_rank_ladder_distinguishes_current_next_and_locked_states():
    assert '"★ الحالية"' in PANEL
    assert '"◆ التالية"' in PANEL
    assert '"🔒 مقفلة"' in PANEL
    assert 'UI_THEME.faction_accent(str(payload.get("faction_id", "")))' in PANEL
    assert 'UI_THEME.MUTED' in PANEL


def test_rank_ladder_does_not_create_local_promotion_actions():
    assert 'الترقية يقررها القائد يدوياً.' in PANEL
    assert 'promotion_eligible' in PANEL
    assert 'rank_distribution' in PANEL


def test_v114_progression_requires_points_xp_tasks_and_professional_qualification():
    backend = (ROOT / "backend/app/faction_progression_v41.py").read_text(encoding="utf-8")
    command = (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
    assert "points_eligible" in backend
    assert "next_rank_required_qualification" in backend
    assert "qualification_completed" in backend
    assert "points_eligible and xp_eligible" in backend
    assert "faction_promotion_points_not_met" in command
    assert "faction_promotion_qualification_not_met" in command
    assert "read_service_points(" in command
    assert "PROMOTION_QUALIFICATIONS" in command


def test_every_rank_qualification_has_a_real_server_course_and_client_entry():
    courses = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    ems_ui = (ROOT / "scripts/systems/ems_hospital.gd").read_text(encoding="utf-8")
    for course_id in [
        "police_basic", "police_traffic", "swat_qualification",
        "army_basic", "army_logistics", "army_operations",
        "guard_security", "guard_convoy", "guard_operations",
        "ems_first_aid", "ems_advanced", "ems_emergency", "ems_surgery",
    ]:
        assert f'"{course_id}"' in courses
    assert '"guard_operations","name":"إدارة عمليات الحرس"' in main
    assert 'func _show_police_training_courses()' in main
    assert '"police_traffic"' in main
    assert '"swat_qualification"' in main
    assert '"army_logistics"' in main
    assert '"army_operations"' in main
    assert '"ems_emergency"' in ems_ui
    assert '"ems_surgery"' in ems_ui
