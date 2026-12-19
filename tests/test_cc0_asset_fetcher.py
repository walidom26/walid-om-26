#!/usr/bin/env python3
"""Regression tests for the pinned CC0 GLB acquisition pipeline."""
import hashlib
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.fetch_cc0_city_assets import MANIFEST, validate_glb, validate_source_keyed_glb
from tools.import_cc0_hospital_assets import validate_asset_payload


class CC0AssetFetchTests(unittest.TestCase):
    def test_manifest_has_unique_pinned_realistic_models(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        assets = manifest["assets"]
        self.assertEqual(manifest["model_count"], len(assets))
        self.assertGreaterEqual(len(assets), 24)
        self.assertEqual(len({a["id"] for a in assets}), len(assets))
        self.assertEqual(len({a["sha256"] for a in assets}), len(assets))
        self.assertTrue(all(a["license"] == "CC0-1.0" for a in assets))
        self.assertTrue(all(a["style"] == "realistic" for a in assets))
        self.assertTrue(all(a["url"].endswith(a["source_key"]) for a in assets))
        self.assertTrue(all(isinstance(a["sha256"], str) and len(a["sha256"]) == 64 for a in assets))

    def test_accepts_exact_pinned_glb(self):
        payload = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
        validate_glb(payload, hashlib.sha256(payload).hexdigest(), len(payload))

    def test_source_object_key_is_independent_of_pinned_payload_digest(self):
        payload = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
        digest = hashlib.sha256(payload).hexdigest()
        source_key = "a" * 64
        self.assertNotEqual(source_key, digest)
        self.assertEqual(validate_source_keyed_glb(payload, source_key, digest, len(payload)), digest)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate_source_keyed_glb(payload, source_key, "0" * 64, len(payload))
        with self.assertRaisesRegex(ValueError, "invalid Mint source object key"):
            validate_source_keyed_glb(payload, "not-a-key", digest, len(payload))

    def test_rejects_wrong_digest(self):
        payload = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate_glb(payload, "0" * 64, len(payload))

    def test_rejects_partial_or_non_glb_payload(self):
        payload = b"version https://git-lfs.github.com/spec/v1"
        with self.assertRaisesRegex(ValueError, "not a binary glTF"):
            validate_glb(payload, "0" * 64, len(payload))

    def test_hospital_importer_checks_source_id_and_separate_payload_sha256(self):
        payload = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
        digest = hashlib.sha256(payload).hexdigest()
        record = {"id": "test-bed", "source_asset_id": "b" * 64, "sha256": digest, "bytes": len(payload)}
        self.assertNotEqual(record["source_asset_id"], digest)
        self.assertEqual(validate_asset_payload(record, payload), digest)
        record["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            validate_asset_payload(record, payload)

    def test_rejects_declared_length_mismatch(self):
        payload = b"glTF" + struct.pack("<II", 2, 256) + bytes(116)
        with self.assertRaisesRegex(ValueError, "declared file length"):
            validate_glb(payload, hashlib.sha256(payload).hexdigest(), len(payload))


if __name__ == "__main__":
    unittest.main(verbosity=2)
