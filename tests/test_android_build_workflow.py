import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AndroidBuildWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (ROOT / ".github/workflows/android-build.yml").read_text(encoding="utf-8")

    def test_premium_cc0_assets_are_fetched_before_godot_content_export(self):
        intake = self.workflow.index("Fetch and verify premium CC0 vehicles, architecture, street detail, PBR and HDRI assets")
        pck_export = self.workflow.index("Export standalone Android content PCK for delivery validation")
        self.assertLess(intake, pck_export)
        self.assertIn("python tools/fetch_premium_world_assets.py", self.workflow)

    def test_template_version_marker_matches_godot_full_config(self):
        self.assertIn("template_version='4.7.2.stable'", self.workflow)
        self.assertIn('version_dir="$HOME/.local/share/godot/export_templates/$template_version"', self.workflow)
        self.assertIn('python tools/install_android_build_template.py "$archive" android/build "$template_version"', self.workflow)
        self.assertIn('grep -qx "$template_version" android/.build_version', self.workflow)
        self.assertNotIn("4.7.2.stable.official.ed1daf0bf", self.workflow)
        self.assertNotIn("android/build/version.txt", self.workflow)

    def test_gradle_template_files_are_verified_before_export(self):
        self.assertIn("test -f android/build/build.gradle", self.workflow)
        self.assertIn("test -f android/build/gradlew", self.workflow)
        self.assertIn("test -s android/.build_version", self.workflow)
        self.assertIn("Configure resilient Maven Central mirror for Android Gradle", self.workflow)
        self.assertIn("python3 tools/configure_gradle_maven_mirror.py android/build", self.workflow)

    def test_generated_android_gradle_assets_are_moved_before_godot_scans(self):
        isolate = self.workflow.index("Isolate generated Android Gradle assets from Godot project scans")
        pack_export = self.workflow.index("Export standalone Android content PCK for delivery validation")
        self.assertLess(isolate, pack_export)
        self.assertIn('mv android/build "$backup_dir"', self.workflow)
        self.assertIn('test ! -e android/build', self.workflow)

    def test_fresh_import_uses_recovery_mode_for_editor_only_extensions(self):
        self.assertIn("rm -f .godot/extension_list.cfg", self.workflow)
        self.assertIn('"$GODOT_BIN" --headless --recovery-mode --single-threaded-scene --editor --path . --import', self.workflow)

    def test_post_export_import_preserves_verified_asset_import_cache(self):
        self.assertIn("rm -rf .godot/imported .godot/exported", self.workflow)
        self.assertIn("Preserve that imported cache", self.workflow)
        import_step = self.workflow.split("- name: Import project resources", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn("rm -rf .godot/exported", import_step)
        self.assertNotIn("rm -rf .godot/imported", import_step)
        self.assertIn('"$GODOT_BIN" --headless --recovery-mode --single-threaded-scene --editor --path . --import', import_step)

    def test_android_and_livekit_regression_tests_run_before_export(self):
        self.assertIn("Run Android export and LiveKit configuration tests", self.workflow)
        for test_file in (
            "tests/test_android_build_workflow.py",
            "tests/test_gradle_maven_mirror.py",
            "tests/test_android_export_profile.py",
            "tests/test_godot_livekit_extension_config.py",
            "tests/test_godot_import_artifact_audit.py",
        ):
            self.assertIn(f"python3 {test_file}", self.workflow)

    def test_signed_manifest_key_is_embedded_before_android_export(self):
        key_step = self.workflow.index("Generate build-scoped RSA key for signed content manifests")
        export_step = self.workflow.index("Export Android debug APK")
        manifest_step = self.workflow.index("Create resumable in-app content release chunks and manifest")
        self.assertLess(key_step, export_step)
        self.assertLess(export_step, manifest_step)
        self.assertIn("openssl genpkey -algorithm RSA", self.workflow)
        self.assertIn("content_manifest_public_key_pem=", self.workflow)
        self.assertIn('--signing-key "$WISE_CITY_MANIFEST_SIGNING_KEY"', self.workflow)

    def test_android_export_retries_once_after_transient_dependency_throttling(self):
        self.assertIn("id: android_export_attempt_1", self.workflow)
        self.assertIn("continue-on-error: true", self.workflow)
        self.assertIn("if: steps.android_export_attempt_1.outcome == 'failure'", self.workflow)
        self.assertIn("Retry Android debug APK export after transient dependency throttling", self.workflow)
        self.assertEqual(self.workflow.count("uses: firebelley/godot-export@v6.0.0"), 3)
        self.assertIn("--retry-all-errors", self.workflow)
        self.assertIn("--continue-at -", self.workflow)

    def test_makehuman_and_charactercreator_assets_are_dequantized_before_import(self):
        step = self.workflow.split("Dequantize CharacterCreator and MakeHuman assets for Godot", 1)[1].split("Clear stale Godot import cache", 1)[0]
        for directory in (
            "assets/models/characters/charactercreator_cc0",
            "assets/models/clothing/charactercreator_cc0",
            "assets/models/characters/makehuman/body",
            "assets/models/characters/makehuman/clothing",
            "assets/models/characters/makehuman/hair",
        ):
            self.assertIn(directory, step)
        self.assertIn("gltf-transform dequantize", step)
        self.assertIn("KHR_mesh_quantization", step)

    def test_chunked_in_app_content_pipeline_is_checked_before_export(self):
        self.assertIn("python3 tests/test_content_delivery_pipeline.py", self.workflow)
        self.assertIn("python3 tests/test_godot_import_artifact_audit.py", self.workflow)
        self.assertIn("python3 tests/test_godot_import_log_gate.py", self.workflow)
        self.assertIn("tools/check_godot_import_log.py", self.workflow)
        self.assertIn("Verify every Godot import sidecar has a real generated artifact", self.workflow)
        self.assertIn("python3 tools/verify_godot_imports.py --root . --report build/godot-import-audit.json", self.workflow)
        self.assertIn("Create resumable in-app content release chunks and manifest", self.workflow)
        self.assertIn("Publish verified in-app content release", self.workflow)


    def test_full_android_validation_is_not_cancelled_by_followup_commits(self):
        self.assertIn("group: wise-city-ci-v2-${{ github.workflow }}-${{ github.event_name }}-${{ github.head_ref || github.ref_name }}", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)


    def test_production_auth_has_no_guest_or_offline_entry_bypass(self):
        auth_ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
        self.assertIn('"تسجيل الدخول"', auth_ui)
        self.assertIn('"إنشاء حساب جديد"', auth_ui)
        for forbidden in (
            "دخول محلي لتجربة المدينة دون إنترنت",
            "_enter_local_preview",
            "اسم مؤقت للتجربة المحلية دون حساب",
            "GameCore.save_local()",
        ):
            self.assertNotIn(forbidden, auth_ui)


if __name__ == "__main__":
    unittest.main(verbosity=2)
