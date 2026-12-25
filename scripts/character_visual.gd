extends Node3D
## WISE CITY humanoid visual system.
## Uses one shared Skeleton3D so local players, remote players and pedestrians
## all animate consistently. A licensed GLB can still replace this fallback.

var skeleton: Skeleton3D
var bone_ids: Dictionary = {}
var motion_amount := 0.0
var animation_clock := 0.0
var grounded := true
var animation_state := "idle"
var surface_normal := Vector3.UP
var lod_level := 0
var _surface_basis := Basis.IDENTITY
var external_model_active := false
var charactercreator_model_active := false
var charactercreator_wardrobe: Dictionary = {}
var charactercreator_skin_mesh_count := 0
var _saved_appearance_data: Dictionary = {}
var external_skeleton: Skeleton3D
var external_bones: Dictionary = {}
var external_bind_pose: Dictionary = {}
var external_arm_rest_rotations: Dictionary = {}
var skin_material: StandardMaterial3D
var outfit_material: StandardMaterial3D
var pants_material: StandardMaterial3D
var dark_material: StandardMaterial3D
var hair_material: StandardMaterial3D
var hair_mesh: MeshInstance3D
var eye_left: MeshInstance3D
var eye_right: MeshInstance3D
var external_cosmetics: Node3D
var external_top: MeshInstance3D
var external_bottom: MeshInstance3D
var external_shoes_left: MeshInstance3D
var external_shoes_right: MeshInstance3D
var external_hat: MeshInstance3D
var external_glasses: Node3D
var external_body_type := "average"
var external_age_group := "adult"
var external_outfit: Dictionary = {}
var hair_style_enabled := true
var police_uniform_nodes: Array[Node3D] = []
var police_uniform_signature := ""
var police_uniform_active := false
var official_uniform_nodes: Array[Node3D] = []
var official_uniform_signature := ""
var official_uniform_active := false
const POLICE_UNIFORM_REGISTRY = preload("res://scripts/systems/police_uniform_registry.gd")
const FACTION_UNIFORM_REGISTRY = preload("res://scripts/systems/faction_uniform_registry.gd")
const CHARACTER_CREATOR_BODY_PATH := "res://assets/models/characters/charactercreator_cc0/base_body_anim.glb"
const DEFAULT_CHARACTER_MODEL_PATH := CHARACTER_CREATOR_BODY_PATH
const CHARACTER_CREATOR_FACTORY = preload("res://scripts/charactercreator_asset_factory.gd")
const SUBMITTED_CHARACTER_ROOT := "res://assets/models/submitted_materials/source_archive/222"
const GENERATED_POLICE_MODEL_PATH := SUBMITTED_CHARACTER_ROOT + "/New Folder 7/police-officer-rigged.glb"
const SUBMITTED_CIVILIAN_MALE := SUBMITTED_CHARACTER_ROOT + "/New Folder 5/businessman-rigged.glb"
const SUBMITTED_CIVILIAN_FEMALE := SUBMITTED_CHARACTER_ROOT + "/New Folder 4/woman-base-character-rigged.glb"
const SUBMITTED_ARMY_MODEL := SUBMITTED_CHARACTER_ROOT + "/New Folder 8/soldier-rigged.glb"
const SUBMITTED_DOCTOR_MODEL := SUBMITTED_CHARACTER_ROOT + "/New Folder 6/doctor-rigged.glb"
const SUBMITTED_NURSE_MODEL := SUBMITTED_CHARACTER_ROOT + "/New Folder 10/nurse-rigged.glb"
const VINISH_ROLE_ROOT := "res://assets/models/user_pack/vinish_assets/"
const EXTERNAL_MODEL_GAME_HEIGHT_SCALE := 1.65
var current_external_model_path := ""
var generated_police_model_active := false
var gender := "male"
var variant_index := 0
var _built := false

const SKIN_TONES := [Color("#f0c7a8"), Color("#c98f6d"), Color("#9b644b"), Color("#684638"), Color("#4a3026")]
const OUTFITS := [Color("#173d51"), Color("#6b3546"), Color("#2d5d4e"), Color("#4b4a61"), Color("#8a5b2a"), Color("#26313a")]
const HAIR_COLORS := [Color("#17191d"), Color("#513426"), Color("#a97942"), Color("#d5b45c"), Color("#8b392d")]

func _ready() -> void:
    var model_path := DEFAULT_CHARACTER_MODEL_PATH
    var imported_model := _instantiate_character_model(model_path)
    if imported_model:
        imported_model.name = "ImportedHumanoidModel"
        add_child(imported_model)
        external_model_active = true
        charactercreator_model_active = model_path == CHARACTER_CREATOR_BODY_PATH
        current_external_model_path = model_path
        external_skeleton = find_child("Skeleton3D", true, false) as Skeleton3D
        if external_skeleton:
            _index_external_bones()
            _apply_external_relaxed_pose()
            if charactercreator_model_active:
                _build_charactercreator_wardrobe()
            elif not model_path.begins_with(SUBMITTED_CHARACTER_ROOT):
                _build_external_cosmetics()
        _built = true
        set_variant(variant_index)
        return
    _build_materials()
    _build_skeleton()
    _build_visual_parts()
    _apply_hair_mesh()
    _built = true
    set_variant(variant_index)

func use_police_generated_model(enabled: bool) -> void:
    var target_path := GENERATED_POLICE_MODEL_PATH if enabled else DEFAULT_CHARACTER_MODEL_PATH
    _set_external_character_model(target_path, enabled)

func use_supplied_role_model(data: Dictionary) -> void:
    var gender_value := str(data.get("gender", data.get("sex", data.get("gender_id", gender)))).strip_edges().to_lower()
    var female := gender_value in ["female", "f", "woman", "أنثى", "انثى", "امرأة"]
    var faction := FACTION_UNIFORM_REGISTRY.normalize_faction(str(data.get("faction_id", data.get("faction", "civilian"))))
    var on_duty := bool(data.get("on_duty", data.get("faction_on_duty", data.get("police_on_duty", false))))
    var on_leave := bool(data.get("on_leave", data.get("faction_on_leave", data.get("police_on_leave", false))))
    var target_path := CHARACTER_CREATOR_BODY_PATH
    if on_duty and not on_leave:
        match faction:
            "police": target_path = GENERATED_POLICE_MODEL_PATH
            "army":
                var army_model := _resolve_vinish_role_model("soldiers", "infantry")
                target_path = army_model if not army_model.is_empty() else SUBMITTED_ARMY_MODEL
            "republican_guard":
                var guard_model := _resolve_vinish_role_model("soldiers", "field-officer")
                target_path = guard_model if not guard_model.is_empty() else SUBMITTED_ARMY_MODEL
            "ems": target_path = SUBMITTED_NURSE_MODEL if female else SUBMITTED_DOCTOR_MODEL
    var requested_path := str(data.get("character_model_path", "")).strip_edges()
    var submitted_path := requested_path.begins_with(SUBMITTED_CHARACTER_ROOT + "/")
    var vinish_role_path := requested_path.begins_with(VINISH_ROLE_ROOT) and (requested_path.contains("/soldiers/") or requested_path.contains("/workers_and_jobs/"))
    var official_role_locked := on_duty and not on_leave and faction in ["police", "army", "republican_guard", "ems"]
    # Server-provided custom models may decorate civilian profiles, but cannot
    # replace the mandatory faction model while the member is on duty.
    if (submitted_path or vinish_role_path) and requested_path.ends_with(".glb") and FileAccess.file_exists(requested_path):
        if not official_role_locked or requested_path == target_path:
            target_path = requested_path
    _set_external_character_model(target_path, faction == "police" and on_duty and not on_leave)
    if target_path == CHARACTER_CREATOR_BODY_PATH and not _saved_appearance_data.is_empty():
        _apply_external_appearance(_saved_appearance_data)


func _is_complete_supplied_role_model(model_path: String) -> bool:
    return model_path.begins_with(SUBMITTED_CHARACTER_ROOT + "/") or model_path.begins_with(VINISH_ROLE_ROOT)


func _resolve_vinish_role_model(pack_id: String, preferred_name: String) -> String:
    var manifest_path := VINISH_ROLE_ROOT + pack_id + "/manifest.json"
    if not FileAccess.file_exists(manifest_path):
        return ""
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(manifest_path))
    if not parsed is Dictionary:
        return ""
    var assets: Array = parsed.get("assets", [])
    var preferred := preferred_name.to_lower()
    for asset in assets:
        var path := "res://" + str(asset.get("file", ""))
        var model_id := path.get_file().get_basename().to_lower()
        if preferred in model_id and FileAccess.file_exists(path):
            return path
    for asset in assets:
        var path := "res://" + str(asset.get("file", ""))
        if FileAccess.file_exists(path):
            return path
    return ""

func _set_external_character_model(target_path: String, is_generated_police: bool) -> void:
    if current_external_model_path == target_path and _built:
        return
    _clear_police_uniform()
    _clear_official_uniform()
    for child in get_children():
        child.free()
    skeleton = null
    external_skeleton = null
    external_cosmetics = null
    external_top = null
    external_bottom = null
    external_shoes_left = null
    external_shoes_right = null
    external_hat = null
    external_glasses = null
    external_bones.clear()
    external_bind_pose.clear()
    external_arm_rest_rotations.clear()
    police_uniform_signature = ""
    police_uniform_active = false
    official_uniform_signature = ""
    official_uniform_active = false
    external_model_active = false
    charactercreator_model_active = false
    charactercreator_wardrobe.clear()
    generated_police_model_active = false
    current_external_model_path = ""
    _built = false
    var imported_model := _instantiate_character_model(target_path)
    if imported_model:
        imported_model.name = "SubmittedPoliceCharacter" if is_generated_police else "SubmittedRoleCharacter"
        add_child(imported_model)
        external_model_active = true
        charactercreator_model_active = target_path == CHARACTER_CREATOR_BODY_PATH
        external_skeleton = find_child("Skeleton3D", true, false) as Skeleton3D
        current_external_model_path = target_path
        generated_police_model_active = is_generated_police
        if external_skeleton:
            _index_external_bones()
            _apply_external_relaxed_pose()
            if charactercreator_model_active:
                _build_charactercreator_wardrobe()
            elif not _is_complete_supplied_role_model(target_path):
                _build_external_cosmetics()
        _built = true
        set_variant(variant_index)
        return
    push_warning("Could not load character model: " + target_path + "; using procedural fallback.")
    _build_materials()
    _build_skeleton()
    _build_visual_parts()
    _apply_hair_mesh()
    _built = true
    set_variant(variant_index)

func _instantiate_character_model(target_path: String) -> Node3D:
    if target_path.to_lower().ends_with(".glb") or target_path.to_lower().ends_with(".gltf"):
        var import_config := ConfigFile.new()
        if import_config.load(target_path + ".import") == OK:
            var imported_path := str(import_config.get_value("remap", "path", ""))
            if not imported_path.is_empty() and ResourceLoader.exists(imported_path):
                var packed_model := load(target_path) as PackedScene
                if packed_model:
                    return packed_model.instantiate() as Node3D
        var document := GLTFDocument.new()
        var state := GLTFState.new()
        if document.append_from_file(target_path, state) == OK:
            return document.generate_scene(state) as Node3D
    elif ResourceLoader.exists(target_path):
        var packed_model := load(target_path) as PackedScene
        if packed_model:
            return packed_model.instantiate() as Node3D
    return null

func set_variant(index: int) -> void:
    variant_index = absi(index)
    gender = "female" if variant_index % 2 == 1 else "male"
    if not _built:
        return
    if external_model_active:
        _apply_external_variant()
        _apply_body_shape()
        return
    skin_material.albedo_color = SKIN_TONES[variant_index % SKIN_TONES.size()]
    outfit_material.albedo_color = OUTFITS[(variant_index * 3) % OUTFITS.size()]
    pants_material.albedo_color = OUTFITS[(variant_index + 2) % OUTFITS.size()].darkened(0.25)
    hair_material.albedo_color = HAIR_COLORS[(variant_index * 2) % HAIR_COLORS.size()]
    _apply_body_shape()

func apply_appearance(data: Dictionary) -> void:
    if not _built:
        return
    _saved_appearance_data = data.duplicate(true)
    use_supplied_role_model(data)
    if external_model_active:
        _apply_external_appearance(data)
        return
    gender = str(data.get("gender", gender))
    var skin_colors := {"light":SKIN_TONES[0], "medium":SKIN_TONES[2], "dark":SKIN_TONES[3]}
    skin_material.albedo_color = skin_colors.get(str(data.get("skin_tone", "medium")), SKIN_TONES[2])
    var outfit: Dictionary = data.get("outfit", {})
    var outfit_colors := {"street_jacket":OUTFITS[0], "shirt":OUTFITS[2], "hoodie":OUTFITS[3], "dress":OUTFITS[1]}
    outfit_material.albedo_color = outfit_colors.get(str(outfit.get("top", "street_jacket")), OUTFITS[0])
    pants_material.albedo_color = OUTFITS[5]
    var hair_index := ["black", "brown", "blonde", "red"].find(str(data.get("hair_color", "black")))
    hair_material.albedo_color = HAIR_COLORS[hair_index] if hair_index >= 0 else HAIR_COLORS[0]
    var hair_style := str(data.get("hair_style", "short"))
    hair_style_enabled = hair_style != "bald"
    hair_mesh.visible = hair_style_enabled
    hair_mesh.scale = Vector3(1.0, 0.55, 1.0) if hair_style == "short" else (Vector3(1.08, 0.9, 1.0) if hair_style == "long" else Vector3(1.0, 0.72, 1.0))
    _apply_body_shape()

func _apply_external_appearance(data: Dictionary) -> void:
    gender = str(data.get("gender", gender))
    external_body_type = str(data.get("body_type", data.get("outfit", {}).get("body_type", external_body_type)))
    external_age_group = str(data.get("age_group", data.get("outfit", {}).get("age_group", external_age_group)))
    external_outfit = data.get("outfit", {}).duplicate(true)
    external_outfit["hair_style"] = str(data.get("hair_style", "short"))
    _apply_external_outfit()
    _apply_charactercreator_skin_tone(str(data.get("skin_tone", "medium")))
    _apply_body_shape()

func _apply_charactercreator_skin_tone(skin_tone: String) -> void:
    if not charactercreator_model_active:
        return
    charactercreator_skin_mesh_count = 0
    var skin_colors := {"light":Color("#f0c7a8"), "medium":Color("#9b644b"), "dark":Color("#684638")}
    var tint: Color = skin_colors.get(skin_tone, skin_colors["medium"])
    for mesh_instance in _find_character_meshes(self):
        if is_instance_valid(external_cosmetics) and external_cosmetics.is_ancestor_of(mesh_instance):
            continue
        var mesh_name := str(mesh_instance.name).to_lower()
        if not (mesh_name.contains("body") or mesh_name.contains("skin")):
            continue
        if mesh_instance.mesh == null:
            continue
        for surface in range(mesh_instance.mesh.get_surface_count()):
            var source_material := mesh_instance.get_active_material(surface)
            if source_material is StandardMaterial3D:
                var material := (source_material as StandardMaterial3D).duplicate() as StandardMaterial3D
                material.albedo_color = tint
                mesh_instance.set_surface_override_material(surface, material)
                charactercreator_skin_mesh_count += 1

func _find_character_meshes(node: Node) -> Array[MeshInstance3D]:
    var result: Array[MeshInstance3D] = []
    if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
        result.append(node as MeshInstance3D)
    for child in node.get_children():
        result.append_array(_find_character_meshes(child))
    return result

func _apply_body_shape() -> void:
    if external_model_active:
        var body_scale := Vector3(1.0, 1.0, 1.0)
        match external_body_type:
            "slim": body_scale = Vector3(0.92, 1.02, 0.92)
            "athletic": body_scale = Vector3(1.06, 1.03, 1.04)
            "curvy": body_scale = Vector3(1.08, 1.0, 1.06)
            "stocky": body_scale = Vector3(1.12, 0.96, 1.12)
        if gender == "female":
            body_scale.x *= 0.97
        match external_age_group:
            "young": body_scale.y *= 0.97
            "mature": body_scale.y *= 1.01
            "senior": body_scale.y *= 0.98
        # CharacterCreator body is already authored at human height; older
        # submitted role models use the smaller 1 m scale and need the legacy multiplier.
        var model_height_scale := 1.0 if charactercreator_model_active else EXTERNAL_MODEL_GAME_HEIGHT_SCALE
        scale = body_scale * model_height_scale
        return
    scale = Vector3(0.94, 1.0, 0.94) if gender == "female" else Vector3(1.0, 1.0, 1.0)
    var torso := get_node_or_null("WISE_Humanoid_Skeleton/ChestAttachment/ChestClothing") as MeshInstance3D
    if torso:
        torso.scale = Vector3(1.04, 0.94, 0.94) if gender == "female" else Vector3(1.0, 1.0, 1.0)
    var head := get_node_or_null("WISE_Humanoid_Skeleton/HeadAttachment/Head") as MeshInstance3D
    if head:
        head.scale = Vector3(0.94, 1.0, 0.94) if gender == "female" else Vector3(1.0, 1.0, 1.0)

func _apply_hair_mesh() -> void:
    var attachment := skeleton.get_node_or_null("HeadAttachment") as BoneAttachment3D
    if not attachment:
        return
    hair_mesh = MeshInstance3D.new()
    hair_mesh.name = "HairStyle"
    var mesh := SphereMesh.new()
    mesh.radius = 0.225
    mesh.height = 0.18
    hair_mesh.mesh = mesh
    hair_mesh.position = Vector3(0, 0.14, 0)
    hair_material = StandardMaterial3D.new()
    hair_material.roughness = 0.76
    hair_mesh.material_override = hair_material
    attachment.add_child(hair_mesh)
    eye_left = _make_eye(attachment, "EyeLeft", Vector3(-0.075, 0.02, -0.19))
    eye_right = _make_eye(attachment, "EyeRight", Vector3(0.075, 0.02, -0.19))
    var nose := MeshInstance3D.new()
    nose.name = "Nose"
    var nose_mesh := SphereMesh.new()
    nose_mesh.radius = 0.035
    nose_mesh.height = 0.07
    nose.mesh = nose_mesh
    nose.position = Vector3(0, -0.015, -0.205)
    nose.material_override = skin_material
    attachment.add_child(nose)

func _external_material(color: Color, roughness := 0.78, metallic := 0.0) -> StandardMaterial3D:
    var material := StandardMaterial3D.new()
    material.albedo_color = color
    material.roughness = roughness
    material.metallic = metallic
    return material

func _external_bone_attachment(bone_name: String, node_name: String) -> BoneAttachment3D:
    if not external_skeleton or external_skeleton.find_bone(bone_name) < 0:
        return null
    var attachment := BoneAttachment3D.new()
    attachment.name = node_name + "Attachment"
    attachment.bone_name = bone_name
    external_skeleton.add_child(attachment)
    return attachment

func _cosmetic_capsule(parent: Node, node_name: String, radius: float, height: float, position: Vector3, color: Color) -> MeshInstance3D:
    var item := MeshInstance3D.new()
    item.name = node_name
    var mesh := CapsuleMesh.new()
    mesh.radius = radius
    mesh.height = height
    item.mesh = mesh
    item.position = position
    item.material_override = _external_material(color)
    parent.add_child(item)
    return item

func _build_external_cosmetics() -> void:
    external_cosmetics = Node3D.new()
    external_cosmetics.name = "ChangeableClothingAndAccessories"
    add_child(external_cosmetics)
    var torso := _external_bone_attachment("Spine02", "OutfitTorso")
    if torso:
        external_top = _cosmetic_capsule(torso, "TopLayer", 0.22, 0.58, Vector3(0, -0.02, 0), OUTFITS[0])
    var waist := _external_bone_attachment("Waist", "OutfitWaist")
    if waist:
        external_bottom = _cosmetic_capsule(waist, "BottomLayer", 0.20, 0.40, Vector3(0, -0.12, 0), Color("#202633"))
    var left_foot := _external_bone_attachment("L_Foot", "OutfitLeftFoot")
    var right_foot := _external_bone_attachment("R_Foot", "OutfitRightFoot")
    if left_foot:
        external_shoes_left = _cosmetic_box(left_foot, "ShoeL", Vector3(0.12, 0.08, 0.24), Vector3(0, 0, -0.045), Color("#141a22"))
    if right_foot:
        external_shoes_right = _cosmetic_box(right_foot, "ShoeR", Vector3(0.12, 0.08, 0.24), Vector3(0, 0, -0.045), Color("#141a22"))
    var head := _external_bone_attachment("Head", "OutfitHead")
    if head:
        external_hat = _cosmetic_box(head, "Hat", Vector3(0.30, 0.08, 0.30), Vector3(0, 0.12, 0), Color("#1a222b"))
        external_glasses = Node3D.new()
        external_glasses.name = "Glasses"
        var glasses_left := _cosmetic_box(external_glasses, "LensL", Vector3(0.075, 0.04, 0.018), Vector3(-0.06, 0.01, -0.14), Color("#10161d"))
        var glasses_right := _cosmetic_box(external_glasses, "LensR", Vector3(0.075, 0.04, 0.018), Vector3(0.06, 0.01, -0.14), Color("#10161d"))
        external_glasses.position = Vector3.ZERO
        head.add_child(external_glasses)

func _cosmetic_box(parent: Node, node_name: String, size: Vector3, position: Vector3, color: Color) -> MeshInstance3D:
    var item := MeshInstance3D.new()
    item.name = node_name
    var mesh := BoxMesh.new()
    mesh.size = size
    item.mesh = mesh
    item.position = position
    item.material_override = _external_material(color)
    parent.add_child(item)
    return item

func _set_cosmetic_color(item: MeshInstance3D, color: Color) -> void:
    if item and item.material_override is StandardMaterial3D:
        (item.material_override as StandardMaterial3D).albedo_color = color

func _apply_charactercreator_hair_color() -> void:
    var hair := charactercreator_wardrobe.get("hair") as MeshInstance3D
    if not is_instance_valid(hair) or hair.mesh == null:
        return
    var colors := {"black":Color("#17191d"), "brown":Color("#513426"), "blonde":Color("#d5b45c"), "red":Color("#8b392d"), "gray":Color("#8b8d91")}
    var tint: Color = colors.get(str(_saved_appearance_data.get("hair_color", "black")), colors["black"])
    for surface in range(hair.mesh.get_surface_count()):
        var source_material := hair.get_active_material(surface)
        if source_material is StandardMaterial3D:
            var material := (source_material as StandardMaterial3D).duplicate() as StandardMaterial3D
            material.albedo_color = tint
            hair.set_surface_override_material(surface, material)

func _apply_external_variant() -> void:
    external_body_type = ["slim", "average", "athletic", "curvy", "stocky"][variant_index % 5]
    external_age_group = ["young", "adult", "mature", "senior"][variant_index % 4]
    external_outfit = {"top":["street_jacket", "shirt", "hoodie", "dress"][variant_index % 4], "bottom":["denim", "shorts", "skirt"][variant_index % 3], "shoes":["sneakers", "leather", "boots"][variant_index % 3], "hat":"none", "accessory":"none", "hair_style":"short"}
    _apply_external_outfit()

func _build_charactercreator_wardrobe() -> void:
    if not external_model_active or not external_skeleton:
        return
    external_cosmetics = Node3D.new()
    external_cosmetics.name = "CC0_CharacterWardrobe"
    add_child(external_cosmetics)
    charactercreator_wardrobe = CHARACTER_CREATOR_FACTORY.apply_outfit(
        self, external_skeleton, external_cosmetics, external_outfit, gender
    )

func _apply_external_outfit() -> void:
    if not external_model_active:
        return
    if charactercreator_model_active:
        if external_cosmetics == null:
            _build_charactercreator_wardrobe()
        else:
            charactercreator_wardrobe = CHARACTER_CREATOR_FACTORY.apply_outfit(
                self, external_skeleton, external_cosmetics, external_outfit, gender
            )
        _apply_charactercreator_hair_color()
        return
    var top_colors := {"street_jacket":Color("#173d51"), "shirt":Color("#e5e1d5"), "hoodie":Color("#4b4a61"), "vest":Color("#2d5d4e")}
    var bottom_colors := {"denim":Color("#26364c"), "cargo":Color("#5c513d"), "formal":Color("#171b25")}
    var shoe_colors := {"sneakers":Color("#e8e8e4"), "leather":Color("#3b2117"), "boots":Color("#15181b")}
    _set_cosmetic_color(external_top, top_colors.get(str(external_outfit.get("top", "street_jacket")), Color("#173d51")))
    _set_cosmetic_color(external_bottom, bottom_colors.get(str(external_outfit.get("bottom", "denim")), Color("#26364c")))
    var shoe_color: Color = shoe_colors.get(str(external_outfit.get("shoes", "sneakers")), Color("#e8e8e4"))
    _set_cosmetic_color(external_shoes_left, shoe_color)
    _set_cosmetic_color(external_shoes_right, shoe_color)
    if external_hat:
        external_hat.visible = str(external_outfit.get("hat", "none")) != "none"
        _set_cosmetic_color(external_hat, Color("#26313a"))
    if external_glasses:
        external_glasses.visible = str(external_outfit.get("accessory", "none")) == "glasses"

func apply_police_uniform(rank: int, requested_unit: String = "", on_duty: bool = true, leadership_role: String = "", irc_badge: String = "") -> void:
    if not _built or not external_model_active or not external_skeleton:
        return
    var uniform: Dictionary = POLICE_UNIFORM_REGISTRY.get_uniform(rank, requested_unit, on_duty, leadership_role, irc_badge)
    # Include every visual assignment in the cache key. A reassignment must rebuild patches.
    var signature := "%s:%d:%s:%s:%s:%s:%s" % [uniform.team, uniform.rank, uniform.unit_id, uniform.irc_badge, str(uniform.leadership_stars), leadership_role.strip_edges().to_lower(), str(on_duty)]
    if signature != police_uniform_signature:
        _clear_police_uniform()
        police_uniform_signature = signature
        police_uniform_active = on_duty
        if on_duty:
            _build_police_uniform(uniform)
    else:
        police_uniform_active = on_duty
    for item in police_uniform_nodes:
        if is_instance_valid(item):
            item.visible = on_duty
    if external_top:
        external_top.visible = not on_duty
    if external_bottom:
        external_bottom.visible = not on_duty
    if external_shoes_left:
        external_shoes_left.visible = not on_duty
    if external_shoes_right:
        external_shoes_right.visible = not on_duty
    if external_hat and uniform.team in ["swat", "ufs"]:
        external_hat.visible = false

func apply_official_uniform(data: Dictionary) -> void:
    if not _built or not external_model_active or not external_skeleton:
        return
    var uniform: Dictionary = FACTION_UNIFORM_REGISTRY.resolve(data)
    var faction := str(uniform.get("faction_id", "civilian"))
    if faction == "police":
        clear_official_uniform()
        apply_police_uniform(int(uniform.get("rank", 0)), str(uniform.get("unit_id", "")), bool(uniform.get("on_duty", false)), str(data.get("leadership_role", "")), str(data.get("irc_badge", "")))
        return
    _clear_police_uniform()
    police_uniform_signature = ""
    if uniform.official:
        var signature := str(uniform.get("id", ""))
        if signature != official_uniform_signature:
            clear_official_uniform()
            official_uniform_signature = signature
            official_uniform_active = true
            # Complete Vinish/submitted role GLBs already include their uniform.
            # Avoid layering primitive capsule clothing over the supplied mesh.
            if not _is_complete_supplied_role_model(current_external_model_path):
                _build_faction_uniform(uniform)
    else:
        clear_official_uniform()
    for item in official_uniform_nodes:
        if is_instance_valid(item): item.visible = official_uniform_active
    _set_civilian_cosmetics_visible(not official_uniform_active)

func clear_official_uniform() -> void:
    _clear_official_uniform()
    official_uniform_signature = ""
    official_uniform_active = false
    _set_civilian_cosmetics_visible(true)

func _clear_official_uniform() -> void:
    for item in official_uniform_nodes:
        if is_instance_valid(item): item.free()
    official_uniform_nodes.clear()

func _set_civilian_cosmetics_visible(enabled: bool) -> void:
    if external_top: external_top.visible = enabled
    if external_bottom: external_bottom.visible = enabled
    if external_shoes_left: external_shoes_left.visible = enabled
    if external_shoes_right: external_shoes_right.visible = enabled
    if external_hat: external_hat.visible = enabled and str(external_outfit.get("hat", "none")) != "none"
    if external_glasses: external_glasses.visible = enabled and str(external_outfit.get("accessory", "none")) == "glasses"

func _official_attachment(bone_name: String, node_name: String) -> BoneAttachment3D:
    var resolved_bone := _resolve_external_bone_name(bone_name)
    if resolved_bone.is_empty(): return null
    var attachment := BoneAttachment3D.new()
    attachment.name = node_name
    attachment.bone_name = resolved_bone
    external_skeleton.add_child(attachment)
    official_uniform_nodes.append(attachment)
    return attachment

func _build_faction_uniform(uniform: Dictionary) -> void:
    var base: Color = uniform.get("base", Color("#26313a"))
    var gear: Color = uniform.get("gear", Color("#172027"))
    var accent: Color = uniform.get("accent", Color("#d5b25d"))
    var chest := _official_attachment("Spine02", "OfficialUniformChest")
    var waist := _official_attachment("Waist", "OfficialUniformWaist")
    var head := _official_attachment("Head", "OfficialUniformHead")
    if chest:
        _uniform_box(chest, "FactionOuterShirt", Vector3(0.245, 0.31, 0.035), Vector3(0, -0.01, -0.045), base, 0.02, 0.88)
        _uniform_box(chest, "FactionCollar", Vector3(0.13, 0.025, 0.055), Vector3(0, 0.135, -0.065), accent, 0.05, 0.62)
        _uniform_box(chest, "FactionNamePlate", Vector3(0.12, 0.022, 0.012), Vector3(0.06, 0.08, -0.073), Color("#e3e0d2"), 0.0, 0.7)
        _uniform_box(chest, "FactionEmblem", Vector3(0.055, 0.065, 0.012), Vector3(-0.085, 0.08, -0.073), accent, 0.45, 0.42)
        if bool(uniform.get("vest", false)) or str(uniform.get("mission_profile", "")).contains("operations") or str(uniform.get("mission_profile", "")).contains("field"):
            _uniform_box(chest, "MissionVest", Vector3(0.265, 0.27, 0.045), Vector3(0, -0.02, -0.075), gear, 0.04, 0.92)
            for pouch_index in range(3):
                _uniform_box(chest, "MissionPouch_%d" % pouch_index, Vector3(0.045, 0.06, 0.025), Vector3(-0.09 + pouch_index * 0.09, -0.11, -0.105), gear.darkened(0.12), 0.0, 0.9)
    if waist:
        _uniform_box(waist, "FactionDutyBelt", Vector3(0.285, 0.045, 0.05), Vector3(0, -0.045, -0.075), gear, 0.12, 0.72)
        _uniform_box(waist, "FactionBuckle", Vector3(0.045, 0.03, 0.014), Vector3(0, -0.045, -0.11), accent, 0.6, 0.38)
    if head:
        var head_type := str(uniform.get("head", "none"))
        if head_type != "none":
            var cover := _uniform_box(head, "FactionHeadCover", Vector3(0.27, 0.065, 0.25), Vector3(0, 0.105, 0), gear, 0.02, 0.86)
            if head_type == "beret": cover.rotation.z = -0.18
            if head_type == "helmet":
                cover.scale = Vector3(1.12, 1.45, 1.12)
    # Rank is visible on both shoulders: chevrons for junior ranks, bars for
    # senior NCOs and metallic stars for commissioned command ranks.
    var rank_style := str(uniform.get("rank_mark_style", "chevron"))
    var rank_count := clampi(int(uniform.get("rank_mark_count", 0)), 0, 5)
    var rank_color: Color = uniform.get("rank_color", accent)
    for bone_name in ["L_Upperarm", "R_Upperarm"]:
        var shoulder := _official_attachment(bone_name, "OfficialRankBoard_" + bone_name)
        if shoulder:
            _uniform_box(shoulder, "RankBoardBacking", Vector3(0.105, 0.025, 0.145), Vector3(0, 0.075, -0.025), gear.lightened(0.10), 0.18, 0.48)
            _build_official_rank_marks(shoulder, rank_style, rank_count, rank_color)
    if chest:
        var rank_label := Label3D.new()
        rank_label.name = "FactionRankTitle"
        rank_label.text = str(uniform.get("rank_title", ""))
        rank_label.font_size = 18
        rank_label.pixel_size = 0.0015
        rank_label.position = Vector3(0, -0.205, -0.083)
        rank_label.modulate = accent
        chest.add_child(rank_label)
        official_uniform_nodes.append(rank_label)
    for bone_name in ["L_Hand", "R_Hand"]:
        var hand := _official_attachment(bone_name, "OfficialUniformGlove_" + bone_name)
        if hand: _uniform_box(hand, "ServiceGlove", Vector3(0.07, 0.075, 0.05), Vector3(0, -0.018, -0.014), gear, 0.0, 0.96)

func _build_official_rank_marks(parent: Node3D, style: String, count: int, color: Color) -> void:
    for index in range(count):
        match style:
            "star":
                var star := MeshInstance3D.new()
                star.name = "RankStar_%d" % index
                star.mesh = _uniform_star_mesh(0.018)
                star.position = Vector3(0, 0.092 - float(index) * 0.032, -0.055)
                star.material_override = _external_material(color, 0.26, 0.78)
                parent.add_child(star)
            "bar":
                var bar := _uniform_box(parent, "RankBar_%d" % index, Vector3(0.012, 0.036, 0.009), Vector3(0, 0.092 - float(index) * 0.032, -0.055), color, 0.72, 0.30)
                bar.rotation.z = PI * 0.5
            _:
                var left := _uniform_box(parent, "RankChevronL_%d" % index, Vector3(0.052, 0.010, 0.009), Vector3(-0.017, 0.092 - float(index) * 0.027, -0.055), color, 0.62, 0.36)
                var right := _uniform_box(parent, "RankChevronR_%d" % index, Vector3(0.052, 0.010, 0.009), Vector3(0.017, 0.092 - float(index) * 0.027, -0.055), color, 0.62, 0.36)
                left.rotation.z = -0.55
                right.rotation.z = 0.55

func clear_police_uniform() -> void:
    _clear_police_uniform()
    police_uniform_signature = ""
    police_uniform_active = false
    if external_top: external_top.visible = true
    if external_bottom: external_bottom.visible = true
    if external_shoes_left: external_shoes_left.visible = true
    if external_shoes_right: external_shoes_right.visible = true
    if external_hat: external_hat.visible = str(external_outfit.get("hat", "none")) != "none"

func _clear_police_uniform() -> void:
    for item in police_uniform_nodes:
        if is_instance_valid(item):
            item.free()
    police_uniform_nodes.clear()

func _uniform_attachment(bone_name: String, node_name: String) -> BoneAttachment3D:
    var resolved_bone := _resolve_external_bone_name(bone_name)
    if resolved_bone.is_empty():
        return null
    var attachment := BoneAttachment3D.new()
    attachment.name = node_name
    attachment.bone_name = resolved_bone
    external_skeleton.add_child(attachment)
    police_uniform_nodes.append(attachment)
    return attachment

func _uniform_box(parent: Node, node_name: String, size: Vector3, pos: Vector3, color: Color, metallic: float = 0.0, roughness: float = 0.72) -> MeshInstance3D:
    var item := MeshInstance3D.new()
    item.name = node_name
    var mesh := BoxMesh.new()
    mesh.size = size
    item.mesh = mesh
    item.position = pos
    var material := _external_material(color, roughness, metallic)
    item.material_override = material
    parent.add_child(item)
    return item

func _uniform_patch(parent: Node, node_name: String, pos: Vector3, size: Vector2, texture_path: String, base_color: Color) -> void:
    var patch := Node3D.new()
    patch.name = node_name
    patch.position = pos
    parent.add_child(patch)
    var backing := _uniform_box(patch, "StitchedBacking", Vector3(size.x, size.y, 0.018), Vector3(0, 0, 0), base_color, 0.0, 0.95)
    backing.rotation.y = PI
    var face := MeshInstance3D.new()
    face.name = "WovenInsignia"
    var quad := QuadMesh.new()
    quad.size = size * 0.88
    face.mesh = quad
    face.position.z = -0.012
    face.rotation.y = PI
    var material := StandardMaterial3D.new()
    material.albedo_color = Color.WHITE
    var texture_import := ConfigFile.new()
    if texture_import.load(texture_path + ".import") == OK:
        var imported_texture_path := str(texture_import.get_value("remap", "path", ""))
        if not imported_texture_path.is_empty() and ResourceLoader.exists(imported_texture_path):
            material.albedo_texture = load(texture_path) as Texture2D
    material.roughness = 0.92
    material.cull_mode = BaseMaterial3D.CULL_DISABLED
    face.material_override = material
    patch.add_child(face)
    # Short, raised stitch bars at the four corners give the cloth patch a small relief edge.
    for stitch_index in range(4):
        var stitch := _uniform_box(patch, "EdgeStitch_%d" % stitch_index, Vector3(size.x * 0.12, 0.009, 0.008), Vector3((-1.0 if stitch_index % 2 == 0 else 1.0) * size.x * 0.34, (1.0 if stitch_index < 2 else -1.0) * size.y * 0.40, -0.014), Color("#d8cfaa"), 0.0, 0.88)
        stitch.rotation.z = -0.3 if stitch_index % 2 == 0 else 0.3

func _uniform_star_mesh(radius: float) -> ArrayMesh:
    var points := PackedVector3Array()
    for i in range(10):
        var angle := -PI * 0.5 + float(i) * PI / 5.0
        var r := radius if i % 2 == 0 else radius * 0.43
        points.append(Vector3(cos(angle) * r, sin(angle) * r, 0.0))
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)
    for i in range(1, points.size() - 1):
        st.add_vertex(Vector3.ZERO)
        st.add_vertex(points[i])
        st.add_vertex(points[i + 1])
    st.generate_normals()
    return st.commit()

func _build_police_uniform(uniform: Dictionary) -> void:
    if generated_police_model_active:
        _build_generated_police_insignia(uniform)
        return
    var team := str(uniform.team)
    var accent: Color = uniform.accent
    var gear: Color = uniform.gear
    var chest := _uniform_attachment("Spine02", "PoliceUniformChestAttachment")
    var waist := _uniform_attachment("Waist", "PoliceUniformWaistAttachment")
    var head := _uniform_attachment("Head", "PoliceUniformHeadAttachment")
    var left_arm := _uniform_attachment("L_Upperarm", "PoliceUniformLeftSleeveAttachment")
    var right_arm := _uniform_attachment("R_Upperarm", "PoliceUniformRightSleeveAttachment")
    if chest:
        # A fitted outer carrier for tactical teams; patrol/FTO/command retain the skinned base garment.
        if bool(uniform.carrier):
            _uniform_box(chest, "FittedPlateCarrier", Vector3(0.24, 0.31, 0.04), Vector3(0, -0.005, -0.04), gear, 0.08, 0.88)
            _uniform_box(chest, "CarrierFrontPanel", Vector3(0.18, 0.22, 0.012), Vector3(0, -0.005, -0.064), gear.lightened(0.09), 0.03, 0.92)
            for pouch_index in range(4):
                var x := -0.065 + float(pouch_index) * 0.043
                _uniform_box(chest, "CarrierUtilityPouch_%d" % pouch_index, Vector3(0.032, 0.052, 0.022), Vector3(x, -0.085, -0.078), gear.darkened(0.12), 0.02, 0.86)
        else:
            _uniform_box(chest, "UniformButtonPlacket", Vector3(0.022, 0.27, 0.008), Vector3(0, -0.01, -0.052), uniform.shirt.lightened(0.10), 0.0, 0.86)
            if team == "command":
                _uniform_box(chest, "CommandShoulderEpauletteL", Vector3(0.10, 0.025, 0.025), Vector3(-0.13, 0.11, -0.048), accent, 0.35, 0.48)
                _uniform_box(chest, "CommandShoulderEpauletteR", Vector3(0.10, 0.025, 0.025), Vector3(0.13, 0.11, -0.048), accent, 0.35, 0.48)
            if team == "fto":
                _uniform_box(chest, "FTO_TrainingStripe", Vector3(0.30, 0.012, 0.008), Vector3(0, -0.17, -0.056), accent, 0.08, 0.62)
        _uniform_patch(chest, "PoliceChestUnitPatch", Vector3(-0.10, 0.08, -0.094), Vector2(0.09, 0.11), "res://assets/police/patches/" + str(uniform.patch), gear)
        _uniform_patch(chest, "PoliceRankInsignia", Vector3(0.10, 0.08, -0.094), Vector2(0.085, 0.10), "res://assets/police/patches/ranks/" + str(uniform.rank_patch), gear)
        if bool(uniform.carrier):
            _uniform_box(chest, "CarrierNamePlate", Vector3(0.19, 0.025, 0.012), Vector3(0, 0.13, -0.098), Color("#202a35"), 0.18, 0.55)
        if team == "patrol" or team == "recruit" or team == "command":
            _uniform_box(chest, "PoliceMetalBadge", Vector3(0.045, 0.06, 0.012), Vector3(0.08, 0.01, -0.062), accent, 0.78, 0.34)
        if team == "command":
            var stars := int(uniform.leadership_stars)
            if stars > 0:
                var leadership_file := "leader_three_stars.svg" if stars == 3 else ("deputy_first_two_stars.svg" if stars == 2 else "deputy_second_one_star.svg")
                _uniform_patch(chest, "LeadershipRoleInsignia", Vector3(0.08, -0.17, -0.072), Vector2(0.08, 0.07), "res://assets/police/patches/leadership/" + leadership_file, gear)
            for star_index in range(stars):
                var star := MeshInstance3D.new()
                star.name = "LeadershipGoldStar_%d" % star_index
                star.mesh = _uniform_star_mesh(0.022)
                star.position = Vector3(-0.032 + float(star_index) * 0.032, 0.13, -0.104)
                var gold := _external_material(Color("#f2c85b"), 0.28, 0.75)
                star.material_override = gold
                chest.add_child(star)
        if str(uniform.irc_badge) != "":
            var irc_file := "irc_lime.svg" if str(uniform.irc_badge) == "lime" else "irc_gold.svg"
            _uniform_patch(chest, "IRC_Badge", Vector3(-0.08, -0.17, -0.072), Vector2(0.08, 0.07), "res://assets/police/patches/" + irc_file, gear)
    if left_arm:
        _uniform_patch(left_arm, "PoliceSleeveUnitPatch", Vector3(0, 0.0, -0.052), Vector2(0.07, 0.09), "res://assets/police/patches/" + str(uniform.patch), gear)
    if right_arm:
        _uniform_patch(right_arm, "PoliceSleeveRankPatch", Vector3(0, 0.0, -0.052), Vector2(0.07, 0.09), "res://assets/police/patches/ranks/" + str(uniform.rank_patch), gear)
        if str(uniform.irc_badge) != "":
            var irc_arm_file := "irc_lime.svg" if str(uniform.irc_badge) == "lime" else "irc_gold.svg"
            _uniform_patch(right_arm, "PoliceSleeveIRC", Vector3(0, -0.11, -0.048), Vector2(0.07, 0.06), "res://assets/police/patches/" + irc_arm_file, gear)
    if waist:
        var belt := MeshInstance3D.new()
        belt.name = "DutyBelt"
        var belt_mesh := BoxMesh.new()
        belt_mesh.size = Vector3(0.27, 0.045, 0.055)
        belt.mesh = belt_mesh
        belt.position = Vector3(0, -0.045, -0.075)
        belt.material_override = _external_material(Color("#101820"), 0.52, 0.22)
        waist.add_child(belt)
        _uniform_box(waist, "DutyBeltBuckle", Vector3(0.045, 0.03, 0.014), Vector3(0, -0.045, -0.11), accent, 0.72, 0.38)
        for pouch_index in range(3):
            var x := -0.13 + float(pouch_index) * 0.13
            _uniform_box(waist, "DutyBeltPouch_%d" % pouch_index, Vector3(0.04, 0.05, 0.035), Vector3(x * 0.62, -0.045, -0.09), gear, 0.08, 0.84)
        _uniform_box(waist, "RadioHolster", Vector3(0.045, 0.10, 0.04), Vector3(0.12, 0.015, -0.05), Color("#18232c"), 0.16, 0.56)
    if head and bool(uniform.helmet):
        var helmet := MeshInstance3D.new()
        helmet.name = "TacticalHelmet"
        var helmet_mesh := SphereMesh.new()
        helmet_mesh.is_hemisphere = true
        helmet.mesh = helmet_mesh
        helmet.scale = Vector3(0.14, 0.07, 0.14)
        # Head is a BoneAttachment3D: keep the helmet in head-local space so it
        # follows animation instead of floating at a hard-coded world height.
        helmet.position = Vector3(0, 0.105, 0.005)
        helmet.material_override = _external_material(gear, 0.68, 0.08)
        head.add_child(helmet)
    for bone_name in ["L_Hand", "R_Hand"]:
        var hand := _uniform_attachment(bone_name, "PoliceGlove_" + bone_name)
        if hand and bool(uniform.carrier):
            var glove := _uniform_box(hand, "TacticalGlove", Vector3(0.07, 0.075, 0.05), Vector3(0, -0.018, -0.014), gear, 0.0, 0.96)
            glove.rotation.x = -0.15

func _build_generated_police_insignia(uniform: Dictionary) -> void:
    # The generated patrol GLB already contains the shirt, trousers, vest,
    # belt and boots. Add only the game-specific insignia to avoid doubled gear.
    var gear: Color = uniform.gear
    var chest := _uniform_attachment("Spine02", "GeneratedPoliceChestInsignia")
    var left_arm := _uniform_attachment("L_Upperarm", "GeneratedPoliceLeftSleeve")
    var right_arm := _uniform_attachment("R_Upperarm", "GeneratedPoliceRightSleeve")
    if chest:
        _uniform_patch(chest, "PoliceChestUnitPatch", Vector3(-0.10, 0.08, -0.094), Vector2(0.09, 0.11), "res://assets/police/patches/" + str(uniform.patch), gear)
        _uniform_patch(chest, "PoliceRankInsignia", Vector3(0.10, 0.08, -0.094), Vector2(0.085, 0.10), "res://assets/police/patches/ranks/" + str(uniform.rank_patch), gear)
    if left_arm:
        _uniform_patch(left_arm, "PoliceSleeveUnitPatch", Vector3(0, 0.0, -0.052), Vector2(0.07, 0.09), "res://assets/police/patches/" + str(uniform.patch), gear)
    if right_arm:
        _uniform_patch(right_arm, "PoliceSleeveRankPatch", Vector3(0, 0.0, -0.052), Vector2(0.07, 0.09), "res://assets/police/patches/ranks/" + str(uniform.rank_patch), gear)

func _make_eye(parent: Node, node_name: String, pos: Vector3) -> MeshInstance3D:
    var eye := MeshInstance3D.new()
    eye.name = node_name
    var mesh := SphereMesh.new()
    mesh.radius = 0.028
    mesh.height = 0.056
    eye.mesh = mesh
    eye.position = pos
    var mat := StandardMaterial3D.new()
    mat.albedo_color = Color("#1b2028")
    mat.roughness = 0.2
    eye.material_override = mat
    parent.add_child(eye)
    return eye

func _build_materials() -> void:
    skin_material = StandardMaterial3D.new()
    skin_material.albedo_color = SKIN_TONES[2]
    skin_material.roughness = 0.82
    outfit_material = StandardMaterial3D.new()
    outfit_material.albedo_color = OUTFITS[0]
    outfit_material.roughness = 0.8
    pants_material = StandardMaterial3D.new()
    pants_material.albedo_color = Color("#202633")
    pants_material.roughness = 0.9
    dark_material = StandardMaterial3D.new()
    dark_material.albedo_color = Color("#121820")
    dark_material.roughness = 0.9

func _add_bone(bone_name: String, parent_name: String, local_position: Vector3) -> int:
    var index := skeleton.add_bone(bone_name)
    bone_ids[bone_name] = index
    if not parent_name.is_empty():
        skeleton.set_bone_parent(index, int(bone_ids[parent_name]))
    skeleton.set_bone_rest(index, Transform3D(Basis.IDENTITY, local_position))
    return index

func _build_skeleton() -> void:
    skeleton = Skeleton3D.new()
    skeleton.name = "WISE_Humanoid_Skeleton"
    add_child(skeleton)
    _add_bone("Root", "", Vector3.ZERO)
    _add_bone("Pelvis", "Root", Vector3(0, 0.88, 0))
    _add_bone("Spine", "Pelvis", Vector3(0, 0.22, 0))
    _add_bone("Chest", "Spine", Vector3(0, 0.30, 0))
    _add_bone("Neck", "Chest", Vector3(0, 0.31, 0))
    _add_bone("Head", "Neck", Vector3(0, 0.12, 0))
    _add_bone("LeftUpperArm", "Chest", Vector3(-0.29, 0.22, 0))
    _add_bone("LeftLowerArm", "LeftUpperArm", Vector3(0, -0.43, 0))
    _add_bone("RightUpperArm", "Chest", Vector3(0.29, 0.22, 0))
    _add_bone("RightLowerArm", "RightUpperArm", Vector3(0, -0.43, 0))
    _add_bone("LeftUpperLeg", "Pelvis", Vector3(-0.15, -0.13, 0))
    _add_bone("LeftLowerLeg", "LeftUpperLeg", Vector3(0, -0.48, 0))
    _add_bone("RightUpperLeg", "Pelvis", Vector3(0.15, -0.13, 0))
    _add_bone("RightLowerLeg", "RightUpperLeg", Vector3(0, -0.48, 0))

func _attach_capsule(bone_name: String, part_name: String, radius: float, height: float, local_offset: Vector3, material: Material) -> void:
    var attachment := BoneAttachment3D.new()
    attachment.name = part_name + "Attachment"
    attachment.bone_name = bone_name
    skeleton.add_child(attachment)
    var mesh_instance := MeshInstance3D.new()
    mesh_instance.name = part_name
    var mesh := CapsuleMesh.new()
    mesh.radius = radius
    mesh.height = height
    mesh_instance.mesh = mesh
    mesh_instance.position = local_offset
    mesh_instance.material_override = material
    attachment.add_child(mesh_instance)

func _attach_sphere(bone_name: String, part_name: String, radius: float, local_offset: Vector3, material: Material) -> void:
    var attachment := BoneAttachment3D.new()
    attachment.name = part_name + "Attachment"
    attachment.bone_name = bone_name
    skeleton.add_child(attachment)
    var mesh_instance := MeshInstance3D.new()
    mesh_instance.name = part_name
    var mesh := SphereMesh.new()
    mesh.radius = radius
    mesh.height = radius * 2.0
    mesh_instance.mesh = mesh
    mesh_instance.position = local_offset
    mesh_instance.material_override = material
    attachment.add_child(mesh_instance)

func _attach_shoe(bone_name: String, side: float) -> void:
    var attachment := BoneAttachment3D.new()
    attachment.name = "Shoe" + ("L" if side < 0 else "R") + "Attachment"
    attachment.bone_name = bone_name
    skeleton.add_child(attachment)
    var shoe := MeshInstance3D.new()
    var mesh := BoxMesh.new()
    mesh.size = Vector3(0.22, 0.12, 0.36)
    shoe.mesh = mesh
    shoe.position = Vector3(0, -0.54, -0.07)
    shoe.material_override = dark_material
    attachment.add_child(shoe)

func _build_visual_parts() -> void:
    _attach_capsule("Pelvis", "PelvisClothing", 0.25, 0.48, Vector3(0, -0.02, 0), pants_material)
    _attach_capsule("Spine", "Torso", 0.30, 0.82, Vector3(0, 0.13, 0), outfit_material)
    _attach_capsule("Chest", "ChestClothing", 0.31, 0.48, Vector3(0, 0.08, 0), outfit_material)
    _attach_capsule("Neck", "Neck", 0.105, 0.22, Vector3(0, 0.03, 0), skin_material)
    _attach_sphere("Head", "Head", 0.22, Vector3(0, 0.02, 0), skin_material)
    _attach_capsule("LeftUpperArm", "LeftUpperArm", 0.105, 0.50, Vector3(0, -0.22, 0), outfit_material)
    _attach_capsule("LeftLowerArm", "LeftLowerArm", 0.085, 0.48, Vector3(0, -0.21, 0), skin_material)
    _attach_capsule("RightUpperArm", "RightUpperArm", 0.105, 0.50, Vector3(0, -0.22, 0), outfit_material)
    _attach_capsule("RightLowerArm", "RightLowerArm", 0.085, 0.48, Vector3(0, -0.21, 0), skin_material)
    _attach_capsule("LeftUpperLeg", "LeftUpperLeg", 0.135, 0.58, Vector3(0, -0.25, 0), pants_material)
    _attach_capsule("LeftLowerLeg", "LeftLowerLeg", 0.105, 0.58, Vector3(0, -0.25, 0), pants_material)
    _attach_capsule("RightUpperLeg", "RightUpperLeg", 0.135, 0.58, Vector3(0, -0.25, 0), pants_material)
    _attach_capsule("RightLowerLeg", "RightLowerLeg", 0.105, 0.58, Vector3(0, -0.25, 0), pants_material)
    _attach_shoe("LeftLowerLeg", -1.0)
    _attach_shoe("RightLowerLeg", 1.0)

func set_motion(speed: float, is_grounded: bool = true) -> void:
    motion_amount = clampf(speed / 7.2, 0.0, 1.0)
    grounded = is_grounded
    if animation_state in ["idle", "walk", "run", "fall"]:
        animation_state = "run" if motion_amount > 0.72 else ("walk" if motion_amount > 0.08 else ("idle" if grounded else "fall"))

func set_animation_state(state: String) -> void:
    var requested := state.strip_edges().to_lower()
    if requested in ["idle", "walk", "run", "sit", "stand", "interact", "work", "combat", "fall", "down", "greet", "wave", "salute", "dance", "clap", "hands_up", "point", "phone", "laugh", "kneel", "cuffed"]:
        animation_state = requested

func set_surface_alignment(normal: Vector3) -> void:
    if normal.length_squared() < 0.5:
        return
    surface_normal = normal.normalized()
    var forward := -global_basis.z
    forward.y = 0.0
    if forward.length_squared() < 0.01:
        forward = Vector3.FORWARD
    forward = forward.normalized()
    var right := forward.cross(surface_normal).normalized()
    var corrected_forward := surface_normal.cross(right).normalized()
    _surface_basis = Basis(right, surface_normal, -corrected_forward).orthonormalized()

func set_lod_distance(distance: float) -> void:
    var next_level := 0 if distance < 18.0 else (1 if distance < 42.0 else 2)
    if next_level == lod_level:
        return
    lod_level = next_level
    # Keep the rig and silhouette alive at distance, but hide small accessories
    # that otherwise cost many draw calls in populated streets.
    if external_cosmetics:
        external_cosmetics.visible = lod_level < 2
    if eye_left:
        eye_left.visible = lod_level == 0
    if eye_right:
        eye_right.visible = lod_level == 0
    if hair_mesh:
        hair_mesh.visible = lod_level < 2 and hair_style_enabled

func apply_network_appearance(data: Dictionary) -> void:
    if data.is_empty():
        return
    if data.has("variant"):
        set_variant(int(data.get("variant", variant_index)))
    apply_appearance(data)
    apply_official_uniform(data)

func _process(delta: float) -> void:
    # Tilt only the visual child, never the CharacterBody3D collider. This keeps
    # feet planted on slopes while preserving authoritative movement orientation.
    basis = _surface_basis if grounded else Basis.IDENTITY
    quaternion = quaternion.slerp(basis.get_rotation_quaternion(), minf(delta * 9.0, 1.0))
    if external_model_active:
        var animation_player := find_child("AnimationPlayer", true, false) as AnimationPlayer
        var clip_driven_motion := false
        if animation_player:
            var desired := animation_state
            var clip_name := _resolve_external_motion_clip(animation_player, desired)
            if clip_name.is_empty() and desired == "run":
                clip_name = _resolve_external_motion_clip(animation_player, "walk")
            if not clip_name.is_empty():
                clip_driven_motion = true
                if animation_player.current_animation != clip_name:
                    animation_player.play(clip_name, 0.18)
                animation_player.speed_scale = 1.45 if desired == "run" else 1.0
            else:
                if animation_player.is_playing():
                    animation_player.stop(true)
        if not clip_driven_motion:
            _animate_external_rig(delta)
        return

    animation_clock += delta * (2.0 + motion_amount * 8.0)
    var swing := sin(animation_clock) * 0.62 * motion_amount
    var arm_swing := -swing * 0.78
    _set_bone_rotation("LeftUpperLeg", swing)
    _set_bone_rotation("RightUpperLeg", -swing)
    _set_bone_rotation("LeftLowerLeg", maxf(0.0, -swing) * 0.72)
    _set_bone_rotation("RightLowerLeg", maxf(0.0, swing) * 0.72)
    _set_bone_rotation("LeftUpperArm", arm_swing)
    _set_bone_rotation("RightUpperArm", -arm_swing)
    _set_bone_rotation("LeftLowerArm", 0.12 * motion_amount)
    _set_bone_rotation("RightLowerArm", 0.12 * motion_amount)
    _set_bone_rotation("Spine", sin(animation_clock * 0.5) * 0.025)
    match animation_state:
        "greet", "wave":
            _set_bone_rotation("RightUpperArm", -1.35)
            _set_bone_rotation("RightLowerArm", -0.55 + sin(animation_clock * 3.0) * 0.22)
        "salute":
            _set_bone_rotation("RightUpperArm", -1.15)
            _set_bone_rotation("RightLowerArm", -0.95)
        "dance":
            _set_bone_rotation("LeftUpperArm", sin(animation_clock * 2.0) * 0.75 - 0.35)
            _set_bone_rotation("RightUpperArm", -sin(animation_clock * 2.0) * 0.75 - 0.35)
            _set_bone_rotation("Spine", sin(animation_clock * 2.0) * 0.12)
        "clap":
            _set_bone_rotation("LeftUpperArm", -0.72 + sin(animation_clock * 5.0) * 0.12)
            _set_bone_rotation("RightUpperArm", -0.72 - sin(animation_clock * 5.0) * 0.12)
        "hands_up":
            _set_bone_rotation("LeftUpperArm", -2.1)
            _set_bone_rotation("RightUpperArm", -2.1)
            _set_bone_rotation("LeftLowerArm", -0.35)
            _set_bone_rotation("RightLowerArm", -0.35)
        "point":
            _set_bone_rotation("RightUpperArm", -1.25)
            _set_bone_rotation("RightLowerArm", -0.08)
        "phone":
            _set_bone_rotation("RightUpperArm", -0.95)
            _set_bone_rotation("RightLowerArm", -0.72)
        "laugh":
            _set_bone_rotation("LeftUpperArm", -0.62 + sin(animation_clock * 5.0) * 0.08)
            _set_bone_rotation("RightUpperArm", -0.62 - sin(animation_clock * 5.0) * 0.08)
            _set_bone_rotation("Spine", sin(animation_clock * 5.0) * 0.07)
        "kneel":
            _set_bone_rotation("LeftUpperLeg", -1.15)
            _set_bone_rotation("RightUpperLeg", -0.25)
            _set_bone_rotation("LeftLowerLeg", 1.35)
            _set_bone_rotation("RightLowerLeg", 0.55)
            _set_bone_rotation("Spine", -0.12)
        "cuffed":
            _set_bone_rotation("LeftUpperArm", 0.65)
            _set_bone_rotation("RightUpperArm", -0.65)
            _set_bone_rotation("LeftLowerArm", 0.75)
            _set_bone_rotation("RightLowerArm", 0.75)
    if not grounded:
        _set_bone_rotation("LeftUpperLeg", -0.22)
        _set_bone_rotation("RightUpperLeg", -0.22)

func _resolve_external_motion_clip(animation_player: AnimationPlayer, desired: String) -> String:
    if animation_player == null:
        return ""
    var aliases: Array[String] = []
    match desired:
        "idle", "stand":
            aliases = ["idle", "idle_relaxed", "standing_idle", "stand_idle", "breathing_idle"]
        "walk":
            aliases = ["walk", "walk_forward", "walkforward", "walking"]
        "run":
            aliases = ["run", "run_forward", "run_sprint", "sprint", "running"]
        "sit":
            aliases = ["sit", "sitting", "sit_idle", "sitting_idle"]
        "interact":
            aliases = ["interact", "interaction", "use_item", "use_object"]
        "work":
            aliases = ["work", "working", "repair", "repair_vehicle", "typing"]
        "combat":
            aliases = ["combat", "combat_idle", "aim", "aiming", "weapon_idle"]
        "fall":
            aliases = ["fall", "falling", "fall_forward"]
        "down":
            aliases = ["down", "downed", "lying", "injured_idle"]
        "greet", "wave":
            aliases = ["wave", "greet", "greeting", "waving"]
        "salute":
            aliases = ["salute", "military_salute"]
        "dance":
            aliases = ["dance", "dancing", "dance_idle"]
        "clap":
            aliases = ["clap", "clapping", "applause"]
        "hands_up":
            aliases = ["hands_up", "handsup", "surrender", "hands_raised"]
        "point":
            aliases = ["point", "pointing"]
        "phone":
            aliases = ["phone", "using_phone", "mobile_phone", "call_phone"]
        "laugh":
            aliases = ["laugh", "laughing"]
        "kneel":
            aliases = ["kneel", "kneeling", "knee_idle"]
        "cuffed":
            aliases = ["cuffed", "handcuffed", "arrested_idle"]
        _:
            return ""
    for clip in animation_player.get_animation_list():
        var normalized := str(clip).to_lower()
        for alias in aliases:
            if normalized == alias or normalized.ends_with("/" + alias) or normalized.ends_with(alias):
                return str(clip)
    return ""
func _set_bone_rotation(bone_name: String, angle: float) -> void:
    if bone_ids.has(bone_name):
        skeleton.set_bone_pose_rotation(int(bone_ids[bone_name]), Quaternion(Vector3.RIGHT, angle))

func _index_external_bones() -> void:
    # Accept common Mixamo, Blender, Rigify and game-rig naming conventions.
    external_bones["left_leg"] = _find_external_bone(["L_Thigh", "LeftUpLeg", "LeftUpperLeg", "thigh_l", "Thigh_L", "UpperLeg_L", "LeftLeg", "Left_Up_Leg", "Bip01_L_Thigh", "Bip001_L_Thigh", "thigh.L", "upper_leg.L", "leg_l"])
    external_bones["right_leg"] = _find_external_bone(["R_Thigh", "RightUpLeg", "RightUpperLeg", "thigh_r", "Thigh_R", "UpperLeg_R", "RightLeg", "Right_Up_Leg", "Bip01_R_Thigh", "Bip001_R_Thigh", "thigh.R", "upper_leg.R", "leg_r"])
    external_bones["left_calf"] = _find_external_bone(["L_Calf", "LeftLeg", "LeftLowerLeg", "calf_l", "Calf_L", "LowerLeg_L", "Shin_L", "shin.L", "lower_leg.L"])
    external_bones["right_calf"] = _find_external_bone(["R_Calf", "RightLeg", "RightLowerLeg", "calf_r", "Calf_R", "LowerLeg_R", "Shin_R", "shin.R", "lower_leg.R"])
    external_bones["left_arm"] = _find_external_bone(["L_Upperarm", "LeftArm", "LeftUpperArm", "upperarm_l", "UpperArm_L", "Arm_L", "upper_arm.L", "Bip01_L_UpperArm", "Bip001_L_UpperArm"])
    external_bones["right_arm"] = _find_external_bone(["R_Upperarm", "RightArm", "RightUpperArm", "upperarm_r", "UpperArm_R", "Arm_R", "upper_arm.R", "Bip01_R_UpperArm", "Bip001_R_UpperArm"])
    external_bones["left_forearm"] = _find_external_bone(["L_Forearm", "LeftForeArm", "LeftLowerArm", "forearm_l"])
    external_bones["right_forearm"] = _find_external_bone(["R_Forearm", "RightForeArm", "RightLowerArm", "forearm_r"])
    external_bones["spine"] = _find_external_bone(["Spine2", "Spine1", "Spine", "spine_02"])
    external_bones["left_foot"] = _find_external_bone(["L_Foot", "LeftFoot", "foot_l"])
    external_bones["right_foot"] = _find_external_bone(["R_Foot", "RightFoot", "foot_r"])
    external_bones["left_hand"] = _find_external_bone(["L_Hand", "LeftHand", "hand_l"])
    external_bones["right_hand"] = _find_external_bone(["R_Hand", "RightHand", "hand_r"])
    external_bones["head"] = _find_external_bone(["Head", "head"])
    for key in external_bones:
        var bone_index := int(external_bones[key])
        if bone_index >= 0:
            external_bind_pose[key] = external_skeleton.get_bone_pose_rotation(bone_index)

func _find_external_bone(candidates: Array[String]) -> int:
    if not external_skeleton:
        return -1
    for candidate in candidates:
        var exact := external_skeleton.find_bone(candidate)
        if exact >= 0:
            return exact
    var normalized_candidates: Array[String] = []
    for candidate in candidates:
        normalized_candidates.append(_normalize_external_bone_name(candidate))
    for bone_index in range(external_skeleton.get_bone_count()):
        var actual := external_skeleton.get_bone_name(bone_index).to_lower()
        var normalized_actual := _normalize_external_bone_name(actual)
        for candidate_index in range(candidates.size()):
            var candidate := candidates[candidate_index].to_lower()
            if actual == candidate or actual.ends_with(candidate):
                return bone_index
            var normalized_candidate := normalized_candidates[candidate_index]
            if normalized_actual == normalized_candidate or normalized_actual.ends_with(normalized_candidate):
                return bone_index
    return -1


func _normalize_external_bone_name(value: String) -> String:
    return value.to_lower().replace("mixamorig:", "").replace(":", "").replace("_", "").replace("-", "").replace(".", "").replace(" ", "")

func _resolve_external_bone_name(requested: String) -> String:
    if not external_skeleton:
        return ""
    var candidates: Array[String] = [requested]
    match requested:
        "Spine02": candidates = ["Spine02", "Spine2", "Spine1", "Spine", "spine_02"]
        "Waist": candidates = ["Waist", "Hips", "Pelvis", "hips"]
        "L_Upperarm": candidates = ["L_Upperarm", "LeftArm", "LeftUpperArm", "upperarm_l"]
        "R_Upperarm": candidates = ["R_Upperarm", "RightArm", "RightUpperArm", "upperarm_r"]
        "L_Hand": candidates = ["L_Hand", "LeftHand", "hand_l"]
        "R_Hand": candidates = ["R_Hand", "RightHand", "hand_r"]
    var bone_index := _find_external_bone(candidates)
    return str(external_skeleton.get_bone_name(bone_index)) if bone_index >= 0 else ""

func _animate_external_rig(delta: float) -> void:
    if not external_skeleton or external_bones.is_empty():
        return
    var active_motion := motion_amount if animation_state in ["walk", "run"] else 0.0
    var rate := 2.0 + active_motion * (8.0 if animation_state == "run" else 5.0)
    animation_clock += delta * rate
    var swing := sin(animation_clock) * (0.62 if animation_state == "run" else 0.45) * active_motion
    if animation_state == "fall":
        swing = sin(animation_clock * 0.7) * 0.12
    if animation_state in ["sit", "down"]:
        _set_external_bone("left_leg", -0.95)
        _set_external_bone("right_leg", -0.95)
        _set_external_bone("left_calf", 1.15)
        _set_external_bone("right_calf", 1.15)
    else:
        _set_external_bone("left_leg", swing)
        _set_external_bone("right_leg", -swing)
        _set_external_bone("left_calf", maxf(0.0, -swing) * 0.65)
        _set_external_bone("right_calf", maxf(0.0, swing) * 0.65)
    var arm_swing := swing * 0.72
    if animation_state == "interact" or animation_state == "work":
        arm_swing = sin(animation_clock * 1.8) * 0.10
        _set_external_bone("left_arm", -0.42 + arm_swing)
        _set_external_bone("right_arm", -0.42 - arm_swing)
    elif animation_state == "combat":
        _set_external_bone("left_arm", -0.72 + sin(animation_clock) * 0.06)
        _set_external_bone("right_arm", -0.72 - sin(animation_clock) * 0.06)
    else:
        _set_external_bone("left_arm", -arm_swing)
        _set_external_bone("right_arm", arm_swing)
    _set_external_bone("left_forearm", 0.08 * active_motion)
    _set_external_bone("right_forearm", 0.08 * active_motion)
    var torso_sway := 0.028 if active_motion > 0.0 else 0.008
    if animation_state in ["interact", "work"]:
        torso_sway = 0.018
    elif animation_state == "combat":
        torso_sway = 0.035
    _set_external_bone("spine", sin(animation_clock * 0.5) * torso_sway)
    # Secondary motion keeps the full 41-bone rig readable without requiring
    # a copyrighted mocap library or replacing the imported skinned model.
    _set_external_bone("left_foot", -maxf(0.0, swing) * 0.22)
    _set_external_bone("right_foot", -maxf(0.0, -swing) * 0.22)
    if animation_state == "combat":
        _set_external_bone("left_hand", -0.10)
        _set_external_bone("right_hand", -0.10)
    elif animation_state in ["interact", "work"]:
        _set_external_bone("left_hand", sin(animation_clock * 1.8) * 0.08)
        _set_external_bone("right_hand", -sin(animation_clock * 1.8) * 0.08)
    else:
        _set_external_bone("left_hand", 0.0)
        _set_external_bone("right_hand", 0.0)
    _set_external_bone("head", sin(animation_clock * 0.35) * (0.018 if active_motion > 0.0 else 0.008))
    match animation_state:
        "greet", "wave":
            _set_external_bone("right_arm", -1.35)
            _set_external_bone("right_forearm", -0.55 + sin(animation_clock * 3.0) * 0.22)
            _set_external_bone("left_arm", 0.04)
        "salute":
            _set_external_bone("right_arm", -1.15)
            _set_external_bone("right_forearm", -0.95)
        "dance":
            _set_external_bone("left_arm", sin(animation_clock * 2.0) * 0.75 - 0.35)
            _set_external_bone("right_arm", -sin(animation_clock * 2.0) * 0.75 - 0.35)
            _set_external_bone("left_leg", sin(animation_clock * 2.0) * 0.22)
            _set_external_bone("right_leg", -sin(animation_clock * 2.0) * 0.22)
            _set_external_bone("spine", sin(animation_clock * 2.0) * 0.12)
        "clap":
            _set_external_bone("left_arm", -0.72 + sin(animation_clock * 5.0) * 0.12)
            _set_external_bone("right_arm", -0.72 - sin(animation_clock * 5.0) * 0.12)
            _set_external_bone("left_forearm", -0.45)
            _set_external_bone("right_forearm", -0.45)
        "hands_up":
            _set_external_bone("left_arm", -2.1)
            _set_external_bone("right_arm", -2.1)
            _set_external_bone("left_forearm", -0.35)
            _set_external_bone("right_forearm", -0.35)
        "point":
            _set_external_bone("right_arm", -1.25)
            _set_external_bone("right_forearm", -0.08)
        "phone":
            _set_external_bone("right_arm", -0.95)
            _set_external_bone("right_forearm", -0.72)
        "laugh":
            _set_external_bone("left_arm", -0.62 + sin(animation_clock * 5.0) * 0.08)
            _set_external_bone("right_arm", -0.62 - sin(animation_clock * 5.0) * 0.08)
            _set_external_bone("spine", sin(animation_clock * 5.0) * 0.07)
        "kneel":
            _set_external_bone("left_leg", -1.15)
            _set_external_bone("right_leg", -0.25)
            _set_external_bone("left_calf", 1.35)
            _set_external_bone("right_calf", 0.55)
            _set_external_bone("spine", -0.12)
        "cuffed":
            _set_external_bone("left_arm", 0.65)
            _set_external_bone("right_arm", -0.65)
            _set_external_bone("left_forearm", 0.75)
            _set_external_bone("right_forearm", 0.75)

func _set_external_bone(key: String, angle: float) -> void:
    var bone_index := int(external_bones.get(key, -1))
    if bone_index >= 0:
        var base_pose: Quaternion = external_arm_rest_rotations.get(key, external_bind_pose.get(key, Quaternion.IDENTITY))
        var pose := base_pose * Quaternion(Vector3.RIGHT, angle)
        external_skeleton.set_bone_pose_rotation(bone_index, pose)

func _apply_external_relaxed_pose() -> void:
    if not external_skeleton:
        return
    # The source GLB is supplied in a T-pose. Gently lower both upper arms
    # into a neutral A-pose while retaining the real skinned character.
    external_arm_rest_rotations = {
        "left_arm": external_bind_pose.get("left_arm", Quaternion.IDENTITY) * Quaternion(Vector3.BACK, -0.62),
        "right_arm": external_bind_pose.get("right_arm", Quaternion.IDENTITY) * Quaternion(Vector3.BACK, 0.62)
    }
    for key in ["left_arm", "right_arm"]:
        var bone_index := int(external_bones.get(key, -1))
        if bone_index >= 0:
            external_skeleton.set_bone_pose_rotation(bone_index, external_arm_rest_rotations[key])
