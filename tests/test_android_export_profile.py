#!/usr/bin/env python3
"""Guard the Android export profile against duplicate source-model payloads."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
PRESET = ROOT / "export_presets.cfg"
SOURCE_EXTENSIONS = ("fbx", "obj", "blend", "blend1", "dae")


class AndroidExportProfileTests(unittest.TestCase):
    def test_launcher_excludes_world_assets_while_content_preset_keeps_them(self):
        source = PRESET.read_text(encoding="utf-8")
        launcher = source.split("[preset.0]", 1)[1].split("[preset.0.options]", 1)[0]
        content = source.split("[preset.1]", 1)[1].split("[preset.1.options]", 1)[0]
        self.assertIn('name="Android"', launcher)
        self.assertIn("assets/models/**", launcher)
        self.assertIn("*.glb", launcher)
        self.assertIn("scenes/main.tscn", launcher)
        self.assertIn('name="Android Content"', content)
        self.assertIn('export_filter="all_resources"', content)
        self.assertNotIn("assets/models/**", content)

    def test_android_preset_excludes_editor_source_model_formats(self):
        source = PRESET.read_text(encoding="utf-8")
        preset = source.split("[preset.0]", 1)[1].split("[preset.0.options]", 1)[0]
        self.assertIn('export_filter="all_resources"', preset)
        match = re.search(r'^exclude_filter="([^"]*)"$', preset, re.MULTILINE)
        self.assertIsNotNone(match, "Godot export preset must declare source-model exclusions")
        excluded = set(match.group(1).split(","))
        for extension in SOURCE_EXTENSIONS:
            self.assertIn(f"*.{extension}", excluded)

    def test_submitted_source_archives_are_excluded_from_godot_import_and_export(self):
        ignored = [
            "assets/models/submitted_materials/expanded_kenney_buildings/.gdignore",
            "assets/models/submitted_materials/source_archive/New Folder/.gdignore",
            "assets/models/submitted_materials/source_archive/222/New Folder 11/.gdignore",
            "assets/models/submitted_materials/source_archive/222/New Folder 1/.gdignore",
            "assets/models/submitted_materials/source_archive/222/New Folder 2/.gdignore",
            "assets/models/submitted_materials/source_archive/222/New Folder 3/.gdignore",
            "assets/models/submitted_materials/source_archive/222/New Folder 9/.gdignore",
            "assets/models/submitted_materials/source_archive/شخصيات و الزي الرسمي  الفصائل/.gdignore",
        ]
        for relative in ignored:
            marker = ROOT / relative
            self.assertTrue(marker.is_file(), f"Unused source archive must be excluded: {relative}")
            self.assertTrue(marker.read_text(encoding="utf-8").strip())

        # The live character selector still loads these source models dynamically.
        required_runtime_models = [
            "assets/models/submitted_materials/source_archive/222/New Folder 4/woman-base-character-rigged.glb",
            "assets/models/submitted_materials/source_archive/222/New Folder 5/businessman-rigged.glb",
            "assets/models/submitted_materials/source_archive/222/New Folder 6/doctor-rigged.glb",
            "assets/models/submitted_materials/source_archive/222/New Folder 7/police-officer-rigged.glb",
            "assets/models/submitted_materials/source_archive/222/New Folder 8/soldier-rigged.glb",
            "assets/models/submitted_materials/source_archive/222/New Folder 10/nurse-rigged.glb",
        ]
        for relative in required_runtime_models:
            self.assertTrue((ROOT / relative).is_file(), f"Runtime character model missing: {relative}")

    def test_android_workflow_audits_and_splits_large_apk_artifacts(self):
        workflow = (ROOT / ".github/workflows/android-build.yml").read_text(encoding="utf-8")
        self.assertIn("Audit APK contents and largest payloads", workflow)
        self.assertIn("wise-city-apk-content-audit", workflow)
        self.assertIn("split -b 350M -d -a 2", workflow)
        for part in range(1, 17):
            self.assertIn(f"wise-city-rp-apk-part-{part:02d}", workflow)
        self.assertIn("hashFiles('build/apk-parts/wise-city-rp.part-07') != ''", workflow)
        self.assertIn('PART_COUNT="$(find build/apk-parts', workflow)
        self.assertIn('printf \'Parts: %s\\n\' "$PART_COUNT"', workflow)
        self.assertIn("wise-city-rp-apk-manifest", workflow)
        self.assertIn("Reassemble and verify split APK before upload", workflow)
        self.assertIn("cmp --silent wise_city_rp.apk build/reassembled-wise-city-rp.apk", workflow)
        self.assertIn("sha256sum -c build/apk-parts/SHA256SUMS", workflow)
        self.assertIn('"$APKSIGNER" verify --verbose build/reassembled-wise-city-rp.apk', workflow)
        self.assertIn('APKSIGNER="$(find "$ANDROID_HOME/build-tools"', workflow)

    def test_android_voice_uses_gradle_native_livekit_and_microphone_permissions(self):
        preset = PRESET.read_text(encoding="utf-8")
        launcher = preset.split("[preset.0.options]", 1)[1].split("[preset.1]", 1)[0]
        content = preset.split("[preset.1.options]", 1)[1]
        self.assertIn("gradle_build/use_gradle_build=true", launcher)
        self.assertIn("gradle_build/use_gradle_build=true", content)
        for permission in ["permissions/internet=true", "permissions/access_network_state=true",
                           "permissions/record_audio=true", "permissions/modify_audio_settings=true"]:
            self.assertIn(permission, launcher)
        project = (ROOT / "project.godot").read_text(encoding="utf-8")
        self.assertIn("driver/enable_input=true", project)
        self.assertIn("driver/mix_rate=48000", project)
        self.assertIn('default_bus_layout="res://audio/default_bus_layout.tres"', project)
        bus = (ROOT / "audio/default_bus_layout.tres").read_text(encoding="utf-8")
        self.assertIn('bus/1/name = &"Mic"', bus)
        self.assertIn("AudioEffectCapture_mic", bus)
        installer = (ROOT / "tools/fetch_godot_livekit.py").read_text(encoding="utf-8")
        self.assertIn("EXPECTED_SHA256", installer)
        self.assertIn("libgodot-livekit.android.arm64.so", installer)
        self.assertIn("def enforce_non_reloadable", installer)
        self.assertIn('"reloadable = false"', installer)
        workflow = (ROOT / ".github/workflows/android-build.yml").read_text(encoding="utf-8")
        self.assertIn("python tools/fetch_godot_livekit.py", workflow)

    def test_runtime_resources_do_not_reference_excluded_source_files(self):
        pattern = re.compile(r'res://[^"\s]+\.(?:fbx|obj|blend1?|dae)(?:[?#][^"\s]*)?', re.IGNORECASE)
        checked = (".gd", ".tscn", ".tres", ".godot", ".cfg")
        offenders = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in checked:
                continue
            if ".git" in path.parts or ".godot" in path.parts:
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if pattern.search(content):
                offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [], f"Runtime files directly reference excluded source models: {offenders}")


if __name__ == "__main__":
    unittest.main()
