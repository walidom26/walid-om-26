from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "scripts" / "main.gd"


class HospitalThreeFloorLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MAIN.read_text(encoding="utf-8")
        start = cls.source.index("func _build_hospital_interior")
        end = cls.source.index("\nfunc _update_hospital_prompt", start)
        cls.hospital = cls.source[start:end]

    def test_three_distinct_floor_ids_are_present(self):
        floors = {int(value) for value in re.findall(r'"floor":(\d+)', self.hospital)}
        self.assertEqual(floors, {0, 1, 2})

    def test_basement_uses_real_parking_garage_asset(self):
        asset = ROOT / "assets/models/user_pack/new_city_bundle/hospital/parking_garage.glb"
        self.assertTrue(asset.is_file(), "Hospital parking garage GLB is missing")
        self.assertIn('_add_fitted_user_material("hospital/parking_garage"', self.hospital)

    def test_medical_supply_store_and_ambulance_bay_are_interactable(self):
        for action in ('"medical_store"', '"ambulance_bay"', '"garage_exit"'):
            self.assertIn(action, self.hospital)
        interaction_start = self.source.index("func _interact_hospital")
        interaction_end = self.source.index("\nfunc _issue_hospital_medical_supply", interaction_start)
        interaction = self.source[interaction_start:interaction_end]
        self.assertIn('"medical_store": _issue_hospital_medical_supply()', interaction)
        self.assertIn('"ambulance_bay": _set_status(', interaction)
        self.assertIn('"garage_exit": _exit_interior()', interaction)
        supply_start = self.source.index("func _issue_hospital_medical_supply")
        supply_end = self.source.index("\nfunc _use_hospital_elevator", supply_start)
        supply = self.source[supply_start:supply_end]
        self.assertIn("ApiClient.issue_medical_supply()", supply)
        self.assertIn('GameCore.add_inventory_item("medical_kit", 1)', supply)
        self.assertIn("GameCore.save_local()", supply)

    def test_elevator_cycles_all_three_levels_inside_generated_interior(self):
        self.assertIn("hospital_floor = (hospital_floor + 1) % 3", self.source)
        self.assertIn("hospital_interior_offset = offset", self.source)
        self.assertIn("player.global_position = hospital_interior_offset + Vector3(0,floor_y,8.0)", self.source)
        self.assertIn('var floor_y := -4.7 if hospital_floor == 0 else (0.3 if hospital_floor == 1 else 4.9)', self.source)

    def test_hospital_starts_on_clinical_floor(self):
        self.assertIn("hospital_floor = 1\n    hospital_points = [", self.hospital)
        self.assertIn('player.global_position = offset + Vector3(0,0.25,9.5)', self.source)


if __name__ == "__main__":
    unittest.main()
