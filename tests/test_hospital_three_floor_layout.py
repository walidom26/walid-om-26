from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "scripts" / "main.gd"
API_CLIENT = ROOT / "scripts" / "systems" / "api_client.gd"
FACTION_INTERIORS = ROOT / "backend" / "app" / "v290_faction_interiors.py"


class HospitalThreeFloorLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = MAIN.read_text(encoding="utf-8")
        cls.api_source = API_CLIENT.read_text(encoding="utf-8")
        cls.server_source = FACTION_INTERIORS.read_text(encoding="utf-8")
        start = cls.source.index("func _build_hospital_interior")
        end = cls.source.index("\\nfunc _update_hospital_prompt", start)
        cls.hospital = cls.source[start:end]

    def test_three_distinct_floor_ids_are_present(self):
        floors = {int(value) for value in re.findall(r'"floor":(\\d+)', self.hospital)}
        self.assertEqual(floors, {0, 1, 2})

    def test_basement_uses_real_parking_garage_asset(self):
        asset = ROOT / "assets/models/user_pack/new_city_bundle/hospital/parking_garage.glb"
        self.assertTrue(asset.is_file(), "Hospital parking garage GLB is missing")
        self.assertIn('_add_fitted_user_material("hospital/parking_garage"', self.hospital)

    def test_medical_supply_and_ambulance_services_use_server_authority(self):
        for action in ('"medical_store"', '"ambulance_bay"', '"garage_exit"'):
            self.assertIn(action, self.hospital)

        interaction_start = self.source.index("func _interact_hospital")
        interaction_end = self.source.index("\\nfunc _issue_hospital_medical_supply", interaction_start)
        interaction = self.source[interaction_start:interaction_end]
        self.assertIn(
            '"medical_store": _request_faction_room_access("ems", "medical_store", "medical_supply_store", hospital_floor)',
            interaction,
        )
        self.assertIn(
            '"ambulance_bay": _request_faction_room_access("ems", "ambulance_bay", "ambulance_bay", hospital_floor)',
            interaction,
        )
        self.assertIn('"garage_exit": _exit_interior()', interaction)

        authorized_start = self.source.index("func _handle_authorized_ems_room")
        authorized_end = self.source.index("\\nfunc _move_to_hospital_floor", authorized_start)
        authorized = self.source[authorized_start:authorized_end]
        self.assertIn('"medical_store": _issue_hospital_medical_supply()', authorized)
        self.assertIn('"ambulance_bay": ApiClient.fetch_v27_faction_fleet()', authorized)

        supply_start = self.source.index("func _issue_hospital_medical_supply")
        supply_end = self.source.index("\\nfunc _use_hospital_elevator", supply_start)
        supply = self.source[supply_start:supply_end]
        self.assertIn("ApiClient.issue_medical_supply()", supply)
        self.assertIn('GameCore.add_inventory_item("medical_kit", 1)', supply)
        self.assertIn("GameCore.save_local()", supply)
        # Authenticated players must use the backend; the local inventory path
        # is only an offline compatibility flow.
        self.assertLess(
            supply.index("if not ApiClient.access_token.is_empty():"),
            supply.index('GameCore.add_inventory_item("medical_kit", 1)'),
        )

    def test_elevator_uses_server_authorized_floor_transitions(self):
        elevator_start = self.source.index("func _use_hospital_elevator")
        elevator_end = self.source.index("\\nfunc _interior_subtitle", elevator_start)
        elevator = self.source[elevator_start:elevator_end]
        self.assertIn('var room_ids := ["medical_supply_store", "reception", "patient_ward"]', elevator)
        self.assertIn(
            '_request_faction_room_access("ems", "hospital_elevator", room_ids[captured_floor], captured_floor)',
            elevator,
        )
        self.assertIn('"/v290/interiors/floor"', self.api_source)
        self.assertIn("ApiClient.move_v290_interior_floor(faction_id, room_id, floor_index)", self.source)
        self.assertIn('"hospital_elevator": _move_to_hospital_floor', self.source)
        self.assertIn('"room_ids": ["medical_supply_store", "reception", "patient_ward"]', self.server_source)

    def test_hospital_starts_on_clinical_floor_and_uses_server_floor_tag(self):
        self.assertIn("hospital_floor = 1\\n    hospital_points = [", self.hospital)
        self.assertIn('player.global_position = offset + Vector3(0,0.25,9.5)', self.source)
        self.assertIn('active_interior_floor = int(payload.get("interior_floor", 0))', self.source)
        self.assertIn('"spawn_floor": 1', self.server_source)


if __name__ == "__main__":
    unittest.main()
