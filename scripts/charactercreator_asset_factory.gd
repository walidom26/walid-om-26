extends RefCounted
class_name CharacterCreatorAssetFactory
## Loads CC0 skinned clothing and hair meshes and binds them to the character's
## existing 53-bone skeleton. The source GLB skeleton is discarded after the
## mesh has been safely rebound; each character keeps one animated skeleton.

const CLOTHING_ROOT := "res://assets/models/clothing/charactercreator_cc0/"
const HAIR_ROOT := "res://assets/models/characters/charactercreator_cc0/"

static func apply_outfit(
        character_root: Node3D,
        target_skeleton: Skeleton3D,
        container: Node3D,
        outfit: Dictionary,
        gender: String = "male"
) -> Dictionary:
    for child in container.get_children():
        child.queue_free()

    var top_choice := str(outfit.get("top", "shirt")).to_lower()
    var bottom_choice := str(outfit.get("bottom", "denim")).to_lower()
    var shoes_choice := str(outfit.get("shoes", "sneakers")).to_lower()
    var hair_choice := str(outfit.get("hair_style", outfit.get("hair", "short"))).to_lower()

    # The CC0 base body is a complete naked body mesh. Add the correct
    # underlayer before outer garments so avatar presets never spawn without
    # basic coverage. These meshes use the same rig as the outer layers.
    var underwear_ids: Array[String] = []
    if gender.to_lower() == "female":
        underwear_ids.append("panties")
        underwear_ids.append("bra")
    else:
        underwear_ids.append("briefs")

    var top_ids: Array[String] = []
    match top_choice:
        "street_jacket", "jacket", "jacket_02":
            top_ids = ["shirt", "jacket"]
        "vest":
            # No vest GLB exists in this CC0 pack; never substitute a jacket
            # and falsely present it as a vest.
            top_ids = ["shirt"]
        "hoodie":
            top_ids = ["hoodie"]
        "dress":
            top_ids = ["dress"]
        "trenchcoat", "urban_jacket_04":
            top_ids = ["shirt", "trenchcoat"]
        "tshirt", "t-shirt":
            top_ids = ["tshirt"]
        _:
            top_ids = ["shirt"]

    var bottom_id := ""
    if top_choice != "dress":
        match bottom_choice:
            "shorts":
                bottom_id = "shorts"
            "skirt":
                bottom_id = "skirt"
            "denim", "jeans_01", "cargo_pants_02":
                bottom_id = "jeans"
            _:
                # The imported pack has jeans, shorts and a skirt, but no
                # cargo or formal trousers. Use the real jeans asset as fallback.
                bottom_id = "jeans"

    var shoe_id := "boots" if shoes_choice == "boots" else "shoes"
    var result := {"top": null, "bottom": null, "shoes": null, "hair": null, "underwear": [], "garment_roots": []}

    for underwear_id in underwear_ids:
        var underwear_root := attach_garment(character_root, target_skeleton, container, underwear_id)
        if underwear_root:
            result["garment_roots"].append(underwear_root)
            result["underwear"].append(_first_mesh(underwear_root))

    for top_id in top_ids:
        var top_root := attach_garment(character_root, target_skeleton, container, top_id)
        if top_root:
            result["garment_roots"].append(top_root)
            result["top"] = _first_mesh(top_root)
            if top_choice == "jacket_02":
                _tint_garment(top_root, Color("#47352b"), 0.42)
            elif top_choice == "urban_jacket_04":
                _tint_garment(top_root, Color("#59616a"), 0.58)
    if not bottom_id.is_empty():
        var bottom_root := attach_garment(character_root, target_skeleton, container, bottom_id)
        if bottom_root:
            result["garment_roots"].append(bottom_root)
            result["bottom"] = _first_mesh(bottom_root)
            if bottom_choice == "jeans_01":
                _tint_garment(bottom_root, Color("#273a58"), 0.72)
            elif bottom_choice == "cargo_pants_02":
                _tint_garment(bottom_root, Color("#5a5940"), 0.78)
    var shoes_root := attach_garment(character_root, target_skeleton, container, shoe_id)
    if shoes_root:
        result["garment_roots"].append(shoes_root)
        result["shoes"] = _first_mesh(shoes_root)
        if shoes_choice == "sneakers_03":
            _tint_garment(shoes_root, Color("#d7e2ec"), 0.82)
        elif shoes_choice == "sneakers_black_01":
            _tint_garment(shoes_root, Color("#24272b"), 0.72)

    var hair_id := _resolve_hair_id(hair_choice, gender)
    if hair_id != "none":
        var hair_root := attach_hair(character_root, target_skeleton, container, hair_id)
        if hair_root:
            result["garment_roots"].append(hair_root)
            result["hair"] = _first_mesh(hair_root)
    return result


static func attach_garment(
        character_root: Node3D,
        target_skeleton: Skeleton3D,
        container: Node3D,
        garment_id: String
) -> Node3D:
    return _attach_skinned_asset(
        character_root,
        target_skeleton,
        container,
        CLOTHING_ROOT + "clothing_" + garment_id + ".glb",
        "CC0_Garment_" + garment_id
    )


static func attach_hair(
        character_root: Node3D,
        target_skeleton: Skeleton3D,
        container: Node3D,
        hair_id: String
) -> Node3D:
    return _attach_skinned_asset(
        character_root,
        target_skeleton,
        container,
        HAIR_ROOT + "hair_" + hair_id + ".glb",
        "CC0_Hair_" + hair_id
    )


static func _attach_skinned_asset(
        character_root: Node3D,
        target_skeleton: Skeleton3D,
        container: Node3D,
        asset_path: String,
        node_name: String
) -> Node3D:
    if not is_instance_valid(character_root) or not is_instance_valid(target_skeleton) or not is_instance_valid(container):
        return null
    var packed := load(asset_path) as PackedScene
    if packed == null:
        push_warning("CharacterCreator asset could not be loaded: " + asset_path)
        return null

    var source := packed.instantiate()
    if source == null:
        return null
    character_root.add_child(source)
    var source_skeleton := _find_skeleton(source)
    if source_skeleton == null or not _skeletons_match(source_skeleton, target_skeleton):
        source.queue_free()
        push_warning("CharacterCreator skeleton mismatch: " + asset_path)
        return null

    var meshes := _find_meshes(source)
    if meshes.is_empty():
        source.queue_free()
        push_warning("CharacterCreator asset contains no mesh: " + asset_path)
        return null

    var asset_root := Node3D.new()
    asset_root.name = node_name
    container.add_child(asset_root)
    for mesh_instance in meshes:
        var preserved_global := mesh_instance.global_transform
        var old_parent := mesh_instance.get_parent()
        if old_parent:
            old_parent.remove_child(mesh_instance)
        asset_root.add_child(mesh_instance)
        mesh_instance.global_transform = preserved_global
        if mesh_instance.skin != null:
            mesh_instance.skeleton = mesh_instance.get_path_to(target_skeleton)
        mesh_instance.set_meta("source_license", "CC0-1.0")
        mesh_instance.set_meta("source_asset", asset_path)

    source.queue_free()
    return asset_root


static func _skeletons_match(source: Skeleton3D, target: Skeleton3D) -> bool:
    if source.get_bone_count() != target.get_bone_count():
        return false
    for i in range(target.get_bone_count()):
        if source.get_bone_name(i) != target.get_bone_name(i):
            return false
        # Matching names/order alone is not enough for skinning: different
        # inverse-bind/rest transforms would deform clothing incorrectly.
        if not source.get_bone_global_rest(i).is_equal_approx(target.get_bone_global_rest(i)):
            return false
    return true


static func _find_skeleton(node: Node) -> Skeleton3D:
    if node is Skeleton3D:
        return node as Skeleton3D
    for child in node.get_children():
        var found := _find_skeleton(child)
        if found:
            return found
    return null


static func _find_meshes(node: Node) -> Array[MeshInstance3D]:
    var result: Array[MeshInstance3D] = []
    if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
        result.append(node as MeshInstance3D)
    for child in node.get_children():
        result.append_array(_find_meshes(child))
    return result


static func _first_mesh(node: Node) -> MeshInstance3D:
    var meshes := _find_meshes(node)
    return meshes[0] if not meshes.is_empty() else null

static func _tint_garment(root: Node3D, tint: Color, roughness: float) -> void:
    for mesh_instance in _find_meshes(root):
        if mesh_instance.mesh == null:
            continue
        for surface_index in range(mesh_instance.mesh.get_surface_count()):
            var source_material := mesh_instance.get_active_material(surface_index)
            if source_material is StandardMaterial3D:
                var variant_material := (source_material as StandardMaterial3D).duplicate() as StandardMaterial3D
                variant_material.albedo_color = variant_material.albedo_color * tint
                variant_material.roughness = roughness
                mesh_instance.set_surface_override_material(surface_index, variant_material)


static func _resolve_hair_id(style: String, gender: String) -> String:
    match style:
        "bald", "none":
            return "none"
        "long":
            return "long01"
        "curly", "afro":
            return "afro01"
        "buzz":
            return "short04"
        "bob":
            return "bob02"
        "braid":
            return "braid01"
        "ponytail":
            return "ponytail01"
        "short":
            return "short02" if gender.to_lower() != "female" else "bob01"
        _:
            return "short02" if gender.to_lower() != "female" else "bob02"
