#!/usr/bin/env python3
"""Unit tests for the pinned Spectral GT RS importer."""
import json
import struct
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.fetch_spectral_gt_rs import (
    git_blob_sha1, parse_glb, REQUIRED_ANIMATIONS,
    SOURCE_COMMIT, SOURCE_BLOB_SHA1, SOURCE_SIZE, SOURCE_URL,
    upsert_vehicle_record,
)


def make_glb():
    document = {
        "asset": {"version": "2.0"},
        "nodes": [{} for _ in range(101)],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]} for _ in range(51)],
        "accessors": [{"count": 30000}],
        "animations": [{"name": name} for name in sorted(REQUIRED_ANIMATIONS)],
    }
    chunk = json.dumps(document, separators=(",", ":")).encode("utf-8")
    chunk += b" " * ((4 - len(chunk) % 4) % 4)
    total = 12 + 8 + len(chunk)
    return b"glTF" + struct.pack("<II", 2, total) + struct.pack("<II", len(chunk), 0x4E4F534A) + chunk


class SpectralGtRsImporterTests(unittest.TestCase):
    def test_source_is_pinned_to_immutable_commit_and_git_blob(self):
        self.assertEqual(len(SOURCE_COMMIT), 40)
        self.assertEqual(len(SOURCE_BLOB_SHA1), 40)
        self.assertEqual(SOURCE_SIZE, 4_688_844)
        self.assertIn(SOURCE_COMMIT, SOURCE_URL)

    def test_manifest_upsert_is_idempotent(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.json"
            path.write_text(json.dumps({"count": 0, "vehicles": []}), encoding="utf-8")
            record = {"id": "spectral_gt_rs", "path": "res://flagship.glb"}
            upsert_vehicle_record(path, record, "spectral_gt_rs")
            upsert_vehicle_record(path, record, "spectral_gt_rs")
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["count"], 1)
            self.assertEqual(len(saved["vehicles"]), 1)

    def test_git_blob_sha1_uses_git_object_header(self):
        self.assertEqual(git_blob_sha1(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")

    def test_parses_glb_and_requires_all_four_animation_clips(self):
        metadata = parse_glb(make_glb())
        self.assertEqual(metadata["mesh_count"], 51)
        self.assertEqual(metadata["node_count"], 101)
        self.assertEqual(set(metadata["animations"]), REQUIRED_ANIMATIONS)

    def test_rejects_wrong_declared_length(self):
        payload = make_glb()
        broken = payload[:8] + struct.pack("<I", len(payload) + 4) + payload[12:]
        with self.assertRaisesRegex(ValueError, "declared payload length"):
            parse_glb(broken)

    def test_rejects_missing_animation_clip(self):
        payload = make_glb()
        document_length = struct.unpack("<I", payload[12:16])[0]
        document = json.loads(payload[20:20 + document_length].rstrip(b" "))
        document["animations"].pop()
        chunk = json.dumps(document, separators=(",", ":")).encode("utf-8")
        chunk += b" " * ((4 - len(chunk) % 4) % 4)
        total = 12 + 8 + len(chunk)
        broken = b"glTF" + struct.pack("<II", 2, total) + struct.pack("<II", len(chunk), 0x4E4F534A) + chunk
        with self.assertRaisesRegex(ValueError, "animation clips are missing"):
            parse_glb(broken)


if __name__ == "__main__":
    unittest.main(verbosity=2)
