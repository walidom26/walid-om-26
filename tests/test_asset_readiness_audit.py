#!/usr/bin/env python3
"""Unit tests for the asset payload/LFS audit."""
import struct
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.asset_readiness_audit import build_report, is_lfs_pointer, validate_payload


class AssetReadinessAuditTests(unittest.TestCase):
    def test_detects_git_lfs_pointer(self):
        pointer = b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 1000\n"
        self.assertTrue(is_lfs_pointer(pointer))
        self.assertIn("Git LFS pointer", validate_payload(Path("model.glb"), pointer))

    def test_accepts_well_formed_glb_container(self):
        payload = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
        self.assertIsNone(validate_payload(Path("model.glb"), payload))

    def test_rejects_invalid_glb_header(self):
        self.assertIn("invalid GLB", validate_payload(Path("model.glb"), bytes(128)))

    def test_generated_primitive_batches_are_separated_from_production_props(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for category in ["urban", "interiors", "buildings", "vehicles"]:
                prototype_dir = root / "assets/models/generated" / category
                prototype_dir.mkdir(parents=True)
                (prototype_dir / f"{category}_prototype.glb").write_bytes(
                    b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
                )
            report = build_report(root)
            self.assertEqual(report["categories"]["prototype_assets"]["file_count"], 4)
            self.assertEqual(report["categories"]["props"]["file_count"], 0)
            self.assertEqual(report["categories"]["buildings"]["file_count"], 0)
            self.assertEqual(report["categories"]["vehicles"]["file_count"], 0)
            self.assertEqual(report["categories"]["interior_furniture"]["file_count"], 0)

    def test_report_exposes_missing_clothing_and_animation_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vehicle_dir = root / "assets/models/vehicles"
            vehicle_dir.mkdir(parents=True)
            (vehicle_dir / "test.glb").write_bytes(
                b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
            )
            report = build_report(root)
            self.assertEqual(report["asset_file_count"], 1)
            self.assertEqual(report["invalid_or_unhydrated_count"], 0)
            self.assertIn("clothing", report["missing_categories"])
            self.assertIn("animations", report["missing_categories"])
            self.assertFalse(report["production_ready"])


    def test_submitted_faction_and_mechanic_paths_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            faction_root = (
                "assets/models/submitted_materials/source_archive/"
                "شخصيات و الزي الرسمي  الفصائل"
            )
            mechanic_dir = root / faction_root / "مكانيكي" / "ذكر"
            guard_dir = root / faction_root / "الحرس الجمهوري" / "0.1" / "ذكر"
            mechanic_dir.mkdir(parents=True)
            guard_dir.mkdir(parents=True)
            valid_glb = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
            (mechanic_dir / "character.fbx").write_bytes(valid_glb)
            (guard_dir / "guard.glb").write_bytes(valid_glb)

            report = build_report(root)
            self.assertEqual(report["categories"]["job_npc_models"]["file_count"], 1)
            self.assertEqual(report["categories"]["faction_uniform_models"]["file_count"], 1)


if __name__ == "__main__":
    unittest.main()
