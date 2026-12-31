extends Node3D
## WISE CITY RP — world weather presentation layer.
## Lightweight GPU precipitation follows the local player/camera.
## Weather type/intensity/wind are inputs from authoritative world state;
## this script only renders them and never changes gameplay authority.

var follow_target: Node3D
var world_environment: WorldEnvironment
var rain_particles: GPUParticles3D
var snow_particles: GPUParticles3D
var mist_particles: GPUParticles3D
const GRAPHICS_PARTICLE_COUNTS := {
	"performance": {"rain": 520, "snow": 240, "mist": 48},
	"balanced": {"rain": 1200, "snow": 560, "mist": 100},
	"quality": {"rain": 2100, "snow": 1000, "mist": 190}
}

var _base_fog_density := 0.0
var _effects_enabled := true
var _current_weather := "clear"
var _weather_intensity := 1.0
var _wind_direction := Vector3.ZERO
var _graphics_profile := "balanced"

func configure(target: Node3D, environment_node: WorldEnvironment) -> void:
	follow_target = target
	world_environment = environment_node
	if is_instance_valid(world_environment) and world_environment.environment:
		_base_fog_density = world_environment.environment.fog_density
	_build_precipitation()

func set_graphics_profile(profile: String) -> void:
	var normalized := profile.strip_edges().to_lower()
	if not GRAPHICS_PARTICLE_COUNTS.has(normalized):
		normalized = "balanced"
	_graphics_profile = normalized
	var counts: Dictionary = GRAPHICS_PARTICLE_COUNTS[normalized]
	if is_instance_valid(rain_particles):
		rain_particles.amount = int(counts["rain"])
	if is_instance_valid(snow_particles):
		snow_particles.amount = int(counts["snow"])
	if is_instance_valid(mist_particles):
		mist_particles.amount = int(counts["mist"])
	set_weather(_current_weather, _effects_enabled, _weather_intensity, _wind_direction)

func set_effects_enabled(enabled: bool) -> void:
	set_weather(_current_weather, enabled, _weather_intensity, _wind_direction)

func _build_precipitation() -> void:
	rain_particles = _make_particles("Rain", 1800, 1.25, Vector3(24.0, 12.0, 24.0), Vector3(0.0, -1.0, 0.0), 22.0, 30.0, Vector3(0.035, 0.62, 0.0), Color(0.66, 0.77, 0.92, 0.52))
	snow_particles = _make_particles("Snow", 850, 5.0, Vector3(24.0, 12.0, 24.0), Vector3(0.0, -1.0, 0.0), 1.4, 3.2, Vector3(0.12, 0.12, 0.12), Color(0.91, 0.96, 1.0, 0.94))
	mist_particles = _make_particles("StormMist", 160, 7.0, Vector3(22.0, 5.0, 22.0), Vector3(-0.3, -0.15, 0.0), 0.25, 0.8, Vector3(0.65, 0.65, 0.65), Color(0.63, 0.70, 0.77, 0.16))

func _make_particles(label: String, count: int, lifetime_seconds: float, extents: Vector3, direction_vector: Vector3, speed_min: float, speed_max: float, quad_size: Vector3, tint: Color) -> GPUParticles3D:
	var particles := GPUParticles3D.new()
	particles.name = label
	particles.amount = count
	particles.lifetime = lifetime_seconds
	particles.explosiveness = 0.0
	particles.randomness = 0.35
	particles.local_coords = true
	particles.emitting = false
	var process := ParticleProcessMaterial.new()
	process.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	process.emission_box_extents = extents
	process.direction = direction_vector
	process.spread = 7.0 if label == "Rain" else 24.0
	process.initial_velocity_min = speed_min
	process.initial_velocity_max = speed_max
	process.gravity = Vector3(0.0, -1.0 if label == "Rain" else -0.25, 0.0)
	process.scale_min = 0.75
	process.scale_max = 1.25
	particles.process_material = process
	var quad := QuadMesh.new()
	quad.size = Vector2(quad_size.x, quad_size.y)
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.albedo_color = tint
	material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	material.no_depth_test = false
	quad.material = material
	particles.draw_pass_1 = quad
	add_child(particles)
	return particles

## Intensity is normalized 0..1. Wind is a horizontal direction/vector supplied
## by the world weather state; optional defaults preserve existing callers.
func set_weather(weather: String, effects_enabled: bool = true, intensity: float = 1.0, wind_direction: Vector3 = Vector3.ZERO) -> void:
	_current_weather = weather.strip_edges().to_lower()
	_effects_enabled = effects_enabled
	_weather_intensity = clampf(intensity, 0.0, 1.0)
	_wind_direction = Vector3(wind_direction.x, 0.0, wind_direction.z).limit_length(1.0)
	var rain_on := _effects_enabled and _current_weather in ["rain", "storm"] and _weather_intensity > 0.01
	var snow_on := _effects_enabled and _current_weather == "snow" and _weather_intensity > 0.01
	var mist_on := _effects_enabled and _current_weather in ["fog", "storm"] and _weather_intensity > 0.01
	if is_instance_valid(rain_particles):
		rain_particles.emitting = rain_on
		rain_particles.amount_ratio = _weather_intensity if rain_on else 0.0
		var rain_material := rain_particles.process_material as ParticleProcessMaterial
		if rain_material:
			rain_material.direction = Vector3(_wind_direction.x * 0.55, -1.0, _wind_direction.z * 0.55).normalized()
			rain_material.initial_velocity_min = lerpf(18.0, 22.0, _weather_intensity)
			rain_material.initial_velocity_max = lerpf(24.0, 30.0, _weather_intensity)
	if is_instance_valid(snow_particles):
		snow_particles.emitting = snow_on
		snow_particles.amount_ratio = _weather_intensity if snow_on else 0.0
		var snow_material := snow_particles.process_material as ParticleProcessMaterial
		if snow_material:
			snow_material.direction = Vector3(_wind_direction.x * 0.8, -1.0, _wind_direction.z * 0.8).normalized()
	if is_instance_valid(mist_particles):
		mist_particles.emitting = mist_on
		mist_particles.amount_ratio = _weather_intensity if mist_on else 0.0
	if is_instance_valid(world_environment) and world_environment.environment:
		var env := world_environment.environment
		env.fog_enabled = _effects_enabled and _current_weather in ["fog", "storm"] and _weather_intensity > 0.01
		match _current_weather:
			"fog":
				env.fog_density = lerpf(0.006, 0.032, _weather_intensity)
				env.fog_light_color = Color(0.66, 0.72, 0.75)
			"storm":
				env.fog_density = lerpf(0.004, 0.014, _weather_intensity)
				env.fog_light_color = Color(0.40, 0.47, 0.56)
			_:
				env.fog_density = _base_fog_density

func _process(_delta: float) -> void:
	if is_instance_valid(follow_target):
		global_position = follow_target.global_position + Vector3(0.0, 7.0, 0.0)
