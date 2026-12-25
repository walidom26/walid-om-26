#!/usr/bin/env python3
"""Import the pinned CC0 Spectral GT RS GLB and update both vehicle manifests."""
from __future__ import annotations

import hashlib
import json
import struct
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE_REPOSITORY = "JaronKBragg7337/spectral-gt-rs"
SOURCE_COMMIT = "34499c501908818a2b08e589a7aecf963343cee7"
SOURCE_BLOB_SHA1 = "f5b814848453a6c75a48f5047fdadaa7bdc78969"
SOURCE_SIZE = 4_688_844
SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    f"{SOURCE_REPOSITORY}/{SOURCE_COMMIT}/spectral_gt_rs_game_ready.glb"
)
ASSET_RELATIVE = Path("assets/models/user_pack/flagship/spectral_gt_rs_game_ready.glb")
LICENSE_RELATIVE = Path("assets/models/user_pack/flagship/CC0_LICENSE.txt")
VEHICLE_MANIFEST = Path("assets/models/vehicles/vehicle_asset_manifest.json")
USER_MANIFEST = Path("assets/models/user_pack/user_vehicle_manifest.json")
LICENSE_TEXT = """CC0 1.0 Universal

Copyright (c) 2026 JaronKBragg7337

To the extent possible under law, the person who associated CC0 with this work has waived all copyright and related or neighboring rights to this work.

You can copy, modify, distribute and perform the work, even for commercial purposes, all without asking permission.

This dedication does not affect patent or trademark rights, publicity or privacy rights, or other rights that may apply to particular uses of the work. The work is provided without warranties to the fullest extent permitted by applicable law. Do not imply endorsement by the author when using or citing the work.

Canonical legal code: https://creativecommons.org/publicdomain/zero/1.0/legalcode
SPDX-License-Identifier: CC0-1.0
"""
REQUIRED_ANIMATIONS = {
    "Doors_PingPong",
    "Doors_PingPong.001",
    "Hood_Service_PingPong",
    "Steering_Input_PingPong",
}


def git_blob_sha1(data: bytes) -> str:
    header = f"blob {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def parse_glb(data: bytes) -> dict[str, Any]:
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("Payload is not a valid binary glTF file")
    version, declared_length = struct.unpack("<II", data[4:12])
    if version != 2 or declared_length != len(data):
        raise ValueError("GLB version or declared payload length is invalid")
    json_length, json_type = struct.unpack("<II", data[12:20])
    if json_type != 0x4E4F534A or 20 + json_length > len(data):
        raise ValueError("GLB JSON chunk is missing or truncated")
    document = json.loads(data[20:20 + json_length].rstrip(b"\x00 \t\r\n").decode("utf-8"))
    animations = [str(item.get("name", "")) for item in document.get("animations", [])]
    missing = REQUIRED_ANIMATIONS - set(animations)
    if missing:
        raise ValueError("Required animation clips are missing: " + ", ".join(sorted(missing)))
    meshes = document.get("meshes", [])
    nodes = document.get("nodes", [])
    if len(meshes) < 50 or len(nodes) < 100:
        raise ValueError(f"Unexpectedly small flagship model: meshes={len(meshes)}, nodes={len(nodes)}")
    accessors = document.get("accessors", [])
    triangles = 0
    for mesh in meshes:
        for primitive in mesh.get("primitives", []):
            if int(primitive.get("mode", 4)) != 4:
                continue
            if "indices" in primitive:
                count = int(accessors[int(primitive["indices"])].get("count", 0))
            else:
                position = primitive.get("attributes", {}).get("POSITION")
                count = int(accessors[int(position)].get("count", 0)) if position is not None else 0
            triangles += count // 3
    if triangles < 10_000:
        raise ValueError(f"Unexpectedly low triangle count: {triangles}")
    return {
        "mesh_count": len(meshes),
        "node_count": len(nodes),
        "triangle_count": triangles,
        "animations": animations,
    }


def verify_pinned_payload(data: bytes) -> dict[str, Any]:
    if len(data) != SOURCE_SIZE:
        raise ValueError(f"Expected {SOURCE_SIZE} bytes, received {len(data)}")
    actual_blob = git_blob_sha1(data)
    if actual_blob != SOURCE_BLOB_SHA1:
        raise ValueError(f"Git blob SHA-1 mismatch: {actual_blob}")
    return parse_glb(data)


def download_payload() -> bytes:
    request = urllib.request.Request(
        SOURCE_URL,
        headers={"User-Agent": "WISE-CITY-RP-CC0-asset-import/1.0"},
    )
    # Upstream may temporarily reject requests when its connection pool is saturated.
    # Retry transient failures, then retain strict size, hash and GLB validation.
    for attempt in range(6):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return response.read(SOURCE_SIZE + 1)
        except urllib.error.HTTPError as error:
            if error.code not in {408, 429, 500, 502, 503, 504} or attempt == 5:
                raise
            time.sleep(min(2 ** attempt, 20))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
            time.sleep(min(2 ** attempt, 20))
    raise RuntimeError("Unable to download pinned Spectral GT RS payload after retries")


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def upsert_vehicle_record(path: Path, record: dict[str, Any], vehicle_id: str) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if path.name == "vehicle_asset_manifest.json":
        payload["license_policy"] = "Original WISE CITY RP assets plus attributed CC BY 4.0 assets and pinned CC0 1.0 public-domain assets; every external asset retains its source license path."
    vehicles = payload.setdefault("vehicles", [])
    existing = next((item for item in vehicles if item.get("id") == vehicle_id), None)
    if existing is None:
        vehicles.append(record)
    else:
        existing.update(record)
    payload["count"] = len(vehicles)
    write_json(path, payload)


def install(data: bytes | None = None) -> dict[str, Any]:
    data = download_payload() if data is None else data
    metadata = verify_pinned_payload(data)
    asset_path = ROOT / ASSET_RELATIVE
    license_path = ROOT / LICENSE_RELATIVE
    asset_path.parent.mkdir(parents=True, exist_ok=True)
    if asset_path.exists():
        existing = asset_path.read_bytes()
        if existing.startswith(b"version https://git-lfs.github.com/spec/v1"):
            asset_path.write_bytes(data)
        elif git_blob_sha1(existing) != SOURCE_BLOB_SHA1:
            raise RuntimeError("Existing Spectral GT RS asset differs from the pinned CC0 source")
    else:
        asset_path.write_bytes(data)
    license_path.write_text(LICENSE_TEXT, encoding="utf-8")

    asset_record = {
        "id": "spectral_gt_rs",
        "label_ar": "سبكترال GT RS",
        "class": "legendary",
        "faction": None,
        "price": 780000,
        "seats": 2,
        "max_speed": 88,
        "path": "res://assets/models/user_pack/flagship/spectral_gt_rs_game_ready.glb",
        "geometry_count": metadata["mesh_count"],
        "faces": metadata["triangle_count"],
        "license": "CC0-1.0 Universal; source: JaronKBragg7337/spectral-gt-rs",
        "source_license": "res://assets/models/user_pack/flagship/CC0_LICENSE.txt",
        "source_commit": SOURCE_COMMIT,
        "source_blob_sha1": SOURCE_BLOB_SHA1,
        "animations": metadata["animations"],
    }
    upsert_vehicle_record(ROOT / VEHICLE_MANIFEST, asset_record, "spectral_gt_rs")
    user_record = {
        "id": "user_spectral_gt_rs",
        "label_ar": "سبكترال GT RS — سيارة رياضية فائقة",
        "category": "flagship_vehicles",
        "path": "res://assets/models/user_pack/flagship/spectral_gt_rs_game_ready.glb",
        "source_license": "res://assets/models/user_pack/flagship/CC0_LICENSE.txt",
        "source_commit": SOURCE_COMMIT,
        "source_blob_sha1": SOURCE_BLOB_SHA1,
    }
    upsert_vehicle_record(ROOT / USER_MANIFEST, user_record, "user_spectral_gt_rs")
    return metadata


if __name__ == "__main__":
    result = install()
    print(
        "Imported pinned CC0 Spectral GT RS: "
        f"{result['mesh_count']} meshes, {result['triangle_count']} triangles, "
        f"{len(result['animations'])} animations"
    )
