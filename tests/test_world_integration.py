#!/usr/bin/env python3
"""Regression checks for world ambience, vehicle audio and surface-aware footsteps."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WorldIntegrationTests(unittest.TestCase):

    def test_animation_states_are_identical_for_local_server_and_remote_players(self):
        import re

        main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
        visual = (ROOT / "scripts/character_visual.gd").read_text(encoding="utf-8")
        backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")

        remote_match = re.search(r"var supported_states := \[(.*?)\]", main, re.S)
        server_match = re.search(r"allowed_animation = \{(.*?)\}", backend, re.S)
        visual_match = re.search(r'if requested in \[(.*?)\]:', visual, re.S)
        self.assertIsNotNone(remote_match, "remote-player animation allowlist must exist")
        self.assertIsNotNone(server_match, "server animation allowlist must exist")
        self.assertIsNotNone(visual_match, "local character animation allowlist must exist")

        remote_states = set(re.findall(r'"([^"]+)"', remote_match.group(1)))
        server_states = set(re.findall(r'"([^"]+)"', server_match.group(1)))
        local_states = set(re.findall(r'"([^"]+)"', visual_match.group(1)))
        self.assertEqual(local_states, server_states, "server must accept every supported local RP animation and no unknown states")
        self.assertEqual(remote_states, server_states, "remote players must render every server-approved RP animation")
        self.assertTrue({"laugh", "kneel", "down", "hands_up", "cuffed"}.issubset(server_states))

    def test_replicated_emote_traverses_client_websocket_server_and_remote_actor(self):
        api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
        main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
        backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")

        self.assertIn('"animation_state":state', api, "client must send the selected emote with world input")
        self.assertIn('live_player_update.emit(account_id', api, "client must emit parsed remote player snapshots")
        self.assertIn('str(parsed.get("animation_state", ""))', api, "client must preserve the server animation hint")
        self.assertIn('ApiClient.live_player_update.connect(_on_live_player_update)', main)
        self.assertIn('remote.set_meta("remote_animation_state", animation_state)', main)
        self.assertIn('character.call("set_animation_state", explicit_state', main)
        self.assertIn('"animation_state":requested_animation', backend, "server must include the validated emote in broadcast snapshots")
        self.assertIn('requested_animation not in allowed_animation', backend, "server must reject unsupported animation labels")

    def test_faction_interview_uses_existing_city_proximity_voice_and_level_10_gate(self):
        voice = (ROOT / "scripts/systems/voice_interview_system.gd").read_text(encoding="utf-8")
        api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
        backend = (ROOT / "backend/app/faction_recruitment_v65.py").read_text(encoding="utf-8")
        join = voice[voice.index("func join_interview"):voice.index("func set_microphone_enabled")]
        self.assertIn("connect_world_voice()", join)
        self.assertIn("if voice_connected and world_voice_mode:", join)
        self.assertIn('voice_state_changed.emit("connected" if microphone_enabled else "muted"', join)
        self.assertNotIn("fetch_faction_interview_voice_token", api)
        self.assertNotIn("/factions/recruitment/voice-token", backend)
        self.assertIn("not _near(account.id, interview_point)", backend)
        self.assertIn("not _near(row.account_id, interview_point)", backend)
        self.assertIn("row.interviewer_id = account.id", backend)
        panel = (ROOT / "scripts/ui/faction_recruitment_panel.gd").read_text(encoding="utf-8")
        self.assertIn("VoiceInterviewSystem.active_recruitment_id != recruitment_id:", panel)
        self.assertNotIn("and not VoiceInterviewSystem.voice_connected:", panel)
        self.assertIn('"status": "invite_pending"', backend)
        self.assertIn('"rank": 0', backend)
        self.assertIn('profile.level or 1) < 10', backend)
        self.assertIn('_require_civic_eligibility', backend)
        self.assertIn('"contract_accepted"', backend)
        self.assertIn('FactionRecruitmentSystem.complete_training_task', panel)
        self.assertIn('FactionRecruitmentSystem.respond_to_invite(true)', panel)
        polling = panel[panel.index("func _refresh_while_open"):panel.index("func _show_contract")]
        self.assertIn("ApiClient.fetch_my_faction_recruitment()", polling)
        self.assertIn('application_status in ["trainee", "trainee_ready", "waiting_interview", "interviewing", "invite_pending"]', polling)
        self.assertNotIn("panel.visible and not ApiClient.access_token.is_empty()", polling)
        main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
        self.assertIn('"faction_recruitment"', main)
        self.assertIn('"الانضمام إلى " + faction_name', main)
        self.assertIn('GameCore.profile["rank"] = permission_rank', main)
        self.assertIn('GameCore.profile["faction_rank"] = permission_rank', main)
        self.assertIn('"level", "xp", "cash", "bank"', main)
        self.assertIn('GameCore.profile["name"] = str(profile_data.get("display_name"', main)
        self.assertIn('profile.get("name", "اللاعب")', panel)
        self.assertIn("leadership_container.visible = _can_interview_locally()", panel)
        self.assertIn("func _refresh_leadership_visibility()", panel)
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

    def test_player_footsteps_use_surface_specific_verified_cc0_samples(self):
        player = (ROOT / "scripts/player.gd").read_text(encoding="utf-8")
        self.assertIn('func _update_footstep_audio(delta: float)', player)
        self.assertIn('if not is_instance_valid(_footstep_player):', player)
        self.assertIn('func _get_footstep_surface() -> String', player)
        self.assertIn('func _surface_from_ancestors(start: Node) -> String', player)
        self.assertIn('node = node.get_parent()', player)
        self.assertIn('PhysicsRayQueryParameters3D.create', player)
        self.assertIn('is_slippery', player)
        self.assertIn('surface_' + '" + surface', player)
        manifest_v56 = json.loads((ROOT / "assets/audio/library/audio_manifest_v56.json").read_text(encoding="utf-8"))
        manifest_v57 = json.loads((ROOT / "assets/audio/library/audio_manifest_v57.json").read_text(encoding="utf-8"))
        verified = {item["path"]: item for item in manifest_v56["files"] + manifest_v57["files"] if item.get("license") == "CC0-1.0"}
        expected = [
            "assets/audio/library/instrictlogic/foley-weather-environment/footstep-01-d84ee2af.ogg",
            "assets/audio/library/instrictlogic/foley-weather-environment/footstep-02-e1daeadd.ogg",
            "assets/audio/library/instrictlogic/foley-weather-environment/footstep-wet-01-678312c7.ogg",
            "assets/audio/library/instrictlogic/foley-weather-environment/footstep-wet-02-fa9f0b4f.ogg",
            "assets/audio/library/instrictlogic/foley-weather-environment/footstep-wet-03-3bc2d7e2.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/gravel.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/leaves01.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/leaves02.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/mud02.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/stone01.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/wood01.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/wood02.ogg",
            "assets/audio/library/opengameart-v57/oga-footsteps/wood03.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-000-39c65348.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-001-49f6e2e5.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-002-ec46252d.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-003-3e49c665.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-004-4f8824c0.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-000-d69fdf5d.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-001-b6257af3.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-002-8f4cc9a1.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-003-9590e418.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-004-5fe3bf58.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-000-18369f16.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-001-a3cbea12.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-002-38fd9540.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-003-081e853b.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-004-1dff9112.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-carpet-000-72368f50.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-carpet-001-85f5bb90.ogg",
            "assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-carpet-003-375b9e9f.ogg",
        ]
        for surface in ["concrete", "grass", "snow", "carpet"]:
            self.assertIn('"' + surface + '": [', player)
        self.assertIn('return "grass"', player)
        self.assertIn('return "snow"', player)
        self.assertIn('return "carpet"', player)
        self.assertIn('return "concrete"', player)
        for relative in expected:
            self.assertIn(relative, verified)
            payload = (ROOT / relative).read_bytes()
            self.assertEqual(len(payload), verified[relative]["bytes"])
            self.assertEqual(hashlib.sha256(payload).hexdigest(), verified[relative]["sha256"])
            self.assertGreater(len(payload), 1000)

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
        manifest = json.loads((ROOT / "assets/audio/library/audio_manifest_v56.json").read_text(encoding="utf-8"))
        entry = next(item for item in manifest["files"] if item["path"] == "assets/audio/library/instrictlogic/foley-weather-environment/thunder-01-866df3e6.ogg")
        payload = (ROOT / entry["path"]).read_bytes()
        self.assertEqual(entry["license"], "CC0-1.0")
        self.assertEqual(len(payload), entry["bytes"])
        self.assertEqual(hashlib.sha256(payload).hexdigest(), entry["sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
