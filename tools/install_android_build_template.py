#!/usr/bin/env python3
"""Safely install Godot's Android Gradle source template and version marker."""
from __future__ import annotations

import argparse
import io
from pathlib import Path, PurePosixPath
import zipfile


def _safe_members(archive: zipfile.ZipFile):
    for info in archive.infolist():
        name = info.filename.replace("\\", "/")
        path = PurePosixPath(name)
        if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
            raise SystemExit(f"Unsafe path in Android template archive: {info.filename}")
        if info.is_dir():
            continue
        yield info, path


def install(template_archive: Path, build_dir: Path, version: str) -> None:
    if not version or any(ch.isspace() for ch in version):
        raise SystemExit("A non-empty Godot template version identifier is required.")
    with zipfile.ZipFile(template_archive) as outer:
        candidates = [info for info in outer.infolist()
                      if PurePosixPath(info.filename).name == "android_source.zip"]
        if len(candidates) != 1:
            raise SystemExit(
                f"Expected exactly one android_source.zip in {template_archive}; found {len(candidates)}."
            )
        source_bytes = outer.read(candidates[0])

    build_dir = build_dir.resolve()
    project_android_dir = build_dir.parent
    build_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(source_bytes)) as source:
        for info, relative in _safe_members(source):
            destination = (build_dir / Path(*relative.parts)).resolve()
            if destination != build_dir and build_dir not in destination.parents:
                raise SystemExit(f"Android template path escapes build directory: {info.filename}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(source.read(info))

    if not (build_dir / "gradlew").is_file():
        raise SystemExit("Android source template did not provide android/build/gradlew.")
    (build_dir / ".gdignore").write_text("", encoding="utf-8")
    (project_android_dir / ".build_version").write_text(version + "\\n", encoding="utf-8")
    print(f"Installed Android Gradle template; android/.build_version={version}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("template_archive", type=Path)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    install(args.template_archive, args.build_dir, args.version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
