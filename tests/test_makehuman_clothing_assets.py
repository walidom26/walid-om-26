#!/usr/bin/env python3
"""Integrity checks for the CC0 MakeHuman body, clothing and hair pack."""
import hashlib
import json
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "assets/models/characters/makehuman"
MANIFEST = json.loads((PACK / "makehuman_asset_manifest.json").read_text(encoding="utf-8"))


def glb_json(path: Path) -> dict:
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise AssertionError(f"invalid GLB header: {path}")
    version, length = struct.unpack_from("<II", data, 4)
    if version != 2 or length != len(data):
        raise AssertionError(f"invalid GLB v2 length: {path}")
    chunk_length, chunk_type = struct.unpack_from("<II", data, 12)
    if chunk_type != 0x4E4F534A:
        raise AssertionError(f"missing GLB JSON chunk: {path}")
    return json.loads(data[20:20 + chunk_length].decode("utf-8"))


def joint_names(path: Path):
    doc = glb_json(path)
    skins = doc.get("skins", [])
    if not skins:
        return None
    nodes = doc.get("nodes", [])
    return [nodes[index].get("name", f"bone_{index}") for index in skins[0].get("joints", [])]


class MakeHumanClothingTests(unittest.TestCase):
    def test_manifest_contains_cc0_body_11_garments_and_8_hair_styles(self):
        assets = MANIFEST["assets"]
        self.assertEqual(MANIFEST["asset_count"], len(assets))
        self.assertEqual(MANIFEST["clothing_count"], 11)
        self.assertEqual(MANIFEST["hair_count"], 8)
        self.assertEqual(sum(a["category"] == "clothing" for a in assets), 11)
        self.assertEqual(sum(a["category"] == "hair" for a in assets), 8)
        self.assertTrue(all(a["license"] == "CC0-1.0" for a in assets))
        self.assertEqual(len({a["git_blob_sha1"] for a in assets}), len(assets))

    def test_all_imported_files_are_hydrated_and_match_locked_hashes(self):
        for record in MANIFEST["assets"]:
            path = ROOT / record["path"]
            self.assertTrue(path.is_file(), record["id"])
            data = path.read_bytes()
            self.assertEqual(len(data), record["bytes"], record["id"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), record["sha256"], record["id"])

    def test_clean_clothing_catalog_excludes_underwear_and_lists_11_garments(self):
        catalog = json.loads((PACK / "metadata/clothing_catalog.json").read_text(encoding="utf-8"))
        ids = {item["id"] for item in catalog["items"]}
        self.assertEqual(len(ids), 11)
        self.assertTrue({"tshirt", "jeans", "shoes", "shirt", "hoodie", "jacket", "boots"}.issubset(ids))
        self.assertFalse({"briefs", "panties", "bra"} & ids)
        self.assertEqual(catalog["default"], ["tshirt", "jeans", "shoes"])

    def test_clothing_uses_the_same_53_bone_game_engine_rig(self):
        base = PACK / "body/base_body.glb"
        base_joints = joint_names(base)
        self.assertIsNotNone(base_joints)
        self.assertEqual(len(base_joints), 53)
        for record in MANIFEST["assets"]:
            if record["category"] != "clothing":
                continue
            self.assertEqual(joint_names(ROOT / record["path"]), base_joints, record["id"])

    def test_hair_assets_are_valid_glb_models(self):
        for record in MANIFEST["assets"]:
            if record["category"] == "hair":
                doc = glb_json(ROOT / record["path"])
                self.assertTrue(doc.get("meshes"), record["id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
