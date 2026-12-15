from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
import importlib.util

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "assets" / "download_kenney_audio.py"
SPEC = importlib.util.spec_from_file_location("download_kenney_audio", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def make_archive(include_license: bool = True) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        if include_license:
            archive.writestr("License.txt", "Creative Commons Zero (CC0). Public domain.")
        archive.writestr("Audio/click_001.ogg", b"OggS" + bytes(512))
        archive.writestr("Audio/click_002.ogg", b"OggS" + bytes(512))
    return buffer.getvalue()


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.status = 200
        self.headers = {"Content-Type": "application/zip" if zipfile.is_zipfile(io.BytesIO(payload)) else "text/html"}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


class KenneyAudioIntakeTests(unittest.TestCase):
    def test_fetch_rejects_html_error_pages_instead_of_treating_them_as_archives(self):
        with mock.patch.object(MODULE.urllib.request, "urlopen", return_value=FakeResponse(b"<html>edge error</html>")), mock.patch.object(MODULE.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "non-ZIP"):
                MODULE.fetch("https://kenney.nl/example.zip")

    def test_fetch_accepts_verified_zip_payload(self):
        payload = make_archive()
        with mock.patch.object(MODULE.urllib.request, "urlopen", return_value=FakeResponse(payload)):
            self.assertEqual(MODULE.fetch("https://kenney.nl/example.zip"), payload)

    def test_archive_requires_embedded_cc0_license(self):
        with zipfile.ZipFile(io.BytesIO(make_archive(False))) as archive:
            with self.assertRaises(RuntimeError):
                MODULE.license_text(archive)

    def test_archive_with_cc0_license_is_accepted(self):
        with zipfile.ZipFile(io.BytesIO(make_archive(True))) as archive:
            text = MODULE.license_text(archive)
        self.assertIn("CC0", text.upper())

    def test_pack_download_records_sha256_and_only_audio_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(MODULE, "ROOT", root), mock.patch.object(MODULE, "OUTPUT", root / "assets/audio/kenney"), mock.patch.object(MODULE, "fetch", return_value=make_archive()):
                record = MODULE.collect_pack({"id": "test-pack", "name": "Test Pack", "url": "https://example.invalid/test.zip", "source": "https://example.invalid", "minimum": 2})
            self.assertEqual(record["license"], "CC0-1.0")
            self.assertTrue(record["license_file_verified"])
            self.assertTrue((root / record["license_file"]).is_file())
            self.assertEqual(record["audio_file_count"], 2)
            for item in record["files"]:
                self.assertEqual(len(item["sha256"]), 64)
                self.assertTrue((root / item["file"]).is_file())


if __name__ == "__main__":
    unittest.main()
