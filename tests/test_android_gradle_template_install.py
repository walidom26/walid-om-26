from __future__ import annotations

import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from tools.install_android_build_template import install


class AndroidGradleTemplateInstallTests(unittest.TestCase):
    def _archive(self, root: Path, inner_files: dict[str, bytes]) -> Path:
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as archive:
            for name, content in inner_files.items():
                archive.writestr(name, content)
        outer_path = root / "templates.tpz"
        with zipfile.ZipFile(outer_path, "w") as archive:
            archive.writestr("templates/android_source.zip", inner.getvalue())
        return outer_path

    def test_installs_gradle_sources_and_version_marker_at_godot_expected_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self._archive(root, {
                "gradlew": b"#!/bin/sh\\nexit 0\\n",
                "build.gradle": b"// android gradle template",
            })
            build_dir = root / "project" / "android" / "build"
            install(archive, build_dir, "4.7.2.stable")
            self.assertTrue((build_dir / "gradlew").is_file())
            self.assertTrue((build_dir / ".gdignore").is_file())
            self.assertEqual((root / "project" / "android" / ".build_version").read_text(), "4.7.2.stable\\n")

    def test_rejects_path_traversal_in_android_source_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self._archive(root, {"../outside.txt": b"bad", "gradlew": b"ok"})
            with self.assertRaises(SystemExit):
                install(archive, root / "project" / "android" / "build", "4.7.2.stable")
            self.assertFalse((root / "project" / "android" / "outside.txt").exists())

    def test_rejects_missing_gradle_wrapper(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self._archive(root, {"build.gradle": b"// incomplete"})
            with self.assertRaises(SystemExit):
                install(archive, root / "project" / "android" / "build", "4.7.2.stable")


if __name__ == "__main__":
    unittest.main()
