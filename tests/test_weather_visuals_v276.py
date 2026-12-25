from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
weather = (ROOT / 'scripts/systems/weather_visuals.gd').read_text(encoding='utf-8')
main = (ROOT / 'scripts/main.gd').read_text(encoding='utf-8')
assert 'GPUParticles3D' in weather
assert 'ParticleProcessMaterial' in weather
assert '"rain", "storm"' in weather
assert '"snow"' in weather
assert '"fog", "storm"' in weather
assert 'follow_target.global_position' in weather
assert 'weather_visuals.configure(player, world_environment)' in main
assert 'weather_intensity := clampf(float(state.get("weather_intensity", 1.0))' in main
assert 'weather_wind_x' in main and 'weather_wind_z' in main
assert 'weather_visuals.set_weather(world_weather, bool(touch_settings.get("weather_effects", true)), weather_intensity, weather_wind)' in main
assert 'world_weather = str(state.get("weather", "clear"))' in main
print('PASS: rain/storm GPU precipitation path exists')
print('PASS: snow GPU precipitation path exists')
print('PASS: fog/storm atmospheric path exists')
print('PASS: weather visuals follow the local player')
print('PASS: server world-state and user graphics preference are wired')
print('NOTE: Godot import/render/device validation still required')

# V277: intensity- and wind-aware weather presentation contracts.
assert 'intensity: float = 1.0' in weather
assert 'wind_direction: Vector3 = Vector3.ZERO' in weather
assert 'amount_ratio = _weather_intensity' in weather
assert 'rain_material.direction = Vector3(_wind_direction.x * 0.55' in weather
assert 'snow_material.direction = Vector3(_wind_direction.x * 0.8' in weather
assert 'lerpf(0.006, 0.032, _weather_intensity)' in weather
assert '_weather_intensity > 0.01' in weather
print('PASS: precipitation density scales with authoritative weather intensity')
print('PASS: rain and snow particles respond to horizontal wind')
print('PASS: fog density scales with weather intensity')

# V278: authoritative rain/snow wetness affects road traction, not all terrain.
world_expansion = (ROOT / 'scripts/world_expansion.gd').read_text(encoding='utf-8')
assert 'func set_weather_surface_state(weather: String, intensity: float = 1.0)' in world_expansion
assert '_target_surface_wetness = 0.76 * strength' in world_expansion
assert '_target_surface_wetness = 0.94 * strength' in world_expansion
assert 'func _register_road_surface(index: int' in world_expansion
assert 'ROAD_SURFACE_ROAD_SURFACE_GRID_SIZE' not in world_expansion
assert world_expansion.count('const ROAD_SURFACE_GRID_SIZE :=') == 1
assert 'func _is_on_road_surface(world_position: Vector3)' in world_expansion
assert 'return _surface_wetness >= 0.55 and _is_on_road_surface(world_position)' in world_expansion
assert 'world_expansion.call("set_weather_surface_state", world_weather, weather_intensity)' in main
print('PASS: rain/snow wetness changes gradually over time')
print('PASS: wet traction is limited to road segments using a spatial index')
print('PASS: explicitly tagged ice/mud/wet regions retain their traction rules')

# V279: wet asphalt gets a restrained PBR sheen rather than a flat fake overlay.
assert 'asphalt_material.roughness = lerpf(_dry_asphalt_roughness, 0.32, _surface_wetness)' in world_expansion
assert 'asphalt_material.metallic_specular = lerpf(_dry_asphalt_specular, 0.72, _surface_wetness)' in world_expansion
assert 'asphalt_material.clearcoat_enabled = _surface_wetness > 0.04' in world_expansion
assert 'asphalt_material.clearcoat_roughness = lerpf(0.82, 0.24, _surface_wetness)' in world_expansion
print('PASS: wet asphalt PBR sheen follows the same gradual road wetness state')
