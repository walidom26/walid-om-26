extends SceneTree
## Runtime checks for the CC0 CharacterCreator body, rig, clothing and hair GLBs.

const BODY_PATH := "res://assets/models/characters/charactercreator_cc0/base_body_anim.glb"
const CLOTHING_ROOT := "res://assets/models/clothing/charactercreator_cc0/"
const HAIR_ROOT := "res://assets/models/characters/charactercreator_cc0/"
const CLOTHING_IDS := [
    "boots", "bra", "briefs", "dress", "hoodie", "jacket", "jeans",
    "panties", "shirt", "shoes", "shorts", "skirt", "trenchcoat", "tshirt"
]
const HAIR_IDS := ["afro01", "bob01", "bob02", "braid01", "long01", "ponytail01", "short02", "short04"]

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var import_manifest_path := "res://assets/models/characters/charactercreator_cc0/import_manifest.json"
    var import_manifest: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(import_manifest_path))
    if import_manifest.is_empty() or import_manifest.get("license") != "CC0-1.0":
        _fail("import manifest or CC0 license is missing")
        return
    if int(import_manifest.get("asset_count", 0)) != 28:
        _fail("expected 28 pinned character output files")
        return

    var body := _instantiate(BODY_PATH)
    if body == null:
        _fail("base body GLB did not import")
        return
    root.add_child(body)
    await process_frame
    var body_skeleton := _find_skeleton(body)
    if body_skeleton == null or body_skeleton.get_bone_count() < 50:
        _fail("base body does not contain the expected 53-bone humanoid rig")
        return
    var body_meshes := _find_meshes(body)
    if body_meshes.is_empty():
        _fail("base body has no renderable mesh")
        return
    var animation_player := _find_animation_player(body)
    if animation_player == null or animation_player.get_animation_list().size() < 7:
        _fail("base body animation library is missing expected locomotion clips")
        return

    for clothing_id in CLOTHING_IDS:
        var path: String = CLOTHING_ROOT + "clothing_" + str(clothing_id) + ".glb"
        if not _verify_skinned_part(path, body_skeleton, "clothing/" + clothing_id):
            return
    for hair_id in HAIR_IDS:
        var path: String = HAIR_ROOT + "hair_" + str(hair_id) + ".glb"
        if not _verify_skinned_part(path, body_skeleton, "hair/" + hair_id):
            return

    var clothing_catalog: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(CLOTHING_ROOT + "clothing.json"))
    var hair_catalog: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(HAIR_ROOT + "hair.json"))
    if clothing_catalog.get("items", []).size() != CLOTHING_IDS.size():
        _fail("clothing catalog does not match the imported garments")
        return
    if hair_catalog.get("styles", []).size() != HAIR_IDS.size():
        _fail("hair catalog does not match the imported hairstyles")
        return

    print("[CharacterCreatorAssetsTest] PASS: body rig, %d garments, %d hairstyles and animation clips imported" % [CLOTHING_IDS.size(), HAIR_IDS.size()])
    quit(0)

func _instantiate(path: String) -> Node3D:
    var packed := load(path) as PackedScene
    if packed == null:
        return null
    return packed.instantiate() as Node3D

func _find_skeleton(node: Node) -> Skeleton3D:
    if node is Skeleton3D:
        return node as Skeleton3D
    for child in node.get_children():
        var found := _find_skeleton(child)
        if found:
            return found
    return null

func _find_animation_player(node: Node) -> AnimationPlayer:
    if node is AnimationPlayer:
        return node as AnimationPlayer
    for child in node.get_children():
        var found := _find_animation_player(child)
        if found:
            return found
    return null

func _find_meshes(node: Node) -> Array[MeshInstance3D]:
    var result: Array[MeshInstance3D] = []
    if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
        result.append(node as MeshInstance3D)
    for child in node.get_children():
        result.append_array(_find_meshes(child))
    return result

func _verify_skinned_part(path: String, base_skeleton: Skeleton3D, label: String) -> bool:
    var instance := _instantiate(path)
    if instance == null:
        _fail("GLB did not import: " + label)
        return false
    root.add_child(instance)
    var skeleton := _find_skeleton(instance)
    var meshes := _find_meshes(instance)
    if skeleton == null or skeleton.get_bone_count() != base_skeleton.get_bone_count():
        _fail("skeleton bone count mismatch: " + label)
        return false
    for i in range(base_skeleton.get_bone_count()):
        if skeleton.get_bone_name(i) != base_skeleton.get_bone_name(i):
            _fail("skeleton bone order mismatch at %d: %s" % [i, label])
            return false
        if not skeleton.get_bone_global_rest(i).is_equal_approx(base_skeleton.get_bone_global_rest(i)):
            _fail("skeleton rest-pose mismatch at bone %d: %s" % [i, label])
            return false
    if meshes.is_empty():
        _fail("skinned GLB has no mesh: " + label)
        return false
    var found_skin := false
    for mesh_instance in meshes:
        if mesh_instance.mesh.get_surface_count() <= 0:
            continue
        if mesh_instance.skin != null:
            found_skin = true
            break
    if not found_skin:
        _fail("GLB has no skin binding: " + label)
        return false
    instance.queue_free()
    return true

func _fail(message: String) -> void:
    push_error("[CharacterCreatorAssetsTest] FAIL: " + message)
    quit(1)
