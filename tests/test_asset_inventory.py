#!/usr/bin/env python3
"""Regression tests for the deduplicated asset inventory tool."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "audit_assets.py"


class AssetInventoryTests(unittest.TestCase):
    def test_counts_real_assets_and_excludes_godot_sidecars(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            (root / "assets" / "car.glb").write_bytes(b"glTF-real-car")
            (root / "assets" / "car.glb.import").write_text("sidecar", encoding="utf-8")
            (root / "assets" / "car.glb.uid").write_text("uid", encoding="utf-8")
            (root / ".godot" / "imported").mkdir(parents=True)
            (root / ".godot" / "imported" / "cached.png").write_bytes(b"cache")
            out = root / "audit"
            subprocess.run(
                [sys.executable, str(SCRIPT), "--root", str(root), "--out", str(out)],
                check=True,
                capture_output=True,
                text=True,
            )
            report = json.loads((out / "asset_inventory.json").read_text(encoding="utf-8"))
            self.assertEqual(report["asset_file_count"], 1)
            self.assertEqual(report["counts_by_type"]["mesh"], 1)
            self.assertEqual(report["godot_sidecars_excluded"], 2)
            self.assertEqual(report["duplicate_group_count"], 0)

    def test_identifies_byte_identical_assets_without_deleting_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            assets.mkdir()
            payload = b"same exact texture payload"
            first = assets / "street_albedo.png"
            second = assets / "building_albedo.png"
            first.write_bytes(payload)
            second.write_bytes(payload)
            out = root / "audit"
            subprocess.run(
                [sys.executable, str(SCRIPT), "--root", str(root), "--out", str(out)],
                check=True,
                capture_output=True,
                text=True,
            )
            report = json.loads((out / "asset_inventory.json").read_text(encoding="utf-8"))
            self.assertEqual(report["asset_file_count"], 2)
            self.assertEqual(report["duplicate_group_count"], 1)
            self.assertCountEqual(
                report["duplicate_content_groups"][0]["paths"],
                ["assets/street_albedo.png", "assets/building_albedo.png"],
            )
            self.assertTrue(first.exists())
            self.assertTrue(second.exists())

    def test_marks_lfs_pointer_instead_of_hashing_pointer_as_asset_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            assets.mkdir()
            (assets / "large_vehicle.glb").write_text(
                "version https://git-lfs.github.com/spec/v1\n"
                "oid sha256:" + "a" * 64 + "\nsize 1048576\n",
                encoding="utf-8",
            )
            out = root / "audit"
            subprocess.run(
                [sys.executable, str(SCRIPT), "--root", str(root), "--out", str(out)],
                check=True,
                capture_output=True,
                text=True,
            )
            report = json.loads((out / "asset_inventory.json").read_text(encoding="utf-8"))
            self.assertTrue(report["assets"][0]["git_lfs_pointer"])
            self.assertIsNone(report["assets"][0]["sha256"])


if __name__ == "__main__":
    unittest.main()
