"""V111 faction career API and client presentation contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = (ROOT / "backend/app/faction_progression_v41.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
PANEL = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")


def test_career_endpoint_is_self_scoped_and_uses_authoritative_attendance_rows():
    assert '@app.get("/v41/factions/career")' in BACKEND
    assert 'FactionAttendance.account_id == account.id' in BACKEND
    assert 'FactionAttendance.faction_id == membership.faction_id' in BACKEND
    assert '"total_recorded_duty_seconds": max(0, total_seconds)' in BACKEND
    assert '"attendance": attendance' in BACKEND


def test_career_endpoint_uses_server_payroll_table_and_progression_state():
    assert 'payroll_tables = ns.get("FACTION_PAYROLL_TABLE", {})' in BACKEND
    assert '"salary_per_30_minutes": int(salary_values[rank_index])' in BACKEND
    assert '"xp_per_30_minutes": int(xp_values[rank_index])' in BACKEND
    assert '"faction_xp": int(progress.xp) if progress else 0' in BACKEND


def test_client_fetches_and_displays_career_without_calculating_rewards():
    assert 'func fetch_v41_faction_career' in API
    assert '"/v41/factions/career?limit="' in API
    assert 'ApiClient.fetch_v41_faction_career(12)' in PANEL
    assert 'payload.get("salary_per_30_minutes"' in PANEL
    assert 'payload.get("xp_per_30_minutes"' in PANEL
    assert 'payload.get("attendance", [])' in PANEL
    assert 'payload.get("total_recorded_duty_seconds", 0)' in PANEL


def test_main_wires_attendance_model_and_authoritative_payroll_table_into_v41():
    main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    assert '"V23FactionAttendance": V23FactionAttendance' in main
    assert '"FACTION_PAYROLL_TABLE": FACTION_PAYROLL_TABLE' in main
