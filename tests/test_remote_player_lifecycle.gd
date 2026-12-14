extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed := load("res://scenes/main.tscn") as PackedScene
	assert(packed != null, "main scene should load")
	var game := packed.instantiate()
	root.add_child(game)
	await process_frame
	var pedestrians := game.find_children("CityPedestrian_*", "CharacterBody3D", true, false)
	assert(pedestrians.is_empty(), "city must not spawn AI pedestrians; only real players populate the world")
	game._on_live_player_update(990001, Vector3(3.0, 0.0, 4.0), 0.5)
	var remote: Node3D = game.remote_players.get(990001)
	assert(is_instance_valid(remote), "remote player should be created")
	assert(remote.get_node_or_null("CharacterVisual") != null, "remote should use the project's character visual")
	game._on_live_player_update(990001, Vector3(4.0, 0.0, 4.0), 1.0)
	game._update_remote_players(0.05)
	assert(remote.global_position.x > 3.0 and remote.global_position.x < 4.0, "remote position should interpolate toward the latest snapshot")
	var api_client: Node = root.get_node("ApiClient")
	api_client.emit_signal("world_player_left", 990001)
	assert(not game.remote_players.has(990001), "leaving player's remote actor should be removed")
	print("PASS: remote player uses character visual, interpolates snapshots, and is removed on leave")
	game.queue_free()
	quit()
