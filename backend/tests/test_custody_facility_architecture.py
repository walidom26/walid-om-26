"""Static contracts for the WISE CITY RP expanded detention compounds."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
POLICE = (ROOT / "scripts" / "police_headquarters.gd").read_text(encoding="utf-8")
GUARD = (ROOT / "scripts" / "republican_guard_facilities.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
WORLD = (ROOT / "scripts" / "world_expansion.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
WANTED = (ROOT / "scripts" / "systems" / "wanted_and_reputation_system.gd").read_text(encoding="utf-8")
V23 = (ROOT / "backend" / "app" / "factions_v23.py").read_text(encoding="utf-8")
ARCH = (ROOT / "scripts" / "systems" / "custody_facility_architecture.gd").read_text(encoding="utf-8")


class CustodyFacilityArchitectureTests(unittest.TestCase):
    def test_police_complex_has_twenty_collision_backed_cells(self):
        self.assertIn('CUSTODY_ARCHITECTURE.build_police(root, offset)', POLICE)
        self.assertIn('_cell_levels(root, offset, center, "PolicePrison", 2, 10, BLUE)', ARCH)
        self.assertIn('POLICE_CUSTODY_POSITION = {"x": 42.0, "y": -149.75, "z": -45.0', BACKEND)
        self.assertIn('def custody_position_for_account(account_id: int)', BACKEND)
        self.assertIn('"police_civilian": (42.0, -150.0, -45.0, 2)', BACKEND)

    def test_guard_has_two_separate_forty_cell_compounds(self):
        self.assertIn('CUSTODY_ARCHITECTURE.build_guard(self, GUARD_ISLAND_CENTER + Vector3(0.0, 0.0, 110.0))', WORLD)
        self.assertIn('"GuardIslandPrisonAccessRoad"', WORLD)
        self.assertIn('"GuardCivilianPrisonDriveway"', WORLD)
        self.assertIn('"GuardGovernmentPrisonDriveway"', WORLD)
        self.assertIn('_cell_levels(root, offset, civilian, "GuardCivilianPrison", 4, 10, GOLD)', ARCH)
        self.assertIn('_cell_levels(root, offset, government, "GuardGovernmentPrison", 4, 10, Color(0.54, 0.28, 0.22))', ARCH)
        self.assertIn('GUARD_CIVILIAN_CUSTODY_POSITION = {"x": 2718.0, "y": 0.25, "z": -3938.0', BACKEND)
        self.assertIn('GUARD_GOVERNMENT_CUSTODY_POSITION = {"x": 2782.0, "y": 0.25, "z": -3938.0', BACKEND)
        self.assertIn('"guard_civilian": (2718.0, 0.0, -3938.0, 4)', BACKEND)
        self.assertIn('"guard_government": (2782.0, 0.0, -3938.0, 4)', BACKEND)
        self.assertIn('"cell_number":cell_slot + 1', BACKEND)
        self.assertIn('"guard_detention_complex"', ARCH)
        self.assertIn('_create_guard_prison_island_markers()', MAIN)
        self.assertIn('if action_key == &"guard_civilian_prison":', MAIN)
        self.assertIn('if action_key == &"guard_government_prison":', MAIN)
        self.assertIn('"floor_number":cell_slot // 10 + 1', BACKEND)
        self.assertIn('cell = _custody_position_for_facility_slot(facility, cell_slot)', BACKEND)

    def test_guard_custody_spawns_on_its_dedicated_island(self):
        self.assertIn('GUARD_ISLAND_CENTER := Vector3(2750.0, 0.0, -4000.0)', WORLD)
        self.assertIn('CUSTODY_ARCHITECTURE.build_guard(self, GUARD_ISLAND_CENTER + Vector3(0.0, 0.0, 110.0))', WORLD)
        self.assertIn('Vector3(2718.0, 0.08, -3909.0)', MAIN)
        self.assertIn('Vector3(2782.0, 0.08, -3909.0)', MAIN)
        self.assertIn('"y": 0.25, "z": -3938.0', BACKEND)
        self.assertNotIn('"y": -149.75, "z": -9.8', BACKEND)

    def test_prisoners_receive_distinct_persistent_cell_slots(self):
        self.assertIn("used_cells = set()", BACKEND)
        self.assertIn("free_slot = next((slot for slot in range(capacity) if slot not in used_cells), None)", BACKEND)
        self.assertIn('reason=f"facility={facility};cell={cell_slot}; {data.reason}"', BACKEND)
        self.assertIn("def _custody_position_for_facility_slot(facility: str, cell_slot: int)", BACKEND)
        self.assertIn("def _custody_position_from_row(row)", BACKEND)
        self.assertIn("session[\"custody_position\"] = position", BACKEND)

    def test_compounds_have_perimeter_security_yards_and_intake(self):
        for required in [
            "_compound_perimeter(", "_gatehouse(", "_exercise_yard(",
            "_intake_and_services(", "_security_control(", "_WatchTowerCabin",
            "_SearchBay_", "_MedicalBed_", "_VisitPartition_",
        ]:
            self.assertIn(required, ARCH)

    def test_prison_intake_points_open_server_authoritative_rosters(self):
        self.assertIn('"custody_roster"', POLICE)
        self.assertIn('ApiClient.fetch_v23_police_custody_roster()', MAIN)
        self.assertIn('"إدارة سجن المواطنين في الجزيرة"', GUARD)
        self.assertIn('"إدارة السجن الحكومي في الجزيرة"', GUARD)
        self.assertIn('permission_key = "guard_custody"; minimum_rank = 5', GUARD)

    def test_rosters_release_and_booking_use_one_server_authoritative_service(self):
        self.assertIn('@app.get("/police/custody")', BACKEND)
        self.assertIn('@app.post("/police/custody/{target_account_id}/release")', BACKEND)
        self.assertIn('member.faction_id == "police" and facility != "police_civilian"', BACKEND)
        self.assertIn('member.faction_id == "republican_guard" and not facility.startswith("guard_")', BACKEND)
        self.assertIn("Legacy custody booking is disabled", V23)
        self.assertIn("Legacy self-surrender is disabled", V23)
        self.assertIn('"/police/custody/status"', API)
        self.assertIn('"/police/custody"', API)
        self.assertIn('"/police/custody/%d/release" % target_account_id', API)
        self.assertIn('ApiClient.transfer_player_to_custody(account_id, "civilian", reason_text, duration)', MAIN)
        self.assertIn('duration_input.add_item("5 دقائق", 5)', MAIN)
        self.assertIn('duration_input.add_item("10 دقائق", 10)', MAIN)
        self.assertIn('duration_input.add_item("20 دقيقة", 20)', MAIN)
        self.assertIn('duration.add_item("10 دقائق", 10)', MAIN)
        self.assertIn('duration.add_item("20 دقيقة", 20)', MAIN)
        self.assertIn('duration.add_item("40 دقيقة", 40)', MAIN)
        self.assertIn('GUARD_CUSTODY_MINUTES := [10, 20, 40]', WANTED)
        self.assertIn('func fetch_guard_custody_roster() -> Error:', API)
        self.assertIn('"guard_custody_roster": _show_guard_custody_roster(payload)', MAIN)
        self.assertIn('ApiClient.fetch_guard_custody_roster()', MAIN)
        self.assertIn('ApiClient.release_v23_police_custody(release_id)', MAIN)
        self.assertIn('if str(payload.get("facility", "")).begins_with("guard_"):', MAIN)

    def test_all_cell_walls_and_bars_have_collision(self):
        self.assertIn('_cell_box(cell_body, "Rear"', ARCH)
        self.assertIn('_cell_box(cell_body, "Bar_%d" % bar_index', ARCH)
        self.assertIn("One static body per cell", ARCH)
        self.assertIn('STEEL, true, 0.78', ARCH)
        self.assertIn('collision_shape.shape = shape', ARCH)


if __name__ == "__main__":
    unittest.main()
