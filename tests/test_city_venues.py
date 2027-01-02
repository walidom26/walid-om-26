#!/usr/bin/env python3
"""Structural checks for the Medéa-inspired commercial district and dealerships."""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CityVenueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))
        cls.vehicle_catalog = json.loads((ROOT / "data/vehicles_catalog.json").read_text(encoding="utf-8"))
        cls.asset_manifest = json.loads((ROOT / "assets/models/vehicles/vehicle_asset_manifest.json").read_text(encoding="utf-8"))
        cls.main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
        cls.world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
        cls.backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")

    def assert_gltf_asset_or_lfs_pointer(self, asset: Path, minimum_size: int = 100_000):
        self.assertTrue(asset.is_file(), asset)
        content = asset.read_bytes()
        if content.startswith(b"glTF"):
            self.assertGreater(len(content), minimum_size, asset)
            return
        pointer = content.decode("utf-8", errors="strict")
        self.assertIn("version https://git-lfs.github.com/spec/v1", pointer, asset)
        digest = re.search(r"(?m)^oid sha256:([0-9a-f]{64})$", pointer)
        object_size = re.search(r"(?m)^size ([0-9]+)$", pointer)
        self.assertIsNotNone(digest, asset)
        self.assertIsNotNone(object_size, asset)
        self.assertGreater(int(object_size.group(1)), minimum_size, asset)

    def test_venue_ids_and_entrances_are_unique(self):
        venues = self.catalog["venues"]
        ids = [v["id"] for v in venues]
        entries = [tuple(v["entry_position"]) for v in venues]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(entries), len(set(entries)))
        self.assertTrue(all(len(v["entry_position"]) == 3 for v in venues))
        self.assertTrue(all(len(v["building_position"]) == 3 for v in venues))

    def test_building_positions_match_streamed_world_assets(self):
        expected = {
            "city_car_market": "Vector3(-14,0,-14)",
            "standard_dealership": "Vector3(112,0,30)",
            "city_theatre": "Vector3(62,0,14)",
            "vehicle_auction": "Vector3(-120,0,-20)",
            "investment_exchange": "Vector3(62,0,-14)",
            "restaurant_row": "Vector3(150,0,-100)",
            "luxury_dealership": "Vector3(300,0,88)",
            "legendary_dealership": "Vector3(300,0,190)",
            "motorcycle_dealership": "Vector3(-268,0,172)",
            "night_lounge": "Vector3(1900,0,3885)",
            "gang_hq_01": "Vector3(-3200,0,1250)",
            "gang_hq_02": "Vector3(-2320,0,-1070)",
            "gang_hq_03": "Vector3(-1070,0,180)",
            "gang_hq_04": "Vector3(180,0,2680)",
            "gang_hq_05": "Vector3(2680,0,2680)",
            "gang_hq_06": "Vector3(-2320,0,-2320)",
            "sports_dealership": "Vector3(412,0,342)",
            "commercial_dealership": "Vector3(-420,0,360)",
        }
        venues = {v["id"]: v for v in self.catalog["venues"]}
        for venue_id, vector_literal in expected.items():
            self.assertEqual(venues[venue_id]["building_position"][0], int(vector_literal.split("(")[1].split(",")[0]))
            self.assertIn(vector_literal, self.world, venue_id)

    def test_all_six_vehicle_showrooms_are_separate(self):
        venues = {v["id"]: v for v in self.catalog["venues"]}
        expected = {
            "standard_dealership", "luxury_dealership", "motorcycle_dealership",
            "sports_dealership", "legendary_dealership", "commercial_dealership",
        }
        self.assertTrue(expected.issubset(venues))
        self.assertEqual(len({venues[key]["district"] for key in expected}), 5)
        self.assertTrue(all(venues[key]["models"] for key in expected))

    def test_every_showroom_model_is_sellable_by_backend(self):
        tree = ast.parse(self.backend)
        backend_catalog = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "VEHICLE_CATALOG":
                backend_catalog = ast.literal_eval(node.value)
        client_ids = {m["id"] for m in self.vehicle_catalog["models"]}
        manifest_ids = {m["id"] for m in self.asset_manifest["vehicles"]}
        for venue in self.catalog["venues"]:
            if venue["category"] == "vehicle_dealership":
                for model_id in venue["models"]:
                    self.assertIn(model_id, backend_catalog, model_id)
                    self.assertIn(model_id, client_ids, model_id)
                    self.assertIn(model_id, manifest_ids, model_id)
                    self.assertGreater(backend_catalog[model_id]["price"], 0, model_id)
                    self.assertNotEqual(backend_catalog[model_id].get("access"), "job_only", model_id)

    def test_driving_school_is_a_real_city_landmark(self):
        venues = {v["id"]: v for v in self.catalog["venues"]}
        school = venues["driving_school"]
        self.assertEqual(school["category"], "driving_school")
        self.assertEqual(school["role"], "Driving School")
        self.assertEqual(school["building_position"], [320, 0, -1350])
        self.assertEqual(school["entry_position"], [320, 0, -1370])
        school_asset = ROOT / "assets/models" / school["asset"]
        self.assert_gltf_asset_or_lfs_pointer(school_asset, minimum_size=1_000_000)
        self.assertIn("modern_school_building.glb", school_asset.as_posix())
        world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
        self.assertIn("_create_driving_school_campus()", world)
        self.assertIn("modern_school_building.glb", world)
        self.assertIn("DrivingSchoolPracticeApron", world)

    def test_transport_heavy_vehicles_are_not_civilian_inventory(self):
        for model_id in ("city_bus", "cargo_truck"):
            self.assertEqual(next(m for m in self.vehicle_catalog["models"] if m["id"] == model_id)["price"], 0)
            self.assertEqual(next(m for m in self.vehicle_catalog["models"] if m["id"] == model_id)["access"], "job_only")
            self.assertEqual(next(v for v in self.catalog["venues"] if v["id"] == "commercial_dealership")["models"], ["delivery_van"])

    def test_new_premium_models_keep_cc_by_attribution(self):
        records = {r["id"]: r for r in self.asset_manifest["vehicles"]}
        ids = {
            "chopper_motorcycle", "scooter_motorcycle", "moped_motorcycle", "enduro_motorcycle",
            "luxury_limousine", "grand_tourer", "drag_coupe", "track_day_coupe",
            "rear_engine_sports_coupe", "hypercar",
        }
        for model_id in ids:
            record = records[model_id]
            asset = ROOT / record["path"].replace("res://", "")
            license_path = ROOT / record["source_license"].replace("res://", "")
            self.assert_gltf_asset_or_lfs_pointer(asset, minimum_size=100_000)
            self.assertTrue(license_path.is_file(), model_id)
            notice = license_path.read_text(encoding="utf-8")
            self.assertIn("vinish.dev", notice)
            self.assertIn("CC BY 4.0", notice)

    def test_social_and_business_venues_are_catalogued(self):
        venues = {v["id"]: v for v in self.catalog["venues"]}
        for venue_id in ["restaurant_row", "night_lounge", "city_theatre", "investment_exchange",
                         "vehicle_auction", "city_car_market"] + [f"gang_hq_{i:02d}" for i in range(1, 7)]:
            self.assertIn(venue_id, venues)
        self.assertEqual(sum(1 for v in venues.values() if v["category"] == "gang_headquarters"), 6)
        self.assertTrue(all(venues[f"gang_hq_{i:02d}"]["role"].startswith("Gang HQ ") for i in range(1, 7)))
        self.assertEqual(venues["investment_exchange"]["role"], "Trading Center")


    def test_requested_city_retail_and_fuel_distribution(self):
        venues = {v["id"]: v for v in self.catalog["venues"]}
        self.assertEqual(sum(1 for v in venues.values() if v["category"] == "weapon_shop"), 4)
        self.assertEqual(sum(1 for v in venues.values() if v["category"] == "pharmacy_shop"), 4)
        self.assertEqual(sum(1 for v in venues.values() if v["category"] == "clothing_shop"), 4)
        self.assertEqual(sum(1 for v in venues.values() if v["category"] == "fuel_station"), 9)
        for i in range(1, 5):
            self.assertIn(f"weapon_shop_{i:02d}", venues)
            self.assertIn(f"clothing_shop_{i:02d}", venues)
        for i in range(1, 5):
            self.assertIn(f"pharmacy_{i:02d}", venues)
            self.assertIn(f"fuel_station_premium_{i:02d}", venues)
        for i in range(1, 6):
            self.assertIn(f"fuel_station_standard_{i:02d}", venues)
        premium = [v for v in venues.values() if v["id"].startswith("fuel_station_premium_")]
        for station in premium:
            self.assertIn("كراج مستقل لتعديل السيارات", station["features"])
            self.assertIn("كراج مستقل لتصليح السيارات", station["features"])

    def test_bar_is_on_amusement_island_and_gang_hqs_have_individual_parking(self):
        venues = {v["id"]: v for v in self.catalog["venues"]}
        bar = venues["night_lounge"]
        self.assertEqual(bar["district"], "جزيرة الملاهي")
        self.assertEqual(bar["building_position"], [1900, 0, 3885])
        self.assertEqual(bar["entry_position"], [1900, 0, 3870])
        # The approved world uses six headquarters, each with six private rooms.
        for i in range(1, 7):
            hq = venues[f"gang_hq_{i:02d}"]
            self.assertEqual(hq["category"], "gang_headquarters")
            self.assertIn("موقف سيارات خارجي خاص بثلاثة أماكن", hq["features"])
            self.assertNotEqual(hq["building_position"], hq["entry_position"])

    def test_gameplay_uses_catalog_and_authoritative_apis(self):
        for marker in [
            "_load_city_venue_landmarks()", "_build_dealership_interior",
            "_build_auction_interior", "_render_auction_list",
            "ApiClient.buy_vehicle(model_id)", "ApiClient.create_auction",
            "ApiClient.bid_auction", "ApiClient.buy_auction_now",
            "ApiClient.capture_gang_territory", "ApiClient.fetch_v22_businesses()",
            "ApiClient.create_vehicle_sale_offer", "ApiClient.confirm_vehicle_sale_offer",
            "func _create_city_entry_markers()", "func _create_city_parking_markers()",
            "func _create_vehicle_market_markers()", "func _show_faction_vehicle_garage(payload: Dictionary)",
            "wise_city_market_showroom_markers", "wise_city_parking_markers",
            "VehicleMarketLogo_", "func _showroom_model_price(model_id: String) -> int:",
            '"id":"amusement_theatre"',
            "بيع مباشر بين اللاعبين", "func _render_vehicle_sale_offers(payload: Dictionary) -> void:",
            'role.begins_with("Gang HQ ")',
        ]:
            self.assertIn(marker, self.main, marker)
        # The continuous-city builder owns one catalogued venue pass; it must
        # not reintroduce the retired sector-by-sector world construction.
        self.assertIn("_create_commercial_venues()", self.world)
        self.assertIn("func _create_commercial_venues() -> void:", self.world)
        self.assertIn("func _add_commercial_venue", self.world)
        self.assertIn('landmark.add_to_group("wise_city_commercial_venues")', self.world)
        self.assertIn('landmark.set_meta("venue_id", venue_id)', self.world)
        self.assertIn("func _create_vehicle_market_plaza() -> void:", self.world)
        self.assertIn("_create_vehicle_market_plaza()", self.world)
        self.assertIn('"WISEVehicleMarketPlaza"', self.world)
        self.assertNotIn("University Quarter", self.world)
        self.assertIn("GUARD_ISLAND_CENTER", self.world)
        self.assertIn("جسر الحرس الجمهوري الفاخر", self.world)
        self.assertIn("Vector3(2750,0,-4075)", self.world)
        self.assertIn("Vector3(2750,0,-4067)", self.main)
        dashboard = (ROOT / "scripts/systems/vehicle_dealership_dashboard.gd").read_text(encoding="utf-8")
        self.assertIn("func open_dealership(dealer_id: String) -> void:", dashboard)
        self.assertIn('"Commercial Dealership"', self.main)
        self.assertIn('return ["delivery_van"]', self.main)
        self.assertNotIn('return ["delivery_van","city_bus","cargo_truck"]', self.main)
        self.assertNotIn('"city_bus"', self.main.split('func _showroom_models_for_role', 1)[1].split('func _showroom_model_label', 1)[0])
        self.assertNotIn('"cargo_truck"', self.main.split('func _showroom_models_for_role', 1)[1].split('func _showroom_model_label', 1)[0])
        venue_to_dealer = {
            "standard_dealership": "regular",
            "luxury_dealership": "luxury",
            "motorcycle_dealership": "motorcycles",
            "sports_dealership": "sports",
            "legendary_dealership": "legendary",
            "commercial_dealership": "commercial",
        }
        for venue_id, dealer_id in venue_to_dealer.items():
            self.assertIn('"%s": "%s"' % (venue_id, dealer_id), dashboard)
        self.assertIn('str(payload.get("dealership_id", "regular"))', self.main)
        self.assertIn('vehicle.add_to_group("local_player_vehicle")', self.main)
        self.assertIn("player.global_position = vehicle.global_position", self.main)
        interaction_zone = (ROOT / "scripts/systems/interaction_zone.gd").read_text(encoding="utf-8")
        self.assertIn('body.is_in_group("local_player_vehicle")', interaction_zone)
        self.assertNotIn("_create_commercial_venues(sector_id)", self.world)
        for placeholder in ['_make_landmark("CAR MARKET"', '_make_landmark("WISE THEATRE"',
                            '_make_landmark("CAR AUCTION HALL"', '_make_landmark("TRADING CENTER"']:
            self.assertNotIn(placeholder, self.main)
        self.assertIn('existing={row.territory_key for row in rows}', self.backend)
        self.assertIn('missing=[GangTerritory(', self.backend)
        self.assertIn('@app.post("/gangs/territories/{territory_key}/capture")', self.backend)
        self.assertIn("live_world.by_account.get(account.id)", self.backend)
        self.assertIn("math.hypot", self.backend)
        self.assertIn("rank < 3", self.backend)
        for territory_key in ["harbor_yard", "desert_relay", "north_market"]:
            self.assertIn(territory_key, self.backend)
            self.assertIn(territory_key, (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8"))
            self.assertIn(territory_key, self.main)


if __name__ == "__main__":
    unittest.main(verbosity=2)
