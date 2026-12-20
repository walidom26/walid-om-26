#!/usr/bin/env python3
"""Fetch a small, pinned CC0 premium-world starter set for WISE CITY RP.

The model URLs are immutable Mint object IDs; the Poly Haven downloads are
versioned by asset slug and resolution. Every payload is structurally checked,
size-limited, SHA-256 recorded, and accompanied by source/license metadata.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 80 * 1024 * 1024
ALLOWED_HOSTS = {"cdn.mint.gg", "dl.polyhaven.org"}

MODELS = [
    {
        "id": "black-luxury-car", "category": "additional_vehicle_models",
        "source": "Mint", "license": "CC0-1.0",
        "source_page": "https://mint.gg/free-3d-models/black-luxury-car",
        "url": "https://cdn.mint.gg/owned-artifacts/6b01b28de9369e7d95fb3371b3cd7e857f02f060c35f0fdb9a37325cf0913ef4",
        "source_key": "6b01b28de9369e7d95fb3371b3cd7e857f02f060c35f0fdb9a37325cf0913ef4",
        "bytes": 1904440, "triangles": 19556,
        "path": "assets/models/external/mint_vehicle_towers/vehicles/black-luxury-car.glb",
    },
    {
        "id": "drift-sedan", "category": "additional_vehicle_models",
        "source": "Mint", "license": "CC0-1.0",
        "source_page": "https://mint.gg/free-3d-models/drift-sedan",
        "url": "https://cdn.mint.gg/owned-artifacts/495f3c9bf3c505d59c74d64dcfb11f2864bf28befeef77b4efad1705df8cfc01",
        "source_key": "495f3c9bf3c505d59c74d64dcfb11f2864bf28befeef77b4efad1705df8cfc01",
        "bytes": 1956544, "triangles": 18946,
        "path": "assets/models/external/mint_vehicle_towers/vehicles/drift-sedan.glb",
    },
    {
        "id": "unmarked-police-sedan", "category": "additional_vehicle_models",
        "source": "Mint", "license": "CC0-1.0",
        "source_page": "https://mint.gg/free-3d-models/unmarked-police-sedan",
        "url": "https://cdn.mint.gg/owned-artifacts/189c40d6960bd943d1f4bd1178dd7361811989cfd37d4f15e0f0ced7f72af38f",
        "source_key": "189c40d6960bd943d1f4bd1178dd7361811989cfd37d4f15e0f0ced7f72af38f",
        "bytes": 1405836, "triangles": 19834,
        "path": "assets/models/external/mint_vehicle_towers/vehicles/unmarked-police-sedan.glb",
    },
    {
        "id": "glass-skyscraper-tower", "category": "premium_building_models",
        "source": "Mint", "license": "CC0-1.0",
        "source_page": "https://mint.gg/free-3d-models/glass-skyscraper-tower",
        "url": "https://cdn.mint.gg/owned-artifacts/344966f3f7e93949ec04f2784ab0794af65a7be9d2b60511ea62427061bbccae",
        "source_key": "344966f3f7e93949ec04f2784ab0794af65a7be9d2b60511ea62427061bbccae",
        "bytes": 2577020, "triangles": 19172,
        "path": "assets/models/external/mint_vehicle_towers/glass_towers_and_premium_buildings/glass-skyscraper-tower.glb",
    },
    {
        "id": "glass-office-building", "category": "premium_building_models",
        "source": "Mint", "license": "CC0-1.0",
        "source_page": "https://mint.gg/free-3d-models/glass-office-building",
        "url": "https://cdn.mint.gg/owned-artifacts/b294bbcdb08936495831532c20e5e8ac2c2df669aba54d8dca862fe9159e0090",
        "source_key": "b294bbcdb08936495831532c20e5e8ac2c2df669aba54d8dca862fe9159e0090",
        "bytes": 2363808, "triangles": 18558,
        "path": "assets/models/external/mint_vehicle_towers/glass_towers_and_premium_buildings/glass-office-building.glb",
    },
    {
        "id": "modern-led-street-light", "category": "world_detail_models",
        "source": "Mint", "license": "CC0-1.0",
        "source_page": "https://mint.gg/free-3d-models/modern-led-street-light",
        "url": "https://cdn.mint.gg/owned-artifacts/703e16a74558afc89526d022c382d0874b5f8f32187a87169b01bb7d7943376d",
        "source_key": "703e16a74558afc89526d022c382d0874b5f8f32187a87169b01bb7d7943376d",
        "bytes": 1262756, "triangles": 19498,
        "path": "assets/models/external/mint_world_detail/modern-led-street-light.glb",
    },
    {
        "id": "bus-stop-shelter", "category": "world_detail_models",
        "source": "Mint", "license": "CC0-1.0",
        "source_page": "https://mint.gg/free-3d-models/bus-stop-shelter",
        "url": "https://cdn.mint.gg/owned-artifacts/135ca8f584c8edbf710d5bb8fcd0940e06cf64cc5926019d4fe48b31e63e1e63",
        "source_key": "135ca8f584c8edbf710d5bb8fcd0940e06cf64cc5926019d4fe48b31e63e1e63",
        "bytes": 1947916, "triangles": 18890,
        "path": "assets/models/external/mint_world_detail/bus-stop-shelter.glb",
    },
]

TEXTURES = [
    ("asphalt_01_diff_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/asphalt_01/asphalt_01_diff_2k.jpg", "https://polyhaven.com/a/asphalt_01"),
    ("asphalt_01_nor_gl_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/asphalt_01/asphalt_01_nor_gl_2k.jpg", "https://polyhaven.com/a/asphalt_01"),
    ("asphalt_01_rough_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/asphalt_01/asphalt_01_rough_2k.jpg", "https://polyhaven.com/a/asphalt_01"),
    ("asphalt_01_ao_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/asphalt_01/asphalt_01_ao_2k.jpg", "https://polyhaven.com/a/asphalt_01"),
    ("concrete_tile_facade_diff_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/concrete_tile_facade/concrete_tile_facade_diff_2k.jpg", "https://polyhaven.com/a/concrete_tile_facade"),
    ("concrete_tile_facade_nor_gl_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/concrete_tile_facade/concrete_tile_facade_nor_gl_2k.jpg", "https://polyhaven.com/a/concrete_tile_facade"),
    ("concrete_tile_facade_rough_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/concrete_tile_facade/concrete_tile_facade_rough_2k.jpg", "https://polyhaven.com/a/concrete_tile_facade"),
    ("concrete_tile_facade_ao_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/concrete_tile_facade/concrete_tile_facade_ao_2k.jpg", "https://polyhaven.com/a/concrete_tile_facade"),
    ("pavement_02_diff_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/pavement_02/pavement_02_diff_2k.jpg", "https://polyhaven.com/a/pavement_02"),
    ("pavement_02_nor_gl_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/pavement_02/pavement_02_nor_gl_2k.jpg", "https://polyhaven.com/a/pavement_02"),
    ("pavement_02_rough_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/pavement_02/pavement_02_rough_2k.jpg", "https://polyhaven.com/a/pavement_02"),
    ("pavement_02_ao_2k", "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/2k/pavement_02/pavement_02_ao_2k.jpg", "https://polyhaven.com/a/pavement_02"),
]
ENVIRONMENTS = [
    {
        "id": "hausdorf_clear_sky_2k", "source": "Poly Haven",
        "license": "CC0-1.0",
        "source_page": "https://polyhaven.com/a/hausdorf_clear_sky",
        "url": "https://dl.polyhaven.org/file/ph-assets/HDRIs/exr/2k/hausdorf_clear_sky_2k.exr",
        "path": "assets/environment/polyhaven/hausdorf_clear_sky_2k.exr",
    },
    {
        "id": "kloppenheim_05_puresky_2k", "source": "Poly Haven",
        "license": "CC0-1.0",
        "source_page": "https://polyhaven.com/a/kloppenheim_05_puresky",
        "url": "https://dl.polyhaven.org/file/ph-assets/HDRIs/exr/2k/kloppenheim_05_puresky_2k.exr",
        "path": "assets/environment/polyhaven/kloppenheim_05_puresky_2k.exr",
    },
]

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def validate_glb(data: bytes, expected_bytes: int) -> None:
    if len(data) != expected_bytes:
        raise ValueError(f"GLB byte-count mismatch: expected {expected_bytes}, got {len(data)}")
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("invalid GLB header")
    version, declared = struct.unpack_from("<II", data, 4)
    if version != 2 or declared != len(data):
        raise ValueError("invalid GLB version or declared length")

def validate_jpeg(data: bytes) -> tuple[int, int]:
    jpeg_start = bytes.fromhex("ffd8")
    jpeg_end = bytes.fromhex("ffd9")
    if len(data) < 1024 or not data.startswith(jpeg_start) or not data.endswith(jpeg_end):
        raise ValueError("invalid or incomplete JPEG texture")
    offset = 2
    dimensions = None
    sof_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
    while offset + 4 <= len(data) - 2:
        if data[offset] != 0xFF:
            offset += 1
            continue
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset >= len(data):
            break
        marker = data[offset]
        offset += 1
        if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
            continue
        if offset + 2 > len(data):
            break
        segment_length = int.from_bytes(data[offset:offset + 2], "big")
        if segment_length < 2 or offset + segment_length > len(data):
            break
        if marker in sof_markers and segment_length >= 7:
            height = int.from_bytes(data[offset + 3:offset + 5], "big")
            width = int.from_bytes(data[offset + 5:offset + 7], "big")
            dimensions = (width, height)
            break
        if marker == 0xDA:
            break
        offset += segment_length
    if not dimensions or min(dimensions) < 1024:
        raise ValueError("JPEG is missing a valid 1K+ image frame")
    return dimensions

def download(url: str, limit: int) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"unapproved asset host: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "WISE-CITY-RP-CC0-asset-import/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        final_host = urllib.parse.urlparse(response.geturl()).hostname
        if final_host not in ALLOWED_HOSTS:
            raise ValueError(f"redirected to unapproved host: {final_host}")
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > limit:
            raise ValueError(f"asset exceeds size limit: {declared}")
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("asset exceeds download size limit")
    return data

def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        Path(temporary).replace(path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def install_model(record: dict) -> dict:
    url_key = record["url"].rsplit("/", 1)[-1]
    if url_key != record["source_key"]:
        raise ValueError(f"{record['id']}: immutable source-key mismatch")
    target = ROOT / record["path"]
    if target.is_file():
        current = target.read_bytes()
        if current.startswith(b"version https://git-lfs.github.com/spec/v1"):
            current = b""
        else:
            try:
                validate_glb(current, record["bytes"])
                return {**record, "sha256": sha256(current), "status": "verified_existing"}
            except ValueError:
                raise ValueError(f"Refusing to overwrite an unexpected existing model: {target}")
    data = download(record["url"], 12 * 1024 * 1024)
    validate_glb(data, record["bytes"])
    atomic_write(target, data)
    return {**record, "sha256": sha256(data), "status": "downloaded"}

def install_image(asset_id: str, url: str, source_page: str, relative_path: str) -> dict:
    target = ROOT / relative_path
    if target.is_file():
        data = target.read_bytes()
        try:
            validate_jpeg(data)
            return {"id": asset_id, "url": url, "source_page": source_page, "path": relative_path, "bytes": len(data), "dimensions": validate_jpeg(data), "sha256": sha256(data), "status": "verified_existing"}
        except ValueError:
            raise ValueError(f"Refusing to overwrite invalid existing texture: {target}")
    data = download(url, 20 * 1024 * 1024)
    validate_jpeg(data)
    atomic_write(target, data)
    return {"id": asset_id, "url": url, "source_page": source_page, "path": relative_path, "bytes": len(data), "dimensions": validate_jpeg(data), "sha256": sha256(data), "status": "downloaded"}

def install_environment(record: dict) -> dict:
    target = ROOT / record["path"]
    if target.is_file():
        data = target.read_bytes()
        if data.startswith(b"\x76\x2f\x31\x01") and len(data) > 100_000:
            return {**record, "bytes": len(data), "sha256": sha256(data), "status": "verified_existing"}
        raise ValueError(f"Invalid existing OpenEXR environment map: {target}")
    data = download(record["url"], MAX_BYTES)
    if len(data) <= 100_000 or not data.startswith(b"\x76\x2f\x31\x01"):
        raise ValueError("Invalid or incomplete Poly Haven OpenEXR environment map")
    atomic_write(target, data)
    return {**record, "bytes": len(data), "sha256": sha256(data), "status": "downloaded"}

def validate_inventory() -> None:
    expected_counts = {
        "additional_vehicle_models": 3,
        "premium_building_models": 2,
        "world_detail_models": 2,
    }
    actual_counts = {
        category: sum(item["category"] == category for item in MODELS)
        for category in expected_counts
    }
    if actual_counts != expected_counts:
        raise ValueError(f"premium model inventory mismatch: {actual_counts}")
    if len({item["source_key"] for item in MODELS}) != len(MODELS):
        raise ValueError("duplicate immutable Mint source key")
    for item in MODELS:
        if item["license"] != "CC0-1.0" or urllib.parse.urlparse(item["url"]).hostname != "cdn.mint.gg":
            raise ValueError(f"unapproved model source or license: {item['id']}")
        if item["url"].rsplit("/", 1)[-1] != item["source_key"] or item["bytes"] <= 0:
            raise ValueError(f"invalid immutable model record: {item['id']}")
    expected_materials = {"asphalt_01", "concrete_tile_facade", "pavement_02"}
    if len(TEXTURES) != 12:
        raise ValueError(f"expected 12 PBR maps, found {len(TEXTURES)}")
    material_map_sets = {}
    for asset_id, url, source_page in TEXTURES:
        material_id = source_page.rsplit("/", 1)[-1]
        material_map_sets.setdefault(material_id, set()).add(asset_id.removeprefix(material_id + "_"))
        if urllib.parse.urlparse(url).hostname != "dl.polyhaven.org" or not asset_id.endswith("_2k"):
            raise ValueError(f"unapproved PBR map record: {asset_id}")
    expected_maps = {"diff_2k", "nor_gl_2k", "rough_2k", "ao_2k"}
    if set(material_map_sets) != expected_materials or any(maps != expected_maps for maps in material_map_sets.values()):
        raise ValueError(f"incomplete PBR map sets: {material_map_sets}")
    if len(ENVIRONMENTS) != 2 or any(
        item["license"] != "CC0-1.0"
        or urllib.parse.urlparse(item["url"]).hostname != "dl.polyhaven.org"
        or not item["url"].endswith(".exr")
        for item in ENVIRONMENTS
    ):
        raise ValueError("invalid or incomplete CC0 sky environment inventory")

def install() -> dict:
    validate_inventory()
    model_results = [install_model(item) for item in MODELS]
    texture_results = [
        install_image(asset_id, url, source_page, f"assets/textures/external/polyhaven/{asset_id}.jpg")
        for asset_id, url, source_page in TEXTURES
    ]
    environment_results = [install_environment(item) for item in ENVIRONMENTS]
    model_root = ROOT / "assets/models/external/mint_vehicle_towers"
    world_root = ROOT / "assets/models/external/mint_world_detail"
    texture_root = ROOT / "assets/textures/external/polyhaven"
    environment_root = ROOT / "assets/environment/polyhaven"
    license_text = (
        "All 3D models in this folder are CC0 1.0 Universal.\n"
        "Source: Mint free 3D models. Each model's source page and immutable source object key "
        "are recorded in asset_manifest.json.\n"
        "License: https://creativecommons.org/publicdomain/zero/1.0/\n"
    )
    for folder in (model_root, world_root):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "LICENSE_CC0.txt").write_text(license_text, encoding="utf-8")
    (model_root / "asset_manifest.json").write_text(
        json.dumps({"schema": "wise-city-mint-cc0-v1", "assets": model_results}, indent=2) + "\n", encoding="utf-8"
    )
    polyhaven_license = (
        "All texture and environment assets in this folder are CC0 1.0 Universal.\n"
        "Source: Poly Haven. Asset pages and SHA-256 values are recorded in asset_manifest.json.\n"
        "License: https://creativecommons.org/publicdomain/zero/1.0/\n"
    )
    for folder in (texture_root, environment_root):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "LICENSE_CC0.txt").write_text(polyhaven_license, encoding="utf-8")
    (texture_root / "asset_manifest.json").write_text(
        json.dumps({"schema": "wise-city-polyhaven-pbr-v1", "license": "CC0-1.0", "materials": sorted({item["source_page"] for item in texture_results}), "maps": texture_results}, indent=2) + "\n", encoding="utf-8"
    )
    (environment_root / "asset_manifest.json").write_text(
        json.dumps({"schema": "wise-city-polyhaven-environment-v1", "assets": environment_results}, indent=2) + "\n", encoding="utf-8"
    )
    all_results = model_results + texture_results + environment_results
    print(f"Premium CC0 world intake: {len(model_results)} GLB models, {len(texture_results)} PBR maps, {len(environment_results)} EXR environments.")
    for item in all_results:
        print(f"PASS {item['id']}: {item['bytes'] if 'bytes' in item else item.get('bytes')} bytes, {item['status']}, sha256={item['sha256']}")
    return {"models": model_results, "textures": texture_results, "environments": environment_results}

if __name__ == "__main__":
    install()
