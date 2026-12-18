#!/usr/bin/env python3
"""Fail-closed production configuration and optional live-service checks."""
from __future__ import annotations

import argparse
import json
import os
import re
from urllib.error import URLError
from urllib.request import Request, urlopen

from content_manifest_signing import verify_manifest


def fail(message: str) -> None:
    print(f"FAIL: {message}")
    raise SystemExit(1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-live", action="store_true", help="Probe API readiness, signed manifest and CDN byte ranges")
    args = parser.parse_args(argv)
    if os.getenv("APP_ENV", "").strip().lower() != "production":
        fail("APP_ENV must be production")
    if not os.getenv("DATABASE_URL", "").startswith(("postgresql://", "postgresql+psycopg://")):
        fail("DATABASE_URL must point to PostgreSQL")
    if not os.getenv("REDIS_URL", "").startswith(("redis://", "rediss://")):
        fail("REDIS_URL must point to shared Redis")
    jwt = os.getenv("JWT_SECRET", "")
    if len(jwt) < 32 or "CHANGE" in jwt.upper() or "REPLACE" in jwt.upper():
        fail("JWT_SECRET must be unique and at least 32 characters")
    game_token = os.getenv("WISE_CITY_GAME_SERVER_TOKEN", "")
    if len(game_token) < 32 or "CHANGE" in game_token.upper() or "REPLACE" in game_token.upper():
        fail("WISE_CITY_GAME_SERVER_TOKEN must be unique and at least 32 characters")
    for name in ("POSTGRES_PASSWORD", "REDIS_PASSWORD", "MINIO_ROOT_PASSWORD"):
        value = os.getenv(name, "")
        if len(value) < 32 or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            fail(f"{name} must contain at least 32 URL-safe characters")
    domain = os.getenv("DOMAIN", "")
    if not domain or "." not in domain or any(c in domain for c in "/ :"):
        fail("DOMAIN must be a public DNS name")
    api_base = os.getenv("PUBLIC_API_URL", f"https://api.{domain}").rstrip("/")
    manifest_url = os.getenv("CONTENT_MANIFEST_URL", "")
    if not api_base.startswith("https://"):
        fail("PUBLIC_API_URL must use HTTPS")
    if not manifest_url.startswith("https://"):
        fail("CONTENT_MANIFEST_URL must be a real HTTPS manifest URL")
    public_key = os.getenv("CONTENT_MANIFEST_PUBLIC_KEY_FILE", "")
    if not public_key or not os.path.isfile(public_key):
        fail("CONTENT_MANIFEST_PUBLIC_KEY_FILE must point to the pinned RSA public key PEM")
    print("PASS: production environment, PostgreSQL, shared Redis, JWT/game-server secrets, domain, HTTPS and pinned signing key.")
    if not args.check_live:
        print("NOTE: static checks do not prove public services are reachable.")
        return 0
    try:
        with urlopen(Request(api_base + "/ready"), timeout=8) as response:
            if response.status != 200:
                fail(f"API readiness returned HTTP {response.status}")
        print("PASS: API /ready")
        with urlopen(Request(manifest_url), timeout=15) as response:
            if response.status != 200:
                fail(f"Manifest returned HTTP {response.status}")
            manifest = json.loads(response.read().decode("utf-8"))
        packages = manifest.get("packages")
        if manifest.get("schema_version") != 1 or not isinstance(packages, list) or not packages:
            fail("Manifest schema or package list is invalid")
        if not verify_manifest(manifest, public_key):
            fail("Manifest RSA signature is missing or invalid; refusing unsigned content")
        print("PASS: manifest publisher signature verified")
        for package in packages:
            url = package.get("url", "")
            size = int(package.get("size", 0))
            digest = package.get("sha256", "")
            if not url.startswith("https://") or size <= 0 or not re.fullmatch(r"[0-9a-f]{64}", digest):
                fail("Package URL, size or SHA-256 is invalid")
            end = min(size - 1, 1023)
            request = Request(url, headers={"Range": f"bytes=0-{end}"})
            with urlopen(request, timeout=20) as response:
                if response.status != 206:
                    fail(f"CDN did not return HTTP 206 for {package.get('id', '?')}")
                if response.headers.get("Content-Range", "") != f"bytes 0-{end}/{size}":
                    fail(f"CDN Content-Range is incorrect for {package.get('id', '?')}")
                if len(response.read()) != end + 1:
                    fail(f"CDN returned an incorrect range length for {package.get('id', '?')}")
        print("PASS: HTTPS manifest and byte-range package delivery")
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        fail(f"Live deployment probe failed: {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
