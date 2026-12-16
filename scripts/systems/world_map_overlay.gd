extends Control
const WORLD_MIN_X := -4500.0
const WORLD_MAX_X := 4500.0
const WORLD_MIN_Z := -4250.0
const WORLD_MAX_Z := 4250.0
const MAP_MARGIN := 10.0
const HEADER_HEIGHT := 23.0
var _world_roads: Array[Dictionary] = []
var _world_regions: Array[Dictionary] = []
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
    for record in records:
        if record is Dictionary and record.has("from") and record.has("to"):
            _world_roads.append(record)
    queue_redraw()
func set_world_regions(records: Array) -> void:
    _world_regions.clear()
    for record in records:
        if record is Dictionary and record.has("center") and record.has("title"):
            _world_regions.append(record)
    queue_redraw()
func set_player_state(position: Vector3, yaw: float) -> void:
    var moved := _player_position.distance_squared_to(position) >= 0.36
    var turned := absf(wrapf(yaw - _player_yaw, -PI, PI)) >= 0.035
    if moved or turned:
        _player_position = position
        _player_yaw = yaw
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
func _gui_input(event: InputEvent) -> void:
    var activate := false
    if event is InputEventScreenTouch and event.pressed:
        activate = true
    elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
        activate = true
    if activate:
        _expanded = not _expanded
        _apply_layout()
        queue_redraw()
        accept_event()
func _world_to_map(position: Vector3, rect: Rect2) -> Vector2:
    var usable := rect.size - Vector2(MAP_MARGIN * 2.0, MAP_MARGIN * 2.0)
    var nx := clampf((position.x - WORLD_MIN_X) / (WORLD_MAX_X - WORLD_MIN_X), 0.0, 1.0)
    var nz := clampf((position.z - WORLD_MIN_Z) / (WORLD_MAX_Z - WORLD_MIN_Z), 0.0, 1.0)
    return rect.position + Vector2(MAP_MARGIN + nx * usable.x, MAP_MARGIN + (1.0 - nz) * usable.y)
func _draw() -> void:
    var bounds := Rect2(Vector2.ZERO, size)
    draw_rect(bounds, Color(0.025,0.045,0.055,0.96), true)
    draw_rect(bounds, Color(0.42,0.58,0.58,0.95), false, 1.5)
    var inner := Rect2(Vector2(6, HEADER_HEIGHT), size - Vector2(12, HEADER_HEIGHT + 6))
    draw_rect(inner, Color(0.035,0.065,0.075,0.94), true)
    draw_string(get_theme_default_font(), Vector2(12,17), "خريطة المدينة  •  اضغط للتكبير", HORIZONTAL_ALIGNMENT_LEFT, size.x - 20, 10, Color(0.94,0.91,0.78))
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
    var player_point := _world_to_map(_player_position,inner)
    draw_circle(player_point,6.0,Color(0.98,0.80,0.24))
    var direction := Vector2(sin(_player_yaw),-cos(_player_yaw)).normalized()
    draw_line(player_point,player_point+direction*11.0,Color(1.0,0.92,0.55),2.5,true)
    draw_circle(player_point,2.5,Color(0.12,0.16,0.18))
