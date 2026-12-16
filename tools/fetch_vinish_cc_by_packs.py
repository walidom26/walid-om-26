#!/usr/bin/env python3
"""Fetch and validate the project's pinned-by-source CC BY 4.0 GLB packs.

The official Vinish.Dev ZIP archives are downloaded at build/import time. Every
extracted GLB is structurally checked, its embedded creator credit is verified,
and a SHA-256 manifest is written beside the assets. The archive checksum is
recorded on first fetch; once the upstream archive is stable it can be pinned.
"""
from __future__ import annotations

import hashlib
import json
import struct
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
DEST_ROOT = ROOT / "assets" / "models" / "user_pack" / "vinish_assets"
PACKS = {
    "soldiers": {
        "archive_sha256": "cf5909d273eefcd6bb2de07bd9b26a96e658ef4f8041d07c4afdc2ae5a3fa4bf",
        "url": "https://vinish-models.pages.dev/soldiers/soldiers.zip",
        "expected_count": 12,
        "max_archive_bytes": 8_000_000,
        "min_triangles": 12_000,
        "rigged": True,
    },
    "workers_and_jobs": {
        "archive_sha256": "3f7c0aea621737ad35c71f09ed461da1f3ff5f50f0127c24d9c71adca31ed010",
        "url": "https://vinish-models.pages.dev/workers-and-jobs/workers-and-jobs.zip",
        "expected_count": 12,
        "max_archive_bytes": 7_000_000,
        "min_triangles": 11_000,
        "rigged": True,
    },
    "hospital_room": {
        "archive_sha256": "c63bca03b0ab08a894962008e7470f2cac01ddf6d8c0b1424e9fcce2f07de207",
        "url": "https://vinish-models.pages.dev/hospital-room/hospital-room.zip",
        "expected_count": 12,
        "max_archive_bytes": 7_000_000,
        "min_triangles": 14_000,
        "rigged": False,
    },
    "medical_equipment": {
        "archive_sha256": "5f106521170218195e6763d702c50f9c8822d14956e747168e09457a5ab5bd0b",
        "url": "https://vinish-models.pages.dev/medical-equipment/medical-equipment.zip",
        "expected_count": 12,
        "max_archive_bytes": 4_000_000,
        "min_triangles": 1_500,
        "rigged": False,
    },
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, max_bytes: int) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WISE-CITY-RP-Asset-Importer/1.0"},
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > max_bytes:
            raise RuntimeError(f"Archive exceeds size limit: {declared} bytes")
        payload = response.read(max_bytes + 1)
    if len(payload) > max_bytes:
        raise RuntimeError(f"Archive exceeds size limit: {len(payload)} bytes")
    if not payload.startswith(b"PK"):
        raise RuntimeError(f"Source did not return a ZIP archive: {url}")
    return payload


def parse_glb(payload: bytes, filename: str) -> dict:
    if len(payload) < 20 or payload[:4] != b"glTF":
        raise RuntimeError(f"Invalid GLB header: {filename}")
    version, declared_length = struct.unpack_from("<II", payload, 4)
    if version != 2 or declared_length != len(payload):
        raise RuntimeError(f"Invalid GLB version/length: {filename}")
    json_length, json_type = struct.unpack_from("<II", payload, 12)
    if json_type != 0x4E4F534A or 20 + json_length > len(payload):
        raise RuntimeError(f"Missing GLB JSON chunk: {filename}")
    document = json.loads(payload[20:20 + json_length].decode("utf-8").rstrip(" \t\r\n\0"))
    if not isinstance(document, dict) or not document.get("meshes"):
        raise RuntimeError(f"GLB has no mesh data: {filename}")
    accessors = document.get("accessors", [])
    triangles = 0
    for mesh in document.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            if int(primitive.get("mode", 4)) != 4:
                continue
            if "indices" in primitive:
                index = int(primitive["indices"])
                if index < len(accessors):
                    triangles += int(accessors[index].get("count", 0)) // 3
            else:
                position = primitive.get("attributes", {}).get("POSITION")
                if position is not None and int(position) < len(accessors):
                    triangles += int(accessors[int(position)].get("count", 0)) // 3
    copyright_text = str(document.get("asset", {}).get("copyright", ""))
    if "vinish.dev" not in copyright_text.lower():
        raise RuntimeError(f"Embedded creator attribution missing: {filename}")
    skins = document.get("skins", [])
    animations = document.get("animations", [])
    bone_count = max((len(skin.get("joints", [])) for skin in skins), default=0)
    return {
        "triangles": triangles,
        "bone_count": bone_count,
        "animation_count": len(animations),
        "copyright": copyright_text,
        "mesh_count": len(document.get("meshes", [])),
        "material_count": len(document.get("materials", [])),
    }


def safe_name(name: str) -> str:
    normalized = name.replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or ".." in path.parts:
        raise RuntimeError(f"Unsafe ZIP path: {name}")
    return path.name


def install_pack(pack_id: str, config: dict) -> dict:
    destination = DEST_ROOT / pack_id
    archive = download(config["url"], config["max_archive_bytes"])
    archive_hash = sha256(archive)
    expected_archive_hash = str(config.get("archive_sha256", "")).lower()
    if not expected_archive_hash or archive_hash != expected_archive_hash:
        raise RuntimeError(
            f"{pack_id}: upstream archive SHA-256 mismatch; "
            f"expected {expected_archive_hash or '<missing>'}, got {archive_hash}"
        )
    records = []
    credits_text = ""

    with zipfile.ZipFile(BytesIO(archive)) as bundle:
        members = [m for m in bundle.infolist() if not m.is_dir()]
        for member in members:
            basename = safe_name(member.filename)
            if basename.lower() in {"credits.txt", "license.txt", "license_cc_by_4.0.txt"}:
                if member.file_size <= 200_000:
                    credits_text += bundle.read(member).decode("utf-8", errors="replace") + "\n"
        glb_members = [m for m in members if m.filename.lower().endswith(".glb")]
        if len(glb_members) != config["expected_count"]:
            raise RuntimeError(
                f"{pack_id}: expected {config['expected_count']} GLBs, found {len(glb_members)}"
            )
        destination.mkdir(parents=True, exist_ok=True)
        seen_names = set()
        for member in glb_members:
            filename = safe_name(member.filename)
            if filename in seen_names:
                raise RuntimeError(f"{pack_id}: duplicate model filename: {filename}")
            seen_names.add(filename)
            payload = bundle.read(member)
            info = parse_glb(payload, filename)
            if info["triangles"] < config["min_triangles"]:
                raise RuntimeError(
                    f"{pack_id}/{filename}: only {info['triangles']} triangles; "
                    f"minimum is {config['min_triangles']}"
                )
            if config["rigged"]:
                if info["bone_count"] < 15:
                    raise RuntimeError(f"{pack_id}/{filename}: humanoid skeleton is missing")
                if info["animation_count"] < 3:
                    raise RuntimeError(f"{pack_id}/{filename}: Idle/Walk/Run clips are missing")
            target = destination / filename
            target.write_bytes(payload)
            records.append({
                "file": f"assets/models/user_pack/vinish_assets/{pack_id}/{filename}",
                "bytes": len(payload),
                "sha256": sha256(payload),
                **info,
            })

    if len(records) != config["expected_count"]:
        raise RuntimeError(f"{pack_id}: extraction count mismatch")
    license_text = (
        "Creative Commons Attribution 4.0 International (CC BY 4.0).\n"
        "Models by vinish.dev. Credit: https://vinish.dev/free-3d-models/\n"
        "The original ZIP's CREDITS.txt, when present, is preserved below.\n\n"
        + credits_text.strip() + "\n"
    )
    (destination / "LICENSE_CC_BY_4.0.txt").write_text(license_text, encoding="utf-8")
    manifest = {
        "pack_id": pack_id,
        "source_url": config["url"],
        "license": "CC BY 4.0",
        "creator": "vinish.dev",
        "archive_sha256": archive_hash,
        "archive_bytes": len(archive),
        "asset_count": len(records),
        "assets": sorted(records, key=lambda item: item["file"]),
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"[VinishAssets] PASS {pack_id}: {len(records)} GLBs, archive sha256={archive_hash}")
    return manifest


def main() -> int:
    manifests = [install_pack(pack_id, config) for pack_id, config in PACKS.items()]
    summary = {
        "license": "CC BY 4.0",
        "creator": "vinish.dev",
        "pack_count": len(manifests),
        "asset_count": sum(item["asset_count"] for item in manifests),
        "packs": [
            {
                "pack_id": item["pack_id"],
                "asset_count": item["asset_count"],
                "archive_sha256": item["archive_sha256"],
            }
            for item in manifests
        ],
    }
    DEST_ROOT.mkdir(parents=True, exist_ok=True)
    (DEST_ROOT / "manifest.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"[VinishAssets] PASS total: {summary['asset_count']} GLB models")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
