"""Static integration checks for the Arabic vehicle lifestyle panels."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
RACING = (ROOT / "scripts" / "systems" / "racing_dashboard.gd").read_text(encoding="utf-8")
DEALERSHIP = (ROOT / "scripts" / "systems" / "vehicle_dealership_dashboard.gd").read_text(encoding="utf-8")
GARAGE = (ROOT / "scripts" / "systems" / "personal_garage_dashboard.gd").read_text(encoding="utf-8")


class VehicleLifestyleUiTests(unittest.TestCase):
    def test_all_three_panels_are_preloaded_and_attached(self):
        for name in ("RACING_DASHBOARD", "VEHICLE_DEALERSHIP_DASHBOARD", "PERSONAL_GARAGE_DASHBOARD"):
            self.assertIn(name, MAIN)
        for node_name in ("RacingDashboard", "VehicleDealershipDashboard", "PersonalGarageDashboard"):
            self.assertIn(node_name, MAIN)

    def test_race_api_methods_exist(self):
        for method in (
            "fetch_v52_gold_balance", "fetch_v52_races", "create_v52_race",
            "join_v52_race", "start_v52_race", "submit_v52_race_checkpoint",
            "fetch_v52_race_leaderboard", "settle_v52_race",
        ):
            self.assertIn(f"func {method}(", API)

    def test_dashboard_api_calls_are_defined(self):
        import re
        calls = set()
        for source in (RACING, DEALERSHIP, GARAGE):
            calls.update(re.findall(r"ApiClient\.([A-Za-z_]\w*)", source))
        methods = set(re.findall(r"^func ([A-Za-z_]\w*)", API, re.M))
        self.assertTrue(calls - {"request_finished"} <= methods, sorted(calls - methods))

    def test_racing_refreshes_authoritative_position_frequently(self):
        self.assertIn("racing_dashboard.update_local_position", MAIN)
        self.assertIn("else 20.0", MAIN)
        self.assertIn(":= 3.0 if is_instance_valid(racing_dashboard)", MAIN)
        self.assertIn("is_live_racing()", MAIN)

    def test_race_checkpoints_only_submit_after_server_started_race(self):
        self.assertIn('func race_status_is_running(race: Dictionary)', RACING)
        self.assertIn('if not race_status_is_running(race):', RACING)
        self.assertIn('str(entry.get("status", "")) != "racing"', RACING)
        self.assertNotIn('in ["registered", "racing"]:\n            return', RACING)

    def test_race_checkpoint_requests_are_throttled_client_side(self):
        self.assertIn('var _checkpoint_retry_at := 0.0', RACING)
        self.assertIn('now_seconds < _checkpoint_retry_at', RACING)
        self.assertIn('_checkpoint_retry_at = now_seconds + 2.2', RACING)

    def test_dealership_filters_the_actual_vehicle_catalog_categories(self):
        self.assertIn('func _belongs_to_dealership(item: Dictionary)', DEALERSHIP)
        self.assertIn('"regular"', DEALERSHIP)
        self.assertIn('"luxury"', DEALERSHIP)
        self.assertIn('"motorcycles"', DEALERSHIP)
        self.assertIn('"sports"', DEALERSHIP)
        self.assertIn('"legendary"', DEALERSHIP)
        self.assertIn('"commercial"', DEALERSHIP)
        import re
        category_filter = re.search(
            r'return price > 0 and not \(category in \[(.*?)\]\)',
            DEALERSHIP,
            re.S,
        )
        self.assertIsNotNone(category_filter, "regular showroom must explicitly exclude restricted fleet categories")
        excluded_categories = set(re.findall(r'"([^"]+)"', category_filter.group(1)))
        self.assertTrue(
            {"taxi", "truck", "bus", "delivery", "commercial", "heavy",
             "police", "swat", "ambulance", "army", "republican_guard",
             "mechanic", "fire"} <= excluded_categories
        )
        self.assertIn("Used vehicles are deliberately excluded", DEALERSHIP)
        self.assertIn('item.get("category", "")', DEALERSHIP)
        self.assertNotIn('item.get("dealership_id"', DEALERSHIP)

    def test_exactly_six_showrooms_and_used_market_is_not_a_dealership(self):
        dealership_block = DEALERSHIP.split("var _catalog", 1)[0]
        self.assertEqual(dealership_block.count('{"id":'), 6)
        self.assertIn('"label":"الاقتصادي والعائلي"', dealership_block)
        for dealer_id in ("regular", "luxury", "motorcycles", "sports", "legendary", "elite_royal"):
            self.assertIn(f'"id":"{dealer_id}"', dealership_block)
        self.assertNotIn('"id":"commercial"', dealership_block)
        self.assertIn('"commercial"', DEALERSHIP)
        self.assertIn("sold player-to-player", DEALERSHIP)

    def test_garage_vehicle_selection_uses_explicit_variant_type(self):
        self.assertIn("var item: Variant = _vehicles[index]", GARAGE)

    def test_garage_uses_actual_auction_operation_names(self):
        for operation in ("auction_list", "auction_create", "auction_bid", "auction_buy_now", "auction_cancel"):
            self.assertIn(f'"{operation}"', GARAGE)
        self.assertNotIn('_send_vehicle_action("vehicle_auction_', GARAGE)
        self.assertNotIn('_begin_request("vehicle_auction_', GARAGE)

    def test_unsupported_history_controls_are_not_exposed(self):
        self.assertNotIn("fetch_vehicle_ownership_history", GARAGE)
        self.assertNotIn("fetch_my_auctions", GARAGE)
        self.assertNotIn("fetch_my_auction_bids", GARAGE)



    def test_used_market_transactions_are_serialized_with_vehicle_sales_and_auctions(self):
        for function_name in (
            "create_used_vehicle_listing", "buy_used_vehicle_listing", "cancel_used_vehicle_listing",
            "create_vehicle_sale_offer", "confirm_vehicle_sale_offer", "cancel_vehicle_sale_offer",
            "auction_create", "auction_bid", "auction_buy_now", "cancel_auction",
            "spawn_owned_vehicle", "vehicle_garage",
        ):
            start = BACKEND.index(f"def {function_name}(")
            signature = BACKEND[start:BACKEND.index("\n", start)]
            self.assertIn("serialized_write_db_dep", signature, function_name)
        self.assertIn("active_market_listing=db.scalar(select(UsedVehicleListing)", BACKEND)
        self.assertIn("Account.server_id==account.server_id", BACKEND)
        self.assertIn("Used-car listings are limited to the same server", BACKEND)
        self.assertIn("Buyer must be a different account on the same server", BACKEND)
        self.assertIn("Sale offer participants must belong to the same server", BACKEND)
        self.assertIn('"seller_name":seller.display_name', BACKEND)
        self.assertIn('var seller_name := str(listing.get("seller_name", "لاعب"))', GARAGE)
        self.assertIn('"seller_name":seller.display_name', BACKEND)
        self.assertIn('var seller_name := str(listing.get("seller_name", "لاعب"))', GARAGE)

    def test_public_used_vehicle_market_is_connected_to_garage_ui(self):
        self.assertIn("func create_used_vehicle_listing", API)
        self.assertIn('"/vehicles/market-listings"', API)
        self.assertIn("func fetch_used_vehicle_market", API)
        self.assertIn("func buy_used_vehicle_listing", API)
        self.assertIn("func cancel_used_vehicle_listing", API)
        self.assertIn("func _publish_used_vehicle", GARAGE)
        self.assertIn("func _render_used_vehicle_market", GARAGE)
        self.assertIn("_market_model_filter = LineEdit.new()", GARAGE)
        self.assertIn("_market_min_price_filter = LineEdit.new()", GARAGE)
        self.assertIn("_market_max_price_filter = LineEdit.new()", GARAGE)
        self.assertIn("ApiClient.fetch_used_vehicle_market(model_filter, min_price, max_price, _market_page_size + 1, _market_offset)", GARAGE)
        self.assertIn('"used_market_buy"', GARAGE)

    def test_public_used_market_supports_duration_and_real_pagination(self):
        self.assertIn("_market_duration_select.set_item_metadata(0, 24)", GARAGE)
        self.assertIn("_market_duration_select.set_item_metadata(1, 72)", GARAGE)
        self.assertIn("_market_duration_select.set_item_metadata(2, 168)", GARAGE)
        self.assertIn("create_used_vehicle_listing(_selected_vehicle_id, price, duration_hours)", GARAGE)
        self.assertIn("func _change_market_page(direction: int)", GARAGE)
        self.assertIn("_market_page_size + 1, _market_offset", GARAGE)
        self.assertIn("_market_has_next = rows.size() > _market_page_size", GARAGE)
        self.assertIn("rows.slice(0, mini(rows.size(), _market_page_size))", GARAGE)
        self.assertIn("_market_previous_button.disabled = _market_offset <= 0", GARAGE)
        self.assertIn("_market_next_button.disabled = not _market_has_next", GARAGE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
