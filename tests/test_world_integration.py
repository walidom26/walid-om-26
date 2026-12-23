#!/usr/bin/env python3
"""Regression checks for world ambience wiring and runtime startup integration."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorldIntegrationTests(unittest.TestCase):
    def test_world_ambience_is_attached_to_the_live_main_scene(self):
        main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
        scene = (ROOT / "scenes/main.tscn").read_text(encoding="utf-8")
        self.assertIn('run/main_scene="res://scenes/bootstrap.tscn"', (ROOT / "project.godot").read_text(encoding="utf-8"))
        self.assertIn('const WORLD_AUDIO_SCRIPT = preload("res://scripts/systems/world_audio.gd")', main)
        self.assertIn('world_audio = WORLD_AUDIO_SCRIPT.new()', main)
        self.assertIn('world_audio.name = "WorldAudio"', main)
        self.assertIn('add_child(world_audio)', main)
        self.assertIn('scripts/main.gd', scene)

    def test_world_ambience_loops_at_background_level(self):
        audio = (ROOT / "scripts/systems/world_audio.gd").read_text(encoding="utf-8")
        self.assertIn('res://assets/audio/world/city_ambience_loop.wav', audio)
        self.assertIn('AudioStreamWAV.LOOP_FORWARD', audio)
        self.assertIn('loop_stream.loop_mode = AudioStreamWAV.LOOP_FORWARD', audio)
        self.assertIn('_player.play()', audio)
        self.assertIn('const DAY_VOLUME_DB := -25.0', audio)
        self.assertIn('_player.volume_db = DAY_VOLUME_DB', audio)

    def test_ambience_audio_source_exists(self):
        self.assertTrue((ROOT / "assets/audio/world/city_ambience_loop.wav").is_file())

    def test_vehicle_engine_start_audio_uses_real_cc0_files_and_hashes(self):
        manifest = json.loads((ROOT / "assets/audio/library/audio_manifest_v59.json").read_text(encoding="utf-8"))
        starts = [item for item in manifest["files"] if item.get("role") == "vehicle_engine_start"]
        self.assertEqual(len(starts), 3)
        for item in starts:
            payload_path = ROOT / item["path"]
            self.assertTrue(payload_path.is_file(), item["path"])
            payload = payload_path.read_bytes()
            self.assertGreater(len(payload), 44)
            self.assertEqual(len(payload), item["bytes"])
            self.assertEqual(hashlib.sha256(payload).hexdigest(), item["sha256"])
            self.assertEqual(item["license"], "CC0-1.0")

    def test_vehicle_audio_plays_start_transient_only_on_engine_transition(self):
        audio = (ROOT / "scripts/systems/vehicle_audio.gd").read_text(encoding="utf-8")
        self.assertIn('var _was_running := false', audio)
        self.assertIn('if running and not _was_running:', audio)
        self.assertIn('_engine_start.play()', audio)
        self.assertIn('_engine_start_stream_for_class', audio)
        self.assertIn('"heavy"', audio)
        self.assertIn('"sport"', audio)
        self.assertIn('engine_volume = minf(engine_volume, -12.0)', audio)
        self.assertIn('elif not running and _engine_start.playing:', audio)
        self.assertNotIn('flood_warning_siren.ogg', audio)


if __name__ == "__main__":
    unittest.main(verbosity=2)
