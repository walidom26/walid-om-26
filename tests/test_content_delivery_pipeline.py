#!/usr/bin/env python3
"""Regression tests for the compact Android launcher and in-app world delivery."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("create_content_manifest", ROOT / "tools/create_content_manifest.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ContentDeliveryPipelineTests(unittest.TestCase):
    def test_manifest_builder_splits_pck_and_preserves_exact_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "world.pck"
            original = bytes((index * 31) % 251 for index in range(2 * 1024 * 1024 + 137))
            source.write_bytes(original)
            output = root / "release"
            manifest = MODULE.build_manifest(
                source, output, "walidom26/wise-city-2027", "content-v-test", "0.63.0", 1024 * 1024
            )
            package = manifest["packages"][0]
            self.assertEqual(manifest["schema_version"], 2)
            self.assertEqual(package["size"], len(original))
            self.assertEqual(package["sha256"], hashlib.sha256(original).hexdigest())
            self.assertEqual(len(package["chunks"]), 3)
            rebuilt = b"".join((output / chunk["name"]).read_bytes() for chunk in package["chunks"])
            self.assertEqual(rebuilt, original)
            for chunk in package["chunks"]:
                payload = (output / chunk["name"]).read_bytes()
                self.assertEqual(chunk["size"], len(payload))
                self.assertEqual(chunk["sha256"], hashlib.sha256(payload).hexdigest())
                self.assertTrue(chunk["url"].startswith("https://github.com/"))

    def test_content_manifest_is_signed_and_signature_matches_pinned_public_key(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            private_key = root / "private.pem"
            public_key = root / "public.pem"
            subprocess.run(
                ["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(private_key)],
                check=True, capture_output=True,
            )
            subprocess.run(
                ["openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key)],
                check=True, capture_output=True,
            )
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps({
                "schema_version": 2,
                "game_version": "test",
                "package_version": "content-test",
                "packages": [{"id": "world", "size": 4, "sha256": "a" * 64, "path": "user://game_data/world.pck", "chunks": []}],
            }), encoding="utf-8")
            MODULE.sign_manifest(manifest_path, private_key)
            signed = json.loads(manifest_path.read_text(encoding="utf-8"))
            signature = signed.pop("signature")
            payload = base64.b64decode(signature["payload"], validate=True)
            self.assertEqual(json.loads(payload), signed)
            self.assertEqual(signature["algorithm"], "rsa-pkcs1v15-sha256")
            self.assertEqual(signature["encoding"], "base64")
            signature_path = root / "signature.bin"
            signature_path.write_bytes(base64.b64decode(signature["value"], validate=True))
            verified = subprocess.run(
                ["openssl", "dgst", "-sha256", "-verify", str(public_key), "-signature", str(signature_path)],
                input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
            )
            self.assertIn(b"Verified OK", verified.stdout)

    def test_launcher_and_full_world_use_separate_android_presets(self):
        presets = (ROOT / "export_presets.cfg").read_text(encoding="utf-8")
        launcher = presets.split("[preset.0]", 1)[1].split("[preset.0.options]", 1)[0]
        content = presets.split("[preset.1]", 1)[1].split("[preset.1.options]", 1)[0]
        self.assertIn('name="Android"', launcher)
        self.assertIn('export_filter="all_resources"', launcher)
        self.assertIn("assets/models/**", launcher)
        self.assertIn("*.glb", launcher)
        self.assertIn("scenes/main.tscn", launcher)
        self.assertIn('name="Android Content"', content)
        self.assertIn('export_filter="all_resources"', content)
        self.assertNotIn("assets/models/**", content)

    def test_bootstrap_requires_and_downloads_manifest_before_loading_city(self):
        bootstrap = (ROOT / "scripts/bootstrap.gd").read_text(encoding="utf-8")
        self.assertIn("ContentPackages.manifest_url", bootstrap)
        self.assertIn("await ContentPackages.load_manifest()", bootstrap)
        self.assertIn("await ContentPackages.download_package(package_id)", bootstrap)
        self.assertIn("ContentPackages.mount_verified_package", bootstrap)
        self.assertIn('change_scene_to_file("res://scenes/main.tscn")', bootstrap)
        self.assertNotIn("سيتم تشغيل ملفات الإصدار المضمنة", bootstrap)

    def test_downloader_has_stable_release_url_chunk_resume_and_sha_verification(self):
        downloader = (ROOT / "scripts/systems/content_package_downloader.gd").read_text(encoding="utf-8")
        self.assertIn("releases/latest/download/wise-city-content-manifest.json", downloader)
        self.assertIn("https://github.com/walidom26/walid-om-26/releases/latest/download/wise-city-content-manifest.json", downloader)
        self.assertNotIn("github.com/walidom26/wise-city-2027/", downloader)
        self.assertIn('schema_version', downloader)
        self.assertIn("raw_chunks", downloader)
        self.assertIn("_download_chunked_package", downloader)
        self.assertIn("_request_chunk", downloader)
        self.assertIn("_sha256_file_range", downloader)
        self.assertIn("content-range:", downloader)
        self.assertIn("Range: bytes=", downloader)
        self.assertIn("_sha256_file", downloader)
        self.assertIn("ProjectSettings.load_resource_pack", downloader)
        self.assertIn("MANIFEST_CACHE_PATH", downloader)
        self.assertIn("FileAccess.get_file_as_string(MANIFEST_CACHE_PATH)", downloader)
        self.assertIn('ProjectSettings.get_setting("application/config/version"', downloader)
        project = (ROOT / "project.godot").read_text(encoding="utf-8")
        self.assertIn('config/version="0.63.0"', project)
        self.assertIn('version/name="0.63.0"', (ROOT / "export_presets.cfg").read_text(encoding="utf-8"))

    def test_android_workflow_exports_compact_apk_and_publishes_release_only_from_main(self):
        workflow = (ROOT / ".github/workflows/android-build.yml").read_text(encoding="utf-8")
        self.assertIn('contents: write', workflow)
        self.assertIn('--export-pack "Android Content"', workflow)
        self.assertIn("tools/create_content_manifest.py", workflow)
        self.assertIn("--chunk-mib 700", workflow)
        self.assertIn("350 MiB delivery ceiling", workflow)
        self.assertIn("gh release create", workflow)
        self.assertIn("wise_city_rp.apk", workflow)
        self.assertIn("needs: [build, test]", workflow)
        self.assertIn("actions/download-artifact@v4", workflow)
        self.assertIn("wise-city-compact-launcher-apk", workflow)
        self.assertIn("github.event_name == 'push' && github.ref == 'refs/heads/main'", workflow)
        self.assertIn("wise-city-content-manifest.json", workflow)
        self.assertIn("Generate per-build trusted content signing key", workflow)
        pin_script = (ROOT / "tools/pin_content_manifest_key.py").read_text(encoding="utf-8")
        self.assertIn("content_manifest_public_key_pem=", pin_script)
        self.assertIn("tools/pin_content_manifest_key.py", workflow)
        self.assertIn('--signing-key "$RUNNER_TEMP/wise-city-content-signing-private.pem"', workflow)
        self.assertLess(workflow.index("Generate per-build trusted content signing key"), workflow.index("Export Android debug APK"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
