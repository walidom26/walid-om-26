extends RefCounted
## World geometry and real interaction markers for the WISE CITY Diamond Facility.
## Event authority remains in V96; this builder never grants permissions or rewards.

const INTERACTION_ZONE_CATALOG = preload("res://scripts/systems/interaction_zone_catalog.gd")
const DIAMOND_GUARD_SCRIPT = preload("res://scripts/systems/diamond_facility_guard_patrol.gd")
const GOLD := Color("#D4AF37")
const GOLD_LIGHT := Color("#E9D9A6")
const GRAPHITE := Color("#171F2B")
const GLASS := Color("#183541")
const FACILITY_CENTER := Vector3(3000.0, 0.0, -1640.0)

static func build(world: Node3D) -> Dictionary:
    var facility := Node3D.new()
    facility.name = "WiseInternationalSecurityDiamondFacility"
    facility.position = FACILITY_CENTER
    facility.add_to_group("wise_city_diamond_facility")
    facility.set_meta("facility_id", "wise_diamond_facility")
    facility.set_meta("event_authority", "server_v96")
    world.add_child(facility)

    var building: Node3D = world.call(
        "_add_city_asset",
        "external/cc0_mint/buildings/neoclassical-bank-building.glb",
        FACILITY_CENTER,
        0.0,
        0.86
    )
    if is_instance_valid(building):
        building.name = "WiseInternationalSecurityPremiumArchitecture"
        building.add_to_group("wise_city_diamond_facility_architecture")
        building.set_meta("facility_id", "wise_diamond_facility")
        # This premium architecture intentionally uses the five segmented perimeter
        # colliders attached to the facility root; the entrance remains traversable.
        building.set_meta("collision_policy", "segmented_facility_perimeter")
        # The imported building helper creates a single solid proxy. Replace it
        # with perimeter wall collision and a real doorway so interior consoles
        # remain reachable, rather than trapping the player outside the mesh.
        var old_blocker := building.get_node_or_null("PremiumBuildingCollision")
        if is_instance_valid(old_blocker):
            old_blocker.queue_free()

    _build_perimeter(facility)
    _build_building_collision(facility)
    _build_checkpoint(facility)
    _build_camera_network(world, facility)
    _build_guard_patrols(facility)
    _build_luxury_signage(facility)
    _build_alarm_beacon(facility)
    _build_control_rooms(facility)
    var zones := _build_interaction_zones(facility)
    var bag := _build_diamond_case(facility, zones)
    facility.set_meta("diamond_bag_visual_path", bag.name)
    facility.set_meta("diamond_case_zone_path", zones["diamond_case"].get_path())
    facility.set_meta("diamond_pickup_zone_path", zones["pickup_bag"].get_path())
    facility.set_meta("diamond_zone_paths", _zone_paths(zones))
    facility.set_meta("diamond_bag_status", "sealed")
    return {
        "facility": facility,
        "building": building,
        "zones": zones,
        "bag": bag,
    }


static func _zone_paths(zones: Dictionary) -> Dictionary:
    var result := {}
    for key in zones:
        var zone: Area3D = zones[key]
        result[str(key)] = zone.name
    return result


static func _material(color: Color, metallic: float, roughness: float, emissive := false) -> StandardMaterial3D:
    var material := StandardMaterial3D.new()
    material.albedo_color = color
    material.metallic = metallic
    material.roughness = roughness
    if emissive:
        material.emission_enabled = true
        material.emission = color
        material.emission_energy_multiplier = 1.45
    return material


static func _visual_box(parent: Node, name: String, local_position: Vector3,
        size: Vector3, color: Color, metallic := 0.0, roughness := 0.8,
        emissive := false) -> MeshInstance3D:
    var visual := MeshInstance3D.new()
    visual.name = name
    var mesh := BoxMesh.new()
    mesh.size = size
    visual.mesh = mesh
    visual.position = local_position
    visual.material_override = _material(color, metallic, roughness, emissive)
    visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    parent.add_child(visual)
    return visual


static func _collision_box(parent: Node, name: String, local_position: Vector3,
        size: Vector3) -> StaticBody3D:
    var body := StaticBody3D.new()
    body.name = name
    body.position = local_position
    body.collision_layer = 1
    body.collision_mask = 0
    var shape := CollisionShape3D.new()
    var box := BoxShape3D.new()
    box.size = size
    shape.shape = box
    body.add_child(shape)
    parent.add_child(body)
    return body


static func _fence_segment(parent: Node, name: String, local_position: Vector3,
        length: float, along_x: bool) -> void:
    var size := Vector3(length, 2.35, 0.22) if along_x else Vector3(0.22, 2.35, length)
    _visual_box(parent, name + "_DarkFrame", local_position, size,
        Color("#27323A"), 0.82, 0.36)
    var rail_y := local_position.y
    for offset in range(1, 9):
        var t := float(offset) / 9.0
        var post_pos := local_position + (Vector3((t - 0.5) * length, 0.0, 0.0) if along_x
            else Vector3(0.0, 0.0, (t - 0.5) * length))
        _visual_box(parent, name + "_VerticalSlat_%02d" % offset,
            post_pos, Vector3(0.055, 2.25, 0.16) if along_x else Vector3(0.16, 2.25, 0.055),
            Color("#7C8588"), 0.9, 0.28)
    _collision_box(parent, name + "_Collision", local_position, size)


static func _build_perimeter(parent: Node) -> void:
    # Full perimeter with a wide northern vehicle entrance and no placeholder wall cubes.
    var y := 1.2
    _fence_segment(parent, "NorthFenceWest", Vector3(-35.0, y, -52.0), 54.0, true)
    _fence_segment(parent, "NorthFenceEast", Vector3(35.0, y, -52.0), 54.0, true)
    _fence_segment(parent, "SouthFence", Vector3(0.0, y, 52.0), 124.0, true)
    _fence_segment(parent, "WestFence", Vector3(-62.0, y, 0.0), 104.0, false)
    _fence_segment(parent, "EastFence", Vector3(62.0, y, 0.0), 104.0, false)

    for x in [-62.0, -35.0, -8.0, 8.0, 35.0, 62.0]:
        _visual_box(parent, "PerimeterGoldCap_%d" % int(x),
            Vector3(x, 2.47, -52.0), Vector3(0.55, 0.10, 0.42), GOLD, 0.88, 0.24, true)
    for x in [-8.0, 8.0]:
        _visual_box(parent, "GateMonolith_%d" % int(x),
            Vector3(x, 2.25, -52.0), Vector3(0.72, 4.5, 0.82), GRAPHITE, 0.72, 0.34)
        _visual_box(parent, "GateMonolithGold_%d" % int(x),
            Vector3(x, 4.58, -52.0), Vector3(0.88, 0.16, 0.98), GOLD, 0.85, 0.24, true)
    _visual_box(parent, "SlidingGateWest", Vector3(-3.2, 1.15, -52.0),
        Vector3(5.8, 2.2, 0.18), Color("#414D55"), 0.86, 0.32)
    _visual_box(parent, "SlidingGateEast", Vector3(3.2, 1.15, -52.0),
        Vector3(5.8, 2.2, 0.18), Color("#414D55"), 0.86, 0.32)
    _visual_box(parent, "VehicleInspectionLane", Vector3(0.0, 0.03, -42.0),
        Vector3(13.0, 0.06, 19.0), Color("#303942"), 0.28, 0.86)
    for x in [-5.2, -2.6, 0.0, 2.6, 5.2]:
        _visual_box(parent, "InspectionLaneReflector_%d" % int(x * 10),
            Vector3(x, 0.08, -42.0), Vector3(0.10, 0.035, 17.0),
            GOLD_LIGHT, 0.32, 0.45, true)


static func _build_building_collision(parent: Node) -> void:
    # The CC0 building is visual architecture; segmented collision leaves a real doorway.
    _collision_box(parent, "FacilityNorthWallWest", Vector3(-14.5, 6.4, -21.2),
        Vector3(21.0, 12.8, 0.55))
    _collision_box(parent, "FacilityNorthWallEast", Vector3(14.5, 6.4, -21.2),
        Vector3(21.0, 12.8, 0.55))
    _collision_box(parent, "FacilitySouthWall", Vector3(0.0, 6.4, 21.2),
        Vector3(50.0, 12.8, 0.55))
    _collision_box(parent, "FacilityWestWall", Vector3(-24.8, 6.4, 0.0),
        Vector3(0.55, 12.8, 43.0))
    _collision_box(parent, "FacilityEastWall", Vector3(24.8, 6.4, 0.0),
        Vector3(0.55, 12.8, 43.0))
    _visual_box(parent, "FacilityEntranceGoldThreshold", Vector3(0.0, 0.045, -20.8),
        Vector3(8.0, 0.09, 1.2), GOLD, 0.86, 0.22, true)


static func _build_checkpoint(parent: Node) -> void:
    _visual_box(parent, "SecurityCheckpointBase", Vector3(10.5, 1.4, -48.0),
        Vector3(6.0, 2.8, 5.0), GRAPHITE, 0.48, 0.55)
    _visual_box(parent, "SecurityCheckpointGlass", Vector3(10.5, 3.0, -48.0),
        Vector3(5.7, 1.0, 4.7), GLASS, 0.54, 0.18)
    _visual_box(parent, "CheckpointRoof", Vector3(10.5, 3.65, -48.0),
        Vector3(6.4, 0.22, 5.3), Color("#222C34"), 0.76, 0.28)
    for x in [8.0, 13.0]:
        _visual_box(parent, "CheckpointGoldTrim_%d" % int(x),
            Vector3(x, 3.55, -48.0), Vector3(0.08, 0.06, 5.1),
            GOLD, 0.9, 0.22, true)
    var sign := Label3D.new()
    sign.name = "CheckpointSign"
    sign.text = "SECURITY • ACCESS CONTROL"
    sign.position = Vector3(10.5, 4.15, -50.6)
    sign.font_size = 26
    sign.outline_size = 5
    sign.modulate = GOLD_LIGHT
    sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    parent.add_child(sign)


static func _build_camera_network(world: Node3D, parent: Node) -> void:
    var camera_positions: Array[Vector3] = [
        Vector3(-58.0, 0.0, -49.0), Vector3(58.0, 0.0, -49.0),
        Vector3(-58.0, 0.0, 49.0), Vector3(58.0, 0.0, 49.0),
        Vector3(-28.0, 0.0, -28.0), Vector3(28.0, 0.0, 28.0),
    ]
    for i in range(camera_positions.size()):
        var position: Vector3 = FACILITY_CENTER + camera_positions[i]
        var camera: Node3D = world.call(
            "_add_city_asset",
            "generated/urban/cctv_security_pole.glb",
            position,
            0.0,
            0.82
        )
        if is_instance_valid(camera):
            camera.name = "DiamondSecurityCamera_%02d" % (i + 1)
            camera.add_to_group("wise_city_diamond_facility_cameras")
            camera.set_meta("camera_index", i + 1)
            camera.set_meta("security_authority", "v96_event_state")
            var status_led := OmniLight3D.new()
            status_led.name = "CameraStatusLED"
            status_led.position = Vector3(0.0, 3.2, 0.0)
            status_led.light_color = Color("#E44B48")
            status_led.light_energy = 0.42
            status_led.omni_range = 4.2
            camera.add_child(status_led)


static func _build_guard_patrols(parent: Node) -> void:
    var patrols := [
        {"id":"north_gate_west","route":[Vector3(-5.0,0.0,-47.0),Vector3(5.0,0.0,-47.0),Vector3(5.0,0.0,-37.0),Vector3(-5.0,0.0,-37.0)],"speed":1.25,"sight":23.0},
        {"id":"west_perimeter","route":[Vector3(-50.0,0.0,-35.0),Vector3(-50.0,0.0,32.0),Vector3(-38.0,0.0,45.0),Vector3(-38.0,0.0,-38.0)],"speed":1.18,"sight":24.0},
        {"id":"east_perimeter","route":[Vector3(50.0,0.0,-35.0),Vector3(50.0,0.0,32.0),Vector3(38.0,0.0,45.0),Vector3(38.0,0.0,-38.0)],"speed":1.18,"sight":24.0},
        {"id":"security_room","route":[Vector3(-21.0,0.0,-17.0),Vector3(-13.0,0.0,-17.0),Vector3(-13.0,0.0,-10.0),Vector3(-21.0,0.0,-10.0)],"speed":1.05,"sight":18.0},
        {"id":"operations_room","route":[Vector3(-7.0,0.0,2.0),Vector3(17.0,0.0,2.0),Vector3(17.0,0.0,8.0),Vector3(-7.0,0.0,8.0)],"speed":1.0,"sight":18.0},
        {"id":"vault_approach","route":[Vector3(-7.0,0.0,14.0),Vector3(7.0,0.0,14.0),Vector3(7.0,0.0,18.0),Vector3(-7.0,0.0,18.0)],"speed":0.95,"sight":16.0},
    ]
    for patrol in patrols:
        var guard: Node3D = DIAMOND_GUARD_SCRIPT.new()
        guard.name = "DiamondGuard_" + str(patrol["id"])
        guard.set_meta("server_alarm_authority", "v96")
        parent.add_child(guard)
        guard.call("configure", str(patrol["id"]), patrol["route"],
            float(patrol["speed"]), float(patrol["sight"]), 58.0)


static func _build_luxury_signage(parent: Node) -> void:
    _visual_box(parent, "DiamondFacilityCanopy", Vector3(0.0, 8.2, -25.0),
        Vector3(17.0, 0.65, 3.0), GRAPHITE, 0.78, 0.28)
    _visual_box(parent, "DiamondFacilityGoldCanopyLine", Vector3(0.0, 7.82, -26.58),
        Vector3(16.5, 0.10, 0.12), GOLD, 0.9, 0.22, true)
    var sign := Label3D.new()
    sign.name = "WISEInternationalSecuritySign"
    sign.text = "WISE INTERNATIONAL SECURITY"
    sign.position = Vector3(0.0, 11.2, -24.9)
    sign.font_size = 58
    sign.outline_size = 10
    sign.modulate = GOLD_LIGHT
    sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    parent.add_child(sign)
    var arabic := Label3D.new()
    arabic.name = "WISEInternationalSecurityArabicSign"
    arabic.text = "منشأة وايز للأمن الدولي"
    arabic.position = Vector3(0.0, 9.8, -25.0)
    arabic.font_size = 44
    arabic.outline_size = 8
    arabic.modulate = Color("#F5F1E8")
    arabic.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    parent.add_child(arabic)


static func _build_console(parent: Node, name: String, position: Vector3,
        title: String, screen_color: Color) -> void:
    _visual_box(parent, name + "_Desk", position + Vector3(0.0, 0.48, 0.0),
        Vector3(2.4, 0.14, 1.0), GRAPHITE, 0.7, 0.32)
    _visual_box(parent, name + "_Base", position + Vector3(0.0, 0.23, 0.0),
        Vector3(0.22, 0.48, 0.22), Color("#687177"), 0.82, 0.28)
    _visual_box(parent, name + "_MonitorFrame", position + Vector3(0.0, 1.28, -0.22),
        Vector3(1.45, 1.0, 0.16), Color("#080D12"), 0.62, 0.22)
    _visual_box(parent, name + "_MonitorScreen", position + Vector3(0.0, 1.28, -0.12),
        Vector3(1.24, 0.78, 0.035), screen_color, 0.18, 0.24, true)
    var label := Label3D.new()
    label.name = name + "_Label"
    label.text = title
    label.position = position + Vector3(0.0, 2.05, -0.2)
    label.font_size = 27
    label.outline_size = 5
    label.modulate = GOLD_LIGHT
    label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    parent.add_child(label)


static func _build_alarm_beacon(parent: Node) -> void:
    var orb := MeshInstance3D.new()
    orb.name = "FacilityAlarmStatusOrb"
    var mesh := SphereMesh.new()
    mesh.radius = 0.28
    mesh.height = 0.56
    mesh.radial_segments = 20
    mesh.rings = 10
    orb.mesh = mesh
    orb.position = Vector3(0.0, 8.8, -12.0)
    orb.material_override = _material(Color("#2EAD72"), 0.2, 0.18, true)
    parent.add_child(orb)
    var lamp := OmniLight3D.new()
    lamp.name = "FacilityAlarmStatusLight"
    lamp.position = orb.position
    lamp.light_color = Color("#2EAD72")
    lamp.light_energy = 1.1
    lamp.omni_range = 14.0
    parent.add_child(lamp)


static func _build_control_rooms(parent: Node) -> void:
    _build_console(parent, "SecurityOperationsTerminal", Vector3(-19.0, 0.0, -17.0),
        "SECURITY NETWORK", Color("#103D42"))
    _build_console(parent, "DiamondAdministrationConsole", Vector3(-7.0, 0.0, 3.0),
        "ADMIN • VAULT CODE", Color("#153F4D"))
    _build_console(parent, "LaserControlPanel", Vector3(18.0, 0.0, 3.0),
        "LASER GRID CONTROL", Color("#54202A"))
    _build_console(parent, "DiamondVaultKeypad", Vector3(0.0, 0.0, 16.0),
        "VAULT ACCESS", Color("#4A381B"))
    _visual_box(parent, "DiamondVaultDoor", Vector3(0.0, 2.0, 18.5),
        Vector3(7.0, 4.0, 0.55), Color("#303A42"), 0.91, 0.23)
    _visual_box(parent, "DiamondVaultDoorGoldRim", Vector3(0.0, 2.0, 18.18),
        Vector3(7.25, 4.25, 0.10), GOLD, 0.92, 0.2, true)
    _visual_box(parent, "DiamondVaultDoorWheel", Vector3(0.0, 2.0, 17.98),
        Vector3(1.2, 1.2, 0.12), Color("#9DA7AC"), 0.95, 0.22)
    for z in [15.0, 19.0, 23.0]:
        var local_z: float = float(z) - 7.0
        _visual_box(parent, "LaserEmitter_%d" % int(z),
            Vector3(-9.0, 1.3, local_z), Vector3(0.28, 2.6, 0.28),
            Color("#7B252E"), 0.74, 0.25, true)
        _visual_box(parent, "LaserReceiver_%d" % int(z),
            Vector3(9.0, 1.3, local_z), Vector3(0.28, 2.6, 0.28),
            Color("#7B252E"), 0.74, 0.25, true)
        var beam := _visual_box(parent, "LaserBeam_%d" % int(z),
            Vector3(0.0, 1.3, local_z), Vector3(18.0, 0.055, 0.055),
            Color("#F04450"), 0.1, 0.16, true)
        beam.add_to_group("wise_city_diamond_laser_beams")
        beam.set_meta("laser_index", int(z))


static func _make_zone(parent: Node, key: String, title: String,
        world_position: Vector3, detection_radius := 3.6) -> Area3D:
    var zone := INTERACTION_ZONE_CATALOG.make_custom_zone(
        parent, "Diamond_" + key, title, "diamond_" + key, GOLD,
        "", 0, "", world_position, {"event_key": "diamond_facility", "interaction_key": key}, "D"
    )
    if is_instance_valid(zone):
        zone.set("detection_radius", detection_radius)
        var collision := zone.get_node_or_null("CollisionShape3D") as CollisionShape3D
        if is_instance_valid(collision):
            var sphere := SphereShape3D.new()
            sphere.radius = detection_radius
            collision.shape = sphere
    return zone


static func _build_interaction_zones(parent: Node) -> Dictionary:
    var zones := {
        "front_gate": _make_zone(parent, "front_gate", "بوابة المنشأة • بطاقة الوصول", FACILITY_CENTER + Vector3(0.0, 0.0, -55.0), 4.5),
        "security_terminal": _make_zone(parent, "security_terminal", "غرفة التحكم • تعطيل الكاميرات", FACILITY_CENTER + Vector3(-19.0, 0.0, -17.0)),
        "admin_console": _make_zone(parent, "admin_console", "مكتب الإدارة • رمز الخزنة", FACILITY_CENTER + Vector3(-7.0, 0.0, 3.0)),
        "laser_panel": _make_zone(parent, "laser_panel", "لوحة شبكة الليزر", FACILITY_CENTER + Vector3(18.0, 0.0, 3.0)),
        "vault_keypad": _make_zone(parent, "vault_keypad", "لوحة فتح خزنة الألماس", FACILITY_CENTER + Vector3(0.0, 0.0, 16.0)),
        "diamond_case": _make_zone(parent, "diamond_case", "حقيبة الشحنة المؤمنة", FACILITY_CENTER + Vector3(12.0, 0.0, 16.0)),
        "pickup_bag": _make_zone(parent, "pickup_bag", "التقاط حقيبة الألماس الساقطة", FACILITY_CENTER + Vector3(12.0, 0.0, 16.0)),
        "extraction_primary": _make_zone(parent, "extraction_primary", "المخرج الشرقي • نقطة الاستخراج", FACILITY_CENTER + Vector3(120.0, 0.0, 0.0), 4.8),
        "extraction_secondary": _make_zone(parent, "extraction_secondary", "المخرج الغربي • نقطة الاستخراج", FACILITY_CENTER + Vector3(-120.0, 0.0, 0.0), 4.8),
    }
    # Case and dropped-bag interactions appear only after the server reports
    # that the one shared shipment is actually available at the relevant state.
    for key in ["diamond_case", "pickup_bag"]:
        var zone: Area3D = zones[key]
        zone.visible = false
        zone.monitoring = false
    return zones


static func _build_diamond_case(parent: Node, zones: Dictionary) -> Node3D:
    var case := Node3D.new()
    case.name = "SingleServerDiamondShipmentCase"
    case.position = Vector3(12.0, 0.0, 16.0)
    case.visible = false
    case.set_meta("shipment_id_scope", "one_per_server_event_occurrence")
    case.set_meta("server_authority", "v96")
    parent.add_child(case)

    var body := MeshInstance3D.new()
    body.name = "ReinforcedSecurityCase"
    var body_mesh := BoxMesh.new()
    body_mesh.size = Vector3(1.05, 0.62, 0.72)
    body.mesh = body_mesh
    body.position.y = 0.48
    body.material_override = _material(Color("#26313B"), 0.9, 0.22)
    case.add_child(body)

    var lid := MeshInstance3D.new()
    lid.name = "TitaniumCaseTop"
    var lid_mesh := BoxMesh.new()
    lid_mesh.size = Vector3(1.08, 0.10, 0.75)
    lid.mesh = lid_mesh
    lid.position.y = 0.81
    lid.material_override = _material(Color("#46535D"), 0.88, 0.18)
    case.add_child(lid)

    for x in [-0.39, 0.39]:
        var latch := MeshInstance3D.new()
        latch.name = "SecurityLatch"
        var latch_mesh := BoxMesh.new()
        latch_mesh.size = Vector3(0.12, 0.18, 0.08)
        latch.mesh = latch_mesh
        latch.position = Vector3(x, 0.74, -0.39)
        latch.material_override = _material(GOLD, 0.92, 0.18, true)
        case.add_child(latch)

    var label := Label3D.new()
    label.name = "ShipmentIDLabel"
    label.text = "WISE • SECURE CARGO"
    label.position = Vector3(0.0, 1.2, 0.0)
    label.font_size = 24
    label.outline_size = 5
    label.modulate = GOLD_LIGHT
    label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    case.add_child(label)

    zones["diamond_case"].monitoring = false
    zones["pickup_bag"].monitoring = false
    return case


static func set_facility_state(facility: Node, facility_payload: Dictionary, bag_payload: Dictionary) -> void:
    if not is_instance_valid(facility):
        return
    set_bag_state(facility, bag_payload)
    var alarm := clampi(int(facility_payload.get("alarm_level", 0)), 0, 3)
    var colors := [Color("#2EAD72"), Color("#E7C85A"), Color("#E68B3F"), Color("#E44B48")]
    var current_color: Color = colors[alarm]
    var orb := facility.get_node_or_null("FacilityAlarmStatusOrb") as MeshInstance3D
    var lamp := facility.get_node_or_null("FacilityAlarmStatusLight") as OmniLight3D
    if is_instance_valid(orb):
        orb.material_override = _material(current_color, 0.2, 0.18, true)
    if is_instance_valid(lamp):
        lamp.light_color = current_color
        lamp.light_energy = 0.75 + float(alarm) * 0.32
    var laser_disabled := bool(facility_payload.get("laser_disabled", false))
    for beam in facility.get_tree().get_nodes_in_group("wise_city_diamond_laser_beams"):
        if is_instance_valid(beam):
            beam.visible = not laser_disabled
    var disabled_until := int(facility_payload.get("cameras_disabled_until", 0))
    var cameras_disabled := int(Time.get_unix_time_from_system()) < disabled_until
    for camera in facility.get_tree().get_nodes_in_group("wise_city_diamond_facility_cameras"):
        if not is_instance_valid(camera):
            continue
        var led := camera.get_node_or_null("CameraStatusLED") as OmniLight3D
        if is_instance_valid(led):
            led.visible = not cameras_disabled
            led.light_color = current_color
            led.light_energy = 0.42 + float(alarm) * 0.18


static func set_bag_state(facility: Node, bag_payload: Dictionary) -> void:
    if not is_instance_valid(facility):
        return
    var zone_paths: Dictionary = facility.get_meta("diamond_zone_paths", {})
    var bag_path := NodePath(str(facility.get_meta("diamond_bag_visual_path", "")))
    var case: Node3D = facility.get_node_or_null(bag_path) as Node3D
    if not is_instance_valid(case):
        return
    var status := str(bag_payload.get("status", "sealed"))
    var is_world_item := status in ["available", "carried", "dropped"]
    case.visible = is_world_item
    if is_world_item:
        case.global_position = Vector3(float(bag_payload.get("x", FACILITY_CENTER.x + 12.0)),
            float(bag_payload.get("y", 0.0)), float(bag_payload.get("z", FACILITY_CENTER.z + 16.0)))
    var case_zone := facility.get_node_or_null(NodePath(str(zone_paths.get("diamond_case", "")))) as Area3D
    var pickup_zone := facility.get_node_or_null(NodePath(str(zone_paths.get("pickup_bag", "")))) as Area3D
    if is_instance_valid(case_zone):
        case_zone.global_position = case.global_position
    if is_instance_valid(pickup_zone):
        pickup_zone.global_position = case.global_position
    _set_zone_active(case_zone, status == "available")
    _set_zone_active(pickup_zone, status == "dropped")
    facility.set_meta("diamond_bag_status", status)


static func _set_zone_active(zone: Area3D, enabled: bool) -> void:
    if not is_instance_valid(zone):
        return
    if enabled:
        zone.visible = true
        zone.monitoring = true
        var player := zone.get_tree().get_first_node_in_group("local_player") as Node3D
        if is_instance_valid(player) and zone.global_position.distance_to(player.global_position) <= float(zone.get("detection_radius")):
            InteractionZones.zone_entered(zone)
    else:
        if zone.monitoring:
            InteractionZones.zone_exited(zone)
        zone.monitoring = false
        zone.visible = false
