#!/usr/bin/env python3
"""Pin the per-build content verification public key into the Godot project."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: pin_content_manifest_key.py PUBLIC_KEY_PEM")
    public_key = Path(sys.argv[1]).read_text(encoding="utf-8").strip()
    if not public_key.startswith("-----BEGIN PUBLIC KEY-----") or "-----END PUBLIC KEY-----" not in public_key:
        raise SystemExit("The generated content verification key is not a valid SubjectPublicKeyInfo PEM.")
    project = Path("project.godot")
    source = project.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'(?m)^content_manifest_public_key_pem=".*"$',
        "content_manifest_public_key_pem=" + json.dumps(public_key),
        source,
    )
    if count != 1:
        raise SystemExit(f"Expected exactly one content_manifest_public_key_pem setting, found {count}.")
    project.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
