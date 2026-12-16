#!/usr/bin/env python3
"""Fetch and verify pinned CC0 GLB assets for WISE CITY RP.

The Mint CDN URL ends with a stable source-object ID, not the raw file digest.
The downloader verifies the separate manifest SHA-256, exact byte count and
GLB v2 header before placing any file into the Godot project.
"""
from __future__ import annotations

import hashlib
import json
import struct
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "tools" / "cc0_hospital_assets.json"
OUTPUT_ROOT = ROOT / "assets" / "models" / "external" / "mint_cc0"


def validate_asset_payload(record: dict, data: bytes) -> str:
    source_asset_id = str(record["source_asset_id"]).lower()
    expected_sha256 = str(record.get("sha256") or "").lower()
    expected_bytes = int(record["bytes"])
    if len(source_asset_id) != 64 or any(ch not in "0123456789abcdef" for ch in source_asset_id):
        raise ValueError(f"Invalid Mint source object ID for {record['id']}")
    if len(expected_sha256) != 64 or any(ch not in "0123456789abcdef" for ch in expected_sha256):
        raise ValueError(f"Missing or invalid pinned payload SHA-256 for {record['id']}")
    if len(data) != expected_bytes:
        raise ValueError(f"{record['id']}: expected {expected_bytes} bytes, received {len(data)}")
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"{record['id']}: invalid GLB header")
    version, declared_length = struct.unpack("<II", data[4:12])
    if version != 2 or declared_length != len(data):
        raise ValueError(f"{record['id']}: invalid GLB v2 length/version")
    actual_sha = hashlib.sha256(data).hexdigest()
    if actual_sha != expected_sha256:
        raise ValueError(f"{record['id']}: SHA-256 mismatch: expected {expected_sha256}, received {actual_sha}")
    return actual_sha


def download_asset(record: dict) -> dict:
    url = str(record["url"])
    source_asset_id = str(record["source_asset_id"]).lower()
    if url.rsplit("/", 1)[-1].lower() != source_asset_id:
        raise ValueError(f"Source asset ID mismatch in manifest: {record['id']}")
    expected_bytes = int(record["bytes"])
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WISE-CITY-RP-CC0-Asset-Importer/1.0"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        data = response.read(expected_bytes + 1)
    actual_sha = validate_asset_payload(record, data)

    destination = ROOT / str(record["path"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        current = destination.read_bytes()
        is_lfs_pointer = current.startswith(b"version https://git-lfs.github.com/spec/v1")
        if hashlib.sha256(current).hexdigest() == actual_sha:
            pass
        elif is_lfs_pointer:
            # The targeted import workflow skips the repository-wide LFS download;
            # hydrate only this pinned model and let git-lfs clean/push its payload.
            destination.write_bytes(data)
        else:
            raise ValueError(f"Refusing to overwrite different asset: {destination}")
    else:
        destination.write_bytes(data)
    return {
        "id": record["id"],
        "name": record["name"],
        "category": record["category"],
        "license": "CC0-1.0",
        "source": "Mint",
        "source_url": url,
        "source_asset_id": source_asset_id,
        "sha256": actual_sha,
        "file_size": len(data),
        "triangles": int(record["triangles"]),
        "materials": int(record["materials"]),
        "textures": int(record["textures"]),
        "dimensions_m": record["dimensions_m"],
        "path": "res://" + str(record["path"]),
    }


def main() -> int:
    source = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if source.get("license") != "CC0-1.0":
        raise ValueError("Only explicitly CC0 assets may be imported.")
    records = source.get("assets", [])
    if not records:
        raise ValueError("No assets in pinned import manifest.")
    hashes = [str(item["source_asset_id"]).lower() for item in records]
    if len(hashes) != len(set(hashes)):
        raise ValueError("Duplicate asset payloads detected in import manifest.")

    imported = [download_asset(item) for item in records]
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    report = {
        "schema": "wise-city-external-asset-manifest-v1",
        "source": "Mint free 3D models",
        "license": "CC0-1.0",
        "license_url": source["source_license"],
        "asset_count": len(imported),
        "assets": imported,
    }
    (OUTPUT_ROOT / "asset_manifest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (OUTPUT_ROOT / "LICENSE_CC0.txt").write_text(
        "WISE CITY RP imported model assets in this folder are CC0 1.0 Universal.\n"
        "Source: Mint free 3D models (https://mint.gg/free-3d-models).\n"
        "Source license: https://creativecommons.org/publicdomain/zero/1.0/\n"
        "Each asset has a pinned source URL and SHA-256 digest in asset_manifest.json.\n",
        encoding="utf-8",
    )
    print(f"Imported and verified {len(imported)} CC0 GLB assets.")
    for item in imported:
        print(f"PASS {item['id']}: {item['file_size']} bytes, {item['triangles']} triangles")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
