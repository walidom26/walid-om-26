import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.configure_gradle_maven_mirror import MIRROR_URL, configure_gradle_mirror


class GradleMavenMirrorTests(unittest.TestCase):
    def test_mirror_is_inserted_before_maven_central_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            settings = root / "settings.gradle"
            build = root / "build.gradle"
            settings.write_text(
                "pluginManagement { repositories {\n"
                "    gradlePluginPortal()\n"
                "    mavenCentral()\n"
                "} }\n",
                encoding="utf-8",
            )
            build.write_text(
                "repositories {\n    google()\n    mavenCentral()\n}\n",
                encoding="utf-8",
            )

            changed = configure_gradle_mirror(root)
            self.assertEqual(changed, 2)
            for path in (settings, build):
                content = path.read_text(encoding="utf-8")
                self.assertEqual(content.count(MIRROR_URL), 1)
                self.assertIn("mavenCentral()", content)
                self.assertLess(content.index(MIRROR_URL), content.index("mavenCentral()"))

            self.assertEqual(configure_gradle_mirror(root), 0)
            self.assertEqual(settings.read_text(encoding="utf-8").count(MIRROR_URL), 1)
            self.assertEqual(build.read_text(encoding="utf-8").count(MIRROR_URL), 1)

    def test_missing_gradle_repository_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "build.gradle").write_text("repositories { google() }\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                configure_gradle_mirror(root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
