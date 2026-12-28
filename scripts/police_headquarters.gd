extends RefCounted

const INTERIOR_FURNITURE = preload("res://scripts/systems/faction_interior_furniture.gd")
const INTERACTION_ZONE_CATALOG = preload("res://scripts/systems/interaction_zone_catalog.gd")

const FLOOR_HEIGHT := 4.25
const BLUE := Color(0.12, 0.62, 1.0)
const WALL := Color(0.79, 0.82, 0.85)
const DARK := Color(0.10, 0.16, 0.22)
const WOOD := Color(0.29, 0.22, 0.16)
const GLASS := Color(0.22, 0.46, 0.58, 0.72)

static func build(root: Node3D, offset: Vector3) -> Array[Dictionary]:
	var points: Array[Dictionary] = []
	var floor_materials := [Color(0.27, 0.31, 0.35), Color(0.72, 0.74, 0.75), Color(0.32, 0.38, 0.42), Color(0.47, 0.49, 0.52)]
	for floor_index in range(4):
		var y := offset.y + floor_index * FLOOR_HEIGHT
		_part(root, "HQ_Floor_%d" % floor_index, offset + Vector3(0, y - offset.y - 0.14, 0), Vector3(32, 0.28, 26), floor_materials[floor_index], true, 0.0)
		# Exterior shell, with an open front lobby entry on every level.
		_part(root, "HQ_BackWall_%d" % floor_index, offset + Vector3(0, floor_index * FLOOR_HEIGHT + 1.95, -12.85), Vector3(32, 3.9, 0.3), WALL, true, 0.0)
		_part(root, "HQ_LeftWall_%d" % floor_index, offset + Vector3(-15.85, floor_index * FLOOR_HEIGHT + 1.95, 0), Vector3(0.3, 3.9, 26), WALL, true, 0.0)
		_part(root, "HQ_RightWall_%d" % floor_index, offset + Vector3(15.85, floor_index * FLOOR_HEIGHT + 1.95, 0), Vector3(0.3, 3.9, 26), WALL, true, 0.0)
		_part(root, "HQ_FrontLeft_%d" % floor_index, offset + Vector3(-12, floor_index * FLOOR_HEIGHT + 1.95, 12.85), Vector3(8, 3.9, 0.3), WALL, true, 0.0)
		_part(root, "HQ_FrontRight_%d" % floor_index, offset + Vector3(12, floor_index * FLOOR_HEIGHT + 1.95, 12.85), Vector3(8, 3.9, 0.3), WALL, true, 0.0)
		# Repeated architectural glazing, interior-safe mesh props.
		for wx in [-8.0, -4.0, 0.0, 4.0, 8.0]:
			_prop(root, "HQ_Glass_%d" % floor_index, offset + Vector3(wx, floor_index * FLOOR_HEIGHT + 2.05, 12.63), Vector3(3.5, 2.45, 0.08), GLASS, 0.28)
		_prop(root, "HQ_FloorStripe_%d" % floor_index, offset + Vector3(0, floor_index * FLOOR_HEIGHT + 0.03, 0), Vector3(1.3, 0.035, 23.5), Color(0.11, 0.47, 0.68), 0.0)
		# The open central circulation corridor keeps every department reachable.
		_part(root, "HQ_CorridorDividerL_%d" % floor_index, offset + Vector3(-7.8, floor_index * FLOOR_HEIGHT + 1.3, -4.4), Vector3(0.16, 2.6, 7.5), Color(0.63, 0.67, 0.70), false, 0.0)
		_part(root, "HQ_CorridorDividerR_%d" % floor_index, offset + Vector3(7.8, floor_index * FLOOR_HEIGHT + 1.3, -4.4), Vector3(0.16, 2.6, 7.5), Color(0.63, 0.67, 0.70), false, 0.0)
		# Lift bay and wayfinding panel at each actual floor.
		_part(root, "HQ_LiftBack_%d" % floor_index, offset + Vector3(12.2, floor_index * FLOOR_HEIGHT + 1.4, -1.3), Vector3(4.2, 2.8, 0.22), DARK, false, 0.0)
		_prop(root, "HQ_LiftDoor_%d" % floor_index, offset + Vector3(12.2, floor_index * FLOOR_HEIGHT + 1.1, -1.15), Vector3(2.4, 2.2, 0.1), Color(0.43, 0.50, 0.55), 0.2)
		_add_label(root, offset + Vector3(12.2, floor_index * FLOOR_HEIGHT + 3.0, -1.0), "مصعد الشرطة | الطابق %d" % floor_index, 24, Color(0.82, 0.92, 1.0))
		_add_label(root, offset + Vector3(0, floor_index * FLOOR_HEIGHT + 3.55, -12.35), _floor_name(floor_index), 38, Color(0.95, 0.83, 0.55))
		_add_lights(root, offset, floor_index)

	_add_exterior_facade(root, offset)

	# Ground floor: service garage, equipment, medical return, training and range.
	_add_label(root, offset + Vector3(-9.5, 2.7, -10.0), "مرآب أسطول الشرطة", 27, Color(0.80, 0.89, 0.95))
	for slot in range(5):
		var x := -11.3 + float(slot) * 4.7
		_prop(root, "HQ_GarageBay_%d" % slot, offset + Vector3(x, 0.035, -6.5), Vector3(3.8, 0.045, 9.5), Color(0.16, 0.27, 0.34), 0.0)
		_add_label(root, offset + Vector3(x, 0.10, -11.0), "P-%02d" % (slot + 1), 16, Color(0.74, 0.86, 0.96))
		if slot < 3:
			_add_parked_unit(root, offset + Vector3(x, 0.08, -6.0), slot)
	# Ground-floor police armory: enclosed staff room with collision-backed partitions.
	_part(root, "PoliceArmoryBackWall", offset + Vector3(-10.5, 1.9, 0.35), Vector3(8.2, 3.8, 0.24), Color(0.075, 0.19, 0.27), true, 0.35)
	_part(root, "PoliceArmoryLeftWall", offset + Vector3(-14.5, 1.9, 4.35), Vector3(0.24, 3.8, 8.0), Color(0.075, 0.19, 0.27), true, 0.35)
	_part(root, "PoliceArmoryRightWall", offset + Vector3(-6.5, 1.9, 4.35), Vector3(0.24, 3.8, 8.0), Color(0.075, 0.19, 0.27), true, 0.35)
	_part(root, "PoliceArmoryFrontLeft", offset + Vector3(-13.4, 1.9, 8.35), Vector3(2.2, 3.8, 0.24), Color(0.075, 0.19, 0.27), true, 0.35)
	_part(root, "PoliceArmoryFrontRight", offset + Vector3(-7.6, 1.9, 8.35), Vector3(2.2, 3.8, 0.24), Color(0.075, 0.19, 0.27), true, 0.35)
	_part(root, "PoliceArmoryDoorHeader", offset + Vector3(-10.5, 3.55, 8.35), Vector3(3.4, 0.28, 0.3), Color(0.82, 0.68, 0.36), false, 0.65)
	_part(root, "PoliceArmoryDoorFrameLeft", offset + Vector3(-12.25, 1.9, 8.35), Vector3(0.16, 3.8, 0.3), Color(0.82, 0.68, 0.36), false, 0.65)
	_part(root, "PoliceArmoryDoorFrameRight", offset + Vector3(-8.75, 1.9, 8.35), Vector3(0.16, 3.8, 0.3), Color(0.82, 0.68, 0.36), false, 0.65)
	_add_label(root, offset + Vector3(-10.5, 3.2, 8.0), "مستودع الشرطة | دخول مصرح", 18, Color(0.86, 0.90, 0.93))
	_furniture_table(root, offset + Vector3(-11.0, 0.0, 1.5), Color(0.18, 0.25, 0.30))
	_add_label(root, offset + Vector3(-10.0, 2.35, 3.4), "تجهيزات وخزائن الشرطة", 21, Color(0.86, 0.90, 0.93))
	_furniture_table(root, offset + Vector3(0.0, 0.0, -8.6), Color(0.24, 0.28, 0.31))
	_add_label(root, offset + Vector3(0.0, 2.2, -10.5), "قاعة التدريب", 23, Color(0.90, 0.91, 0.88))
	for row in range(2):
		for col in range(5):
			_prop(root, "HQ_TrainingSeat", offset + Vector3(-4.2 + col * 1.8, 0.55, -5.2 + row * 1.2), Vector3(1.0, 0.75, 0.8), Color(0.13, 0.23, 0.32), 0.0)
		_add_label(root, offset + Vector3(9.7, 2.4, -10.0), "ميدان الرماية", 21, Color(0.90, 0.91, 0.88))
		for target_index in range(10):
			_prop(root, "HQ_RangeTarget_%d" % target_index, offset + Vector3(8.8 + (target_index % 5) * 1.25, 1.4, -5.5 + float(target_index / 5) * 2.3), Vector3(0.8, 1.7, 0.12), Color(0.72, 0.18, 0.18), 0.0)
	_add_label(root, offset + Vector3(10.4, 2.2, 4.2), "غرفة العلاج والعودة", 19, Color(0.85, 0.95, 0.92))
	for bed_x in [8.8, 11.0]:
		_prop(root, "HQ_MedicalBed", offset + Vector3(bed_x, 0.48, 7.0), Vector3(1.8, 0.55, 3.2), Color(0.84, 0.88, 0.89), 0.0)

	# First floor: reception, citizen services, recruitment, interview and custody.
	_furniture_table(root, offset + Vector3(0, FLOOR_HEIGHT, 8.5), Color(0.26, 0.20, 0.15), Vector3(6.5, 1.15, 1.2))
	_add_label(root, offset + Vector3(0, FLOOR_HEIGHT + 2.4, 10.2), "الاستقبال الرئيسي | WISE CITY POLICE", 24, Color(0.10, 0.29, 0.40))
	for seat_x in [-4.5, -2.5, 2.5, 4.5]:
		_prop(root, "HQ_WaitSeat", offset + Vector3(seat_x, FLOOR_HEIGHT + 0.45, 7.0), Vector3(1.2, 0.72, 0.72), Color(0.15, 0.26, 0.34), 0.0)
	for x in [-12.0, -9.0, 9.0, 12.0]:
		_furniture_table(root, offset + Vector3(x, FLOOR_HEIGHT, -5.0), Color(0.29, 0.23, 0.18), Vector3(2.7, 1.0, 1.0))
	_add_label(root, offset + Vector3(-10.5, FLOOR_HEIGHT + 2.4, -7.0), "مقابلات وشكاوى", 19, Color(0.16, 0.32, 0.43))
	_add_label(root, offset + Vector3(10.5, FLOOR_HEIGHT + 2.4, -7.0), "مكاتب الخدمات", 19, Color(0.16, 0.32, 0.43))
	# Four interview cells and four separate investigation rooms, all physically partitioned.
	for room in range(4):
		var x := -13.4 + float(room) * 2.0
		_part(root, "HQ_InterviewPartition_%d" % room, offset + Vector3(x, FLOOR_HEIGHT + 1.35, 2.6), Vector3(0.12, 2.7, 3.2), Color(0.72, 0.75, 0.77), false, 0.0)
		_furniture_table(root, offset + Vector3(x, FLOOR_HEIGHT, 2.0), Color(0.31, 0.25, 0.18), Vector3(1.4, 0.9, 0.8))
	for room in range(4):
		var x := -12.0 + float(room) * 4.0
		_part(root, "HQ_InvestigationDivider_%d" % room, offset + Vector3(x, FLOOR_HEIGHT + 1.25, -10.0), Vector3(0.12, 2.5, 4.8), Color(0.69, 0.72, 0.74), false, 0.0)
		_furniture_table(root, offset + Vector3(x, FLOOR_HEIGHT, -10.0), Color(0.25, 0.22, 0.19), Vector3(2.0, 1.0, 0.9))
	_add_label(root, offset + Vector3(0, FLOOR_HEIGHT + 2.5, -11.2), "التحقيقات والأدلة", 20, Color(0.18, 0.30, 0.39))
	for cell in range(3):
		var cell_x := 8.5 + float(cell) * 2.3
		_part(root, "HQ_CellBar_%d" % cell, offset + Vector3(cell_x, FLOOR_HEIGHT + 1.2, -10.7), Vector3(0.10, 2.4, 4.0), Color(0.25, 0.29, 0.32), false, 0.0)
		_prop(root, "HQ_CellBench_%d" % cell, offset + Vector3(cell_x, FLOOR_HEIGHT + 0.35, -11.2), Vector3(1.7, 0.35, 0.7), Color(0.42, 0.44, 0.46), 0.0)
	_add_label(root, offset + Vector3(10.8, FLOOR_HEIGHT + 2.7, -8.0), "منطقة التوقيف", 19, Color(0.62, 0.27, 0.25))

	# Second floor: operations desks, incident display, meeting and special units.
	_add_label(root, offset + Vector3(0, FLOOR_HEIGHT * 2 + 2.7, -11.5), "POLICE MISSIONS | غرفة العمليات", 25, Color(0.78, 0.90, 0.98))
	for desk in range(6):
		var x := -10.0 + float(desk % 3) * 10.0
		var z := -7.5 + float(desk / 3) * 5.0
		_furniture_table(root, offset + Vector3(x, FLOOR_HEIGHT * 2, z), Color(0.20, 0.25, 0.29), Vector3(3.2, 1.05, 1.2))
		_prop(root, "HQ_Computer_%d" % desk, offset + Vector3(x, FLOOR_HEIGHT * 2 + 1.7, z - 0.35), Vector3(1.25, 0.75, 0.12), Color(0.08, 0.24, 0.31), 0.25)
	_prop(root, "HQ_OperationsMap", offset + Vector3(0, FLOOR_HEIGHT * 2 + 2.4, -12.35), Vector3(8, 2.1, 0.10), Color(0.09, 0.28, 0.35), 0.25)
	_add_label(root, offset + Vector3(-11.0, FLOOR_HEIGHT * 2 + 2.8, 5.5), "غرفة SWAT", 20, Color(0.84, 0.86, 0.83))
	_add_label(root, offset + Vector3(11.0, FLOOR_HEIGHT * 2 + 2.8, 5.5), "غرفة القوات الخاصة", 19, Color(0.84, 0.86, 0.83))
	_furniture_table(root, offset + Vector3(-10.0, FLOOR_HEIGHT * 2, 7.5), Color(0.18, 0.22, 0.24), Vector3(4.2, 1.0, 1.4))
	_furniture_table(root, offset + Vector3(10.0, FLOOR_HEIGHT * 2, 7.5), Color(0.21, 0.25, 0.28), Vector3(4.2, 1.0, 1.4))
	for x in [-11.0, -7.5, 7.5, 11.0]:
		_prop(root, "HQ_BriefingChair", offset + Vector3(x, FLOOR_HEIGHT * 2 + 0.45, 9.0), Vector3(0.85, 0.8, 0.8), Color(0.12, 0.19, 0.25), 0.0)
	_add_label(root, offset + Vector3(0, FLOOR_HEIGHT * 2 + 2.6, 9.8), "قاعة الاجتماعات", 19, Color(0.84, 0.87, 0.89))

	# Third floor: command offices and formal conference suite.
	_add_label(root, offset + Vector3(0, FLOOR_HEIGHT * 3 + 2.8, -11.4), "القيادة العليا | وصول مصرح", 25, Color(0.92, 0.82, 0.57))
	for office_x in [-10.0, 0.0, 10.0]:
		_part(root, "HQ_CommandOfficeWall", offset + Vector3(office_x, FLOOR_HEIGHT * 3 + 1.4, -6.8), Vector3(0.12, 2.8, 7.5), Color(0.70, 0.72, 0.74), false, 0.0)
		_furniture_table(root, offset + Vector3(office_x, FLOOR_HEIGHT * 3, -5.5), Color(0.30, 0.23, 0.16), Vector3(4.0, 1.2, 1.6))
		_prop(root, "HQ_ExecutiveChair", offset + Vector3(office_x, FLOOR_HEIGHT * 3 + 0.55, -3.4), Vector3(1.1, 1.1, 1.0), Color(0.15, 0.19, 0.23), 0.0)
	_add_label(root, offset + Vector3(0, FLOOR_HEIGHT * 3 + 2.5, 1.5), "قاعة اجتماعات قادة الفصائل", 22, Color(0.89, 0.85, 0.76))
	_furniture_table(root, offset + Vector3(0, FLOOR_HEIGHT * 3, 5.5), Color(0.28, 0.22, 0.16), Vector3(10.0, 1.05, 2.2))
	for chair in range(8):
		var cx := -7.0 + float(chair % 4) * 4.6
		var cz := 3.7 if chair < 4 else 7.4
		_prop(root, "HQ_CommandChair", offset + Vector3(cx, FLOOR_HEIGHT * 3 + 0.5, cz), Vector3(0.9, 0.9, 0.9), Color(0.17, 0.21, 0.24), 0.0)

	# High-contrast blue floor circles; service logic is handled by the main scene.
	_add_marker(root, points, offset + Vector3(0, 0.04, 10.8), "دخول / خروج المركز", "exit", "public_lobby")
	_add_marker(root, points, offset + Vector3(-10.0, 0.05, -11.2), "استلام سيارة الشرطة", "garage", "vehicle_motorpool")
	_add_marker(root, points, offset + Vector3(9.0, 0.05, -11.2), "إرجاع سيارة الشرطة", "return_vehicle", "vehicle_motorpool")
	_add_marker(root, points, offset + Vector3(-10.5, 0.05, 4.8), "استلام الذخيرة والتجهيزات", "armory", "public_lobby")
	_add_marker(root, points, offset + Vector3(-10.5, 0.05, 0.0), "متجر أسلحة الشرطة", "weapon_shop", "public_lobby")
	_add_marker(root, points, offset + Vector3(2.0, 0.05, -7.0), "بدء تدريب الشرطة", "training", "public_lobby")
	_add_marker(root, points, offset + Vector3(10.0, 0.05, -7.0), "تدريب الرماية", "range", "public_lobby")
	_add_marker(root, points, offset + Vector3(12.2, 0.05, 1.5), "استخدام المصعد", "elevator", "public_lobby")
	_add_marker(root, points, offset + Vector3(0, FLOOR_HEIGHT + 0.05, 10.5), "خدمات الاستقبال", "citizen_services", "public_lobby")
	_add_marker(root, points, offset + Vector3(-10.0, FLOOR_HEIGHT + 0.05, -5.0), "المخالفات", "fines", "public_lobby")
	_add_marker(root, points, offset + Vector3(-10.0, FLOOR_HEIGHT + 0.05, 2.5), "التقديم للشرطة", "apply", "public_lobby")
	_add_marker(root, points, offset + Vector3(10.0, FLOOR_HEIGHT + 0.05, -5.0), "التحقيقات", "investigations", "investigation_lab")
	_add_marker(root, points, offset + Vector3(10.5, FLOOR_HEIGHT + 0.05, -10.5), "التوقيف والخدمات النظامية", "custody", "public_lobby")
	_add_marker(root, points, offset + Vector3(12.2, FLOOR_HEIGHT + 0.05, 1.5), "استخدام المصعد", "elevator", "public_lobby")
	_add_marker(root, points, offset + Vector3(-10.0, FLOOR_HEIGHT * 2 + 0.05, -5.0), "مهام المطلوبين والدوريات", "missions", "public_lobby")
	_add_marker(root, points, offset + Vector3(10.0, FLOOR_HEIGHT * 2 + 0.05, -5.0), "إدارة المطلوبين", "warrants", "investigation_lab")
	_add_marker(root, points, offset + Vector3(0, FLOOR_HEIGHT * 2 + 0.05, -5.0), "بلاغات الشرطة", "dispatch", "public_lobby")
	_add_marker(root, points, offset + Vector3(-10.0, FLOOR_HEIGHT * 2 + 0.05, 7.0), "غرفة SWAT", "swat", "swat_briefing")
	_add_marker(root, points, offset + Vector3(12.2, FLOOR_HEIGHT * 2 + 0.05, 1.5), "استخدام المصعد", "elevator", "public_lobby")
	_add_marker(root, points, offset + Vector3(0, FLOOR_HEIGHT * 3 + 0.05, 10.0), "دوام الشرطة", "duty", "public_lobby")
	_add_marker(root, points, offset + Vector3(0, FLOOR_HEIGHT * 3 + 0.05, 5.5), "القيادة العليا", "leadership", "chief_office")
	_add_marker(root, points, offset + Vector3(12.2, FLOOR_HEIGHT * 3 + 0.05, 1.5), "استخدام المصعد", "elevator", "public_lobby")
	INTERIOR_FURNITURE.decorate_faction(root, "police", offset)
	return points

static func _add_exterior_facade(root: Node3D, offset: Vector3) -> void:
	# Architectural detailing layered over the existing collision-safe shell.
	var trim := Color(0.075, 0.19, 0.27)
	var metal := Color(0.42, 0.53, 0.59)
	var glass := Color(0.10, 0.29, 0.38, 0.82)
	for floor_index in range(4):
		var y := float(floor_index) * FLOOR_HEIGHT
		_prop(root, "HQ_FacadeBelt_%d" % floor_index, offset + Vector3(0, y + 3.82, 13.02), Vector3(32.2, 0.18, 0.42), trim, 0.35)
		for x in [-14.0, -10.0, -6.0, -2.0, 2.0, 6.0, 10.0, 14.0]:
			_prop(root, "HQ_FacadePier_%d" % floor_index, offset + Vector3(x, y + 1.95, 13.02), Vector3(0.22, 3.75, 0.38), metal, 0.55)
		for x in [-8.0, -4.0, 0.0, 4.0, 8.0]:
			_prop(root, "HQ_WindowMullion_%d" % floor_index, offset + Vector3(x, y + 2.0, 12.56), Vector3(0.07, 2.55, 0.06), metal, 0.6)
			_prop(root, "HQ_WindowSill_%d" % floor_index, offset + Vector3(x, y + 0.78, 12.55), Vector3(3.45, 0.09, 0.16), trim, 0.3)
	_prop(root, "HQ_MainEntranceCanopy", offset + Vector3(0, 4.05, 14.25), Vector3(10.5, 0.28, 2.2), trim, 0.45)
	for x in [-4.8, 4.8]:
		_prop(root, "HQ_EntranceColumn", offset + Vector3(x, 2.0, 13.95), Vector3(0.34, 4.0, 0.42), metal, 0.55)
	_prop(root, "HQ_RoofParapet", offset + Vector3(0, 17.25, 0), Vector3(32.5, 0.55, 26.5), trim, 0.25)
	_prop(root, "HQ_FrontSignBacking", offset + Vector3(0, 15.1, 13.04), Vector3(12.0, 1.15, 0.22), DARK, 0.25)
	_add_label(root, offset + Vector3(0, 14.95, 12.88), "WISE CITY POLICE  |  WSPD", 30, Color(0.82, 0.91, 0.98))

static func _floor_name(index: int) -> String:
	var names := ["الطابق 0 | المرآب والتجهيز", "الطابق 1 | الاستقبال والخدمات", "الطابق 2 | العمليات والوحدات", "الطابق 3 | القيادة العليا"]
	return names[index]

static func _add_lights(root: Node3D, offset: Vector3, floor_index: int) -> void:
	for x in [-10.0, 0.0, 10.0]:
		var lamp := OmniLight3D.new()
		lamp.name = "HQ_CeilingLight_%d" % floor_index
		lamp.position = offset + Vector3(x, floor_index * FLOOR_HEIGHT + 3.35, 0)
		lamp.light_color = Color(0.72, 0.84, 1.0)
		lamp.light_energy = 0.55
		lamp.omni_range = 6.0
		lamp.shadow_enabled = false
		root.add_child(lamp)

static func _add_marker(root: Node3D, points: Array[Dictionary], pos: Vector3, title: String, action: String, room_id: String) -> void:
	var faction_id := ""
	var permission_key := ""
	var minimum_rank := 1
	match action:
		"garage", "return_vehicle":
			faction_id = "police"; permission_key = "police_vehicle"; minimum_rank = 2
		"armory", "weapon_shop":
			faction_id = "police"; permission_key = "police_armory"; minimum_rank = 1
		"custody":
			faction_id = "police"; permission_key = "police_custody"; minimum_rank = 4
		"investigations":
			faction_id = "police"; permission_key = "police_investigations"; minimum_rank = 5
		"swat":
			faction_id = "police"; permission_key = "police_swat"; minimum_rank = 6
		"leadership":
			faction_id = "police"; permission_key = "police_leadership"; minimum_rank = 10
		"missions", "dispatch", "duty", "training", "range":
			faction_id = "police"; permission_key = "police_hq"; minimum_rank = 1
	var payload := {"faction":"police","point_index":points.size(),"room_id":room_id}
	INTERACTION_ZONE_CATALOG.make_custom_zone(root, "HQInteraction_" + action + "_" + str(points.size()), title, action, Color("#0088FF"), faction_id, minimum_rank, permission_key, pos, payload, "P")
	points.append({"position": pos, "title": title, "action": action, "room_id": room_id})

static func _part(root: Node3D, name: String, pos: Vector3, size: Vector3, color: Color, collision: bool, metallic: float) -> void:
	var body := StaticBody3D.new() if collision else Node3D.new()
	body.name = name
	body.position = pos
	var mesh_instance := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = size
	mesh_instance.mesh = mesh
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.metallic = metallic
	material.roughness = 0.42
	mesh_instance.material_override = material
	body.add_child(mesh_instance)
	if collision:
		var shape := CollisionShape3D.new()
		var box := BoxShape3D.new()
		box.size = size
		shape.shape = box
		body.add_child(shape)
	root.add_child(body)

static func _prop(root: Node3D, name: String, pos: Vector3, size: Vector3, color: Color, metallic: float) -> void:
	_part(root, name, pos, size, color, false, metallic)

static func _add_label(root: Node3D, pos: Vector3, text_value: String, size: int, color: Color) -> void:
	var label := Label3D.new()
	label.text = text_value
	label.position = pos
	label.font_size = size
	label.outline_size = 5
	label.modulate = color
	root.add_child(label)

static func _furniture_table(root: Node3D, pos: Vector3, color: Color, size: Vector3 = Vector3(3.0, 1.0, 1.15)) -> void:
	_prop(root, "HQ_DeskTop", pos + Vector3(0, 1.0, 0), size, color, 0.16)
	_prop(root, "HQ_DeskLeg", pos + Vector3(-size.x * 0.42, 0.48, 0), Vector3(0.12, 0.95, 0.12), DARK, 0.45)
	_prop(root, "HQ_DeskLeg", pos + Vector3(size.x * 0.42, 0.48, 0), Vector3(0.12, 0.95, 0.12), DARK, 0.45)

static func _add_parked_unit(root: Node3D, pos: Vector3, index: int) -> void:
	var body_color := Color(0.08, 0.16, 0.25) if index != 2 else Color(0.12, 0.14, 0.17)
	_prop(root, "HQ_ParkedFleetBody_%d" % index, pos + Vector3(0, 0.62, 0), Vector3(1.85, 0.72, 3.6), body_color, 0.38)
	_prop(root, "HQ_ParkedFleetCabin_%d" % index, pos + Vector3(0, 1.18, -0.25), Vector3(1.45, 0.55, 1.7), Color(0.16, 0.34, 0.44), 0.18)
	_prop(root, "HQ_ParkedFleetStripe_%d" % index, pos + Vector3(0, 0.74, 0), Vector3(1.9, 0.15, 0.18), Color(0.78, 0.84, 0.88), 0.12)
