#!/usr/bin/env python3
"""Inventory project assets without treating Godot sidecars as unique assets.

Usage:
  python tools/audit_assets.py --root . --out build/asset-audit

Only Python's standard library is required. The script does not modify source assets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ASSET_TYPES = {
    ".glb": "mesh", ".gltf": "mesh", ".fbx": "mesh", ".obj": "mesh",
    ".dae": "mesh", ".blend": "source_3d",
    ".png": "texture_or_image", ".jpg": "texture_or_image",
    ".jpeg": "texture_or_image", ".webp": "texture_or_image",
    ".tga": "texture_or_image", ".exr": "texture_or_image",
    ".hdr": "texture_or_image",
    ".tres": "godot_resource", ".res": "godot_resource",
    ".material": "material", ".shader": "shader",
    ".gdshader": "shader", ".anim": "animation", ".glb": "mesh",
    ".wav": "audio", ".ogg": "audio", ".mp3": "audio",
    ".ttf": "font", ".otf": "font",
}
SKIP_DIRS = {".git", ".godot", ".import", "__pycache__", ".venv", "venv", "node_modules"}
SIDECAR_SUFFIXES = {".import", ".uid"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def is_lfs_pointer(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            head = stream.read(160)
        return head.startswith(b"version https://git-lfs.github.com/spec/v1")
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path, default=Path("build/asset-audit"))
    args = parser.parse_args()
    root = args.root.resolve()
    out = args.out.resolve()
    if not root.is_dir():
        parser.error(f"project root does not exist: {root}")

    records = []
    duplicates: dict[str, list[str]] = defaultdict(list)
    skipped_sidecars = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.suffix.lower() in SIDECAR_SUFFIXES:
            skipped_sidecars += 1
            continue
        category = ASSET_TYPES.get(path.suffix.lower())
        if not category:
            continue
        try:
            size = path.stat().st_size
            lfs_pointer = is_lfs_pointer(path)
            digest = sha256_file(path) if not lfs_pointer else None
        except OSError as exc:
            records.append({"path": rel.as_posix(), "error": str(exc)})
            continue
        record = {
            "path": rel.as_posix(),
            "type": category,
            "extension": path.suffix.lower(),
            "bytes": size,
            "sha256": digest,
            "git_lfs_pointer": lfs_pointer,
        }
        records.append(record)
        if digest:
            duplicates[digest].append(rel.as_posix())

    duplicate_groups = [
        {"sha256": digest, "paths": paths}
        for digest, paths in sorted(duplicates.items())
        if len(paths) > 1
    ]
    counts = defaultdict(int)
    bytes_by_type = defaultdict(int)
    for record in records:
        if "type" in record:
            counts[record["type"]] += 1
            bytes_by_type[record["type"]] += record["bytes"]

    license_files = []
    for path in root.rglob("*"):
        if path.is_file() and not any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            name = path.name.lower()
            if name.startswith(("license", "licence", "copying", "third_party")):
                license_files.append(path.relative_to(root).as_posix())

    report = {
        "project_root": str(root),
        "asset_file_count": len(records),
        "counts_by_type": dict(sorted(counts.items())),
        "bytes_by_type": dict(sorted(bytes_by_type.items())),
        "duplicate_content_groups": duplicate_groups,
        "duplicate_group_count": len(duplicate_groups),
        "godot_sidecars_excluded": skipped_sidecars,
        "license_documents_found": sorted(license_files),
        "assets": records,
        "limitations": [
            "Equal file hashes detect byte-identical duplicates, not visually similar meshes or textures.",
            "Godot .import and .uid sidecars are excluded from unique asset counts.",
            "Git LFS pointer files are listed but are not hashed as if they were the real asset.",
            "A licence document's presence does not prove that every asset is licensed; maintain per-pack provenance.",
        ],
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "asset_inventory.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    summary = [
        "# Asset inventory summary",
        "",
        f"- Unique asset files indexed: {len(records)}",
        f"- Byte-identical duplicate groups: {len(duplicate_groups)}",
        f"- Godot sidecars excluded: {skipped_sidecars}",
        "",
        "| Type | Files | Total MiB |",
        "|---|---:|---:|",
    ]
    for kind, count in sorted(counts.items()):
        mib = bytes_by_type[kind] / (1024 * 1024)
        summary.append(f"| {kind} | {count} | {mib:.2f} |")
    summary += ["", "## Duplicate groups", ""]
    if duplicate_groups:
        for group in duplicate_groups:
            summary.append(f"- `{group['sha256'][:12]}`: " + ", ".join(f"`{p}`" for p in group["paths"]))
    else:
        summary.append("No byte-identical duplicate groups found.")
    summary += ["", "See `asset_inventory.json` for per-file details and limitations.", ""]
    (out / "asset_inventory.md").write_text("\n".join(summary), encoding="utf-8")
    print(f"Indexed {len(records)} asset files; found {len(duplicate_groups)} byte-identical duplicate groups.")
    print(f"Reports: {out / 'asset_inventory.json'} and {out / 'asset_inventory.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
