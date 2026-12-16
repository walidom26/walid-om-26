#!/usr/bin/env python3
"""Integrity checks for the four imported Vinish.Dev CC BY 4.0 asset packs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK_ROOT = ROOT / "assets/models/user_pack/vinish_assets"
EXPECTED = {
    "soldiers": (12, 12_000, True),
    "workers_and_jobs": (12, 11_000, True),
    "hospital_room": (12, 14_000, False),
    "medical_equipment": (12, 1_500, False),
}


def read_manifest(pack_id: str) -> dict:
    path = PACK_ROOT / pack_id / "manifest.json"
    assert path.is_file(), f"missing manifest: {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def test_all_four_cc_by_packs_have_expected_unique_glbs():
    all_paths = set()
    all_hashes = set()
    for pack_id, (expected_count, minimum_triangles, rigged) in EXPECTED.items():
        manifest = read_manifest(pack_id)
        assert manifest["license"] == "CC BY 4.0"
        assert manifest["creator"] == "vinish.dev"
        assert manifest["asset_count"] == expected_count
        assert len(manifest["assets"]) == expected_count
        license_file = PACK_ROOT / pack_id / "LICENSE_CC_BY_4.0.txt"
        license_text = license_file.read_text(encoding="utf-8")
        assert "CC BY 4.0" in license_text
        assert "vinish.dev" in license_text
        names = set()
        for asset in manifest["assets"]:
            path = ROOT / asset["file"]
            assert path.is_file(), asset["file"]
            assert path.stat().st_size > 80_000, asset["file"]
            payload = path.read_bytes()
            digest = hashlib.sha256(payload).hexdigest()
            assert digest == asset["sha256"], asset["file"]
            assert digest not in all_hashes, f"duplicate model payload: {asset['file']}"
            all_hashes.add(digest)
            assert asset["triangles"] >= minimum_triangles, asset["file"]
            assert "vinish.dev" in asset["copyright"].lower(), asset["file"]
            if rigged:
                assert asset["bone_count"] >= 15, asset["file"]
                assert asset["animation_count"] >= 3, asset["file"]
            name = path.name.lower()
            assert name not in names, f"duplicate basename in {pack_id}: {name}"
            names.add(name)
            assert asset["file"] not in all_paths
            all_paths.add(asset["file"])
    assert len(all_paths) == 48
    assert len(all_hashes) == 48


def test_combined_manifest_totals_48_models():
    manifest_path = PACK_ROOT / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["license"] == "CC BY 4.0"
    assert manifest["creator"] == "vinish.dev"
    assert manifest["pack_count"] == 4
    assert manifest["asset_count"] == 48
