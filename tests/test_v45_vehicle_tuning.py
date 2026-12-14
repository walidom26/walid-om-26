#!/usr/bin/env python3
"""V45 static regression checks for server-authoritative vehicle tuning."""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class V45VehicleTuningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
        cls.client = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
        cls.vehicle = (ROOT / "scripts/vehicle.gd").read_text(encoding="utf-8")
        cls.main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
        cls.manifest = json.loads((ROOT / "assets/models/vehicles/vehicle_asset_manifest.json").read_text(encoding="utf-8"))

    def test_35_vehicle_models_are_manifested(self):
        records = self.manifest["vehicles"]
        self.assertEqual(self.manifest["count"], 35)
        self.assertEqual(len(records), 35)
        self.assertEqual(len({r["id"] for r in records}), 35)
        for record in records:
            self.assertTrue((ROOT / record["path"].replace("res://", "")).is_file())

    def test_server_upgrade_is_owner_and_storage_gated(self):
        route = self.backend.split('@app.post("/vehicles/{vehicle_id}/upgrade")', 1)[1].split('@app.post("/vehicles/{vehicle_id}/insurance")', 1)[0]
        self.assertIn("row.owner_account_id!=account.id", route)
        self.assertIn("if not row.stored", route)
        self.assertIn("if level>=5", route)
        self.assertIn("profile.bank<cost", route)
        self.assertIn("profile.bank-=cost", route)

    def test_server_costs_scale_by_level(self):
        route = self.backend.split('@app.post("/vehicles/{vehicle_id}/upgrade")', 1)[1].split('@app.post("/vehicles/{vehicle_id}/insurance")', 1)[0]
        self.assertIn('costs={"engine":2400,"brakes":1600,"suspension":1800,"performance":3000}', route)
        self.assertRegex(route, r'cost=costs\[data\.upgrade\]\s*\*\s*\(level\+1\)')

    def test_client_calls_server_upgrade_endpoint(self):
        self.assertIn('func upgrade_owned_vehicle(vehicle_id: int, upgrade: String)', self.client)
        self.assertIn('"/vehicles/%d/upgrade" % vehicle_id', self.client)
        self.assertIn('"vehicle_upgrade"', self.client)

    def test_collision_damage_uses_velocity_into_surface(self):
        self.assertIn("var pre_collision_velocity := velocity", self.vehicle)
        self.assertIn("_check_collision_damage(pre_collision_velocity)", self.vehicle)
        self.assertIn("for index in range(get_slide_collision_count()):", self.vehicle)
        self.assertIn("var approach_speed := maxf(0.0, -pre_collision_velocity.dot(collision_normal))", self.vehicle)
        self.assertIn("if approach_speed > impact_speed:", self.vehicle)
        self.assertIn("if impact_speed < 8.0:", self.vehicle)
        self.assertNotIn("absf(speed) < 8.0", self.vehicle)
        self.assertIn("speed = move_toward(speed, 0.0, impact_speed * 0.55)", self.vehicle)

    def test_vehicle_physics_consumes_upgrade_levels(self):
        for field in ["engine_level", "brake_level", "suspension_level", "performance_level"]:
            self.assertIn(field, self.vehicle)
        self.assertIn("brake_strength = 20.0 + float(brake_level) * 2.5", self.vehicle)
        self.assertIn("var lateral_grip := 5.5 + float(suspension_level) * 0.42", self.vehicle)

    def test_garage_ui_exposes_four_upgrades_and_level_wording(self):
        for upgrade in ['"engine"', '"brakes"', '"suspension"', '"performance"']:
            self.assertIn(upgrade, self.main)
        self.assertIn("تزداد كل مستوى", self.main)
        self.assertNotIn("تزداد كل رتبة", self.main)


if __name__ == "__main__":
    unittest.main(verbosity=2)
