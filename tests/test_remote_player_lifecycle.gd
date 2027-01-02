extends SceneTree

func _initialize() -> void:
    call_deferred("_run")

func _check(condition: bool, message: String) -> bool:
    if not condition:
        push_error("FAIL: " + message)
        return false
    return true

func _run() -> void:
    var diamond_script := load("res://scripts/systems/diamond_facility_world.gd") as Script
    if not _check(diamond_script != null and diamond_script.can_instantiate(),
        "diamond facility world and its dependent scripts must compile cleanly"):
        quit(1)
        return
    # Keep this test isolated: adding the main scene to the tree would build
    # the complete 76.5 km² world and is unrelated to remote-player lifecycle.
    var packed := load("res://scenes/main.tscn") as PackedScene
    if not _check(packed != null, "main scene should load"):
        quit(1)
        return

    var game := packed.instantiate()
    if not _check(game.get_child_count() == 0, "fixture must remain uninitialized"):
        game.free()
        quit(1)
        return

    var pedestrians := game.find_children("CityPedestrian_*", "CharacterBody3D", true, false)
    if not _check(pedestrians.is_empty(), "uninitialized main scene must not contain preplaced AI pedestrians"):
        game.free()
        quit(1)
        return

    game.call("_on_live_player_update", 990001, Vector3(3.0, 0.0, 4.0), 0.5, "laugh")
    var remote_players: Dictionary = game.get("remote_players")
    var remote: Node3D = remote_players.get(990001)
    if not _check(is_instance_valid(remote), "remote player should be created"):
        game.free()
        quit(1)
        return
    var remote_visual := remote.get_node_or_null("CharacterVisual")
    if not _check(remote_visual != null, "remote should use the project's character visual"):
        game.free()
        quit(1)
        return

    game.call("_update_remote_players", 0.05)
    if not _check(str(remote_visual.get("animation_state")) == "laugh", "remote actor should apply the server-approved laugh emote"):
        game.free()
        quit(1)
        return

    game.call("_on_live_player_update", 990001, Vector3(4.0, 0.0, 4.0), 1.0, "kneel")
    game.call("_update_remote_players", 0.05)
    if not _check(str(remote_visual.get("animation_state")) == "kneel", "remote actor should update to the next server-approved kneel emote"):
        game.free()
        quit(1)
        return
    # This fixture deliberately stays outside the SceneTree; use local position
    # rather than global_position, which requires an in-tree node.
    if not _check(remote.position.x > 3.0 and remote.position.x < 4.0,
        "remote position should interpolate toward the latest snapshot"):
        game.free()
        quit(1)
        return

    # Exercise the actual leave handler directly instead of depending on an
    # autoload signal in a headless --script SceneTree fixture.
    game.call("_on_world_player_left", 990001)
    if not _check(not remote_players.has(990001), "leaving player's remote actor should be removed"):
        game.free()
        quit(1)
        return

    print("PASS: remote player applies replicated emotes, interpolates snapshots, and is removed on leave")
    game.free()
    quit(0)
