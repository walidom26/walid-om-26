#!/usr/bin/env python3
"""Regression tests for the Android Godot import-log error gate."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_godot_import_log", ROOT / "tools/check_godot_import_log.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class GodotImportLogGateTests(unittest.TestCase):
    def test_clean_log_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(MODULE.inspect_import_log("Godot import completed.\n", Path(temp)), [])

    def test_real_import_error_is_fatal(self):
        with tempfile.TemporaryDirectory() as temp:
            failures = MODULE.inspect_import_log(
                "ERROR: Error importing 'res://assets/body.glb'.\n", Path(temp)
            )
            self.assertEqual(len(failures), 1)
            self.assertIn("Error importing", failures[0])

    def test_quantization_error_is_fatal(self):
        with tempfile.TemporaryDirectory() as temp:
            failures = MODULE.inspect_import_log(
                "ERROR: KHR_mesh_quantization is unsupported.\n", Path(temp)
            )
            self.assertEqual(len(failures), 1)

    def test_known_legacy_message_requires_both_imported_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            imported = root / ".godot/imported"
            imported.mkdir(parents=True)
            (imported / "impact-glass-heavy-000-c65954b6.ogg-test.oggvorbisstr").write_bytes(b"ogg")
            (imported / "fire_hydrant_aged_diff_1k.jpg-test.astc.ctex").write_bytes(b"texture")
            self.assertEqual(
                MODULE.inspect_import_log(MODULE.KNOWN_LEGACY + "\n", root), []
            )

    def test_known_legacy_message_fails_when_artifact_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            imported = root / ".godot/imported"
            imported.mkdir(parents=True)
            (imported / "impact-glass-heavy-000-c65954b6.ogg-test.oggvorbisstr").write_bytes(b"ogg")
            failures = MODULE.inspect_import_log(MODULE.KNOWN_LEGACY + "\n", root)
            self.assertEqual(len(failures), 1)
            self.assertIn("fire_hydrant_aged_diff_1k", failures[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
