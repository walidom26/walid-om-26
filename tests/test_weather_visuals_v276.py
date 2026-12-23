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
