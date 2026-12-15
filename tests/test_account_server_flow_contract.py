"""Guard the global-account -> server -> character-slot onboarding contract."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def section(source: str, start: str, end: str) -> str:
    begin = source.index(start)
    finish = source.find(end, begin + len(start))
    return source[begin:] if finish < 0 else source[begin:finish]


api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
directory = (ROOT / "backend/app/server_directory.py").read_text(encoding="utf-8")

register = section(api, "func register_account(", "\nfunc ")
assert '"email":email,"password":password' in register
assert '{"email":email,"password":password}' in register, "global account request must contain only email and password"

auth_screen = section(ui, "func _show_auth()", "\nfunc _enter_local_preview")
assert '"إنشاء حساب جديد"' in auth_screen
assert "ApiClient.register_account(_email.text.strip_edges(), _password.text)" in auth_screen

# Empty or invalid HTTP bodies must be handled without emitting Godot JSON parse errors.
response_handler = section(api, "func _on_request_completed(", "\n# V50:")
assert "response_text.strip_edges().is_empty()" in response_handler
assert "response_json.parse(response_text)" in response_handler
assert "JSON.parse_string(body.get_string_from_utf8())" not in response_handler
assert "ApiClient.create_character" not in auth_screen
assert "اسم الشخصية" not in auth_screen

auth_success = section(ui, '        "register", "login":', '        "multiplayer_servers":')
assert "ApiClient.fetch_multiplayer_servers()" in auth_success

server_screen = section(ui, "func _show_server_selection(", "\nfunc _show_character_slot")
assert "ApiClient.select_multiplayer_server(server_id" in server_screen
assert "ApiClient.fetch_characters()" in server_screen
assert "var open := status == \"online\"" in server_screen

character_screen = section(ui, "func _show_character_slot(", "\nfunc _show_player_lobby")
assert "ApiClient.create_character(clean_name)" in character_screen
assert "ApiClient.select_character(server_id)" in character_screen
assert "اسم الشخصية داخل السيرفر" in character_screen

events = section(ui, "func _on_request_finished(", "\nfunc ")
assert '"characters":' in events and "_show_character_slot" in events
assert '"character_select":' in events and "ApiClient.fetch_profile()" in events
assert '"character_create":' in events and "ApiClient.fetch_profile()" in events

assert 'os.getenv("GAME_SERVER_ID", "main")' in directory, "main/LEGACY is the default server slot"
for server_id in ['"server_id": "elite"', '"server_id": "royal"', '"server_id": "prime"']:
    assert server_id in directory, f"missing server slot: {server_id}"
assert '"world": "wise-city"' in directory
assert '"status": "configured"' in directory
assert "Only the main shard is enabled by default" in directory

print("PASS: global registration has no character name")
print("PASS: server selection happens before character-slot lookup")
print("PASS: new character creation is available only after selecting a server")
print("PASS: existing character is selected and its profile is reloaded")
print("PASS: four branded server slots share the WISE CITY world")

# The live city must be populated by connected players, not simulated pedestrians.
main_world = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
world_builder = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
assert "Pedestrian.new(" not in main_world and "CrowdNpcVisual.new(" not in main_world
assert "Pedestrian.new(" not in world_builder and "CrowdNpcVisual.new(" not in world_builder
assert "Do not spawn local pedestrian NPCs into the playable world" in main_world
print("PASS: live world and continuous city builder do not spawn pedestrian NPCs")
