from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_diamond_facility_uses_one_server_shard_shipment():
    backend = read("backend/app/v96_live_events.py")
    assert "CREATE TABLE IF NOT EXISTS v96_diamond_facility_state" in backend
    assert "UNIQUE(server_id,occurrence_key)" in backend
    assert "def diamond_ensure_global_state" in backend
    assert "ON CONFLICT(server_id,occurrence_key) DO NOTHING" in backend
    assert "UNIQUE(server_id,occurrence_key)" in backend
    assert "wise_city_v96_diamond_global:" in backend
    assert "vault_code = f\"{secrets.randbelow(10000):04d}\"" in backend
    assert "bag_id VARCHAR(64) NOT NULL" in backend


def test_diamond_facility_requires_verified_crew_preparation_and_roles():
    backend = read("backend/app/v96_live_events.py")
    assert 'DIAMOND_REQUIRED_ACTIVITIES = {"industrial", "smuggling", "resources"}' in backend
    assert 'DIAMOND_CORE_ROLES = {"scout", "technician", "assault", "driver"}' in backend
    assert "def diamond_event_context(" in backend
    assert 'len(roster) < int(event["crew_min"])' in backend
    assert "DIAMOND_CORE_ROLES.issubset(roles)" in backend
    assert "DIAMOND_REQUIRED_ACTIVITIES -" in backend


def test_diamond_interactions_are_server_position_and_role_authoritative():
    backend = read("backend/app/v96_live_events.py")
    for marker in (
        "front_gate", "security_terminal", "admin_console", "laser_panel",
        "vault_keypad", "diamond_case", "pickup_bag",
        "extraction_primary", "extraction_secondary",
    ):
        assert f'"{marker}"' in backend
    assert "def diamond_live_position(db, account, interaction_key" in backend
    assert "live_world.last_pose.get(int(account.id))" in backend
    assert "if role not in marker[\"roles\"]" in backend
    assert "medical_states WHERE account_id=:account" in backend
    assert "code_attempts" in backend and "attempts >= 3" in backend
    assert "cameras_disabled_until" in backend
    assert "laser_disabled" in backend


def test_diamond_bag_drops_on_down_disconnect_or_impossible_carry_speed():
    backend = read("backend/app/v96_live_events.py")
    reconcile = backend[backend.index("def diamond_reconcile_carrier"):backend.index("def diamond_state_payload")]
    assert "medical_states" in reconcile
    assert "carrier_down" in reconcile
    assert "DIAMOND_CARRIER_GRACE_SECONDS" in reconcile
    assert "carrier_disconnect" in reconcile
    assert "carrier_speed_check" in reconcile
    assert "bag_x=:x,bag_y=:y,bag_z=:z" in reconcile
    assert "verified_distance / float(elapsed) > 5.4" in reconcile


def test_diamond_shipment_is_single_claim_and_uses_existing_gang_economy():
    backend = read("backend/app/v96_live_events.py")
    route = backend[backend.index('elif interaction_key in {"extraction_primary", "extraction_secondary"}'):backend.index('else:\n                raise HTTPException(422, "تفاعل غير مدعوم')]
    assert "rewarded_gang_id IS NULL" in route
    assert "reward_claimed=0" in route
    assert "v73_gang_economy" in route
    assert "v73_gang_ledger" in route
    assert "v73_gang_inventory" in route
    assert "secured_diamond_crate" in backend
    assert "diamond_audit" in backend
    assert "rewarded_gang_id IS NULL" in route


def test_diamond_facility_build_and_interaction_zones_are_wired_into_city():
    world = read("scripts/world_expansion.gd")
    builder = read("scripts/systems/diamond_facility_world.gd")
    main = read("scripts/main.gd")
    api = read("scripts/systems/api_client.gd")
    assert 'const DIAMOND_FACILITY_WORLD = preload("res://scripts/systems/diamond_facility_world.gd")' in world
    assert "DIAMOND_FACILITY_WORLD.build(self)" in world
    assert "set_diamond_facility_state" in world
    for marker in (
        "front_gate", "security_terminal", "admin_console", "laser_panel",
        "vault_keypad", "diamond_case", "pickup_bag",
        "extraction_primary", "extraction_secondary",
    ):
        assert f'"{marker}"' in builder
    assert "set_facility_state" in builder and "set_bag_state" in builder
    assert "func fetch_v96_diamond_state(" in api
    assert "func interact_v96_diamond(" in api
    assert 'ApiClient.interact_v96_diamond(interaction_key, "", diamond_event_date)' in main
    assert "ApiClient.interact_v96_diamond(\"vault_keypad\", code, diamond_event_date)" in main
    assert 'world_expansion.call("set_diamond_facility_state", facility_data, bag_data)' in main
    assert "diamond_bag_carrier" in main


def test_diamond_facility_godot_handlers_are_unique_and_heavy_bag_slowdown_is_wired():
    main = read("scripts/main.gd")
    player = read("scripts/player.gd")
    assert main.count("func _prompt_diamond_vault_code() -> void:") == 1
    assert main.count("func _on_api_request_finished(") == 1
    assert main.count("if operation == \"v96_diamond_state\":") == 1
    assert main.count("if operation == \"v96_diamond_interact\":") == 1
    assert main.count('if action_text.begins_with("diamond_"):') == 1
    assert "var carrying_diamond_bag := bool(get_meta(\"diamond_bag_carrier\", false))" in player
    assert "and not carrying_diamond_bag" in player
    assert "walk_speed * 0.78 if carrying_diamond_bag" in player


def test_diamond_facility_security_patrols_raise_server_verified_alarm():
    backend = read("backend/app/v96_live_events.py")
    api = read("scripts/systems/api_client.gd")
    main = read("scripts/main.gd")
    builder = read("scripts/systems/diamond_facility_world.gd")
    guard = read("scripts/systems/diamond_facility_guard_patrol.gd")

    assert "class DiamondAlertIn(BaseModel)" in backend
    assert '@app.post("/v96/diamond/alert")' in backend
    assert "v96_diamond_alert_cooldowns" in backend
    assert "last_alert_at" in backend and "now_epoch - int(previous[\"last_alert_at\"]) < 8" in backend
    assert "diamond_live_position(db, account, \"guard_alert\"" in backend
    assert "alarm_level=CASE WHEN alarm_level < 3 THEN alarm_level+1 ELSE 3 END" in backend
    assert "func raise_v96_diamond_alert(" in api
    assert 'if operation == "v96_diamond_alert":' in main
    assert "DIAMOND_GUARD_SCRIPT" in builder
    assert "_build_guard_patrols(facility)" in builder
    assert builder.count('"id":') >= 6
    assert "wise_city_diamond_guards" in guard
    assert "PhysicsRayQueryParameters3D.create(origin, target, 1, [])" in guard
    assert 'ApiClient.raise_v96_diamond_alert("guard_spotted")' in guard


def test_diamond_alarm_is_server_limited_and_guard_patrol_visuals_are_wired():
    backend = read("backend/app/v96_live_events.py")
    api = read("scripts/systems/api_client.gd")
    main = read("scripts/main.gd")
    builder = read("scripts/systems/diamond_facility_world.gd")
    guard = read("scripts/systems/diamond_facility_guard_patrol.gd")

    assert '@app.post("/v96/diamond/alert")' in backend
    assert "CREATE TABLE IF NOT EXISTS v96_diamond_alert_cooldowns" in backend
    assert "UNIQUE(server_id,occurrence_key,account_id)" in backend
    assert 'now_epoch - int(previous["last_alert_at"]) < 8' in backend
    assert 'marker_override=alert_marker' in backend
    assert "alarm_level=CASE WHEN alarm_level < 3 THEN alarm_level+1 ELSE 3 END" in backend
    assert "func raise_v96_diamond_alert(" in api
    assert 'if operation == "v96_diamond_alert":' in main
    assert "static func _build_guard_patrols(parent: Node)" in builder
    assert builder.count('"id":') >= 6
    assert "DIAMOND_GUARD_SCRIPT.new()" in builder
    assert "PhysicsRayQueryParameters3D.create(origin, target, 1, [])" in guard
    assert 'ApiClient.raise_v96_diamond_alert("guard_spotted")' in guard


def test_diamond_laser_grid_and_camera_lights_reflect_authoritative_state():
    builder = read("scripts/systems/diamond_facility_world.gd")
    backend = read("backend/app/v96_live_events.py")
    assert "wise_city_diamond_laser_beams" in builder
    assert 'facility_payload.get("laser_disabled", false)' in builder
    assert 'facility_payload.get("cameras_disabled_until", 0)' in builder
    assert 'laser_disabled": bool(team["laser_disabled"])' in backend
    assert "cameras_disabled_until" in backend


def test_diamond_crew_can_reassign_unoccupied_roles_before_event_start():
    backend = read("backend/app/v96_live_events.py")
    api = read("scripts/systems/api_client.gd")
    dashboard = read("scripts/systems/v26_social_dashboard.gd")

    assert '@app.post("/v96/diamond/role")' in backend
    assert "يمكن تعديل أدوار الفريق قبل بداية العملية فقط" in backend
    assert "role not in DIAMOND_ALL_ROLES" in backend
    assert "role=:role,updated_at=:now" in backend
    assert "هذا الدور محجوز لعضو آخر" in backend
    assert "wise_city_v96_diamond_roles:" in backend
    assert "except IntegrityError:" in backend
    assert "missing_roles" in backend
    assert "func update_v96_diamond_role(" in api
    assert "_v96_update_role_selected()" in dashboard
    assert "ApiClient.update_v96_diamond_role(role" in dashboard
    assert 'operation == "v96_diamond_role"' in dashboard


def test_unregistered_local_players_do_not_trigger_facility_patrol_requests():
    main = read("scripts/main.gd")
    guard = read("scripts/systems/diamond_facility_guard_patrol.gd")
    dashboard = read("scripts/systems/v26_social_dashboard.gd")

    assert 'player.set_meta("diamond_facility_registered", true)' in main
    assert 'player.set_meta("diamond_facility_registered", false)' in main
    assert 'player.get_meta("diamond_facility_registered", false)' in guard
    assert "_v96_update_role_selected()" in dashboard
    assert 'ApiClient.fetch_v96_diamond_state(str(selected.get("event_date", "")))' in dashboard
