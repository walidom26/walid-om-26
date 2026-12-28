from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PANEL = (ROOT / "scripts" / "ui" / "faction_recruitment_panel.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
POLICE = (ROOT / "scripts" / "police_headquarters.gd").read_text(encoding="utf-8")
ARMY = (ROOT / "scripts" / "army_headquarters.gd").read_text(encoding="utf-8")
GUARD = (ROOT / "scripts" / "republican_guard_facilities.gd").read_text(encoding="utf-8")


class PhysicalFactionArmoryTests(unittest.TestCase):
    def test_police_and_army_physical_markers_allow_rank_one_members(self):
        self.assertIn('"armory", "weapon_shop":', POLICE)
        self.assertIn('minimum_rank = 1', POLICE)
        self.assertIn('"armory"', ARMY)
        self.assertIn('minimum_rank = 1', ARMY)

    def test_guard_has_its_own_physical_armory_marker(self):
        self.assertIn('"مستودع عتاد الحرس الجمهوري","armory"', GUARD)
        self.assertIn('"armory":', GUARD)

    def test_world_handlers_route_each_faction_to_its_own_server_check(self):
        self.assertIn('open_world_armory", "police"', MAIN)
        self.assertIn('open_world_armory", "army"', MAIN)
        self.assertIn('open_world_armory", "republican_guard"', MAIN)

    def test_non_members_and_off_duty_members_receive_access_denial(self):
        self.assertIn('_pending_world_armory_faction', PANEL)
        self.assertIn('أنت لست عضواً في هذا الفصيل', PANEL)
        self.assertIn('يجب أن تكون على رأس الخدمة', PANEL)


if __name__ == "__main__":
    unittest.main()
