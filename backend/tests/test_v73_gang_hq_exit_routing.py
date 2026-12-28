"""Regression tests for exact private gang HQ room exit routing."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_room_exit_is_bound_to_the_exact_hq_and_room():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "exit_area.body_entered.connect(_on_gang_room_exit_body_entered.bind(hq_no, room_no))" in source
    assert "func _on_gang_room_exit_body_entered(body: Node3D, hq_no: int, room_no: int)" in source
    assert "exit_gang_hq(body, hq_no, room_no)" in source


def test_room_exit_does_not_guess_room_by_proximity():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    start = source.index("func exit_gang_hq(body: Node3D, hq_no: int = -1, room_no: int = -1, revoke_server_session: bool = true)")
    end = source.find("\n\nfunc ", start + 1)
    block = source[start:end if end >= 0 else len(source)]
    assert 'int(room.get_meta("hq_no", 0)) != hq_no' in block
    assert 'int(room.get_meta("room_no", 0)) != room_no' in block
    assert "distance_to(room.global_position)" not in block


def test_inactive_private_rooms_disable_physics_and_area_monitoring():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "room.visible = active" in source
    assert "_set_gang_room_runtime_enabled(room, active)" in source
    assert 'node.set_deferred("disabled", not enabled)' in source
    assert 'node.set_deferred("monitoring", enabled)' in source
    assert 'node.set_deferred("monitorable", enabled)' in source
    assert "_set_gang_room_runtime_enabled(room, false)" in source


def test_switching_away_from_a_private_room_clears_local_safe_zone_state():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "if was_active and not active:" in source
    assert 'local_player.set_meta("gang_safe_zone", false)' in source


def test_dashboard_exit_uses_stored_room_identity_and_revokes_server_session():
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    dashboard = (ROOT / "scripts/systems/gang_hq_dashboard.gd").read_text(encoding="utf-8")
    assert "func exit_gang_hq(body: Node3D, hq_no: int = -1, room_no: int = -1, revoke_server_session: bool = true)" in world
    assert 'body.get_meta("gang_hq_no", -1)' in world
    assert 'body.get_meta("gang_room_no", -1)' in world
    assert "ApiClient.exit_v85_gang_hq()" in world
    assert 'world_expansion.call("exit_gang_hq", player)' in main
    assert 'body.set_meta("gang_hq_no", -1)' in world
    assert 'body.set_meta("gang_room_no", -1)' in world
    assert 'dashboard.call("close_hq", false)' in world
    assert "func close_hq(revoke_server_session: bool = true)" in dashboard
    assert "if revoke_server_session and was_inside" in dashboard


def test_room_activation_stores_exact_room_identity_on_local_player():
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert 'local_player.set_meta("gang_hq_no", hq_no)' in world
    assert 'local_player.set_meta("gang_room_no", room_no)' in world


def test_physical_and_dashboard_exit_disable_room_physics():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    start = source.index("func exit_gang_hq(body: Node3D, hq_no: int = -1, room_no: int = -1, revoke_server_session: bool = true)")
    end = source.find("\n\nfunc ", start + 1)
    block = source[start:end if end >= 0 else len(source)]
    assert "room.visible = false" in block
    assert "_set_gang_room_runtime_enabled(room, false)" in block


def test_existing_dashboard_heartbeat_renews_session_before_ten_minute_expiry():
    dashboard = (ROOT / "scripts/systems/gang_hq_dashboard.gd").read_text(encoding="utf-8")
    assert 'if _session_heartbeat_elapsed >= 45.0:' in dashboard
    assert "ApiClient.heartbeat_v85_gang_hq()" in dashboard
    assert "SESSION_TTL_SECONDS = 600" in (ROOT / "backend/app/v85_gang_hq_sessions.py").read_text(encoding="utf-8")
    assert "_gang_hq_heartbeat_timer" not in (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")


def test_expired_gang_hq_session_returns_player_to_main_entrance():
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    dashboard = (ROOT / "scripts/systems/gang_hq_dashboard.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "func handle_gang_hq_session_lost()" in world
    assert "exit_gang_hq(local_player, hq_no, room_no, false)" in world
    assert 'if not success and operation == "v85_gang_hq_heartbeat":' in dashboard
    assert 'world.call("handle_gang_hq_session_lost")' in dashboard
    assert "func close_hq(revoke_server_session: bool = true)" in dashboard
    assert 'if operation == "v85_gang_hq_heartbeat":' in main
    assert 'world_expansion.call("handle_gang_hq_session_lost")' not in main


def test_exit_uses_safe_entrance_fallback_if_private_room_node_is_missing():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    start = source.index("func exit_gang_hq(body: Node3D, hq_no: int = -1, room_no: int = -1, revoke_server_session: bool = true)")
    end = source.find("\n\nfunc ", start + 1)
    block = source[start:end if end >= 0 else len(source)]
    assert "Room node unavailable; using HQ exit fallback." in block
    assert '_gang_hq_exit_spawns.get(str(hq_no), body.global_position)' in block
    assert 'body.set_meta("gang_hq_no", -1)' in block
    assert 'fallback_dashboard.call("close_hq", false)' in block


def test_missing_hq_spawn_never_defaults_exit_to_world_origin():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    start = source.index("func exit_gang_hq(body: Node3D, hq_no: int = -1, room_no: int = -1, revoke_server_session: bool = true)")
    end = source.find("\n\nfunc ", start + 1)
    block = source[start:end if end >= 0 else len(source)]
    assert '_gang_hq_exit_spawns.get(str(hq_no), body.global_position)' in block
    assert '_gang_hq_exit_spawns.get(str(hq_no), Vector3.ZERO)' not in block


def test_invalid_local_room_resolution_revokes_issued_hq_session():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    start = main.index('        "v73_gang_hq_enter":')
    end = main.find('\n        "', start + 1)
    block = main[start:end if end >= 0 else len(main)]
    invalid_guard = block.index("room_spawn == Vector3.ZERO")
    revoke = block.index("ApiClient.exit_v85_gang_hq()")
    finish = block.index('finish_gang_hq_entry')
    assert invalid_guard < revoke < finish
    assert "أُلغيت جلسة الدخول" in block


def test_hq_exit_clears_local_session_credential_after_queueing_request():
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    start = api.index("func exit_v85_gang_hq()")
    end = api.find("\n\nfunc ", start + 1)
    block = api[start:end if end >= 0 else len(api)]
    assert "var session_token := active_gang_hq_session_token" in block
    assert '"session_token":session_token' in block
    assert "if request_error == OK:" in block
    assert 'active_gang_hq_session_token = ""' in block


def test_room_spawn_requires_matching_live_private_room_node():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    start = source.index("func get_gang_room_spawn(hq_no: int, room_no: int)")
    end = source.find("\n\nfunc ", start + 1)
    block = source[start:end if end >= 0 else len(source)]
    assert 'get_nodes_in_group("gang_private_room_interior")' in block
    assert 'room.get_meta("hq_no", 0)' in block
    assert 'room.get_meta("room_no", 0)' in block
    assert "return Vector3.ZERO" in block


def test_private_room_entry_enables_safe_zone_immediately():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    start = source.index("func activate_gang_room(hq_no: int, room_no: int)")
    end = source.find("\n\nfunc ", start + 1)
    block = source[start:end if end >= 0 else len(source)]
    assert 'local_player.set_meta("gang_safe_zone", true)' in block
    assert block.index('local_player.set_meta("gang_room_no", room_no)') < block.index('local_player.set_meta("gang_safe_zone", true)')



def test_lost_hq_heartbeat_forces_local_private_room_exit():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    start = main.index('        if operation == "v85_gang_hq_heartbeat":')
    end = main.find("\n        if operation ==", start + 1)
    block = main[start:end if end >= 0 else len(main)]
    assert 'world_expansion.has_method("handle_gang_hq_session_lost")' in block
    assert 'world_expansion.call("handle_gang_hq_session_lost")' in block
    assert block.index("handle_gang_hq_session_lost") < block.index("_set_status(")
