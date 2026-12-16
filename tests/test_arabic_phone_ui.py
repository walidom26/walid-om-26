"""Contract checks for the Arabic-first phone shell and its server-backed wallet."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
UI = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
MAP = (ROOT / "scripts/systems/world_map_overlay.gd").read_text(encoding="utf-8")


class ArabicPhoneUiTests(unittest.TestCase):
    def test_phone_uses_a_single_rtl_premium_app_hub(self):
        self.assertEqual(len(re.findall(r"^func _show_phone\(", UI, re.M)), 1)
        self.assertIn('layout_direction = Control.LAYOUT_DIRECTION_RTL', UI)
        self.assertIn('GridContainer.new()', UI)
        for app_key in (
            "bank", "jobs", "factions", "vehicles", "civic", "properties",
            "messages", "contacts", "emergency", "map", "calls", "market",
            "auctions", "reports", "settings", "notifications",
        ):
            self.assertIn(f'"{app_key}"', UI)

    def test_wallet_renders_authoritative_balances_and_ledger(self):
        for method in (
            "fetch_v22_economy_account", "fetch_v22_financial_ledger", "transfer_v22_money",
        ):
            self.assertIsNotNone(re.search(rf"^func {method}\(", API, re.M), method)
        self.assertIn('"v22_economy_account":', UI)
        self.assertIn('"v22_ledger":', UI)
        self.assertIn('_phone_cash_label.text = _format_currency(cash_balance)', UI)
        self.assertIn('_phone_bank_label.text = _format_currency(bank_balance)', UI)
        self.assertIn('_render_phone_ledger(rows)', UI)
        self.assertIn('str(row.get("kind", "")) == "transfer_reference"', UI)
        self.assertIn('"v22_transfer":', UI)

    def test_sensitive_financial_actions_keep_server_validation_and_idempotency(self):
        self.assertIn('ApiClient.transfer_v22_money(', UI)
        self.assertIn('var key := "%d-%d"', UI)
        self.assertIn('ApiClient.fetch_v22_economy_account()', UI)
        self.assertIn('ApiClient.fetch_v22_financial_ledger(10)', UI)

    def test_notifications_action_is_not_a_placeholder(self):
        self.assertIn('ApiClient.fetch_phone_messages(true)', UI)
        self.assertNotIn('إشعارات الحساب تظهر هنا عند استقبالها', UI)

    def test_phone_map_opens_the_live_world_map(self):
        self.assertIn("signal map_requested", UI)
        self.assertIn("map_requested.emit()", UI)
        self.assertIn("player_experience_ui.map_requested.connect(_show_map_from_phone)", MAIN)
        self.assertIn('world_map_overlay.call("set_expanded", true)', MAIN)
        self.assertIn("func set_expanded(value: bool)", MAP)


if __name__ == "__main__":
    unittest.main(verbosity=2)
