"""Static integration contracts for the mobile voice/social action dock."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
PHONE = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
RADIO = (ROOT / "scripts/systems/radio_dashboard_v67.gd").read_text(encoding="utf-8")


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
