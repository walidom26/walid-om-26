extends RefCounted
## Original WISE CITY RP detention architecture.
## Geometry is collision-backed; custody authority and timers remain server-side.

const WALL := Color(0.22, 0.27, 0.31)
const CONCRETE := Color(0.39, 0.43, 0.46)
const DARK := Color(0.075, 0.105, 0.13)
const STEEL := Color(0.31, 0.39, 0.44)
const GLASS := Color(0.12, 0.28, 0.34, 0.82)
const BLUE := Color(0.08, 0.34, 0.48)
const GOLD := Color(0.68, 0.49, 0.19)
const FLOOR_HEIGHT := 4.25

static func build_police(root: Node3D, offset: Vector3) -> void:
    # A separate 20-cell correctional complex attached to the rear service court.
    var center := Vector3(42.0, 0.0, -45.0)
    _compound_perimeter(root, offset, center, 30.0, 31.0, "PolicePrison", BLUE)
    _block_shell(root, offset, center, "PolicePrison", 2, 44.0, 31.0, BLUE)
    _cell_levels(root, offset, center, "PolicePrison", 2, 10, BLUE)
    _intake_and_services(root, offset, center, "PolicePrison", BLUE, false)
    _exercise_yard(root, offset, center + Vector3(0.0, 0.0, -24.0), "PolicePrison", BLUE)
    _gatehouse(root, offset, center + Vector3(0.0, 0.0, 29.0), "PolicePrison", BLUE)
    _label(root, offset + center + Vector3(0.0, 9.3, 15.0), "WISE CITY POLICE DETENTION | 20 CELLS", 26, Color(0.82, 0.92, 0.98))

static func build_guard(root: Node3D, offset: Vector3) -> void:
    # Two independent 40-cell high-security prisons on the Guard's remote island site.
    var civilian := Vector3(-32.0, 0.0, -48.0)
    var government := Vector3(32.0, 0.0, -48.0)
    _compound_perimeter(root, offset, civilian, 28.0, 31.0, "GuardCivilianPrison", GOLD)
    _block_shell(root, offset, civilian, "GuardCivilianPrison", 4, 43.0, 30.0, GOLD)
    _cell_levels(root, offset, civilian, "GuardCivilianPrison", 4, 10, GOLD)
    _intake_and_services(root, offset, civilian, "GuardCivilianPrison", GOLD, true)
    _exercise_yard(root, offset, civilian + Vector3(0.0, 0.0, -23.0), "GuardCivilianPrison", GOLD)
    _gatehouse(root, offset, civilian + Vector3(0.0, 0.0, 29.0), "GuardCivilianPrison", GOLD)

    _compound_perimeter(root, offset, government, 28.0, 31.0, "GuardGovernmentPrison", Color(0.54, 0.28, 0.22))
    _block_shell(root, offset, government, "GuardGovernmentPrison", 4, 43.0, 30.0, Color(0.54, 0.28, 0.22))
    _cell_levels(root, offset, government, "GuardGovernmentPrison", 4, 10, Color(0.54, 0.28, 0.22))
    _intake_and_services(root, offset, government, "GuardGovernmentPrison", Color(0.54, 0.28, 0.22), true)
    _exercise_yard(root, offset, government + Vector3(0.0, 0.0, -23.0), "GuardGovernmentPrison", Color(0.54, 0.28, 0.22))
    _gatehouse(root, offset, government + Vector3(0.0, 0.0, 29.0), "GuardGovernmentPrison", Color(0.54, 0.28, 0.22))

    _security_control(root, offset, Vector3(0.0, 0.0, -17.0), "GuardPrisonCommand")
    _label(root, offset + civilian + Vector3(0.0, 18.0, 15.0), "GUARD CIVILIAN DETENTION | 40 CELLS", 23, Color(0.98, 0.87, 0.59))
    _label(root, offset + government + Vector3(0.0, 18.0, 15.0), "GUARD GOVERNMENT DETENTION | 40 CELLS", 23, Color(0.98, 0.80, 0.68))

static func _compound_perimeter(root: Node3D, offset: Vector3, center: Vector3, half_width: float, half_depth: float, prefix: String, accent: Color) -> void:
    var y := center.y + 2.2
    _box(root, prefix + "_PerimeterWest", offset + center + Vector3(-half_width, y, 0), Vector3(0.7, 4.4, half_depth * 2.0), DARK, true, 0.62)
    _box(root, prefix + "_PerimeterEast", offset + center + Vector3(half_width, y, 0), Vector3(0.7, 4.4, half_depth * 2.0), DARK, true, 0.62)
    _box(root, prefix + "_PerimeterRear", offset + center + Vector3(0, y, -half_depth), Vector3(half_width * 2.0, 4.4, 0.7), DARK, true, 0.62)
    # Front wall has a deliberate vehicle/pedestrian gate opening.
    _box(root, prefix + "_PerimeterFrontLeft", offset + center + Vector3(-half_width * 0.56, y, half_depth), Vector3(half_width * 0.88, 4.4, 0.7), DARK, true, 0.62)
    _box(root, prefix + "_PerimeterFrontRight", offset + center + Vector3(half_width * 0.56, y, half_depth), Vector3(half_width * 0.88, 4.4, 0.7), DARK, true, 0.62)
    for side in [-1.0, 1.0]:
        for depth in [-1.0, 1.0]:
            var tower_pos := center + Vector3(side * (half_width - 1.5), 4.4, depth * (half_depth - 1.5))
            _box(root, prefix + "_WatchTowerBase", offset + tower_pos, Vector3(3.8, 8.8, 3.8), CONCRETE, true, 0.18)
            _box(root, prefix + "_WatchTowerCabin", offset + tower_pos + Vector3(0, 5.2, 0), Vector3(3.2, 2.6, 3.2), GLASS, false, 0.38)
            _box(root, prefix + "_WatchTowerRoof", offset + tower_pos + Vector3(0, 6.7, 0), Vector3(4.0, 0.25, 4.0), accent, false, 0.55)
            _box(root, prefix + "_SearchLight", offset + tower_pos + Vector3(0, 7.0, 1.9), Vector3(0.7, 0.45, 0.45), Color(0.93, 0.91, 0.72), false, 0.12)
    _box(root, prefix + "_FenceCoping", offset + center + Vector3(0, 4.5, -half_depth), Vector3(half_width * 2.0, 0.22, 1.0), accent, false, 0.52)

static func _block_shell(root: Node3D, offset: Vector3, center: Vector3, prefix: String, floors: int, width: float, depth: float, accent: Color) -> void:
    for floor_index in range(floors):
        var y := float(floor_index) * FLOOR_HEIGHT
        _box(root, prefix + "_Floor_%d" % floor_index, offset + center + Vector3(0, y, 0), Vector3(width, 0.28, depth), CONCRETE, true, 0.08)
        _box(root, prefix + "_BackWall_%d" % floor_index, offset + center + Vector3(0, y + 2.0, -depth * 0.5), Vector3(width, 4.0, 0.35), WALL, true, 0.12)
        _box(root, prefix + "_FrontWallLeft_%d" % floor_index, offset + center + Vector3(-width * 0.295, y + 2.0, depth * 0.5), Vector3(width * 0.41, 4.0, 0.35), WALL, true, 0.12)
        _box(root, prefix + "_FrontWallRight_%d" % floor_index, offset + center + Vector3(width * 0.295, y + 2.0, depth * 0.5), Vector3(width * 0.41, 4.0, 0.35), WALL, true, 0.12)
        _box(root, prefix + "_FrontDoorLintel_%d" % floor_index, offset + center + Vector3(0, y + 3.88, depth * 0.5), Vector3(8.0, 0.24, 0.35), accent, false, 0.52)
        _box(root, prefix + "_WestWall_%d" % floor_index, offset + center + Vector3(-width * 0.5, y + 2.0, 0), Vector3(0.35, 4.0, depth), WALL, true, 0.12)
        _box(root, prefix + "_EastWall_%d" % floor_index, offset + center + Vector3(width * 0.5, y + 2.0, 0), Vector3(0.35, 4.0, depth), WALL, true, 0.12)
        _box(root, prefix + "_CorridorFloorStripe_%d" % floor_index, offset + center + Vector3(0, y + 0.025, 0), Vector3(2.2, 0.04, depth - 1.0), accent, false, 0.12)
        _label(root, offset + center + Vector3(0, y + 3.25, depth * 0.5 - 1.0), "جناح الزنزانات | الطابق %d" % (floor_index + 1), 17, Color(0.91, 0.93, 0.94))
        for x in [-4.0, 4.0]:
            _box(root, prefix + "_CeilingLight_%d" % floor_index, offset + center + Vector3(x, y + 3.78, 0), Vector3(2.0, 0.12, 0.55), Color(0.84, 0.88, 0.91), false, 0.05)
        # Stairs are solid, walkable collision geometry connecting each level.
        for step in range(8):
            _box(root, prefix + "_Stair_%d_%d" % [floor_index, step], offset + center + Vector3(width * 0.39, y + 0.22 + step * 0.23, -depth * 0.38 + step * 0.48), Vector3(2.8, 0.35 + step * 0.42, 0.55), DARK, true, 0.2)
    _box(root, prefix + "_Roof", offset + center + Vector3(0, floors * FLOOR_HEIGHT + 0.2, 0), Vector3(width + 1.0, 0.45, depth + 1.0), DARK, true, 0.35)
    _box(root, prefix + "_RoofAccent", offset + center + Vector3(0, floors * FLOOR_HEIGHT + 0.48, 0), Vector3(width + 1.2, 0.12, 1.2), accent, false, 0.45)

static func _cell_levels(root: Node3D, offset: Vector3, center: Vector3, prefix: String, floors: int, cells_per_floor: int, accent: Color) -> void:
    for floor_index in range(floors):
        var floor_y := float(floor_index) * FLOOR_HEIGHT
        for side in [-1.0, 1.0]:
            for cell_index in range(int(cells_per_floor / 2)):
                var z := -8.0 + float(cell_index) * 4.0
                var cell_center := center + Vector3(side * 13.0, floor_y, z)
                var cell_number := int((side + 1.0) * 2.5) * 5 + cell_index + 1
                var cell_name := "%s_Cell_%d_%d" % [prefix, floor_index + 1, cell_number]
                # One static body per cell keeps mobile physics overhead controlled.
                var cell_body := StaticBody3D.new()
                cell_body.name = cell_name
                if prefix.begins_with("Guard"):
                    cell_body.add_to_group("guard_detention_complex")
                    cell_body.add_to_group("guard_detention_cells")
                    cell_body.add_to_group("guard_civilian_prison_cells" if prefix == "GuardCivilianPrison" else "guard_government_prison_cells")
                else:
                    cell_body.add_to_group("police_detention_complex")
                    cell_body.add_to_group("police_detention_cells")
                cell_body.position = offset + cell_center
                root.add_child(cell_body)
                _cell_box(cell_body, "Floor", Vector3(0, 0.10, 0), Vector3(6.4, 0.2, 3.7), Color(0.31, 0.35, 0.38), true, 0.02)
                _cell_box(cell_body, "Rear", Vector3(side * 3.2, 1.95, 0), Vector3(0.22, 3.7, 3.7), WALL, true, 0.08)
                _cell_box(cell_body, "SideA", Vector3(0, 1.95, -1.85), Vector3(6.4, 3.7, 0.18), WALL, true, 0.08)
                _cell_box(cell_body, "SideB", Vector3(0, 1.95, 1.85), Vector3(6.4, 3.7, 0.18), WALL, true, 0.08)
                for bar_index in range(9):
                    if bar_index == 4:
                        continue
                    var bar_z := -1.62 + float(bar_index) * 0.405
                    _cell_box(cell_body, "Bar_%d" % bar_index, Vector3(side * -3.2, 1.85, bar_z), Vector3(0.12, 3.35, 0.12), STEEL, true, 0.78)
                _cell_box(cell_body, "GateLintel", Vector3(side * -3.2, 3.72, 0), Vector3(0.18, 0.22, 3.7), accent, false, 0.62)
                _cell_box(cell_body, "Bed", Vector3(side * 1.4, 0.55, -0.75), Vector3(2.5, 0.45, 1.15), STEEL, false, 0.32)
                _cell_box(cell_body, "Bench", Vector3(side * 1.4, 0.42, 0.95), Vector3(2.1, 0.36, 0.55), DARK, false, 0.42)
                _cell_box(cell_body, "Sanitary", Vector3(side * -1.5, 0.32, 1.15), Vector3(0.7, 0.55, 0.75), Color(0.72, 0.76, 0.77), false, 0.08)
                _cell_box(cell_body, "Camera", Vector3(0, 3.35, -1.45), Vector3(0.42, 0.22, 0.28), DARK, false, 0.7)

static func _cell_box(parent: Node3D, node_name: String, local_pos: Vector3, size: Vector3, color: Color, collision: bool, metallic: float) -> void:
    var mesh_instance := MeshInstance3D.new()
    mesh_instance.name = node_name
    var mesh := BoxMesh.new()
    mesh.size = size
    mesh_instance.mesh = mesh
    var material := StandardMaterial3D.new()
    material.albedo_color = color
    material.metallic = metallic
    material.roughness = 0.48
    mesh_instance.material_override = material
    mesh_instance.position = local_pos
    parent.add_child(mesh_instance)
    if collision:
        var collision_shape := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = size
        collision_shape.shape = shape
        collision_shape.position = local_pos
        parent.add_child(collision_shape)

static func _intake_and_services(root: Node3D, offset: Vector3, center: Vector3, prefix: String, accent: Color, high_security: bool) -> void:
    var front_z := 14.0
    _box(root, prefix + "_BookingDesk", offset + center + Vector3(0, 1.0, front_z), Vector3(10.0, 1.5, 2.0), DARK, false, 0.35)
    _label(root, offset + center + Vector3(0, 3.1, front_z + 1.8), "الاستقبال والتسجيل والتفتيش", 18, Color(0.95, 0.92, 0.82))
    for i in range(4):
        var x := -15.0 + float(i) * 10.0
        _box(root, prefix + "_SearchBay_%d" % i, offset + center + Vector3(x, 1.1, 9.5), Vector3(3.4, 2.2, 3.2), Color(0.28, 0.33, 0.37), true, 0.18)
        _box(root, prefix + "_Scanner_%d" % i, offset + center + Vector3(x, 2.35, 9.5), Vector3(2.4, 0.12, 1.5), accent, false, 0.5)
    _label(root, offset + center + Vector3(-14.0, 3.2, 4.5), "الفحص الطبي", 17, Color(0.85, 0.94, 0.90))
    _label(root, offset + center + Vector3(14.0, 3.2, 4.5), "الزيارات والتحقق", 17, Color(0.89, 0.91, 0.96))
    for i in range(3):
        _box(root, prefix + "_MedicalBed_%d" % i, offset + center + Vector3(-15.0 + i * 2.5, 0.45, 2.0), Vector3(2.0, 0.55, 3.2), Color(0.76, 0.82, 0.84), false, 0.05)
        _box(root, prefix + "_VisitPartition_%d" % i, offset + center + Vector3(10.0 + i * 3.0, 1.6, 2.0), Vector3(0.14, 3.2, 4.5), GLASS, false, 0.25)
    _security_control(root, offset, center + Vector3(0, 0, -13.0), prefix + "_Control")
    if high_security:
        _box(root, prefix + "_AirlockOuter", offset + center + Vector3(0, 1.8, 17.0), Vector3(12.0, 3.6, 0.35), DARK, true, 0.65)
        _box(root, prefix + "_AirlockInner", offset + center + Vector3(0, 1.8, 20.5), Vector3(12.0, 3.6, 0.35), DARK, true, 0.65)
        _box(root, prefix + "_AirlockRoof", offset + center + Vector3(0, 3.7, 18.75), Vector3(12.0, 0.25, 4.0), accent, false, 0.5)

static func _security_control(root: Node3D, offset: Vector3, center: Vector3, prefix: String) -> void:
    _box(root, prefix + "_Desk", offset + center + Vector3(0, 0.9, 0), Vector3(9.0, 1.3, 1.4), DARK, false, 0.42)
    for i in range(5):
        _box(root, prefix + "_Monitor_%d" % i, offset + center + Vector3(-4.0 + i * 2.0, 2.25, -0.5), Vector3(1.65, 1.1, 0.12), GLASS, false, 0.32)
    _label(root, offset + center + Vector3(0, 3.3, -1.0), "مركز المراقبة والتحكم بالكاميرات", 17, Color(0.88, 0.94, 0.98))

static func _exercise_yard(root: Node3D, offset: Vector3, center: Vector3, prefix: String, accent: Color) -> void:
    _box(root, prefix + "_YardFloor", offset + center + Vector3(0, 0.06, 0), Vector3(38.0, 0.12, 13.0), Color(0.29, 0.34, 0.32), true, 0.02)
    for x in [-18.5, 18.5]:
        _box(root, prefix + "_YardFence", offset + center + Vector3(x, 2.4, 0), Vector3(0.22, 4.8, 13.0), STEEL, true, 0.72)
    for z in [-6.4, 6.4]:
        _box(root, prefix + "_YardFence", offset + center + Vector3(0, 2.4, z), Vector3(37.0, 4.8, 0.22), STEEL, true, 0.72)
    for i in range(6):
        _box(root, prefix + "_YardBench_%d" % i, offset + center + Vector3(-14.0 + i * 5.6, 0.55, 0), Vector3(2.8, 0.7, 0.65), DARK, false, 0.35)
    _label(root, offset + center + Vector3(0, 5.2, 0), "ساحة خروج ومراقبة مؤمّنة", 18, Color(0.93, 0.94, 0.88))

static func _gatehouse(root: Node3D, offset: Vector3, center: Vector3, prefix: String, accent: Color) -> void:
    _box(root, prefix + "_GatehouseFloor", offset + center + Vector3(0, 0.12, 0), Vector3(18.0, 0.24, 8.0), CONCRETE, true, 0.08)
    _box(root, prefix + "_GatehouseBack", offset + center + Vector3(0, 2.0, -3.7), Vector3(18.0, 4.0, 0.35), WALL, true, 0.12)
    _box(root, prefix + "_GatehouseLeft", offset + center + Vector3(-8.8, 2.0, 0), Vector3(0.35, 4.0, 7.5), WALL, true, 0.12)
    _box(root, prefix + "_GatehouseRight", offset + center + Vector3(8.8, 2.0, 0), Vector3(0.35, 4.0, 7.5), WALL, true, 0.12)
    _box(root, prefix + "_VehicleBarrier", offset + center + Vector3(0, 0.8, 3.1), Vector3(7.0, 0.18, 0.35), accent, false, 0.62)
    _box(root, prefix + "_GatehouseRoof", offset + center + Vector3(0, 4.1, 0), Vector3(18.8, 0.3, 8.8), DARK, true, 0.35)
    _label(root, offset + center + Vector3(0, 3.0, 0), "بوابة الدخول والتحقق الأمني", 17, Color(0.94, 0.95, 0.92))

static func _box(root: Node3D, node_name: String, pos: Vector3, size: Vector3, color: Color, collision: bool, metallic: float) -> void:
    var body: Node3D = StaticBody3D.new() if collision else Node3D.new()
    body.name = node_name
    if node_name.begins_with("Guard"):
        body.add_to_group("guard_detention_complex")
    elif node_name.begins_with("Police"):
        body.add_to_group("police_detention_complex")
    body.position = pos
    var mesh_instance := MeshInstance3D.new()
    var mesh := BoxMesh.new()
    mesh.size = size
    mesh_instance.mesh = mesh
    var material := StandardMaterial3D.new()
    material.albedo_color = color
    material.metallic = metallic
    material.roughness = 0.48
    mesh_instance.material_override = material
    body.add_child(mesh_instance)
    if collision:
        var collision_shape := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = size
        collision_shape.shape = shape
        body.add_child(collision_shape)
    root.add_child(body)

static func _label(root: Node3D, pos: Vector3, text_value: String, size: int, color: Color) -> void:
    var label := Label3D.new()
    label.text = text_value
    label.position = pos
    label.font_size = size
    label.outline_size = 5
    label.modulate = color
    root.add_child(label)
