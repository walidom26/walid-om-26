#!/usr/bin/env python3
"""Acquire only the CC0 output assets from CharacterCreator; no GPL code is copied."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "assets/models/characters/makehuman/makehuman_asset_manifest.json"
MAX_FILE_BYTES = 10 * 1024 * 1024
SELECTED_CLOTHING = {
    "boots", "dress", "hoodie", "jacket", "jeans", "shirt",
    "shoes", "shorts", "skirt", "trenchcoat", "tshirt",
}
LICENSE_TEXT = """MakeHuman-derived character assets — CC0 1.0 Universal

Imported files are generated outputs from:
https://github.com/kblood/CharacterCreator/tree/master/output

The upstream LICENSE-NOTES.md explicitly dedicates generated body, hair, garment
GLBs and JSON sidecars to CC0-1.0. This project imports output data only. It does
not copy the upstream GPL-3.0 source code, Blender scripts, MPFB code or web app.

Source license notes:
https://github.com/kblood/CharacterCreator/blob/master/LICENSE-NOTES.md
MakeHuman system asset source:
https://static.makehumancommunity.org/assets/assetpacks/index.html
"""


def git_blob_sha1(data: bytes) -> str:
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()


def validate_record(record: dict, data: bytes) -> str:
    expected_size = int(record["bytes"])
    if len(data) != expected_size:
        raise ValueError(f"size mismatch for {record['id']}: expected {expected_size}, got {len(data)}")
    if git_blob_sha1(data) != str(record["git_blob_sha1"]):
        raise ValueError(f"GitHub blob SHA-1 mismatch for {record['id']}")
    if str(record["file"]).lower().endswith(".glb"):
        if len(data) < 20 or data[:4] != b"glTF":
            raise ValueError(f"invalid GLB header for {record['id']}")
        version, declared_length = struct.unpack_from("<II", data, 4)
        if version != 2 or declared_length != len(data):
            raise ValueError(f"invalid GLB v2 length for {record['id']}")
    return hashlib.sha256(data).hexdigest()


def fetch_record(record: dict) -> dict:
    url = str(record["url"])
    if not url.startswith("https://raw.githubusercontent.com/kblood/CharacterCreator/master/output/"):
        raise ValueError(f"unapproved MakeHuman output URL: {url}")
    if int(record["bytes"]) > MAX_FILE_BYTES:
        raise ValueError(f"asset exceeds size cap: {record['id']}")
    target = ROOT / str(record["path"])
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.is_file():
        data = target.read_bytes()
        try:
            digest = validate_record(record, data)
            if record.get("sha256") and digest != record["sha256"]:
                raise ValueError(f"SHA-256 lock mismatch for {record['id']}")
            return {"id": record["id"], "path": record["path"], "bytes": len(data), "sha256": digest, "status": "verified_existing"}
        except ValueError:
            target.unlink()

    request = urllib.request.Request(url, headers={"User-Agent": "WISE-CITY-RP-MakeHuman-CC0-import/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"download exceeded safety limit for {record['id']}")
    digest = validate_record(record, data)
    if record.get("sha256") and digest != record["sha256"]:
        raise ValueError(f"SHA-256 lock mismatch for {record['id']}")

    fd, temporary = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        Path(temporary).replace(target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {"id": record["id"], "path": record["path"], "bytes": len(data), "sha256": digest, "status": "downloaded"}


def build_clean_clothing_catalog() -> int:
    folder = ROOT / "assets/models/characters/makehuman/metadata"
    source = json.loads((folder / "clothing_catalog_source.json").read_text(encoding="utf-8"))
    license_records = json.loads((folder / "source_asset_licenses.json").read_text(encoding="utf-8"))
    if not license_records or any(item.get("license") != "CC0" for item in license_records):
        raise RuntimeError("Upstream MakeHuman source-asset license manifest is not fully CC0")
    source["items"] = [item for item in source.get("items", []) if item.get("id") in SELECTED_CLOTHING]
    allowed_source_licenses = {"CC0", "CC0 source + project-original extension", "project-original"}
    if len(source["items"]) != len(SELECTED_CLOTHING) or any(item.get("license") not in allowed_source_licenses for item in source["items"]):
        raise RuntimeError("A selected garment has an unknown or unapproved source license")
    hair_catalog = json.loads((folder / "hair_catalog.json").read_text(encoding="utf-8"))
    if any(item.get("license") != "CC0" for item in hair_catalog.get("styles", [])):
        raise RuntimeError("A selected hair style is not explicitly CC0")
    source["slots"] = ["top", "bottom", "shoes", "outerwear"]
    source["default"] = ["tshirt", "jeans", "shoes"]
    source.pop("defaultUnderwear", None)
    source.pop("underwearSlots", None)
    source["bodyZones"] = {key: value for key, value in source.get("bodyZones", {}).items() if key not in {"underwear_m", "underwear_f", "bra"}}
    for item in source["items"]:
        item["source_license"] = item.get("license", "CC0")
        item["license"] = "CC0-1.0"
    (folder / "clothing_catalog.json").write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(source["items"])


def install() -> dict:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    records = manifest.get("assets", [])
    if len(records) != int(manifest.get("asset_count", -1)):
        raise RuntimeError("MakeHuman manifest count mismatch")
    results = [fetch_record(record) for record in records]
    hashes = {item["id"]: item["sha256"] for item in results}
    for record in records:
        record["sha256"] = hashes[str(record["id"])]
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    clothing_count = build_clean_clothing_catalog()
    (MANIFEST_PATH.parent / "LICENSE_CC0.txt").write_text(LICENSE_TEXT, encoding="utf-8")
    report = {
        "schema": "wise-city-makehuman-acquisition-v1",
        "source": manifest["source_repo"],
        "license": "CC0-1.0",
        "asset_count": len(results),
        "clothing_count": clothing_count,
        "hair_count": manifest["hair_count"],
        "downloaded_count": sum(item["status"] == "downloaded" for item in results),
        "verified_existing_count": sum(item["status"] == "verified_existing" for item in results),
        "asset_bytes_total": sum(item["bytes"] for item in results),
        "assets": results,
        "integration_note": "Clothing and hair share the 53-bone MakeHuman game_engine rig. The Godot runtime test validates bone order before retargeting to the base body.",
    }
    (MANIFEST_PATH.parent / "acquisition_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"MakeHuman CC0 pack: {len(results)} verified files; {clothing_count} clothing items; {manifest['hair_count']} hair styles")
    return report


if __name__ == "__main__":
    install()
