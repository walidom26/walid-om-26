"""Source-contract tests for the road-network GPS map planner."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "scripts" / "systems" / "world_map_overlay.gd"


def test_map_builds_a_connected_astar_graph_from_real_world_roads():
    source = MAP.read_text(encoding="utf-8")
    assert "var _road_graph := AStar3D.new()" in source
    assert "func _get_or_add_road_node(position: Vector3) -> int:" in source
    assert "_road_graph.add_point(point_id, position)" in source
    assert "_road_graph.connect_points(previous_id, point_id, true)" in source
    assert "record.get(\"from\", Vector3.ZERO)" in source
    assert "record.get(\"to\", Vector3.ZERO)" in source



def test_graph_splits_roads_at_same_level_intersections():
    source = MAP.read_text(encoding="utf-8")
    assert "func _build_road_graph() -> void:" in source
    assert "_road_segment_intersection_xz(" in source
    assert 'first_points.append({"t": float(intersection["first_t"]), "position": intersection_position})' in source
    assert 'second_points.append({"t": float(intersection["second_t"]), "position": intersection_position})' in source
    assert 'points.sort_custom(' in source
    assert "_road_graph.connect_points(previous_id, point_id, true)" in source


def test_graph_keeps_grade_separated_roads_disconnected():
    source = MAP.read_text(encoding="utf-8")
    assert "if absf(first_y - second_y) > 2.5:" in source
    assert "Do not connect roads that cross in map view but pass over/under each other." in source


def test_map_tap_snaps_destination_to_the_nearest_road_and_builds_route():
    source = MAP.read_text(encoding="utf-8")
    assert "func _set_gps_destination_from_map(" in source
    assert "_road_graph.get_closest_point(requested_position)" in source
    assert "GPS_MAX_SNAP_DISTANCE := 250.0" in source
    assert "requested_position.distance_to(snapped_position) > GPS_MAX_SNAP_DISTANCE" in source
    assert "_road_graph.get_point_path(start_id, end_id)" in source
    assert "GPS_MAX_START_SNAP_DISTANCE := 250.0" in source
    assert "_player_position.distance_to(_road_graph.get_point_position(start_id)) > GPS_MAX_START_SNAP_DISTANCE" in source
    assert "_gps_route_reachable = true" in source


def test_route_is_drawn_over_existing_roads_and_recalculated_as_player_moves():
    source = MAP.read_text(encoding="utf-8")
    assert "GPS_RECALCULATE_DISTANCE := 8.0" in source
    assert "_rebuild_gps_route()" in source
    assert "_last_route_origin = _player_position" in source
    assert "draw_line(previous_point, route_point, Color(1.0,0.72,0.20,0.98), 3.2, true)" in source
    assert "func set_player_state(position: Vector3, yaw: float) -> void:" in source


def test_map_exposes_route_distance_unreachable_state_and_clear_action():
    source = MAP.read_text(encoding="utf-8")
    assert "signal gps_destination_changed(active: bool, destination: Vector3, road_distance_m: float)" in source
    assert "func clear_gps_destination() -> void:" in source
    assert "gps_destination_changed.emit(false, Vector3.ZERO, 0.0)" in source
    assert "لا يوجد مسار بري متصل" in source
    assert "الوجهة:" in source


def test_world_to_map_and_map_to_world_use_the_same_world_bounds():
    source = MAP.read_text(encoding="utf-8")
    assert "func _map_to_world(point: Vector2, rect: Rect2) -> Vector3:" in source
    assert "func _world_to_map(position: Vector3, rect: Rect2) -> Vector2:" in source
    assert "WORLD_MIN_X := -4500.0" in source
    assert "WORLD_MAX_X := 4500.0" in source
    assert "WORLD_MIN_Z := -4250.0" in source
    assert "WORLD_MAX_Z := 4250.0" in source


def test_gps_guidance_is_connected_to_the_live_game_hud():
    main = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert 'world_map_overlay.connect("gps_guidance_changed", _on_gps_guidance_changed)' in main
    assert 'gps_waypoint_label.name = "RoadNetworkGPSGuidanceHUD"' in main
    assert "func _on_gps_guidance_changed(" in main
    assert "func _update_gps_waypoint_hud() -> void:" in main
    assert "_update_gps_waypoint_hud()" in main
    assert "gps_waypoint_route_distance / 1000.0" in main


def test_backend_bootstraps_official_faction_catalog_before_dependent_routes():
    backend = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
    install = backend.index("_factions_v23.install(app, globals())")
    documents = backend.index("register_v29(app")
    faction_commands = backend.index("register_v40(app")
    assert "from . import factions_v23 as _factions_v23" in backend
    assert install < documents < faction_commands
