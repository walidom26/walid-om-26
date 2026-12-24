#!/usr/bin/env python3
"""Regression tests for the Godot imported-artifact audit."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("verify_godot_imports", ROOT / "tools/verify_godot_imports.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class GodotImportArtifactAuditTests(unittest.TestCase):
    def test_passes_when_every_sidecar_artifact_exists_and_is_nonempty(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            imported = root / ".godot/imported"
            imported.mkdir(parents=True)
            (root / "assets").mkdir()
            (root / "assets/vehicle.glb").write_bytes(b"glb")
            (root / "assets/vehicle.glb.import").write_text(
                '[remap]\npath="res://.godot/imported/vehicle.glb-abc.scn"\n'
                '[deps]\ndest_files=["res://.godot/imported/vehicle.glb-abc.scn"]\n',
                encoding="utf-8",
            )
            (imported / "vehicle.glb-abc.scn").write_bytes(b"scene")
            report = MODULE.audit_imports(root, imported)
            self.assertEqual(report["failure_count"], 0)
            self.assertEqual(report["verified_artifact_count"], 1)

    def test_fails_when_required_import_artifact_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            imported = root / ".godot/imported"
            imported.mkdir(parents=True)
            (root / "assets").mkdir()
            (root / "assets/body.glb").write_bytes(b"glb")
            (root / "assets/body.glb.import").write_text(
                '[deps]\ndest_files=["res://.godot/imported/body.glb-abc.scn"]\n',
                encoding="utf-8",
            )
            report = MODULE.audit_imports(root, imported)
            self.assertEqual(report["failure_count"], 1)
            self.assertIn("missing or empty", report["failures"][0]["error"])

    def test_rejects_artifact_paths_outside_godot_import_cache(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            imported = root / ".godot/imported"
            imported.mkdir(parents=True)
            (root / "assets").mkdir()
            (root / "assets/unsafe.png").write_bytes(b"png")
            (root / "assets/unsafe.png.import").write_text(
                '[deps]\ndest_files=["res://assets/unsafe.png"]\n',
                encoding="utf-8",
            )
            report = MODULE.audit_imports(root, imported)
            self.assertEqual(report["failure_count"], 1)
            self.assertIn("outside .godot/imported", report["failures"][0]["error"])

    def test_fails_when_import_sidecar_source_asset_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            imported = root / ".godot/imported"
            imported.mkdir(parents=True)
            (root / "assets").mkdir()
            (imported / "orphaned.png-abc.ctex").write_bytes(b"texture")
            (root / "assets/orphaned.png.import").write_text(
                '[deps]\\ndest_files=["res://.godot/imported/orphaned.png-abc.ctex"]\\n',
                encoding="utf-8",
            )
            report = MODULE.audit_imports(root, imported)
            self.assertEqual(report["failure_count"], 1)
            self.assertIn("source asset is missing", report["failures"][0]["error"])

    def test_fails_when_sidecar_has_no_destination_artifact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            imported = root / ".godot/imported"
            imported.mkdir(parents=True)
            (root / "assets").mkdir()
            (root / "assets/broken.wav").write_bytes(b"wav")
            (root / "assets/broken.wav.import").write_text("[deps]\ndest_files=[]\n", encoding="utf-8")
            report = MODULE.audit_imports(root, imported)
            self.assertEqual(report["failure_count"], 1)
            self.assertIn("dest_files is empty", report["failures"][0]["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
