
"""Static integration contracts for the mobile voice/social action dock."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
V24_SCHEMA = (ROOT / "backend/app/v24_systems.py").read_text(encoding="utf-8")
PHONE = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
RADIO = (ROOT / "scripts/systems/radio_dashboard_v67.gd").read_text(encoding="utf-8")
VOICE = (ROOT / "scripts/systems/voice_interview_system.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")


class SocialVoiceHudV1Tests(unittest.TestCase):
    def test_mobile_dock_exposes_independent_voice_and_radio_controls(self):
        self.assertIn('"voice")', MAIN)
        self.assertIn('"radio")', MAIN)
        self.assertIn('"radio_panel")', MAIN)
        self.assertIn('VoiceInterviewSystem.set_world_push_to_talk(pressed)', MAIN)
        self.assertIn('VoiceInterviewSystem.set_radio_push_to_talk(pressed)', MAIN)

    def test_radio_and_quick_actions_are_separate_from_push_to_talk(self):
        self.assertIn('radio_dashboard_v67.call("_toggle_panel")', MAIN)
        self.assertNotIn('open_button.text = "📻 اللاسلكي"', RADIO)
        self.assertIn('rp_panel.visible = not rp_panel.visible', MAIN)
        self.assertIn('social_action_menu.add_item("إضافة صديق", 1)', MAIN)
        self.assertIn('social_action_menu.add_item("إرسال نقود", 2)', MAIN)

    def test_social_dock_opens_real_phone_apps(self):
        self.assertIn('player_experience_ui.call("open_social_app"', MAIN)
        self.assertIn('func open_social_app(app: String)', PHONE)
        self.assertIn('_open_phone_app(app)', PHONE)

    def test_speaking_indicator_is_driven_by_live_voice_state(self):
        self.assertIn('VoiceInterviewSystem.speaking_changed.connect(_on_remote_voice_speaking_changed)', MAIN)
        self.assertIn('indicator.text = "● يتحدث"', MAIN)
        self.assertIn('_set_voice_indicator(player, state == "talking")', MAIN)

    def test_remote_player_and_gang_nameplates_use_independent_relationship_colors(self):
        self.assertIn('"display_name": display_name[:80]', BACKEND)
        self.assertIn('"gang_name": str(gang["gang_name"])[:64] if gang else ""', BACKEND)
        self.assertIn('player_label.modulate = Color("#22C55E") if bool(metadata.get("is_friend", false)) else Color("#FFFFFF")', MAIN)
        self.assertIn('Color("#3B82F6")', MAIN)
        self.assertIn('Color("#EF4444")', MAIN)
        self.assertIn('Color("#F59E0B")', MAIN)
        self.assertIn('metadata.get("gang_relation", "neutral")', MAIN)

    def test_private_friend_call_uses_a_separate_livekit_room(self):
        self.assertIn('operation == "v86_phone_call_audio_token"', VOICE)
        self.assertIn("func connect_private_phone_call(payload: Dictionary)", VOICE)
        self.assertIn('Callable(self, "_on_phone_room_connected")', VOICE)
        self.assertIn('Callable(self, "_on_track_subscribed").bind("phone")', VOICE)
        self.assertIn('func leave_phone_call()', VOICE)
        self.assertIn('phone_call_microphone_enabled and phone_call_connected', VOICE)

    def test_incoming_phone_calls_are_pushed_over_the_live_world_socket(self):
        self.assertIn('"type": "phone_call_invite"', BACKEND)
        self.assertIn('background_tasks.add_task(live_world.notify_account', BACKEND)
        self.assertIn('phone_call_invite_received.emit', API)
        self.assertIn('phone_call_status_received.emit', API)
        self.assertIn('ApiClient.phone_call_invite_received.connect', PHONE)
        self.assertIn('ApiClient.phone_call_status_received.connect', PHONE)

    def test_private_call_microphone_shares_capture_without_unmuting_city_or_radio(self):
        self.assertIn('func set_phone_call_microphone(enabled: bool)', VOICE)
        self.assertIn('_phone_audio_track.call("mute")', VOICE)
        self.assertIn('_phone_audio_track.call("unmute")', VOICE)
        self.assertIn('phone_call_microphone_enabled', VOICE)

    def test_accepted_friend_call_ui_exposes_private_audio_controls(self):
        self.assertIn('ApiClient.fetch_v86_phone_call_audio_token(call_id)', PHONE)
        self.assertIn('VoiceInterviewSystem.set_phone_call_microphone(true)', PHONE)
        self.assertIn('VoiceInterviewSystem.set_phone_call_microphone(false)', PHONE)
        self.assertIn('VoiceInterviewSystem.connect_private_phone_call(payload)', PHONE)
        self.assertIn('"v86_phone_call_audio_token"', PHONE)

    def test_backend_personalizes_friend_and_gang_relation_per_viewer(self):
        self.assertIn("def load_social_context(db: Session, account_id: int)", BACKEND)
        self.assertIn("status='accepted'", BACKEND)
        self.assertIn('payload["is_friend"] = int(subject_id) in social.get("friend_ids", set())', BACKEND)
        self.assertIn('payload["gang_relation"] = relation if relation in ("allied", "enemy") else "neutral"', BACKEND)
        self.assertIn("def admin_set_gang_relation", BACKEND)
        self.assertIn("v24_gang_relations", V24_SCHEMA)
        self.assertIn("load_social_context_for_account", BACKEND)
        self.assertIn("social_refreshed_at", BACKEND)
        self.assertIn("await self._broadcast_social_entries(room, entries, message)", BACKEND)



if __name__ == "__main__":
    unittest.main(verbosity=2)