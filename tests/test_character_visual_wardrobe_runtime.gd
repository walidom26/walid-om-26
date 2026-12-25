extends SceneTree
## Runtime regression test: the live CharacterVisual must use real CC0 skinned garments.

const VISUAL_SCRIPT = preload("res://scripts/character_visual.gd")
const BODY_PATH := "res://assets/models/characters/charactercreator_cc0/base_body_anim.glb"

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var visual := Node3D.new()
    visual.set_script(VISUAL_SCRIPT)
    root.add_child(visual)
    await process_frame
    await process_frame

    if str(visual.get("current_external_model_path")) != BODY_PATH:
        _fail("live civilian visual did not load the CC0 animated base body")
        return
    if not bool(visual.get("charactercreator_model_active")):
        _fail("live civilian visual did not activate the modular CharacterCreator wardrobe")
        return

    var skeleton := visual.get("external_skeleton") as Skeleton3D
    if skeleton == null or skeleton.get_bone_count() < 50:
        _fail("live civilian model does not expose the shared 53-bone skeleton")
        return

    var default_wardrobe: Dictionary = visual.get("charactercreator_wardrobe")
    for slot in ["top", "bottom", "shoes", "hair"]:
        if not _valid_skinned_slot(default_wardrobe, slot, skeleton):
            _fail("default live wardrobe slot is missing or not bound to the player rig: " + slot)
            return

    var appearance := {
        "gender": "female",
        "skin_tone": "dark",
        "hair_style": "long",
        "hair_color": "brown",
        "outfit": {
            "top": "dress",
            "shoes": "boots",
            "body_type": "athletic",
            "age_group": "adult"
        }
    }
    visual.call("apply_appearance", appearance)
    await process_frame
    await process_frame

    var wardrobe: Dictionary = visual.get("charactercreator_wardrobe")
    if not _valid_skinned_slot(wardrobe, "top", skeleton):
        _fail("selected dress did not produce a skinned garment")
        return
    if wardrobe.get("bottom") != null:
        _fail("dress outfit incorrectly spawned a separate lower garment")
        return
    if not _valid_skinned_slot(wardrobe, "shoes", skeleton):
        _fail("selected boots did not produce a skinned footwear mesh")
        return
    if not _valid_skinned_slot(wardrobe, "hair", skeleton):
        _fail("selected long hairstyle did not produce a skinned hair mesh")
        return
    var underwear: Array = wardrobe.get("underwear", [])
    if underwear.size() != 2:
        _fail("female character must receive both matching CC0 underlayers")
        return
    for layer in underwear:
        var layer_mesh := layer as MeshInstance3D
        if layer_mesh == null or layer_mesh.skin == null:
            _fail("female underlayer is not a skinned mesh")
            return
        if layer_mesh.get_node_or_null(layer_mesh.skeleton) != skeleton:
            _fail("female underlayer is not bound to the live player skeleton")
            return
    if visual.scale.y < 0.8 or visual.scale.y > 1.2:
        _fail("CC0 player body was scaled outside realistic human height: " + str(visual.scale))
        return
    if int(visual.get("charactercreator_skin_mesh_count")) <= 0:
        var mesh_names: PackedStringArray = []
        for mesh in _find_meshes(visual):
            mesh_names.append(mesh.name)
        _fail("skin tone was not applied to any base-body surface; meshes=" + ", ".join(mesh_names))
        return
    visual.set("motion_amount", 1.0)
    visual.set("animation_state", "walk")
    for _frame in range(8):
        await process_frame
    var animation_player := visual.find_child("AnimationPlayer", true, false) as AnimationPlayer
    if animation_player == null or not animation_player.is_playing() or not str(animation_player.current_animation).to_lower().contains("walk"):
        _fail("live civilian locomotion did not play the imported walk animation clip")
        return
    if visual.find_child("TopLayer", true, false) != null:
        _fail("legacy primitive clothing fallback was still spawned over CC0 clothing")
        return

    # Imported animation packs use different clip names. Verify that RP states
    # resolve to real namespaced clips while retaining procedural fallbacks.
    var resolver_player := AnimationPlayer.new()
    var resolver_library := AnimationLibrary.new()
    var resolver_clips := [
        "idle", "walk", "run", "sit", "repair_vehicle", "aim",
        "fall", "downed", "wave", "salute", "dance", "clapping",
        "hands_up", "pointing", "using_phone", "laughing", "kneeling",
        "handcuffed"
    ]
    for clip_name in resolver_clips:
        resolver_library.add_animation(clip_name, Animation.new())
    resolver_player.add_animation_library("RP", resolver_library)
    var animation_state_aliases := {
        "idle":"RP/idle", "walk":"RP/walk", "run":"RP/run", "sit":"RP/sit",
        "work":"RP/repair_vehicle", "combat":"RP/aim", "fall":"RP/fall",
        "down":"RP/downed", "greet":"RP/wave", "salute":"RP/salute",
        "dance":"RP/dance", "clap":"RP/clapping", "hands_up":"RP/hands_up",
        "point":"RP/pointing", "phone":"RP/using_phone", "laugh":"RP/laughing",
        "kneel":"RP/kneeling", "cuffed":"RP/handcuffed"
    }
    for state_name in animation_state_aliases:
        var resolved := str(visual.call("_resolve_external_motion_clip", resolver_player, state_name))
        if resolved != str(animation_state_aliases[state_name]):
            _fail("RP animation state did not resolve imported clip " + state_name + ": " + resolved)
            return
    resolver_player.free()

    var premium_appearance := {
        "gender": "female",
        "skin_tone": "medium",
        "hair_style": "long",
        "hair_color": "black",
        "outfit": {
            "top": "urban_jacket_04",
            "bottom": "cargo_pants_02",
            "shoes": "sneakers_black_01"
        }
    }
    visual.call("apply_appearance", premium_appearance)
    await process_frame
    await process_frame
    var premium_wardrobe: Dictionary = visual.get("charactercreator_wardrobe")
    for slot in ["top", "bottom", "shoes"]:
        var premium_mesh := premium_wardrobe.get(slot) as MeshInstance3D
        if not _valid_skinned_slot(premium_wardrobe, slot, skeleton):
            _fail("premium material variant is not a real skinned garment: " + slot)
            return
        if not _has_surface_override(premium_mesh):
            _fail("premium material variant did not apply its distinct PBR tint: " + slot)
            return

    print("[LiveCharacterWardrobeTest] PASS: real CC0 body, dress, boots, long hair, skin tint and walk animation use the live player rig")
    quit(0)

func _valid_skinned_slot(wardrobe: Dictionary, slot: String, skeleton: Skeleton3D) -> bool:
    var mesh := wardrobe.get(slot) as MeshInstance3D
    if mesh == null or mesh.mesh == null or mesh.skin == null:
        return false
    return mesh.get_node_or_null(mesh.skeleton) == skeleton

func _has_surface_override(mesh: MeshInstance3D) -> bool:
    if mesh == null or mesh.mesh == null:
        return false
    for surface_index in range(mesh.mesh.get_surface_count()):
        if mesh.get_surface_override_material(surface_index) != null:
            return true
    return false

func _find_meshes(node: Node) -> Array[MeshInstance3D]:
    var result: Array[MeshInstance3D] = []
    if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
        result.append(node as MeshInstance3D)
    for child in node.get_children():
        result.append_array(_find_meshes(child))
    return result

func _fail(message: String) -> void:
    push_error("[LiveCharacterWardrobeTest] FAIL: " + message)
    quit(1)
