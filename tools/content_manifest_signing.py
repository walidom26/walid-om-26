#!/usr/bin/env python3
"""RSA-SHA256 signing and verification for WISE CITY content manifests."""
from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


SIGNATURE_ALGORITHM = "rsa-pkcs1v15-sha256"


def canonical_manifest_bytes(manifest: dict[str, Any]) -> bytes:
    unsigned = dict(manifest)
    unsigned.pop("signature", None)
    return json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_manifest(manifest: dict[str, Any], private_key_path: str | Path) -> dict[str, Any]:
    key_data = Path(private_key_path).read_bytes()
    key = serialization.load_pem_private_key(key_data, password=None)
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 3072:
        raise ValueError("Content signing key must be RSA with at least 3072 bits")
    payload = canonical_manifest_bytes(manifest)
    signature = key.sign(payload, padding.PKCS1v15(), hashes.SHA256())
    signed = dict(manifest)
    signed["signature"] = {
        "algorithm": SIGNATURE_ALGORITHM,
        "encoding": "base64",
        "payload": base64.b64encode(payload).decode("ascii"),
        "value": base64.b64encode(signature).decode("ascii"),
    }
    return signed


def verify_manifest(manifest: dict[str, Any], public_key_path: str | Path) -> bool:
    signature_block = manifest.get("signature")
    if not isinstance(signature_block, dict):
        return False
    if signature_block.get("algorithm") != SIGNATURE_ALGORITHM or signature_block.get("encoding") != "base64":
        return False
    try:
        payload = base64.b64decode(str(signature_block.get("payload", "")), validate=True)
        if not payload or payload != canonical_manifest_bytes(manifest):
            return False
        signature = base64.b64decode(str(signature_block.get("value", "")), validate=True)
        key = serialization.load_pem_public_key(Path(public_key_path).read_bytes())
        if not isinstance(key, rsa.RSAPublicKey) or key.key_size < 3072:
            return False
        key.verify(signature, payload, padding.PKCS1v15(), hashes.SHA256())
        return True
    except Exception:
        return False
