"""V112 faction leadership performance report contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = (ROOT / "backend/app/faction_progression_v41.py").read_text(encoding="utf-8")
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
PANEL = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")


def test_leadership_report_is_restricted_to_faction_leadership():
    assert '@app.get("/v41/factions/leadership-report")' in BACKEND
    assert 'int(actor.rank or 1) - 1 < 11' in BACKEND
    assert 'Account.server_id == account.server_id' in BACKEND
    assert 'FactionMembership.faction_id == actor.faction_id' in BACKEND


def test_report_uses_verified_server_metrics_and_does_not_issue_rewards():
    for metric in ('"service_points"', '"faction_xp"', '"recorded_duty_seconds"',
                   '"reprimands"', '"leadership_actions"'):
        assert metric in BACKEND
    assert "service_point_ledger.c.points" in BACKEND
    assert "FactionPayrollProgress.xp" in BACKEND
    assert "FactionAttendance.duration_seconds" in BACKEND
    assert "FactionAttendance.ended_at.is_(None)" in BACKEND
    assert "now - started_at" in BACKEND
    assert "active_sessions" in BACKEND
    assert '"metrics_note": "مؤشرات نشاط موثقة وليست قرار ترقية آلياً."' in BACKEND
    assert "profile.cash" not in BACKEND
    assert "progress.xp +=" not in BACKEND


def test_leadership_audit_model_is_wired_to_report():
    assert '"FactionActionLog": FactionActionLog' in MAIN
    assert "FactionActionLog.account_id" in BACKEND


def test_leadership_report_is_connected_to_the_rank_gated_ui():
    assert "func fetch_v41_faction_leadership_report" in API
    assert '"/v41/factions/leadership-report?limit="' in API
    assert "ApiClient.fetch_v41_faction_leadership_report(50)" in PANEL
    assert 'leadership_report_button.visible = actor_rank >= 11' in PANEL
    assert 'operation == "v41_faction_leadership_report"' in PANEL
