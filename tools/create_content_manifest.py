#!/usr/bin/env python3
"""Create a resumable, SHA-256 verified manifest for a large Godot content PCK.

The PCK is split into independent HTTPS release assets so no single asset
approaches GitHub Releases' per-asset size limit. The Android client downloads
and verifies each part, then reconstructs and mounts the original PCK.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
from pathlib import Path

CHUNK_BYTES_DEFAULT = 700 * 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_manifest(pck: Path, output_dir: Path, repository: str, release_tag: str,
                   game_version: str, signing_key: Path,
                   chunk_bytes: int = CHUNK_BYTES_DEFAULT) -> dict:
    if not pck.is_file() or pck.stat().st_size <= 0:
        raise ValueError(f"Content PCK is missing or empty: {pck}")
    if chunk_bytes <= 0 or chunk_bytes >= 2 * 1024 * 1024 * 1024:
        raise ValueError("Chunk size must be positive and below 2 GiB")
    output_dir.mkdir(parents=True, exist_ok=True)
    base_url = f"https://github.com/{repository}/releases/download/{release_tag}"
    chunks = []
    package_hash = hashlib.sha256()
    total_size = 0
    with pck.open("rb") as source:
        index = 0
        while True:
            name = f"wise-city-content-{index:03d}.part"
            destination = output_dir / name
            chunk_hash = hashlib.sha256()
            chunk_size = 0
            with destination.open("wb") as target:
                while chunk_size < chunk_bytes:
                    block = source.read(min(8 * 1024 * 1024, chunk_bytes - chunk_size))
                    if not block:
                        break
                    target.write(block)
                    chunk_hash.update(block)
                    package_hash.update(block)
                    chunk_size += len(block)
            if chunk_size == 0:
                destination.unlink(missing_ok=True)
                break
            chunks.append({
                "name": name,
                "url": f"{base_url}/{name}",
                "size": chunk_size,
                "sha256": chunk_hash.hexdigest(),
            })
            total_size += chunk_size
            index += 1
    if total_size != pck.stat().st_size or not chunks:
        raise RuntimeError("Content package split did not preserve the original PCK size")
    manifest = {
        "schema_version": 2,
        "game_version": game_version,
        "package_version": release_tag,
        "packages": [{
            "id": "world",
            "path": "user://game_data/world.pck",
            "size": total_size,
            "sha256": package_hash.hexdigest(),
            "chunks": chunks,
        }],
    }
    # Sign the exact compact UTF-8 JSON payload that the Godot client verifies.
    # Keep insertion order identical to the manifest object and reject missing
    # keys: publishing an unsigned manifest would be unusable by the fail-closed client.
    if not signing_key.is_file() or signing_key.stat().st_size <= 0:
        raise ValueError(f"Manifest signing private key is missing: {signing_key}")
    payload = json.dumps(manifest, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    signed = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", str(signing_key), "-binary"],
        input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if signed.returncode != 0 or not signed.stdout:
        raise RuntimeError(f"RSA manifest signing failed: {signed.stderr.decode(errors='replace')}")
    manifest["signature"] = {
        "algorithm": "rsa-pkcs1v15-sha256",
        "encoding": "base64",
        "payload": base64.b64encode(payload).decode("ascii"),
        "value": base64.b64encode(signed.stdout).decode("ascii"),
    }
    manifest_path = output_dir / "wise-city-content-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pck", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--release-tag", required=True)
    parser.add_argument("--game-version", required=True)
    parser.add_argument("--chunk-mib", type=int, default=700)
    parser.add_argument("--signing-key", required=True, type=Path)
    args = parser.parse_args()
    manifest = build_manifest(args.pck, args.output_dir, args.repository, args.release_tag,
                              args.game_version, args.signing_key, args.chunk_mib * 1024 * 1024)
    package = manifest["packages"][0]
    print(f"Package bytes: {package['size']}")
    print(f"Package SHA-256: {package['sha256']}")
    print(f"Chunks: {len(package['chunks'])}")
    print(f"Manifest: {args.output_dir / 'wise-city-content-manifest.json'}")


if __name__ == "__main__":
    main()
