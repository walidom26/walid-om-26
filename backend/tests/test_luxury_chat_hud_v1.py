"""V1 compact top HUD chat and custody-notice UI contracts."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
CHAT = (ROOT / "scripts" / "systems" / "luxury_chat_dashboard.gd").read_text(encoding="utf-8")
MAIN = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


class LuxuryChatHudV1Tests(unittest.TestCase):
    def test_chat_is_a_compact_top_hud_not_a_fullscreen_dashboard(self):
        self.assertIn('_panel.name = "TopChatFeed"', CHAT)
        self.assertIn('_panel.anchor_left = 0.015', CHAT)
        self.assertIn('_panel.anchor_right = 0.49', CHAT)
        self.assertIn('_panel.anchor_top = 0.105', CHAT)
        self.assertIn('launcher.name = "ChatHudLauncher"', CHAT)
        self.assertIn('_feed_hide_timer.wait_time = 11.0', CHAT)
        self.assertIn('while _messages.get_child_count() > 3:', CHAT)
        self.assertIn('compose_row.visible = false', CHAT)
        self.assertIn('channel_row.visible = false', CHAT)

    def test_admin_jail_and_moderation_notices_are_labeled_as_admin(self):
        self.assertIn('show_system_notice", "الإدارة", title, reason, duration_seconds', MAIN)
        self.assertIn('"jail":"تم إيداعك السجن بقرار إداري"', MAIN)

    def test_general_chat_is_server_enforced_proximity_chat_and_has_overhead_bubbles(self):
        self.assertIn('elif channel in {"nearby", "general"}:', BACKEND)
        self.assertIn('elif channel in {"nearby","general"}:', BACKEND)
        self.assertIn("async def send_chat_message(", BACKEND)
        self.assertIn("await live_world.broadcast(room, account.id, event, predicate=nearby_recipient)", BACKEND)
        self.assertIn("<= 100.0", BACKEND)
        self.assertIn("<= 4.0", BACKEND)
        self.assertIn('abs(origin["y"] - other["y"]) <= 4.0', BACKEND)
        self.assertIn('ChatMessage.channel.in_([channel, "system"]) if channel == "general" else ChatMessage.channel == channel', BACKEND)
        self.assertIn('ChatMessage.channel == "system"', BACKEND)
        self.assertIn('channel="system", message=audit_message', BACKEND)
        self.assertIn('channel="system", message=custody_message', BACKEND)
        self.assertIn('signal world_chat_received(channel: String, account_id: int, message: String, sender_name: String)', API)
        self.assertIn('func _on_world_chat_bubble_received(', MAIN)
        self.assertIn('RPChatService.show_overhead(speaker', MAIN)
        self.assertIn('remote_players.get(account_id)', MAIN)
        bubble_service = (ROOT / "scripts" / "systems" / "rp_chat_service.gd").read_text(encoding="utf-8")
        self.assertIn("var border_quad := QuadMesh.new()", bubble_service)
        self.assertIn("label.billboard = BaseMaterial3D.BILLBOARD_ENABLED", bubble_service)

    def test_admin_moderation_audit_covers_jail_text_mute_voice_mute_and_ban(self):
        for action in ['"jail": f"قام ({admin_label}) بسجن', '"mute": f"قام ({admin_label}) بكتم الدردشة', '"voice_mute": f"قام ({admin_label}) بكتم الدردشة الصوتية', '"ban": f"قام ({admin_label}) بحظر']:
            self.assertIn(action, BACKEND)
        self.assertIn('await live_world.broadcast_server(actor.server_id', BACKEND)
        self.assertIn('ChatMessage.channel.in_([channel, "system"]) if channel == "general" else ChatMessage.channel == channel', BACKEND)
        self.assertIn('admin_label = f"{actor_role} {actor_name}".strip()', BACKEND)
        self.assertIn('channel="system", message=audit_message', BACKEND)
        self.assertIn('action == "voice_mute"', BACKEND)
        self.assertIn('["كتم الصوت", "voice_mute"]', MAIN)
        self.assertIn('["رفع كتم الصوت", "voice_unmute"]', MAIN)
        self.assertIn('admin_duration_input.placeholder_text', MAIN)
        self.assertIn('duration_minutes * 60', MAIN)
        self.assertIn('Voice chat is muted by administration', BACKEND)

    def test_police_and_guard_custody_notices_show_the_correct_faction(self):
        self.assertIn('signal custody_notice(source_faction: String, reason: String, duration_seconds: int, facility: String)', API)
        self.assertIn('elif kind == "custody_notice":', API)
        self.assertIn('"source_faction":member.faction_id', BACKEND)
        self.assertIn('بسجن ({target_name}) لمدة {duration_label}', BACKEND)
        self.assertIn('قام ({authority_label} {actor_name}) بسجن ({target_name})', BACKEND)
        self.assertIn('label.text_direction = TextServer.DIRECTION_AUTO', (ROOT / "scripts" / "systems" / "rp_chat_service.gd").read_text(encoding="utf-8"))
        self.assertIn('channel="system", message=custody_message', BACKEND)
        self.assertIn('duration_label = f"{data.duration_seconds} ثانية"', BACKEND)
        self.assertIn('source_labels := {"police":"الشرطة","republican_guard":"الحرس الجمهوري"}', MAIN)
        self.assertIn('ApiClient.custody_notice.connect(_on_custody_notice)', MAIN)
        self.assertIn('show_system_notice", source, title, reason, duration_seconds', MAIN)


if __name__ == "__main__":
    unittest.main()
