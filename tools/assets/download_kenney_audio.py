#!/usr/bin/env python3
"""Download and license-check Kenney's CC0 audio packs for WISE CITY RP."""
from __future__ import annotations

import hashlib
import io
import json
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "assets/audio/kenney"
USER_AGENT = "WISE-CITY-RP-CC0-audio-intake/1.0"
PACKS = [
    {
        "id": "ui-audio",
        "name": "Kenney UI Audio",
        "url": "https://github.com/Calinou/kenney-ui-audio/archive/refs/heads/master.zip",
        "source": "https://kenney.nl/assets/ui-audio",
        "minimum": 45,
    },
    {
        "id": "interface-sounds",
        "name": "Kenney Interface Sounds",
        "url": "https://github.com/Calinou/kenney-interface-sounds/archive/refs/heads/master.zip",
        "source": "https://kenney.nl/assets/interface-sounds",
        "minimum": 90,
    },
    {
        "id": "impact-sounds",
        "name": "Kenney Impact Sounds",
        "url": "https://kenney.nl/media/pages/assets/impact-sounds/87b4ddecda-1677589768/kenney_impact-sounds.zip",
        "source": "https://kenney.nl/assets/impact-sounds",
        "minimum": 115,
    },
    {
        "id": "sci-fi-sounds",
        "name": "Kenney Sci-Fi Sounds",
        "url": "https://kenney.nl/media/pages/assets/sci-fi-sounds/6b296f9ecf-1677589334/kenney_sci-fi-sounds.zip",
        "source": "https://kenney.nl/assets/sci-fi-sounds",
        "minimum": 55,
    },
    {
        "id": "digital-audio",
        "name": "Kenney Digital Audio",
        "url": "https://kenney.nl/media/pages/assets/digital-audio/216eac4753-1677590265/kenney_digital-audio.zip",
        "source": "https://kenney.nl/assets/digital-audio",
        "minimum": 45,
    },
]
AUDIO_SUFFIXES = {".ogg", ".wav", ".mp3"}


def fetch(url: str) -> bytes:
    """Fetch a real ZIP, retrying transient CDN/edge HTML responses safely."""
    last_error = ""
    for attempt in range(4):
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 " + USER_AGENT,
                "Accept": "application/zip, application/octet-stream;q=0.9, */*;q=0.5",
                "Referer": "https://kenney.nl/assets/",
                "Cache-Control": "no-cache",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                payload = response.read()
                status = getattr(response, "status", 200)
                content_type = response.headers.get("Content-Type", "unknown")
            if status < 200 or status >= 300:
                raise RuntimeError(f"HTTP {status}")
            if not payload or not zipfile.is_zipfile(io.BytesIO(payload)):
                raise RuntimeError(
                    f"server returned non-ZIP data (HTTP {status}, "
                    f"Content-Type {content_type}, {len(payload)} bytes)"
                )
            return payload
        except Exception as exc:
            last_error = str(exc)
            if attempt < 3:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"could not retrieve a valid ZIP after 4 attempts: {last_error}")


def license_text(archive: zipfile.ZipFile) -> str:
    candidates = [
        item for item in archive.infolist()
        if not item.is_dir() and "license" in Path(item.filename).name.lower()
    ]
    for item in candidates:
        try:
            text = archive.read(item).decode("utf-8", "replace")
        except (KeyError, RuntimeError, OSError):
            continue
        if "CC0" in text.upper() or "CREATIVE COMMONS ZERO" in text.upper():
            return text
    raise RuntimeError("Archive did not contain a readable CC0 license file")


def collect_pack(pack: dict) -> dict:
    destination = OUTPUT / pack["id"]
    destination.mkdir(parents=True, exist_ok=True)
    last_error = ""
    for attempt in range(3):
        try:
            payload = fetch(pack["url"])
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                license_body = license_text(archive)
                (destination / "LICENSE.txt").write_text(license_body, encoding="utf-8")
                audio_entries = [
                    item for item in archive.infolist()
                    if not item.is_dir() and Path(item.filename).suffix.lower() in AUDIO_SUFFIXES
                ]
                records = []
                for item in audio_entries:
                    member = PurePosixPath(item.filename)
                    if member.is_absolute() or ".." in member.parts or not member.parts or any(part.startswith(".") for part in member.parts):
                        continue
                    content = archive.read(item)
                    if len(content) < 128:
                        continue
                    target = destination.joinpath(*member.parts)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists() and target.stat().st_size == len(content):
                        current = hashlib.sha256(target.read_bytes()).hexdigest()
                        digest = hashlib.sha256(content).hexdigest()
                        if current == digest:
                            records.append({"file": target.relative_to(ROOT).as_posix(), "bytes": len(content), "sha256": digest})
                            continue
                    target.write_bytes(content)
                    records.append({"file": target.relative_to(ROOT).as_posix(), "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()})
                if len(records) < int(pack["minimum"]):
                    raise RuntimeError(f"Only {len(records)} audio files; expected at least {pack['minimum']}")
                return {
                    "id": pack["id"],
                    "name": pack["name"],
                    "source": pack["source"],
                    "license": "CC0-1.0",
                    "license_file_verified": True,
                    "license_file": (destination / "LICENSE.txt").relative_to(ROOT).as_posix(),
                    "archive_sha256": hashlib.sha256(payload).hexdigest(),
                    "audio_file_count": len(records),
                    "files": sorted(records, key=lambda item: item["file"]),
                }
        except Exception as exc:
            last_error = str(exc)
            time.sleep(attempt + 1)
    raise RuntimeError(f"{pack['id']} failed after 3 attempts: {last_error}")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    packs = [collect_pack(pack) for pack in PACKS]
    total = sum(pack["audio_file_count"] for pack in packs)
    if total < 350:
        raise SystemExit(f"Only {total} CC0 audio files downloaded; expected at least 350")
    manifest = {
        "schema": "wise-city-kenney-audio-v1",
        "license": "CC0-1.0",
        "source": "Kenney (kenney.nl)",
        "pack_count": len(packs),
        "audio_file_count": total,
        "packs": packs,
        "notes": [
            "Every archive must contain a readable CC0 license file before its audio is accepted.",
            "These are source audio assets; gameplay event routing and in-game mixing are validated separately.",
        ],
    }
    path = OUTPUT / "manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pack_count": len(packs), "audio_file_count": total, "packs": [{"id": p["id"], "audio_file_count": p["audio_file_count"]} for p in packs]}, indent=2))


if __name__ == "__main__":
    main()
