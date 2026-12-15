from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "android-build.yml"


class AndroidBuildWorkflowContractTests(unittest.TestCase):
    def test_android_build_uses_safe_gradle_template_installer(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn(
            'python tools/install_android_build_template.py "$GODOT_HOME/godot_templates.tpz" android/build "$GODOT_VERSION"',
            workflow,
        )

    def test_android_build_checks_godot_version_marker_and_wrapper(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("test -s android/.build_version", workflow)
        self.assertIn('grep -Fx "$GODOT_VERSION" android/.build_version', workflow)
        self.assertIn("test -f android/build/gradlew", workflow)

    def test_android_build_does_not_use_export_template_version_as_gradle_marker(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('GODOT_VERSION="4.7.2.stable"', workflow)
        self.assertIn('TEMPLATE_DIR="$GODOT_HOME/export_templates/$GODOT_VERSION"', workflow)
        self.assertNotIn('> android/build/.build_version', workflow)


if __name__ == "__main__":
    unittest.main()
