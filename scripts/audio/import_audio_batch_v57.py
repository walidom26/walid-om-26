#!/usr/bin/env python3
"""Import selected, CC0-verified OpenGameArt packs; deduplicate by SHA-256."""
# V57 is intentionally restricted to non-retro, CC0-audited packs.
from __future__ import annotations
import hashlib, json, pathlib, shutil, subprocess

ROOT = pathlib.Path("assets/audio/library")
DEST = ROOT / "opengameart-v57"
SOURCE = pathlib.Path("/tmp/open-game-sfx-index")
EXTS = {".ogg", ".oga", ".wav", ".flac", ".aiff", ".aif", ".mp3"}
PACKS = {
    "oga-rpg-pack": {
        "author": "artisticdude", "expected": 96,
        "url": "https://opengameart.org/content/rpg-sound-pack"
    },
    "oga-gui-lokif": {
        "author": "LokiF", "expected": 13,
        "url": "https://opengameart.org/content/gui-sound-effects"
    },
    "oga-hits-punches": {
        "author": "qubodup", "expected": 37,
        "url": "https://opengameart.org/content/37-hitspunches"
    },
    "oga-levelup-powerup": {
        "author": "wobbleboxx", "expected": 13,
        "url": "https://opengameart.org/content/level-up-power-up-coin-get-13-sounds"
    },
    "oga-zombies": {
        "author": "artisticdude", "expected": 24,
        "url": "https://opengameart.org/content/zombies-sound-pack"
    },
    "oga-footsteps": {
        "author": "TinyWorlds", "expected": 8,
        "url": "https://opengameart.org/content/different-steps-on-wood-stone-leaves-gravel-and-mud"
    },
    "oga-battle": {
        "author": "Ogrebane", "expected": 4,
        "url": "https://opengameart.org/content/battle-sound-effects"
    },
}

def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def safe_relative(path: pathlib.Path) -> pathlib.PurePosixPath:
    rel = pathlib.PurePosixPath(path.as_posix())
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("Unsafe source path: " + str(path))
    return rel

ROOT.mkdir(parents=True, exist_ok=True)
DEST.mkdir(parents=True, exist_ok=True)
old_manifest_path = ROOT / "audio_manifest_v56.json"
known_hashes = set()
if old_manifest_path.exists():
    old = json.loads(old_manifest_path.read_text(encoding="utf-8"))
    known_hashes.update(x.get("sha256") for x in old.get("files", []) if x.get("sha256"))

if SOURCE.exists():
    shutil.rmtree(SOURCE)
subprocess.run(["git", "clone", "--depth", "1",
                "https://github.com/Mcamento8/open-game-sfx-index.git",
                str(SOURCE)], check=True)
subprocess.run(["git", "-C", str(SOURCE), "lfs", "pull"], check=False)

audio_root = SOURCE / "audio"
if not audio_root.is_dir():
    raise SystemExit("Upstream audio/ directory missing; refusing an empty import.")

records, pack_results = [], []
for pack, meta in PACKS.items():
    src_dir = audio_root / pack
    if not src_dir.is_dir():
        pack_results.append({"name": pack, "status": "missing_source_directory", "imported": 0})
        continue
    imported, duplicate, seen_in_pack = 0, 0, set()
    for source in sorted(src_dir.rglob("*")):
        if not source.is_file() or source.suffix.lower() not in EXTS:
            continue
        rel = safe_relative(source.relative_to(audio_root))
        digest = sha256(source)
        if digest in known_hashes or digest in seen_in_pack:
            duplicate += 1
            continue
        target = DEST.joinpath(*rel.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        size = target.stat().st_size
        if size < 128:
            target.unlink(missing_ok=True)
            continue
        records.append({
            "path": target.as_posix(), "bytes": size, "sha256": digest,
            "source": "OpenGameArt.org", "source_pack": pack,
            "creator": meta["author"], "source_url": meta["url"],
            "license": "CC0-1.0"
        })
        known_hashes.add(digest)
        seen_in_pack.add(digest)
        imported += 1
    pack_results.append({
        "name": pack, "creator": meta["author"], "source_url": meta["url"],
        "expected_upstream_count": meta["expected"],
        "new_unique_files": imported, "duplicates_skipped": duplicate,
        "status": "imported" if imported else "no_new_unique_files"
    })

(DEST / "SOURCES_CC0.txt").write_text(
    "Selected OpenGameArt packs mirrored from Mcamento8/open-game-sfx-index.\n"
    "Only the seven listed CC0-verified packs are imported; the 8-bit retro pack is intentionally excluded.\n"
    "All included audio is CC0 1.0 according to the upstream source audit.\n"
    "Upstream provenance and creator credits are recorded in audio_manifest_v57.json.\n"
    "Index: https://github.com/Mcamento8/open-game-sfx-index\n"
    "License evidence: https://github.com/Mcamento8/open-game-sfx-index/blob/main/ATTRIBUTION.md\n",
    encoding="utf-8"
)
manifest = {
    "schema": "wise-city-audio-library-v57",
    "status": "imported_by_github_actions",
    "source_repository": "https://github.com/Mcamento8/open-game-sfx-index",
    "license": "CC0-1.0",
    "new_unique_audio_files": len(records),
    "packs": pack_results,
    "files": records
}
(ROOT / "audio_manifest_v57.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print("V57 imported " + str(len(records)) + " new unique audio files.")
for item in pack_results:
    print(item["name"] + ": " + str(item.get("new_unique_files", 0)) +
          " new; " + str(item.get("duplicates_skipped", 0)) + " duplicates skipped")
if len(records) < 20:
    raise SystemExit("Too few new unique files; refusing to report a successful batch.")
