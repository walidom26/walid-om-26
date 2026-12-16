extends SceneTree
## Validates MakeHuman base-body loading and same-rig clothing/hair attachment.

const FACTORY := preload("res://scripts/makehuman_character_factory.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var host := Node3D.new()
    root.add_child(host)
    var character := FACTORY.build_character(host, Vector3.ZERO, ["tshirt", "jeans", "shoes"], "short02")
    if character == null:
        _fail("default MakeHuman character could not be assembled")
        return
    await process_frame

    var skeleton_nodes := character.find_children("*", "Skeleton3D", true, false)
    var skeleton := skeleton_nodes[0] as Skeleton3D if not skeleton_nodes.is_empty() else null
    if skeleton == null or skeleton.get_bone_count() != 53:
        _fail("base character does not expose the expected 53-bone rig")
        return

    for clothing_id in FACTORY.CLOTHING_IDS:
        if clothing_id in ["tshirt", "jeans", "shoes"]:
            continue
        if FACTORY.attach_clothing(character, clothing_id) == null:
            _fail("could not attach clothing item: " + clothing_id)
            return
    for hair_id in FACTORY.HAIR_IDS:
        if hair_id == "short02":
            continue
        if FACTORY.attach_hair(character, hair_id) == null:
            _fail("could not attach hair style: " + hair_id)
            return

    var attached := get_nodes_in_group("makehuman_attached_assets")
    if attached.size() < 19:
        _fail("expected all 11 clothing and 8 hair models to be attached; found %d" % attached.size())
        return
    for item in attached:
        if str(item.get_meta("asset_license", "")) != "CC0-1.0":
            _fail("an attached MakeHuman item has no CC0 metadata")
            return
        if item.find_children("*", "MeshInstance3D", true, false).is_empty():
            _fail("an attached MakeHuman item contains no visible mesh")
            return

    var meshes := character.find_children("*", "MeshInstance3D", true, false)
    if meshes.size() < 20:
        _fail("assembled character has too few visible meshes: %d" % meshes.size())
        return
    print("[MakeHumanCharacterTest] PASS: 53 bones, %d modular garments/hair assets, %d visible meshes" % [attached.size(), meshes.size()])
    quit(0)

func _fail(message: String) -> void:
    push_error("[MakeHumanCharacterTest] FAIL: " + message)
    quit(1)
