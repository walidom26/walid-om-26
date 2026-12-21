extends SceneTree

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    # Instantiate the real main scene without adding it to the SceneTree.
    # Adding it would execute the full 76.5 km² world _ready() build, which
    # this focused remote-player lifecycle test does not need.
    var packed := load("res://scenes/main.tscn") as PackedScene
    assert(packed != null, "main scene should load")
    var game := packed.instantiate()
    assert(game.get_child_count() == 0, "fixture must remain uninitialized")

    var pedestrians := game.find_children("CityPedestrian_*", "CharacterBody3D", true, false)
    assert(pedestrians.is_empty(), "uninitialized main scene must not contain preplaced AI pedestrians")

    var api_client: Node = root.get_node("ApiClient")
    var on_player_left := Callable(game, "_on_world_player_left")
    if not api_client.world_player_left.is_connected(on_player_left):
        api_client.world_player_left.connect(on_player_left)

    game.call("_on_live_player_update", 990001, Vector3(3.0, 0.0, 4.0), 0.5)
    var remote_players: Dictionary = game.get("remote_players")
    var remote: Node3D = remote_players.get(990001)
    assert(is_instance_valid(remote), "remote player should be created")
    assert(remote.get_node_or_null("CharacterVisual") != null, "remote should use the project's character visual")

    game.call("_on_live_player_update", 990001, Vector3(4.0, 0.0, 4.0), 1.0)
    game.call("_update_remote_players", 0.05)
    assert(remote.global_position.x > 3.0 and remote.global_position.x < 4.0,
        "remote position should interpolate toward the latest snapshot")

    api_client.emit_signal("world_player_left", 990001)
    assert(not remote_players.has(990001), "leaving player's remote actor should be removed")

    print("PASS: remote player uses character visual, interpolates snapshots, and is removed on leave")
    game.free()
    quit(0)
