"""V110 faction leadership overview presentation contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend/app/faction_progression_v41.py").read_text(encoding="utf-8")


def test_leadership_overview_displays_server_aggregated_roster_metrics():
    assert 'payload.get("faction_totals", {})' in PANEL
    for key in ('"members"', '"online"', '"offline"', '"on_duty"', '"off_duty"', '"reprimands"', '"rank_distribution"'):
        assert key in PANEL
    assert "توزيع الرتب:" in PANEL


def test_backend_aggregates_complete_server_faction_roster_before_search_filter():
    assert "all_roster = []" in BACKEND
    assert "all_roster.append(entry)" in BACKEND
    assert "faction_roster_summary(all_roster, actor.faction_id)" in BACKEND
    assert '"faction_totals": faction_summary' in BACKEND


def test_leadership_summary_does_not_expose_other_server_roster_data():
    assert "Account.server_id == account.server_id" in BACKEND
    assert "FactionMembership.faction_id == actor.faction_id" in BACKEND
