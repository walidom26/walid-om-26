"""V91 bank UI and server-authoritative pocket movement contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
UI = (ROOT / "scripts" / "systems" / "banking_dashboard.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_bank_dashboard_is_mounted_and_legacy_local_money_actions_are_disabled():
    assert 'const BANKING_DASHBOARD = preload("res://scripts/systems/banking_dashboard.gd")' in MAIN
    assert 'banking_dashboard.configure(self)' in MAIN
    assert '"bank":\n            if is_instance_valid(banking_dashboard):\n                banking_dashboard.open_dashboard()' in MAIN
    assert 'GameCore.deposit(500)' not in MAIN
    assert 'GameCore.withdraw(500)' not in MAIN


def test_api_bridge_exposes_deposit_withdraw_and_existing_audited_transfer():
    for method in ["deposit_v22_cash_to_bank", "withdraw_v22_bank_to_cash", "transfer_v22_money", "fetch_v22_financial_ledger", "fetch_v22_economy_account"]:
        assert f"func {method}(" in API
    assert '"/v22/economy/deposit"' in API
    assert '"/v22/economy/withdraw"' in API
    assert '"/v22/economy/transfer"' in API


def test_backend_moves_money_atomically_with_server_side_idempotency():
    assert 'class V22PocketMoveIn(V22Input):' in BACKEND
    assert 'Depends(serialized_write_db_dep)' in BACKEND
    assert 'reference = "V91-" + kind.upper() + "-" + data.idempotency_key' in BACKEND
    assert '_v22_money(db, profile, source, -data.amount, kind' in BACKEND
    assert '_v22_money(db, profile, destination, data.amount, kind' in BACKEND
    assert 'raise HTTPException(409, "Idempotency key already used for a different pocket move")' in BACKEND
    assert 'if amount <= 0 or amount > 50000' in UI
    assert 'ApiClient.fetch_v22_financial_ledger(30)' in UI


def test_ui_waits_for_server_confirmation_before_showing_success():
    assert 'elif operation == "v22_deposit" or operation == "v22_withdraw":' in UI
    assert 'elif operation == "v22_transfer":' in UI
    assert '_status.text = "تمت العملية في الخادم."' in UI
    assert '_status.text = "تم التحويل بنجاح."' in UI
    assert 'ApiClient.transfer_v22_money(recipient, amount, _transfer_key, "bank", "bank", memo)' in UI
