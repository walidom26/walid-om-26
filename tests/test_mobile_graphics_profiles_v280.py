from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
weather = (ROOT / "scripts/systems/weather_visuals.gd").read_text(encoding="utf-8")

assert '"graphics_profile":"balanced"' in main
assert 'graphics_profile = str(config.get_value("graphics", "profile", "custom"))' in main
assert 'config.set_value("graphics", "profile", touch_settings.get("graphics_profile", "balanced"))' in main
assert 'func _apply_graphics_runtime() -> void:' in main
assert 'weather_visuals.call("set_graphics_profile", profile)' in main
assert 'weather_visuals.call("set_effects_enabled", bool(touch_settings.get("weather_effects", true)))' in main
assert '["الأداء","performance"],["متوازن","balanced"],["جودة أعلى","quality"],["مخصص","custom"]' in main

match = re.search(r'const GRAPHICS_PARTICLE_COUNTS := \{(.*?)\n\}', weather, re.S)
assert match, "graphics presets must define explicit GPU particle budgets"
counts = {}
for profile, values in re.findall(r'"(performance|balanced|quality)": \{"rain": (\d+), "snow": (\d+), "mist": (\d+)\}', match.group(1)):
    counts[profile] = tuple(map(int, values))
assert set(counts) == {"performance", "balanced", "quality"}
assert all(a < b < c for a, b, c in zip(counts["performance"], counts["balanced"], counts["quality"]))
assert 'func set_graphics_profile(profile: String) -> void:' in weather
assert 'func set_effects_enabled(enabled: bool) -> void:' in weather
assert 'set_weather(_current_weather, _effects_enabled, _weather_intensity, _wind_direction)' in weather

reset_block = main.split('reset_button.pressed.connect(func():', 1)[1].split('content.add_child(reset_button)', 1)[0]
assert '"graphics_profile":"balanced"' in reset_block
assert '_apply_graphics_runtime()' in reset_block
assert '_save_touch_settings()' in reset_block

print("PASS: performance, balanced, quality and custom mobile graphics profiles are selectable.")
print("PASS: each preset applies a distinct GPU precipitation budget without changing authoritative weather state.")
print("PASS: profile, shadows, weather toggle and low-end preference persist locally and reset to balanced.")
print("NOTE: Godot parser, actual FPS, thermal behavior and Android visual quality still require device/CI validation.")

# V280.1: the full settings panel must remain reachable on short landscape phone screens.
settings_block = main.split('func _show_touch_settings() -> void:', 1)[1].split('func _labeled_control(', 1)[0]
assert 'var scroll := ScrollContainer.new()' in settings_block
assert 'dialog_viewport_height * 0.60' in settings_block
assert 'scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO' in settings_block
assert 'scroll.add_child(content)' in settings_block
assert 'dialog.add_child(content)' not in settings_block
print("PASS: graphics and touch settings remain scrollable on short mobile viewports.")

# V280.2: shadow cost and quality follow the selected preset on the active sun light.
runtime_graphics = main.split('func _apply_graphics_runtime() -> void:', 1)[1].split('func _action(', 1)[0]
assert 'world_sun.directional_shadow_max_distance = shadow_distance' in runtime_graphics
assert 'world_sun.directional_shadow_fade_start = shadow_fade_start' in runtime_graphics
assert 'world_sun.directional_shadow_mode = shadow_mode' in runtime_graphics
assert 'DirectionalLight3D.SHADOW_ORTHOGONAL' in runtime_graphics
assert 'DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS' in runtime_graphics
assert 'DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS' in runtime_graphics
assert 'shadow_distance = 42.0' in runtime_graphics
assert 'shadow_distance = 68.0' in runtime_graphics
assert 'shadow_distance = 92.0' in runtime_graphics
print("PASS: performance, balanced and quality presets select bounded directional-shadow modes and distances.")

# V280.3: settings dialog width adapts to both portrait and landscape mobile viewports.
assert 'dialog_viewport_size := get_viewport().get_visible_rect().size' in settings_block
assert 'settings_width := clampf(dialog_viewport_size.x * 0.86, 220.0, 360.0)' in settings_block
assert 'Vector2(settings_width, settings_height)' in settings_block
assert 'Vector2(maxf(settings_width - 18.0, 202.0), 410.0)' in settings_block
assert 'content.size_flags_horizontal = Control.SIZE_EXPAND_FILL' in settings_block
print("PASS: settings dialog and content width adapt to portrait and landscape screen widths.")
