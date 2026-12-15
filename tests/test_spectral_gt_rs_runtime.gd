extends SceneTree

const VehicleVisualFactory = preload("res://scripts/vehicle_visual_factory.gd")

func _initialize() -> void:
	call_deferred("_run_test")

func _run_test() -> void:
	var root := CharacterBody3D.new()
	root.name = "SpectralGTTestVehicle"
	get_root().add_child(root)
	if not VehicleVisualFactory.apply_model(root, "spectral_gt_rs"):
		_fail("VehicleVisualFactory could not load the pinned flagship GLB")
		return
	var visual := root.get_node_or_null("VehicleVisual") as Node3D
	if visual == null or visual.get_child_count() == 0:
		_fail("VehicleVisual wrapper or imported model is missing")
		return
	var model := visual.get_child(0) as Node3D
	if model == null or not is_equal_approx(model.rotation.y, PI * 0.5):
		_fail("The +X-authored car was not aligned to the WISE CITY -Z forward axis")
		return
	for wheel_name in ["Front_Left", "Front_Right", "Rear_Left", "Rear_Right"]:
		var pivot := model.get_node_or_null("WheelPivot_" + wheel_name) as Node3D
		if pivot == null or pivot.get_node_or_null("WheelSpin") == null:
			_fail("Wheel rig is incomplete: " + wheel_name)
			return
	var animation_player := model.find_child("*", "AnimationPlayer", true, false) as AnimationPlayer
	if animation_player == null:
		_fail("Imported GLB AnimationPlayer is missing")
		return
	for clip in ["Doors_PingPong", "Doors_PingPong.001", "Hood_Service_PingPong", "Steering_Input_PingPong"]:
		if not animation_player.has_animation(clip):
			_fail("Required imported animation is missing: " + clip)
			return
	var front_pivot := model.get_node("WheelPivot_Front_Left") as Node3D
	var rear_pivot := model.get_node("WheelPivot_Rear_Left") as Node3D
	var spin := front_pivot.get_node("WheelSpin") as Node3D
	var before := spin.rotation.z
	VehicleVisualFactory.update_wheel_motion(root, 20.0, 0.5, 0.1)
	if is_equal_approx(before, spin.rotation.z):
		_fail("Wheel spin did not respond to vehicle speed")
		return
	if not is_equal_approx(front_pivot.rotation.y, 0.15):
		_fail("Front wheel steering did not follow steering input")
		return
	if not is_zero_approx(rear_pivot.rotation.y):
		_fail("Rear wheel steering must remain neutral")
		return
	print("[SpectralGTTest] PASS: GLB, four animations, four wheel rigs and steering/roll runtime")
	root.queue_free()
	quit(0)

func _fail(message: String) -> void:
	push_error("[SpectralGTTest] FAIL: " + message)
	quit(1)
