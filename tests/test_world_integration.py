#!/usr/bin/env python3
"""Regression checks for world ambience wiring and runtime startup integration."""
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


if __name__ == "__main__":
    unittest.main(verbosity=2)


    def test_vehicle_lights_are_oriented_and_follow_braking_reverse_and_weather(self):
        factory = (ROOT / "scripts/vehicle_visual_factory.gd").read_text(encoding="utf-8")
        vehicle = (ROOT / "scripts/vehicle.gd").read_text(encoding="utf-8")
        self.assertIn('light.rotation_degrees.y = 0.0', factory)
        self.assertIn('VehicleHeadlightLeft', factory)
        self.assertIn('VehicleBrakeGlow', factory)
        self.assertIn('VehicleReverseLens', factory)
        self.assertIn('static func set_vehicle_lights', factory)
        self.assertIn('brake_held or handbrake_held', vehicle)
        self.assertIn('speed < -0.2', vehicle)
        self.assertIn('_daylight_factor < 0.32', vehicle)
        self.assertIn('vehicle.call("set_world_lighting", daylight, world_weather)', (ROOT / "scripts/main.gd").read_text(encoding="utf-8"))


    def test_storm_thunder_uses_verified_cc0_audio_and_only_runs_during_storm(self):
        audio = (ROOT / "scripts/systems/world_audio.gd").read_text(encoding="utf-8")
        self.assertIn('THUNDER_PATH := "res://assets/audio/library/instrictlogic/foley-weather-environment/thunder-01-866df3e6.ogg"', audio)
        self.assertIn('if _weather == "storm" and is_instance_valid(_thunder_player):', audio)
        self.assertIn('_thunder_timer = _rng.randf_range(24.0, 46.0)', audio)
        self.assertIn('elif _weather != "storm":', audio)
        manifest = json.loads((ROOT / "assets/audio/library/audio_manifest_v57.json").read_text(encoding="utf-8"))
        entry = next(item for item in manifest["files"] if item["path"] == "assets/audio/library/instrictlogic/foley-weather-environment/thunder-01-866df3e6.ogg")
        payload = (ROOT / entry["path"]).read_bytes()
        self.assertEqual(entry["license"], "CC0-1.0")
        self.assertEqual(len(payload), entry["bytes"])
        self.assertEqual(hashlib.sha256(payload).hexdigest(), entry["sha256"])
