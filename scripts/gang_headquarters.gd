extends RefCounted
## Shared luxury interior for six gang headquarters. Room ownership is server-assigned;
## only the assigned room exposes interaction points to the entering member.
const INTERACTION_ZONE_CATALOG = preload("res://scripts/systems/interaction_zone_catalog.gd")
const FURNITURE = preload("res://scripts/systems/faction_interior_furniture.gd")

const NAVY := Color("#101722")
const WALL := Color("#252F3D")
const FLOOR := Color("#303A46")
const GOLD := Color("#D4AF37")
const GLASS := Color("#294452")
const DARK := Color("#0B1119")
const ROOM_SPACING := 15.0
const FLOOR_Y := 0.0

static func room_position(room_no: int) -> Vector3:
    var index := clampi(room_no - 1, 0, 5)
    var side := -1.0 if index < 3 else 1.0
    var row := index % 3
    return Vector3(side * 14.0, FLOOR_Y, -15.0 + float(row) * ROOM_SPACING)


static func spawn_position(offset: Vector3, room_no: int) -> Vector3:
    return offset + room_position(room_no) + Vector3(0.0, 0.2, 2.6)


static func build(root: Node3D, offset: Vector3, hq_id: int, assigned_room: int) -> Array[Dictionary]:
    var points: Array[Dictionary] = []
    root.add_to_group("wise_city_gang_hq_safe_zones")
    root.set_meta("safe_zone", true)
    root.set_meta("hq_id", hq_id)
    root.set_meta("assigned_room", assigned_room)
    _part(root, "GangHQMainFloor", offset + Vector3(0, -0.16, 0), Vector3(52, 0.32, 62), FLOOR, true, 0.32)
    _part(root, "GangHQRearWall", offset + Vector3(0, 2.2, -30.5), Vector3(52, 4.4, 0.5), WALL, true, 0.12)
    _part(root, "GangHQLeftWall", offset + Vector3(-25.5, 2.2, 0), Vector3(0.5, 4.4, 61), WALL, true, 0.12)
    _part(root, "GangHQRightWall", offset + Vector3(25.5, 2.2, 0), Vector3(0.5, 4.4, 61), WALL, true, 0.12)
    _part(root, "GangHQFrontLeft", offset + Vector3(-18.0, 2.2, 30.5), Vector3(15, 4.4, 0.5), WALL, true, 0.12)
    _part(root, "GangHQFrontRight", offset + Vector3(18.0, 2.2, 30.5), Vector3(15, 4.4, 0.5), WALL, true, 0.12)
    _part(root, "GangHQLobbyCeiling", offset + Vector3(0, 4.45, 0), Vector3(52, 0.25, 62), DARK, false, 0.55)
    _part(root, "GangHQCorridorRunner", offset + Vector3(0, 0.025, 0), Vector3(7.0, 0.05, 54), Color("#171F2A"), false, 0.22)
    _part(root, "GangHQGoldThreshold", offset + Vector3(0, 0.04, 25.5), Vector3(14, 0.08, 0.45), GOLD, false, 0.72)
    _label(root, offset + Vector3(0, 3.5, 27.8), "مقر العصابات • WISE CITY", 32, GOLD)
    _label(root, offset + Vector3(0, 2.8, 20.5), "المدخل الرئيسي • تحقق أمني", 22, Color("#DCE5EF"))

    # Reception and security desk with CCTV fixtures.
    _desk(root, offset + Vector3(-16.0, 0.0, 22.0), Vector3(5.0, 1.0, 1.5), GOLD)
    _label(root, offset + Vector3(-16.0, 2.1, 20.7), "مكتب الأمن والاستقبال", 18, Color("#E5EAF0"))
    for camera_index in range(4):
        var x := -22.0 + float(camera_index) * 14.5
        _part(root, "SecurityCamera_%d" % camera_index, offset + Vector3(x, 3.85, -27.5), Vector3(0.45, 0.25, 0.55), DARK, false, 0.8)
    _add_lights(root, offset)
    _add_guard_npc_placeholder(root, offset + Vector3(17.0, 0.0, 22.0))

    # Six electronically controlled private rooms, three on either side of a shared corridor.
    for room_no in range(1, 7):
        var center := room_position(room_no)
        var room_root := Node3D.new()
        room_root.name = "GangPrivateRoom_%02d" % room_no
        room_root.position = offset + center
        room_root.set_meta("hq_id", hq_id)
        room_root.set_meta("room_no", room_no)
        room_root.set_meta("access_policy", "server_assigned_gang_only")
        room_root.set_meta("is_assigned_room", room_no == assigned_room)
        root.add_child(room_root)
        _build_room_shell(room_root, room_no, room_no == assigned_room)
        _build_room_features(room_root, room_no)
        if room_no == assigned_room:
            _label(room_root, Vector3(0, 3.15, -5.6), "غرفتك الخاصة • غرفة %02d" % room_no, 21, GOLD)
            _add_room_interactions(root, points, room_root, room_no)
        else:
            _label(room_root, Vector3(0, 3.1, -5.6), "غرفة خاصة • %02d" % room_no, 17, Color("#8C98A8"))
            _part(room_root, "ElectronicAccessLock", Vector3(0, 1.35, 5.55), Vector3(2.2, 2.6, 0.18), DARK, false, 0.8)
            _label(room_root, Vector3(0, 2.1, 5.35), "مقفلة • تحقق العضوية", 13, Color("#C6A85E"))

    # Shared corridor signage and one protected lobby exit.
    for room_no in range(1, 7):
        var center := room_position(room_no)
        var side := -1.0 if room_no <= 3 else 1.0
        _label(root, offset + Vector3(side * 7.8, 2.7, center.z), "ROOM %02d" % room_no, 15, GOLD)
    _marker(root, points, offset + Vector3(0, 0.08, -26.0), "لوحة ترتيب العصابات", "gang_room_boards", {"hq_id":hq_id})
    return points


static func _build_room_shell(root: Node3D, room_no: int, assigned: bool) -> void:
    _part(root, "RoomFloor", Vector3(0, 0.02, 0), Vector3(13.5, 0.12, 12.5), Color("#252D38"), true, 0.22)
    _part(root, "RoomBackWall", Vector3(0, 2.0, -6.1), Vector3(13.5, 4.0, 0.22), WALL, true, 0.08)
    _part(root, "RoomSideWallL", Vector3(-6.65, 2.0, 0), Vector3(0.22, 4.0, 12.5), WALL, true, 0.08)
    _part(root, "RoomSideWallR", Vector3(6.65, 2.0, 0), Vector3(0.22, 4.0, 12.5), WALL, true, 0.08)
    _part(root, "RoomFrontWallL", Vector3(-4.7, 2.0, 6.1), Vector3(3.8, 4.0, 0.22), WALL, true, 0.08)
    _part(root, "RoomFrontWallR", Vector3(4.7, 2.0, 6.1), Vector3(3.8, 4.0, 0.22), WALL, true, 0.08)
    _part(root, "RoomDoorLintel", Vector3(0, 3.65, 6.1), Vector3(5.6, 0.55, 0.25), GOLD, false, 0.65)
    _part(root, "RoomElectronicDoor", Vector3(0, 1.25, 6.05), Vector3(2.2, 2.5, 0.12), GLASS, not assigned, 0.45)
    _part(root, "RoomCeiling", Vector3(0, 4.05, 0), Vector3(13.5, 0.18, 12.5), DARK, false, 0.4)


static func _build_room_features(root: Node3D, room_no: int) -> void:
    _desk(root, Vector3(-3.8, 0, -3.8), Vector3(3.2, 0.95, 1.35), GOLD)
    _label(root, Vector3(-3.8, 2.0, -4.8), "مكتب القيادة", 14, Color("#E6EAF0"))
    _part(root, "SecureTreasury", Vector3(4.8, 1.15, -4.0), Vector3(1.4, 2.3, 1.2), Color("#111923"), true, 0.85)
    _part(root, "OperationsBoard", Vector3(0, 2.4, -5.85), Vector3(3.4, 1.8, 0.16), Color("#153C48"), false, 0.3)
    _label(root, Vector3(0, 2.6, -5.7), "العمليات • النفوذ • الاستيلاءات", 12, Color("#B8D7E3"))
    _part(root, "ShopTerminal", Vector3(-5.4, 0.8, 1.8), Vector3(0.9, 1.6, 0.75), Color("#172838"), false, 0.6)
    _part(root, "WeaponRack", Vector3(5.2, 1.15, 1.0), Vector3(0.3, 2.3, 2.8), Color("#101720"), false, 0.7)
    _part(root, "WardrobeLocker", Vector3(-5.1, 1.15, -0.2), Vector3(1.0, 2.3, 1.0), Color("#34414F"), false, 0.45)
    _part(root, "TrainingMat", Vector3(0, 0.08, 2.0), Vector3(3.2, 0.12, 2.2), Color("#1A2733"), false, 0.15)
    _part(root, "LeaderboardScreen", Vector3(0, 2.1, 5.65), Vector3(2.6, 1.35, 0.1), Color("#173F4A"), false, 0.25)
    _label(root, Vector3(0, 2.3, 5.48), "TOP • العصابات", 13, GOLD)
    for trophy_index in range(3):
        _part(root, "TrophyPedestal_%d" % trophy_index, Vector3(-2.0 + float(trophy_index) * 2.0, 0.5, -1.5), Vector3(0.7, 0.9, 0.7), GOLD, false, 0.8)
        _part(root, "TrophyCup_%d" % trophy_index, Vector3(-2.0 + float(trophy_index) * 2.0, 1.2, -1.5), Vector3(0.35, 0.45, 0.35), Color("#D7C08A"), false, 0.8)
    _label(root, Vector3(0, 3.65, 0), "WISE • GANG %02d" % room_no, 18, GOLD)
    FURNITURE.decorate_faction(root, "gang", Vector3.ZERO)


static func _add_room_interactions(root: Node3D, points: Array[Dictionary], room_root: Node3D, room_no: int) -> void:
    var actions := [
        {"title":"خزنة العصابة","action":"gang_room_ledger","pos":Vector3(4.8,0.1,-4.0)},
        {"title":"متجر العصابة","action":"gang_room_shop","pos":Vector3(-5.4,0.1,1.8)},
        {"title":"مخزن العصابة","action":"gang_room_stock","pos":Vector3(5.2,0.1,1.0)},
        {"title":"التدريب","action":"gang_room_training","pos":Vector3(0,0.1,2.0)},
        {"title":"إدارة الأعضاء والرتب","action":"gang_room_members","pos":Vector3(-3.8,0.1,-3.8)},
        {"title":"لوحة العصابات TOP","action":"gang_room_boards","pos":Vector3(0,0.1,5.0)},
        {"title":"الأسلحة والعتاد","action":"gang_room_armory","pos":Vector3(5.2,0.1,1.0)},
        {"title":"مخزن الإمدادات والسحب","action":"gang_room_stock","pos":Vector3(4.8,0.1,2.8)},
        {"title":"الملابس والشارات","action":"gang_room_wardrobe","pos":Vector3(-5.1,0.1,-0.2)},
    ]
    for item in actions:
        var zone := INTERACTION_ZONE_CATALOG.make_custom_zone(
            root, "GangRoom_%02d_%s" % [room_no, str(item.action)],
            str(item.title), str(item.action), GOLD, "", 1, "",
            room_root.global_position + item.pos,
            {"room_no":room_no,"action":str(item.action)}, "G")
        if is_instance_valid(zone):
            zone.set("detection_radius", 3.6)
            points.append({"room_no":room_no,"action":str(item.action),"position":zone.global_position})


static func _add_lights(root: Node3D, offset: Vector3) -> void:
    for x in [-17.0, 0.0, 17.0]:
        for z in [-20.0, 0.0, 20.0]:
            var light := OmniLight3D.new()
            light.position = offset + Vector3(x, 3.8, z)
            light.light_color = Color("#D6C18B")
            light.light_energy = 0.55
            light.omni_range = 8.0
            light.shadow_enabled = false
            root.add_child(light)


static func _add_guard_npc_placeholder(root: Node3D, position: Vector3) -> void:
    # The guard post is an anchor for the project's NPC asset spawner.
    var post := Node3D.new()
    post.name = "GangHQSecurityNPCAnchor"
    post.position = position
    post.add_to_group("gang_hq_security_npc_anchors")
    post.set_meta("npc_role", "gang_hq_security")
    post.set_meta("spawn_profile", "professional_security")
    var guard_visual := RoleNpcAssetLibrary.instantiate_visual("police")
    if is_instance_valid(guard_visual):
        guard_visual.position = Vector3(0, 0, 0)
        guard_visual.scale = Vector3.ONE * 0.92
        post.add_child(guard_visual)
    root.add_child(post)
    _label(root, position + Vector3(0, 2.2, 0), "حراسة المقر", 14, Color("#D8C18A"))


static func _desk(root: Node3D, position: Vector3, size: Vector3, accent: Color) -> void:
    _part(root, "ExecutiveDeskTop", position + Vector3(0, 0.95, 0), size, Color("#202A35"), false, 0.35)
    _part(root, "ExecutiveDeskFront", position + Vector3(0, 0.48, size.z * 0.36), Vector3(size.x * 0.8, 0.82, 0.12), accent, false, 0.72)
    for x in [-size.x * 0.42, size.x * 0.42]:
        _part(root, "ExecutiveDeskLeg", position + Vector3(x, 0.45, 0), Vector3(0.12, 0.9, 0.12), DARK, false, 0.8)


static func _part(root: Node3D, node_name: String, position: Vector3, size: Vector3,
        color: Color, collision: bool, metallic: float) -> void:
    var body := StaticBody3D.new() if collision else Node3D.new()
    body.name = node_name
    body.position = position
    var visual := MeshInstance3D.new()
    var mesh := BoxMesh.new()
    mesh.size = size
    visual.mesh = mesh
    var material := StandardMaterial3D.new()
    material.albedo_color = color
    material.metallic = metallic
    material.roughness = 0.34
    visual.material_override = material
    body.add_child(visual)
    if collision:
        var shape := CollisionShape3D.new()
        var box := BoxShape3D.new()
        box.size = size
        shape.shape = box
        body.add_child(shape)
    root.add_child(body)


static func _label(root: Node3D, position: Vector3, text_value: String, size: int, color: Color) -> void:
    var label := Label3D.new()
    label.text = text_value
    label.position = position
    label.font_size = size
    label.outline_size = 4
    label.modulate = color
    root.add_child(label)

static func _marker(root: Node3D, points: Array[Dictionary], position: Vector3, title: String, action: String, payload: Dictionary) -> void:
    var zone := INTERACTION_ZONE_CATALOG.make_custom_zone(root, "GangHQ_" + action + "_" + str(points.size()), title, action, GOLD, "", 1, "", position, payload, "G")
    if is_instance_valid(zone):
        zone.set("detection_radius", 4.0)
        points.append({"action":action,"position":position})
