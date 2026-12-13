import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AndroidBuildWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (ROOT / ".github/workflows/android-build.yml").read_text(encoding="utf-8")

    def test_template_version_marker_matches_godot_full_config(self):
        self.assertIn("template_version='4.7.2.stable'", self.workflow)
        self.assertIn('version_dir="$HOME/.local/share/godot/export_templates/$template_version"', self.workflow)
        self.assertIn('printf \'%s\\n\' "$template_version" > android/.build_version', self.workflow)
        self.assertIn('grep -qx "$template_version" android/.build_version', self.workflow)
        self.assertNotIn("4.7.2.stable.official.ed1daf0bf", self.workflow)
        self.assertNotIn("android/build/version.txt", self.workflow)

    def test_gradle_template_files_are_verified_before_export(self):
        self.assertIn("test -f android/build/build.gradle", self.workflow)
        self.assertIn("test -f android/build/gradlew", self.workflow)
        self.assertIn("test -s android/.build_version", self.workflow)

    def test_generated_android_gradle_assets_are_moved_before_godot_scans(self):
        isolate = self.workflow.index("Isolate generated Android Gradle assets from Godot project scans")
        pack_export = self.workflow.index("Export standalone Android content PCK for delivery validation")
        self.assertLess(isolate, pack_export)
        self.assertIn('mv android/build "$backup_dir"', self.workflow)
        self.assertIn('test ! -e android/build', self.workflow)

    def test_fresh_import_uses_recovery_mode_for_editor_only_extensions(self):
        self.assertIn("rm -f .godot/extension_list.cfg", self.workflow)
        self.assertIn('"$GODOT_BIN" --headless --recovery-mode --editor --path . --import', self.workflow)

    def test_android_and_livekit_regression_tests_run_before_export(self):
        self.assertIn("Run Android export and LiveKit configuration tests", self.workflow)
        for test_file in (
            "tests/test_android_build_workflow.py",
            "tests/test_android_export_profile.py",
            "tests/test_godot_livekit_extension_config.py",
        ):
            self.assertIn(f"python3 {test_file}", self.workflow)

    def test_charactercreator_runtime_asset_and_wardrobe_gates_run_after_import(self):
        self.assertIn("Verify CharacterCreator body, clothing and hair assets at runtime", self.workflow)
        self.assertIn("tests/test_charactercreator_assets_runtime.gd", self.workflow)
        self.assertIn("Verify CharacterCreator wardrobe skinning and walk animation at runtime", self.workflow)
        self.assertIn("tests/test_charactercreator_wardrobe_runtime.gd", self.workflow)
        self.assertIn("CharacterCreator body, clothing or hair asset verification failed", self.workflow)
        self.assertIn("CharacterCreator wardrobe skinning or animation verification failed", self.workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
