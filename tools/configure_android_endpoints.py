#!/usr/bin/env python3
"""Inject public HTTPS service endpoints into project.godot for a deployment build."""
from __future__ import annotations

import os
import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1] / "project.godot"


def validate(name: str, value: str) -> str:
    value = value.strip().rstrip("/")
    if not value:
        return ""
    if not value.startswith("https://") or any(char.isspace() for char in value):
        raise SystemExit(f"{name} must be a public HTTPS URL")
    return value


def set_setting(source: str, key: str, value: str) -> str:
    line = f'{key}="{value}"'
    pattern = rf"(?m)^{re.escape(key)}=.*$"
    if re.search(pattern, source):
        return re.sub(pattern, lambda _: line, source, count=1)
    section = "[wise_city]"
    if section not in source:
        source = source.rstrip() + "\n\n" + section + "\n"
    section_start = source.index(section) + len(section)
    next_section = source.find("\n[", section_start)
    if next_section < 0:
        return source.rstrip() + "\n" + line + "\n"
    return source[:next_section].rstrip() + "\n" + line + "\n" + source[next_section:]


def main() -> int:
    api = validate("WISE_CITY_API_BASE_URL", os.getenv("WISE_CITY_API_BASE_URL", ""))
    manifest = validate("WISE_CITY_CONTENT_MANIFEST_URL", os.getenv("WISE_CITY_CONTENT_MANIFEST_URL", ""))
    source = PROJECT.read_text(encoding="utf-8")
    if api:
        source = set_setting(source, "api_base_url", api)
    if manifest:
        source = set_setting(source, "content_manifest_url", manifest)
    PROJECT.write_text(source, encoding="utf-8")
    if api:
        print("Configured HTTPS API endpoint.")
    else:
        print("WARNING: API endpoint remains unset; this is a development-compatible build.")
    if manifest:
        print("Configured HTTPS content manifest endpoint.")
    else:
        print("WARNING: content manifest remains unset; city assets stay embedded in APK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
