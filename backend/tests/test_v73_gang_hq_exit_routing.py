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
    assert "func exit_gang_hq(body: Node3D, hq_no: int = -1, room_no: int = -1, revoke_server_session: bool = true)" in world
    assert 'body.get_meta("gang_hq_no", -1)' in world
    assert 'body.get_meta("gang_room_no", -1)' in world
    assert "ApiClient.exit_v85_gang_hq()" in world
    assert 'world_expansion.call("exit_gang_hq", player)' in main
    assert 'body.set_meta("gang_hq_no", -1)' in world
    assert 'body.set_meta("gang_room_no", -1)' in world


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


def test_gang_hq_session_heartbeat_renews_before_ten_minute_expiry():
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert 'wait_time = 180.0' in world
    assert "_gang_hq_heartbeat_timer.timeout.connect(_on_gang_hq_heartbeat_timeout)" in world
    assert "ApiClient.heartbeat_v85_gang_hq()" in world
    assert "_start_gang_hq_heartbeat()" in world
    assert "_stop_gang_hq_heartbeat()" in world


def test_expired_gang_hq_session_returns_player_to_main_entrance():
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "func handle_gang_hq_session_lost()" in world
    assert "exit_gang_hq(local_player, hq_no, room_no, false)" in world
    assert 'if operation == "v85_gang_hq_heartbeat":' in main
    assert 'world_expansion.call("handle_gang_hq_session_lost")' in main
