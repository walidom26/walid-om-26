extends Node3D
## Lightweight patrol and vision agent for the WISE CITY Diamond Facility.
## Detection is a gameplay hint only; the backend verifies the reporter's live pose,
## event roster and cooldown before raising the shared alarm.

const GUARD_MODEL := "res://assets/models/wise_city_patrol_officer_generated.glb"

var guard_id := "gate"
var route: Array[Vector3] = []
var patrol_speed := 1.15
var detection_radius := 22.0
var detection_half_angle_degrees := 58.0
var _target_index := 0
var _wait_remaining := 0.0
var _alert_check_elapsed := 0.0
var _visual: Node3D


func _ready() -> void:
    add_to_group("wise_city_diamond_guards")
    _load_visual()


func configure(new_guard_id: String, local_route: Array,
        speed := 1.15, sight_radius := 22.0, sight_angle := 58.0) -> void:
    guard_id = new_guard_id
    route.clear()
    for point in local_route:
        if point is Vector3:
            route.append(point)
    patrol_speed = clampf(speed, 0.65, 1.65)
    detection_radius = clampf(sight_radius, 8.0, 32.0)
    detection_half_angle_degrees = clampf(sight_angle, 25.0, 82.0)
    _target_index = 0
    _wait_remaining = 0.0
    if not route.is_empty():
        position = route[0]


func _process(delta: float) -> void:
    _alert_check_elapsed += delta
    if _alert_check_elapsed >= 0.45:
        _alert_check_elapsed = 0.0
        _check_local_intruder()
    if route.size() < 2:
        return
    if _wait_remaining > 0.0:
        _wait_remaining = maxf(0.0, _wait_remaining - delta)
        return
    var target := route[_target_index]
    var offset := target - position
    offset.y = 0.0
    if offset.length() <= 0.72:
        _target_index = (_target_index + 1) % route.size()
        _wait_remaining = 0.9
        return
    var direction := offset.normalized()
    position += direction * minf(patrol_speed * delta, offset.length())
    if direction.length_squared() > 0.001:
        look_at(global_position + direction, Vector3.UP)


func _check_local_intruder() -> void:
    var player := get_tree().get_first_node_in_group("local_player") as Node3D
    if not is_instance_valid(player):
        return
    if not bool(player.get_meta("diamond_facility_registered", false)):
        return
    var to_player := player.global_position - global_position
    var distance := to_player.length()
    if distance > detection_radius or distance < 1.0:
        return
    var direction := to_player.normalized()
    var forward := -global_transform.basis.z.normalized()
    if forward.dot(direction) < cos(deg_to_rad(detection_half_angle_degrees)):
        return
    if not _has_clear_sight(player):
        return

    var now_ms := Time.get_ticks_msec()
    var facility := get_parent()
    if not is_instance_valid(facility):
        return
    var last_alert_ms := int(facility.get_meta("last_guard_alert_ms", 0))
    if now_ms - last_alert_ms < 8500:
        return
    facility.set_meta("last_guard_alert_ms", now_ms)
    ApiClient.raise_v96_diamond_alert("guard_spotted")
    look_at(player.global_position, Vector3.UP)


func _has_clear_sight(player: Node3D) -> bool:
    var origin := global_position + Vector3.UP * 1.55
    var target := player.global_position + Vector3.UP * 1.1
    var query := PhysicsRayQueryParameters3D.create(origin, target, 1, [])
    query.collide_with_areas = false
    query.collide_with_bodies = true
    query.collision_mask = 1
    var result := get_world_3d().direct_space_state.intersect_ray(query)
    if result.is_empty():
        return true
    return result.get("collider") == player


func _load_visual() -> void:
    if not ResourceLoader.exists(GUARD_MODEL):
        push_warning("[DiamondFacilityGuard] Patrol model is missing.")
        return
    var packed := load(GUARD_MODEL) as PackedScene
    if packed == null:
        push_warning("[DiamondFacilityGuard] Patrol model failed to import.")
        return
    _visual = packed.instantiate() as Node3D
    if not is_instance_valid(_visual):
        return
    _visual.name = "DiamondSecurityOfficerVisual"
    _visual.scale = Vector3.ONE * 0.94
    _visual.rotation.y = PI
    add_child(_visual)
