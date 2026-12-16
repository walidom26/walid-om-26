extends Node3D
## WISE CITY RP — original open-world expansion.
## Geometry is generated in world space and batched by material for mobile GPUs.

const ASPHALT := "asphalt"
const CONCRETE := "concrete"
const STONE := "stone"
const GRASS := "grass"
const SAND := "sand"
const SNOW := "snow"
const GLASS := "glass"
const METAL := "metal"
const PAINT := "paint"
const ROOF := "roof"

const ROAD_MEDIAN_PATH := "res://assets/models/roads/median-barrier-glare-screen.glb"
const CITY_MODEL_ROOT := "res://assets/models/"
const USER_MATERIAL_FITTER := preload("res://scripts/user_material_fitter.gd")
const CC0_ASSET_FACTORY := preload("res://scripts/cc0_asset_factory.gd")
const STREAM_LOAD_RADIUS := 275.0
const STREAM_UNLOAD_RADIUS := 345.0
const STREAM_UPDATE_INTERVAL := 0.35
const SECTOR_CENTERS := {
	"downtown": Vector3(35, 0, -22),
	"rich_quarter": Vector3(180, 0, 117),
	"old_town": Vector3(-202, 0, 116),
	"port_industry": Vector3(-410, 0, -74),
	"airport": Vector3(438, 0, -42),
	"desert": Vector3(390, 0, 285),
	"winter": Vector3(5, 0, -425),
	"mountain_base": Vector3(365, 0, -425),
}

var _materials: Dictionary = {}
var _visual_tools: Dictionary = {}
var _road_tool := SurfaceTool.new()
var _shoulder_tool := SurfaceTool.new()
var _marking_tool := SurfaceTool.new()
var _road_faces := PackedVector3Array()
var _road_records: Array[Dictionary] = []
var _region_records: Array[Dictionary] = []
var _rng := RandomNumberGenerator.new()
var _tree_serial := 0
var _night_lighting_enabled := false
var _building_count := 0
var _building_catalog: Dictionary = {}
var _region_areas: Dictionary = {}
var _sector_roots: Dictionary = {}
var _active_sector_id := ""
var _stream_focus := Vector3.ZERO
var _stream_timer := 0.0
var _stream_load_count := 0
var _stream_unload_count := 0
var _city_asset_scenes: Dictionary = {}
var _costa_vista_scenes: Dictionary = {}
var _city_asset_serial := 0


func build_world() -> void:
	_rng.seed = 261126
	add_to_group("world_expansion")
	_setup_materials()
	_road_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	_shoulder_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	_marking_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	_create_roads()
	_place_complete_road_asset_set()
	_flush_geometry(true)
	_create_road_collision()
	_register_region_catalog()
	_update_loaded_sectors(true)
	print("[WorldExpansion] roads=%d regions=%d buildings=%d road_faces=%d" % [
		_road_records.size(), _region_records.size(), _building_count, _road_faces.size() / 3])
	print("[WorldExpansion] streamed sectors=%d/%d load_radius=%.0fm unload_radius=%.0fm" % [
		_sector_roots.size(), SECTOR_CENTERS.size(), STREAM_LOAD_RADIUS, STREAM_UNLOAD_RADIUS])


func _process(delta: float) -> void:
	_stream_timer += delta
	if _stream_timer >= STREAM_UPDATE_INTERVAL:
		_stream_timer = 0.0
		_update_loaded_sectors(false)


## Called by the game root with the active walking/vehicle position.
func set_stream_focus(position: Vector3) -> void:
	_stream_focus = position


func force_stream_refresh() -> void:
	_update_loaded_sectors(true)


## Test hook: generate every district once so total geometry/collision coverage can be checked.
func debug_load_all_sectors() -> void:
	for sector_id in SECTOR_CENTERS:
		if not _sector_roots.has(sector_id):
			_build_sector(str(sector_id))


func debug_focus_at(position: Vector3) -> void:
	_stream_focus = position
	_update_loaded_sectors(true)


func get_streaming_summary() -> Dictionary:
	return {"available": SECTOR_CENTERS.size(), "loaded": _sector_roots.keys(),
		"load_count": _stream_load_count, "unload_count": _stream_unload_count,
		"load_radius": STREAM_LOAD_RADIUS, "unload_radius": STREAM_UNLOAD_RADIUS,
		"focus": _stream_focus}


func _update_loaded_sectors(force: bool) -> void:
	for key in SECTOR_CENTERS:
		var sector_id := str(key)
		var center: Vector3 = SECTOR_CENTERS[key]
		var distance := Vector2(_stream_focus.x - center.x, _stream_focus.z - center.z).length()
		if _sector_roots.has(sector_id):
			if distance > STREAM_UNLOAD_RADIUS:
				_unload_sector(sector_id)
		elif distance <= STREAM_LOAD_RADIUS:
			_build_sector(sector_id)


func _build_sector(sector_id: String) -> void:
	if _sector_roots.has(sector_id) or not SECTOR_CENTERS.has(sector_id):
		return
	var root := Node3D.new()
	root.name = "Sector_%s" % sector_id
	root.set_meta("stream_sector_id", sector_id)
	add_child(root)
	var first_generated_child := get_child_count()
	_active_sector_id = sector_id
	_visual_tools.clear()
	match sector_id:
		"downtown":
			_create_downtown_landmarks()
			_create_city_edges()
		"rich_quarter":
			_ground_patch("RichQuarterPark", Vector3(174, -0.02, 115), Vector2(84, 88), GRASS)
			_build_rich_residential()
		"old_town":
			_ground_patch("OldQuarterPlaza", Vector3(-205, -0.02, 123), Vector2(76, 78), STONE)
			_build_old_residential()
		"port_industry":
			_ground_patch("WestCoastLand", Vector3(-430, -0.10, -10), Vector2(300, 550), GRASS)
			_ground_patch("PortWater", Vector3(-500, -0.02, -70), Vector2(125, 130), "water")
			_ground_patch("IndustrialYard", Vector3(-284, -0.02, -65), Vector2(106, 98), CONCRETE)
			_create_industrial_port()
		"airport":
			_ground_patch("EastAirportLand", Vector3(430, -0.10, -10), Vector2(300, 550), GRASS)
			_ground_patch("AirportApron", Vector3(446, -0.02, -40), Vector2(126, 180), CONCRETE)
			_create_airport()
		"desert":
			_ground_patch("SouthDesertLand", Vector3(0, -0.10, 425), Vector2(570, 300), GRASS)
			_ground_patch("RacePaddock", Vector3(392, -0.02, 294), Vector2(148, 124), SAND)
			_create_desert_race_hub()
		"winter":
			_ground_patch("NorthWinterLand", Vector3(0, -0.10, -425), Vector2(570, 300), GRASS)
			_ground_patch("WinterPlaza", Vector3(11, -0.02, -427), Vector2(108, 100), SNOW)
			_create_winter_city()
		"mountain_base":
			_ground_patch("MilitaryPlateau", Vector3(366, -0.02, -425), Vector2(160, 170), "rock")
			_create_mountain_base()
		_:
			pass
	_create_city_asset_pack(sector_id)
	_create_user_asset_landmarks(sector_id)
	_create_new_material_landmarks(sector_id)
	_create_cc0_asset_landmarks(sector_id)
	_create_commercial_venues(sector_id)
	_add_sector_safety_markers(sector_id)
	_create_wayfinding_signs()
	_create_lighting_and_street_furniture()
	_create_costa_vista_foliage(sector_id)
	_create_costa_vista_street_furniture(sector_id)
	_create_licensed_city_furniture(sector_id)
	_flush_geometry(false)

	var generated: Array[Node] = []
	for i in range(first_generated_child, get_child_count()):
		var child := get_child(i)
		if child is Area3D:
			continue # Zone volumes stay loaded so existing RP/territory checks keep working.
		generated.append(child)
	for child in generated:
		remove_child(child)
		root.add_child(child)
	_sector_roots[sector_id] = root
	_active_sector_id = ""
	_building_count = _building_catalog.size()
	_stream_load_count += 1
	print("[WorldExpansion] loaded sector=%s nodes=%d buildings=%d" % [sector_id, root.get_child_count(), _building_count])


func _add_sector_safety_markers(sector_id: String) -> void:
	match sector_id:
		"downtown":
			_add_region("ساحة البلدية ومركز الشرطة", "منطقة آمنة", "safe", Vector3(6,0,16), Vector3(92,8,84), Color(0.26,0.84,0.55))
			_add_region("الساحة التجارية", "منطقة عامة", "public", Vector3(52,0,-21), Vector3(110,9,72), Color(0.14,0.78,0.79))
		"port_industry":
			_add_region("ممر الميناء الصناعي", "منطقة خطرة", "danger", Vector3(-298,0,-82), Vector3(112,10,76), Color(0.93,0.46,0.24))
		"old_town":
			_add_region("الحي الشعبي الغربي", "منطقة عامة", "public", Vector3(-202,0,116), Vector3(120,9,88), Color(0.86,0.65,0.37))
		"rich_quarter":
			_add_region("أحياء الواحة الراقية", "منطقة آمنة", "safe", Vector3(180,0,117), Vector3(115,9,88), Color(0.26,0.84,0.55))


func _unload_sector(sector_id: String) -> void:
	var root: Node3D = _sector_roots.get(sector_id)
	if not is_instance_valid(root):
		_sector_roots.erase(sector_id)
		return
	root.queue_free()
	_sector_roots.erase(sector_id)
	_stream_unload_count += 1
	print("[WorldExpansion] unloaded sector=%s" % sector_id)


func _sector_for_position(position: Vector3) -> String:
	var nearest := "downtown"
	var best_distance := INF
	for key in SECTOR_CENTERS:
		var center: Vector3 = SECTOR_CENTERS[key]
		var distance := Vector2(position.x - center.x, position.z - center.z).length()
		if distance < best_distance:
			best_distance = distance
			nearest = str(key)
	return nearest


func is_slippery(position: Vector3) -> bool:
	return position.z < -270.0 and position.z > -485.0 and absf(position.x) < 31.0


func get_world_summary() -> Dictionary:
	return {"roads": _road_records.duplicate(true), "regions": _region_records.duplicate(true),
		"buildings": _building_count, "road_triangles": _road_faces.size() / 3,
		"sectors": get_streaming_summary()}


func _setup_materials() -> void:
	_materials[ASPHALT] = _surface_material("Asphalt012", Color(0.32, 0.34, 0.36), 0.95)
	_materials[CONCRETE] = _surface_material("Concrete034", Color(0.55, 0.54, 0.50), 0.92)
	_materials[STONE] = _surface_material("Concrete034", Color(0.70, 0.65, 0.55), 0.90)
	_materials[GRASS] = _surface_material("Grass004", Color(0.34, 0.42, 0.28), 1.0)
	_materials[SAND] = _surface_material("", Color(0.68, 0.53, 0.34), 1.0)
	_materials[SNOW] = _surface_material("", Color(0.79, 0.86, 0.90), 0.92)
	_materials[GLASS] = _colored_material(Color(0.10, 0.28, 0.36), 0.25, 0.35)
	_materials[METAL] = _colored_material(Color(0.20, 0.25, 0.28), 0.78, 0.45)
	_materials[PAINT] = _colored_material(Color(0.90, 0.77, 0.49), 0.06, 0.75)
	_materials[ROOF] = _colored_material(Color(0.27, 0.26, 0.24), 0.0, 0.93)
	_materials["wayfinding_board"] = _colored_material(Color("#174b3a"), 0.12, 0.42)


func _surface_material(texture_id: String, tint: Color, roughness_value: float) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = tint
	mat.roughness = roughness_value
	mat.uv1_triplanar = true
	mat.uv1_scale = Vector3(0.14, 0.14, 0.14)
	if not texture_id.is_empty():
		var path := "res://assets/textures/pbr/%s_Color.jpg" % texture_id
		if ResourceLoader.exists(path):
			mat.albedo_texture = load(path) as Texture2D
			mat.albedo_color = tint
		var normal_path := "res://assets/textures/pbr/%s_NormalGL.jpg" % texture_id
		if ResourceLoader.exists(normal_path):
			mat.normal_enabled = true
			mat.normal_texture = load(normal_path) as Texture2D
			mat.normal_scale = 0.55
		var roughness_path := "res://assets/textures/pbr/%s_Roughness.jpg" % texture_id
		if ResourceLoader.exists(roughness_path):
			mat.roughness_texture = load(roughness_path) as Texture2D
	# Keep texture detail crisp at oblique mobile-camera angles without forcing
	# expensive parallax or tessellation on the Android renderer.
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	mat.uv1_triplanar_sharpness = 0.62
	return mat


func _colored_material(color: Color, metallic_value: float, roughness_value: float) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.metallic = metallic_value
	mat.roughness = roughness_value
	return mat


func _create_outer_land() -> void:
	# Disjoint extensions meet the inherited 560 m city floor at the 280 m boundary.
	_ground_patch("WestCoastLand", Vector3(-430, -0.10, -10), Vector2(300, 550), GRASS)
	_ground_patch("EastAirportLand", Vector3(430, -0.10, -10), Vector2(300, 550), GRASS)
	_ground_patch("NorthWinterLand", Vector3(0, -0.10, -425), Vector2(570, 300), GRASS)
	_ground_patch("SouthDesertLand", Vector3(0, -0.10, 425), Vector2(570, 300), GRASS)
	_ground_patch("PortWater", Vector3(-500, -0.02, -70), Vector2(125, 130), "water")
	_ground_patch("RichQuarterPark", Vector3(174, -0.02, 115), Vector2(84, 88), GRASS)
	_ground_patch("OldQuarterPlaza", Vector3(-205, -0.02, 123), Vector2(76, 78), STONE)
	_ground_patch("IndustrialYard", Vector3(-284, -0.02, -65), Vector2(106, 98), CONCRETE)
	_ground_patch("AirportApron", Vector3(446, -0.02, -40), Vector2(126, 180), CONCRETE)
	_ground_patch("RacePaddock", Vector3(392, -0.02, 294), Vector2(148, 124), SAND)
	_ground_patch("WinterPlaza", Vector3(11, -0.02, -427), Vector2(108, 100), SNOW)
	_ground_patch("MilitaryPlateau", Vector3(366, -0.02, -425), Vector2(160, 170), "rock")


func _ground_patch(label: String, center: Vector3, span: Vector2, material_key: String) -> void:
	var mat: Material = _get_material(material_key)
	var mesh := PlaneMesh.new()
	mesh.size = span
	mesh.subdivide_width = 1
	mesh.subdivide_depth = 1
	var visual := MeshInstance3D.new()
	visual.name = label
	visual.mesh = mesh
	visual.position = center
	visual.material_override = mat
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(visual)
	var floor_body := StaticBody3D.new()
	floor_body.name = label + "Collision"
	floor_body.position = center + Vector3(0, -0.12, 0)
	var floor_shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(span.x, 0.24, span.y)
	floor_shape.shape = box
	floor_body.add_child(floor_shape)
	add_child(floor_body)


func _get_material(key: String) -> Material:
	if _materials.has(key):
		return _materials[key]
	if key == "water":
		var water := _colored_material(Color(0.06, 0.24, 0.32), 0.35, 0.24)
		water.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		water.albedo_color.a = 0.88
		_materials[key] = water
	elif key == "rock":
		_materials[key] = _surface_material("", Color(0.32, 0.35, 0.33), 1.0)
	else:
		_materials[key] = _colored_material(Color(0.6, 0.6, 0.6), 0.0, 0.9)
	return _materials[key]


func _create_roads() -> void:
	_add_route("الطريق الساحلي الغربي", "highway", 17.0, [Vector3(-90, 0, -4), Vector3(-185, 0, -12), Vector3(-290, 0, -46), Vector3(-370, 0, -70)])
	_add_route("طريق المنطقة الصناعية", "arterial", 13.5, [Vector3(-106, 0, -24), Vector3(-170, 0, -48), Vector3(-245, 0, -62), Vector3(-310, 0, -66)])
	_add_route("طريق الميناء والجسر البحري", "bridge", 13.5, [Vector3(-350, 0, -70), Vector3(-385, 1.3, -70), Vector3(-418, 2.8, -70), Vector3(-487, 2.8, -70), Vector3(-519, 1.4, -70), Vector3(-545, 0, -70)])
	_add_route("الطريق السريع إلى المطار", "highway", 17.0, [Vector3(92, 0, 1), Vector3(190, 0, 2), Vector3(300, 0, -18), Vector3(402, 0, -40)])
	_add_route("طريق المطار الداخلي", "arterial", 13.5, [Vector3(402, 0, -40), Vector3(448, 0, -40), Vector3(472, 0, -10)])
	_add_route("الممر الشمالي الثلجي", "snow", 11.0, [Vector3(0, 0, -116), Vector3(-2, 0, -220), Vector3(6, 0, -300), Vector3(7, 0, -375), Vector3(5, 0, -474)])
	_add_route("ممر النفق الجبلي", "tunnel", 12.0, [Vector3(60, 0, -105), Vector3(60, 0, -175), Vector3(66, 0, -247)])
	_add_route("طريق القاعدة الجبلية", "rural", 9.0, [Vector3(108, 0, -145), Vector3(155, 0, -150), Vector3(198, 0, -226), Vector3(264, 0, -283), Vector3(300, 0, -327), Vector3(300, 0, -375), Vector3(300, 0, -430), Vector3(335, 0, -424), Vector3(350, 0, -424)])
	_add_route("طريق الصحراء والسباقات", "rural", 10.0, [Vector3(105, 0, 106), Vector3(105, 0, 162), Vector3(192, 0, 182), Vector3(270, 0, 223), Vector3(335, 0, 270), Vector3(390, 0, 292)])
	_add_route("طريق الأحياء الشعبية", "local", 8.0, [Vector3(-70, 0, 84), Vector3(-128, 0, 111), Vector3(-182, 0, 127), Vector3(-254, 0, 151)])
	_add_route("طريق الحي الراقي", "local", 8.0, [Vector3(70, 0, 48), Vector3(122, 0, 55), Vector3(180, 0, 62), Vector3(247, 0, 70)])
	_add_route("طريق المزارع الريفي", "rural", 8.0, [Vector3(250, 0, 123), Vector3(320, 0, 152), Vector3(390, 0, 196), Vector3(463, 0, 228)])
	# A closed, broad, bank-free race circuit gives vehicles a continuous test loop.
	_add_route("حلبة WISE الصحراوية", "race", 12.0, [Vector3(335, 0, 270), Vector3(374, 0, 225), Vector3(424, 0, 218), Vector3(463, 0, 246), Vector3(470, 0, 300), Vector3(448, 0, 344), Vector3(393, 0, 354), Vector3(350, 0, 325), Vector3(335, 0, 270)])
	_add_route("مدرج المطار", "runway", 32.0, [Vector3(468, 0, -145), Vector3(468, 0, 65)])
	# Local collector road serving the north-east edge of downtown: a connected T and bend.
	_add_route("وصلة الأحياء الشمالية الشرقية", "local", 8.0, [Vector3(72, 0, 96), Vector3(104, 0, 96), Vector3(104, 0, 120)])
	# Two narrow airport access ramps join the existing airport expressway at both ends.
	_add_route("منحدر دخول الطريق السريع للمطار", "rural", 9.0, [Vector3(190, 0, 2), Vector3(216, 0, -22), Vector3(246, 0, -34), Vector3(278, 0, -14)])
	_add_route("منحدر خروج الطريق السريع للمطار", "rural", 9.0, [Vector3(300, 0, -18), Vector3(325, 0, -48), Vector3(364, 0, -52), Vector3(402, 0, -40)])


func _place_complete_road_asset_set() -> void:
	# Every supplied road model is used as scenery on a matching, drivable corridor.
	# Imported colliders are disabled so the project keeps one authoritative road collision mesh.
	var urban_assets := [
			["road-crossroads.glb", Vector3(-72, -0.165, -72), 0.0, 1.0],
			["road-t-junction.glb", Vector3(72, -0.165, 96), 0.0, 1.0],
			["road-straight.glb", Vector3(88, -0.1425, 96), 0.0, 0.9],
			["road-bend.glb", Vector3(104, -0.165, 96), -PI * 0.5, 1.0],
			["sidewalk-block.glb", Vector3(120, -0.165, 112), 0.0, 1.0],
	]
	for entry in urban_assets:
		_add_road_asset(str(entry[0]), entry[1], float(entry[2]), float(entry[3]))
	# High-speed airport approach: surface pieces, two ramp branches, signs and lights.
	_add_road_asset("highway-straight-section.glb", Vector3(143, -0.30, 1.0), PI * 0.5, 0.64)
	_add_road_asset("median-barrier-glare-screen.glb", Vector3(238, 0.79, -6.7), 0.0, 0.82)
	_add_road_asset("twin-arm-highway-light.glb", Vector3(298, 3.60, -30.0), -0.20, 0.55)
	_add_road_asset("highway-curve-section.glb", Vector3(250, -0.09, -9.0), -0.18, 0.34)
	_add_road_asset("highway-on-ramp.glb", Vector3(262, -0.11, -24.0), -0.58, 0.36)
	_add_road_asset("highway-off-ramp.glb", Vector3(350, -0.32, -47.0), -0.22, 0.34)
	_add_road_asset("overhead-sign-gantry.glb", Vector3(320, 3.15, -22.0), -0.20, 0.75)
	_add_road_asset("cantilever-sign-structure.glb", Vector3(343, 2.9, -38.0), -0.20, 0.67)
	# Marine bridge kit: elevated deck, support pier and continuous side guardrails.
	_add_road_asset("elevated-highway-section.glb", Vector3(-466, -2.8, -70), 0.0, 0.55)
	_add_road_asset("highway-bridge-pier.glb", Vector3(-466, -0.55, -70), 0.0, 0.8)
	for x in [-430.0, -451.0, -472.0, -493.0, -514.0]:
		var bridge_y := 2.8 if x >= -487.0 else lerpf(2.8, 1.4, clampf((-x - 487.0) / 32.0, 0.0, 1.0))
		for side in [-1.0, 1.0]:
			_add_road_asset("w-beam-guardrail.glb", Vector3(x, bridge_y + 0.62, -70.0 + side * 7.2), 0.0, 1.0)
	# The existing mountain tunnel route receives a scaled portal at its entrance.
	_add_road_asset("highway-tunnel-portal.glb", Vector3(60, 3.23, -175), 0.0, 0.45)

func _add_road_asset(file_name: String, position: Vector3, yaw: float, scale_value: float) -> void:
	var path := "res://assets/models/roads/" + file_name
	if not ResourceLoader.exists(path):
		push_warning("Missing road model: " + path)
		return
	var packed := load(path) as PackedScene
	if packed == null:
		push_warning("Unable to load road model: " + path)
		return
	var instance := packed.instantiate() as Node3D
	if instance == null:
		return
	var center := _road_asset_bounds_center(instance)
	var anchor := Node3D.new()
	anchor.name = "RoadAsset_" + file_name.trim_suffix(".glb").replace("-", "_")
	anchor.position = position
	anchor.rotation.y = yaw
	anchor.scale = Vector3.ONE * scale_value
	anchor.set_meta("road_asset_source", file_name)
	add_child(anchor)
	instance.position = -center
	anchor.add_child(instance)
	for collision_object in instance.find_children("*", "CollisionObject3D", true, false):
		(collision_object as CollisionObject3D).collision_layer = 0
		(collision_object as CollisionObject3D).collision_mask = 0


func _create_city_asset_pack(sector_id: String) -> void:
	match sector_id:
		"downtown":
			_place_signalized_intersection(Vector3(48, 0, 48))
			_place_signalized_intersection(Vector3(-48, 0, -48))
			_add_city_asset("props/city_furniture/transit/bus-stop.glb", Vector3(78, 0, 18), PI * 0.5)
			_add_city_asset("props/city_furniture/transit/bus-stop.glb", Vector3(-78, 0, -18), -PI * 0.5)
			_add_city_asset("props/city_furniture/commerce/vending-machine.glb", Vector3(81, 0, 21), PI)
			_add_city_asset("props/city_furniture/parks/bike-rack.glb", Vector3(-5, 0, 44), PI * 0.5)
			_add_city_asset("props/city_furniture/parks/litter-bin.glb", Vector3(5, 0, 43))
			_add_city_asset("props/city_furniture/parks/litter-bin.glb", Vector3(-8, 0, 31), PI * 0.5)
			for p in [Vector3(-84, 0, 7), Vector3(84, 0, -7), Vector3(7, 0, 84), Vector3(-7, 0, -84)]:
				_add_city_asset("props/city_furniture/lighting/street-light.glb", p, PI * 0.5, 0.92)
			for p in [Vector3(10, 0, -25), Vector3(-10, 0, 25), Vector3(92, 0, 12), Vector3(-92, 0, -12)]:
				_add_city_asset("props/city_furniture/emergency/fire-hydrant.glb", p, 0.0, 1.1)
			for p in [Vector3(78, 0, 13), Vector3(78, 0, 23), Vector3(-78, 0, -13)]:
				_add_city_asset("props/city_furniture/traffic/parking-meter.glb", p, 0.0)
			for p in [Vector3(90, 0, 12), Vector3(90, 0, 16), Vector3(90, 0, 20), Vector3(-90, 0, -12), Vector3(-90, 0, -16)]:
				_add_city_asset("props/city_furniture/traffic/street-bollard.glb", p, 0.0)
			_add_city_asset("props/city_furniture/signs/street-name-sign.glb", Vector3(79, 0, 8), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/street-name-sign.glb", Vector3(-79, 0, -8), -PI * 0.5)
			_add_city_asset("props/city_furniture/signs/speed-limit-sign.glb", Vector3(103, 0, 5), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/yield-sign.glb", Vector3(96, 0, 102), PI)
		"rich_quarter":
			_add_city_asset("props/city_furniture/transit/bus-stop.glb", Vector3(218, 0, 76), PI * 0.5)
			_add_city_asset("props/city_furniture/commerce/vending-machine.glb", Vector3(220, 0, 77), PI)
			_add_city_asset("props/city_furniture/parks/bike-rack.glb", Vector3(168, 0, 113), PI * 0.5)
			_add_city_asset("props/city_furniture/parks/litter-bin.glb", Vector3(163, 0, 113))
			_add_city_asset("props/city_furniture/parks/litter-bin.glb", Vector3(191, 0, 143))
			_add_city_asset("props/city_furniture/signs/speed-limit-sign.glb", Vector3(118, 0, 64), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/yield-sign.glb", Vector3(235, 0, 80), -PI * 0.5)
			_add_city_asset("props/city_furniture/signs/street-name-sign.glb", Vector3(220, 0, 77), PI * 0.5)
			_add_city_asset("props/city_furniture/emergency/fire-hydrant.glb", Vector3(122, 0, 64), 0.0, 1.1)
			_add_city_asset("props/city_furniture/emergency/fire-hydrant.glb", Vector3(247, 0, 111), 0.0, 1.1)
			_add_city_asset("props/city_furniture/traffic/parking-meter.glb", Vector3(214, 0, 77))
			_add_city_asset("props/city_furniture/service/wheelie-bin.glb", Vector3(215, 0, 143), PI * 0.5)
			_add_city_asset("props/city_furniture/lighting/street-light.glb", Vector3(122, 0, 66), 0.0, 0.92)
			_add_city_asset("props/city_furniture/lighting/street-light.glb", Vector3(240, 0, 110), PI, 0.92)
		"old_town":
			_add_city_asset("props/city_furniture/transit/bus-stop.glb", Vector3(-198, 0, 120), PI * 0.5)
			_add_city_asset("props/city_furniture/commerce/vending-machine.glb", Vector3(-190, 0, 121), PI)
			_add_city_asset("props/city_furniture/service/dumpster.glb", Vector3(-252, 0, 164), PI * 0.5)
			_add_city_asset("props/city_furniture/service/dumpster.glb", Vector3(-145, 0, 102), -PI * 0.5)
			_add_city_asset("props/city_furniture/service/wheelie-bin.glb", Vector3(-229, 0, 157))
			_add_city_asset("props/city_furniture/service/wheelie-bin.glb", Vector3(-168, 0, 112), PI * 0.5)
			_add_city_asset("props/city_furniture/parks/litter-bin.glb", Vector3(-198, 0, 109))
			_add_city_asset("props/city_furniture/parks/bike-rack.glb", Vector3(-202, 0, 109), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/stop-sign.glb", Vector3(-262, 0, 157), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/yield-sign.glb", Vector3(-124, 0, 99), PI)
			_add_city_asset("props/city_furniture/signs/street-name-sign.glb", Vector3(-217, 0, 154), PI * 0.5)
			_add_city_asset("props/city_furniture/traffic/parking-meter.glb", Vector3(-178, 0, 114))
			for p in [Vector3(-252, 0, 141), Vector3(-214, 0, 127), Vector3(-176, 0, 114), Vector3(-138, 0, 105)]:
				_add_city_asset("props/city_furniture/lighting/street-light.glb", p, PI * 0.5, 0.92)
			for p in [Vector3(-250, 0, 160), Vector3(-166, 0, 111)]:
				_add_city_asset("props/city_furniture/emergency/fire-hydrant.glb", p, 0.0, 1.1)
		"port_industry":
			# A single freight spur runs parallel to the dock frontage, clear of the drivable access road.
			for i in range(15):
				_add_city_asset("roads/railway-track.glb", Vector3(-453 + i * 6, 0.02, -112), PI * 0.5)
			_add_city_asset("props/city_furniture/service/dumpster.glb", Vector3(-350, 0, -77), PI * 0.5)
			_add_city_asset("props/city_furniture/service/wheelie-bin.glb", Vector3(-326, 0, -81))
			_add_city_asset("props/city_furniture/traffic/concrete-barrier.glb", Vector3(-456, 0, -100), PI * 0.5)
			_add_city_asset("props/city_furniture/traffic/concrete-barrier.glb", Vector3(-432, 0, -100), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/speed-limit-sign.glb", Vector3(-372, 0, -82), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/stop-sign.glb", Vector3(-404, 0, -82), -PI * 0.5)
			_add_city_asset("props/city_furniture/emergency/fire-hydrant.glb", Vector3(-310, 0, -76), 0.0, 1.1)
			_add_city_asset("props/city_furniture/lighting/street-light.glb", Vector3(-340, 0, -72), PI * 0.5, 0.92)
			_add_city_asset("props/city_furniture/lighting/street-light.glb", Vector3(-300, 0, -60), PI * 0.5, 0.92)
		"airport":
			_add_city_asset("props/city_furniture/transit/bus-stop.glb", Vector3(431, 0, -50), PI * 0.5)
			_add_city_asset("props/city_furniture/commerce/vending-machine.glb", Vector3(435, 0, -49), PI)
			_add_city_asset("props/city_furniture/traffic/concrete-barrier.glb", Vector3(405, 0, -28), PI * 0.5)
			_add_city_asset("props/city_furniture/traffic/concrete-barrier.glb", Vector3(412, 0, -28), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/speed-limit-sign.glb", Vector3(420, 0, -29), PI * 0.5)
			_add_city_asset("props/city_furniture/signs/street-name-sign.glb", Vector3(482, 0, -8), PI)
			_add_city_asset("props/city_furniture/emergency/fire-hydrant.glb", Vector3(440, 0, -29), 0.0, 1.1)
			_add_city_asset("props/city_furniture/parks/litter-bin.glb", Vector3(428, 0, -29))
			_add_city_asset("props/city_furniture/lighting/street-light.glb", Vector3(410, 0, -50), PI * 0.5, 0.92)
			_add_city_asset("props/city_furniture/lighting/street-light.glb", Vector3(465, 0, -22), -PI * 0.5, 0.92)
		_:
			pass


## User material integration: selected landmarks stream with their matching district.
## The complete pack remains indexed in assets/models/user_pack for interiors and garages.
func _create_user_asset_landmarks(sector_id: String) -> void:
	var entries: Array = []
	match sector_id:
		"downtown":
			entries = [["faction_buildings/city-police-station.glb", Vector3(-24, 0, 22), 0.55], ["landmarks/مبنا بي شقق كثيرة/glass-hotel-tower.glb", Vector3(126, 0, -48), 0.42], ]
		"rich_quarter":
			entries = [
				["landmarks/فندق منتجع شاطئ/beach-resort-hotel.glb", Vector3(180, 0, 146), 0.55],
				["landmarks/مبنا بي شقق كثيرة/glass-hotel-tower.glb", Vector3(228, 0, 70), 0.48],
				["buildings/مبنى سكاني رقم 1/apartment-block-01.glb", Vector3(128, 0, 164), 0.58],
				["buildings/مبنى سكاني رقم 2/apartment-block-02 (1).glb", Vector3(235, 0, 184), 0.58]
			]
		"old_town":
			entries = [["buildings/مبنى سكاني رقم 1/apartment-block-01.glb", Vector3(-220, 0, 104), 0.72], ["buildings/مبنى سكاني رقم 2/apartment-block-02 (1).glb", Vector3(-182, 0, 148), 0.72]]
		"winter":
			entries = [["landmarks/قصر/domed-palace.glb", Vector3(11, 0, -442), 0.52]]
	for entry in entries:
		_add_user_asset(str(entry[0]), entry[1], float(entry[2]))


## User-supplied V48 models, placed into the existing streamed districts.
## target is a maximum fit envelope in metres; imported collision is disabled because
## the existing world owns authoritative roads/building blockers and interaction zones.
func _create_new_material_landmarks(sector_id: String) -> void:
	var entries: Array = []
	match sector_id:
		"downtown":
			entries = [
				{"asset": "buildings/hospital_building", "position": Vector3(14, 0, -14), "target": Vector3(34, 22, 28)},
				{"asset": "buildings/workshop_building", "position": Vector3(82, 0, -48), "target": Vector3(26, 14, 20), "label": "WISE AUTO SERVICE"},
				{"asset": "hospital/parking_lot", "position": Vector3(45, 0, -14), "target": Vector3(36, 0, 24)},
				{"asset": "hospital/parking_garage", "position": Vector3(90, 0, -14), "target": Vector3(42, 17, 30)},
				{"asset": "environment/tiered_fountain", "position": Vector3(0, 0, 35), "target": Vector3(8, 0, 8)}
			]
		"rich_quarter":
			entries = [
				{"asset": "buildings/apartment_block", "position": Vector3(234, 0, 138), "target": Vector3(26, 22, 23), "label": "واحة ريزيدنس"},
				{"asset": "environment/jet_fountain", "position": Vector3(180, 0, 117), "target": Vector3(7, 0, 7)},
				{"asset": "environment/dandelion_patch", "position": Vector3(168, 0, 145), "target": Vector3(18, 0, 14)},
				{"asset": "environment/banana_plant", "position": Vector3(196, 0, 129), "target": Vector3(5, 7, 5)}
			]
		"old_town":
			entries = [
				{"asset": "buildings/corner_shop_block", "position": Vector3(-276, 0, 82), "target": Vector3(28, 15, 22), "label": "سوق الحي القديم"},
				{"asset": "environment/urn_fountain", "position": Vector3(-207, 0, 83), "target": Vector3(4, 0, 4)},
				{"asset": "environment/obelisk_fountain", "position": Vector3(-195, 0, 83), "target": Vector3(5, 0, 5)},
				{"asset": "roads/expressway_straight", "position": Vector3(-150, 3.5, 0), "target": Vector3(12, 0, 150)},
				{"asset": "roads/expressway_sound_barrier", "position": Vector3(-156, 3.5, 0), "target": Vector3(2, 7, 150)},
				{"asset": "roads/expressway_sound_barrier", "position": Vector3(-144, 3.5, 0), "target": Vector3(2, 7, 150)},
				{"asset": "roads/expressway_curve_30", "position": Vector3(-150, 3.5, -70), "target": Vector3(34, 8, 34), "yaw": PI},
				{"asset": "roads/expressway_ramp", "position": Vector3(-150, 0, 99), "target": Vector3(14, 10, 34)}
			]
		"airport":
			entries = [
				{"asset": "buildings/aircraft_hangar", "position": Vector3(505, 0, -105), "target": Vector3(52, 24, 40), "label": "AIRCRAFT HANGAR 01"}
			]
		_:
			pass
	for entry in entries:
		var path := "res://assets/models/user_pack/new_city_bundle/" + str(entry.asset) + ".glb"
		var position: Vector3 = entry.position
		var target: Vector3 = entry.target
		var yaw := float(entry.get("yaw", 0.0))
		var instance: Node3D = USER_MATERIAL_FITTER.create_fitted(path, position, target, yaw)
		if not is_instance_valid(instance):
			continue
		instance.set_meta("material_id", str(entry.asset).get_file())
		add_child(instance)
		if str(entry.asset).begins_with("buildings/") or str(entry.asset) == "hospital/parking_garage":
			var fitted_bounds: Vector3 = instance.get_meta("fitted_bounds", target)
			var blocker := StaticBody3D.new()
			blocker.name = "UserBuildingBlocker_" + str(entry.asset).get_file()
			blocker.position = position + Vector3(0, fitted_bounds.y * 0.5, 0)
			blocker.rotation.y = yaw
			var blocker_shape := CollisionShape3D.new()
			var blocker_box := BoxShape3D.new()
			blocker_box.size = Vector3(maxf(fitted_bounds.x, 0.5), maxf(fitted_bounds.y, 1.0), maxf(fitted_bounds.z, 0.5))
			blocker_shape.shape = blocker_box
			blocker.add_child(blocker_shape)
			add_child(blocker)
		if entry.has("label"):
			var sign := Label3D.new()
			sign.name = "UserMaterialSign_" + str(entry.asset).get_file()
			sign.text = str(entry.label)
			sign.position = position + Vector3(0, maxf(target.y, 6.0) + 1.0, 0)
			sign.font_size = 28
			sign.outline_size = 6
			sign.modulate = Color(0.92, 0.96, 0.98)
			add_child(sign)


## Distinct CC0 architectural landmarks; one authored model per location, streamed with its district.
## These are static exterior landmarks. Existing faction/interior systems remain responsible for usable interiors.
func _create_cc0_asset_landmarks(sector_id: String) -> void:
	var entries: Array[Dictionary] = []
	match sector_id:
		"downtown":
			entries = [
				{"id": "art-deco-skyscraper", "position": Vector3(150, 0, -105), "target": Vector3(20, 52, 20)},
				{"id": "city-block-corner-building", "position": Vector3(165, 0, 30), "target": Vector3(28, 28, 24)},
				{"id": "neoclassical-bank-building", "position": Vector3(-72, 0, 38), "target": Vector3(24, 18, 22)},
				{"id": "hotel-building", "position": Vector3(210, 0, -75), "target": Vector3(28, 30, 24)},
				{"id": "modern-office-skyscraper", "position": Vector3(80, 0, -155), "target": Vector3(22, 48, 22)},
				{"id": "large-city-hospital", "position": Vector3(-95, 0, -120), "target": Vector3(52, 24, 46)},
				{"id": "hospital-building", "position": Vector3(34, 0, -60), "target": Vector3(28, 24, 22)}
			]
		"rich_quarter":
			entries = [
				{"id": "apartment-tower-block", "position": Vector3(130, 0, 205), "target": Vector3(26, 48, 22)},
				{"id": "brick-apartment-building", "position": Vector3(255, 0, 145), "target": Vector3(26, 24, 20)},
				{"id": "shopping-mall-building", "position": Vector3(285, 0, 25), "target": Vector3(40, 18, 40)},
				{"id": "restaurant-building", "position": Vector3(195, 0, 165), "target": Vector3(22, 12, 18)}
			]
		"old_town":
			entries = [
				{"id": "police-station-building", "position": Vector3(-280, 0, 135), "target": Vector3(28, 18, 22)}
			]
		"airport":
			entries = [
				{"id": "airport-terminal-building", "position": Vector3(475, 0, -145), "target": Vector3(80, 24, 40)}
			]
		_:
			pass

	for entry in entries:
		var asset_id := str(entry["id"])
		var position: Vector3 = entry["position"]
		var target: Vector3 = entry["target"]
		var yaw := float(entry.get("yaw", 0.0))
		var instance: Node3D = CC0_ASSET_FACTORY.add_model(self, "buildings", asset_id, position, target, yaw)
		if not is_instance_valid(instance):
			continue
		instance.add_to_group("world_cc0_building_landmarks")
		var fitted_bounds: Vector3 = instance.get_meta("fitted_bounds", target)
		_register_building(position, fitted_bounds)
		print("[CC0Landmark] streamed id=%s bounds=%s" % [asset_id, str(fitted_bounds)])


## Commercial and social venues inspired by the real Medéa city layout.
## Each building is streamed with its district; interactive entrances are resolved by main.gd.
func _create_commercial_venues(sector_id: String) -> void:
	var venues: Array[Dictionary] = []
	match sector_id:
		"downtown":
			venues = [
				{"id":"city_car_market","label":"سوق السيارات المستعملة • USED CARS","asset":"buildings/corner_shop_block","position":Vector3(-14,0,-14),"target":Vector3(28,14,22),"yaw":0.0},
				{"id":"standard_dealership","label":"معرض وايز للسيارات • STANDARD","asset":"buildings/corner_shop_block","position":Vector3(112,0,30),"target":Vector3(34,15,25),"yaw":0.0},
				{"id":"city_theatre","label":"مسرح وايز الوطني • THEATRE","asset":"landmarks/قصر/domed-palace","position":Vector3(62,0,14),"target":Vector3(32,18,26),"yaw":0.0},
				{"id":"vehicle_auction","label":"قاعة مزاد المركبات • AUCTION","asset":"buildings/workshop_building","position":Vector3(-120,0,-20),"target":Vector3(32,14,24),"yaw":0.0},
				{"id":"investment_exchange","label":"مركز الاستثمار والتداول • EXCHANGE","asset":"landmarks/مبنا بي شقق كثيرة/glass-hotel-tower","position":Vector3(62,0,-14),"target":Vector3(32,26,26),"yaw":0.0},
				{"id":"restaurant_row","label":"مطاعم وسط المدية • RESTAURANTS","asset":"roads/صف المطاعم/restaurant-row","position":Vector3(150,0,-100),"target":Vector3(30,10,20),"yaw":0.0}
			]
		"rich_quarter":
			venues = [
				{"id":"luxury_dealership","label":"معرض وايز الفاخر • LUXURY","asset":"landmarks/مبنا بي شقق كثيرة/glass-hotel-tower","position":Vector3(300,0,88),"target":Vector3(36,27,30),"yaw":0.0},
				{"id":"legendary_dealership","label":"معرض السيارات الأسطورية • LEGENDARY","asset":"landmarks/فندق منتجع شاطئ/beach-resort-hotel","position":Vector3(300,0,190),"target":Vector3(38,18,27),"yaw":0.0}
			]
		"old_town":
			venues = [
				{"id":"motorcycle_dealership","label":"معرض الدراجات النارية • MOTO","asset":"buildings/workshop_building","position":Vector3(-268,0,172),"target":Vector3(32,15,25),"yaw":0.0},
				{"id":"night_lounge","label":"ردهة وايز • LOUNGE","asset":"buildings/corner_shop_block","position":Vector3(-150,0,190),"target":Vector3(25,13,20),"yaw":0.0},
				{"id":"gang_headquarters","label":"مقر العصابة • CREW HQ","asset":"buildings/workshop_building","position":Vector3(-260,0,225),"target":Vector3(34,16,27),"yaw":0.0}
			]
		"desert":
			venues = [
				{"id":"sports_dealership","label":"معرض السيارات الرياضية • PERFORMANCE","asset":"buildings/workshop_building","position":Vector3(412,0,342),"target":Vector3(40,17,30),"yaw":0.0}
			]
		_:
			pass
	for venue in venues:
		_add_commercial_venue(venue)


func _add_commercial_venue(venue: Dictionary) -> void:
	var relative_asset := str(venue.get("asset", ""))
	var asset_path := "res://assets/models/user_pack/new_city_bundle/" + relative_asset + ".glb"
	if relative_asset.begins_with("landmarks/") or relative_asset.begins_with("roads/صف المطاعم/"):
		asset_path = "res://assets/models/user_pack/" + relative_asset + ".glb"
	var position: Vector3 = venue.get("position", Vector3.ZERO)
	var target: Vector3 = venue.get("target", Vector3(24,12,18))
	var yaw := float(venue.get("yaw", 0.0))
	var fitted: Node3D = USER_MATERIAL_FITTER.create_fitted(asset_path, position, target, yaw)
	if not is_instance_valid(fitted):
		push_warning("[CommercialVenue] Missing or invalid licensed building: " + asset_path)
		return
	fitted.name = "CommercialVenue_" + str(venue.get("id", "venue"))
	fitted.set_meta("venue_id", str(venue.get("id", "")))
	fitted.set_meta("venue_asset", asset_path)
	fitted.add_to_group("city_commercial_venues")
	add_child(fitted)
	var sign := Label3D.new()
	sign.name = "CommercialVenueSign_" + str(venue.get("id", "venue"))
	sign.text = str(venue.get("label", "WISE CITY"))
	sign.position = position + Vector3(0, maxf(target.y, 7.0) + 1.0, -target.z * 0.48)
	sign.rotation.y = yaw
	sign.font_size = 34
	sign.outline_size = 7
	sign.pixel_size = 0.009
	sign.modulate = Color(0.96, 0.84, 0.58)
	sign.add_to_group("city_commercial_venue_signs")
	add_child(sign)
	var blocker := StaticBody3D.new()
	blocker.name = "CommercialVenueBlocker_" + str(venue.get("id", "venue"))
	blocker.position = position + Vector3(0, target.y * 0.5, 0)
	blocker.rotation.y = yaw
	var shape := CollisionShape3D.new()
	var bounds := BoxShape3D.new()
	bounds.size = Vector3(maxf(2.0,target.x * 0.88), maxf(3.0,target.y), maxf(2.0,target.z * 0.88))
	shape.shape = bounds
	blocker.add_child(shape)
	add_child(blocker)
	_register_building(position, target)
	for side in [-1.0, 1.0]:
		_add_parking_bay(position + Vector3(side * target.x * 0.65, 0.09, target.z * 0.68), Vector2(4.6, 7.4))
	print("[CommercialVenue] streamed id=%s asset=%s" % [str(venue.get("id","")), asset_path])


func _add_user_asset(relative_path: String, position: Vector3, scale_value: float) -> void:
	var path := "res://assets/models/user_pack/" + relative_path
	if not ResourceLoader.exists(path):
		push_warning("Missing user asset: " + path)
		return
	var packed := load(path) as PackedScene
	if packed == null:
		return
	var instance := packed.instantiate() as Node3D
	if instance == null:
		return
	var anchor := Node3D.new()
	anchor.name = "UserAsset_" + relative_path.get_file().trim_suffix(".glb").replace("-", "_")
	anchor.position = position
	anchor.scale = Vector3.ONE * scale_value
	anchor.set_meta("user_asset_source", relative_path)
	anchor.add_to_group("world_user_landmark")
	add_child(anchor)
	anchor.add_child(instance)
	for collision_object in instance.find_children("*", "CollisionObject3D", true, false):
		(collision_object as CollisionObject3D).collision_layer = 0
		(collision_object as CollisionObject3D).collision_mask = 0


func _place_signalized_intersection(center: Vector3) -> void:
	var corners := [
		{"offset": Vector3(-5.3, 0, -5.3), "yaw": 0.0},
		{"offset": Vector3(5.3, 0, -5.3), "yaw": PI * 0.5},
		{"offset": Vector3(5.3, 0, 5.3), "yaw": PI},
		{"offset": Vector3(-5.3, 0, 5.3), "yaw": -PI * 0.5},
	]
	for corner in corners:
		_add_city_asset("props/city_furniture/traffic/traffic-signal.glb",
			center + corner["offset"], float(corner["yaw"]), 0.82)


func _add_city_asset(relative_path: String, position: Vector3, yaw: float = 0.0,
		scale_value: float = 1.0) -> Node3D:
	var path := CITY_MODEL_ROOT + relative_path
	var packed := _city_asset_scenes.get(path) as PackedScene
	if packed == null:
		if not ResourceLoader.exists(path):
			push_warning("Missing city asset: " + path)
			return null
		packed = load(path) as PackedScene
		if packed == null:
			push_warning("Unable to load city asset: " + path)
			return null
		_city_asset_scenes[path] = packed
	var visual := packed.instantiate() as Node3D
	if visual == null:
		push_warning("City asset root is not Node3D: " + path)
		return null
	var bounds := _city_asset_bounds(visual)
	if bounds.size.length_squared() < 0.001:
		visual.free()
		push_warning("City asset has no measurable mesh bounds: " + path)
		return null
	var anchor := Node3D.new()
	_city_asset_serial += 1
	anchor.name = "CityAsset_%s_%03d" % [relative_path.get_file().trim_suffix(".glb").replace("-", "_"), _city_asset_serial]
	anchor.position = position
	anchor.rotation.y = yaw
	anchor.scale = Vector3.ONE * scale_value
	anchor.set_meta("city_asset_source", relative_path)
	add_child(anchor)
	# Centre the horizontal pivot and seat the lowest mesh point exactly on the district ground.
	visual.position = Vector3(-bounds.get_center().x, -bounds.position.y, -bounds.get_center().z)
	anchor.add_child(visual)
	for collision_object in visual.find_children("*", "CollisionObject3D", true, false):
		(collision_object as CollisionObject3D).collision_layer = 0
		(collision_object as CollisionObject3D).collision_mask = 0
	return anchor


func _city_asset_bounds(root_node: Node3D) -> AABB:
	var bounds := AABB()
	var found := false
	var pending: Array = [{"node": root_node, "transform": Transform3D.IDENTITY}]
	while not pending.is_empty():
		var item: Dictionary = pending.pop_back()
		var node: Node = item["node"]
		var transform: Transform3D = item["transform"]
		if node != root_node and node is Node3D:
			transform = transform * (node as Node3D).transform
		if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
			var mesh_aabb: AABB = (node as MeshInstance3D).mesh.get_aabb()
			for ix in range(2):
				for iy in range(2):
					for iz in range(2):
						var corner := mesh_aabb.position + Vector3(mesh_aabb.size.x * ix,
							mesh_aabb.size.y * iy, mesh_aabb.size.z * iz)
						var point: Vector3 = transform * corner
						if not found:
							bounds = AABB(point, Vector3.ZERO)
							found = true
						else:
							bounds = bounds.expand(point)
		for child in node.get_children():
			pending.append({"node": child, "transform": transform})
	return bounds

func _road_asset_bounds_center(root_node: Node3D) -> Vector3:
	var bounds := AABB()
	var found := false
	var pending: Array = [{"node": root_node, "transform": Transform3D.IDENTITY}]
	while not pending.is_empty():
		var item: Dictionary = pending.pop_back()
		var node: Node = item["node"]
		var transform: Transform3D = item["transform"]
		if node != root_node and node is Node3D:
			transform = transform * (node as Node3D).transform
		if node is MeshInstance3D and (node as MeshInstance3D).mesh != null:
			var mesh_aabb: AABB = (node as MeshInstance3D).mesh.get_aabb()
			for ix in range(2):
				for iy in range(2):
					for iz in range(2):
						var corner := mesh_aabb.position + Vector3(mesh_aabb.size.x * ix, mesh_aabb.size.y * iy, mesh_aabb.size.z * iz)
						var point := transform * corner
						if not found:
							bounds = AABB(point, Vector3.ZERO)
							found = true
						else:
							bounds = bounds.expand(point)
		for child in node.get_children():
			pending.append({"node": child, "transform": transform})
	return bounds.get_center() if found else Vector3.ZERO

func get_road_asset_usage_summary() -> Dictionary:
	var assets: Array[String] = []
	for child in get_children():
		if child.has_meta("road_asset_source"):
			assets.append(str(child.get_meta("road_asset_source")))
	assets.sort()
	var unique_assets: Array[String] = []
	for asset in assets:
		if asset not in unique_assets:
			unique_assets.append(asset)
	return {"count": assets.size(), "unique_model_count": unique_assets.size(),
		"models": assets, "unique_models": unique_assets}

func _add_route(label: String, road_type: String, width: float, points: Array) -> void:
	if points.size() < 2:
		return
	var p: Array[Vector3] = []
	for point in points:
		p.append(point as Vector3)
	var route_width := width
	var edge_width := 1.25 if road_type in ["highway", "bridge", "runway"] else 0.7
	for i in range(p.size() - 1):
		var a := p[i]
		var b := p[i + 1]
		var flat_delta := Vector3(b.x - a.x, 0, b.z - a.z)
		var length := flat_delta.length()
		if length < 0.1:
			continue
		var side := Vector3(-flat_delta.z, 0, flat_delta.x).normalized()
		var aa := a + Vector3(0, 0.08, 0)
		var bb := b + Vector3(0, 0.08, 0)
		_add_road_quad(_shoulder_tool, aa, bb, route_width * 0.5 + edge_width, Vector3.UP, null)
		_add_road_quad(_road_tool, aa + Vector3(0, 0.035, 0), bb + Vector3(0, 0.035, 0), route_width * 0.5, Vector3.UP, null)
		var face_height_a := aa.y + 0.035
		var face_height_b := bb.y + 0.035
		var left_a := Vector3(a.x, face_height_a, a.z) + side * (route_width * 0.5)
		var right_a := Vector3(a.x, face_height_a, a.z) - side * (route_width * 0.5)
		var left_b := Vector3(b.x, face_height_b, b.z) + side * (route_width * 0.5)
		var right_b := Vector3(b.x, face_height_b, b.z) - side * (route_width * 0.5)
		_road_faces.append(left_a); _road_faces.append(left_b); _road_faces.append(right_b)
		_road_faces.append(left_a); _road_faces.append(right_b); _road_faces.append(right_a)
		if road_type != "runway":
			_add_road_edge_lines(a, b, side, route_width, road_type)
			if road_type in ["highway", "arterial", "local", "race"]:
				var dash_len := 4.2 if road_type in ["highway", "arterial"] else 2.6
				var dash_gap := 15.0 if road_type in ["highway", "arterial"] else 11.0
				var lane_offsets: Array[float] = [0.0]
				if road_type in ["highway", "arterial"]:
					# Two carriageways with separate lane guides on either side of the median.
					lane_offsets = [-route_width * 0.24, route_width * 0.24]
				for lane_offset in lane_offsets:
					var cursor := 7.0
					while cursor + dash_len < length:
						var center_a := a.lerp(b, cursor / length) + side * lane_offset
						var center_b := a.lerp(b, (cursor + dash_len) / length) + side * lane_offset
						_add_road_quad(_marking_tool, center_a + Vector3(0, 0.16, 0), center_b + Vector3(0, 0.16, 0), 0.09, Vector3.UP, null)
						cursor += dash_gap
				if road_type in ["highway", "bridge"]:
					_add_route_median(a, b, length)

		if road_type == "race":
			_add_road_edge_lines(a, b, side, route_width * 0.80, "race_edge")
		_road_records.append({"name": label, "type": road_type, "width": route_width,
			"from": a, "to": b, "length": length})


func _add_route_median(a: Vector3, b: Vector3, length: float) -> void:
	if not ResourceLoader.exists(ROAD_MEDIAN_PATH):
		return
	var packed := load(ROAD_MEDIAN_PATH) as PackedScene
	if packed == null:
		return
	# Imported 12 m glare-screen sections follow the route centerline; joints are kept loose at bends.
	var direction := Vector3(b.x - a.x, 0.0, b.z - a.z).normalized()
	var yaw := atan2(-direction.z, direction.x)
	var count := int(floor(length / 13.0))
	for i in range(count):
		var along := (float(i) + 0.5) * length / float(count)
		var center := a.lerp(b, along / length) + Vector3(0.0, 0.02, 0.0)
		var median := packed.instantiate() as Node3D
		if median == null:
			continue
		median.name = "HighwayMedianBarrier"
		median.position = center
		median.rotation.y = yaw
		median.scale = Vector3.ONE * 0.82
		add_child(median)

func _add_road_quad(tool: SurfaceTool, a: Vector3, b: Vector3, half_width: float, normal: Vector3, uv_span: Variant) -> void:
	var d := Vector3(b.x - a.x, 0, b.z - a.z)
	if d.length_squared() < 0.0001:
		return
	var side := Vector3(-d.z, 0, d.x).normalized() * half_width
	var la := a + side
	var ra := a - side
	var lb := b + side
	var rb := b - side
	tool.set_normal(normal); tool.add_vertex(la)
	tool.set_normal(normal); tool.add_vertex(rb)
	tool.set_normal(normal); tool.add_vertex(lb)
	tool.set_normal(normal); tool.add_vertex(la)
	tool.set_normal(normal); tool.add_vertex(ra)
	tool.set_normal(normal); tool.add_vertex(rb)


func _add_road_edge_lines(a: Vector3, b: Vector3, side: Vector3, road_width: float, road_type: String) -> void:
	var edge_color_y := 0.16
	var line_half := 0.055 if road_type == "race_edge" else 0.045
	for direction in [-1.0, 1.0]:
		var offset: Vector3 = side * (road_width * 0.5 - 0.42) * float(direction)
		var ea: Vector3 = a + offset + Vector3(0, edge_color_y, 0)
		var eb: Vector3 = b + offset + Vector3(0, edge_color_y, 0)
		_add_road_quad(_marking_tool, ea, eb, line_half,
			Vector3.UP, null)


func _create_regions() -> void:
	_create_downtown_landmarks()
	_create_residential_districts()
	_create_industrial_port()
	_create_airport()
	_create_desert_race_hub()
	_create_mountain_base()
	_create_winter_city()
	_create_wayfinding_signs()


func _create_downtown_landmarks() -> void:
	# Distinctive stepped, glass-and-stone skyline instead of identical blocks.
	_add_tower(Vector3(143, 0, -60), 18.0, 78.0, 11.0, 0)
	_add_tower(Vector3(169, 0, -85), 15.0, 58.0, 12.0, 1)
	_add_tower(Vector3(197, 0, -59), 14.0, 46.0, 11.0, 2)
	_add_tower(Vector3(174, 0, -34), 17.0, 54.0, 10.0, 3)
	_add_custom_landmark("مركز البلدية", Vector3(-86, 0, 52), Vector3(24, 13, 18), Color(0.68, 0.64, 0.54), true)
	_add_custom_landmark("مقر الحكومة", Vector3(-80, 0, 16), Vector3(20, 18, 18), Color(0.46, 0.55, 0.58), true)
	_add_custom_landmark("سوق وايز التجاري", Vector3(84, 0, -50), Vector3(27, 16, 19), Color(0.47, 0.56, 0.51), false)
	_add_region("وسط المدينة", "منطقة عامة", "public", Vector3(0, 0, -42), Vector3(206, 12, 156), Color(0.12, 0.74, 0.75))


func _add_tower(center: Vector3, width: float, height: float, depth: float, variant: int) -> void:
	var base_size := Vector3(width, height * 0.55, depth)
	_add_box("stone", center + Vector3(0, base_size.y * 0.5, 0), base_size)
	_add_box("glass", center + Vector3(0, height * 0.50, 0), Vector3(width * 0.93, height * 0.38, depth * 0.92))
	_add_box("stone", center + Vector3(0, height * 0.72, 0), Vector3(width * 0.87, height * 0.055, depth * 0.86))
	_add_box("glass", center + Vector3(0, height * 0.88, 0), Vector3(width * 0.78, height * 0.28, depth * 0.78))
	_add_box("metal", center + Vector3(0, height + 1.4, 0), Vector3(width * 0.42, 2.8, depth * 0.45))
	# Deep vertical fins and bright floor bands give the skyline a readable silhouette.
	for i in range(5):
		var x := -width * 0.43 + float(i) * width * 0.215
		_add_box("metal", center + Vector3(x, height * 0.54, -depth * 0.51), Vector3(0.28, height * 0.52, 0.34))
		_add_box("paint", center + Vector3(0, height * (0.16 + float(i) * 0.14), -depth * 0.515), Vector3(width * 0.88, 0.18, 0.12))
	_register_building(center, Vector3(width, height, depth))


func _create_residential_districts() -> void:
	_build_rich_residential()
	_build_old_residential()


func _build_rich_residential() -> void:
	# Affluent gardens: larger stepped villas, garages, walls, pergolas and private parking.
	var rich_colors := [Color(0.77, 0.71, 0.60), Color(0.66, 0.73, 0.71), Color(0.76, 0.68, 0.54), Color(0.58, 0.68, 0.70)]
	for i in range(12):
		var row := i / 4
		var col := i % 4
		var x := 126.0 + float(col) * 27.0
		var z := 80.0 + float(row) * 29.0
		_build_villa(Vector3(x, 0, z), rich_colors[i % rich_colors.size()], 11.5 + float(i % 3), 9.0 + float(i % 2) * 2.0)
		_add_box("stone", Vector3(x, 0.35, z + 8.5), Vector3(13.0, 0.7, 0.35))
		_add_parking_bay(Vector3(x - 5.0, 0.09, z + 12.0), Vector2(4.5, 6.5))
	_add_tree(Vector3(167, 0, 114), 0.9)
	_add_tree(Vector3(192, 0, 143), 1.0)


func _build_old_residential() -> void:
	# Older, crowded quarter: narrow homes, small shops, balconies and fabric shade awnings.
	var old_colors := [Color(0.69, 0.49, 0.34), Color(0.75, 0.64, 0.47), Color(0.56, 0.50, 0.41), Color(0.68, 0.57, 0.47)]
	for i in range(22):
		var row := i / 6
		var col := i % 6
		var x := -244.0 + float(col) * 19.0
		var z := 95.0 + float(row) * 18.0
		var center := Vector3(x, 0, z)
		var apartment_path := ""
		match i:
			3, 16: apartment_path = "buildings/apartment_blocks/apartment-block-01.glb"
			9, 20: apartment_path = "buildings/apartment_blocks/apartment-block-02.glb"
		if apartment_path.is_empty():
			_build_walkup(center, old_colors[i % old_colors.size()], 7.4 + float(i % 3), 8.0)
		else:
			_add_city_asset(apartment_path, center, PI if row % 2 == 1 else 0.0)
			var prefab_size := Vector3(14.72, 23.18, 13.61) if apartment_path.contains("01") else Vector3(11.22, 19.98, 12.61)
			_register_building(center, prefab_size)
		if i % 2 == 0:
			_add_box("paint", Vector3(x, 2.9, z - 4.2), Vector3(6.0, 0.24, 1.8))
			_add_box("metal", Vector3(x, 2.72, z - 5.05), Vector3(5.6, 0.10, 0.12))
		_add_parking_bay(Vector3(x, 0.09, z + 6.0), Vector2(3.5, 5.6))
	_add_tree(Vector3(-196, 0, 142), 0.8)


func _build_villa(center: Vector3, wall_color: Color, width: float, depth: float) -> void:
	var floors := 2.0
	var body_h := 6.2
	_add_box("villa_%s" % wall_color.to_html(), center + Vector3(0, body_h * 0.5, 0), Vector3(width, body_h, depth))
	_add_box("stone", center + Vector3(0, 0.22, 0), Vector3(width + 0.65, 0.44, depth + 0.55))
	_add_box("glass", center + Vector3(0, 4.85, -depth * 0.5 - 0.08), Vector3(width * 0.30, 1.8, 0.14))
	_add_box("glass", center + Vector3(-width * 0.31, 2.9, -depth * 0.5 - 0.09), Vector3(width * 0.22, 1.55, 0.14))
	_add_box("glass", center + Vector3(width * 0.31, 2.9, -depth * 0.5 - 0.09), Vector3(width * 0.22, 1.55, 0.14))
	_add_box("metal", center + Vector3(0, 4.8, -depth * 0.5 - 0.25), Vector3(width * 0.48, 0.18, 1.2))
	_add_gable_roof(center, width + 0.8, depth + 0.8, body_h, 1.7, variant_color(wall_color))
	_add_box("stone", center + Vector3(-width * 0.39, 1.15, -depth * 0.5 - 0.11), Vector3(0.34, 2.3, 0.35))
	_add_box("stone", center + Vector3(width * 0.39, 1.15, -depth * 0.5 - 0.11), Vector3(0.34, 2.3, 0.35))
	_register_building(center, Vector3(width + 1, 8, depth + 1))


func _build_walkup(center: Vector3, wall_color: Color, width: float, depth: float) -> void:
	var floors := 3.0 + float(_rng.randi_range(0, 1))
	var height := 3.0 * floors
	_add_box("walkup_%s" % wall_color.to_html(), center + Vector3(0, height * 0.5, 0), Vector3(width, height, depth))
	_add_box("stone", center + Vector3(0, 0.28, -depth * 0.5 - 0.12), Vector3(width + 0.24, 0.55, 0.3))
	for floor_i in range(int(floors)):
		var y := 1.7 + float(floor_i) * 2.7
		for window_i in range(3):
			var x := -width * 0.31 + float(window_i) * width * 0.31
			_add_box("glass", center + Vector3(x, y, -depth * 0.5 - 0.10), Vector3(width * 0.18, 1.25, 0.12))
			_add_box("metal", center + Vector3(x, y - 0.74, -depth * 0.5 - 0.34), Vector3(width * 0.23, 0.10, 0.55))
			_add_box("metal", center + Vector3(x, y - 0.57, -depth * 0.5 - 0.59), Vector3(width * 0.23, 0.1, 0.1))
	_add_gable_roof(center, width + 0.45, depth + 0.45, height, 1.35, Color(0.31, 0.25, 0.20))
	_register_building(center, Vector3(width + 0.5, height + 1.5, depth + 0.5))


func variant_color(base: Color) -> Color:
	return Color(clampf(base.r * 0.64, 0.1, 0.8), clampf(base.g * 0.68, 0.1, 0.8), clampf(base.b * 0.74, 0.1, 0.8))


func _add_gable_roof(center: Vector3, width: float, depth: float, wall_height: float, roof_height: float, color: Color) -> void:
	var st := _get_visual_tool("roof_%s" % color.to_html())
	var half_w := width * 0.5
	var half_d := depth * 0.5
	var base_y := center.y + wall_height
	var ridge_y := base_y + roof_height
	var ridge_z := center.z
	var x0 := center.x - half_w
	var x1 := center.x + half_w
	var z0 := center.z - half_d
	var z1 := center.z + half_d
	_add_triangle(st, Vector3(x0, base_y, z0), Vector3(x0, ridge_y, ridge_z), Vector3(x1, ridge_y, ridge_z))
	_add_triangle(st, Vector3(x0, base_y, z0), Vector3(x1, ridge_y, ridge_z), Vector3(x1, base_y, z0))
	_add_triangle(st, Vector3(x0, base_y, z1), Vector3(x1, ridge_y, ridge_z), Vector3(x0, ridge_y, ridge_z))
	_add_triangle(st, Vector3(x0, base_y, z1), Vector3(x1, base_y, z1), Vector3(x1, ridge_y, ridge_z))
	_add_triangle(st, Vector3(x0, base_y, z0), Vector3(x1, base_y, z0), Vector3(x0, ridge_y, ridge_z))
	_add_triangle(st, Vector3(x1, base_y, z0), Vector3(x1, base_y, z1), Vector3(x1, ridge_y, ridge_z))
	_add_triangle(st, Vector3(x1, base_y, z1), Vector3(x0, base_y, z1), Vector3(x0, ridge_y, ridge_z))
	_add_triangle(st, Vector3(x0, base_y, z1), Vector3(x0, base_y, z0), Vector3(x0, ridge_y, ridge_z))


func _add_triangle(tool: SurfaceTool, a: Vector3, b: Vector3, c: Vector3) -> void:
	var normal := (b - a).cross(c - a).normalized()
	tool.set_normal(normal)
	tool.add_vertex(a)
	tool.set_normal(normal)
	tool.add_vertex(b)
	tool.set_normal(normal)
	tool.add_vertex(c)


func _create_industrial_port() -> void:
	# Warehouses have ribbed metal roofs, loading bays, skylight strips and loading aprons.
	for i in range(7):
		var x := -330.0 + float(i % 4) * 26.0
		var z := -140.0 + float(i / 4) * 38.0
		var width := 19.0 if i % 3 else 23.0
		var height := 9.0 + float(i % 2) * 2.0
		_add_box("industrial_%d" % (i % 3), Vector3(x, height * 0.5, z), Vector3(width, height, 18.0))
		_add_box("roof", Vector3(x, height + 0.4, z), Vector3(width + 0.6, 0.65, 19.0))
		for bay in range(3):
			var door_x := x - width * 0.32 + float(bay) * width * 0.32
			_add_box("metal", Vector3(door_x, 2.3, z - 9.18), Vector3(3.7, 4.2, 0.15))
			_add_box("paint", Vector3(door_x, 4.55, z - 9.26), Vector3(4.2, 0.18, 0.22))
		for rib in range(7):
			_add_box("metal", Vector3(x - width * 0.44 + float(rib) * width * 0.146, height + 0.8, z), Vector3(0.12, 0.1, 19.0))
		_register_building(Vector3(x, 0, z), Vector3(width, height + 1, 19.0))
	# Container yard: three muted shipping palettes; unit markings and corner castings.
	var container_colors := [Color(0.58, 0.20, 0.14), Color(0.17, 0.33, 0.47), Color(0.72, 0.50, 0.17)]
	for i in range(24):
		var row := i / 6
		var col := i % 6
		var p := Vector3(-383.0 + float(col) * 13.0, 1.28 + float(row % 2) * 2.65, -20.0 + float(row / 2) * 17.0)
		_add_box("container_%s" % container_colors[i % 3].to_html(), p, Vector3(11.8, 2.5, 15.0))
		for rib in range(5):
			_add_box("metal", p + Vector3(-5.45 + float(rib) * 2.72, 0, -7.59), Vector3(0.08, 2.35, 0.1))
	# Port pier, bollards, cranes, fenders and mooring lights.
	_add_box("concrete", Vector3(-493, 0.45, -70), Vector3(30, 0.9, 118))
	for i in range(7):
		var z := -122.0 + float(i) * 17.0
		_add_box("metal", Vector3(-480, 7.0, z), Vector3(1.3, 13.0, 1.3))
		_add_box("metal", Vector3(-466, 13.0, z), Vector3(30.0, 0.9, 0.9))
		_add_box("paint", Vector3(-457, 10.0, z), Vector3(0.8, 7.0, 0.8))
	for i in range(12):
		_add_box("metal", Vector3(-478, 1.1, -122 + float(i) * 9.0), Vector3(0.7, 1.4, 0.7))
	_add_region("ميناء WISE", "منطقة خطرة", "danger", Vector3(-440, 0, -70), Vector3(150, 14, 120), Color(0.92, 0.36, 0.20))
	_add_region("ساحة الحاويات", "منطقة استيلاء العصابات ١", "gang", Vector3(-380, 0, -28), Vector3(90, 9, 70), Color(0.92, 0.29, 0.25), "harbor_yard")


func _create_airport() -> void:
	# The terminal uses a curved entrance canopy, a glass curtain wall and two side concourses.
	_add_box("concrete", Vector3(435, 0.6, -43), Vector3(58, 1.2, 36))
	_add_box("stone", Vector3(435, 7.0, -50), Vector3(52, 12.8, 28))
	_add_box("glass", Vector3(435, 4.5, -34.2), Vector3(47, 7.4, 0.45))
	_add_box("stone", Vector3(435, 11.0, -33.4), Vector3(58, 0.75, 4.2))
	_add_box("metal", Vector3(435, 1.2, -29.8), Vector3(62, 0.5, 10))
	_add_box("glass", Vector3(407, 5.0, -55), Vector3(5.0, 8.2, 24))
	_add_box("glass", Vector3(463, 5.0, -55), Vector3(5.0, 8.2, 24))
	for i in range(8):
		var x := 415.0 + float(i) * 5.8
		_add_box("metal", Vector3(x, 2.5, -28.6), Vector3(0.45, 5.0, 0.45))
	_add_box("asphalt", Vector3(468, 0.07, -43), Vector3(30, 0.18, 115))
	# Apron stand lines and taxi lanes are painted using the shared batched marking mesh.
	for i in range(8):
		var x := 418.0 + float(i) * 14.0
		_add_simple_marking(Vector3(x, 0.19, -2), Vector3(x, 0.19, -26), 0.12)
		_add_box("metal", Vector3(x, 2.3, -8), Vector3(0.3, 4.6, 0.3))
	for i in range(6):
		_add_box("paint", Vector3(468, 0.22, -128 + float(i) * 34.0), Vector3(0.8, 0.05, 13.0))
	_add_region("مطار وايز الدولي", "منطقة عامة", "public", Vector3(449, 0, -39), Vector3(118, 18, 152), Color(0.32, 0.77, 0.88))


func _create_desert_race_hub() -> void:
	# Low dunes are arranged away from the racing surface; pyramidal faces provide a natural silhouette.
	for i in range(14):
		var x := 280.0 + float(i % 5) * 37.0
		var z := 227.0 + float(i / 5) * 42.0
		if Vector2(x - 392.0, z - 294.0).length() < 78.0:
			continue
		_add_dune(Vector3(x, 0, z), 14.0 + float(i % 4) * 3.0, 4.0 + float(i % 3) * 1.4, 10.0 + float(i % 4) * 2.0)
	_add_custom_landmark("مركز سباقات وايز", Vector3(408, 0, 289), Vector3(31, 8, 18), Color(0.50, 0.35, 0.22), false)
	_add_box("metal", Vector3(390, 6.8, 247), Vector3(0.8, 13.5, 0.8))
	_add_box("metal", Vector3(436, 6.8, 247), Vector3(0.8, 13.5, 0.8))
	_add_box("paint", Vector3(413, 13.4, 247), Vector3(47, 1.1, 0.8))
	_add_box("metal", Vector3(413, 10.3, 246.7), Vector3(34, 3.5, 0.32))
	_add_race_grandstand(Vector3(478, 0, 286))
	_add_region("ساحة سباقات الصحراء", "منطقة عامة", "public", Vector3(406, 0, 295), Vector3(150, 16, 126), Color(0.94, 0.63, 0.22))
	_add_region("محطة الإرسال القديمة", "منطقة استيلاء العصابات ٢", "gang", Vector3(322, 0, 229), Vector3(58, 8, 58), Color(0.88, 0.28, 0.22), "desert_relay")


func _add_dune(center: Vector3, radius_x: float, height: float, radius_z: float) -> void:
	var sides := 9
	var top := center + Vector3(_rng.randf_range(-3, 3), height, _rng.randf_range(-3, 3))
	var ring: Array[Vector3] = []
	for i in range(sides):
		var angle := TAU * float(i) / float(sides)
		ring.append(center + Vector3(cos(angle) * radius_x, 0.0, sin(angle) * radius_z))
	var st := _get_visual_tool("dune")
	for i in range(sides):
		var a := ring[i]
		var b := ring[(i + 1) % sides]
		_add_triangle(st, a, b, top)


func _add_race_grandstand(center: Vector3) -> void:
	for row in range(5):
		var y := 1.0 + float(row) * 1.25
		_add_box("concrete", center + Vector3(0, y, -float(row) * 0.7), Vector3(34, 0.55, 2.2))
		for seat in range(12):
			var x := -15.0 + float(seat) * 2.7
			_add_box("paint", center + Vector3(x, y + 0.45, -float(row) * 0.7 - 0.3), Vector3(1.5, 0.45, 0.65))
	_register_building(center, Vector3(35, 8, 12))


func _create_mountain_base() -> void:
	# A string of low-poly ridges; the road ascends through an open pass to the base.
	for i in range(15):
		var x := 270.0 + float(i % 5) * 38.0
		var z := -414.0 + float(i / 5) * 44.0
		var height := 24.0 + float((i * 7) % 6) * 7.0
		_add_mountain(Vector3(x, -2, z), 36.0 + float(i % 3) * 8.0, height, 40.0 + float(i % 4) * 5.0, i % 4)
	# Base buildings are spread into a real compound with barracks, motor pool and watch points.
	_add_box("military_olive", Vector3(375, 3.2, -448), Vector3(34, 6.4, 22))
	_add_gable_roof(Vector3(375, 0, -448), 35, 23, 6.4, 4.5, Color(0.22, 0.28, 0.22))
	_register_building(Vector3(375, 0, -448), Vector3(36, 11, 24))
	for i in range(4):
		var x := 340.0 + float(i % 2) * 70.0
		var z := -404.0 - float(i / 2) * 61.0
		_add_box("military_olive", Vector3(x, 2.2, z), Vector3(19, 4.4, 13))
		_add_box("roof", Vector3(x, 4.55, z), Vector3(20, 0.45, 14))
		_add_box("glass", Vector3(x, 2.5, z - 6.61), Vector3(3.5, 1.4, 0.12))
		_register_building(Vector3(x, 0, z), Vector3(20, 5, 14))
	for x in [310.0, 440.0]:
		_add_box("military_olive", Vector3(x, 7.0, -452), Vector3(8, 14, 8))
		_add_box("metal", Vector3(x, 14.2, -452), Vector3(11, 0.7, 11))
		_add_box("paint", Vector3(x, 16.0, -452), Vector3(0.32, 3.6, 0.32))
	_add_region("القطاع العسكري الجبلي", "منطقة خطرة", "danger", Vector3(376, 0, -430), Vector3(160, 18, 156), Color(0.77, 0.65, 0.34))
	_add_region("مركز القيادة العسكري", "منطقة آمنة", "safe", Vector3(375, 0, -448), Vector3(49, 10, 35), Color(0.40, 0.75, 0.50))


func _add_mountain(center: Vector3, radius_x: float, height: float, radius_z: float, variant: int) -> void:
	var mat_name := "mountain_%d" % variant
	var x_jitter := _rng.randf_range(-radius_x * 0.18, radius_x * 0.18)
	var z_jitter := _rng.randf_range(-radius_z * 0.18, radius_z * 0.18)
	var peak := center + Vector3(x_jitter, height, z_jitter)
	var ring := [
		center + Vector3(-radius_x, 0, -radius_z * 0.28),
		center + Vector3(-radius_x * 0.38, 0, -radius_z),
		center + Vector3(radius_x * 0.56, 0, -radius_z * 0.78),
		center + Vector3(radius_x, 0, radius_z * 0.12),
		center + Vector3(radius_x * 0.27, 0, radius_z),
		center + Vector3(-radius_x * 0.62, 0, radius_z * 0.8),
	]
	var st := _get_visual_tool(mat_name)
	for i in range(ring.size()):
		_add_triangle(st, ring[i], ring[(i + 1) % ring.size()], peak)


func _create_winter_city() -> void:
	# Ice-blue palace wings surround an open arrival court and a domed central hall.
	_add_box("snow", Vector3(4, 6.0, -449), Vector3(40, 12.0, 16))
	_add_box("stone", Vector3(4, 12.0, -449), Vector3(44, 0.8, 20))
	_add_box("glass", Vector3(4, 4.4, -440.4), Vector3(29, 5.8, 0.28))
	_add_box("stone", Vector3(-18, 3.7, -462), Vector3(13, 7.4, 16))
	_add_box("stone", Vector3(26, 3.7, -462), Vector3(13, 7.4, 16))
	for x in [-18.0, 26.0]:
		for z in [-467.0, -457.0]:
			_add_box("metal", Vector3(x, 8.4, z), Vector3(0.42, 3.4, 0.42))
	_add_sphere_visual("palace_dome", Vector3(4, 14.5, -449), Vector3(10.5, 5.8, 10.5))
	_add_sphere_visual("palace_dome", Vector3(-18, 8.4, -462), Vector3(3.4, 2.2, 3.4))
	_add_sphere_visual("palace_dome", Vector3(26, 8.4, -462), Vector3(3.4, 2.2, 3.4))
	for i in range(6):
		var x := -12.0 + float(i) * 6.4
		_add_box("stone", Vector3(x, 3.8, -439.7), Vector3(0.72, 7.6, 0.72))
		_add_box("metal", Vector3(x, 7.8, -439.7), Vector3(1.05, 0.32, 1.05))
	_register_building(Vector3(4, 0, -449), Vector3(47, 19, 37))
	# Festival pavilion ring, snow lanterns, market stalls and a stage face the square.
	_add_box("snow", Vector3(10, 0.08, -411), Vector3(72, 0.2, 52))
	_add_box("metal", Vector3(10, 0.55, -411), Vector3(40, 0.7, 24))
	_add_box("paint", Vector3(10, 2.8, -398.5), Vector3(44, 0.45, 0.55))
	for x in [-12.0, -1.0, 10.0, 21.0, 32.0]:
		_add_box("metal", Vector3(x, 1.4, -398.5), Vector3(0.38, 2.8, 0.38))
	for i in range(8):
		var x := -22.0 + float(i) * 9.0
		_add_box("paint", Vector3(x, 1.35, -433), Vector3(6.5, 2.7, 5.0))
		_add_box("roof", Vector3(x, 2.9, -433), Vector3(7.1, 0.35, 5.5))
	for x in [-25.0, 45.0]:
		_add_box("metal", Vector3(x, 5.0, -411), Vector3(0.45, 10, 0.45))
		_add_box("paint", Vector3(x, 10.0, -411), Vector3(1.4, 0.6, 1.4))
	_create_northern_mosque()
	_add_region("قصر الشمال الثلجي", "منطقة عامة", "public", Vector3(4, 0, -449), Vector3(88, 22, 74), Color(0.55, 0.78, 0.93))
	_add_region("ساحة مهرجانات الشمال", "منطقة عامة", "public", Vector3(10, 0, -411), Vector3(110, 13, 81), Color(0.45, 0.75, 0.92))
	_add_region("الطريق الجليدي", "منطقة زلقة", "slippery", Vector3(5, 0, -343), Vector3(30, 7, 214), Color(0.60, 0.83, 0.95))
	_add_region("الحي الشمالي", "منطقة استيلاء العصابات ٣", "gang", Vector3(-34, 0, -375), Vector3(50, 8, 48), Color(0.90, 0.25, 0.23), "north_market")
	for i in range(30):
		var x := -57.0 + float(i % 10) * 12.2
		var z := -474.0 + float(i / 10) * 30.0
		_add_tree(Vector3(x, 0, z), 0.7 + float(i % 3) * 0.12)


func _create_northern_mosque() -> void:
	# A distinct civic landmark: recessed arcade, three domes and an octagonal minaret.
	var center := Vector3(-48, 0, -431)
	_add_box("mosque_turquoise", center + Vector3(0, 0.45, 0), Vector3(26.0, 0.9, 21.5))
	_add_box("mosque_cream", center + Vector3(0, 4.2, 0), Vector3(24.0, 7.5, 19.5))
	_add_box("mosque_turquoise", center + Vector3(0, 8.15, 0), Vector3(25.0, 0.38, 20.5))
	_add_cylinder_visual("mosque_cream", center + Vector3(0, 8.35, 0), 7.6, 1.1, 16)
	_add_dome_visual("mosque_turquoise", center + Vector3(0, 9.0, 0), 7.1, 5.0, 18, 8)
	_add_dome_visual("mosque_turquoise", center + Vector3(-8.0, 8.6, 5.0), 2.0, 1.8, 12, 6)
	_add_dome_visual("mosque_turquoise", center + Vector3(8.0, 8.6, 5.0), 2.0, 1.8, 12, 6)
	for arch_x in [-8.0, 0.0, 8.0]:
		_add_box("mosque_cream", center + Vector3(arch_x - 2.55, 2.3, -10.05), Vector3(0.55, 4.6, 0.75))
		_add_box("mosque_cream", center + Vector3(arch_x + 2.55, 2.3, -10.05), Vector3(0.55, 4.6, 0.75))
		_add_curved_arch("mosque_gold", center + Vector3(arch_x, 0.25, -10.08), 5.2, 4.8, 0.32, 0.56)
		_add_box("mosque_glass", center + Vector3(arch_x, 1.65, -9.88), Vector3(1.25, 2.75, 0.10))
	for x in [-10.0, -5.0, 5.0, 10.0]:
		_add_box("mosque_gold", center + Vector3(x, 6.0, -9.9), Vector3(0.16, 0.34, 0.12))
	_add_minaret(center + Vector3(18.0, 0.0, -2.0))
	_add_box("mosque_gold", center + Vector3(18.0, 28.7, -2.0), Vector3(1.25, 0.14, 0.14))
	_add_box("mosque_gold", center + Vector3(18.0, 28.7, -2.0), Vector3(0.14, 1.25, 0.14))
	_register_building(center, Vector3(27.0, 16.0, 23.0))
	_register_building(center + Vector3(18.0, 0.0, -2.0), Vector3(4.4, 29.0, 4.4))
	var sign := Label3D.new()
	sign.name = "NorthernMosqueSign"
	sign.text = "جامع الشمال"
	sign.position = center + Vector3(0, 10.6, -10.5)
	sign.pixel_size = 0.012
	sign.font_size = 30
	sign.outline_size = 5
	sign.modulate = Color("#ead8a9")
	add_child(sign)


func _add_curved_arch(material_key: String, base: Vector3, width: float, height: float,
		band: float, depth: float) -> void:
	var tool := _get_visual_tool(material_key)
	var segments := 12
	var radius := width * 0.5
	var inner_radius := maxf(0.1, radius - band)
	var spring_y := height - radius
	for i in range(segments):
		var a0 := PI - PI * float(i) / float(segments)
		var a1 := PI - PI * float(i + 1) / float(segments)
		var outer0 := base + Vector3(cos(a0) * radius, spring_y + sin(a0) * radius, 0)
		var outer1 := base + Vector3(cos(a1) * radius, spring_y + sin(a1) * radius, 0)
		var inner0 := base + Vector3(cos(a0) * inner_radius, spring_y + sin(a0) * inner_radius, 0)
		var inner1 := base + Vector3(cos(a1) * inner_radius, spring_y + sin(a1) * inner_radius, 0)
		_add_triangle(tool, outer0, outer1, inner1)
		_add_triangle(tool, outer0, inner1, inner0)
		_add_triangle(tool, outer0 + Vector3(0,0,depth), inner1 + Vector3(0,0,depth), outer1 + Vector3(0,0,depth))
		_add_triangle(tool, outer0 + Vector3(0,0,depth), inner0 + Vector3(0,0,depth), inner1 + Vector3(0,0,depth))
		_add_triangle(tool, outer0, outer0 + Vector3(0,0,depth), outer1 + Vector3(0,0,depth))
		_add_triangle(tool, outer0, outer1 + Vector3(0,0,depth), outer1)
		_add_triangle(tool, inner0, inner1 + Vector3(0,0,depth), inner0 + Vector3(0,0,depth))
		_add_triangle(tool, inner0, inner1, inner1 + Vector3(0,0,depth))


func _add_dome_visual(material_key: String, center: Vector3, radius: float, height: float,
		segments: int, rings: int) -> void:
	var tool := _get_visual_tool(material_key)
	for ring in range(rings):
		var theta0 := (PI * 0.5) * float(ring) / float(rings)
		var theta1 := (PI * 0.5) * float(ring + 1) / float(rings)
		for segment in range(segments):
			var phi0 := TAU * float(segment) / float(segments)
			var phi1 := TAU * float(segment + 1) / float(segments)
			var a := center + Vector3(cos(phi0) * sin(theta0) * radius, cos(theta0) * height, sin(phi0) * sin(theta0) * radius)
			var b := center + Vector3(cos(phi1) * sin(theta0) * radius, cos(theta0) * height, sin(phi1) * sin(theta0) * radius)
			var c := center + Vector3(cos(phi1) * sin(theta1) * radius, cos(theta1) * height, sin(phi1) * sin(theta1) * radius)
			var d := center + Vector3(cos(phi0) * sin(theta1) * radius, cos(theta1) * height, sin(phi0) * sin(theta1) * radius)
			_add_triangle(tool, a, b, c)
			_add_triangle(tool, a, c, d)


func _add_cylinder_visual(material_key: String, base: Vector3, radius: float, height: float,
		segments: int = 12, top_radius: float = -1.0) -> void:
	var tool := _get_visual_tool(material_key)
	var upper_radius := radius if top_radius < 0.0 else top_radius
	for i in range(segments):
		var a0 := TAU * float(i) / float(segments)
		var a1 := TAU * float(i + 1) / float(segments)
		var lower0 := base + Vector3(cos(a0) * radius, 0, sin(a0) * radius)
		var lower1 := base + Vector3(cos(a1) * radius, 0, sin(a1) * radius)
		var upper0 := base + Vector3(cos(a0) * upper_radius, height, sin(a0) * upper_radius)
		var upper1 := base + Vector3(cos(a1) * upper_radius, height, sin(a1) * upper_radius)
		_add_triangle(tool, lower0, lower1, upper1)
		_add_triangle(tool, lower0, upper1, upper0)
		_add_triangle(tool, base + Vector3(0,height,0), upper1, upper0)


func _add_minaret(base: Vector3) -> void:
	_add_cylinder_visual("mosque_cream", base, 2.15, 13.2, 12, 1.55)
	_add_cylinder_visual("mosque_turquoise", base + Vector3(0, 12.8, 0), 2.35, 0.42, 12, 2.35)
	_add_cylinder_visual("mosque_cream", base + Vector3(0, 13.2, 0), 1.55, 8.7, 12, 0.95)
	_add_cylinder_visual("mosque_turquoise", base + Vector3(0, 21.5, 0), 1.62, 0.36, 12, 1.62)
	_add_cylinder_visual("mosque_cream", base + Vector3(0, 21.85, 0), 0.95, 3.4, 10, 0.46)
	_add_cylinder_visual("mosque_gold", base + Vector3(0, 25.1, 0), 0.72, 1.7, 10, 0.04)


func _add_custom_landmark(label: String, center: Vector3, size: Vector3, wall_color: Color, formal: bool) -> void:
	var color_key := "landmark_%s" % wall_color.to_html()
	_add_box(color_key, Vector3(center.x, size.y * 0.5, center.z), size)
	_add_box("stone", Vector3(center.x, size.y + 0.2, center.z), Vector3(size.x * 1.06, 0.42, size.z * 1.06))
	_add_box("glass", Vector3(center.x, size.y * 0.54, center.z - size.z * 0.5 - 0.09), Vector3(size.x * 0.72, size.y * 0.28, 0.16))
	_add_box("metal", Vector3(center.x, size.y * 0.26, center.z - size.z * 0.5 - 0.16), Vector3(size.x * 0.18, size.y * 0.32, 0.20))
	for x_sign in [-1.0, 1.0]:
		_add_box("stone", Vector3(center.x + x_sign * size.x * 0.38, size.y * 0.37, center.z - size.z * 0.5 - 0.13), Vector3(0.72, size.y * 0.74, 0.55))
	if formal:
		for i in range(7):
			var x := center.x - size.x * 0.38 + float(i) * size.x * 0.126
			_add_box("metal", Vector3(x, size.y + 1.6, center.z), Vector3(0.24, 3.2, 0.24))
		_add_box("paint", Vector3(center.x, size.y + 3.35, center.z), Vector3(size.x * 0.64, 0.38, size.z * 0.55))
	_register_building(center, Vector3(size.x + 1.5, size.y + 4.0, size.z + 1.5))
	var label_node := Label3D.new()
	label_node.name = "LandmarkLabel"
	label_node.text = label
	label_node.position = Vector3(center.x, size.y + 6.0, center.z - size.z * 0.5 - 0.4)
	label_node.pixel_size = 0.012
	label_node.font_size = 28
	label_node.outline_size = 5
	label_node.modulate = Color(0.93, 0.83, 0.59)
	add_child(label_node)


func _create_wayfinding_signs() -> void:
	var signs := [
		{"pos": Vector3(-301, 5.15, -78), "yaw": -1.63, "text": "الميناء  |  PORT"},
		{"pos": Vector3(166, 5.15, -15), "yaw": PI * 0.5, "text": "المطار  |  AIRPORT"},
		{"pos": Vector3(14, 5.15, -135), "yaw": PI, "text": "الشمال الثلجي  |  NORTH"},
		{"pos": Vector3(246, 5.15, -254), "yaw": 2.43, "text": "القاعدة الجبلية  |  BASE"},
		{"pos": Vector3(358, 5.15, 260), "yaw": 2.43, "text": "حلبة الصحراء  |  RACE"},
		{"pos": Vector3(-114, 5.15, 93), "yaw": -1.14, "text": "الحي الشعبي  |  OLD TOWN"},
		]
	for item in signs:
		var pos: Vector3 = item["pos"]
		if _sector_for_position(pos) != _active_sector_id:
			continue
		var yaw := float(item["yaw"])
		var side_axis := Vector3.RIGHT.rotated(Vector3.UP, yaw)
		var front_axis := Vector3(0, 0, -1).rotated(Vector3.UP, yaw)
		for post_offset in [-2.15, 2.15]:
			_add_box("metal", pos + side_axis * float(post_offset) + Vector3(0, -2.6, 0),
				Vector3(0.18, 5.2, 0.18))
		_add_oriented_box("wayfinding_board", pos, Vector3(5.4, 1.35, 0.26), yaw)
		var sign := Label3D.new()
		sign.name = "RoadSign"
		sign.text = str(item["text"])
		sign.position = pos + front_axis * 0.145 + Vector3(0, 0.04, 0)
		sign.rotation.y = yaw
		sign.pixel_size = 0.012
		sign.font_size = 28
		sign.outline_size = 4
		sign.modulate = Color(0.97, 0.97, 0.88)
		sign.add_to_group("wayfinding_signs")
		sign.set_meta("wayfinding_text", sign.text)
		sign.set_meta("wayfinding_ground_position", Vector3(pos.x, 0.0, pos.z))
		sign.set_meta("wayfinding_yaw", yaw)
		sign.set_meta("wayfinding_side_axis", side_axis)
		add_child(sign)


func _add_oriented_box(material_key: String, center: Vector3, dimensions: Vector3, yaw: float) -> void:
	var mesh := BoxMesh.new()
	mesh.size = dimensions
	var transform := Transform3D(Basis(Vector3.UP, yaw), center)
	_get_visual_tool(material_key).append_from(mesh, 0, transform)


func get_wayfinding_signs_summary() -> Array[Dictionary]:
	var result: Array[Dictionary] = []
	for sign in get_tree().get_nodes_in_group("wayfinding_signs"):
		if not is_instance_valid(sign):
			continue
		result.append({"text": str(sign.get_meta("wayfinding_text", "")),
			"position": sign.get_meta("wayfinding_ground_position", sign.global_position),
			"yaw": float(sign.get_meta("wayfinding_yaw", sign.rotation.y)),
			"side_axis": sign.get_meta("wayfinding_side_axis", Vector3.RIGHT),
			"pixel_size": sign.pixel_size, "font_size": sign.font_size})
	return result


func _create_city_edges() -> void:
	# Traffic signals appear on the two principal approaches and major junctions.
	for p in [Vector3(-108, 0, 0), Vector3(108, 0, 0), Vector3(0, 0, -108), Vector3(0, 0, 108), Vector3(-284, 0, -48), Vector3(300, 0, -18)]:
		_add_traffic_signal(p)
	# Curbs, planted medians and parking rows follow the new arterial approaches.
	for i in range(10):
		var x := -190.0 + float(i) * 20.0
		_add_box("concrete", Vector3(x, 0.20, -8.8), Vector3(11, 0.4, 1.3))
		_add_parking_bay(Vector3(x, 0.10, -17.0), Vector2(4.5, 7.5))
	for i in range(8):
		var x := 116.0 + float(i) * 18.0
		_add_parking_bay(Vector3(x, 0.10, 56), Vector2(4.4, 7.0))
	for i in range(3):
		var center := Vector3(-210.0 + float(i) * 65.0, 0, 120.0)
		_add_box("paint", center + Vector3(0, 0.05, -9), Vector3(20, 0.08, 1.0))
		_add_box("stone", center + Vector3(-10, 0.38, -9), Vector3(0.45, 0.65, 1.2))
		_add_box("stone", center + Vector3(10, 0.38, -9), Vector3(0.45, 0.65, 1.2))


func _add_traffic_signal(center: Vector3) -> void:
	for side in [-1.0, 1.0]:
		var x: float = center.x + float(side) * 8.0
		var z := center.z - 8.0
		_add_box("metal", Vector3(x, 3.2, z), Vector3(0.22, 6.4, 0.22))
		_add_box("metal", Vector3(x - side * 1.0, 6.1, z), Vector3(2.2, 0.16, 0.16))
		_add_box("metal", Vector3(x - side * 1.7, 5.5, z), Vector3(0.78, 1.75, 0.62))
		_add_box("paint", Vector3(x - side * 1.7, 6.0, z - 0.34), Vector3(0.23, 0.23, 0.08))
		_add_box("paint", Vector3(x - side * 1.7, 5.5, z - 0.34), Vector3(0.23, 0.23, 0.08))
		_add_box("paint", Vector3(x - side * 1.7, 5.0, z - 0.34), Vector3(0.23, 0.23, 0.08))


func _add_simple_marking(a: Vector3, b: Vector3, width: float) -> void:
	_add_road_quad(_marking_tool, a, b, width, Vector3.UP, null)


func _add_parking_bay(center: Vector3, dims: Vector2) -> void:
	var a := Vector3(center.x - dims.x * 0.5, center.y, center.z - dims.y * 0.5)
	var b := Vector3(center.x - dims.x * 0.5, center.y, center.z + dims.y * 0.5)
	var c := Vector3(center.x + dims.x * 0.5, center.y, center.z + dims.y * 0.5)
	var d := Vector3(center.x + dims.x * 0.5, center.y, center.z - dims.y * 0.5)
	_add_simple_marking(a, b, 0.055)
	_add_simple_marking(b, c, 0.055)
	_add_simple_marking(c, d, 0.055)


func _create_lighting_and_street_furniture() -> void:
	var positions := [
		Vector3(-144, 0, -22), Vector3(-230, 0, -48), Vector3(-300, 0, -86),
		Vector3(-368, 0, -42), Vector3(-420, 0, -135), Vector3(-485, 0, -122),
		Vector3(144, 0, -4), Vector3(244, 0, -31), Vector3(354, 0, -48), Vector3(448, 0, -82),
		Vector3(-33, 0, -191), Vector3(35, 0, -251), Vector3(39, 0, -321),
		Vector3(175, 0, -210), Vector3(252, 0, -273), Vector3(340, 0, -320),
		Vector3(183, 0, 126), Vector3(246, 0, 160), Vector3(314, 0, 224), Vector3(366, 0, 285),
		Vector3(-123, 0, 107), Vector3(-200, 0, 132), Vector3(-249, 0, 158),
		Vector3(0, 0, -357), Vector3(12, 0, -397), Vector3(12, 0, -459),
		]
	for lamp_pos in positions:
		if _sector_for_position(lamp_pos) == _active_sector_id:
			_add_lamp(lamp_pos)
	var tree_positions := [Vector3(16,0,26), Vector3(-16,0,26), Vector3(16,0,46), Vector3(-16,0,46), Vector3(-330,0,-22), Vector3(-335,0,-145), Vector3(-465,0,-115), Vector3(431,0,-90), Vector3(473,0,81), Vector3(148,0,85), Vector3(198,0,157), Vector3(-225,0,155), Vector3(-177,0,95)]
	for tree_pos in tree_positions:
		if _sector_for_position(tree_pos) == _active_sector_id:
			_add_tree(tree_pos, 0.75 + float(_tree_serial % 4) * 0.09)


func _add_lamp(pos: Vector3) -> void:
	# Use the licensed, textured street-light GLB; never build a lamp from boxes.
	var anchor := _add_city_furniture_prop("lighting/street-light", pos, 5.4)
	if anchor == null:
		return
	var source_bounds: Vector3 = anchor.get_meta("source_bounds", Vector3(0.0, 5.4, 0.0))
	var glow := OmniLight3D.new()
	glow.name = "StreetLampGlow"
	glow.position = Vector3(0.0, maxf(source_bounds.y - 0.28, 0.0), 0.0)
	glow.light_color = Color("#ffd99a")
	glow.light_energy = 1.15
	glow.omni_range = 13.0
	glow.omni_attenuation = 1.8
	glow.shadow_enabled = false
	glow.visible = _night_lighting_enabled
	glow.add_to_group("world_street_lamp_light")
	anchor.add_child(glow)

	# A compact emissive bulb makes the lamp visibly glow at night without
	# replacing the licensed street-light model or adding expensive shadows.
	var bulb := MeshInstance3D.new()
	bulb.name = "StreetLampBulb"
	var bulb_mesh := SphereMesh.new()
	bulb_mesh.radius = 0.11
	bulb_mesh.height = 0.22
	bulb.mesh = bulb_mesh
	bulb.position = glow.position
	var bulb_material := StandardMaterial3D.new()
	bulb_material.albedo_color = Color("#ffd99a")
	bulb_material.emission_enabled = true
	bulb_material.emission = Color("#ffd18a")
	bulb_material.emission_energy_multiplier = 2.0
	bulb.material_override = bulb_material
	bulb.visible = _night_lighting_enabled
	bulb.add_to_group("world_street_lamp_light")
	anchor.add_child(bulb)


## Called by the root's authoritative day/night state. Only streamed lamps exist.
func set_night_lighting(enabled: bool) -> void:
	_night_lighting_enabled = enabled
	for node in get_tree().get_nodes_in_group("world_street_lamp_light"):
		if is_instance_valid(node):
			node.visible = enabled


func _add_tree(pos: Vector3, scale_value: float) -> void:
	# Use a licensed full tree model; no primitive trunk/crown fallback.
	_tree_serial += 1
	_add_costa_vista_prop("models/nature/palm_tall.glb", pos, 8.0 * scale_value)


## Build streamed street furniture from the Costa Vista CC0 pack.
## Each instance is parented to the active sector and unloads with that sector.
func _create_costa_vista_street_furniture(sector_id: String) -> void:
	var placements: Array[Dictionary] = []
	match sector_id:
		"downtown":
			placements = [
				{"asset": "models/props/bus_shelter.glb", "position": Vector3(26, 0, -12), "height": 2.9},
				{"asset": "models/props/bench_park.glb", "position": Vector3(43, 0, -18), "height": 1.15},
				{"asset": "models/props/trash_bin.glb", "position": Vector3(24, 0, -31), "height": 0.92},
				{"asset": "models/props/bench_park.glb", "position": Vector3(48, 0, -34), "height": 1.15}
			]
		"rich_quarter":
			placements = [
				{"asset": "models/props/cafe_table.glb", "position": Vector3(174, 0, 126), "height": 0.95},
				{"asset": "models/props/cafe_chair.glb", "position": Vector3(171, 0, 128), "height": 0.9},
				{"asset": "models/props/cafe_chair.glb", "position": Vector3(177, 0, 128), "height": 0.9},
				{"asset": "models/props/trash_bin.glb", "position": Vector3(190, 0, 139), "height": 0.92}
			]
		"old_town":
			placements = [
				{"asset": "models/props/bench_park.glb", "position": Vector3(-208, 0, 124), "height": 1.15},
				{"asset": "models/props/trash_bin.glb", "position": Vector3(-194, 0, 130), "height": 0.92},
				{"asset": "models/props/bus_shelter.glb", "position": Vector3(-216, 0, 103), "height": 2.9}
			]
		"port_industry":
			placements = [
				{"asset": "models/props/bench_park.glb", "position": Vector3(-404, 0, -67), "height": 1.15},
				{"asset": "models/props/trash_bin.glb", "position": Vector3(-398, 0, -78), "height": 0.92}
			]
		"airport":
			placements = [
				{"asset": "models/props/bench_park.glb", "position": Vector3(432, 0, -34), "height": 1.15},
				{"asset": "models/props/trash_bin.glb", "position": Vector3(439, 0, -32), "height": 0.92}
			]
	for placement in placements:
		var instance := _add_costa_vista_prop(
			str(placement["asset"]),
			placement["position"],
			float(placement["height"])
		)
		if instance != null:
			instance.add_to_group("world_costa_vista_street_furniture")
			instance.set_meta("asset_category", "street_furniture")


## Stream only licensed, authored city-furniture GLBs in player-facing districts.
## Procedural box-built props are kept out of the production world.
func _create_licensed_city_furniture(sector_id: String) -> void:
	var placements: Array[Dictionary] = []
	match sector_id:
		"downtown":
			placements = [
				{"asset":"emergency/fire-hydrant", "position":Vector3(18,0,-8), "height":1.25},
				{"asset":"traffic/traffic-signal", "position":Vector3(59,0,-16), "height":4.0},
				{"asset":"commerce/vending-machine", "position":Vector3(21,0,-39), "height":2.05},
				{"asset":"parks/bike-rack", "position":Vector3(47,0,-42), "height":0.82}
			]
		"rich_quarter":
			placements = [
				{"asset":"traffic/parking-meter", "position":Vector3(198,0,130), "height":1.65},
				{"asset":"traffic/street-bollard", "position":Vector3(165,0,139), "height":0.95}
			]
		"old_town":
			placements = [
				{"asset":"signs/street-name-sign", "position":Vector3(-226,0,119), "height":3.0},
				{"asset":"signs/stop-sign", "position":Vector3(-188,0,147), "height":2.35},
				{"asset":"parks/litter-bin", "position":Vector3(-196,0,112), "height":0.95}
			]
		"port_industry":
			placements = [
				{"asset":"traffic/concrete-barrier", "position":Vector3(-421,0,-92), "height":0.95},
				{"asset":"service/dumpster", "position":Vector3(-390,0,-83), "height":1.55},
				{"asset":"service/wheelie-bin", "position":Vector3(-402,0,-63), "height":1.05}
			]
		"airport":
			placements = [
				{"asset":"commerce/vending-machine", "position":Vector3(426,0,-34), "height":2.05},
				{"asset":"traffic/parking-meter", "position":Vector3(451,0,-48), "height":1.65}
			]
		"desert":
			placements = [
				{"asset":"signs/speed-limit-sign", "position":Vector3(384,0,266), "height":2.4},
				{"asset":"traffic/street-bollard", "position":Vector3(414,0,254), "height":0.95}
		]
	for placement in placements:
		_add_city_furniture_prop(str(placement["asset"]), placement["position"], float(placement["height"]), float(placement.get("yaw", 0.0)))


func _add_city_furniture_prop(relative_path: String, position: Vector3, target_height: float, yaw: float = 0.0) -> Node3D:
	var path := "res://assets/models/props/city_furniture/" + relative_path + ".glb"
	var anchor := USER_MATERIAL_FITTER.create_fitted(path, position, Vector3(0.0, target_height, 0.0), yaw)
	if anchor == null:
		push_warning("[CityFurniture] Could not load licensed prop: " + path)
		return null
	anchor.name = "LicensedCityFurniture_" + relative_path.replace("/", "_").replace("-", "_")
	anchor.add_to_group("world_realistic_street_furniture")
	anchor.set_meta("asset_source", path)
	anchor.set_meta("asset_license", "CC BY 4.0")
	anchor.set_meta("asset_origin", "vinish.dev")
	anchor.set_meta("asset_category", "street_furniture")
	add_child(anchor)
	return anchor


func _create_costa_vista_foliage(sector_id: String) -> void:
	var agave_positions: Array[Vector3] = []
	match sector_id:
		"desert":
			agave_positions = [
				Vector3(304, 0, 218), Vector3(338, 0, 244), Vector3(474, 0, 344),
				Vector3(284, 0, 333), Vector3(456, 0, 190), Vector3(315, 0, 355)
			]
		"mountain_base":
			agave_positions = [
				Vector3(292, 0, -390), Vector3(438, 0, -398), Vector3(322, 0, -470)
			]
	for plant_position in agave_positions:
		_add_costa_vista_prop("models/nature/plant_agave.glb", plant_position, 1.45)


func _add_costa_vista_prop(relative_path: String, position: Vector3, target_height: float) -> Node3D:
	var path := "res://assets/models/user_pack/costa_vista_cc0/" + relative_path
	var packed := _costa_vista_scenes.get(path) as PackedScene
	if packed == null:
		if not ResourceLoader.exists(path):
			push_warning("[CostaVista] Missing licensed world asset: " + path)
			return null
		packed = load(path) as PackedScene
		if packed == null:
			push_warning("[CostaVista] Unable to import world asset: " + path)
			return null
		_costa_vista_scenes[path] = packed
	var visual := packed.instantiate() as Node3D
	if visual == null:
		return null
	var bounds := _city_asset_bounds(visual)
	if bounds.size.y <= 0.01:
		visual.free()
		push_warning("[CostaVista] Licensed asset has invalid bounds: " + path)
		return null
	var fit_scale := target_height / bounds.size.y
	var anchor := Node3D.new()
	anchor.name = "LicensedFoliage_" + relative_path.get_file().trim_suffix(".glb")
	anchor.position = position
	anchor.scale = Vector3.ONE * fit_scale
	anchor.set_meta("asset_source", path)
	anchor.set_meta("asset_license", "CC0 1.0")
	if relative_path.begins_with("models/props/"):
		anchor.set_meta("asset_category", "street_furniture")
		anchor.add_to_group("world_costa_vista_street_furniture")
	else:
		anchor.set_meta("asset_category", "foliage")
		anchor.add_to_group("world_costa_vista_foliage")
	visual.position = Vector3(-bounds.get_center().x, -bounds.position.y, -bounds.get_center().z)
	add_child(anchor)
	anchor.add_child(visual)
	return anchor


func _create_road_collision() -> void:
	if _road_faces.is_empty():
		return
	var collider := StaticBody3D.new()
	collider.name = "ConnectedDriveableRoadNetwork"
	collider.collision_layer = 1 << 19
	collider.add_to_group("driveable_roads")
	var shape := ConcavePolygonShape3D.new()
	shape.backface_collision = true
	shape.set_faces(_road_faces)
	var cs := CollisionShape3D.new()
	cs.name = "RoadSurfaceCollision"
	cs.shape = shape
	collider.add_child(cs)
	add_child(collider)


func _register_safety_zones() -> void:
	_add_region("ساحة البلدية ومركز الشرطة", "منطقة آمنة", "safe", Vector3(6,0,16), Vector3(92,8,84), Color(0.26,0.84,0.55))
	_add_region("الساحة التجارية", "منطقة عامة", "public", Vector3(52,0,-21), Vector3(110,9,72), Color(0.14,0.78,0.79))
	_add_region("ممر الميناء الصناعي", "منطقة خطرة", "danger", Vector3(-298,0,-82), Vector3(112,10,76), Color(0.93,0.46,0.24))
	_add_region("الحي الشعبي الغربي", "منطقة عامة", "public", Vector3(-202,0,116), Vector3(120,9,88), Color(0.86,0.65,0.37))
	_add_region("أحياء الواحة الراقية", "منطقة آمنة", "safe", Vector3(180,0,117), Vector3(115,9,88), Color(0.26,0.84,0.55))


func _register_region_catalog() -> void:
	# Gameplay/territory volumes remain active even when a sector's visuals are streamed out.
	var entries: Array = [
		["ساحة البلدية ومركز الشرطة", "منطقة آمنة", "safe", Vector3(6,0,16), Vector3(92,8,84), Color(0.26,0.84,0.55), ""],
		["الساحة التجارية", "منطقة عامة", "public", Vector3(52,0,-21), Vector3(110,9,72), Color(0.14,0.78,0.79), ""],
		["ممر الميناء الصناعي", "منطقة خطرة", "danger", Vector3(-298,0,-82), Vector3(112,10,76), Color(0.93,0.46,0.24), ""],
		["الحي الشعبي الغربي", "منطقة عامة", "public", Vector3(-202,0,116), Vector3(120,9,88), Color(0.86,0.65,0.37), ""],
		["أحياء الواحة الراقية", "منطقة آمنة", "safe", Vector3(180,0,117), Vector3(115,9,88), Color(0.26,0.84,0.55), ""],
		["وسط المدينة", "منطقة عامة", "public", Vector3(0,0,-42), Vector3(206,12,156), Color(0.12,0.74,0.75), ""],
		["ميناء WISE", "منطقة خطرة", "danger", Vector3(-440,0,-70), Vector3(150,14,120), Color(0.92,0.36,0.20), ""],
		["ساحة الحاويات", "منطقة استيلاء العصابات ١", "gang", Vector3(-380,0,-28), Vector3(90,9,70), Color(0.92,0.29,0.25), "harbor_yard"],
		["مطار وايز الدولي", "منطقة عامة", "public", Vector3(449,0,-39), Vector3(118,18,152), Color(0.32,0.77,0.88), ""],
		["ساحة سباقات الصحراء", "منطقة عامة", "public", Vector3(406,0,295), Vector3(150,16,126), Color(0.94,0.63,0.22), ""],
		["محطة الإرسال القديمة", "منطقة استيلاء العصابات ٢", "gang", Vector3(322,0,229), Vector3(58,8,58), Color(0.88,0.28,0.22), "desert_relay"],
		["القطاع العسكري الجبلي", "منطقة خطرة", "danger", Vector3(376,0,-430), Vector3(160,18,156), Color(0.77,0.65,0.34), ""],
		["مركز القيادة العسكري", "منطقة آمنة", "safe", Vector3(375,0,-448), Vector3(49,10,35), Color(0.40,0.75,0.50), ""],
		["قصر الشمال الثلجي", "منطقة عامة", "public", Vector3(4,0,-449), Vector3(88,22,74), Color(0.55,0.78,0.93), ""],
		["ساحة مهرجانات الشمال", "منطقة عامة", "public", Vector3(10,0,-411), Vector3(110,13,81), Color(0.45,0.75,0.92), ""],
		["الطريق الجليدي", "منطقة زلقة", "slippery", Vector3(5,0,-343), Vector3(30,7,214), Color(0.60,0.83,0.95), ""],
		["الحي الشمالي", "منطقة استيلاء العصابات ٣", "gang", Vector3(-34,0,-375), Vector3(50,8,48), Color(0.90,0.25,0.23), "north_market"],
	]
	for entry in entries:
		_ensure_region_area(str(entry[0]), str(entry[1]), str(entry[2]), entry[3], entry[4], str(entry[6]))


func _ensure_region_area(title: String, category: String, zone_type: String, center: Vector3,
		extent: Vector3, zone_id: String = "") -> void:
	if _region_areas.has(title):
		return
	var area := Area3D.new()
	area.name = "Zone_%s" % zone_type.capitalize()
	area.position = center
	area.monitoring = false
	area.monitorable = true
	area.add_to_group("world_zone")
	if zone_type == "gang":
		area.add_to_group("gang_territory")
	area.set_meta("zone_title", title)
	area.set_meta("zone_type", zone_type)
	if not zone_id.is_empty():
		area.set_meta("zone_id", zone_id)
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(extent.x, maxf(extent.y, 8.0), extent.z)
	shape.shape = box
	area.add_child(shape)
	add_child(area)
	_region_areas[title] = area
	_region_records.append({"title": title, "category": category, "type": zone_type,
		"id": zone_id, "center": center, "extent": extent})


func _add_region(title: String, category: String, zone_type: String, center: Vector3, extent: Vector3, color: Color, zone_id: String = "") -> void:
	_ensure_region_area(title, category, zone_type, center, extent, zone_id)
	var marker := MeshInstance3D.new()
	marker.name = "ZoneMarker_%s" % zone_type
	var ring := TorusMesh.new()
	ring.inner_radius = 0.17
	ring.outer_radius = 0.31
	ring.rings = 6
	ring.ring_segments = 8
	marker.mesh = ring
	marker.position = Vector3(center.x, center.y + 2.8, center.z)
	marker.material_override = _colored_material(color, 0.15, 0.4)
	marker.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(marker)
	var label := Label3D.new()
	label.name = "ZoneLabel"
	label.text = "%s\n%s" % [title, category]
	label.position = Vector3(center.x, center.y + 5.6, center.z)
	label.pixel_size = 0.009
	label.font_size = 22
	label.outline_size = 5
	label.modulate = color.lightened(0.24)
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	add_child(label)


func _register_building(center: Vector3, size: Vector3) -> void:
	var key := Vector3i(roundi(center.x * 10.0), roundi(center.y * 10.0), roundi(center.z * 10.0))
	_building_catalog[key] = size
	_building_count = _building_catalog.size()
	var body := StaticBody3D.new()
	body.name = "ArchitectureCollision"
	body.position = center + Vector3(0, size.y * 0.5, 0)
	var collision := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(size.x, size.y, size.z)
	collision.shape = shape
	body.add_child(collision)
	add_child(body)


func _add_box(material_key: String, center: Vector3, dimensions: Vector3) -> void:
	var tool := _get_visual_tool(material_key)
	var mesh := BoxMesh.new()
	mesh.size = dimensions
	tool.append_from(mesh, 0, Transform3D(Basis.IDENTITY, center))


func _get_visual_tool(material_key: String) -> SurfaceTool:
	if not _visual_tools.has(material_key):
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		_visual_tools[material_key] = st
	return _visual_tools[material_key]


func _add_sphere_visual(material_key: String, center: Vector3, scale_value: Vector3) -> void:
	var sphere := SphereMesh.new()
	sphere.radius = 1.0
	sphere.height = 2.0
	sphere.radial_segments = 10
	sphere.rings = 6
	_get_visual_tool(material_key).append_from(sphere, 0, Transform3D(Basis.IDENTITY.scaled(scale_value), center))


func _flush_geometry(flush_roads: bool = true) -> void:
	if flush_roads:
		_flush_surface_tool(_road_tool, ASPHALT, "RoadNetworkVisual")
		_flush_surface_tool(_shoulder_tool, CONCRETE, "RoadShoulders")
		_flush_surface_tool(_marking_tool, PAINT, "RoadMarkingsAndParking")
	for key in _visual_tools:
		var material_key := str(key)
		var material: Material = _materials.get(material_key)
		if material == null:
			var color := Color("#a78b68")
			var known_color := material_key.begins_with("villa_") or material_key.begins_with("walkup_") or material_key.begins_with("landmark_") or material_key.begins_with("container_")
			if known_color:
				color = Color.from_string("#" + material_key.get_slice("_", 1), color)
			elif material_key.begins_with("roof_"):
				color = Color.from_string("#" + material_key.get_slice("_", 1), Color("#3e3934"))
			elif material_key.begins_with("industrial_"):
				var industrial_colors := [Color("#777b78"), Color("#6b6256"), Color("#626e70")]
				color = industrial_colors[int(material_key.get_slice("_", 1)) % industrial_colors.size()]
			elif material_key == "dune":
				color = Color("#b58a54")
			elif material_key == "roof":
				color = Color("#3e3934")
			elif material_key == "palace_dome":
				color = Color("#88aeb9")
			elif material_key == "mosque_cream":
				color = Color("#d4c7a7")
			elif material_key == "mosque_turquoise":
				color = Color("#2b7773")
			elif material_key == "mosque_gold":
				color = Color("#c8a35d")
			elif material_key == "mosque_glass":
				color = Color("#24454a")
			if material_key.begins_with("mountain_"):
				var mountain_colors := [Color("#525950"), Color("#66675e"), Color("#464e4b"), Color("#707069")]
				material = _colored_material(mountain_colors[int(material_key.get_slice("_", 1)) % 4], 0.0, 1.0)
			elif material_key == "military_olive":
				material = _colored_material(Color("#515a49"), 0.0, 0.9)
			else:
				material = _colored_material(color, 0.12 if material_key == "mosque_gold" else 0.0, 0.88)
			_materials[material_key] = material
		_flush_surface_tool(_visual_tools[material_key], material_key, "Batch_%s" % material_key)
	_visual_tools.clear()


func _flush_surface_tool(st: SurfaceTool, material_key: String, node_name: String) -> void:
	var arrays_mesh := st.commit()
	if arrays_mesh == null or arrays_mesh.get_surface_count() == 0:
		return
	var material := _get_material(material_key)
	arrays_mesh.surface_set_material(0, material)
	var mesh_instance := MeshInstance3D.new()
	mesh_instance.name = node_name
	mesh_instance.mesh = arrays_mesh
	mesh_instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mesh_instance.visibility_range_end = 760.0
	mesh_instance.visibility_range_end_margin = 30.0
	add_child(mesh_instance)
