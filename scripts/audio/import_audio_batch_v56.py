#!/usr/bin/env python3
"""Import a curated CC0 audio library batch for WISE CITY RP."""
from __future__ import annotations
import hashlib, io, json, pathlib, shutil, subprocess, urllib.request, zipfile

ROOT = pathlib.Path("assets/audio/library")
AUDIO_EXTS = {".ogg", ".wav", ".mp3", ".flac", ".aiff", ".aif"}

def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "WISE-CITY-RP-Audio-Importer/1.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        if r.status != 200:
            raise RuntimeError("HTTP " + str(r.status) + ": " + url)
        data = r.read()
    if len(data) < 256:
        raise RuntimeError("Downloaded file is unexpectedly small: " + url)
    return data

def digest(path: pathlib.Path) -> dict:
    raw = path.read_bytes()
    return {"path": path.as_posix(), "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}

ROOT.mkdir(parents=True, exist_ok=True)
records = []
duplicates = []
seen_hashes: dict[str, str] = {}
# Public mirror of Kenney Interface Sounds + UI Audio, CC0-1.0.
mirror = pathlib.Path("/tmp/wise-city-audio-mirror")
if mirror.exists():
    shutil.rmtree(mirror)
subprocess.run(["git", "clone", "--depth", "1", "https://github.com/GeorgeQLe/assets-sfx-ui.git", str(mirror)], check=True)
src_assets = mirror / "assets" / "kenney"
dst_assets = ROOT / "kenney"
if not src_assets.exists():
    raise RuntimeError("Expected Kenney audio directory is missing from the public mirror.")
for source in src_assets.rglob("*"):
    if not source.is_file() or source.suffix.lower() not in AUDIO_EXTS:
        continue
    rel = source.relative_to(src_assets)
    target = dst_assets / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    item = digest(target)
    sha = item["sha256"]
    if sha in seen_hashes:
        target.unlink(missing_ok=True)
        duplicates.append({"path": target.as_posix(), "duplicate_of": seen_hashes[sha], "sha256": sha, "source_pack": "kenney"})
        continue
    seen_hashes[sha] = item["path"]
    item.update({"source": "Kenney", "source_pack": rel.parts[0] if len(rel.parts) > 1 else "kenney-ui", "license": "CC0-1.0"})
    records.append(item)
license_src = mirror / "LICENSES"
if license_src.exists():
    shutil.copytree(license_src, ROOT / "kenney" / "LICENSES", dirs_exist_ok=True)
(ROOT / "kenney" / "SOURCE.txt").write_text(
    "Source mirror: https://github.com/GeorgeQLe/assets-sfx-ui\n"
    "Original creator: Kenney (kenney.nl)\n"
    "Source packs: Interface Sounds and UI Audio\nLicense: CC0-1.0\n",
    encoding="utf-8")

# Additional soundbanks with CC0 labels on each bank page.
BANKS = [
    ("foley-weather-environment", "https://www.instrictlogic.com/soundbank/pack.php?bank=2dbd2ff076b2fc2313d680b1", 100),
    ("everyday-foley-mechanical", "https://www.instrictlogic.com/soundbank/pack.php?bank=03d5f8b05977d92717018de6", 100),
    ("interface-clicks-notifications", "https://www.instrictlogic.com/soundbank/pack.php?bank=26bde112da8be128d936170f", 100),
    ("material-impacts-footsteps", "https://www.instrictlogic.com/soundbank/pack.php?bank=2362a2f7a55426bf0677c3ff", 128),
    ("rpg-foley-equipment-doors", "https://www.instrictlogic.com/soundbank/pack.php?bank=35e3d0a12f79738734322ecb", 49),
]
bank_results = []
for bank_name, bank_url, expected_count in BANKS:
    bank_dir = ROOT / "instrictlogic" / bank_name
    bank_dir.mkdir(parents=True, exist_ok=True)
    try:
        archive = fetch(bank_url)
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            imported = 0
            duplicates_skipped = 0
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = pathlib.PurePosixPath(info.filename)
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                if rel.suffix.lower() not in AUDIO_EXTS:
                    if rel.suffix.lower() in {".txt", ".md", ".license"}:
                        out = bank_dir.joinpath(*rel.parts)
                        out.parent.mkdir(parents=True, exist_ok=True)
                        out.write_bytes(zf.read(info))
                    continue
                out = bank_dir.joinpath(*rel.parts)
                out.parent.mkdir(parents=True, exist_ok=True)
                raw = zf.read(info)
                if len(raw) < 128:
                    continue
                sha = hashlib.sha256(raw).hexdigest()
                if sha in seen_hashes:
                    out.unlink(missing_ok=True)
                    duplicates.append({"path": out.as_posix(), "duplicate_of": seen_hashes[sha], "sha256": sha, "source_pack": bank_name})
                    duplicates_skipped += 1
                    continue
                out.write_bytes(raw)
                item = digest(out)
                seen_hashes[sha] = item["path"]
                item.update({"source": "InstrictLogic soundbank", "source_pack": bank_name, "source_url": bank_url, "license": "CC0-1.0"})
                records.append(item)
                imported += 1
        (bank_dir / "SOURCE_LICENSE.txt").write_text(
            "Soundbank: " + bank_name + "\nSource: " + bank_url + "\nLicense: CC0-1.0 as stated on the source bank page.\n",
            encoding="utf-8")
        bank_results.append({
            "name": bank_name,
            "expected_audio_files": expected_count,
            "downloaded_audio_files": imported,
            "duplicate_audio_files_skipped": duplicates_skipped,
            "status": "deduplicated" if duplicates_skipped and not imported else ("downloaded_with_deduplication" if duplicates_skipped else "downloaded"),
        })
    except Exception as exc:
        # Source hosts may rate-limit or temporarily block archive downloads.
        # Reuse the already-verified repository assets instead of discarding a
        # complete bank; checkout must hydrate Git LFS before this fallback.
        existing_audio = sorted(
            p for p in bank_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS
        )
        retained = 0
        duplicates_skipped = 0
        for out in existing_audio:
            raw = out.read_bytes()
            if len(raw) < 128:
                continue
            sha = hashlib.sha256(raw).hexdigest()
            if sha in seen_hashes:
                duplicates.append({
                    "path": out.as_posix(),
                    "duplicate_of": seen_hashes[sha],
                    "sha256": sha,
                    "source_pack": bank_name,
                })
                out.unlink(missing_ok=True)
                duplicates_skipped += 1
                continue
            seen_hashes[sha] = out.as_posix()
            item = digest(out)
            item.update({
                "source": "InstrictLogic soundbank",
                "source_pack": bank_name,
                "source_url": bank_url,
                "license": "CC0-1.0",
            })
            records.append(item)
            retained += 1
        fallback_status = (
            "deduplicated_existing_after_source_error"
            if duplicates_skipped and not retained
            else ("retained_existing_after_source_error" if retained else "failed")
        )
        bank_results.append({
            "name": bank_name,
            "expected_audio_files": expected_count,
            "downloaded_audio_files": retained,
            "duplicate_audio_files_skipped": duplicates_skipped,
            "status": fallback_status,
            "error": str(exc)[:500],
        })
        print(
            "WARNING: " + bank_name + " source unavailable; reused "
            + str(retained) + " existing files and removed "
            + str(duplicates_skipped) + " duplicates: " + str(exc)
        )

manifest = {
    "schema": "wise-city-audio-library-v56",
    "status": "imported_with_sha256_deduplication",
    "downloaded_file_count": len(records),
    "duplicate_file_count": len(duplicates),
    "deduplication_policy": "Keep the first byte-identical asset (Kenney is imported first); remove later copies.",
    "duplicates": duplicates,
    "additional_soundbanks": bank_results,
    "source_packs": [
        {"name": "Kenney Interface Sounds", "source": "https://kenney.nl/assets/interface-sounds", "mirror": "https://github.com/GeorgeQLe/assets-sfx-ui", "license": "CC0-1.0"},
        {"name": "Kenney UI Audio", "source": "https://kenney.nl/assets/ui-audio", "mirror": "https://github.com/GeorgeQLe/assets-sfx-ui", "license": "CC0-1.0"},
        *[{"name": n, "source": u, "expected_audio_files": c, "license": "CC0-1.0"} for n, u, c in BANKS],
    ],
    "files": records,
}
(ROOT / "audio_manifest_v56.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Imported " + str(len(records)) + " audio files.")
if len(records) < 250:
    raise SystemExit("Audio batch unexpectedly small; refusing to report success.")
