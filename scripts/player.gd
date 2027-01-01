extends CharacterBody3D

@export var camera_pivot: Node3D
var mobile_input := Vector2.ZERO
var run_held := false
var jump_requested := false
var is_sprinting := false
var gravity: float = 9.8
var walk_speed := 4.4
var run_speed := 7.2
var ground_acceleration := 22.0
var ground_deceleration := 28.0
var air_control := 0.42
var jump_velocity := 5.6
var stamina := 100.0
var stamina_max := 100.0
var stamina_drain_per_second := 19.0
var stamina_regen_per_second := 13.0
var _sprint_recovery_delay := 0.0
var _footstep_player: AudioStreamPlayer3D
var _footstep_timer := 0.0
var _footstep_index := 0
var _footstep_streams: Dictionary = {}
var _world_expansion: Node3D
var _fall_start_y := 0.0
var _fall_damage_cooldown := 0.0
const FALL_SAFE_HEIGHT := 4.5

func _ready() -> void:
    _fall_start_y = global_position.y
    _world_expansion = get_tree().get_first_node_in_group("world_expansion") as Node3D
    _footstep_streams = {
        "default": [
            load("res://assets/audio/library/instrictlogic/foley-weather-environment/footstep-01-d84ee2af.ogg"),
            load("res://assets/audio/library/instrictlogic/foley-weather-environment/footstep-02-e1daeadd.ogg")
        ],
        "wet": [
            load("res://assets/audio/library/instrictlogic/foley-weather-environment/footstep-wet-01-678312c7.ogg"),
            load("res://assets/audio/library/instrictlogic/foley-weather-environment/footstep-wet-02-fa9f0b4f.ogg"),
            load("res://assets/audio/library/instrictlogic/foley-weather-environment/footstep-wet-03-3bc2d7e2.ogg")
        ],
        "gravel": [load("res://assets/audio/library/opengameart-v57/oga-footsteps/gravel.ogg")],
        "leaves": [
            load("res://assets/audio/library/opengameart-v57/oga-footsteps/leaves01.ogg"),
            load("res://assets/audio/library/opengameart-v57/oga-footsteps/leaves02.ogg")
        ],
        "mud": [load("res://assets/audio/library/opengameart-v57/oga-footsteps/mud02.ogg")],
        "stone": [load("res://assets/audio/library/opengameart-v57/oga-footsteps/stone01.ogg")],
        "wood": [
            load("res://assets/audio/library/opengameart-v57/oga-footsteps/wood01.ogg"),
            load("res://assets/audio/library/opengameart-v57/oga-footsteps/wood02.ogg"),
            load("res://assets/audio/library/opengameart-v57/oga-footsteps/wood03.ogg")
        ],
        "concrete": [
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-000-39c65348.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-001-49f6e2e5.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-002-ec46252d.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-003-3e49c665.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-concrete-004-4f8824c0.ogg")
        ],
        "grass": [
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-000-d69fdf5d.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-001-b6257af3.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-002-8f4cc9a1.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-003-9590e418.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-grass-004-5fe3bf58.ogg")
        ],
        "snow": [
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-000-18369f16.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-001-a3cbea12.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-002-38fd9540.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-003-081e853b.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-snow-004-1dff9112.ogg")
        ],
        "carpet": [
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-carpet-000-72368f50.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-carpet-001-85f5bb90.ogg"),
            load("res://assets/audio/library/instrictlogic/material-impacts-footsteps/footstep-carpet-003-375b9e9f.ogg")
        ]
    }
    _footstep_player = AudioStreamPlayer3D.new()
    _footstep_player.name = "PlayerFootsteps"
    _footstep_player.volume_db = -12.0
    _footstep_player.max_distance = 22.0
    _footstep_player.unit_size = 5.0
    add_child(_footstep_player)

func _physics_process(delta: float) -> void:
    _fall_damage_cooldown = maxf(0.0, _fall_damage_cooldown - delta)
    var was_on_floor := is_on_floor()
    if was_on_floor:
        _fall_start_y = global_position.y
    var input_vec := mobile_input
    var keys := Vector2(
        float(Input.is_key_pressed(KEY_D)) - float(Input.is_key_pressed(KEY_A)),
        float(Input.is_key_pressed(KEY_S)) - float(Input.is_key_pressed(KEY_W))
    )
    if keys.length() > 0.01:
        input_vec = keys
    input_vec = input_vec.limit_length(1.0)

    if not is_on_floor():
        velocity.y -= gravity * delta
    else:
        velocity.y = 0.0
        if jump_requested:
            velocity.y = jump_velocity
            jump_requested = false
    if not is_on_floor() and jump_requested:
        jump_requested = false

    var basis := global_basis
    if camera_pivot:
        basis = camera_pivot.global_basis
    var dir := basis * Vector3(input_vec.x, 0, input_vec.y)
    dir.y = 0
    dir = dir.normalized()
    var carrying_diamond_bag := bool(get_meta("diamond_bag_carrier", false))
    # The single secured shipment is heavy: its carrier can walk, but sprint is disabled.
    var wants_sprint := (run_held or Input.is_key_pressed(KEY_SHIFT)) and not carrying_diamond_bag
    var sprinting := wants_sprint and stamina > 0.5 and dir.length_squared() > 0.01
    is_sprinting = sprinting
    if sprinting:
        stamina = maxf(0.0, stamina - stamina_drain_per_second * delta)
        _sprint_recovery_delay = 0.8
    else:
        _sprint_recovery_delay = maxf(0.0, _sprint_recovery_delay - delta)
        if _sprint_recovery_delay <= 0.0:
            stamina = minf(stamina_max, stamina + stamina_regen_per_second * delta)
    var speed := run_speed if sprinting else (walk_speed * 0.78 if carrying_diamond_bag else walk_speed)
    var target_horizontal := dir * speed
    var horizontal := Vector3(velocity.x, 0.0, velocity.z)
    var control := ground_acceleration if dir.length_squared() > 0.01 else ground_deceleration
    if not is_on_floor():
        control *= air_control
    horizontal = horizontal.move_toward(target_horizontal, control * delta)
    velocity.x = horizontal.x
    velocity.z = horizontal.z
    if dir.length() > 0.01:
        rotation.y = lerp_angle(rotation.y, atan2(-dir.x, -dir.z), delta * 8.0)
    move_and_slide()
    if was_on_floor and not is_on_floor():
        _fall_start_y = global_position.y
    elif not was_on_floor and is_on_floor():
        _apply_fall_damage(_fall_start_y - global_position.y)
    _update_footstep_audio(delta)


func _apply_fall_damage(drop_height: float) -> void:
    if drop_height < FALL_SAFE_HEIGHT or _fall_damage_cooldown > 0.0:
        return
    if not ApiClient.has_authenticated_session():
        return
    var damage := clampi(int(round((drop_height - FALL_SAFE_HEIGHT) * 7.0)), 1, 50)
    var request_error: Error = ApiClient.report_medical_damage(damage)
    _fall_damage_cooldown = 2.0 if request_error == OK else 0.75


func _update_footstep_audio(delta: float) -> void:
    if not is_instance_valid(_footstep_player):
        return
    var horizontal_speed := Vector2(velocity.x, velocity.z).length()
    if not is_on_floor() or horizontal_speed < 0.9:
        _footstep_timer = 0.0
        return
    _footstep_timer -= delta
    if _footstep_timer > 0.0:
        return
    var surface := _get_footstep_surface()
    var streams: Array = _footstep_streams.get(surface, _footstep_streams.get("default", []))
    if streams.is_empty():
        streams = _footstep_streams.get("default", [])
    if streams.is_empty():
        return
    var stream: Variant = streams[_footstep_index % streams.size()]
    _footstep_index += 1
    if stream is AudioStream:
        _footstep_player.stream = stream
        _footstep_player.pitch_scale = 0.97 if _footstep_index % 2 == 0 else 1.03
        _footstep_player.play()
    _footstep_timer = 0.36 if is_sprinting else 0.53


func _get_footstep_surface() -> String:
    var query := PhysicsRayQueryParameters3D.create(
        global_position + Vector3.UP * 0.45,
        global_position - Vector3.UP * 1.4
    )
    query.exclude = [get_rid()]
    var hit := get_world_3d().direct_space_state.intersect_ray(query)
    var collider: Object = hit.get("collider") if not hit.is_empty() else null
    if collider is Node:
        var resolved_surface := _surface_from_ancestors(collider as Node)
        if not resolved_surface.is_empty():
            return resolved_surface
    if is_instance_valid(_world_expansion) and _world_expansion.has_method("is_slippery"):
        if bool(_world_expansion.call("is_slippery", global_position)):
            return "wet"
    return "default"


## Surface tags may live on the StaticBody/parent while the ray hits a child collider.
func _surface_from_ancestors(start: Node) -> String:
    var node: Node = start
    for _depth in range(6):
        if not is_instance_valid(node):
            break
        if node.has_meta("surface_type"):
            var tagged := str(node.get_meta("surface_type")).to_lower()
            if tagged in _footstep_streams:
                return tagged
        for surface in ["wood", "gravel", "leaves", "mud", "wet", "stone", "grass", "concrete", "snow", "carpet"]:
            if node.is_in_group("surface_" + surface) or node.name.to_lower().contains(surface):
                return surface
        var lower_name := node.name.to_lower()
        if lower_name.contains("grass") or lower_name.contains("lawn") or lower_name.contains("turf"):
            return "grass"
        if lower_name.contains("snow") or lower_name.contains("ice_snow"):
            return "snow"
        if lower_name.contains("carpet") or lower_name.contains("rug"):
            return "carpet"
        if lower_name.contains("asphalt") or lower_name.contains("concrete") or lower_name.contains("road") or lower_name.contains("pavement"):
            return "concrete"
        node = node.get_parent()
    return ""
