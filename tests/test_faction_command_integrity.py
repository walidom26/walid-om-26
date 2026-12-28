from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
V40 = (ROOT / "backend/app/faction_command_v40.py").read_text(encoding="utf-8")
V23 = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")


def test_claimed_faction_tasks_are_actionable_only_for_the_assignee():
    assert '"assigned_to_me":bool(r["assigned_account_id"]==account.id)' in V27
    assert '(r["status"]=="open" or r["assigned_account_id"]==account.id)' in V27
    assert 'row["assigned_account_id"]!=account.id' in V27


def test_police_specialist_appointments_enforce_rank_bands():
    assert 'rank_names = V23_FACTIONS.get(actor.faction_id, {}).get("ranks", [])' in V40
    assert 'if rank_names and data.rank > len(rank_names):' in V40
    assert '"fto": {5, 6}, "swat": {7, 8}, "ufs": {9}' in V40


def test_v27_training_catalog_matches_v23_authoritative_course_ids():
    course_ids = ("police_basic", "police_traffic", "swat_qualification", "army_basic", "army_logistics", "guard_security", "guard_convoy", "guard_operations", "ems_first_aid", "ems_advanced", "ems_emergency", "ems_surgery")
    for course_id in course_ids:
        assert f'"{course_id}":' in V23
        assert f'"id":"{course_id}"' in V27
    assert '"authority":"server_scored_and_persisted"' in V27


def test_leadership_panel_uses_authenticated_server_appointments():
    assert 'func _show_faction_command_panel(roster: Dictionary)' in MAIN
    assert 'ApiClient.appoint_v40_faction_member(account_id' in MAIN
    assert 'ApiClient.fetch_v27_faction_roster()' in MAIN
    assert 'rank_input.max_value = clampi(faction_rank - 1, 0, 13)' in MAIN
    assert 'rank_input.value = clampi(faction_rank - 1, 0, 13)' in MAIN
    assert 'rank 13 may appoint through 12' in MAIN
    assert '"v40_faction_appoint":' in MAIN
    assert "سجل أعضاء الجيش والترقيات والتعيينات" in MAIN
    assert "سجل أعضاء الحرس والتعيينات" in MAIN


def test_leadership_promotion_requires_cumulative_points_and_milestone_course():
    command = (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
    progression = (ROOT / "backend/app/faction_progression_v41.py").read_text(encoding="utf-8")
    assert "earned_points = read_service_points" in command
    assert "if earned_points < required_points:" in command
    assert "required_course = PROMOTION_QUALIFICATIONS.get" in command
    assert 'training_table.c.passed == True' in command
    assert 'raise HTTPException(409, f"الترقية تتطلب اجتياز التأهيل: {required_course}")' in command
    assert '"ems": {2: "ems_first_aid", 4: "ems_advanced", 5: "ems_emergency", 8: "ems_surgery"}' in progression
    assert '"police": {2: "police_basic", 4: "police_traffic", 7: "swat_qualification"}' in progression
    assert '"army": {2: "army_basic", 4: "army_logistics", 7: "army_operations"}' in progression
    assert '"republican_guard": {2: "guard_security", 4: "guard_convoy", 7: "guard_operations"}' in progression


def test_official_task_completion_requires_real_server_action_evidence():
    tasks = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
    assert 'evidence_token = verified_task_evidence(db, account, actor, row)' in tasks
    assert 'evidence={evidence_token}' in tasks
    assert '("ems", "فرز طبي"): ("ems.patient_intake",)' in tasks
    assert '("ems", "مساعدة علاجية"): ("ems.treat",)' in tasks
    assert '("army", "جولة إمداد"): ("army.mission.logistics",)' in tasks
    assert '("republican_guard", "تأمين المسار"): ("guard.mission.convoy",)' in tasks
    assert 'action_log.action_key == "ems.stockroom.collect"' in tasks
    assert 'incident_model.status == "resolved"' in tasks
