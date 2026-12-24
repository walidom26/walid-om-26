#!/usr/bin/env python3
"""Fail CI when any Godot .import sidecar points to a missing imported artifact."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEST_FILES_RE = re.compile(r"(?m)^dest_files\s*=\s*\[(.*?)\]", re.DOTALL)
RES_PATH_RE = re.compile(r'"(res://[^"]+)"')


def audit_imports(root: Path, imported_dir: Path) -> dict:
    sidecars = sorted(path for path in root.rglob("*.import")
                      if ".git" not in path.parts and ".godot" not in path.parts)
    checked = []
    failures = []
    for sidecar in sidecars:
        source = sidecar.with_suffix("")
        if not source.is_file():
            failures.append({"sidecar": str(sidecar.relative_to(root)),
                             "error": "source asset is missing"})
            continue
        try:
            text = sidecar.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            failures.append({"sidecar": str(sidecar.relative_to(root)), "error": f"cannot read: {exc}"})
            continue
        match = DEST_FILES_RE.search(text)
        if not match:
            failures.append({"sidecar": str(sidecar.relative_to(root)), "error": "missing [deps] dest_files"})
            continue
        destinations = RES_PATH_RE.findall(match.group(1))
        if not destinations:
            failures.append({"sidecar": str(sidecar.relative_to(root)), "error": "dest_files is empty"})
            continue
        for resource_path in destinations:
            relative = resource_path.removeprefix("res://")
            candidate = (root / relative).resolve()
            expected_root = imported_dir.resolve()
            if not candidate.is_relative_to(expected_root):
                failures.append({"sidecar": str(sidecar.relative_to(root)),
                                 "artifact": resource_path, "error": "destination is outside .godot/imported"})
                continue
            if not candidate.is_file() or candidate.stat().st_size == 0:
                failures.append({"sidecar": str(sidecar.relative_to(root)),
                                 "artifact": resource_path, "error": "missing or empty imported artifact"})
                continue
            checked.append({"sidecar": str(sidecar.relative_to(root)),
                            "source_exists": source.is_file(), "artifact": resource_path,
                            "bytes": candidate.stat().st_size})
    return {
        "sidecar_count": len(sidecars),
        "verified_artifact_count": len(checked),
        "failure_count": len(failures),
        "verified": checked,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--imported-dir", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()
    root = args.root.resolve()
    imported_dir = (args.imported_dir or root / ".godot" / "imported").resolve()
    report = audit_imports(root, imported_dir)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Godot import audit: {report['sidecar_count']} sidecars, "
          f"{report['verified_artifact_count']} verified artifacts, "
          f"{report['failure_count']} failures.")
    for failure in report["failures"][:100]:
        print(f"FAIL: {failure['sidecar']}: {failure.get('artifact', '')} {failure['error']}")
    if not report["sidecar_count"]:
        print("FAIL: no Godot import sidecars were found; project import may not have run.")
        return 1
    return 1 if report["failure_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
