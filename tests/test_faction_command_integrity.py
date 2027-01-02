from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
V40 = (ROOT / "backend/app/faction_command_v40.py").read_text(encoding="utf-8")
V23 = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
BACKEND_MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")


def test_claimed_faction_tasks_are_actionable_only_for_the_assignee():
    assert 'assigned=bool(r["assigned_account_id"]==account.id)' in V27
    assert '"assigned_to_me":assigned' in V27
    assert 'or_(faction_tasks.c.status!="pending_review",faction_tasks.c.assigned_account_id==account.id,actor["rank"]>=review_rank)' in V27
    assert 'row["assigned_account_id"]!=account.id' in V27


def test_police_specialist_appointments_enforce_rank_bands():
    assert 'rank_names = V23_FACTIONS.get(actor.faction_id, {}).get("ranks", [])' in V40
    assert 'if rank_names and data.rank > len(rank_names):' in V40
    assert '"fto": {5, 6}, "swat": {7, 8}, "ufs": {9}' in V40


def test_v27_training_catalog_matches_v23_authoritative_course_ids():
    course_ids = ("police_basic", "police_traffic", "swat_qualification", "army_basic", "army_logistics", "guard_security", "guard_convoy", "ems_first_aid", "ems_advanced")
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


def test_global_account_auth_releases_sqlite_read_transaction_before_character_create():
    auth = BACKEND_MAIN.split("def current_user_account", 1)[1].split("\ndef ", 1)[0]
    assert "db.expunge(user)" in auth
    assert "db.rollback()" in auth
