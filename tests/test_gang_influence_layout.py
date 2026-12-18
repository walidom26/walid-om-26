from pathlib import Path
import ast
import math
import unittest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
WORLD = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")


def assigned_dict(source: str, name: str):
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found")


class GangInfluenceLayoutTests(unittest.TestCase):
    def test_eight_dedicated_gang_nodes_are_defined(self):
        points = assigned_dict(BACKEND, "GANG_TERRITORY_CAPTURE_POINTS")
        self.assertEqual(len(points), 8)
        self.assertEqual(set(points), {
            "market_district", "industrial_zone", "old_town", "harbor",
            "harbor_warehouse", "hillside_outpost", "north_residential", "south_plaza",
        })
        self.assertTrue(all(radius == 120.0 for _, _, radius in points.values()))

    def test_gang_nodes_do_not_overlap_public_capture_circles(self):
        points = assigned_dict(BACKEND, "GANG_TERRITORY_CAPTURE_POINTS")
        public = [(-3500.0, -2700.0, 45.0), (0.0, 0.0, 37.5), (-4200.0, 0.0, 50.0)]
        for key, (x, z, radius) in points.items():
            for px, pz, public_radius in public:
                self.assertGreater(math.hypot(x - px, z - pz), radius + public_radius, key)

    def test_legacy_public_capture_keys_are_migrated_to_gang_nodes(self):
        for legacy, replacement in {
            "harbor_yard": "harbor_warehouse",
            "desert_relay": "hillside_outpost",
            "north_market": "north_residential",
        }.items():
            self.assertIn(legacy, BACKEND)
            self.assertIn(replacement, BACKEND)

    def test_world_builds_visually_separate_gang_influence_markers(self):
        self.assertIn("_create_gang_influence_points()", WORLD)
        self.assertIn('marker.add_to_group("gang_influence_points")', WORLD)
        self.assertIn('marker.add_to_group("gang_territory")', WORLD)
        self.assertIn('"public_capture_point", false', WORLD)
        self.assertIn('"territory_system", "gang_influence_only"', WORLD)

    def test_api_only_accepts_dedicated_gang_nodes(self):
        for key in ["market_district", "industrial_zone", "old_town", "harbor",
                    "harbor_warehouse", "hillside_outpost", "north_residential", "south_plaza"]:
            self.assertIn(key, API)
        self.assertNotIn('["harbor_yard","desert_relay","north_market"]', API)


if __name__ == "__main__":
    unittest.main(verbosity=2)
