"""V104 public weapon-range target course and civilian permit contracts."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
service = (ROOT / "backend/app/v104_weapon_range.py").read_text(encoding="utf-8")
world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
venues = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))

for route in (
    "/rp/weapon-range/state",
    "/rp/weapon-range/enroll",
    "/rp/weapon-range/start",
    "/rp/weapon-range/shot",
    "/rp/weapon-range/cancel",
):
    assert route in service, route

assert "SHOT_COUNT = 8" in service
assert "PASS_HITS = 6" in service
assert "PASS_SCORE = 30" in service
assert '"center": 10' in service and '"inner": 5' in service and '"outer": 2' in service
assert "MIN_SHOT_INTERVAL = 1" in service
assert "MIN_COURSE_SECONDS = 18" in service
assert "secrets.compare_digest" in service
assert "data.shot_index != stage" in service
assert "expected_target = int(order[stage])" in service
assert "score_server_ray(player, data.ray_origin, data.ray_direction, expected_target)" in service
assert "data.target_index" not in service
assert "require_range_presence(db, account, max_distance=105.0)" in service
assert "365 * 86400" in service
assert "'weapon_range_pass'" in service
combat = (ROOT / "backend/app/v24_systems.py").read_text(encoding="utf-8")
assert "def require_weapon_authority(db, account, weapon_id):" in combat
assert "SELECT id FROM v104_weapon_permits" in combat
assert "require_weapon_authority(db, account, data.weapon_id)" in combat
assert '"sidearm": 20, "smg": 12, "nonlethal": 5' in combat
assert "Target not found on this server" in combat
assert "server_issued_initial_loadout" in combat
assert "ON CONFLICT(account_id) DO UPDATE SET weapon_id=:w,ammo=:m" not in combat
assert "RETURNING ammo,reserve_ammo" in combat
assert "def require_combat_range(account, target_id, weapon_id):" in combat
assert "_v22_current_world_position(account.id)" in combat
assert "_v22_current_world_position(int(target_id))" in combat
assert '"sidearm": 45.0, "smg": 60.0, "nonlethal": 18.0, "m4": 90.0, "akm": 75.0' in combat
assert "target_medical.health = max(0, int(target_medical.health) - amount)" in combat
assert "target_medical.is_down = target_medical.health == 0" in combat
assert "لا يمكنك إطلاق النار أثناء حالة السقوط الطبي" in combat
assert "اللاعب في حالة سقوط طبي؛ يجب أن يتولى الإسعاف علاجه" in combat
assert 'INSERT INTO medical_states(account_id,health,is_down,updated_at)' in combat
assert "PlayerLicense" in service
assert "v104_weapon_range_enrollments" in service
assert "def current_enrollment(db, account_id, server_id, lock=False):" in service
assert 'server_id=:server' in service[service.index("def current_enrollment"):service.index("def permit_payload")]
assert 'str(enrollment["status"]) != "enrolled"' in service
assert 'status=\'completed\',updated_at=:now' in service
assert "legacy account-wide row as a display/compatibility mirror only" in service
assert 'FACTION_WEAPON_ASSETS = {' in combat
assert '"sidearm": ("pistol_standard", "pistol_ammo")' in combat
assert '"smg": ("smg_advanced", "smg_ammo")' in combat
assert '"m4": ("m4", "m4_ammo")' in combat
assert '"akm": ("akm", "akm_ammo")' in combat
assert "def take_faction_ammo(db, account_id, authority, quantity):" in combat
assert "take_faction_ammo(db, account.id, authority" in combat
assert "FROM faction_armory_assets" in combat
assert "Factions_armory_assets" not in combat

assert "from app.faction_armory_v68 import register_v68_armory" in backend
assert 'register_v68_armory(app, {' in backend
assert backend.index("register_v68_armory(app") < backend.index("register_v24(app")
assert "serialized_write_db_dep" in backend[backend.index("register_v24(app"):backend.index("Base.metadata.create_all", backend.index("register_v24(app"))]
assert 'func fetch_v68_faction_armory()' in api
assert '"/factions/armory"' in api
assert 'func collect_all_v68_faction_armory()' in api
assert '"/factions/armory/collect-all"' in api
assert "func equip_v24_weapon(weapon_id: String)" in api
assert "func reload_v24_weapon()" in api
assert '"/v24/combat/loadout"' in api
assert '"/v24/combat/reload"' in api
assert "v68_faction_armory_collect_all" in main
assert '"v24_loadout":' in main
assert '"v24_reload":' in main
assert "func _show_v68_faction_armory(payload: Dictionary)" in main
assert "equip_v24_weapon(selected_weapon_id)" in main
assert "reload_v24_weapon()" in main
assert "جمع كل الأسلحة والذخيرة والعتاد المتاح" in main
assert "ApiClient.fetch_v68_faction_armory()" in ui

assert "from app.v104_weapon_range import register_v104" in backend
assert "register_v104(app, engine" in backend
assert "تصريح حمل السلاح يصدر بعد اجتياز دورة مركز تدريب الرماية فقط" in backend
assert "يجب اجتياز دورة مركز تدريب الرماية قبل اعتماد تصريح حمل السلاح" in backend

for action in (
    "fetch_weapon_range_state", "enroll_weapon_range", "start_weapon_range",
    "submit_weapon_range_shot", "cancel_weapon_range",
):
    assert f"func {action}" in api, action
assert "weapon_range_session_token" in api
assert "weapon_range_next_target_index" in api

assert "func _create_weapon_training_range()" in world
assert "weapon_range_training_target" in world
assert "weapon_range_training_target_hitbox" in world
assert "func fire_weapon_range_training_shot() -> Dictionary:" in world
assert "func set_weapon_range_training_active(enabled: bool)" in world
assert "Non-lethal target scoring only" in world
assert "func open_weapon_training_terminal()" in ui
assert "v104_weapon_range_shot" in ui
assert "الهدف التالي" in ui
assert 'if role == "Weapon Training Range":' in main
assert "open_weapon_training_terminal" in main

range_venue = next(v for v in venues["venues"] if v["id"] == "weapon_training_range")
assert range_venue["role"] == "Weapon Training Range"
assert range_venue["category"] == "weapon_training_range"
assert range_venue["building_position"] == [920, 0, -1320]
assert range_venue["entry_position"] == [920, 0, -1340]
print("PASS: V104 public target range, timed course, permit issuance and legacy approval guard")



def test_weapon_range_presence_uses_live_session_not_playerstate_snapshot():
    service = (ROOT / "backend/app/v104_weapon_range.py").read_text(encoding="utf-8")
    guard = service.split("def require_range_presence", 1)[1].split("@app.get", 1)[0]
    assert "live_world.by_account.get(account_id)" in guard
    assert "current.get(\"ws\") is not websocket" in guard
    assert "live_world.last_pose.get(account_id)" in guard
    assert "max_distance" in guard
    assert "db.get(PlayerState, account.id)" not in guard
