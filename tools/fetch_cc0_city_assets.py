#!/usr/bin/env python3
"""Download and verify the pinned CC0 GLB pack used by WISE CITY RP.

The CDN URL ends with a stable 64-hex source-object key, not the file digest.
Each downloaded GLB is independently checked against its manifest SHA-256 and
exact byte count. No model is accepted from an unpinned host.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "assets/models/external/cc0_mint/asset_manifest.json"
MAX_MODEL_BYTES = 12 * 1024 * 1024
LICENSE_TEXT = """Mint free 3D model library — CC0 1.0 Universal
Source catalogue: https://github.com/mintdotgg/free-3d-models
Model pages and individual sources are recorded in asset_manifest.json.
License: https://creativecommons.org/publicdomain/zero/1.0/
The selected GLB models and their embedded textures are dedicated to the public domain.
Models are third-party source assets; WISE CITY RP does not claim authorship.
"""


def validate_glb(data: bytes, expected_sha256: str | None, expected_bytes: int) -> str:
    if len(data) != expected_bytes:
        raise ValueError(f"size mismatch: expected {expected_bytes}, received {len(data)}")
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("not a binary glTF file")
    version, declared_length = struct.unpack_from("<II", data, 4)
    if version != 2 or declared_length != len(data):
        raise ValueError("invalid GLB version or declared file length")
    digest = hashlib.sha256(data).hexdigest()
    if expected_sha256 and digest != expected_sha256:
        raise ValueError(f"SHA-256 mismatch: expected {expected_sha256}, received {digest}")
    return digest


def validate_source_keyed_glb(
    data: bytes, source_key: str, expected_sha256: str | None, expected_bytes: int
) -> str:
    key = str(source_key).lower()
    if len(key) != 64 or any(ch not in "0123456789abcdef" for ch in key):
        raise ValueError("invalid content-addressed source key")
    if not expected_sha256 or len(str(expected_sha256)) != 64:
        raise ValueError("missing or invalid pinned payload SHA-256")
    return validate_glb(data, str(expected_sha256).lower(), expected_bytes)


def download_asset(record: dict) -> dict:
    url = str(record["url"])
    expected_hash = str(record.get("sha256") or "").lower()
    source_key = str(record.get("source_key") or "")
    if not url.startswith("https://cdn.mint.gg/owned-artifacts/"):
        raise ValueError(f"unapproved asset host: {url}")
    if len(source_key) != 64 or any(ch not in "0123456789abcdef" for ch in source_key.lower()) or url.rsplit("/", 1)[-1].lower() != source_key.lower():
        raise ValueError(f"URL/source-object pin mismatch for {record['id']}")
    if expected_hash and len(expected_hash) != 64:
        raise ValueError(f"invalid SHA-256 lock for {record['id']}")
    expected_bytes = int(record["expected_bytes"])
    if expected_bytes <= 100_000 or expected_bytes > MAX_MODEL_BYTES:
        raise ValueError(f"unexpected model size for {record['id']}: {expected_bytes}")

    target = ROOT / str(record["path"])
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        existing = target.read_bytes()
        try:
            digest = validate_source_keyed_glb(existing, source_key, expected_hash or None, expected_bytes)
            return {"id": record["id"], "path": record["path"], "bytes": len(existing), "sha256": digest, "status": "verified_existing"}
        except ValueError:
            target.unlink()

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WISE-CITY-RP-CC0-asset-import/1.0"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read(MAX_MODEL_BYTES + 1)
    if len(data) > MAX_MODEL_BYTES:
        raise ValueError(f"download exceeded safety limit for {record['id']}")
    digest = validate_source_keyed_glb(data, source_key, expected_hash or None, expected_bytes)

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


def install() -> dict:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    records = manifest.get("assets", [])
    if not records or len(records) != int(manifest.get("model_count", -1)):
        raise RuntimeError("CC0 asset manifest is empty or has an inconsistent model count")
    results = [download_asset(record) for record in records]
    checksums = {item["id"]: item["sha256"] for item in results}
    for record in records:
        record["sha256"] = checksums[str(record["id"])]
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    license_path = MANIFEST.parent / "LICENSE_CC0.txt"
    license_path.write_text(LICENSE_TEXT, encoding="utf-8")
    report = {
        "schema": "wise-city-cc0-acquisition-v1",
        "source": manifest["source"],
        "license": "CC0-1.0",
        "model_count": len(results),
        "downloaded_count": sum(item["status"] == "downloaded" for item in results),
        "verified_existing_count": sum(item["status"] == "verified_existing" for item in results),
        "asset_bytes_total": sum(item["bytes"] for item in results),
        "assets": results,
        "integration_note": "Files are checksum-verified GLBs. Static building/furniture/medical props are not automatically interactive or rigged; runtime integration is tested separately.",
    }
    report_path = MANIFEST.parent / "acquisition_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"CC0 asset pack: {len(results)} verified GLBs ({report['asset_bytes_total'] / 1048576:.1f} MiB)")
    print(f"New downloads: {report['downloaded_count']}; already verified: {report['verified_existing_count']}")
    return report


if __name__ == "__main__":
    install()
