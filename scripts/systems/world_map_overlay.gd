extends Control
## Live city map with a road-graph GPS route planner.
const WORLD_MIN_X := -4500.0
const WORLD_MAX_X := 4500.0
const WORLD_MIN_Z := -4250.0
const WORLD_MAX_Z := 4250.0
const MAP_MARGIN := 10.0
const HEADER_HEIGHT := 23.0
const GPS_RECALCULATE_DISTANCE := 8.0
const GPS_ARRIVAL_DISTANCE := 8.0
const GPS_MAX_SNAP_DISTANCE := 250.0
const GPS_MAX_START_SNAP_DISTANCE := 250.0

signal gps_destination_changed(active: bool, destination: Vector3, road_distance_m: float)
signal gps_guidance_changed(active: bool, next_position: Vector3, destination: Vector3, road_distance_m: float, reachable: bool)

var _world_roads: Array[Dictionary] = []
var _world_regions: Array[Dictionary] = []
var _road_graph := AStar3D.new()
var _road_node_ids: Dictionary = {}
var _gps_destination := Vector3.ZERO
var _gps_route_points: Array[Vector3] = []
var _gps_route_length := 0.0
var _gps_route_reachable := false
var _gps_active := false
var _last_route_origin := Vector3(INF, INF, INF)

const DISTRICTS := [
    {"name":"وسط المدينة","position":Vector3(0,0,0),"color":Color(0.25,0.85,0.78)},
    {"name":"الميناء","position":Vector3(-4200,0,0),"color":Color(0.95,0.48,0.30)},
    {"name":"المطار","position":Vector3(4100,0,0),"color":Color(0.42,0.76,0.95)},
    {"name":"جزيرة الملاهي","position":Vector3(1750,0,3850),"color":Color(0.93,0.72,0.35)},
    {"name":"مقر الحرس","position":Vector3(2750,0,-4000),"color":Color(0.73,0.78,0.48)}
]
var _player_position := Vector3.ZERO
var _player_yaw := 0.0
var _expanded := false


func _ready() -> void:
    name = "WorldMapOverlay"
    z_index = 80
    mouse_filter = Control.MOUSE_FILTER_STOP
    _apply_layout()
    queue_redraw()


func set_world_roads(records: Array) -> void:
    _world_roads.clear()
    _road_graph.clear()
    _road_node_ids.clear()
    for record in records:
        if not record is Dictionary or not record.has("from") or not record.has("to"):
            continue
        var road_from: Vector3 = record.get("from", Vector3.ZERO)
        var road_to: Vector3 = record.get("to", Vector3.ZERO)
        if road_from.distance_squared_to(road_to) < 1.0:
            continue
        _world_roads.append({"from": road_from, "to": road_to})
    _build_road_graph()
    _last_route_origin = Vector3(INF, INF, INF)
    _rebuild_gps_route()
    queue_redraw()


func _build_road_graph() -> void:
    # Split road segments at same-level crossings so side streets actually connect.
    # Elevated bridges remain separate when their vertical clearance is significant.
    var split_points: Array = []
    for road in _world_roads:
        var road_from: Vector3 = road["from"]
        var road_to: Vector3 = road["to"]
        split_points.append([
            {"t": 0.0, "position": road_from},
            {"t": 1.0, "position": road_to}
        ])
    for first_index in range(_world_roads.size()):
        var first: Dictionary = _world_roads[first_index]
        var a: Vector3 = first["from"]
        var b: Vector3 = first["to"]
        for second_index in range(first_index + 1, _world_roads.size()):
            var second: Dictionary = _world_roads[second_index]
            var c: Vector3 = second["from"]
            var d: Vector3 = second["to"]
            var crossing := _road_intersection(a, b, c, d)
            if crossing.is_empty():
                continue
            var crossing_position: Vector3 = crossing["position"]
            split_points[first_index].append({"t": float(crossing["t_a"]), "position": crossing_position})
            split_points[second_index].append({"t": float(crossing["t_b"]), "position": crossing_position})
    for segment_points in split_points:
        segment_points.sort_custom(func(left: Dictionary, right: Dictionary) -> bool:
            return float(left["t"]) < float(right["t"])
        )
        var previous_id := 0
        for entry in segment_points:
            var point: Vector3 = entry["position"]
            var point_id := _get_or_add_road_node(point)
            if previous_id > 0 and previous_id != point_id:
                if not _road_graph.are_points_connected(previous_id, point_id):
                    _road_graph.connect_points(previous_id, point_id, true)
            previous_id = point_id


func _road_intersection(a: Vector3, b: Vector3, c: Vector3, d: Vector3) -> Dictionary:
    var first_delta := Vector2(b.x - a.x, b.z - a.z)
    var second_delta := Vector2(d.x - c.x, d.z - c.z)
    var denominator := first_delta.cross(second_delta)
    if absf(denominator) < 0.001:
        return {}
    var offset := Vector2(c.x - a.x, c.z - a.z)
    var first_t := offset.cross(second_delta) / denominator
    var second_t := offset.cross(first_delta) / denominator
    if first_t < -0.0001 or first_t > 1.0001 or second_t < -0.0001 or second_t > 1.0001:
        return {}
    var first_y := lerpf(a.y, b.y, first_t)
    var second_y := lerpf(c.y, d.y, second_t)
    if absf(first_y - second_y) > 3.0:
        return {}
    var shared_position := Vector3(
        lerpf(a.x, b.x, first_t),
        (first_y + second_y) * 0.5,
        lerpf(a.z, b.z, first_t)
    )
    return {
        "t_a": clampf(first_t, 0.0, 1.0),
        "t_b": clampf(second_t, 0.0, 1.0),
        "position": shared_position
    }


func _road_node_key(position: Vector3) -> Vector3i:
    return Vector3i(roundi(position.x * 2.0), roundi(position.y * 2.0), roundi(position.z * 2.0))


func _get_or_add_road_node(position: Vector3) -> int:
    var key := _road_node_key(position)
    if _road_node_ids.has(key):
        return int(_road_node_ids[key])
    var point_id := _road_node_ids.size() + 1
    _road_graph.add_point(point_id, position)
    _road_node_ids[key] = point_id
    return point_id


func set_world_regions(records: Array) -> void:
    _world_regions.clear()
    for record in records:
        if record is Dictionary and record.has("center") and record.has("title"):
            _world_regions.append(record)
    queue_redraw()


func set_player_state(position: Vector3, yaw: float) -> void:
    var moved := _player_position.distance_squared_to(position) >= 0.36
    var turned := absf(wrapf(yaw - _player_yaw, -PI, PI)) >= 0.035
    _player_position = position
    _player_yaw = yaw
    if _gps_active and (_last_route_origin.distance_to(position) >= GPS_RECALCULATE_DISTANCE):
        _rebuild_gps_route()
    if moved or turned:
        queue_redraw()


func _apply_layout() -> void:
    set_anchors_preset(Control.PRESET_TOP_RIGHT)
    var side := 220.0 if _expanded else 166.0
    offset_left = -side - 12.0
    offset_top = 12.0
    offset_right = -12.0
    offset_bottom = 12.0 + side
    custom_minimum_size = Vector2(side, side)
    size = Vector2(side, side)


func set_expanded(value: bool) -> void:
    if _expanded == value:
        return
    _expanded = value
    _apply_layout()
    queue_redraw()


func clear_gps_destination() -> void:
    if not _gps_active:
        return
    _gps_active = false
    _gps_route_points.clear()
    _gps_route_length = 0.0
    _gps_route_reachable = false
    _last_route_origin = Vector3(INF, INF, INF)
    gps_destination_changed.emit(false, Vector3.ZERO, 0.0)
    gps_guidance_changed.emit(false, Vector3.ZERO, Vector3.ZERO, 0.0, false)
    queue_redraw()


func set_gps_destination_world(position: Vector3) -> void:
    if _road_graph.get_point_count() <= 0:
        return
    var destination_id := _road_graph.get_closest_point(position)
    if destination_id < 0:
        return
    var snapped_position := _road_graph.get_point_position(destination_id)
    if position.distance_to(snapped_position) > GPS_MAX_SNAP_DISTANCE:
        return
    _gps_destination = snapped_position
    _gps_active = true
    _last_route_origin = Vector3(INF, INF, INF)
    _rebuild_gps_route()
    gps_destination_changed.emit(true, _gps_destination, _gps_route_length)
    queue_redraw()




func _gui_input(event: InputEvent) -> void:
    var activate := false
    var local_position := Vector2.ZERO
    if event is InputEventScreenTouch and event.pressed:
        activate = true
        local_position = event.position
    elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
        activate = true
        local_position = event.position
    if not activate:
        return
    if not _expanded:
        set_expanded(true)
        accept_event()
        return
    if local_position.y <= HEADER_HEIGHT:
        set_expanded(false)
        accept_event()
        return
    var inner := Rect2(Vector2(6, HEADER_HEIGHT), size - Vector2(12, HEADER_HEIGHT + 6))
    if not inner.has_point(local_position):
        return
    if _gps_active:
        var destination_point := _world_to_map(_gps_destination, inner)
        if destination_point.distance_to(local_position) <= 16.0:
            clear_gps_destination()
            accept_event()
            return
    _set_gps_destination_from_map(local_position, inner)
    accept_event()


func _set_gps_destination_from_map(local_position: Vector2, rect: Rect2) -> void:
    if _road_graph.get_point_count() <= 0:
        return
    var requested_position := _map_to_world(local_position, rect)
    var destination_id := _road_graph.get_closest_point(requested_position)
    if destination_id <= 0:
        return
    var snapped_position := _road_graph.get_point_position(destination_id)
    if requested_position.distance_to(snapped_position) > GPS_MAX_SNAP_DISTANCE:
        return
    _gps_destination = snapped_position
    _gps_active = true
    _last_route_origin = Vector3(INF, INF, INF)
    _rebuild_gps_route()
    gps_destination_changed.emit(true, _gps_destination, _gps_route_length)
    queue_redraw()


func _rebuild_gps_route() -> void:
    _gps_route_points.clear()
    _gps_route_length = 0.0
    _gps_route_reachable = false
    if not _gps_active or _road_graph.get_point_count() <= 0:
        _emit_gps_guidance()
        return
    _last_route_origin = _player_position
    var start_id := _road_graph.get_closest_point(_player_position)
    var end_id := _road_graph.get_closest_point(_gps_destination)
    if start_id <= 0 or end_id <= 0:
        _emit_gps_guidance()
        return
    if _player_position.distance_to(_road_graph.get_point_position(start_id)) > GPS_MAX_START_SNAP_DISTANCE:
        _emit_gps_guidance()
        return
    var path := _road_graph.get_point_path(start_id, end_id)
    if path.is_empty():
        _emit_gps_guidance()
        return
    for route_position in path:
        _gps_route_points.append(route_position)
    _gps_route_length = _player_position.distance_to(path[0])
    for index in range(1, path.size()):
        _gps_route_length += path[index - 1].distance_to(path[index])
    _gps_route_length += path[path.size() - 1].distance_to(_gps_destination)
    _gps_route_reachable = true
    _last_route_origin = _player_position
    _emit_gps_guidance()


func _emit_gps_guidance() -> void:
    if not _gps_active:
        gps_guidance_changed.emit(false, Vector3.ZERO, Vector3.ZERO, 0.0, false)
        return
    var next_position := _gps_destination
    if _gps_route_points.size() > 1:
        next_position = _gps_route_points[1]
    gps_guidance_changed.emit(true, next_position, _gps_destination, _gps_route_length, _gps_route_reachable)


func _map_to_world(point: Vector2, rect: Rect2) -> Vector3:
    var usable := rect.size - Vector2(MAP_MARGIN * 2.0, MAP_MARGIN * 2.0)
    var nx := clampf((point.x - rect.position.x - MAP_MARGIN) / maxf(usable.x, 1.0), 0.0, 1.0)
    var ny := clampf((point.y - rect.position.y - MAP_MARGIN) / maxf(usable.y, 1.0), 0.0, 1.0)
    return Vector3(
        lerpf(WORLD_MIN_X, WORLD_MAX_X, nx),
        0.0,
        lerpf(WORLD_MIN_Z, WORLD_MAX_Z, 1.0 - ny)
    )


func _world_to_map(position: Vector3, rect: Rect2) -> Vector2:
    var usable := rect.size - Vector2(MAP_MARGIN * 2.0, MAP_MARGIN * 2.0)
    var nx := clampf((position.x - WORLD_MIN_X) / (WORLD_MAX_X - WORLD_MIN_X), 0.0, 1.0)
    var nz := clampf((position.z - WORLD_MIN_Z) / (WORLD_MAX_Z - WORLD_MIN_Z), 0.0, 1.0)
    return rect.position + Vector2(MAP_MARGIN + nx * usable.x, MAP_MARGIN + (1.0 - nz) * usable.y)


func _format_distance(distance_m: float) -> String:
    if distance_m >= 1000.0:
        return "%.1f كم" % (distance_m / 1000.0)
    return "%.0f م" % distance_m


func _draw() -> void:
    var bounds := Rect2(Vector2.ZERO, size)
    draw_rect(bounds, Color(0.025,0.045,0.055,0.96), true)
    draw_rect(bounds, Color(0.42,0.58,0.58,0.95), false, 1.5)
    var inner := Rect2(Vector2(6, HEADER_HEIGHT), size - Vector2(12, HEADER_HEIGHT + 6))
    draw_rect(inner, Color(0.035,0.065,0.075,0.94), true)
    var header_text := "خريطة المدينة • اضغط للتكبير"
    if _expanded and _gps_active:
        header_text = "GPS • %s • اضغط علامة الوجهة للإلغاء" % (_format_distance(_gps_route_length) if _gps_route_reachable else "لا يوجد مسار متصل")
    elif _expanded:
        header_text = "خريطة المدينة • اختر طريقاً لتحديد الوجهة"
    draw_string(get_theme_default_font(), Vector2(12,17), header_text, HORIZONTAL_ALIGNMENT_LEFT, size.x - 20, 10, Color(0.94,0.91,0.78))
    for fraction in [0.25,0.5,0.75]:
        var grid_fraction: float = float(fraction)
        var gx: float = inner.position.x + inner.size.x * grid_fraction
        var gy: float = inner.position.y + inner.size.y * grid_fraction
        draw_line(Vector2(gx,inner.position.y),Vector2(gx,inner.end.y),Color(0.22,0.34,0.36,0.35),1.0)
        draw_line(Vector2(inner.position.x,gy),Vector2(inner.end.x,gy),Color(0.22,0.34,0.36,0.35),1.0)
    for road in _world_roads:
        var road_from: Vector3 = road.get("from", Vector3.ZERO)
        var road_to: Vector3 = road.get("to", Vector3.ZERO)
        var road_type := str(road.get("type", "local"))
        var road_color := Color(0.70,0.76,0.77,0.88)
        if road_type in ["highway", "bridge", "runway"]:
            road_color = Color(0.91,0.78,0.43,0.94)
        elif road_type in ["race"]:
            road_color = Color(0.93,0.52,0.31,0.95)
        elif road_type in ["snow", "tunnel"]:
            road_color = Color(0.58,0.75,0.91,0.90)
        draw_line(_world_to_map(road_from,inner),_world_to_map(road_to,inner),road_color,2.0 if _expanded else 1.25,true)
    if _expanded and _gps_active and _gps_route_reachable:
        var previous_point := _world_to_map(_player_position, inner)
        for route_position in _gps_route_points:
            var route_point := _world_to_map(route_position, inner)
            draw_line(previous_point, route_point, Color(1.0,0.72,0.20,0.98), 3.2, true)
            previous_point = route_point
        var final_point := _world_to_map(_gps_destination, inner)
        draw_line(previous_point, final_point, Color(1.0,0.72,0.20,0.98), 3.2, true)
    for district in DISTRICTS:
        var p := _world_to_map(district.position,inner)
        draw_circle(p,4.0 if _expanded else 3.0,district.color)
        if _expanded:
            draw_string(get_theme_default_font(),p+Vector2(5,-4),str(district.name),HORIZONTAL_ALIGNMENT_LEFT,-1,9,Color(0.90,0.93,0.91))
    if _expanded:
        for region in _world_regions:
            var region_center: Vector3 = region.get("center", Vector3.ZERO)
            var region_type := str(region.get("type", "public"))
            var marker_color := Color(0.30,0.78,0.62)
            if region_type == "gang":
                marker_color = Color(0.92,0.30,0.27)
            elif region_type == "danger":
                marker_color = Color(0.95,0.55,0.25)
            elif region_type == "slippery":
                marker_color = Color(0.48,0.78,0.96)
            var marker_position := _world_to_map(region_center,inner)
            draw_circle(marker_position,3.2,marker_color)
            if region_type in ["gang", "danger", "slippery"]:
                draw_string(get_theme_default_font(),marker_position+Vector2(5,3),str(region.get("title","")),HORIZONTAL_ALIGNMENT_LEFT,inner.size.x*0.42,8,Color(0.88,0.91,0.90))
    if _gps_active:
        var destination_point := _world_to_map(_gps_destination, inner)
        draw_circle(destination_point,7.0,Color(1.0,0.72,0.20,0.95))
        draw_circle(destination_point,3.0,Color(0.10,0.14,0.17,1.0))
        if _expanded:
            var remaining := _player_position.distance_to(_gps_destination)
            var arrival_text := " • وصلت" if remaining <= GPS_ARRIVAL_DISTANCE else ""
            var route_text := _format_distance(_gps_route_length) if _gps_route_reachable else "لا يوجد مسار بري متصل"
            draw_string(get_theme_default_font(),Vector2(12,size.y-10),"الوجهة: %s%s" % [route_text,arrival_text],HORIZONTAL_ALIGNMENT_LEFT,size.x-20,9,Color(1.0,0.82,0.42))
    var player_point := _world_to_map(_player_position,inner)
    draw_circle(player_point,6.0,Color(0.98,0.80,0.24))
    var direction := Vector2(sin(_player_yaw),-cos(_player_yaw)).normalized()
    draw_line(player_point,player_point+direction*11.0,Color(1.0,0.92,0.55),2.5,true)
    draw_circle(player_point,2.5,Color(0.12,0.16,0.18))
