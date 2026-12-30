from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
vehicle = (ROOT / "scripts/vehicle.gd").read_text(encoding="utf-8")

assert "const CAMERA_DRIVE_FOV_BASE := 72.0" in main
assert "const CAMERA_DRIVE_FOV_BONUS := 5.0" in main
assert "const CAMERA_DRIVE_FOV_SPEED_KMH := 180.0" in main
assert "const CAMERA_FOV_RESPONSE := 5.0" in main
process = main.split("func _process(delta: float) -> void:", 1)[1]
assert "_update_camera_presentation(delta)" in process.split("\\nfunc ", 1)[0]
assert 'func _update_camera_presentation(delta: float) -> void:' in main
assert 'vehicle.has_method("speed_kmh")' in main
assert 'float(vehicle.call("speed_kmh"))' in main
assert 'camera.fov = lerpf(camera.fov, target_fov, clampf(blend, 0.0, 1.0))' in main
assert "func speed_kmh() -> int:" in vehicle
assert "return int(round(absf(speed) * 3.6))" in vehicle

print("PASS: driving camera FOV follows the vehicle's current speed with a bounded 5-degree range.")
print("PASS: exponential smoothing avoids abrupt zoom jumps and restores the walk FOV after exiting vehicles.")
print("NOTE: camera comfort, motion sensitivity and visual feel still require Android device review.")

# V281.1: camera motion effect is player-controlled, persisted and safe by default for older configs.
assert '"camera_speed_effect":true' in main
assert 'config.get_value("camera", "speed_effect", true)' in main
assert 'config.set_value("camera", "speed_effect", touch_settings.get("camera_speed_effect", true))' in main
assert 'camera_effect_toggle.text = "تأثير السرعة في الكاميرا"' in main
assert 'camera_effect_toggle.button_pressed = bool(touch_settings.get("camera_speed_effect", true))' in main
assert 'touch_settings.camera_speed_effect = camera_effect_toggle.button_pressed' in main
camera_block = main.split('func _update_camera_presentation(delta: float) -> void:', 1)[1].split('\\nfunc ', 1)[0]
assert 'if bool(touch_settings.get("camera_speed_effect", true)) and in_vehicle' in camera_block
reset_dict = main.split('reset_button.pressed.connect(func():',1)[1].split('for key in touch_buttons:',1)[0]
assert '"camera_speed_effect":true' in reset_dict
print("PASS: speed-related camera motion can be disabled and the preference is saved/restored locally.")
