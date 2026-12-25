extends SceneTree
## Verify faction player visuals use full skinned soldier GLBs, not box uniforms.

const CHARACTER_VISUAL := preload("res://scripts/character_visual.gd")
const UNIFORM_REGISTRY := preload("res://scripts/systems/faction_uniform_registry.gd")
const VINISH_ROOT := "res://assets/models/user_pack/vinish_assets/"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	for faction_id in ["police", "army", "republican_guard", "ems"]:
		for rank in range(14):
			var uniform := UNIFORM_REGISTRY.resolve({"faction_id":faction_id, "on_duty":true, "rank":rank, "unit_id":"general"})
			if not bool(uniform.get("official", false)) or int(uniform.get("rank", -1)) != rank or str(uniform.get("rank_title", "")).is_empty():
				_fail("Official uniform registry does not resolve rank %d for %s" % [rank, faction_id])
				return
	var off_duty_uniform := UNIFORM_REGISTRY.resolve({"faction_id":"police", "on_duty":false, "rank":8})
	if bool(off_duty_uniform.get("official", true)):
		_fail("Police member off duty still receives an official uniform")
		return

	var visual := Node3D.new()
	visual.set_script(CHARACTER_VISUAL)
	root.add_child(visual)
	await process_frame

	var civilian_model_path := "res://assets/models/submitted_materials/source_archive/222/New Folder 5/businessman-rigged.glb"
	if not FileAccess.file_exists(civilian_model_path):
		_fail("civilian override fixture is missing")
		return
	var army_data := {"faction_id":"army", "on_duty":true, "rank":1, "gender":"male", "character_model_path":civilian_model_path}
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

	var police_data := {"faction_id":"police", "on_duty":true, "rank":6, "unit_id":"swat", "gender":"male"}
	visual.call("use_supplied_role_model", police_data)
	await process_frame
	var police_path := str(visual.get("current_external_model_path"))
	if not police_path.ends_with("/police-officer-rigged.glb") or not FileAccess.file_exists(police_path):
		_fail("Police SWAT did not resolve to the supplied full-body officer model: " + police_path)
		return
	if not _check_rig(visual):
		return
	visual.call("apply_official_uniform", police_data)
	if not bool(visual.get("police_uniform_active")):
		_fail("Police unit-specific official uniform state did not activate")
		return

	for ems_case in [
		{"gender":"male", "expected":"doctor-rigged.glb"},
		{"gender":"female", "expected":"nurse-rigged.glb"}
	]:
		var ems_data := {"faction_id":"ems", "on_duty":true, "rank":6, "unit_id":"ambulance", "gender":ems_case.gender}
		visual.call("use_supplied_role_model", ems_data)
		await process_frame
		var ems_path := str(visual.get("current_external_model_path"))
		if not ems_path.ends_with(str(ems_case.expected)) or not FileAccess.file_exists(ems_path):
			_fail("EMS gender-specific role model is missing or incorrectly resolved: " + ems_path)
			return
		if not _check_rig(visual):
			return
		visual.call("apply_official_uniform", ems_data)
		if not bool(visual.get("official_uniform_active")):
			_fail("EMS official uniform state did not activate for " + str(ems_case.gender))
			return
		if (visual.get("official_uniform_nodes") as Array).size() != 0:
			_fail("EMS supplied uniform GLB received primitive box clothing overlays")
			return

	var leave_data := {"faction_id":"ems", "on_duty":false, "on_leave":true, "rank":6, "gender":"female"}
	visual.call("use_supplied_role_model", leave_data)
	await process_frame
	if str(visual.get("current_external_model_path")) != "res://assets/models/characters/charactercreator_cc0/base_body_anim.glb":
		_fail("EMS member on approved leave did not return to the civilian appearance model")
		return

	print("[FactionCharacterVisualTest] PASS: Police, Army, Republican Guard and EMS role models use complete skinned GLBs; approved leave restores civilian model")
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
