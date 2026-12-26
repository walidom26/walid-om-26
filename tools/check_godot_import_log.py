#!/usr/bin/env python3
"""Fail Android CI on Godot import errors except one artifact-verified legacy diagnostic."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

FATAL = re.compile(r"(?:ERROR:|SCRIPT ERROR:|Parse Error:|ERR_PARSE_ERROR|Error importing|KHR_mesh_quantization)")
KNOWN_LEGACY = 'ERROR: Condition "p_position > length" is true.'
REQUIRED_LEGACY_ARTIFACTS = (
    ".godot/imported/impact-glass-heavy-000-c65954b6.ogg-*.oggvorbisstr",
    ".godot/imported/fire_hydrant_aged_diff_1k.jpg-*.astc.ctex",
)


def inspect_import_log(log_text: str, project_root: Path) -> list[str]:
    failures: list[str] = []
    for line_number, line in enumerate(log_text.splitlines(), 1):
        if not FATAL.search(line):
            continue
        if line.strip() == KNOWN_LEGACY:
            continue
        failures.append(f"line {line_number}: {line.strip()}")

    if KNOWN_LEGACY in log_text:
        for pattern in REQUIRED_LEGACY_ARTIFACTS:
            if not any(project_root.glob(pattern)):
                failures.append(
                    f"allowlisted diagnostic requires imported artifact matching {pattern}"
                )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        log_text = args.log.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"FAIL: cannot read Godot import log: {exc}", file=sys.stderr)
        return 2

    failures = inspect_import_log(log_text, args.project_root.resolve())
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("PASS: Godot import log contains no unapproved import or script errors.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
