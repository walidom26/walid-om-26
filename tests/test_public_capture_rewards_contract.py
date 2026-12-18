from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SERVICE = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
WORLD = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")


class PublicCaptureRewardContractTests(unittest.TestCase):
    def test_public_capture_binding_rejects_gang_territory_areas(self):
        binding = SERVICE.split("func bind_zone_area", 1)[1].split("\n\nfunc ", 1)[0]
        self.assertIn('area.is_in_group("gang_territory")', binding)
        self.assertIn('area.is_in_group("capture_territory")', binding)
        self.assertIn('area.is_in_group("onestate_capture_points")', binding)

    def test_public_capture_points_are_fixed_and_separate(self):
        builder = WORLD.split("func _create_onestate_capture_points", 1)[1].split(
            "func _create_capture_zone_boundary", 1
        )[0]
        self.assertIn('area.add_to_group("public_capture_points")', builder)
        self.assertIn('"territory_system", "independent_from_gang_territories"', builder)
        self.assertIn('"fixed_world_location", true', builder)
        self.assertIn('"open_to_all_eligible_factions", true', builder)

    def test_government_rewards_are_limited_to_participant_accounts(self):
        self.assertIn('"account_by_peer": {}', SERVICE)
        self.assertIn('capture_reward_distribution_requested.emit(zone_id, team_key, owner_kind, participant_ids', SERVICE)
        self.assertIn('if owner_kind == "government":', SERVICE)
        self.assertIn('participant_ids.append(int(account_id))', SERVICE)

    def test_gang_rewards_are_delegated_to_authoritative_membership_lookup(self):
        self.assertIn('if owner_kind == "gang":', SERVICE)
        self.assertIn('capture_reward_distribution_requested.emit(zone_id, team_key, owner_kind, [], capture_event_id, reward)', SERVICE)
        self.assertIn('owner_team.begins_with("gang:")', SERVICE)

    def test_public_owner_label_hides_government_faction_name(self):
        presentation = SERVICE.split("func get_owner_presentation", 1)[1].split(
            "\n\nfunc ", 1
        )[0]
        self.assertIn('"public_label": "تحت سيطرة الدولة"', presentation)
        self.assertIn('"public_label": gang_name', presentation)

    def test_capture_event_has_stable_retry_key(self):
        self.assertIn('"capture_sequence": 0', SERVICE)
        self.assertIn('state["last_capture_event_id"] = capture_event_id', SERVICE)
        self.assertIn('var capture_nonce := Crypto.new().generate_random_bytes(16).hex_encode()', SERVICE)
        self.assertIn('state["last_capture_event_id"] = capture_event_id', SERVICE)


if __name__ == "__main__":
    unittest.main()
