"""V99 Godot client/UI wiring contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
PANEL = (ROOT / "scripts/ui/faction_finance_panel.gd").read_text(encoding="utf-8")
BUSINESS = (ROOT / "scripts/systems/business_dashboard.gd").read_text(encoding="utf-8")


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


def test_approval_controls_are_hidden_without_decision_permission_and_issue_ack_is_clear():
    assert "var can_decide := bool(payload.get(\"can_decide\", false))" in PANEL
    assert 'if can_decide and str(entry.get("status", "")) == "pending":' in PANEL
    assert 'تم الصرف وإضافة %s إلى حقيبتك' in PANEL
    assert "if can_decide and str(entry.get" not in PANEL[PANEL.index("func _on_api_result"):PANEL.index("func _render_stock")]



def test_finance_summary_period_selector_uses_supported_server_ranges():
    assert "for period_days in [7, 30, 60, 90]:" in PANEL
    assert "set_item_metadata(summary_period_select.item_count - 1, period_days)" in PANEL
    assert "func _selected_summary_period_days() -> int:" in PANEL
    assert "return days if days in [7, 30, 60, 90] else 30" in PANEL


def test_finance_summary_period_changes_request_server_report_without_local_recalculation():
    assert "summary_period_select.item_selected.connect(_on_summary_period_selected)" in PANEL
    assert "ApiClient.fetch_v99_faction_finance_summary(days)" in PANEL
    assert "ApiClient.fetch_v99_faction_finance_summary(_selected_summary_period_days())" in PANEL
    assert "elif child == summary_period_row or child == summary_list:" in PANEL
    assert "_render_finance_summary(payload)" in PANEL


def test_finance_dashboard_displays_server_reported_payroll_expense():
    assert "var payroll_label: Label" in PANEL
    assert "رواتب آخر 30 يوماً" in PANEL
    assert "var payroll_count_label: Label" in PANEL
    assert 'payload.get("payroll_expense_30d", 0)' in PANEL
    assert 'payload.get("payroll_payments_30d", 0)' in PANEL


def test_v99_business_contract_api_methods_cover_offer_decide_deliver_and_confirm():
    for operation in (
        "fetch_v99_business_contracts", "offer_v99_business_contract",
        "decide_v99_business_contract", "mark_v99_business_contract_delivered",
        "confirm_v99_business_contract_delivery",
    ):
        assert operation in API
    assert "/v99/business-contracts" in API
    assert "/v99/factions/business-contracts" in API


def test_finance_panel_renders_contract_workflow_with_rank_gated_actions():
    assert 'func(): _show_section("contracts")' in PANEL
    assert "ApiClient.fetch_v99_business_contracts()" in PANEL
    assert "func _render_business_contracts(entries: Array, can_decide: bool)" in PANEL
    assert 'state == "pending"' in PANEL
    assert 'state == "delivered"' in PANEL
    assert "ApiClient.decide_v99_business_contract" in PANEL
    assert "ApiClient.confirm_v99_business_contract_delivery" in PANEL


def test_business_dashboard_supports_faction_contract_offers_and_delivery_tracking():
    assert "ApiClient.fetch_v99_my_business_contracts()" in BUSINESS
    assert "ApiClient.offer_v99_business_contract(" in BUSINESS
    assert "ApiClient.mark_v99_business_contract_delivered(" in BUSINESS
    assert "func _render_owned_contracts(entries: Array)" in BUSINESS
    assert "func _submit_contract_offer(" in BUSINESS
    assert "republican_guard" in BUSINESS and "ems" in BUSINESS


def test_v100_faction_fleet_telemetry_api_and_dashboard_are_connected():
    assert '"/v100/fleet/telemetry"' in API
    assert '"/v100/fleet/state"' in API
    assert '"/v100/fleet/collision"' in API
    assert "v100_faction_fleet_telemetry" in API
    assert "v100_faction_fleet_collision" in API
    assert "ApiClient.v100_faction_fleet_state()" in PANEL
    assert "v100_fleet_state" in PANEL
    assert "fuel_percent" in PANEL and "odometer_m" in PANEL


def test_main_gameplay_controller_sends_live_faction_vehicle_telemetry_and_collision():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "active_v100_faction_lease" in main
    assert '"v27_faction_vehicle_checkout":' in main
    assert "active_v100_faction_lease = not active_faction_lease_token.is_empty()" in main
    assert "ApiClient.v100_faction_fleet_telemetry(" in main
    assert "ApiClient.v100_faction_fleet_collision(" in main
    assert '"v100_fleet_telemetry":' in main
    assert '"v100_fleet_collision":' in main
    assert 'vehicle.set("fuel_percent"' in main
    assert 'vehicle.set("health_percent"' in main
    assert "vehicle.collision_damage.connect(_on_vehicle_collision_damage)" in main
    assert "vehicle_state_elapsed >= 2.0" in main


def test_vehicle_controller_cannot_drive_with_empty_fuel_or_destroyed_health():
    vehicle = (ROOT / "scripts/vehicle.gd").read_text(encoding="utf-8")
    assert "fuel_percent <= 0.01 or health_percent <= 0.01" in vehicle
    assert "fuel_percent > 0.01 and health_percent > 0.01" in vehicle


def test_v57_live_fleet_inspection_and_return_are_server_derived():
    fleet = (ROOT / "backend/app/v57_faction_fleet.py").read_text(encoding="utf-8")
    v27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    assert '"/v57/fleet/inspection-live"' in fleet
    assert '"/v57/fleet/return-live"' in fleet
    assert "live_vehicle_snapshot(db, Base.metadata, lease)" in fleet
    assert 'metadata.tables.get("v100_faction_fleet_telemetry")' in fleet
    assert '"/v57/fleet/return-live"' in api
    assert "v57_inspect_faction_vehicle_live" in api
    assert "live_vehicle_snapshot(db, metadata, lease)" in v27
    assert 'metadata.tables.get("v57_fleet_returns")' in v27
    assert "prior=db.execute(select(returns)" in v27

    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "ApiClient.v57_inspect_faction_vehicle_live(active_faction_lease_token)" in main
    assert 'bool(payload.get("baseline", false))' in main


def test_v102_finance_summary_is_connected_to_the_faction_console():
    assert '"/v99/factions/finance/summary?days=%d"' in API
    assert 'func fetch_v99_faction_finance_summary(days: int = 30)' in API
    assert 'ApiClient.fetch_v99_faction_finance_summary(_selected_summary_period_days())' in PANEL
    assert 'summary_period_select.item_selected.connect(_on_summary_period_selected)' in PANEL
    assert '"v99_finance_summary":' in PANEL
    assert 'payload.get("current_balance") != null' in PANEL
    assert '"التقرير المالي"' in PANEL


def test_faction_leadership_dashboard_uses_server_progression_roster_and_audit():
    assert 'func fetch_v41_faction_progression()' in API
    assert 'func fetch_v41_faction_members(' in API
    assert 'func fetch_v42_faction_audit(' in API
    assert 'ApiClient.fetch_v41_faction_progression()' in PANEL
    assert 'ApiClient.fetch_v41_faction_members("", "all", "rank_desc", 1, 50)' in PANEL
    assert 'ApiClient.fetch_v42_faction_audit(40)' in PANEL
    assert 'func _render_leadership_progression(payload: Dictionary)' in PANEL
    assert 'func _render_leadership_members(payload: Dictionary)' in PANEL
    assert 'func _render_leadership_audit(payload: Dictionary)' in PANEL
    assert 'int(payload.get("rank_number", -1)) >= 11' in PANEL


def test_faction_progression_renders_rank_ladder_and_server_xp_progress():
    assert 'UI_THEME.faction_accent(str(payload.get("faction_id", "")))' in PANEL
    assert 'payload.get("rank_catalog", [])' in PANEL
    assert 'payload.get("rank_distribution", [])' in PANEL
    assert 'ProgressBar.new()' in PANEL
    assert 'اكتملت نقاط الرتبة — بانتظار قرار القيادة' in PANEL
    assert 'رتبتك الحالية' in PANEL and 'الرتبة القادمة' in PANEL
    assert 'entry.get("required_xp", 0)' in PANEL


def test_faction_finance_console_is_phone_responsive_and_wraps_controls():
    assert "size = Vector2i(420, 720)" in PANEL
    assert "min_size = Vector2i(340, 480)" in PANEL
    assert "var metrics := HFlowContainer.new()" in PANEL
    assert "var tabs := HFlowContainer.new()" in PANEL


def test_fleet_expense_client_rejects_invalid_lease_reason_and_idempotency_key():
    start = API.index("func charge_v99_faction_fleet_expense(")
    end = API.index("\nfunc fetch_v99_faction_fleet_history", start)
    source = API[start:end]
    assert "lease_id <= 0" in source
    assert "clean_reason.length() < 8" in source
    assert "clean_reason.length() > 200" in source
    assert "key.length() < 16 or key.length() > 96" in source
    assert '"reason":clean_reason' in source


def test_v79_treasury_client_reuses_request_key_until_server_acknowledges():
    assert 'var _pending_v79_treasury_request_key := ""' in API
    assert 'Crypto.new().generate_random_bytes(16).hex_encode()' in API
    assert '"request_key":_pending_v79_treasury_request_key' in API
    assert '_pending_v79_treasury_amount != amount' in API
    assert '_pending_v79_treasury_reason != clean_reason' in API
    assert 'return ERR_BUSY' in API
    assert 'if success and _pending_operation == "v79_treasury_create":' in API
    assert '_pending_v79_treasury_request_key = ""' in API


def test_v82_fleet_client_reuses_request_ids_until_server_acknowledges():
    assert 'var _pending_gang_fleet_requests: Dictionary = {}' in API
    helper_start = API.index("func _gang_fleet_request_body(")
    helper_end = API.index("\n# V82 gang fleet access grants", helper_start)
    helper = API[helper_start:helper_end]
    assert 'Crypto.new().generate_random_bytes(16).hex_encode()' in helper
    assert 'saved_payload != payload' in helper
    assert 'retry_body["request_id"]' in helper
    assert '_pending_gang_fleet_requests[operation]' in helper
    assert 'if success and _pending_gang_fleet_requests.has(_pending_operation):' in API
    assert '_pending_gang_fleet_requests.erase(_pending_operation)' in API
    for method, operation in (
        ("grant_v82_fleet_access", "v82_fleet_access_grant"),
        ("revoke_v82_fleet_access", "v82_fleet_access_revoke"),
        ("book_v82_fleet_vehicle", "v82_fleet_book"),
        ("confirm_v82_fleet_handover", "v82_fleet_handover"),
        ("release_v82_fleet_booking", "v82_fleet_release"),
    ):
        start = API.index("func " + method + "(")
        end = API.find("\nfunc ", start + 6)
        if end < 0:
            end = len(API)
        section = API[start:end]
        assert f'_gang_fleet_request_body("{operation}"' in section
        assert "return ERR_BUSY" in section


def test_v83_driver_revoke_client_reuses_request_id_until_server_acknowledges():
    assert 'var _pending_gang_fleet_requests: Dictionary = {}' in API
    helper_start = API.index("func _gang_fleet_request_body(")
    helper_end = API.index("\n# V82 gang fleet access grants", helper_start)
    helper = API[helper_start:helper_end]
    assert 'Crypto.new().generate_random_bytes(16).hex_encode()' in helper
    assert 'saved_payload != payload' in helper
    assert 'retry_body["request_id"]' in helper
    assert 'if success and _pending_gang_fleet_requests.has(_pending_operation):' in API
    assert '_pending_gang_fleet_requests.erase(_pending_operation)' in API
    start = API.index("func revoke_v83_shared_driver(")
    end = API.find("\nfunc ", start + 6)
    section = API[start:end]
    assert '_gang_fleet_request_body("v83_driver_revoke"' in section
    assert 'return ERR_BUSY' in section
    assert '"request_id"' in helper or 'request_body["request_id"]' in helper


def test_v81_asset_client_reuses_request_ids_for_inventory_and_fleet_actions():
    assert 'var _pending_gang_fleet_requests: Dictionary = {}' in API
    methods = (
        ("purchase_v73_gang_item", "v81_store_purchase"),
        ("transfer_v81_storage", "v81_storage_transfer"),
        ("issue_v81_storage", "v81_storage_issue"),
        ("return_v81_storage", "v81_storage_return"),
        ("register_v81_fleet_vehicle", "v81_fleet_register"),
        ("set_v81_fleet_status", "v81_fleet_status"),
        ("withdraw_v81_fleet_vehicle", "v81_fleet_withdraw"),
        ("reclaim_v81_storage", "v81_storage_reclaim"),
    )
    for method, operation in methods:
        start = API.index("func " + method + "(")
        end = API.find("\nfunc ", start + 6)
        if end < 0:
            end = len(API)
        section = API[start:end]
        assert f'_gang_fleet_request_body("{operation}"' in section, method
        assert "return ERR_BUSY" in section, method
        assert "request_id" not in section or "_gang_fleet_request_body" in section


def test_v73_gang_vault_deposit_client_reuses_request_key_until_acknowledged():
    assert 'func deposit_v73_gang_vault(amount: int)' in API
    start = API.index("func deposit_v73_gang_vault(")
    end = API.find("\nfunc ", start + 6)
    section = API[start:end]
    assert '_gang_fleet_request_body("v73_gang_vault_deposit"' in section
    assert "return ERR_BUSY" in section
    assert 'var _pending_gang_fleet_requests: Dictionary = {}' in API


def test_vehicle_discrete_actions_reuse_request_ids_until_server_acknowledges():
    assert 'var _pending_gang_fleet_requests: Dictionary = {}' in API
    methods = (
        ("service_vehicle", "vehicle_service"),
        ("spawn_owned_vehicle", "vehicle_spawn"),
        ("report_vehicle_damage", "vehicle_damage"),
        ("store_owned_vehicle", "vehicle_store"),
        ("customize_owned_vehicle", "vehicle_custom"),
        ("upgrade_owned_vehicle", "vehicle_upgrade"),
        ("insure_owned_vehicle", "vehicle_insurance"),
    )
    for method, operation in methods:
        start = API.index("func " + method + "(")
        end = API.find("\\nfunc ", start + 6)
        if end < 0:
            end = len(API)
        section = API[start:end]
        assert f'_gang_fleet_request_body("{operation}"' in section, method
        assert "return ERR_BUSY" in section, method
    assert 'if success and _pending_gang_fleet_requests.has(_pending_operation):' in API
    assert '_pending_gang_fleet_requests.erase(_pending_operation)' in API
