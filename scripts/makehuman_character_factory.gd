extends RefCounted
## Runtime bridge for the CC0 MakeHuman body, modular clothing and hair pack.
## Garments are accepted only when their exported 53-bone skeleton matches the base rig.
const BODY_PATH := "res://assets/models/characters/makehuman/body/base_body.glb"
const CLOTHING_ROOT := "res://assets/models/characters/makehuman/clothing/"
const HAIR_ROOT := "res://assets/models/characters/makehuman/hair/"
const CLOTHING_IDS := ["boots", "dress", "hoodie", "jacket", "jeans", "shirt", "shoes", "shorts", "skirt", "trenchcoat", "tshirt"]
const HAIR_IDS := ["afro01", "bob01", "bob02", "braid01", "long01", "ponytail01", "short02", "short04"]

static func build_character(parent: Node3D, position: Vector3 = Vector3.ZERO,
        outfit: Array[String] = ["tshirt", "jeans", "shoes"], hair_id: String = "short02") -> Node3D:
    if not is_instance_valid(parent):
        return null
    var packed := load(BODY_PATH) as PackedScene
    if packed == null:
        push_error("[MakeHuman] Base body GLB could not be loaded.")
        return null
    var character := packed.instantiate() as Node3D
    if character == null:
        return null
    character.name = "MakeHumanCharacter"
    character.position = position
    character.set_meta("character_asset_license", "CC0-1.0")
    character.set_meta("character_rig", "MakeHuman game_engine 53-bone")
    parent.add_child(character)
    for clothing_id in outfit:
        if not attach_clothing(character, clothing_id):
            character.queue_free()
            return null
    if not attach_hair(character, hair_id):
        character.queue_free()
        return null
    return character

static func attach_clothing(character: Node3D, clothing_id: String) -> Node3D:
    if clothing_id not in CLOTHING_IDS:
        push_warning("[MakeHuman] Unknown clothing id: " + clothing_id)
        return null
    return _attach_rigged_asset(character, CLOTHING_ROOT + "clothing_" + clothing_id + ".glb", "clothing_" + clothing_id)

static func attach_hair(character: Node3D, hair_id: String) -> Node3D:
    if hair_id not in HAIR_IDS:
        push_warning("[MakeHuman] Unknown hair id: " + hair_id)
        return null
    return _attach_rigged_asset(character, HAIR_ROOT + "hair_" + hair_id + ".glb", "hair_" + hair_id)

static func _attach_rigged_asset(character: Node3D, path: String, instance_name: String) -> Node3D:
    if not is_instance_valid(character):
        return null
    var target_skeleton := _find_skeleton(character)
    if target_skeleton == null:
        push_error("[MakeHuman] Base body has no Skeleton3D.")
        return null
    var packed := load(path) as PackedScene
    if packed == null:
        push_error("[MakeHuman] Could not load " + path)
        return null
    var instance := packed.instantiate() as Node3D
    if instance == null:
        return null
    character.add_child(instance)
    var source_skeleton := _find_skeleton(instance)
    if source_skeleton == null or not _same_bone_order(source_skeleton, target_skeleton):
        instance.queue_free()
        push_error("[MakeHuman] Rig mismatch; refusing to attach " + path)
        return null
    var mesh_count := 0
    for node in instance.find_children("*", "MeshInstance3D", true, false):
        var mesh := node as MeshInstance3D
        if mesh == null or mesh.mesh == null:
            continue
        mesh.skeleton = mesh.get_path_to(target_skeleton)
        mesh_count += 1
    if mesh_count == 0:
        instance.queue_free()
        push_error("[MakeHuman] No visible mesh in " + path)
        return null
    instance.name = instance_name
    instance.set_meta("asset_source", path)
    instance.set_meta("asset_license", "CC0-1.0")
    instance.set_meta("asset_origin", "MakeHuman system assets / CharacterCreator generated output")
    instance.add_to_group("makehuman_attached_assets")
    return instance

static func _find_skeleton(node: Node) -> Skeleton3D:
    if node is Skeleton3D:
        return node as Skeleton3D
    var found := node.find_children("*", "Skeleton3D", true, false)
    if found.is_empty():
        return null
    return found[0] as Skeleton3D

static func _same_bone_order(source: Skeleton3D, target: Skeleton3D) -> bool:
    if source.get_bone_count() != 53 or target.get_bone_count() != 53:
        return false
    for index in range(53):
        if source.get_bone_name(index) != target.get_bone_name(index):
            return false
    return true
