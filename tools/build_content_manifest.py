#!/usr/bin/env python3
"""Build and optionally RSA-sign a content PCK manifest for WISE CITY RP."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .content_manifest_signing import sign_manifest
except ImportError:  # Support direct script execution from the tools directory.
    from content_manifest_signing import sign_manifest


def _valid_package_id(value: str) -> bool:
    return bool(value) and len(value) <= 64 and all(char.isascii() and (char.isalnum() or char in "-_") for char in value)


def _valid_https_base(value: str) -> bool:
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment and not any(char.isspace() for char in value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_manifest(pck_path: str | Path, package_id: str, cdn_base_url: str, game_version: str, signing_private_key: str | Path | None = None) -> dict:
    package = Path(pck_path)
    if not package.is_file() or package.suffix.lower() != ".pck":
        raise ValueError("Content package must be an existing .pck file")
    if not _valid_package_id(package_id):
        raise ValueError("Package id must contain only ASCII letters, digits, '-' or '_'")
    if not _valid_https_base(cdn_base_url):
        raise ValueError("CDN base URL must be a valid HTTPS URL without credentials, query, or fragment")
    if not game_version.strip():
        raise ValueError("Game version is required")
    base = cdn_base_url.rstrip("/") + "/"
    manifest = {
        "schema_version": 1,
        "game_version": game_version.strip(),
        "packages": [{
            "id": package_id,
            "url": base + package.name,
            "path": f"user://game_data/{package_id}.pck",
            "size": package.stat().st_size,
            "sha256": _sha256(package),
        }],
    }
    return sign_manifest(manifest, signing_private_key) if signing_private_key else manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pck", required=True)
    parser.add_argument("--package-id", default="city-world")
    parser.add_argument("--cdn-base-url", required=True)
    parser.add_argument("--game-version", required=True)
    parser.add_argument("--signing-private-key", help="RSA >=3072-bit PEM private key; never commit this file")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    manifest = build_manifest(args.pck, args.package_id, args.cdn_base_url, args.game_version, args.signing_private_key)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(output)
    print(f"Manifest created: {output}")
    print(f"Package bytes: {manifest['packages'][0]['size']}")
    print(f"SHA-256: {manifest['packages'][0]['sha256']}")
    print("RSA-SHA256 signature: " + ("present" if "signature" in manifest else "NOT SIGNED"))
    print("Reminder: upload the PCK to the exact HTTPS URL before publishing this manifest.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
