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
        self.assertIn('Depends(serialized_write_db_dep)', route)
        self.assertIn('_v293_require_live_station_session(account, data.station_id, "tuning")', route)
        self.assertIn("active_auction", route)

    def test_server_costs_scale_by_level(self):
        route = self.backend.split('@app.post("/vehicles/{vehicle_id}/upgrade")', 1)[1].split('@app.post("/vehicles/{vehicle_id}/insurance")', 1)[0]
        self.assertIn('costs={"engine":2400,"brakes":1600,"suspension":1800,"performance":3000}', route)
        self.assertRegex(route, r'cost=costs\[data\.upgrade\]\s*\*\s*\(level\+1\)')

    def test_client_calls_server_upgrade_endpoint(self):
        self.assertIn('func upgrade_owned_vehicle(vehicle_id: int, upgrade: String, station_id: String)', self.client)
        self.assertIn('"/vehicles/%d/upgrade" % vehicle_id', self.client)
        self.assertIn('"vehicle_upgrade"', self.client)
        self.assertIn('{"upgrade":upgrade,"station_id":station_id}', self.client)

    def test_physical_station_services_require_lease_and_live_server_position(self):
        service = self.backend.split('@app.post("/vehicles/{vehicle_id}/service")', 1)[1].split('@app.post("/vehicles/{vehicle_id}/spawn")', 1)[0]
        self.assertIn("data.station_id", service)
        self.assertIn("data.lease_token", service)
        self.assertIn("authorize_vehicle_lease", service)
        self.assertIn('vehicle_actor != "owner"', service)
        self.assertIn("row.last_state_at", service)
        self.assertIn("vehicle_distance > max_vehicle_distance", service)
        self.assertIn('reason=f"{data.action};{data.station_id}"', service)
        self.assertIn("def _v293_require_live_station_session", self.backend)
        self.assertIn("live_world.by_account.get(account.id)", self.backend)
        self.assertIn("entry.get(\"interior_id\")", self.backend)

    def test_station_layout_matches_four_full_service_and_five_fuel_only_locations(self):
        import json
        venues = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))["venues"]
        stations = [row for row in venues if row.get("category") == "fuel_station"]
        self.assertEqual(len(stations), 9)
        self.assertEqual(sum(row["id"].startswith("fuel_station_premium_") for row in stations), 4)
        self.assertEqual(sum(row["id"].startswith("fuel_station_standard_") for row in stations), 5)
        layout = self.backend.split("CITY_VEHICLE_SERVICE_STATIONS =", 1)[1].split("\n\n\ndef _v293_require_live_station_session", 1)[0]
        for station in stations:
            self.assertIn(f'"{station["id"]}"', layout)
        self.assertIn('"repair":', layout)
        self.assertIn('"tuning":', layout)

    def test_city_markers_route_fuel_repair_and_tuning_to_station_context(self):
        self.assertIn('"fuel_station_service"', self.main)
        self.assertIn('"vehicle_repair_station"', self.main)
        self.assertIn('"vehicle_tuning_station"', self.main)
        self.assertIn('category == "fuel_station"', self.main)
        garage = (ROOT / "scripts/systems/personal_garage_dashboard.gd").read_text(encoding="utf-8")
        self.assertIn('func open_station_service(station_id: String, service_kind: String, display_name: String)', garage)
        self.assertIn('ApiClient.service_vehicle(_selected_vehicle_id, "repair", _station_id, lease_token)', garage)
        self.assertIn('ApiClient.service_vehicle(_selected_vehicle_id, "refuel", _station_id, lease_token)', garage)
        self.assertIn('ApiClient.upgrade_owned_vehicle(_selected_vehicle_id, upgrades[index], _station_id)', garage)

    def test_tuning_client_sends_station_id_with_customization(self):
        self.assertIn('func customize_owned_vehicle(vehicle_id: int, options: Dictionary, station_id: String)', self.client)
        self.assertIn('payload["station_id"] = station_id', self.client)
        customize = self.backend.split('@app.patch("/vehicles/{vehicle_id}/customize")', 1)[1].split('@app.post("/vehicles/{vehicle_id}/upgrade")', 1)[0]
        self.assertIn('_v293_require_live_station_session(account, data.station_id, "tuning")', customize)
        self.assertIn('class VehicleCustomizeIn(BaseModel)', self.backend)
        self.assertIn('station_id: str = Field(min_length=8, max_length=48)', self.backend)

    def test_successful_station_service_updates_the_live_vehicle_and_hud_snapshot(self):
        self.assertIn('"vehicle_service":', self.main)
        self.assertIn('vehicle.set("fuel_percent"', self.main)
        self.assertIn('vehicle.set("health_percent"', self.main)
        self.assertIn('VitalsVehicleSystem.set_vehicle_snapshot(str(active_server_vehicle_id), service_snapshot)', self.main)

    def test_vitals_service_actions_are_station_scoped_and_lease_authorized(self):
        api = self.client
        vitals = (ROOT / "scripts/systems/vitals_and_vehicle_system.gd").read_text(encoding="utf-8")
        self.assertIn("func service_owned_vehicle(vehicle_id: int, action: String, station_id: String, lease_token: String)", api)
        self.assertIn('return service_vehicle(vehicle_id, action, station_id, lease_token)', api)
        request_action = vitals.split("func request_vehicle_action(", 1)[1].split("\\nfunc ", 1)[0]
        self.assertIn('"repair", "refuel":', request_action)
        self.assertIn('_pending_vehicle_id = vehicle_id', request_action)
        self.assertIn('vehicle_action_requested.emit(vehicle_id, action, value)', request_action)
        self.assertNotIn('ApiClient.service_owned_vehicle(numeric_id, "repair")', request_action)
        self.assertNotIn('ApiClient.service_owned_vehicle(numeric_id, "refuel")', request_action)
        self.assertIn('func get_nearby_vehicle_service_station_id(service_kind: String)', self.main)
        self.assertIn('active_server_vehicle_id, action, station_id, active_vehicle_lease_token', self.main)
        self.assertIn('VitalsVehicleSystem.reject_pending_vehicle_action(vehicle_id,', self.main)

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
