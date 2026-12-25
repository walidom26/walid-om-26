extends SceneTree
## Runtime test for the fully generated continuous city and its detailed district content.

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed := load("res://scenes/main.tscn") as PackedScene
	if packed == null:
		_fail("main scene could not be loaded")
		return
	var game := packed.instantiate()
	root.add_child(game)
	await process_frame
	await physics_frame
	var expansion := game.get_node_or_null("WorldExpansion")
	if expansion == null:
		_fail("WorldExpansion node is missing")
		return
	if not expansion.has_method("get_world_summary"):
		_fail("WorldExpansion does not expose its runtime summary")
		return
	var summary: Dictionary = expansion.call("get_world_summary")
	if str(summary.get("world_mode", "")) != "single_continuous_city":
		_fail("the world is not configured as one continuous city")
		return
	if int(summary.get("neighborhoods", 0)) != 25:
		_fail("expected 25 connected city neighborhoods")
		return
	if int(summary.get("buildings", 0)) < 600:
		_fail("the generated city has fewer than 600 registered buildings")
		return
	if int(summary.get("civic_faction_landmarks", 0)) < 3:
		_fail("civic and faction landmarks were not instantiated")
		return
	var gang_hqs := get_tree().get_nodes_in_group("gang_headquarters")
	if int(summary.get("gang_headquarters", 0)) != 6 or gang_hqs.size() != 6:
		_fail("expected exactly 6 independent gang headquarters")
		return
	if get_tree().get_nodes_in_group("gang_private_room_anchor").size() != 36:
		_fail("expected 6 private room anchors in each of the 6 gang headquarters")
		return
	if get_tree().get_nodes_in_group("gang_headquarters_parking").size() != 6:
		_fail("expected private parking at all 6 gang headquarters")
		return
	for hq in gang_hqs:
		if int(hq.get_meta("private_room_count", 0)) != 6 or int(hq.get_meta("gang_capacity", 0)) != 6:
			_fail("each gang headquarters must expose 6 private rooms and 6 gang slots")
			return
	print("[RichQuarterTest] PASS: continuous city runtime summary, 25 neighborhoods, %d buildings, civic landmarks and 6 gang HQs with 36 room anchors" % int(summary.get("buildings", 0)))
	quit(0)

func _fail(message: String) -> void:
	push_error("[RichQuarterTest] FAIL: " + message)
	quit(1)
