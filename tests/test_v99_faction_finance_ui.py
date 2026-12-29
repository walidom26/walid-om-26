"""V99 Godot client/UI wiring contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
PANEL = (ROOT / "scripts/ui/faction_finance_panel.gd").read_text(encoding="utf-8")


def test_api_client_exposes_all_v99_routes_and_server_authentication():
    for operation in (
        "v99_finance_overview", "v99_finance_ledger", "v99_procurement_list",
        "v99_procurement_create", "v99_procurement_decide", "v99_stock_issue",
    ):
        assert operation in API
    assert '"/v99/factions/finance/overview"' in API
    assert '"/v99/factions/procurement"' in API
    assert '"/v99/factions/stock/issue"' in API
    assert 'idempotency_key' in API


def test_finance_console_is_opened_from_existing_faction_command_panel():
    assert 'finance_button.text = "الخزينة والمستودعات • الإدارة المالية"' in MAIN
    assert 'finance_button.pressed.connect(_open_faction_finance_panel)' in MAIN
    assert 'load("res://scripts/ui/faction_finance_panel.gd")' in MAIN


def test_finance_console_uses_dark_gold_visual_system_and_real_server_data():
    assert 'Color("#0F141E")' in PANEL
    assert 'Color("#D4AF37")' in PANEL
    assert "ApiClient.fetch_v99_faction_finance()" in PANEL
    assert "ApiClient.fetch_v99_procurement_requests()" in PANEL
    assert "ApiClient.fetch_v99_faction_finance_ledger(20)" in PANEL
    assert "ApiClient.issue_v99_faction_stock" in PANEL
    assert "ApiClient.decide_v99_procurement" in PANEL


def test_procurement_and_stock_actions_reuse_stable_request_keys_until_acknowledged():
    assert "idempotency_key" in API
    assert "procurement_idempotency_key" in PANEL
    assert "stock_issue_keys" in PANEL
    assert "can_decide" in PANEL
    assert "stock_issue_keys.clear()" in PANEL


def test_finance_controls_start_on_stock_and_obey_server_permissions():
    assert '_show_section("stock")' in PANEL
    assert 'procurement_submit_button.disabled = not bool(payload.get("can_request", false))' in PANEL
    assert 'stock_issue_enabled = bool(payload.get("can_issue", false))' in PANEL
    assert 'issue.disabled = not stock_issue_enabled' in PANEL
