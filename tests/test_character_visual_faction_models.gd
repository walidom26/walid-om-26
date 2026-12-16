extends SceneTree
## Verify faction player visuals use full skinned soldier GLBs, not box uniforms.

const CHARACTER_VISUAL := preload("res://scripts/character_visual.gd")
const VINISH_ROOT := "res://assets/models/user_pack/vinish_assets/"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var visual := Node3D.new()
	visual.set_script(CHARACTER_VISUAL)
	root.add_child(visual)
	await process_frame

	var army_data := {"faction_id":"army", "on_duty":true, "rank":1, "gender":"male"}
	visual.call("use_supplied_role_model", army_data)
	await process_frame
	var army_path := str(visual.get("current_external_model_path"))
	if not army_path.begins_with(VINISH_ROOT + "soldiers/"):
		_fail("Army did not resolve to a licensed full-body soldier model: " + army_path)
		return
	if not _check_rig(visual):
		return
	visual.call("apply_official_uniform", army_data)
	if not bool(visual.get("official_uniform_active")):
		_fail("Army official uniform state did not activate")
		return
	if (visual.get("official_uniform_nodes") as Array).size() != 0:
		_fail("box-built faction clothing was layered over the supplied uniform GLB")
		return

	var guard_data := {"faction_id":"republican_guard", "on_duty":true, "rank":8, "gender":"male"}
	visual.call("use_supplied_role_model", guard_data)
	await process_frame
	var guard_path := str(visual.get("current_external_model_path"))
	if not guard_path.begins_with(VINISH_ROOT + "soldiers/") or not guard_path.to_lower().contains("field-officer"):
		_fail("Republican Guard did not resolve to the distinct field-officer model: " + guard_path)
		return
	if not _check_rig(visual):
		return
	visual.call("apply_official_uniform", guard_data)
	if (visual.get("official_uniform_nodes") as Array).size() != 0:
		_fail("Republican Guard received primitive box uniform overlays")
		return

	print("[FactionCharacterVisualTest] PASS: Army and Republican Guard use complete skinned GLBs")
	quit(0)

func _check_rig(visual: Node3D) -> bool:
	var skeleton := visual.get("external_skeleton") as Skeleton3D
	if skeleton == null or skeleton.get_bone_count() < 15:
		_fail("supplied faction model has no usable humanoid skeleton")
		return false
	var bones: Dictionary = visual.get("external_bones")
	for key in ["left_leg", "right_leg", "left_arm", "right_arm", "spine", "head"]:
		if int(bones.get(key, -1)) < 0:
			_fail("faction rig is missing mapped bone: " + key)
			return false
	return true

func _fail(message: String) -> void:
	push_error("[FactionCharacterVisualTest] FAIL: " + message)
	quit(1)
