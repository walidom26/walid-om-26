#!/usr/bin/env python3
"""Prefer Google's Maven Central mirror for generated Godot Android Gradle projects.

The mirror is a read-through replica of Maven Central. Keep mavenCentral() as
fallback so artifacts not mirrored by Google remain resolvable.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MIRROR_URL = "https://maven-central.storage-download.googleapis.com/maven2/"
MIRROR_LINE = f'maven {{ url "{MIRROR_URL}" }}'
REPOSITORY_CALL = re.compile(r"(?m)^(?P<indent>[ \t]*)mavenCentral\(\)[ \t]*$")


def configure_gradle_mirror(root: Path) -> int:
    if not root.is_dir():
        raise FileNotFoundError(f"Gradle template directory does not exist: {root}")
    changed = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in {".gradle", ".kts"}:
            continue
        original = path.read_text(encoding="utf-8")
        if "mavenCentral()" not in original or MIRROR_URL in original:
            continue

        def replace(match: re.Match[str]) -> str:
            indent = match.group("indent")
            return f'{indent}{MIRROR_LINE}\n{indent}mavenCentral()'

        updated, count = REPOSITORY_CALL.subn(replace, original)
        if count:
            path.write_text(updated, encoding="utf-8")
            changed += count
    if changed == 0:
        already_configured = any(
            path.is_file() and path.suffix in {".gradle", ".kts"}
            and MIRROR_URL in path.read_text(encoding="utf-8")
            for path in root.rglob("*")
        )
        if not already_configured:
            raise RuntimeError(f"No mavenCentral() repositories found under {root}")
    return changed


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("android/build")
    try:
        count = configure_gradle_mirror(target)
    except (OSError, RuntimeError) as exc:
        print(f"Gradle Maven mirror configuration failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
    print(f"Configured Google Maven Central mirror in {count} Gradle repository block(s).")
