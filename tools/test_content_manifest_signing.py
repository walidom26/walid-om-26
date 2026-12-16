from __future__ import annotations

import base64
import json
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from content_manifest_signing import canonical_manifest_bytes, sign_manifest, verify_manifest


class ContentManifestSigningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.private_path = self.root / "private.pem"
        self.public_path = self.root / "public.pem"
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        self.private_path.write_bytes(key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ))
        self.public_path.write_bytes(key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ))

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_valid_manifest_signature_verifies(self) -> None:
        manifest = {"schema_version": 1, "game_version": "0.64.0", "packages": [{"id": "city-world", "size": 10, "sha256": "a" * 64}]}
        signed = sign_manifest(manifest, self.private_path)
        payload = base64.b64decode(signed["signature"]["payload"], validate=True)
        self.assertEqual(payload, canonical_manifest_bytes(manifest))
        self.assertEqual(json.loads(payload), manifest)
        self.assertTrue(verify_manifest(signed, self.public_path))

    def test_tampered_manifest_is_rejected(self) -> None:
        manifest = {"schema_version": 1, "game_version": "0.64.0", "packages": [{"id": "city-world", "size": 10, "sha256": "a" * 64}]}
        signed = sign_manifest(manifest, self.private_path)
        signed["packages"][0]["size"] = 11
        self.assertFalse(verify_manifest(signed, self.public_path))

    def test_tampered_signed_payload_is_rejected(self) -> None:
        manifest = {"schema_version": 1, "game_version": "0.64.0"}
        signed = sign_manifest(manifest, self.private_path)
        signed["signature"]["payload"] = base64.b64encode(b'{"schema_version":1}').decode("ascii")
        self.assertFalse(verify_manifest(signed, self.public_path))

    def test_missing_or_wrong_signature_is_rejected(self) -> None:
        self.assertFalse(verify_manifest({"schema_version": 1}, self.public_path))
        manifest = sign_manifest({"schema_version": 1}, self.private_path)
        manifest["signature"]["algorithm"] = "sha256-only"
        self.assertFalse(verify_manifest(manifest, self.public_path))


if __name__ == "__main__":
    unittest.main()
