extends CharacterBody3D

signal collision_damage(amount: int, remaining_health: float, impact_speed: float)

var drive_enabled := false
var drive_input := Vector2.ZERO
var brake_held := false
var handbrake_held := false
var speed := 0.0
var max_speed := 42.0
var acceleration := 9.5
var reverse_speed := 7.0
var steering := 0.72
var gravity := 9.8
var brake_strength := 20.0
var fuel_percent := 100.0
var health_percent := 100.0
var engine_level := 0
var brake_level := 0
var suspension_level := 0
var performance_level := 0
var current_gear := "N"
var odometer_m := 0.0
var vehicle_class := "family"
var _world_expansion: Node3D
var _collision_damage_cooldown := 0.0
const VehicleAudioScript = preload("res://scripts/systems/vehicle_audio.gd")
const VehicleVisualFactory = preload("res://scripts/vehicle_visual_factory.gd")
var _vehicle_audio: Node3D
var _daylight_factor := 1.0
var _world_weather := "clear"
var _daylight_factor := 1.0
var _world_weather := "clear"


func _ready() -> void:
    _world_expansion = get_tree().get_first_node_in_group("world_expansion") as Node3D
    _vehicle_audio = VehicleAudioScript.new()
    _vehicle_audio.name = "VehicleAudio"
    add_child(_vehicle_audio)


func configure_vehicle(model: Dictionary, vehicle: Dictionary) -> void:
    max_speed = float(model.get("max_speed", model.get("max_speed_mps", 42.0)))
    acceleration = float(model.get("acceleration", 9.5))
    vehicle_class = str(model.get("class", model.get("vehicle_class", "family"))).to_lower()
    engine_level = int(vehicle.get("engine_level", 0))
    brake_level = int(vehicle.get("brakes_level", 0))
    suspension_level = int(vehicle.get("suspension_level", 0))
    performance_level = int(vehicle.get("performance_level", 0))
    max_speed *= 1.0 + float(engine_level) * 0.06 + float(performance_level) * 0.05
    acceleration *= 1.0 + float(engine_level) * 0.05 + float(performance_level) * 0.035
    brake_strength = 20.0 + float(brake_level) * 2.5
    fuel_percent = float(vehicle.get("fuel", 100.0))
    health_percent = float(vehicle.get("health", 1000.0)) / 10.0
    odometer_m = float(vehicle.get("odometer", 0.0))


func set_world_lighting(daylight_factor: float, weather: String) -> void:
    _daylight_factor = clampf(daylight_factor, 0.0, 1.0)
    _world_weather = weather.strip_edges().to_lower()


func _update_vehicle_lighting() -> void:
    var low_visibility := _daylight_factor < 0.32 or _world_weather in ["rain", "storm", "fog", "snow"]
    VehicleVisualFactory.set_vehicle_lights(self, low_visibility, brake_held or handbrake_held, speed < -0.2)


func set_world_lighting(daylight_factor: float, weather: String) -> void:
    _daylight_factor = clampf(daylight_factor, 0.0, 1.0)
    _world_weather = weather.strip_edges().to_lower()


func _update_vehicle_lighting() -> void:
    var low_visibility := _daylight_factor < 0.32 or _world_weather in ["rain", "storm", "fog", "snow"]
    VehicleVisualFactory.set_vehicle_lights(self, low_visibility, brake_held or handbrake_held, speed < -0.2)


func speed_kmh() -> int:
    return int(round(absf(speed) * 3.6))


func gear_label() -> String:
    return current_gear


func _physics_process(delta: float) -> void:
    _update_vehicle_lighting()
    _collision_damage_cooldown = maxf(0.0, _collision_damage_cooldown - delta)
    var slippery := false
    if is_instance_valid(_world_expansion) and _world_expansion.has_method("is_slippery"):
        slippery = bool(_world_expansion.call("is_slippery", global_position))
    var traction := 0.68 if slippery else 1.0
    if vehicle_class in ["offroad", "suv", "pickup", "army", "republican_guard"]:
        traction *= 1.08
    elif vehicle_class in ["sports", "motorcycle"]:
        traction *= 0.94
    if not drive_enabled:
        velocity.x = move_toward(velocity.x, 0.0, 12.0 * delta)
        velocity.z = move_toward(velocity.z, 0.0, 12.0 * delta)
        if not is_on_floor():
            velocity.y -= gravity * delta
        else:
            velocity.y = 0.0
        move_and_slide()
        return

    var forward_axis := -drive_input.y
    var steer_axis := drive_input.x
    if Input.is_key_pressed(KEY_W): forward_axis = 1.0
    if Input.is_key_pressed(KEY_S): forward_axis = -1.0
    if Input.is_key_pressed(KEY_A): steer_axis = -1.0
    if Input.is_key_pressed(KEY_D): steer_axis = 1.0

    if brake_held:
        speed = move_toward(speed, 0.0, brake_strength * traction * delta)
    elif handbrake_held:
        speed = move_toward(speed, 0.0, brake_strength * 0.34 * traction * delta)
    elif forward_axis > 0.0:
        # A direction change first slows the car; it cannot instantly switch into reverse.
        if speed < -0.35:
            speed = move_toward(speed, 0.0, brake_strength * 0.55 * traction * delta)
        else:
            var speed_cap := max_speed * clampf(health_percent / 100.0, 0.4, 1.0)
            if fuel_percent <= 0.01:
                speed_cap = 0.0
            speed = move_toward(speed, speed_cap, acceleration * traction * delta)
    elif forward_axis < 0.0:
        if speed > 0.35:
            speed = move_toward(speed, 0.0, brake_strength * 0.55 * traction * delta)
        else:
            speed = move_toward(speed, -reverse_speed if fuel_percent > 0.01 else 0.0, acceleration * 0.62 * traction * delta)
    else:
        speed = move_toward(speed, 0.0, 1.15 * delta)

    var driven_distance := absf(speed) * delta
    odometer_m += driven_distance
    fuel_percent = maxf(0.0, fuel_percent - driven_distance * 0.0008)
    _update_gear()

    var speed_ratio := clampf(absf(speed) / maxf(max_speed, 1.0), 0.0, 1.0)
    if absf(speed) > 0.2:
        # Steering remains responsive at low speed and is progressively calmer at cruising speed.
        var steering_scale := lerpf(0.68, 0.30, speed_ratio)
        var class_steer := 1.18 if vehicle_class in ["sports", "motorcycle"] else (0.78 if vehicle_class in ["bus", "truck", "delivery", "ambulance"] else 1.0)
        var handbrake_turn := 1.16 if handbrake_held else 1.0
        rotation.y -= steer_axis * steering * class_steer * traction * steering_scale * delta * signf(speed) * handbrake_turn

    var forward := -global_basis.z
    var right := global_basis.x
    var horizontal := Vector3(velocity.x, 0.0, velocity.z)
    var forward_speed := horizontal.dot(forward)
    var lateral_speed := horizontal.dot(right)
    var lateral_grip := 5.5 + float(suspension_level) * 0.42
    if vehicle_class in ["sports", "motorcycle"]: lateral_grip += 1.0
    if vehicle_class in ["offroad", "suv", "pickup"]: lateral_grip -= 0.7
    if handbrake_held: lateral_grip = 1.15
    lateral_speed = move_toward(lateral_speed, 0.0, lateral_grip * traction * delta)
    forward_speed = lerpf(forward_speed, speed, 1.0 - exp(-7.5 * delta))
    horizontal = forward * forward_speed + right * lateral_speed
    velocity.x = horizontal.x
    velocity.z = horizontal.z
    if not is_on_floor():
        velocity.y -= gravity * delta
    else:
        velocity.y = 0.0
    var pre_collision_velocity := velocity
    move_and_slide()
    VehicleVisualFactory.update_wheel_motion(self, speed, steer_axis, delta)
    _check_collision_damage(pre_collision_velocity)


func _update_gear() -> void:
    if absf(speed) < 0.8:
        current_gear = "N"
    elif speed < 0.0:
        current_gear = "R"
    else:
        var ratio := clampf(absf(speed) / maxf(max_speed, 1.0), 0.0, 0.999)
        current_gear = str(clampi(int(floor(ratio * 6.0)) + 1, 1, 6))


func _check_collision_damage(pre_collision_velocity: Vector3) -> void:
    if _collision_damage_cooldown > 0.0 or get_slide_collision_count() <= 0:
        return
    var impact_speed := 0.0
    var impact_normal := Vector3.ZERO
    # A floor contact can be collision index 0 while a wall hit is index 1.
    # Inspect every contact and use the strongest horizontal impact.
    for index in range(get_slide_collision_count()):
        var collision := get_slide_collision(index)
        var collision_normal := collision.get_normal()
        if collision_normal.y > 0.65:
            continue
        var approach_speed := maxf(0.0, -pre_collision_velocity.dot(collision_normal))
        if approach_speed > impact_speed:
            impact_speed = approach_speed
            impact_normal = collision_normal
    if impact_speed < 8.0:
        return
    var damage := int(clampf((impact_speed - 7.0) * 1.8, 1.0, 100.0))
    health_percent = maxf(0.0, health_percent - float(damage) / 10.0)
    speed = move_toward(speed, 0.0, impact_speed * 0.55)
    velocity = velocity.slide(impact_normal)
    _collision_damage_cooldown = 0.65
    collision_damage.emit(damage, health_percent, impact_speed)
