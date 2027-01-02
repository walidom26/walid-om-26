#!/usr/bin/env python3
"""Static integrity checks; these do not replace importing/running the project in Godot."""
import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def require(condition, message):
    if not condition:
        raise SystemExit("FAIL: " + message)
    print("PASS: " + message)

project = (ROOT / "project.godot").read_text(encoding="utf-8")
require('run/main_scene="res://scenes/bootstrap.tscn"' in project, "lightweight bootstrap is configured as the startup scene")
require((ROOT / "scenes/main.tscn").is_file(), "full city scene remains available after bootstrap")
require((ROOT / "scenes/bootstrap.tscn").is_file(), "lightweight bootstrap scene exists")
require('GameCore="*res://scripts/systems/game_core.gd"' in project, "GameCore autoload configured")
scene = (ROOT / "scenes/main.tscn").read_text(encoding="utf-8")
require("res://scripts/main.gd" in scene, "main scene references main script")
for rel in ["scripts/main.gd", "scripts/player.gd", "scripts/vehicle.gd", "scripts/systems/game_core.gd", "scripts/systems/economy_transactions.gd", "scripts/systems/faction_rules.gd", "scripts/systems/vehicle_ownership.gd"]:
    require((ROOT / rel).is_file(), f"required file exists: {rel}")
world = json.loads((ROOT / "data/world_catalog.json").read_text(encoding="utf-8"))
require("factions" in world and "locations" in world and "vehicles" in world, "world catalog has core sections")
factions = {str(f.get("id")): f for f in world["factions"]}
require("police" in factions and "republican_guard" in factions, "Police and Republican Guard are catalogued")
require("civil_protection" not in factions, "Civil Protection faction is absent")
require("swat" in factions and factions["swat"].get("parent") == "police", "SWAT is subordinate to Police")
for asset in (ROOT / "assets/textures").glob("*.png"):
    require(asset.stat().st_size > 1000, f"texture asset non-empty: {asset.name}")
print("Static checks passed. Godot import/runtime and multiplayer tests remain required.")

for rel in [
    "scripts/systems/account_service.gd",
    "scripts/systems/vehicle_registry.gd",
    "scripts/systems/court_service.gd",
    "scripts/systems/admin_service.gd",
    "scripts/systems/chat_service.gd",
]:
    require((ROOT / rel).is_file(), f"V09 service exists: {rel}")
for autoload in ["AccountService", "VehicleRegistry", "CourtService", "AdminService", "ChatService"]:

    require(f'{autoload}="*res://scripts/systems/' in project, f"{autoload} autoload configured")
require('PhoneService="*res://scripts/systems/phone_service.gd"' not in project, "unused offline phone prototype is not loaded as a game service")
phone_api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
require("func send_phone_message(" in phone_api and "func fetch_phone_messages(" in phone_api, "phone messaging uses authenticated backend API methods")
vehicles = json.loads((ROOT / "data/vehicles_catalog.json").read_text(encoding="utf-8"))
require(vehicles.get("release") == "V63", "vehicle catalogue release is V63")
require(len(vehicles.get("classes", [])) >= 15, "vehicle catalogue has 15+ classes")
print("V09 static checks passed. This still does not prove Godot parser/runtime correctness.")

# Release metadata must stay synchronized across the Godot project, Android export and Arabic README.
export_preset = (ROOT / "export_presets.cfg").read_text(encoding="utf-8")
readme = (ROOT / "README_AR.md").read_text(encoding="utf-8")
require('config/description="WISE CITY RP V63' in project, "project metadata is V63")
require('version/name="0.63.0"' in export_preset, "Android version name is 0.63.0")
require('version/code=63' in export_preset, "Android version code is 63")
require("# WISE CITY RP — V63" in readme, "Arabic README header is V63")

require((ROOT / "scripts/systems/network_session.gd").is_file(), "ENet session scaffold exists")
require('NetworkSession="*res://scripts/systems/network_session.gd"' in project, "NetworkSession autoload configured")

require((ROOT / "scripts/systems/api_client.gd").is_file(), "Godot REST API client exists")
require('ApiClient="*res://scripts/systems/api_client.gd"' in project, "ApiClient autoload configured")
require((ROOT / "backend/app/main.py").is_file(), "backend API source exists")
require((ROOT / "backend/docker-compose.yml").is_file(), "PostgreSQL deployment compose exists")
for rel in ["backend/app/main.py", "backend/sql/schema_postgresql.sql", "backend/tests/smoke_test.py", "docs/IMPLEMENTATION_STATUS_V11_AR.md"]:
    require((ROOT / rel).is_file(), f"V11 file exists: {rel}")
backend_source = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
require(not any(str(job.get("id")) == "fisher" for job in world.get("jobs", [])), "fishing job is absent from world catalog")
job_catalog_source = backend_source.split("JOB_CATALOG_V22 = {", 1)[1].split("\nclass V22EconomyAudit", 1)[0]
require('"fisher":' not in job_catalog_source, "fishing job is absent from backend job catalog")
for route in ["/ws/world/{room}", "/jobs/complete", "/factions/apply", "/vehicles/buy", "/properties/buy", "/chat/messages", "/admin/tickets", "/support/tickets"]:
    require(route in backend_source, f"V11 backend route exists: {route}")
print("V11 static integrity checks passed; Godot runtime still requires device verification.")

# V12 server feature routes and content catalog checks
v12_routes = ["/friends/request", "/dispatch/calls", "/court/cases", "/auction/listings", "/business/collect", "/factions/salary", "/properties/{property_id}/access", "/character/appearance", "/vehicles/{vehicle_id}/service", "/inventory/use"]
for route in v12_routes:
    require(route in backend_source, f"V12 backend route exists: {route}")
roleplay = json.loads((ROOT / "data/roleplay_catalog_v12.json").read_text(encoding="utf-8"))
require(len(roleplay["world_regions"]) >= 10, "V12 world region content catalog exists")
require(any(f["id"] == "republican_guard" for f in roleplay["factions"]), "V12 Republican Guard ranks catalogued")
require(any(f["id"] == "swat" and f["parent"] == "police" for f in roleplay["factions"]), "V12 SWAT remains a Police unit")
require("civil_protection" not in [f["id"] for f in roleplay["factions"]], "V12 does not add Civil Protection")
require((ROOT / "docs/IMPLEMENTATION_STATUS_V12_AR.md").is_file(), "V12 implementation status document exists")
print("V12 static integrity checks passed; Godot runtime still requires device verification.")

require((ROOT / "backend/migrations/V12_SQLITE_FROM_V11.sql").is_file(), "V12 SQLite migration for existing V11 database exists")

# V13 backend/API bridge additions
for route in ["/licenses/request", "/admin/licenses", "/player-reports", "/admin/player-reports", "/gangs/territories", "/rewards/daily"]:
    require(route in backend_source, f"V13 backend route exists: {route}")
api_client = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
for method in ["request_driving_license", "submit_player_report", "fetch_gang_territories", "claim_daily_reward", "review_license_request"]:
    require(f"func {method}" in api_client, f"Godot API bridge method exists: {method}")
for rel in ["backend/migrations/V13_SQLITE_FROM_V12.sql", "backend/migrations/V13_POSTGRES_FROM_V12.sql", "docs/IMPLEMENTATION_STATUS_V13_AR.md"]:
    require((ROOT / rel).is_file(), f"V13 delivery file exists: {rel}")
print("V13 static integrity checks passed; Godot runtime and Android export still require device testing.")

# V15: phone inbox, crafting, achievements and player-to-player item market.
v15_routes = [
    '/phone/messages', '/phone/messages/{message_id}/read',
    '/crafting/recipes', '/crafting/craft',
    '/progression/achievements', '/progression/achievements/{achievement_key}/claim',
    '/market/trades', '/market/trades/{listing_id}/buy', '/market/trades/{listing_id}/cancel',
    '/admin/players', '/admin/players/{target_account_id}', '/admin/players/teleport',
]
backend_source = (ROOT / 'backend/app/main.py').read_text(encoding='utf-8')
for route in v15_routes:
    assert route in backend_source, f'Missing V15 route: {route}'
    print(f'PASS: V15 backend route exists: {route}')
api_source = (ROOT / 'scripts/systems/api_client.gd').read_text(encoding='utf-8')
for method in ['send_phone_message', 'fetch_phone_messages', 'mark_phone_message_read', 'craft_item', 'fetch_achievements', 'claim_achievement', 'create_player_trade', 'buy_player_trade', 'cancel_player_trade', 'fetch_admin_players', 'fetch_admin_player_detail', 'admin_teleport_player']:
    assert f'func {method}(' in api_source, f'Missing V15 Godot API bridge method: {method}'
    print(f'PASS: V15 Godot API bridge method exists: {method}')
for path in ['backend/migrations/V15_SQLITE_FROM_V14.sql','backend/migrations/V15_POSTGRES_FROM_V14.sql','backend/tests/v15_test.py','docs/IMPLEMENTATION_STATUS_V15_AR.md','docs/CHANGELOG_V15_AR.md']:
    assert (ROOT / path).is_file(), f'Missing V15 delivery file: {path}'
    print(f'PASS: V15 delivery file exists: {path}')
print('V15 static integrity checks passed; Godot runtime and Android export still require device testing.')

# V17 delivery integrity checks
root = Path(__file__).resolve().parents[1]
for rel in [
    "backend/migrations/V17_SQLITE_FROM_V16.sql",
    "backend/migrations/V17_POSTGRES_FROM_V16.sql",
    "backend/tests/v17_test.py",
    "docs/IMPLEMENTATION_STATUS_V17_AR.md",
    "docs/CHANGELOG_V17_AR.md",
]:
    assert (root / rel).is_file(), f"Missing V17 delivery file: {rel}"
api = (root / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
for method in ["fetch_faction_capabilities", "authorize_faction_action", "fetch_guard_headquarters_access", "grant_guard_vehicle_permit", "fetch_admin_faction_members", "assign_admin_faction_unit", "set_admin_faction_rank"]:
    assert f"func {method}(" in api, f"Missing Godot API method: {method}"
print("PASS: V17 delivery files and Godot API methods")

# V18: procedural rig, connected districts, zone-policy endpoints and migration files.
for rel in [
    "scripts/character_visual.gd",
    "backend/migrations/V18_SQLITE_FROM_V17.sql",
    "backend/migrations/V18_POSTGRES_FROM_V17.sql",
    "backend/tests/v18_test.py",
    "docs/IMPLEMENTATION_STATUS_V18_AR.md",
    "docs/CHANGELOG_V18_AR.md",
]:
    require((ROOT / rel).is_file(), f"V18 delivery file exists: {rel}")
character_source = (ROOT / "scripts/character_visual.gd").read_text(encoding="utf-8")
require("Skeleton3D" in character_source and '"LeftUpperLeg"' in character_source and '"RightUpperArm"' in character_source, "V18 articulated Skeleton3D rig and limb bones exist")
require('CHARACTER_CREATOR_FACTORY' in character_source and 'CHARACTER_CREATOR_BODY_PATH' in character_source and 'CHARACTER_CREATOR_FACTORY.apply_outfit(' in character_source, "live civilian CharacterVisual uses the real CC0 skinned clothing and hair factory")
require('target_path := CHARACTER_CREATOR_BODY_PATH' in character_source and 'charactercreator_model_active = target_path == CHARACTER_CREATOR_BODY_PATH' in character_source, "civilian players use the modular 53-bone CharacterCreator body while faction duty models remain separate")
require('tests/test_character_visual_wardrobe_runtime.gd' in (ROOT / ".github/workflows/android-build.yml").read_text(encoding="utf-8"), "Android CI runs the live player wardrobe binding test")
main_source = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
require('vehicle.visible = true' in main_source and 'vehicle.visible = false' in main_source, "server vehicle lifecycle restores visible vehicles on spawn and hides them after successful storage/return")
require('vehicle.set_physics_process(false)' in main_source and 'vehicle.collision_layer = 0' in main_source and 'vehicle.collision_mask = 0' in main_source, "stored faction and personal vehicles are removed from physics until server dispatch")
require('_vehicle_collision_layer_before_storage' in main_source and '_vehicle_collision_mask_before_storage' in main_source, "vehicle physics layers are restored from their original configuration on dispatch")
world_expansion_source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
require("WORLD_EXPANSION" in main_source and "world_expansion.call(" in main_source and '"build_world"' in main_source, "continuous metropolitan world builder is mounted in the live game")
require("func _create_complete_city()" in world_expansion_source and "CITY_NEIGHBORHOOD_COUNT := 5" in world_expansion_source, "continuous world contains the complete 25-neighborhood city")
require("SECTOR_CENTERS" not in world_expansion_source and "_unload_sector" not in world_expansion_source, "legacy sector streaming is absent from the continuous world")
require('"Winter Palace"' in main_source and '"Mountain Military"' in main_source, "V18 winter and mountain interiors are addressable")
for route in ["/admin/world-zones", "/world-zones", "/world-zones/me", "/combat/authorize"]:
    require(route in backend_source, f"V18 backend route exists: {route}")
for method in ["fetch_world_zones", "fetch_my_world_zone", "request_combat_authorization"]:
    require(f"func {method}(" in api_source, f"V18 Godot API bridge method exists: {method}")
require(any(x["id"] == "winter_palace" for x in world["locations"]), "V18 winter palace location catalogued")
require(any(x["id"] == "mountain_outpost" for x in world["locations"]), "V18 mountain outpost location catalogued")
print("V18 static integrity checks passed; Godot parser/runtime and Android export remain unverified.")

# V23 official factions: API enforcement, Godot bridge, migration, acceptance test and audit documents.
v23_module = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
for route in ["/v23/factions/catalog", "/v23/police/actions", "/v23/army/missions", "/v23/guard/headquarters", "/v23/ems/treat"]:
    require(route in v23_module, f"V23 backend route exists: {route}")
for method in ["fetch_v23_faction_catalog", "perform_v23_police_action", "issue_v23_police_fine", "create_v23_army_mission", "fetch_v23_guard_headquarters", "treat_v23_ems_patient"]:
    require(f"func {method}(" in api_source, f"V23 Godot API bridge method exists: {method}")
for rel in ["backend/tests/v23_test.py", "backend/migrations/V23_SQLITE_FROM_V22.sql", "backend/migrations/V23_POSTGRES_FROM_V22.sql", "docs/CHANGELOG_V23_AR.md", "docs/AUDIT_V23_AR.md", "docs/IMPLEMENTATION_STATUS_V23_AR.md"]:
    require((ROOT / rel).is_file(), f"V23 delivery file exists: {rel}")
print("V23 static integrity checks passed; visual world interaction and Android export remain unverified.")

# V26.2 integration: real admin/social bridges and world presentation wiring.
v26_source = (ROOT / "backend/app/v26_world.py").read_text(encoding="utf-8")
for route in ["/social/gifts", "/social/groups", "/social/groups/{group_id}/leave", "/social/groups/{group_id}/members/{member_id}"]:
    require(route in v26_source, f"V26.2 backend route exists: {route}")
for method in ["gift_history", "groups", "group_detail", "leave_group", "group_member_action"]:
    require(f"func {method}" in (ROOT / "scripts/systems/v26_world_service.gd").read_text(encoding="utf-8"), f"V26.2 Godot bridge method exists: {method}")
for rel in ["scripts/systems/admin_dashboard.gd", "scripts/systems/v26_social_dashboard.gd", "assets/asset_manifest.json", "docs/AUDIT_V26.2_AR.md", "README_AR.md"]:
    require((ROOT / rel).is_file(), f"V26.2 delivery file exists: {rel}")
main_v262 = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
require("_apply_world_state" in main_v262 and "world_sun.shadow_enabled" in main_v262, "V26.2 world presentation and graphics settings are wired")
print("V26.2 static integration checks passed; device/Android/audio-server tests remain external.")

# V27.1.2 original vehicle asset pack and runtime integration.
vehicle_assets = json.loads((ROOT / "assets/models/vehicles/vehicle_asset_manifest.json").read_text(encoding="utf-8"))
original_vehicle_assets = [item for item in vehicle_assets.get("vehicles", []) if str(item.get("license", "")).startswith("Original WISE CITY RP")]
attributed_vehicle_assets = [item for item in vehicle_assets.get("vehicles", []) if str(item.get("license", "")).startswith("CC BY 4.0")]
require(vehicle_assets.get("count") == 36 and len(vehicle_assets.get("vehicles", [])) == 36, "V27.1.2 includes 36 total vehicle GLBs")
require(len(original_vehicle_assets) == 25, "V27.1.2 includes 25 original WISE CITY RP vehicle GLBs")
require(len(attributed_vehicle_assets) == 10 and all(item.get("source_license") for item in attributed_vehicle_assets), "V27.1.2 includes 10 separately attributed CC BY vehicle GLBs")
require((ROOT / "scripts/vehicle_visual_factory.gd").is_file(), "V27.1.2 vehicle visual factory exists")
main_source = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
require("VEHICLE_VISUAL_FACTORY.apply_model(vehicle, model_id" in main_source, "Owned vehicle spawn loads model-specific GLB")
require("VEHICLE_VISUAL_FACTORY.apply_model(vehicle, faction_model_id" in main_source, "Faction vehicle dispatch loads faction-specific GLB")
require((ROOT / "tools/generate_vehicle_fleet.py").is_file(), "V27.1.2 original vehicle generator included")
print("V27.1.2 vehicle asset integration static checks passed; Godot import/runtime remains unverified in this environment.")
require('معاينة شكل المركبة المحددة في العالم' in main_source, "V27.1.2 local civilian vehicle preview control exists")
require('معاينة مركبة الفصيل المحددة' in main_source, "V27.1.2 local faction vehicle preview control exists")

# Continuous metropolitan world: verify the current mainline architecture rather than retired V37 sector landmarks.
world_expansion_source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
require('WORLD_EXPANSION = preload("res://scripts/world_expansion.gd")' in main_source, "continuous world expansion script is integrated into the main scene")
require('world_expansion.call("build_world")' in main_source, "continuous metropolitan world is built at startup")
require('func _create_complete_city()' in world_expansion_source, "continuous metropolitan city builder exists")
require('CITY_NEIGHBORHOOD_COUNT := 5' in world_expansion_source and 'CITY_NEIGHBORHOOD_SPACING := 1250.0' in world_expansion_source, "continuous city has a 5x5 neighborhood layout at 1.25 km spacing")
require('WORLD_SIZE := Vector2(9000.0, 8500.0)' in world_expansion_source, "continuous world bounds are 9 km by 8.5 km (76.5 km²)")
require("player.position = Vector3(125.0, 0.15, -1125.0)" in main_source, "player starts in the reserved Civic Center park, not on the road junction")
auth_ui_source = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
require("func _validate_login() -> bool:" in auth_ui_source and "func _enter_local_preview" not in auth_ui_source and "GameCore.save_local()" not in auth_ui_source, "account entry requires validated credentials and has no local guest bypass")
require("absf(candidate.x) < 4500.0" in main_source and "absf(candidate.z) < 4250.0" in main_source, "saved player positions are validated against full world bounds rather than a 260 m radius")
require("if (row + col) % 3 == 0:" in world_expansion_source and "var park_center := center + Vector3(125.0, -0.03, 125.0)" in world_expansion_source, "Civic Center spawn corresponds to a generated neighborhood park")
require('MAINLAND_SIZE := Vector2(6800.0, 7000.0)' in world_expansion_source, "continuous city mainland is separated from the three offshore landmasses")
require((api_client.count("func set_owned_vehicle_lock(") == 1), "owned vehicle lock API method is declared exactly once")
require('"ConnectedDriveableRoadNetwork"' in world_expansion_source and 'shape.set_faces(_road_faces)' in world_expansion_source, "continuous roads have a collision mesh")
require('func _create_airport_access_and_runway()' in world_expansion_source and 'func _create_opposite_coast_port()' in world_expansion_source, "airport island bridge and opposite-coast port builders exist")
require('func _register_region_catalog()' in world_expansion_source and '"capture_territory"' in world_expansion_source, "continuous world registers functional capture territories")
require((ROOT / "tests/test_world_expansion_runtime.gd").is_file(), "continuous world Godot runtime test exists")
require("SECTOR_CENTERS" not in world_expansion_source and "_unload_sector" not in world_expansion_source, "retired sector unload architecture is absent")
require('AMUSEMENT_ISLAND_CENTER := Vector3(1750.0, 0.0, 3850.0)' in world_expansion_source and 'func _create_amusement_island()' in world_expansion_source, "separate amusement island and dedicated access bridge are built")
require('"airport_water_gap_m"' in world_expansion_source and '"port_water_gap_m"' in world_expansion_source and '"amusement_water_gap_m"' in world_expansion_source, "airport, port and amusement island water gaps are measured")
require('func _create_six_gang_headquarters()' in world_expansion_source and world_expansion_source.count('"id":"gang_hq_') == 6, "six distinct gang headquarters are registered")
require('hq.set_meta("hq_id", hq_no)' in world_expansion_source and 'hq.set_meta("gang_capacity", 6)' in world_expansion_source, "each physical HQ hosts six private gang rooms")
require(world_expansion_source.count('"gang", Vector3(') == 3, "exactly three capture territories are registered")
require('Vector3(-4200,0,0)' in world_expansion_source and 'Vector3(0,0,-3200)' in world_expansion_source and 'Vector3(0,0,0)' in world_expansion_source, "capture squares are distributed across the port, northern mountain and city")
require('"harbor_yard": (-4200.0, 0.0, 120.0)' in (ROOT / "backend/app/main.py").read_text(encoding="utf-8") and '"desert_relay": (0.0, -3200.0, 120.0)' in (ROOT / "backend/app/main.py").read_text(encoding="utf-8"), "backend capture validation uses the matching world coordinates")
print("Continuous metropolitan world static checks passed; Godot runtime and Android device validation remain external.")

# Current continuous-world GLB audit: validate the actual assets referenced by its builder.
import re
world_source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
city_asset_paths = sorted(set(re.findall(r'_add_city_asset\("([^"]+\.glb)"', world_source) + re.findall(r'"asset"\s*:\s*"([^"]+\.glb)"', world_source)))
require(len(city_asset_paths) >= 10, "continuous city references 10+ detailed GLB assets")
require('func _create_civic_faction_landmarks()' in world_source, "separate civic and faction HQ exteriors are integrated")
for relative in city_asset_paths:
    # Builder dictionaries may store paths relative to a dedicated asset pack.
    # Costa Vista props are loaded by _add_costa_vista_prop(), which prefixes
    # assets/models/user_pack/costa_vista_cc0/ at runtime; ordinary city GLBs
    # are loaded from assets/models/.
    asset_candidates = [ROOT / "assets/models" / relative]
    if relative.startswith("models/props/"):
        asset_candidates.append(ROOT / "assets/models/user_pack/costa_vista_cc0" / relative)
    asset_path = next((candidate for candidate in asset_candidates if candidate.is_file()), asset_candidates[0])
    require(asset_path.is_file(), f"continuous city GLB exists: {relative}")
    if asset_path.is_file():
        require(asset_path.stat().st_size > 1_000, f"continuous city GLB is hydrated and non-empty: {relative}")
print("Continuous-world GLB integrity checks passed; visual quality and Android GPU performance still require runtime review.")

# V49 adaptive world ambience: server clock/weather controls the existing city sound bed.
world_audio_source = (ROOT / "scripts/systems/world_audio.gd").read_text(encoding="utf-8")
require('func set_world_state(hour: float, weather: String)' in world_audio_source, "V49 ambient audio accepts authoritative world time and weather")
require('DAY_VOLUME_DB' in world_audio_source and 'NIGHT_VOLUME_DB' in world_audio_source, "V49 ambient audio differentiates day and night")
require('"storm"' in world_audio_source and 'STORM_VOLUME_DB' in world_audio_source, "V49 storm ambience is reduced independently")
require('world_audio.call("set_world_state", hour, world_weather)' in main_source, "V49 main world state drives adaptive ambience")
require('WORLD_AUDIO_SCRIPT = preload("res://scripts/systems/world_audio.gd")' in main_source, "V49 world ambience service remains integrated")
ambience_asset = ROOT / "assets/audio/world/city_ambience_loop.wav"
require(ambience_asset.is_file(), "V49 city ambience WAV asset is present")
if ambience_asset.is_file():
    ambience_bytes = ambience_asset.read_bytes()
    require(len(ambience_bytes) > 10_000, "V49 ambience audio is hydrated from Git LFS, not a pointer stub")
    require(ambience_bytes[:4] == b"RIFF" and ambience_bytes[8:12] == b"WAVE", "V49 ambience asset has a valid WAV container header")
print("V49 adaptive ambient audio static checks passed; actual speaker mix and mobile performance still require device testing.")

# V50: streamed street lamps now emit warm light only after the authoritative
# day/night state switches the city to night mode.
world_lighting_source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
require('func set_night_lighting(enabled: bool)' in world_lighting_source, "V50 streamed world exposes day/night lamp control")
require('OmniLight3D.new()' in world_lighting_source and 'glow.omni_range = 13.0' in world_lighting_source, "V50 street lamps use short-range real light sources")
require('glow.shadow_enabled = false' in world_lighting_source, "V50 mobile street lights avoid per-lamp shadow cost")
require('bulb_material.emission_enabled = true' in world_lighting_source and 'bulb_material.emission_energy_multiplier = 2.0' in world_lighting_source, "V50 street lamps have a warm emissive visible bulb")
require('glow.visible = _night_lighting_enabled' in world_lighting_source, "V50 newly streamed street lights inherit current night state")
require('world_expansion.call("set_night_lighting", on)' in main_source, "V50 authoritative day/night state controls streamed street lights")
print("V50 mobile street-light integration static checks passed; night exposure and frame rate still require device review.")

# CI must not invoke Blender for source-only .blend files. All runtime scenes use
# imported GLB equivalents; Godot's documented project setting disables .blend import.
project_config = (ROOT / "project.godot").read_text(encoding="utf-8")
require("import/blender/enabled=false" in project_config, "CI disables optional Blender source import without removing source files")
require('boot_splash/image="res://assets/ui/icon.png"' in project_config, "Godot boot splash uses a supported WISE CITY PNG brand image")


# V51: activate the existing CC0 coastal foliage pack instead of primitive tree crowns.
world_v51 = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
costa_catalog = json.loads((ROOT / "assets/models/user_pack/costa_vista_cc0/ASSET_CATALOG.json").read_text(encoding="utf-8"))
costa_license = (ROOT / "assets/models/user_pack/costa_vista_cc0/LICENSE.txt").read_text(encoding="utf-8")
require('models/nature/palm_tall.glb' in world_v51, "V51 detailed CC0 palm model is wired into streamed city trees")
require('models/nature/plant_agave.glb' in world_v51, "V51 CC0 agave models are wired into desert and mountain landscaping")
require('func _add_costa_vista_prop(' in world_v51 and 'bounds.size.y' in world_v51, "V51 imported foliage is fitted using measured model bounds")
require('roughness_texture = load(roughness_path)' in world_v51, "V51 ground PBR materials use the available roughness maps")
require('anchor.set_meta("asset_license", "CC0 1.0")' in world_v51, "V51 runtime foliage carries explicit CC0 provenance metadata")
require(costa_catalog.get("license") == "CC0 1.0 Universal" and "Creative Commons Zero" in costa_license, "V51 foliage pack has an explicit CC0 license")
for foliage in ["models/nature/palm_tall.glb", "models/nature/plant_agave.glb"]:
    foliage_path = ROOT / "assets/models/user_pack/costa_vista_cc0" / foliage
    require(foliage_path.is_file() and foliage_path.stat().st_size > 100_000, f"V51 CC0 foliage is hydrated: {foliage}")
print("V51 licensed foliage and PBR integration checks passed; imported appearance and Android frame time still require runtime review.")

# V51: prevent regression to primitive cylinder/sphere city trees.
tree_fn_start = world_v51.index("func _add_tree(")
tree_fn_end = world_v51.index("func _create_costa_vista_foliage(", tree_fn_start)
tree_fn = world_v51[tree_fn_start:tree_fn_end]
require('_add_costa_vista_prop("models/nature/palm_tall.glb"' in tree_fn, "V51 city tree placements instantiate the CC0 palm GLB")
require('_tree_crowns.append' not in tree_fn and '_tree_trunks.append' not in tree_fn, "V51 primitive spherical tree placeholders are no longer generated")
require('anchor.add_to_group("world_costa_vista_foliage")' in world_v51, "V51 foliage instances expose a runtime verification group")


# V53: the licensed civilian crowd pack must contain real hydrated GLBs,
# provenance, and the three embedded movement clips; these assets are not spawned as ambient pedestrians.
crowd_root = ROOT / "assets/models/user_pack/vinish_casual_people"
crowd_manifest = json.loads((crowd_root / "manifest.json").read_text(encoding="utf-8"))
crowd_license = (crowd_root / "LICENSE.txt").read_text(encoding="utf-8")
crowd_visual_source = (ROOT / "scripts/crowd_npc_visual.gd").read_text(encoding="utf-8")
require(crowd_manifest.get("count") == 12 and len(crowd_manifest.get("models", [])) == 12, "V53 includes 12 licensed civilian NPC models")
require(crowd_manifest.get("license") == "CC BY 4.0" and "vinish.dev" in crowd_license, "V53 civilian NPC attribution and CC BY 4.0 notice are present")
require(crowd_manifest.get("embedded_animations") == ["Idle", "Walk", "Run"], "V53 civilian NPC pack documents its embedded movement clips")
require("func _build_pedestrians" not in main_source and "CityPedestrian_" not in main_source and "pedestrians.append" not in main_source, "multiplayer world has no ambient pedestrian NPC spawner; only connected human players populate it")
require("AnimationPlayer" in crowd_visual_source and "set_motion" in crowd_visual_source, "V53 civilian NPC visual controller drives embedded animations")
for record in crowd_manifest.get("models", []):
    model_path = crowd_root / str(record.get("file", ""))
    require(model_path.is_file(), f"V53 civilian model exists: {record.get('id')}")
    if model_path.is_file():
        model_bytes = model_path.read_bytes()
        require(len(model_bytes) > 100_000 and model_bytes[:4] == b"glTF", f"V53 civilian model is a hydrated GLB: {record.get('id')}")
        model_lower = model_bytes.lower()
        require(all(clip in model_lower for clip in (b"idle", b"walk", b"run")), f"V53 civilian model contains Idle/Walk/Run clips: {record.get('id')}")
print("V53 civilian NPC asset, attribution, hydration and integration checks passed; visual quality and Android frame time still require device review.")


# V53: interior furniture is a real hydrated licensed GLB pack and is used by interiors.
furniture_root = ROOT / "assets/models/user_pack/vinish_interior_furniture"
furniture_manifest = json.loads((furniture_root / "manifest.json").read_text(encoding="utf-8"))
furniture_license = (furniture_root / "LICENSE.txt").read_text(encoding="utf-8")
require(furniture_manifest.get("license") == "CC BY 4.0", "V53 interior furniture CC BY 4.0 provenance is recorded")
require("vinish.dev" in furniture_license, "V53 interior furniture attribution notice is present")
require(furniture_manifest.get("packs", {}).get("chairs", {}).get("count") == 14, "V53 includes 14 chair models")
require(furniture_manifest.get("packs", {}).get("sofas", {}).get("count") == 12, "V53 includes 12 sofa models")
require("_add_vinish_furniture" in main_source and "world_vinish_interior_furniture" in main_source, "V53 interior furniture helper is integrated into the game")
for category in ["chairs", "sofas"]:
    records = furniture_manifest.get("packs", {}).get(category, {}).get("models", [])
    for model_id in records:
        model_path = furniture_root / category / (str(model_id) + ".glb")
        require(model_path.is_file(), f"V53 furniture model exists: {category}/{model_id}")
        if model_path.is_file():
            model_bytes = model_path.read_bytes()
            require(len(model_bytes) > 100_000 and model_bytes[:4] == b"glTF", f"V53 furniture GLB is hydrated: {category}/{model_id}")
            require(b"vinish.dev" in model_bytes.lower(), f"V53 furniture attribution metadata is embedded: {category}/{model_id}")
print("V53 interior furniture asset, attribution, hydration and integration checks passed.")


# V63 beta release UI metadata must match the Android package version.
require('title.text = "WISE CITY RP  •  V63"' in main_source, "V63 HUD version label matches project and Android package")
print("V63 beta release metadata checks passed; APK export and physical-device testing remain required.")


# V64: local-only RP state must survive app restarts; rejected fishing gameplay stays absent.
game_core_source = (ROOT / "scripts/systems/game_core.gd").read_text(encoding="utf-8")
jobs_source = (ROOT / "scripts/systems/jobs_system.gd").read_text(encoding="utf-8")
require('"auction":auction' in game_core_source and '"chat_history":chat_history' in game_core_source, "V64 local save persists auction and chat history")
require('if parsed.has("auction") and parsed.auction is Dictionary' in game_core_source, "V64 local load restores validated auction state")
require('if parsed.has("chat_history") and parsed.chat_history is Array' in game_core_source, "V64 local load restores bounded chat history")
require('    save_local()' in game_core_source.split("func add_chat(",1)[1].split("func start_auction(",1)[0], "V64 chat messages are saved after updates")
require('    save_local()' in game_core_source.split("func place_auction_bid(",1)[1].split("func finish_auction(",1)[0], "V64 auction bids are saved after updates")
require('"fisher"' not in jobs_source and '"fisher":' not in jobs_source, "V64 local job catalog excludes the rejected fishing job")
print("V64 local persistence and job-catalog regression checks passed; Godot runtime validation remains required.")


# V65: car challenge league is connected to the in-game phone; no fishing references remain.
api_client_source = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
challenge_course_source = (ROOT / "scripts/systems/challenge_course_manager.gd").read_text(encoding="utf-8")
require('func fetch_challenge_catalog()' in api_client_source, "V65 API client can fetch challenge events")
require('func join_car_challenge(event_id: String)' in api_client_source, "V65 API client can register for a car challenge")
require('func start_car_challenge(event_id: String)' in api_client_source, "V65 API client can start a registered challenge")
require('func submit_car_challenge_checkpoint(checkpoint_index: int)' in api_client_source, "V65 API client submits ordered checkpoints")
require('func fetch_car_challenge_leaderboard(event_id: String)' in api_client_source, "V65 API client can fetch challenge leaderboard")
require('CHALLENGE_COURSE_SCRIPT.new()' in main_source and '_on_car_challenge_checkpoint_reached' in main_source, "V65 main scene instantiates and listens to the local race course")
require('_build_challenge_panel(root)' in main_source and '"car_racing"' in main_source, "V65 phone menu exposes the car racing panel")
require('ApiClient.start_car_challenge(active_challenge_event_id)' in main_source, "V65 race start is connected to authenticated server registration")
require('ApiClient.submit_car_challenge_checkpoint(checkpoint_index)' in main_source, "V65 local gates submit checkpoints to the backend")
require('func confirm_checkpoint(checkpoint_index: int, accepted: bool)' in challenge_course_source, "V65 race gates advance only after server acknowledgement")
require("صياد" not in main_source and "fisher" not in jobs_source, "V65 rejected fishing gameplay is absent from local player-facing systems")
print("V65 car challenge client integration checks passed; server position proof, rewards and live device testing remain release gates.")


# V63 showroom presentation must match the server's public vehicle categories.
main_gd = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
showroom_block = main_gd.split("func _showroom_models_for_role(role: String) -> Array[String]:", 1)[1].split("\n\nfunc _showroom_model_label", 1)[0]
showroom_contract = {
    "Standard Dealership": ["compact_sedan", "economy_hatch", "family_sedan", "family_suv", "pickup", "offroad_4x4", "electric_sedan", "taxi_sedan"],
    "Luxury Dealership": ["luxury_sedan", "luxury_limousine"],
    "Motorcycle Dealership": ["sport_motorcycle", "chopper_motorcycle", "scooter_motorcycle", "moped_motorcycle", "enduro_motorcycle"],
    "Sports Dealership": ["sport_coupe", "grand_tourer", "drag_coupe", "track_day_coupe", "rear_engine_sports_coupe"],
    "Legendary Dealership": ["hypercar", "spectral_gt_rs"],
    "Commercial Dealership": ["delivery_van"],
}
all_showroom_models = []
for role, model_ids in showroom_contract.items():
    match = re.search(r'(?m)^\s*"' + re.escape(role) + r'":\s*\n\s*return \[([^\]]*)\]', showroom_block)
    assert match, f"Missing showroom inventory for {role}"
    returned = match.group(1)
    for model_id in model_ids:
        assert f'"{model_id}"' in returned, f"{model_id} missing from {role}"
    all_showroom_models.extend(re.findall(r'"([^"]+)"', returned))
    print(f"PASS: {role} dealership inventory is complete")
assert len(all_showroom_models) == len(set(all_showroom_models)), "A civilian model must not appear in multiple dealership interiors"
backend_main_source = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
vehicle_catalog_block = backend_main_source.split("VEHICLE_CATALOG = {", 1)[1].split("\n}\nFACTION_FLEET", 1)[0]
backend_public_models = set()
for vehicle_match in re.finditer(r'(?m)^\s*"([^"]+)":\s*\{"name":.*?"price":(\d+).*?"category":"[^"]+"([^}]*)\}', vehicle_catalog_block):
    model_id, price_text, trailing_fields = vehicle_match.groups()
    if int(price_text) > 0 and '"faction"' not in trailing_fields:
        backend_public_models.add(model_id)
assert set(all_showroom_models) == backend_public_models, (
    f"Dealership displays must exactly cover backend public vehicles; "
    f"missing={sorted(backend_public_models - set(all_showroom_models))}, "
    f"extra={sorted(set(all_showroom_models) - backend_public_models)}"
)
print("PASS: in-world dealership inventories exactly match backend public vehicle catalog")
assert not ({"police_sedan", "army_transport", "guard_suv", "ems_van", "mechanic_tow"} & set(all_showroom_models)), "Faction fleet vehicles must not appear in civilian showrooms"
print("PASS: dealership inventories contain no duplicates or faction fleet vehicles")
require("MISSION_ONLY_VEHICLE_MODELS = frozenset({\"city_bus\", \"cargo_truck\"})" in backend_main_source,
        "city buses and cargo trucks are explicitly reserved for mission dispatch")
require('def is_motorcycle_vehicle(model_id: str) -> bool:' in backend_main_source
        and 'get("category") == "motorcycle"' in backend_main_source,
        "only catalogue-classified motorcycles are exempt from a driving licence")
require('require_vehicle_driving_license(db, account.id, row)' in backend_main_source,
        "cars and occupational vehicles remain licence-gated on server vehicle operations")
require("is_mission_only_vehicle(data.item_id)" in backend_main_source and "is_mission_only_vehicle(row.model_id)" in backend_main_source,
        "personal purchase, spawn and driving paths reject mission-only transport")
require("not is_mission_only_vehicle(key)" in backend_main_source,
        "mission-only vehicles are never advertised as citizen-buyable")
require("city_bus" not in showroom_block and "cargo_truck" not in showroom_block,
        "citizen showroom displays do not offer mission buses or cargo trucks")

# Career selection must not mutate the job contract of an active server shift.
backend_job_source = backend_main_source.split("def v22_accept_job(", 1)[1].split("\n@app.post(\"/v22/jobs/start\")", 1)[0]
active_shift_guard = backend_job_source.find('active_run=db.scalar(select(JobRun).where(JobRun.account_id==account.id,JobRun.status=="active"))')
job_assignment = backend_job_source.find("p.job=data.job_id")
assert active_shift_guard >= 0 and job_assignment > active_shift_guard, "Changing careers during an active shift must be rejected before profile mutation"
assert 'HTTPException(409,"Finish or abandon the active shift before changing jobs")' in backend_job_source, "Active shift career lock must return HTTP 409"
assert 'choose_button.disabled = player_level < min_level or ApiClient.active_v22_job_run_id > 0' in main_gd, "Career selection UI must be disabled while a shift is active"
assert "لديك وردية نشطة. أكملها أو ألغها قبل اختيار مهنة أخرى." in main_gd, "Active shift UI must explain why career selection is locked"
print("PASS: active job shifts cannot be changed to another career")


showroom_label_block = main_gd.split("func _showroom_model_label(model_id: String) -> String:", 1)[1].split("\n\nfunc _build_dealership_interior", 1)[0]
for model_id in ["taxi_sedan", "delivery_van", "city_bus", "cargo_truck"]:
    assert f'"{model_id}":' in showroom_label_block, f"Missing Arabic showroom label for {model_id}"
require("ShowroomVehicleListScroll" in main_gd and "ScrollContainer.new()" in main_gd, "Dealership purchase list scrolls on mobile screens")

# The connection/loading modal must be created after the auth shell so it renders above it.
experience_ui_source = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
shell_block = experience_ui_source.split("func _build_shell() -> void:", 1)[1].split("\nfunc _clear()", 1)[0]
require("_build_loading_overlay()" in shell_block and shell_block.find("scroll.add_child(_body)") < shell_block.find("_build_loading_overlay()"), "connection overlay is layered above the onboarding shell")
loading_block = experience_ui_source.split("func _build_loading_overlay() -> void:", 1)[1].split("\nfunc _operation_title", 1)[0]
require("logo_stage.add_child(logo)" in loading_block and "wise_city_splash.svg" in loading_block and "_loading_ring" not in experience_ui_source and "wise_city_glow_orbit.svg" not in experience_ui_source and "_orbit_cars" not in experience_ui_source, "loading logo is clean and has no rotating car or orbital decorations")


# V67: connected player-facing custody controls and synchronized social emotes.
for rel in ["scripts/systems/law_enforcement_dashboard.gd"]:
    require((ROOT / rel).is_file(), f"V67 gameplay UI exists: {rel}")
law_ui = (ROOT / "scripts/systems/law_enforcement_dashboard.gd").read_text(encoding="utf-8")
for method in ["police_set_restraint", "update_police_wanted", "transfer_player_to_custody", "fetch_custody_status"]:
    require(f"ApiClient.{method}" in law_ui, f"V67 custody UI calls server API: {method}")
for state in ["greet", "wave", "salute", "dance", "clap", "hands_up", "point", "phone", "cuffed"]:
    require(f'"{state}"' in (ROOT / "scripts/character_visual.gd").read_text(encoding="utf-8"), f"V67 character animation state exists: {state}")
require('"الشرطة والحرس: الكلبشات والمطلوبون والسجن"' in main_gd, "V67 custody dashboard is reachable from the in-game phone")
require('"التحيات والرقص والحركات"' in main_gd, "V67 emote menu is reachable from the in-game phone")
require("allowed_animation = {" in backend_source and '"dance"' in backend_source, "V67 server relays validated social animation states")
print("V67 custody and emote integration static checks passed; Godot device animation quality still requires runtime validation.")


# V63 social animation and law-enforcement interaction contract.
main_gd = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
character_visual = (ROOT / "scripts/character_visual.gd").read_text(encoding="utf-8")
api_source = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
backend_source = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")

require('"التحيات والرقص والحركات", "emotes"' in main_gd, "phone exposes the social emote menu")
for state in ["greet", "wave", "salute", "dance", "clap", "hands_up", "point", "phone", "sit", "laugh", "kneel"]:
    require(f'"{state}"' in main_gd and f'"{state}"' in character_visual, f"social animation is wired for {state}")
require('ApiClient.send_world_input(Vector2.ZERO, false, state)' in main_gd, "emote actions are replicated through the live world session")
require('active_emote_remaining = clampf(duration, 1.0, 12.0)' in main_gd, "emote actions have bounded automatic duration")
require('func police_set_restraint' in api_source and '"/police/restraints"' in api_source, "client exposes cuff and uncuff API")
require('func transfer_player_to_custody' in api_source and '"/police/custody"' in api_source, "client exposes timed custody transfer API")
require('func fetch_custody_status' in api_source and '"/police/custody/status"' in api_source, "client exposes remaining custody time status API")
require('@app.post("/police/restraints")' in backend_source, "server owns handcuff and release actions")
require('if refresh_socket_restraint(account_id,current):' in backend_source, "server rejects movement while a player is restrained")
require('@app.post("/police/custody")' in backend_source and '@app.get("/police/custody/status")' in backend_source, "server owns custody and jail timer state")
require('"cuffed"' in character_visual and '"hands_up"' in character_visual, "character rig includes restraint and surrender poses")
print("V63 social interaction and law-enforcement integrity checks passed; visual/runtime behaviour still requires Godot device testing.")


# Custody UI displays a live countdown from the server-authoritative remaining time.
law_dashboard = (ROOT / "scripts/systems/law_enforcement_dashboard.gd").read_text(encoding="utf-8")
require("var _custody_remaining_seconds := 0.0" in law_dashboard, "custody dashboard stores server-returned remaining time")
require("func _format_custody_time(seconds: float) -> String:" in law_dashboard, "custody dashboard formats remaining time as HH:MM:SS")
require("_custody_remaining_seconds = maxf(0.0, float(payload.get(\"remaining_seconds\", 0)))" in law_dashboard, "custody countdown starts from server response")
require("_custody_remaining_seconds = maxf(0.0, _custody_remaining_seconds - delta)" in law_dashboard, "custody countdown advances every frame")
require("حدّث الحالة لتأكيد الإفراج من الخادم" in law_dashboard, "local countdown does not falsely claim server-side release")
print("V63 custody countdown integrity checks passed.")


# Reusable world interaction zones, faction permission hints and personal parking integration.
project_config = (ROOT / "project.godot").read_text(encoding="utf-8")
zone_script = (ROOT / "scripts/systems/interaction_zone.gd").read_text(encoding="utf-8")
zone_registry = (ROOT / "scripts/systems/interaction_zone_registry.gd").read_text(encoding="utf-8")
zone_catalog = (ROOT / "scripts/systems/interaction_zone_catalog.gd").read_text(encoding="utf-8")
permission_manager = (ROOT / "scripts/systems/permission_manager.gd").read_text(encoding="utf-8")
player_data = (ROOT / "scripts/factions/player_data.gd").read_text(encoding="utf-8")
faction_data = (ROOT / "scripts/factions/faction_data.gd").read_text(encoding="utf-8")
garage_dashboard = (ROOT / "scripts/systems/personal_garage_dashboard.gd").read_text(encoding="utf-8")
require('InteractionZones="*res://scripts/systems/interaction_zone_registry.gd"' in project_config, "interaction zone HUD is registered as an autoload")
require('PermissionManager="*res://scripts/systems/permission_manager.gd"' in project_config, "permission manager is registered as an autoload")
require("extends Area3D" in zone_script and "body_entered.connect" in zone_script and "body_exited.connect" in zone_script, "interaction zones use Area3D enter and exit signals")
require("TorusMesh.new()" in zone_script and "emission_enabled = true" in zone_script and "Label3D.new()" in zone_script, "interaction markers use glowing 3D ring and floating icon")
require('"#0088FF"' in zone_catalog and '"#2B303A"' in zone_catalog and '"#00C853"' in zone_catalog and '"#FF1744"' in zone_catalog and '"#FF6D00"' in zone_catalog and '"#FFD600"' in zone_catalog, "all six interaction category colors are catalogued")
require('"police_custody"' in zone_catalog and '"guard_checkpoint"' in zone_catalog and '"weapon_shop"' in zone_catalog and '"appearance_clinic"' in zone_catalog and '"gang_turf"' in zone_catalog and '"player_trade"' in zone_catalog, "faction and city interaction templates are catalogued")
require("func can_access_zone" in permission_manager and "FACTION_DATA.MAX_RANK" in player_data and "const MAX_RANK := 13" in faction_data, "rank checks support the zero-based public rank range 0–13")
require("debug_profile_enabled" in player_data and "set_debug_faction_rank" in permission_manager, "opt-in faction test profile supports faction and rank switching")
require("parking_style" in zone_script and '"P"' in main_gd, "personal parking bay has visible white parking markings")
require("can_spawn_personal_vehicle" in main_gd and "intersect_shape" in main_gd, "personal vehicle spawn checks parking proximity and physical clearance")
require("get_personal_parking_spawn_position" in main_gd and "spawn_owned_vehicle(_selected_vehicle_id, spawn_position)" in garage_dashboard, "personal garage requests the marked parking spawn position")
require("class VehicleSpawnIn" in backend_source and "spawn_distance > 12.0" in backend_source, "server validates client parking coordinates against saved player position")
print("WISE CITY interaction zones, faction permissions and personal parking integrity checks passed.")


# RP chat command integration and QA faction switching.
rp_chat = (ROOT / "scripts/systems/rp_chat_service.gd").read_text(encoding="utf-8")
qa_panel = (ROOT / "scripts/ui/faction_test_panel.gd").read_text(encoding="utf-8")
require('RPChatService="*res://scripts/systems/rp_chat_service.gd"' in project_config, "RP chat adapter is registered")
for command in ["/me", "/do", "/try"]:
    require(command in rp_chat, f"RP chat parser supports {command}")
require('"[RP:ME] " + body' in rp_chat and '"[RP:DO] " + body' in rp_chat and '"[RP:TRY] " + body' in rp_chat, "RP actions are encoded for server persistence")
require("func show_overhead(target: Node3D" in rp_chat and "Label3D.new()" in rp_chat, "RP actions can display above a character")
chat_dashboard = (ROOT / "scripts/systems/luxury_chat_dashboard.gd").read_text(encoding="utf-8")
require("luxury_chat_dashboard = LUXURY_CHAT_DASHBOARD.new()" in main_gd and "RPChatService.submit_message(_selected_channel" in chat_dashboard and 'if channel == "local":' in rp_chat and 'server_channel = "nearby"' in rp_chat, "mobile chat dashboard sends local and RP commands through server adapter")
require("OS.is_debug_build()" in qa_panel and "set_debug_faction_rank" in qa_panel, "faction/rank switcher is restricted to debug builds")
require('"republican_guard"' in faction_data and '"republican_guard"' in zone_catalog, "Republican Guard uses backend faction identifier")
print("WISE CITY RP chat and faction QA integrity checks passed.")


# Local chat is server-position filtered rather than a global public channel.
require('if channel in {"general", "nearby"} and not db.get(PlayerState, account.id):' in backend_source, "general and nearby chat require a server-saved world position")
require('elif channel in {"nearby", "general"}:' in backend_source and '((PlayerState.x - own_position.x) * (PlayerState.x - own_position.x)' in backend_source and 'ChatMessage.created_at >= recent_cutoff' in backend_source, "general and nearby chat history is limited to recent server-positioned senders")
print("WISE CITY nearby chat server filter integrity checks passed.")


# Existing faction headquarters now use the reusable Area3D zone scene and dispatch into real handlers.
police_hq_source = (ROOT / "scripts/police_headquarters.gd").read_text(encoding="utf-8")
army_hq_source = (ROOT / "scripts/army_headquarters.gd").read_text(encoding="utf-8")
guard_facilities_source = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")
require("INTERACTION_ZONE_CATALOG.make_custom_zone" in police_hq_source and 'Color("#0088FF")' in police_hq_source, "police HQ uses blue reusable zones")
require("INTERACTION_ZONE_CATALOG.make_custom_zone" in army_hq_source and 'Color("#00C853")' in army_hq_source, "army HQ uses green reusable zones")
require("INTERACTION_ZONE_CATALOG.make_custom_zone" in guard_facilities_source and 'Color("#2B303A")' in guard_facilities_source, "Republican Guard facilities use dark reusable zones")
require("INTERACTION_ZONE_CATALOG.make_custom_zone" in main_gd and 'Color("#FF1744")' in main_gd, "hospital points use red reusable zones")
require('_interact_police_hq()' in main_gd and '_interact_army_hq()' in main_gd and '_interact_guard_site()' in main_gd and '_interact_hospital()' in main_gd, "zone events dispatch to existing live faction service handlers")
require("debug_override_active" in permission_manager and "apply_server_profile" in main_gd, "server membership updates permission cache outside debug QA mode")
print("WISE CITY faction headquarters zone dispatch integrity checks passed.")


# Debug faction QA must be opt-in so it cannot shadow real server membership on startup.
require("apply_debug_profile(test_profile)" not in permission_manager, "permission manager does not silently enable debug faction override")
require("PermissionManager.apply_debug_profile(test_profile)" not in qa_panel.split("func _ready()")[1].split("func _build_ui()")[0], "QA panel does not override server profile at startup")
require("if not PermissionManager.debug_override_active:" in qa_panel and "PermissionManager.apply_debug_profile(test_profile)" in qa_panel, "QA override is activated only after explicit selection")
print("WISE CITY opt-in faction QA integrity checks passed.")


# Gang turf capture has real orange world markers and calls the authoritative capture endpoint.
require("func _build_gang_territory_zones()" in main_gd, "gang territory markers are created in the world")
for territory in ["harbor_yard", "desert_relay", "north_market"]:
    require(f'"key":"{territory}"' in main_gd, f"gang territory marker exists: {territory}")
require('"gang_turf_capture"' in main_gd and "ApiClient.capture_gang_territory(territory_key)" in main_gd, "gang zone activation invokes server territory capture")
require('Color("#FF6D00"), "gang", 3, "gang_turf"' in main_gd, "gang territory zones use orange rank-gated faction access")
print("WISE CITY gang territory interaction integrity checks passed.")


# Commercial P2P trade marker opens the existing dual-confirmation garage workflow; theatre gets a yellow stage zone.
require('&"player_trade":' in main_gd and 'personal_garage_dashboard.call("_toggle_panel")' in main_gd, "P2P trade marker opens the secure player sale dashboard")
require("TheatreStageInteraction" in main_gd and '"bar_stage"' in main_gd, "theatre stage has a yellow interactive emote zone")
require("vehicle_sale_confirm" in main_gd and "ApiClient.create_vehicle_sale_offer" in main_gd, "vehicle trade workflow retains server-confirmed ownership transfer")
print("WISE CITY commerce interaction integrity checks passed.")


# Nearby interaction permissions refresh immediately when authoritative membership changes.
registry_source = (ROOT / "scripts/systems/interaction_zone_registry.gd").read_text(encoding="utf-8")
require("PermissionManager.profile_changed.connect(_on_permission_profile_changed)" in registry_source, "interaction HUD subscribes to server permission profile updates")
require("func _on_permission_profile_changed(_profile: Resource)" in registry_source and "_refresh_hud()" in registry_source, "nearby interaction button refreshes after faction/rank updates")
print("WISE CITY live permission HUD refresh integrity checks passed.")

# Overlapping interaction zones always expose the nearest usable point, not the last entered Area3D.
zone_registry = (ROOT / "scripts/systems/interaction_zone_registry.gd").read_text(encoding="utf-8")
require("func _select_active_zone() -> void:" in zone_registry, "interaction registry selects an active nearby zone")
require("distance_squared_to(player_node.global_position)" in zone_registry, "active interaction is selected by player distance")
require("candidate.is_queued_for_deletion()" in zone_registry, "freed or queued interaction zones are pruned before selection")
require("_selection_elapsed < 0.12" in zone_registry, "nearest interaction selection is throttled for mobile performance")
print("WISE CITY nearest-zone selection integrity checks passed.")

# V64 gameplay systems: signal contracts, local fixture and server-authoritative reward boundaries.
gameplay_services = {
    "ContractSystem": "scripts/systems/contract_system.gd",
    "VitalsVehicleSystem": "scripts/systems/vitals_and_vehicle_system.gd",
    "WantedReputationSystem": "scripts/systems/wanted_and_reputation_system.gd",
    "ProfileAchievementsSystem": "scripts/systems/profile_and_achievements_system.gd",
}
for autoload, rel in gameplay_services.items():
    require((ROOT / rel).is_file(), f"{autoload} gameplay service exists")
    require(f'{autoload}="*res://{rel}"' in project, f"{autoload} is registered as an autoload")
    service = (ROOT / rel).read_text(encoding="utf-8")
    require("signal " in service, f"{autoload} exposes typed signals")
fixture = json.loads((ROOT / "data/systems_test_profile.json").read_text(encoding="utf-8"))
require(fixture.get("purpose") == "development_only_fixture_not_a_real_account", "gameplay fixture is explicitly development-only")
require(all(k in fixture for k in ["profile", "vitals", "vehicle", "wanted", "reputation", "statistics"]), "gameplay fixture covers profile, vitals, vehicle and reputation")
contract_source = (ROOT / gameplay_services["ContractSystem"]).read_text(encoding="utf-8")
require("ApiClient.accept_job" in contract_source and "ApiClient.complete_job" in contract_source, "contract acceptance and completion use backend job API")
require("contract_completed.emit" in contract_source and "contract_failed.emit" in contract_source, "contract lifecycle emits completion and expiry signals")
vitals_source = (ROOT / gameplay_services["VitalsVehicleSystem"]).read_text(encoding="utf-8")
require("server_sync_required.emit" in vitals_source, "vitals and vehicle actions explicitly request authoritative server sync")
require("ApiClient.use_inventory_item(item_id)" in vitals_source and "apply_server_vitals(payload)" in vitals_source, "consumables reconcile only after backend confirmation")
wanted_source = (ROOT / gameplay_services["WantedReputationSystem"]).read_text(encoding="utf-8")
require("POLICE_CUSTODY_MINUTES := [5, 10, 20]" in wanted_source and "GUARD_CUSTODY_MINUTES := [10, 20, 40]" in wanted_source, "Police and Guard custody presets enforce exact x2 durations")
require("server_sync_required.emit(\"custody\"" in wanted_source, "custody requests are routed for server validation")
achievement_source = (ROOT / gameplay_services["ProfileAchievementsSystem"]).read_text(encoding="utf-8")
require("ContractSystem.contract_completed.connect" in achievement_source, "completed contracts advance achievement statistics")
require("WantedReputationSystem.reputation_changed.connect" in achievement_source, "reputation updates feed achievement evaluation")
print("V64 gameplay systems static integrity checks passed; Godot runtime and backend endpoint tests remain required.")

# Confirm client methods match real backend routes rather than speculative endpoints.
api_source = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
for method in ["fetch_needs", "use_inventory_item", "set_owned_vehicle_lock", "service_owned_vehicle"]:
    require(f"func {method}(" in api_source, f"ApiClient exposes {method}")
for route in ['@app.get("/needs")', '@app.post("/inventory/use")', '@app.patch("/vehicles/{vehicle_id}/lock")', '@app.post("/vehicles/{vehicle_id}/service")']:
    require(route in backend_source, f"backend confirms route: {route}")
require('"job_id":"quick_delivery"' in contract_source and '"job_id":"quick_taxi"' in contract_source and '"job_id":"quick_mechanic"' in contract_source, "quick contracts use dedicated backend-supported job identifiers")
require("ApiClient.start_job(str(active_contract.get" in contract_source and 'operation == "start_job"' in contract_source, "contract starts a server-issued run for the accepted contract type")
require('operation == "vehicle_lock"' in vitals_source and 'operation == "vehicle_service"' in vitals_source, "vehicle UI state reconciles successful server responses")
print("V64 API route compatibility checks passed.")

require('@app.post("/jobs/abandon")' in backend_source, "timed contract expiry has a server-side job abandonment endpoint")
require("func abandon_job()" in api_source and '"/jobs/abandon"' in api_source, "ApiClient can cancel expired job runs")
require('operation == "abandon_job"' in contract_source, "contract expiry waits for backend cancellation confirmation")
require("active_contract.is_empty() or _awaiting_acceptance" in contract_source, "contract timer starts only after server run acceptance")
require("func police_transfer_to_custody(" in api_source and '"/police/custody"' in api_source, "custody requests use the real law-enforcement endpoint")
require("func police_update_wanted(" in api_source and '"/police/wanted"' in api_source, "wanted updates use the real law-enforcement endpoint")
require("ApiClient.police_transfer_to_custody" in wanted_source, "custody UI action reaches server validation")
require("ApiClient.police_update_wanted" in wanted_source, "wanted UI action reaches server validation")
require("duration_minutes" in backend_source and "Target must be handcuffed" in backend_source, "server custody enforces duration and handcuff prerequisites")

# V64 persistent progression is server-owned and tied to validated gameplay events.
progression_module = (ROOT / "backend/app/v64_progression.py").read_text(encoding="utf-8")
require("v64_player_progress" in progression_module and "v64_player_offences" in progression_module and "v64_player_achievements" in progression_module, "progression, offence and achievement records have persistent database tables")
require('@app.get("/me/progression")' in progression_module, "authenticated progression snapshot endpoint exists")
require('@app.patch("/me/progression/title")' in progression_module, "achievement title selection is validated by the server")
require("record_contract_completion" in progression_module and "record_vehicle_distance" in progression_module, "contract and driving statistics are derived by server-side events")
require("record_offence" in progression_module and "WalletTransaction" in progression_module, "offence reputation and one-time achievement rewards persist server-side")
require('from app.v64_progression import register_v64' in backend_source, "persistent progression service is registered in FastAPI")
require('_v64_progression["record_contract_completion"]' in backend_source, "job completion records persistent progression")
require('_v64_progression["record_vehicle_distance"]' in backend_source, "server-validated vehicle telemetry advances driving milestones")
require('_v64_progression["record_offence"]' in backend_source, "wanted-list increases create persistent offence records")
require('func fetch_progression()' in api_source and '"/me/progression"' in api_source, "client fetches persistent progression from backend")
require('completed_operation == "complete_job"' in api_source and "fetch_v22_economy_account()" in api_source, "successful contract payouts refresh the authoritative wallet snapshot")
require('func set_progression_title(' in api_source and '"/me/progression/title"' in api_source, "client title selection uses authenticated server endpoint")
require('func apply_server_progression(' in achievement_source, "profile UI hydrates stats and achievements from server snapshot")
require('_evaluate_achievements(_changed_stat: String)' in achievement_source, "client does not award achievements optimistically")
print("V64 persistent progression integrity checks passed.")

require('quick_delivery' in backend_source and 'quick_mechanic' in backend_source and 'quick_taxi' in backend_source, "backend defines exact quick-contract cash and XP rewards")
require('allowed_by_profile' in backend_source and 'Requested job run does not match your accepted job' in backend_source, "server binds job run creation to the accepted job")
require((ROOT / "scripts/ui/gameplay_systems_panel.gd").is_file(), "mobile gameplay panel exists")
ui_source = (ROOT / "scripts/ui/gameplay_systems_panel.gd").read_text(encoding="utf-8")
require('ContractSystem.accept_contract' in ui_source and 'ContractSystem.request_completion' in ui_source, "contract UI buttons invoke real contract actions")
require('VitalsVehicleSystem.use_consumable' in ui_source and 'VitalsVehicleSystem.request_vehicle_action' in ui_source, "status UI invokes inventory and vehicle actions")
require('ProfileAchievementsSystem.set_title' in ui_source, "profile UI supports server-validated title selection")
main_gd_source = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
require('GAMEPLAY_SYSTEMS_PANEL' in main_gd_source and 'gameplay_panel.call("configure", self)' in main_gd_source, "gameplay panel is mounted in the live HUD")
require("var _request_queue: Array[Dictionary]" in api_source and "func _start_next_queued_request()" in api_source, "REST requests are serialized through a bounded queue")
require('fetch_progression()' in api_source and 'fetch_needs()' in vitals_source, "persistent profile and needs load from server after authentication")
require('get_remaining_seconds()' in contract_source, "contract HUD uses a public countdown accessor")
require('VitalsVehicleSystem.set_vehicle_snapshot' in main_gd_source, "vehicle spawn, telemetry and damage update the gameplay vehicle state")
require('gameplay_panel.call("configure", self)' in main_gd_source, "mobile gameplay panel is configured against the live world")
require('Police custody duration must be 5, 10 or 20 minutes' in backend_source, "server restricts Police custody to 5, 10 or 20 minutes")
require('GUARD_CUSTODY_OPTIONS_MINUTES = tuple(value * GUARD_PUNISHMENT_MULTIPLIER for value in POLICE_CUSTODY_OPTIONS_MINUTES)' in backend_source, "server enforces exactly double Republican Guard custody presets")
require('assessed_amount = data.amount * (GUARD_PUNISHMENT_MULTIPLIER if action_faction == "republican_guard" else 1)' in backend_source, "Republican Guard fines are doubled server-side")
require('server_offences' in wanted_source and '"offences": snapshot.get("offences", [])' in achievement_source, "offence history hydrates from persistent server records")
require('var _request_queue: Array[Dictionary]' in api_source, "REST requests are queued instead of discarded when HTTPRequest is busy")
require('JOB_DEADLINES_SECONDS = {"quick_delivery": 900, "quick_mechanic": 1200, "quick_taxi": 720}' in backend_source, "quick contract deadlines are enforced by backend time")
require('Quick contract deadline has expired' in backend_source, "server rejects completion after a contract deadline")
require('elif int(payload.get("http_status", 0)) == 409 and str(payload.get("detail", "")).contains("deadline")' in contract_source, "client reconciles expired contracts after server rejection")
require('xp_reward = JOB_XP_REWARDS.get(run.job_id' in backend_source and 'payload.get("xp_reward", done.xp)' in contract_source, "contract XP display uses the actual server reward")
require('vehicle_action_requested.is_connected(_on_vitals_vehicle_action_requested)' in main_gd_source, "vehicle engine requests are wired into the active driving controller")
require('func _on_vitals_vehicle_action_requested(' in main_gd_source and 'vehicle.set("drive_enabled", should_run)' in main_gd_source, "engine start and stop control the real vehicle drive state")
require('تشغيل المحرك' in ui_source and 'إطفاء المحرك' in ui_source, "mobile vehicle panel exposes engine controls")
require('Police custody duration must be 5, 10 or 20 minutes' in backend_source, "police custody presets are server-enforced")
require('offence_observation' in wanted_source and 'reputation_observation' in wanted_source, "client offence and reputation functions cannot mutate authoritative values")

require('result["profile"] = (' in progression_module and '"cash": profile.cash' in progression_module and '"xp": profile.xp' in progression_module, "progression snapshot returns authoritative wallet and identity fields")
require('for key in ["display_name", "level", "xp", "cash", "bank", "faction", "job"]:' in achievement_source, "client profile hydrates server cash and XP")
require('ApiClient.abandon_job()' in contract_source and '_abandon_retry_elapsed >= 5.0' in contract_source, "expired contracts retry server closure without local false completion")
require('_cancel_pending = true' in contract_source and 'if success or int(payload.get("http_status", 0)) == 409' in contract_source, "manual contract cancellation waits for server confirmation")
require('WC$ %d | الخبرة: %d XP' in ui_source, "profile UI displays authoritative cash and XP")

require('JOB_DESTINATIONS = {' in backend_source and '"quick_delivery": {"name": "مركز التداول", "x": 62.0, "z": -28.0' in backend_source, "quick delivery has a server-owned destination")
require('session = live_world.by_account.get(account.id)' in backend_source and 'dx * dx + dz * dz > float(destination["radius"]) ** 2' in backend_source, "contract completion requires authoritative live-world proximity")
require('"target_x":62.0' in contract_source and '"target_z":-28.0' in contract_source and '"destination":"مركز التداول"' in contract_source, "client contract board contains the matching navigation target")
require('GlowingDestinationRing' in main_gd_source and 'DestinationBeacon' in main_gd_source and 'ContractSystem.contract_accepted.connect(_on_contract_accepted)' in main_gd_source, "accepted contracts create an in-world destination beacon")
require('الوظائف المحلية متاحة دون اتصال فقط' in main_gd_source and 'ApiClient.access_token.is_empty()' in main_gd_source, "local-only job rewards cannot be claimed while authenticated online")
require('وجهة التسليم: %s' in ui_source and 'الوجهة: %s' in ui_source, "contract UI displays destination for active and available jobs")

# Simple faction recruitment: one HQ application, a real voice conversation, and a direct decision.
recruitment_backend = (ROOT / "backend/app/faction_recruitment_v65.py").read_text(encoding="utf-8")
recruitment_client = (ROOT / "scripts/systems/faction_recruitment_system.gd").read_text(encoding="utf-8")
voice_client = (ROOT / "scripts/systems/voice_interview_system.gd").read_text(encoding="utf-8")
recruitment_ui = (ROOT / "scripts/ui/faction_recruitment_panel.gd").read_text(encoding="utf-8")
recruitment_test = ROOT / "backend/tests/faction_recruitment_v65_test.py"
require(recruitment_test.is_file(), "four-faction recruitment API test exists")
require('register_v65(app' in backend_source and 'from app.faction_recruitment_v65 import register_v65' in backend_source, "recruitment routes are registered")
for faction_id in ["police", "ems", "army", "republican_guard"]:
    require(f'"{faction_id}"' in recruitment_backend and faction_id in recruitment_test.read_text(encoding="utf-8"), f"recruitment covers {faction_id}")
require('def _near(account_id: int, point: dict)' in recruitment_backend, "server checks that applicant and interviewer are at faction HQ")
require('AUTHORITY_RANKS = frozenset({11, 12, 13, 14})' in recruitment_backend and 'int(membership.rank) in AUTHORITY_RANKS' in recruitment_backend, "public leadership ranks 10–13 map to one-based database ranks 11–14")
require('"rank":max(0, int(membership.rank) - 1)' in backend_source, "faction membership APIs expose public rank zero for the first internal rank")
require('rank_permissions.append({"rank":rank_index' in backend_source, "faction rank catalogue uses public ranks zero through thirteen")
require('int(profile.level or 1) < 10' in recruitment_backend and '_require_civic_eligibility' in recruitment_backend and 'contract_accepted' in recruitment_backend, "all four factions require level 10+ and civic documents with explicit contract acceptance")
require('status="trainee"' in recruitment_backend and 'TRAINING_REQUIRED_POINTS = 100' in recruitment_backend, "applicants enter trainee training before interview")
require('/factions/recruitment/training/complete' in recruitment_backend and 'trainee_ready' in recruitment_backend, "server validates training tasks and trainee-ready status")
require('status="pending"' in recruitment_backend and 'rank=1, on_duty=True' in recruitment_backend and '"rank": 0' in recruitment_backend, "passing interview sends an invite; accepting creates public rank-zero membership")
join_voice = voice_client[voice_client.index("func join_interview"):voice_client.index("func set_microphone_enabled")]
require('connect_world_voice()' in join_voice, "interviews use ordinary in-world proximity voice")
require('/factions/recruitment/voice-token' not in recruitment_backend and '/factions/recruitment/invite/respond' in recruitment_backend, "interviews use city voice and a player-accepted membership invite")
require('FactionInterviewer' not in recruitment_backend, "no separately appointed interview committee remains")
require('بدء المقابلة الصوتية' in recruitment_ui and 'نجاح المقابلة وإرسال دعوة الانضمام' in recruitment_ui and 'قبول دعوة الانضمام' in recruitment_ui, "the UI exposes training, voice interview and invite acceptance")
require('لجنة' not in recruitment_ui and 'اختبار اختيار' not in recruitment_ui, "the UI has no committee or quiz workflow")
require('FactionRecruitmentSystem.update_local_position' in main_gd_source and '_add_recruitment_marker(' in main_gd_source, "HQ sign-up markers are wired into gameplay")
uniform_registry = (ROOT / "scripts/systems/faction_uniform_registry.gd").read_text(encoding="utf-8")
require(uniform_registry.count('"training_ready"') >= 4, "all four factions have a dedicated trainee-ready visual profile")
require('func open_faction_application' in recruitment_ui and 'ConfirmationDialog' in recruitment_ui, "entrance marker opens named faction contract confirmation")
require('ClassDB.class_exists("LiveKitRoom")' in voice_client and 'capture_frame' in voice_client and 'track_subscribed' in voice_client, "proximity voice uses the existing city voice transport")
require('FactionRecruitmentSystem="*res://scripts/systems/faction_recruitment_system.gd"' in project and 'VoiceInterviewSystem="*res://scripts/systems/voice_interview_system.gd"' in project, "recruitment and voice services are registered as autoloads")
print("Simple four-faction recruitment integrity checks passed; Android voice still requires device verification.")

# Branded Android startup uses the same WISE CITY artwork as the login identity.
bootstrap_source = (ROOT / "scripts/bootstrap.gd").read_text(encoding="utf-8")
brand_asset = ROOT / "assets/ui/wise_city_splash.svg"
require(brand_asset.is_file(), "WISE CITY splash artwork exists for startup branding")
require('load("res://assets/ui/wise_city_splash.svg")' in bootstrap_source, "Android bootstrap loads the WISE CITY splash artwork")
require('name = "WiseCityBootLogo"' in bootstrap_source and 'Vector2(320, 180)' in bootstrap_source, "startup logo has a bounded mobile-friendly 16:9 presentation")
require('name = "WiseCityBootBrand"' in bootstrap_source and 'STRETCH_KEEP_ASPECT_COVERED' in bootstrap_source, "startup background uses branded artwork without distorting its aspect ratio")

project_source = (ROOT / "project.godot").read_text(encoding="utf-8")
app_icon = ROOT / "assets/ui/wise_city_app_icon.svg"
require(app_icon.is_file(), "premium WISE CITY application icon exists")
require('config/icon="res://assets/ui/wise_city_app_icon.svg"' in project_source, "Godot exports the WISE CITY branded application icon")
require('boot_splash/image="res://assets/ui/icon.png"' in project_source, "Godot engine splash uses a supported WISE CITY PNG brand image")

# V65–V69: live interview audio, city push-to-talk, private radio and session ownership.
backend_main_source = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
cluster_registry_source = (ROOT / "backend/app/cluster_registry.py").read_text(encoding="utf-8")
recruitment_backend = (ROOT / "backend/app/faction_recruitment_v65.py").read_text(encoding="utf-8")
world_voice_backend = (ROOT / "backend/app/world_voice_v66.py").read_text(encoding="utf-8")
radio_backend = (ROOT / "backend/app/faction_radio_v67.py").read_text(encoding="utf-8")
voice_client = (ROOT / "scripts/systems/voice_interview_system.gd").read_text(encoding="utf-8")
radio_ui = (ROOT / "scripts/systems/radio_dashboard_v67.gd").read_text(encoding="utf-8")
radio_api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
main_gd_source = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
require("cluster_session_token = secrets.token_urlsafe(24)" in backend_main_source, "each world WebSocket receives a unique session ownership token")
require("cluster_registry.register, account_id, safe_room, cluster_session_token" in backend_main_source, "world WebSocket registers token ownership in the shared session registry")
require("cluster_registry.touch," in backend_main_source and 'current.get("cluster_session_token", "")' in backend_main_source, "world heartbeats verify the owning WebSocket session")
require("cluster_registry.remove, account_id, current.get(\"cluster_session_token\", \"\")" in backend_main_source, "disconnect cleanup cannot remove a replacement session")
require("_REGISTER_LUA" in cluster_registry_source and "_REMOVE_LUA" in cluster_registry_source and "_TOUCH_LUA" in cluster_registry_source, "Redis session registration, heartbeat and cleanup are atomic")
require('func join_interview(recruitment_id: int)' in voice_client and 'connect_world_voice()' in voice_client, "faction interviews reuse the normal city proximity voice connection")
require('/factions/recruitment/voice-token' not in recruitment_backend and 'FactionInterviewer' not in recruitment_backend, "no private interview room or appointed interview committee remains")
require('AUTHORITY_RANKS = frozenset({11, 12, 13, 14})' in recruitment_backend and 'int(membership.rank) in AUTHORITY_RANKS' in recruitment_backend, "public faction leadership ranks 10–13 may conduct interviews")
require('register_v66_voice(app' in backend_main_source and 'from app.world_voice_v66 import register_v66_voice' in backend_main_source, "city-wide voice token route is registered")
require('"/v66/voice/world-token"' in world_voice_backend and 'Depends(current_account)' in world_voice_backend, "city-wide voice token requires an authenticated account")
require('func fetch_world_voice_token()' in radio_api and 'func set_world_push_to_talk(pressed: bool)' in voice_client, "Godot connects to city voice and exposes press-and-hold push-to-talk")
require('"voice"' in main_gd_source and 'VoiceInterviewSystem.set_world_push_to_talk(pressed)' in main_gd_source, "gameplay HUD microphone button is wired to the voice controller")
require('register_v67_radio(app' in backend_main_source and 'from app.faction_radio_v67 import register_v67_radio' in backend_main_source, "private faction and gang radio routes are registered")
require('member.faction_id != faction_id' in radio_backend and 'm.active=TRUE' in radio_backend, "radio tokens verify exact faction membership or active gang membership")
require('func fetch_radio_channels()' in radio_api and 'func fetch_radio_token(channel_id: String)' in radio_api, "Godot API fetches authorized radio channels and scoped tokens")
require('button_down.connect(_on_talk_pressed)' in radio_ui and 'button_up.connect(_on_talk_released)' in radio_ui and 'Color(1.0, 0.82, 0.1)' in radio_ui, "radio transmit uses press-and-release controls with yellow transmit feedback")
require('var _radio_room: Object' in voice_client and 'radio_voice_connected' in voice_client and 'world_voice_mode' in voice_client, "radio and city voice maintain independent LiveKit rooms")
require('local_voice_position.distance_to(remote_position)' in voice_client and 'position_age_ms > 1500' in voice_client, "city voice attenuates distant speakers and mutes stale position data")
print("V65–V69 voice, radio, interview-audio and session-ownership static checks passed.")


# Republican Guard custody wings must not create duplicate sibling node names.
guard_facilities_source = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")
require('wing_name + "CustodyCellBenchLeft"' in guard_facilities_source, "civilian and government custody wings use uniquely named left benches")
require('wing_name + "CustodyCellBenchRight"' in guard_facilities_source, "civilian and government custody wings use uniquely named right benches")
require('wing_name + "CustodyCellBench"' not in guard_facilities_source, "legacy duplicate custody bench node name is absent")

# V23 faction globals must be installed before dependent route modules import them.
backend_main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
faction_catalog = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
v23_install = backend_main.index("_factions_v23.install(app, globals())")
v29_register = backend_main.index("register_v29(app")
require("V23_FACTIONS" in faction_catalog, "V23 official faction catalog defines the shared salary and rank data")
require(v23_install < v29_register, "V23 faction globals are installed before V29 imports V23_FACTIONS")
metadata_create = backend_main.index("Base.metadata.create_all(engine)", v23_install)
require(v23_install < metadata_create < v29_register, "V23 faction globals are installed and their models enter metadata before V29 route registration")

# V98: clothing purchases, ownership and live Arabic wardrobe screen.
wardrobe_backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
wardrobe_api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
wardrobe_ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
require("class CharacterWardrobeItem(Base)" in wardrobe_backend and
        'UniqueConstraint("account_id", "item_id", name="uq_character_wardrobe_account_item")' in wardrobe_backend,
        "wardrobe ownership is persistent and unique per character")
require('"/character/wardrobe/catalog"' in wardrobe_backend and
        '"/character/wardrobe/buy"' in wardrobe_backend and
        "profile.cash -= price" in wardrobe_backend and "WalletTransaction" in wardrobe_backend,
        "wardrobe catalog and purchases debit the server wallet with a transaction record")
require("if value not in owned_ids" in wardrobe_backend and "catalog_item[1] != slot" in wardrobe_backend,
        "appearance API rejects unowned items and slot spoofing")
require("_appearance_leave_authorized" in wardrobe_backend and
        "WARDROBE_MORPHOLOGY" in wardrobe_backend,
        "faction leave authorization and morphology allowlists protect appearance edits")
require("func fetch_character_wardrobe()" in wardrobe_api and
        "func buy_character_wardrobe_item(item_id: String)" in wardrobe_api,
        "Godot API exposes the persistent wardrobe and purchase endpoints")
require("func save_wardrobe_appearance(" in wardrobe_api and
        '"wardrobe_appearance_save"' in wardrobe_api and
        '"wardrobe_appearance_save":' in wardrobe_ui,
        "wardrobe saves use a distinct asynchronous operation from character creation")
require('"/character/appearance/service"' in wardrobe_backend and
        "APPEARANCE_SERVICE_CATALOG" in wardrobe_backend and
        "kind=\"appearance_service\"" in wardrobe_backend,
        "barber and beauty clinic services use server-side prices and wallet ledger entries")
require("func purchase_appearance_service(service_type: String, selection: String)" in wardrobe_api and
        '"barber":"الحلاق"' in wardrobe_ui and '"beauty_clinic":"عيادة التجميل"' in wardrobe_ui and
        "appearance_ready.emit(_active_character_appearance.duplicate(true))" in wardrobe_ui,
        "barber and beauty clinic screens charge the wallet and refresh the live player appearance")
require('"wardrobe":"الخزانة والملابس"' in wardrobe_ui and
        "func _render_character_wardrobe(payload: Dictionary)" in wardrobe_ui and
        "ApiClient.buy_character_wardrobe_item(item_id)" in wardrobe_ui,
        "Arabic in-game phone contains a live wardrobe purchase and equip screen")
city_venue_data = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))
clothing_venues = [venue for venue in city_venue_data.get("venues", []) if venue.get("category") == "clothing_shop"]
wardrobe_main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
require(len(clothing_venues) == 4 and '"wardrobe_store"' in wardrobe_main and
        "open_wardrobe_app" in wardrobe_ui,
        "four physical clothing shop entrances open the live wardrobe screen")
barber_venues = [venue for venue in city_venue_data.get("venues", []) if venue.get("category") == "barber_shop"]
beauty_venues = [venue for venue in city_venue_data.get("venues", []) if venue.get("category") == "beauty_clinic"]
world_expansion_source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
require(len(barber_venues) == 1 and len(beauty_venues) == 1 and
        '"barber_shop_01"' in world_expansion_source and '"beauty_clinic_01"' in world_expansion_source,
        "barber salon and beauty clinic have real city venues and 3D building placements")
require('category == "beauty_clinic"' in wardrobe_main and
        'category == "barber_shop"' in wardrobe_main and
        '("appearance_clinic" if category == "beauty_clinic"' in wardrobe_main and
        '("barber_shop" if category == "barber_shop"' in wardrobe_main,
        "city map entry markers route the two physical service venues to their dedicated screens")
require('"barber_shops": barber_shop_count' in world_expansion_source and
        '"beauty_clinics": beauty_clinic_count' in world_expansion_source,
        "world audit reports physical barber and beauty clinic counts")
require('"appearance_clinic"' in wardrobe_main and '"barber_shop"' in wardrobe_main and
        "open_appearance_service_app" in wardrobe_ui,
        "beauty clinic and barber interaction actions open their dedicated service screens")
interaction_catalog_source = (ROOT / "scripts/systems/interaction_zone_catalog.gd").read_text(encoding="utf-8")
require('"id":"barber_shop"' in interaction_catalog_source,
        "barber shop is registered as a world interaction zone")
wardrobe_factory = (ROOT / "scripts/charactercreator_asset_factory.gd").read_text(encoding="utf-8")
require('"jacket_02"' in wardrobe_factory and '"urban_jacket_04"' in wardrobe_factory and
        '"jeans_01", "cargo_pants_02"' in wardrobe_factory,
        "purchased clothing identifiers resolve to real skinned CC0 garment assets")
require("func _tint_garment" in wardrobe_factory and
        'Color("#47352b")' in wardrobe_factory and 'Color("#24272b")' in wardrobe_factory,
        "premium clothing variants preserve the skinned mesh and receive distinct PBR material tints")
print("V98 server-authoritative wardrobe contracts passed.")

# V98.1: every wardrobe offer must resolve to a real, hydrated, licensed garment GLB.
backend_tree = ast.parse(wardrobe_backend)
def literal_assignment(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("FAIL: missing literal assignment " + name)
wardrobe_catalog = literal_assignment(backend_tree, "WARDROBE_CATALOG")
wardrobe_bindings = literal_assignment(backend_tree, "WARDROBE_ASSET_BINDINGS")
clothing_manifest = json.loads((ROOT / "assets/models/clothing/charactercreator_cc0/clothing.json").read_text(encoding="utf-8"))
clothing_assets = {item["id"]: item for item in clothing_manifest.get("items", [])}
require(set(wardrobe_catalog) == set(wardrobe_bindings),
        "every server wardrobe listing has an explicit visual asset binding")
for wardrobe_id, binding in wardrobe_bindings.items():
    asset_id = binding["asset"]
    require(asset_id in clothing_assets,
            f"wardrobe item {wardrobe_id} resolves to a declared garment mesh")
    asset = clothing_assets[asset_id]
    asset_path = ROOT / "assets/models/clothing/charactercreator_cc0" / asset["file"]
    require(asset_path.is_file(),
            f"wardrobe mesh payload exists for {wardrobe_id}")
    payload = asset_path.read_bytes()
    require(payload.startswith(b"glTF") and len(payload) == int(asset["bytes"]),
            f"wardrobe mesh is hydrated GLB, not an LFS pointer or truncated file: {wardrobe_id}")
    require(binding["visual_type"] in {"mesh", "material_variant"},
            f"wardrobe visual type is explicit for {wardrobe_id}")
    if binding["visual_type"] == "material_variant":
        require(wardrobe_catalog[wardrobe_id][3] in {"urban", "premium"},
                f"material variants are clearly sold as paid color/material variants: {wardrobe_id}")
require('item.get("visual_type", "mesh")' in wardrobe_ui and "تنويع لون/خامة" in wardrobe_ui,
        "wardrobe UI discloses color/material variants instead of implying new mesh silhouettes")



# Account-only entry: production login must never expose a guest/offline world bypass.
auth_ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
require('"تسجيل الدخول"' in auth_ui and '"إنشاء حساب جديد"' in auth_ui,
        "account login and registration remain available")
for forbidden_guest_path in [
    "دخول محلي لتجربة المدينة دون إنترنت",
    "_enter_local_preview",
    "اسم مؤقت للتجربة المحلية دون حساب",
    "GameCore.save_local()",
]:
    require(forbidden_guest_path not in auth_ui,
            f"production account UI has no guest/offline bypass: {forbidden_guest_path}")


# Voice push-to-talk must release safely and permit reconnect after dropped LiveKit rooms.
voice_source = (ROOT / "scripts/systems/voice_interview_system.gd").read_text(encoding="utf-8")
world_ptt = voice_source.split("func set_world_push_to_talk", 1)[1].split("func connect_radio_channel", 1)[0]
radio_ptt = voice_source.split("func set_radio_push_to_talk", 1)[1].split("func leave_radio", 1)[0]
token_failure_block = voice_source.split("if not success:", 1)[1].split("if is_interview_voice:", 1)[0]
world_token_failure = token_failure_block.split("elif is_radio_voice:", 1)[0]
radio_token_failure = token_failure_block.split("elif is_radio_voice:", 1)[1]
radio_failure = voice_source.split("func _on_radio_room_connection_failed", 1)[1]
require("if pressed and (not world_voice_mode or _room != null)" in world_ptt,
        "world voice reconnects after disconnect without duplicating an in-flight token request")
require("if pressed and _radio_room != null and not active_radio_channel.is_empty()" in radio_ptt,
        "radio push-to-talk reconnects a dropped channel without opening a stale microphone")
require("world_voice_requested = false" in world_token_failure and "world_voice_mode = false" in world_token_failure,
        "failed world voice token clears held-to-talk intent")
require("radio_voice_requested = false" in radio_token_failure and "radio_voice_mode = false" in radio_token_failure,
        "failed radio voice token clears held-to-talk intent")
require("radio_voice_requested = false" in radio_failure and "radio_voice_mode = false" in radio_failure,
        "failed radio connection resets push-to-talk state")
print("Voice push-to-talk reconnect and mute-safety contracts passed.")


main_voice_failure = voice_source.split("func _on_room_connection_failed", 1)[1].split("func _on_radio_room_disconnected", 1)[0]
require("var was_world_voice := world_voice_mode" in main_voice_failure and "if was_world_voice:" in main_voice_failure,
        "failed world voice room reports its error after clearing stale PTT state")


# V86 private friend calls must stay wired from the in-game phone to isolated LiveKit audio.
phone_api_source = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
phone_ui_source = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
phone_voice_source = (ROOT / "scripts/systems/voice_interview_system.gd").read_text(encoding="utf-8")
for method in [
    "create_v86_phone_call", "fetch_v86_phone_calls", "decide_v86_phone_call",
    "end_v86_phone_call", "fetch_v86_phone_call_audio_token",
]:
    require(f"func {method}(" in phone_api_source, f"private phone call API method exists: {method}")
require("phone_call_invite_received.connect(_on_phone_call_invite_received)" in phone_ui_source
        and "phone_call_status_received.connect(_on_phone_call_status_received)" in phone_ui_source,
        "incoming call and status events are connected to the in-game phone")
for ui_action in [
    "ApiClient.create_v86_phone_call", "ApiClient.decide_v86_phone_call",
    "ApiClient.end_v86_phone_call", "ApiClient.fetch_v86_phone_call_audio_token",
    "VoiceInterviewSystem.set_phone_call_microphone(true)",
    "VoiceInterviewSystem.set_phone_call_microphone(false)",
]:
    require(ui_action in phone_ui_source, f"private phone call UI action is wired: {ui_action}")
require('ClassDB.instantiate("LiveKitRoom")' in phone_voice_source
        and 'track_subscribed' in phone_voice_source
        and '"auto_subscribe": true' in phone_voice_source,
        "private calls use a dedicated LiveKit room with remote-track subscription")
require('phone_call_microphone_enabled = false' in phone_voice_source
        and 'phone_call_state_changed.emit("connected"' in phone_voice_source
        and 'phone_call_state_changed.emit("disconnected"' in phone_voice_source,
        "private-call microphone starts muted and exposes connection lifecycle")
require("phone_call_connecting := false" in phone_voice_source
        and "phone_call_connecting or phone_call_connected" in phone_voice_source
        and "phone_call_connecting = false" in phone_voice_source,
        "duplicate audio-token responses cannot open parallel private call rooms and failure resets connecting state")
print("V86 private friend call UI/API/LiveKit wiring integrity checks passed.")


# V100 civic licensing must be physically present in the continuous city and backed by live server authority.
civic_backend_source = (ROOT / "backend/app/v100_civic_progression.py").read_text(encoding="utf-8")
civic_world_source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
civic_main_source = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
civic_api_source = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
civic_ui_source = (ROOT / "scripts/ui/civic_services_dashboard.gd").read_text(encoding="utf-8")

require("_create_civic_training_facilities()" in civic_world_source
        and "func _create_driving_school_practice_course()" in civic_world_source
        and "func _create_civic_weapon_training_range()" in civic_world_source,
        "driving school and weapon training range are built into the real city scene")
require('"external/cc0_buildings/modern_school_building.glb"' in civic_world_source
        and '"user_pack/new_city_bundle/buildings/aircraft_hangar.glb"' in civic_world_source,
        "civic training centres use actual school and hangar GLB buildings")
require('"wise_city_driving_training_checkpoints"' in civic_world_source
        and '"wise_city_weapon_training_targets"' in civic_world_source,
        "driving checkpoints and shooting-range target lanes are physical world entities")
require('"DrivingSchoolPracticeApronCollision"' in civic_world_source
        and '"WeaponRangeApronCollision"' in civic_world_source
        and '"TargetHitShape"' in civic_world_source,
        "training aprons and target boards have collision geometry")
driving_steps_match = re.search(r"DRIVING_STEPS\s*=\s*\[(.*?)\n\]", civic_backend_source, re.S)
require(driving_steps_match is not None
        and len(re.findall(r'\{"key":', driving_steps_match.group(1))) == 6,
        "driving test requires six ordered server-scored checkpoints")
require('center = DRIVING_SCHOOL if course == "driving" else WEAPON_RANGE' in civic_backend_source
        and "live_world.by_account.get(int(account_id))" in civic_backend_source
        and "live_world.rooms.get(room, {}).get(int(account_id))" in civic_backend_source
        and 'entry.get("ws") is not websocket' in civic_backend_source,
        "civic training requires the active account-owned world socket and its current server pose")
require("func complete_v100_driving_checkpoint(" in civic_api_source
        and "func submit_v100_weapon_target(" in civic_api_source
        and "func cancel_v100_training(" in civic_api_source,
        "Godot API exposes checkpoint, target-attempt and training-cancel actions")
require('ApiClient.start_v100_training("driving")' in civic_ui_source
        and 'ApiClient.start_v100_training("weapon")' in civic_ui_source
        and "ApiClient.submit_v100_weapon_target" in civic_ui_source
        and "ApiClient.fetch_v100_civic_dashboard()" in civic_ui_source,
        "civic training dashboard is connected to the live server endpoints")
require('civic_services_dashboard.call("open_service", "driving")' in civic_main_source
        and 'civic_services_dashboard.call("open_service", "weapon")' in civic_main_source,
        "city-entry markers open the dedicated driving and weapon training screens")
require('var lesson_vehicle: Dictionary = training.get("vehicle", {})' in civic_main_source
        and 'active_driving_course_checkpoint = training.get("next_checkpoint", {})' in civic_main_source,
        "active practical driving lessons restore the temporary vehicle and last checkpoint after reconnect")

require('DRIVING_SCHOOL = (-675.0, -820.0)' in civic_backend_source
        and '"position":Vector3(-675,0,-820)' in civic_world_source
        and '"position":Vector3(-675,0,-800)' in civic_main_source,
        "driving school server range, 3D building and city entrance share the off-road site")
require('WEAPON_RANGE = (1825.0, -820.0)' in civic_backend_source
        and '"position":Vector3(1825,0,-820)' in civic_world_source
        and '"position":Vector3(1825,0,-800)' in civic_main_source,
        "weapon range server radius, 3D hangar and city entrance share the off-road site")
require('"DrivingSchoolConeCollision_%02d"' in civic_world_source
        and '"WeaponRangeBackstopCollision"' in civic_world_source
        and '"WeaponRangeLeftSafetyWallCollision"' in civic_world_source
        and '"WeaponRangeRightSafetyWallCollision"' in civic_world_source,
        "training cones, lane boundaries and ballistic backstop include physical collisions")

print("V100 civic facility, live training authority and Godot integration contracts passed.")
