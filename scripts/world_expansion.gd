extends Node3D
## WISE CITY RP — original open-world expansion.
## Geometry is generated in world space and batched by material for mobile GPUs.

const ASPHALT := "asphalt"
const CONCRETE := "concrete"
const STONE := "stone"
const GRASS := "grass"
const SAND := "sand"
const GLASS := "glass"
const METAL := "metal"
const PAINT := "paint"
const ROOF := "roof"

const ROAD_MEDIAN_PATH := "res://assets/models/roads/median-barrier-glare-screen.glb"
const CITY_MODEL_ROOT := "res://assets/models/"
const USER_MATERIAL_FITTER := preload("res://scripts/user_material_fitter.gd")
const CITY_NEIGHBORHOOD_SPACING := 1250.0
const CITY_NEIGHBORHOOD_COUNT := 5
const WORLD_SIZE := Vector2(9000.0, 8500.0)
const MAINLAND_SIZE := Vector2(6800.0, 7000.0)
const AIRPORT_ISLAND_CENTER := Vector3(4100.0, 0.0, 0.0)
const AIRPORT_ISLAND_SIZE := Vector2(800.0, 1400.0)
const PORT_COMPLEX_CENTER := Vector3(-4200.0, 0.0, 0.0)
const PORT_COMPLEX_SIZE := Vector2(600.0, 1500.0)
const AMUSEMENT_ISLAND_CENTER := Vector3(1750.0, 0.0, 3850.0)
const AMUSEMENT_ISLAND_SIZE := Vector2(1100.0, 650.0)
const GUARD_ISLAND_CENTER := Vector3(2750.0, 0.0, -4000.0)
const GUARD_ISLAND_SIZE := Vector2(900.0, 450.0)

var _materials: Dictionary = {}
var _visual_tools: Dictionary = {}
var _road_tool := SurfaceTool.new()
var _shoulder_tool := SurfaceTool.new()
var _marking_tool := SurfaceTool.new()
var _road_faces := PackedVector3Array()
var _road_records: Array[Dictionary] = []
var _region_records: Array[Dictionary] = []
var _rng := RandomNumberGenerator.new()
var _tree_trunks: Array[Transform3D] = []
var _tree_crowns: Array[Transform3D] = []
var _lamp_posts: Array[Transform3D] = []
var _lamp_heads: Array[Transform3D] = []
var _night_lighting_enabled := false
var _building_count := 0
var _city_reserved_positions: Array[Vector3] = []
var _building_catalog: Dictionary = {}
var _region_areas: Dictionary = {}
var _active_neighborhood_id := ""
var _city_asset_scenes: Dictionary = {}
var _costa_vista_scenes: Dictionary = {}
var _city_asset_serial := 0
var _airport_bridge_guardrail_segments := 0
var _airport_bridge_guardrail_posts := 0
var _gang_hq_entry_pending := false
var _gang_hq_room_spawns: Dictionary = {}
var _gang_hq_exit_spawns: Dictionary = {}
var _gang_target_tween: Tween


func build_world() -> void:
	# One large coastal metropolis: continuous mainland, a separate airport island,
	# a long sea bridge and an industrial harbor on the opposite coast.
	_rng.seed = 261126
	add_to_group("world_expansion")
	_setup_materials()
	_road_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	_shoulder_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	_marking_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	_create_roads()
	_flush_geometry(true)
	_create_road_collision()
	_water_surface("OpenOcean", Vector3(0, -0.52, 0), WORLD_SIZE)
	_ground_patch("ContinuousMetroMainland", Vector3(0, -0.18, 0), MAINLAND_SIZE, GRASS)
	_ground_patch("WesternPortReclaimedCoast", Vector3(PORT_COMPLEX_CENTER.x, -0.17, PORT_COMPLEX_CENTER.z), PORT_COMPLEX_SIZE, GRASS)
	_ground_patch("EasternAirportIsland", Vector3(AIRPORT_ISLAND_CENTER.x, -0.18, AIRPORT_ISLAND_CENTER.z), AIRPORT_ISLAND_SIZE, GRASS)
	_ground_patch("AmusementIsland", Vector3(AMUSEMENT_ISLAND_CENTER.x, -0.18, AMUSEMENT_ISLAND_CENTER.z), AMUSEMENT_ISLAND_SIZE, GRASS)
	_create_amusement_island()
	_create_airport_access_and_runway()
	_create_opposite_coast_port()
	_create_republican_guard_island()
	_register_region_catalog()
	_create_onestate_capture_points()
	_load_city_reserved_positions()
	_create_complete_city()
	_create_civic_faction_landmarks()
	_create_commercial_venues()
	_create_costa_vista_foliage()
	_create_costa_vista_street_furniture()
	_create_instanced_props()
	_flush_geometry(false)
	print("[WISE METRO] world=single_continuous_city mainland=%s airport_island=%s bridge_m=990 port=west neighborhoods=%d buildings=%d roads=%d" % [
		str(MAINLAND_SIZE), str(AIRPORT_ISLAND_SIZE),
		CITY_NEIGHBORHOOD_COUNT * CITY_NEIGHBORHOOD_COUNT, _building_count, _road_records.size()])


func _water_surface(label: String, center: Vector3, span: Vector2) -> void:
	var visual := MeshInstance3D.new()
	visual.name = label
	var mesh := PlaneMesh.new()
	mesh.size = span
	mesh.subdivide_width = 4
	mesh.subdivide_depth = 4
	visual.mesh = mesh
	visual.position = center
	visual.material_override = _get_material("water")
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(visual)


func _create_airport_access_and_runway() -> void:
	# The island is physically separated from the mainland by open water.
	# The 990 m elevated bridge is the only land access in this layout.
	var pier_path := "roads/highway-bridge-pier.glb"
	for pier_x in [2860.0, 3020.0, 3180.0, 3340.0, 3500.0]:
		_add_city_asset(pier_path, Vector3(pier_x, 0.0, 0.0), 0.0, 1.0)
	# Continuous double-height metal guardrails and evenly spaced posts keep the full 990 m deck readable.
	for side in [-1.0, 1.0]:
		for segment_index in range(45):
			var segment_start := 2710.0 + float(segment_index) * 22.0
			var segment_end := segment_start + 22.0
			var start_height := _airport_bridge_height(segment_start)
			var end_height := _airport_bridge_height(segment_end)
			var rail_center := Vector3((segment_start + segment_end) * 0.5,
				(start_height + end_height) * 0.5 + 1.15, side * 15.6)
			_add_box(METAL, rail_center, Vector3(22.2, 0.28, 0.32))
			_add_box(METAL, rail_center - Vector3(0.0, 0.58, 0.0), Vector3(22.2, 0.18, 0.28))
			_add_box(METAL, Vector3(segment_start, start_height + 0.72, side * 15.6), Vector3(0.34, 1.44, 0.34))
			_airport_bridge_guardrail_segments += 1
			_airport_bridge_guardrail_posts += 1
		_add_box(METAL, Vector3(3700.0, _airport_bridge_height(3700.0) + 0.72, side * 15.6), Vector3(0.34, 1.44, 0.34))
		_airport_bridge_guardrail_posts += 1
	_add_city_asset("external/cc0_buildings/airport_terminal_building.glb",
		Vector3(4050.0, 0.0, -140.0), 0.0, 0.82)
	_add_city_asset("external/cc0_buildings/airport_control_tower.glb",
		Vector3(4050.0, 0.0, 180.0), 0.0, 0.78)
	_add_city_asset("external/cc0_buildings/concrete_parking_garage.glb",
		Vector3(4250.0, 0.0, -300.0), 0.0, 0.72)
	_add_city_asset("external/cc0_buildings/hotel_building.glb",
		Vector3(3900.0, 0.0, -300.0), 0.0, 0.62)


func _airport_bridge_height(x: float) -> float:
	var profile: Array[Vector2] = [
		Vector2(2710.0, 0.0), Vector2(2840.0, 5.0), Vector2(3020.0, 9.0),
		Vector2(3220.0, 12.0), Vector2(3420.0, 12.0), Vector2(3580.0, 8.0), Vector2(3700.0, 0.0)
	]
	for index in range(profile.size() - 1):
		var start_point := profile[index]
		var end_point := profile[index + 1]
		if x <= end_point.x:
			return lerpf(start_point.y, end_point.y, clampf(inverse_lerp(start_point.x, end_point.x, x), 0.0, 1.0))
	return 0.0

func _create_amusement_island() -> void:
	# A physically separate entertainment island north of the mainland edge.
	# Its only vehicle access is the dedicated 275 m sea bridge.
	for pier_z in [3330.0, 3415.0, 3500.0]:
		_add_city_asset("roads/highway-bridge-pier.glb", Vector3(1750,0,pier_z), PI * 0.5, 0.78)
	_add_city_asset("external/cc0_buildings/movie_theater_building.glb",
		AMUSEMENT_ISLAND_CENTER + Vector3(-330,0,-80), 0.0, 0.72)
	_add_city_asset("external/cc0_buildings/baseball_stadium.glb",
		AMUSEMENT_ISLAND_CENTER + Vector3(260,0,-70), 0.0, 0.68)
	_add_city_asset("external/cc0_buildings/restaurant_building.glb",
		AMUSEMENT_ISLAND_CENTER + Vector3(-260,0,190), 0.0, 0.58)
	_add_city_asset("external/cc0_buildings/hotel_building.glb",
		AMUSEMENT_ISLAND_CENTER + Vector3(260,0,190), 0.0, 0.58)
	_add_commercial_venue("night_lounge", "external/cc0_buildings/corner_cafe_building.glb",
		Vector3(1900,0,3885), 0.66)


func _create_opposite_coast_port() -> void:
	# Industrial harbor district occupies the opposite (western) shoreline.
	_water_surface("WesternHarborBasin", Vector3(-4400.0, -0.50, 0.0), Vector2(250.0, 1100.0))
	for pier_x in [-3500.0, -3650.0, -3800.0]:
		_add_city_asset("roads/highway-bridge-pier.glb", Vector3(pier_x,0,0), PI * 0.5, 0.78)
	_add_city_asset("external/cc0_buildings/industrial_factory_building.glb",
		Vector3(-4250.0, 0.0, -420.0), 0.0, 0.92)
	_add_city_asset("external/cc0_buildings/industrial_metal_warehouse.glb",
		Vector3(-4250.0, 0.0, -150.0), 0.0, 0.88)
	_add_city_asset("external/cc0_buildings/industrial_factory_building.glb",
		Vector3(-4250.0, 0.0, 150.0), PI * 0.5, 0.88)
	_add_city_asset("external/cc0_buildings/industrial_metal_warehouse.glb",
		Vector3(-4250.0, 0.0, 430.0), PI * 0.5, 0.84)
	_add_city_asset("vehicles/cargo_truck.glb", Vector3(-4380.0, 0.0, -280.0), PI * 0.5, 0.9)
	_add_city_asset("vehicles/cargo_truck.glb", Vector3(-4380.0, 0.0, 280.0), PI * 0.5, 0.9)
	_add_city_asset("external/cc0_buildings/concrete_parking_garage.glb",
		Vector3(-4050.0, 0.0, 600.0), PI * 0.5, 0.72)


func _create_republican_guard_island() -> void:
	# The Republican Guard has its own secured island, separate from the army base and port.
	# Access is limited to the dedicated luxury bridge from the mainland road grid.
	_ground_patch("RepublicanGuardIsland", GUARD_ISLAND_CENTER + Vector3(0.0, -0.18, 0.0), GUARD_ISLAND_SIZE, GRASS)
	_ground_patch("GuardIslandParadeGround", GUARD_ISLAND_CENTER + Vector3(250.0, -0.025, -70.0), Vector2(180.0, 100.0), CONCRETE)
	for pier_z in [-3555.0, -3665.0, -3720.0]:
		_add_city_asset("roads/highway-bridge-pier.glb", Vector3(2750.0, 0.0, pier_z), PI * 0.5, 0.9)
	var bridge_rail_heights: Array[float] = [3.2, 6.7, 8.2, 6.7, 3.2]
	for side in [-1.0, 1.0]:
		for segment_index in range(5):
			var start_z := -3500.0 - float(segment_index) * 55.0
			var end_z := start_z - 55.0
			var rail_y := bridge_rail_heights[segment_index]
			var rail_center := Vector3(2750.0 + side * 14.2, rail_y, (start_z + end_z) * 0.5)
			_add_box(METAL, rail_center, Vector3(0.28, 0.28, 55.5))
			_add_box(METAL, rail_center - Vector3(0.0, 0.62, 0.0), Vector3(0.22, 0.18, 55.5))
			_add_box(METAL, Vector3(2750.0 + side * 14.2, rail_y - 0.55, start_z), Vector3(0.34, 1.25, 0.34))
		_add_box(METAL, Vector3(2750.0 + side * 14.2, 1.5, -3775.0), Vector3(0.34, 1.25, 0.34))
	_add_city_asset("external/cc0_buildings/concrete_parking_garage.glb", Vector3(3040.0, 0.0, -3910.0), 0.0, 0.48)
	_add_city_asset("external/cc0_buildings/industrial_metal_warehouse.glb", Vector3(2460.0, 0.0, -3910.0), 0.0, 0.42)
	var island_sign := Label3D.new()
	island_sign.name = "RepublicanGuardIslandSign"
	island_sign.text = "الحرس الجمهوري • المنطقة العسكرية"
	island_sign.position = GUARD_ISLAND_CENTER + Vector3(0.0, 15.0, 185.0)
	island_sign.font_size = 36
	island_sign.outline_size = 6
	island_sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	island_sign.modulate = Color("#e8d4a2")
	add_child(island_sign)


func _load_city_reserved_positions() -> void:
	_city_reserved_positions.clear()
	var fixed_sites: Array[Vector3] = [
		Vector3(-2800,0,2800), Vector3(-2800,0,-2800), Vector3(2750,0,-4075),
		Vector3(0,0,-112), Vector3(112,0,0), Vector3(0,0,-1362),
		Vector3(180,0,-1362), Vector3(0,0,1138), Vector3(-2500,0,-112),
		Vector3(-1250,0,-112)
	]
	_city_reserved_positions.append_array(fixed_sites)
	# Reserve small neighborhood parks before placing the block buildings.
	for row in range(CITY_NEIGHBORHOOD_COUNT):
		for col in range(CITY_NEIGHBORHOOD_COUNT):
			if (row + col) % 3 == 0:
				var neighborhood_center := Vector3((float(col) - 2.0) * CITY_NEIGHBORHOOD_SPACING, 0.0,
					(float(row) - 2.0) * CITY_NEIGHBORHOOD_SPACING)
				_city_reserved_positions.append(neighborhood_center + Vector3(125.0, 0.0, 125.0))
	var catalog_path := "res://data/city_venues_catalog.json"
	if not FileAccess.file_exists(catalog_path):
		push_warning("[WISE METRO] City venue catalogue missing; landmark lots cannot be reserved.")
		return
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(catalog_path))
	if not parsed is Dictionary:
		push_warning("[WISE METRO] City venue catalogue is invalid; landmark lots cannot be reserved.")
		return
	for venue in parsed.get("venues", []):
		if not venue is Dictionary:
			continue
		var coordinates: Array = venue.get("building_position", venue.get("position", []))
		if coordinates.size() == 3:
			_city_reserved_positions.append(Vector3(float(coordinates[0]), 0.0, float(coordinates[2])))


func _is_reserved_city_lot(lot_position: Vector3) -> bool:
	for reserved_position in _city_reserved_positions:
		if lot_position.distance_to(reserved_position) < 130.0:
			return true
	return false


func _create_complete_city() -> void:
	var neighborhood_names := [
		["Northwest Coast", "North Waterfront", "North Market", "Museum Mile", "East Heights"],
		["West Residential", "Arts Quarter", "Old Market", "Civic Center", "Residential Quarter"],
		["Portside District", "Warehouse Quarter", "Central Business", "Grand Avenue", "East Downtown"],
		["Westside Homes", "Stadium Quarter", "Medical District", "Financial East", "Eastside"],
		["South Coast", "South Park", "South Market", "Garden District", "South Boulevard"]
	]
	for row in range(CITY_NEIGHBORHOOD_COUNT):
		for col in range(CITY_NEIGHBORHOOD_COUNT):
			var center := Vector3((float(col) - 2.0) * CITY_NEIGHBORHOOD_SPACING, 0.0,
				(float(row) - 2.0) * CITY_NEIGHBORHOOD_SPACING)
			_create_city_neighborhood(center, str(neighborhood_names[row][col]), row, col)


func _create_city_neighborhood(center: Vector3, neighborhood_name: String, row: int, col: int) -> void:
	_active_neighborhood_id = neighborhood_name
	_create_neighborhood_buildings(center, neighborhood_name, row, col)
	_create_neighborhood_furniture(center, neighborhood_name, row, col)
	_active_neighborhood_id = ""


func _create_neighborhood_buildings(center: Vector3, neighborhood_name: String, row: int, col: int) -> void:
	var tower_assets := [
		"external/cc0_buildings/glass_skyscraper_tower.glb",
		"external/cc0_buildings/art_deco_skyscraper.glb",
		"external/cc0_buildings/modern_office_skyscraper.glb",
		"external/cc0_buildings/mid_rise_office_building.glb",
		"external/cc0_buildings/apartment_tower_block.glb",
		"user_pack/new_city_bundle/buildings/apartment_block.glb",
		"user_pack/new_city_bundle/buildings/corner_shop_block.glb",
		"user_pack/new_city_bundle/buildings/workshop_building.glb",
		"external/cc0_buildings/hotel_building.glb",
		"external/cc0_buildings/city_block_corner_building.glb",
		"external/cc0_buildings/downtown_storefront_row.glb",
		"external/cc0_buildings/corner_cafe_building.glb",
		"external/cc0_buildings/corner_grocery_store.glb",
		"external/cc0_buildings/restaurant_building.glb",
		"external/cc0_buildings/public_library_building.glb",
		"external/cc0_buildings/movie_theater_building.glb",
		"external/cc0_buildings/modern_school_building.glb",
		"external/cc0_buildings/supermarket_building.glb",
		"external/cc0_buildings/shopping_mall_building.glb",
		"external/cc0_buildings/concrete_parking_garage.glb",
		"external/cc0_buildings/industrial_factory_building.glb",
		"external/cc0_buildings/industrial_metal_warehouse.glb",
		"external/cc0_buildings/baseball_stadium.glb",
		"external/cc0_buildings/mint/modern_apartment_building.glb",
		"external/cc0_buildings/mint/modern_commercial_building.glb",
		"external/cc0_buildings/mint/modern_library_building.glb",
		"external/cc0_buildings/mint/modern_university_building.glb",
		"external/cc0_buildings/mint/modern_office_building.glb",
		"external/cc0_buildings/mint/modern_coffee_shop.glb",
		"external/cc0_buildings/mint/modern_shopping_mall.glb"
	]
	var is_core := row == 2 and col == 2
	var is_waterfront := row == 0 or row == 4
	var is_port := row == 2 and col <= 1
	for lot_row in range(5):
		for lot_col in range(5):
			# One building plot in each 250 m city block, centred between road corridors.
			var lot := Vector3(center.x - 375.0 + float(lot_col) * 250.0, 0.0,
				center.z - 375.0 + float(lot_row) * 250.0)
			if _is_reserved_city_lot(lot):
				continue
			var pick := posmod(row * 97 + col * 43 + lot_row * 7 + lot_col * 11, tower_assets.size())
			var scale_value := 0.56
			if is_core:
				scale_value = 0.82 if (lot_row + lot_col) % 3 == 0 else 0.68
			elif is_waterfront:
				scale_value = 0.48 if (lot_row + lot_col) % 2 == 0 else 0.58
			elif is_port:
				scale_value = 0.62
			elif (row + col + lot_row + lot_col) % 4 == 0:
				scale_value = 0.66
			var yaw := float(posmod(row * 3 + col + lot_row * 2 + lot_col, 4)) * PI * 0.5
			var building := _add_city_asset(str(tower_assets[pick]), lot, yaw, scale_value)
			if building != null:
				building.add_to_group("wise_metro_buildings")
				building.set_meta("land_use", "central_business" if is_core else ("waterfront" if is_waterfront else ("port_industrial" if is_port else "mixed_urban")))
				building.set_meta("neighborhood", neighborhood_name)
			if lot_col < 4:
				_add_box(CONCRETE, Vector3(lot.x + 27.0, -0.02, lot.z + 25.0), Vector3(3.0, 0.12, 42.0))
	if is_core:
		var city_hall := _add_city_asset("external/cc0_buildings/domed_government_capitol.glb", center + Vector3(0,0,-112), 0.0, 0.82)
		if city_hall != null:
			city_hall.name = "CentralCityHall"
			city_hall.add_to_group("wise_city_civic_landmarks")
			city_hall.set_meta("landmark_id", "city_hall")
			city_hall.set_meta("landmark_role", "Government")
		_add_city_asset("external/cc0_buildings/neoclassical_bank_building.glb", center + Vector3(112,0,0), 0.0, 0.76)
	elif row == 1 and col == 2:
		var hospital := _add_city_asset("user_pack/new_city_bundle/buildings/hospital_building.glb", center + Vector3(0,0,-112), 0.0, 0.76)
		if hospital != null:
			hospital.name = "CentralHospital"
			hospital.add_to_group("wise_city_civic_landmarks")
			hospital.set_meta("landmark_id", "hospital")
			hospital.set_meta("landmark_role", "Hospital")
	elif row == 3 and col == 2:
		_add_city_asset("external/cc0_buildings/brick_train_station.glb", center + Vector3(0,0,-112), 0.0, 0.72)
	elif is_port:
		_add_city_asset("external/cc0_buildings/industrial_metal_warehouse.glb", center + Vector3(0,0,-112), 0.0, 0.82)


func _create_neighborhood_furniture(center: Vector3, neighborhood_name: String, row: int, col: int) -> void:
	if (row + col) % 3 == 0:
		var park_center := center + Vector3(125.0, -0.03, 125.0)
		_ground_patch("UrbanPark_%s" % neighborhood_name.replace(" ", "_"), park_center, Vector2(60, 60), GRASS)
		for offset in [Vector3(-18,0,-16), Vector3(18,0,-16), Vector3(-18,0,16), Vector3(18,0,16)]:
			_add_tree(park_center + offset, 0.78)
	# Keep street furniture at the road junctions, clear of the 250 m building plots.
	for offset in [Vector3(-30,0,-30), Vector3(30,0,-30), Vector3(-30,0,30), Vector3(30,0,30)]:
		_add_lamp(center + offset)
	_add_city_asset("props/city_furniture/transit/bus-stop.glb", center + Vector3(-22,0,-34), PI * 0.5, 0.9)
	_add_city_asset("props/city_furniture/transit/bus-stop.glb", center + Vector3(22,0,34), -PI * 0.5, 0.9)
	_add_city_asset("props/city_furniture/emergency/fire-hydrant.glb", center + Vector3(-34,0,22), 0.0, 0.9)
	_add_city_asset("props/city_furniture/signs/stop-sign.glb", center + Vector3(34,0,-22), PI, 0.9)
	_add_city_asset("props/city_furniture/parks/litter-bin.glb", center + Vector3(18,0,18), 0.0, 0.9)
	_add_city_asset("props/city_furniture/parks/bike-rack.glb", center + Vector3(-18,0,18), PI * 0.5, 0.9)
	_add_city_asset("props/city_furniture/commerce/vending-machine.glb", center + Vector3(20,0,-20), PI, 0.9)
	_add_city_asset("props/city_furniture/signs/street-name-sign.glb", center + Vector3(28,0,8), PI * 0.5, 0.9)
	if row == 2 and col == 2:
		for offset in [Vector3(-18,0,-18), Vector3(18,0,-18), Vector3(-18,0,18), Vector3(18,0,18)]:
			_add_city_asset("props/city_furniture/traffic/traffic-signal.glb", center + offset, 0.0, 0.9)


func get_world_summary() -> Dictionary:
	var weapon_shop_count := 0
	var pharmacy_count := 0
	var clothing_shop_count := 0
	for venue in get_tree().get_nodes_in_group("wise_city_commercial_venues"):
		var venue_id := str(venue.get_meta("venue_id", ""))
		if venue_id.begins_with("weapon_shop_"): weapon_shop_count += 1
		if venue_id.begins_with("pharmacy_"): pharmacy_count += 1
		if venue_id.begins_with("clothing_shop_"): clothing_shop_count += 1
	return {
		"world_mode": "single_continuous_city",
		"onestate_capture_points": get_tree().get_nodes_in_group("onestate_capture_points").size(),
		"gang_headquarters": get_tree().get_nodes_in_group("gang_headquarters").size(),
		"gang_hq_parking": get_tree().get_nodes_in_group("gang_headquarters_parking").size(),
		"civic_faction_landmarks": get_tree().get_nodes_in_group("wise_city_civic_landmarks").size(),
		"weapon_shops": weapon_shop_count,
		"pharmacies": pharmacy_count,
		"clothing_shops": clothing_shop_count,
		"fuel_stations": get_tree().get_nodes_in_group("wise_city_fuel_stations").size(),
		"service_garages": get_tree().get_nodes_in_group("wise_city_service_garages").size(),
		"neighborhoods": CITY_NEIGHBORHOOD_COUNT * CITY_NEIGHBORHOOD_COUNT,
		"buildings": _building_count,
		"city_block_layout": "5x5_neighborhoods_with_250m_block_spacing",
		"city_block_spacing_m": 250.0,
		"city_reserved_site_count": _city_reserved_positions.size(),
		"mainland_size_m": MAINLAND_SIZE,
		"mainland_west_edge_m": -MAINLAND_SIZE.x * 0.5,
		"mainland_east_edge_m": MAINLAND_SIZE.x * 0.5,
		"mainland_north_edge_m": -MAINLAND_SIZE.y * 0.5,
		"mainland_south_edge_m": MAINLAND_SIZE.y * 0.5,
		"airport_island_center": AIRPORT_ISLAND_CENTER,
		"airport_island_size_m": AIRPORT_ISLAND_SIZE,
		"amusement_island_center": AMUSEMENT_ISLAND_CENTER,
		"amusement_island_size_m": AMUSEMENT_ISLAND_SIZE,
		"guard_island_center": GUARD_ISLAND_CENTER,
		"guard_island_size_m": GUARD_ISLAND_SIZE,
		"guard_island_water_gap_m": absf(GUARD_ISLAND_CENTER.z + GUARD_ISLAND_SIZE.y * 0.5 - (-MAINLAND_SIZE.y * 0.5)),
		"guard_bridge_approx_length_m": 275.0,
		"amusement_bridge_length_m": 275.0,
		"airport_water_gap_m": AIRPORT_ISLAND_CENTER.x - AIRPORT_ISLAND_SIZE.x * 0.5 - MAINLAND_SIZE.x * 0.5,
		"port_water_gap_m": -MAINLAND_SIZE.x * 0.5 - (PORT_COMPLEX_CENTER.x + PORT_COMPLEX_SIZE.x * 0.5),
		"amusement_water_gap_m": AMUSEMENT_ISLAND_CENTER.z - AMUSEMENT_ISLAND_SIZE.y * 0.5 - MAINLAND_SIZE.y * 0.5,
		"airport_bridge_name": "جسر المطار البحري الطويل",
		"airport_bridge_approx_length_m": 990.0,
		"airport_bridge_guardrail_segments": _airport_bridge_guardrail_segments,
		"airport_bridge_guardrail_posts": _airport_bridge_guardrail_posts,
		"port_center": PORT_COMPLEX_CENTER,
		"port_side": "west_opposite_airport",
		"world_size_m": WORLD_SIZE,
		"world_east_west_span_m": WORLD_SIZE.x,
		"world_north_south_span_m": WORLD_SIZE.y,
		"world_bounds_area_km2": 76.5,
		"roads": _road_records.duplicate(true),
		"regions": _region_records.duplicate(true),
		"road_triangles": _road_faces.size() / 3
	}


func _setup_materials() -> void:
	_materials[ASPHALT] = _surface_material("Asphalt012", Color(0.32, 0.34, 0.36), 0.95)
	_materials[CONCRETE] = _surface_material("Concrete034", Color(0.55, 0.54, 0.50), 0.92)
	_materials[STONE] = _surface_material("Concrete034", Color(0.70, 0.65, 0.55), 0.90)
	_materials[GRASS] = _surface_material("Grass004", Color(0.34, 0.42, 0.28), 1.0)
	_materials[SAND] = _surface_material("", Color(0.68, 0.53, 0.34), 1.0)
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
	# 9 x 8.5 km seamless metropolitan world with a full-scale arterial grid.
	for lane in range(-13, 14):
		var coordinate := float(lane) * 250.0
		var road_type := "arterial" if lane % 3 == 0 else "local"
		var width := 19.0 if road_type == "arterial" else 11.0
		_add_route("محور حضري شرقي-غربي %d" % lane, road_type, width, [
			Vector3(-3250,0,coordinate), Vector3(-2500,0,coordinate), Vector3(-1250,0,coordinate),
			Vector3(0,0,coordinate), Vector3(1250,0,coordinate), Vector3(2500,0,coordinate), Vector3(3250,0,coordinate)])
		_add_route("شارع حضري شمالي-جنوبي %d" % lane, road_type, width, [
			Vector3(coordinate,0,-3250), Vector3(coordinate,0,-2500), Vector3(coordinate,0,-1250),
			Vector3(coordinate,0,0), Vector3(coordinate,0,1250), Vector3(coordinate,0,2500), Vector3(coordinate,0,3250)])
	_add_route("الحزام السريع للمدينة", "highway", 27.0, [
		Vector3(-3300,0,-3300), Vector3(-1650,0,-3300), Vector3(0,0,-3300), Vector3(1650,0,-3300), Vector3(3300,0,-3300),
		Vector3(3300,0,-1650), Vector3(3300,0,0), Vector3(3300,0,1650), Vector3(3300,0,3300),
		Vector3(1650,0,3300), Vector3(0,0,3300), Vector3(-1650,0,3300), Vector3(-3300,0,3300),
		Vector3(-3300,0,1650), Vector3(-3300,0,0), Vector3(-3300,0,-1650), Vector3(-3300,0,-3300)])
	_add_route("طريق الواجهة الساحلية الشمالية", "arterial", 22.0, [
		Vector3(-3300,0,-2700), Vector3(-2200,0,-2700), Vector3(-1100,0,-2700),
		Vector3(0,0,-2700), Vector3(1100,0,-2700), Vector3(2200,0,-2700), Vector3(3300,0,-2700)])
	_add_route("محور وسط الأعمال", "arterial", 23.0, [
		Vector3(0,0,-3300), Vector3(0,0,-2200), Vector3(0,0,-1100),
		Vector3(0,0,0), Vector3(0,0,1100), Vector3(0,0,2200), Vector3(0,0,3300)])
	_add_route("طريق الوصول الغربي إلى الميناء", "highway", 25.0, [
		Vector3(-3200,0,0), Vector3(-3400,0,0)])
	_add_route("جسر الوصول إلى الميناء", "bridge", 25.0, [
		Vector3(-3400,0,0), Vector3(-3525,2,0), Vector3(-3650,3,0), Vector3(-3775,2,0), Vector3(-3900,0,0)])
	_add_route("طريق الميناء الداخلي", "highway", 25.0, [
		Vector3(-3900,0,0), Vector3(-4200,0,0), Vector3(-4400,0,0)])
	_add_route("طريق الميناء الدائري", "arterial", 18.0, [
		Vector3(-4200,0,-600), Vector3(-4400,0,-300), Vector3(-4400,0,300),
		Vector3(-4200,0,600), Vector3(-4000,0,650), Vector3(-3900,0,500)])
	# Tie the elevated sea bridge into the last mainland arterial before crossing water.
	_add_route("وصلة الطريق إلى جسر المطار", "arterial", 24.0, [Vector3(2750,0,0), Vector3(2710,0,0)])
	# Airport island is separated by open sea; the elevated bridge is the only road link.
	_add_route("جسر المطار البحري الطويل", "bridge", 32.0, [
		Vector3(2710,0,0), Vector3(2840,5,0), Vector3(3020,9,0), Vector3(3220,12,0),
		Vector3(3420,12,0), Vector3(3580,8,0), Vector3(3700,0,0)])
	_add_route("طريق المطار الداخلي", "arterial", 20.0, [
		Vector3(3700,0,0), Vector3(3900,0,0), Vector3(4100,0,0), Vector3(4400,0,0)])
	_add_route("مدرج مطار وايز الدولي", "runway", 48.0, [
		Vector3(4400,0,-570), Vector3(4400,0,-285), Vector3(4400,0,0),
		Vector3(4400,0,285), Vector3(4400,0,570)])
	_add_route("ممر الطائرات إلى المدرج", "taxiway", 19.0, [
		Vector3(3900,0,-90), Vector3(4100,0,-90), Vector3(4300,0,-90), Vector3(4400,0,-90)])
	_add_route("جسر النهر الحضري", "bridge", 20.0, [
		Vector3(-300,0,-450), Vector3(-150,2,-450), Vector3(0,2,-450), Vector3(150,2,-450), Vector3(300,0,-450)])
	_add_route("طريق دخول سوق السيارات", "local", 18.0, [
		Vector3(-14,0,-250), Vector3(-14,0,-235), Vector3(-14,0,-220)])
	_add_route("وصلة طريق جزيرة الحرس", "arterial", 20.0, [
		Vector3(2750,0,-3250), Vector3(2750,0,-3375), Vector3(2750,0,-3500)])
	_add_route("جسر الحرس الجمهوري الفاخر", "bridge", 28.0, [
		Vector3(2750,0,-3500), Vector3(2750,4,-3555), Vector3(2750,7,-3610),
		Vector3(2750,7,-3665), Vector3(2750,4,-3720), Vector3(2750,0,-3775)])
	_add_route("طريق جزيرة الحرس الداخلي", "arterial", 20.0, [
		Vector3(2750,0,-3775), Vector3(2750,0,-3890), Vector3(2750,0,-4010)])
	_add_route("وصلة موقف الحرس الجمهوري", "local", 12.0, [
		Vector3(2750,0,-4010), Vector3(2790,0,-4025), Vector3(2825,0,-4040)])
	_add_route("جسر جزيرة الملاهي", "bridge", 22.0, [
		Vector3(1750,0,3250), Vector3(1750,2,3340), Vector3(1750,3,3430),
		Vector3(1750,2,3520), Vector3(1750,0,3525)])
	_add_route("طريق جزيرة الملاهي الداخلي", "arterial", 18.0, [
		Vector3(1750,0,3525), Vector3(1750,0,3650), Vector3(1750,0,3850), Vector3(1750,0,4050)])
	_add_route("وصلة مدخل الحانة", "local", 12.0, [
		Vector3(1750,0,3885), Vector3(1825,0,3885), Vector3(1900,0,3885)])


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
	var asset_scale := scale_value
	if relative_path.begins_with("external/cc0_buildings/mint/"):
		asset_scale *= 10.0
	anchor.scale = Vector3.ONE * asset_scale
	anchor.set_meta("city_asset_source", relative_path)
	add_child(anchor)
	# Centre the horizontal pivot and seat the lowest mesh point exactly on the district ground.
	visual.position = Vector3(-bounds.get_center().x, -bounds.position.y, -bounds.get_center().z)
	anchor.add_child(visual)
	for collision_object in visual.find_children("*", "CollisionObject3D", true, false):
		(collision_object as CollisionObject3D).collision_layer = 0
		(collision_object as CollisionObject3D).collision_mask = 0
	# Imported building meshes keep their own appearance; the city root supplies
	# a simple authoritative static blocker so vehicles and pedestrians cannot pass through.
	if relative_path.begins_with("external/cc0_buildings/") or relative_path.begins_with("user_pack/new_city_bundle/buildings/"):
		var blocker := StaticBody3D.new()
		blocker.name = "CityBuildingCollision"
		var blocker_shape := CollisionShape3D.new()
		var blocker_box := BoxShape3D.new()
		blocker_box.size = Vector3(maxf(bounds.size.x, 1.0), maxf(bounds.size.y, 1.0), maxf(bounds.size.z, 1.0))
		blocker_shape.shape = blocker_box
		blocker_shape.position = Vector3(0.0, bounds.size.y * 0.5, 0.0)
		blocker.add_child(blocker_shape)
		anchor.add_child(blocker)
	if relative_path.begins_with("external/cc0_buildings/") or relative_path.begins_with("user_pack/new_city_bundle/buildings/"):
		_building_count += 1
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
		var flat_delta := Vector3(b.x - a.x, 0.0, b.z - a.z)
		var length := flat_delta.length()
		if length < 0.1:
			continue
		var side := Vector3(-flat_delta.z, 0.0, flat_delta.x).normalized()
		# Subdivide long road spans into <= 50 m collision/visual quads. This
		# keeps the road mesh well-conditioned and produces a dense continuous
		# triangle surface instead of one very long collision polygon per span.
		var chunk_count := maxi(1, ceili(length / 50.0))
		for chunk_index in range(chunk_count):
			var t0 := float(chunk_index) / float(chunk_count)
			var t1 := float(chunk_index + 1) / float(chunk_count)
			var a0 := a.lerp(b, t0)
			var b0 := a.lerp(b, t1)
			var aa := a0 + Vector3(0.0, 0.08, 0.0)
			var bb := b0 + Vector3(0.0, 0.08, 0.0)
			_add_road_quad(_shoulder_tool, aa, bb, route_width * 0.5 + edge_width, Vector3.UP, null)
			_add_road_quad(_road_tool, aa + Vector3(0.0, 0.035, 0.0), bb + Vector3(0.0, 0.035, 0.0), route_width * 0.5, Vector3.UP, null)
			var face_height_a := aa.y + 0.035
			var face_height_b := bb.y + 0.035
			var left_a := Vector3(a0.x, face_height_a, a0.z) + side * (route_width * 0.5)
			var right_a := Vector3(a0.x, face_height_a, a0.z) - side * (route_width * 0.5)
			var left_b := Vector3(b0.x, face_height_b, b0.z) + side * (route_width * 0.5)
			var right_b := Vector3(b0.x, face_height_b, b0.z) - side * (route_width * 0.5)
			_road_faces.append(left_a)
			_road_faces.append(left_b)
			_road_faces.append(right_b)
			_road_faces.append(left_a)
			_road_faces.append(right_b)
			_road_faces.append(right_a)
			if road_type != "runway":
				_add_road_edge_lines(a0, b0, side, route_width, road_type)
				if road_type in ["highway", "arterial", "local", "race", "bridge"]:
					var dash_len := 4.2 if road_type in ["highway", "arterial", "bridge"] else 2.6
					var dash_gap := 15.0 if road_type in ["highway", "arterial", "bridge"] else 11.0
					var lane_offsets: Array[float] = [0.0]
					if road_type in ["highway", "arterial", "bridge"]:
						lane_offsets = [-route_width * 0.24, route_width * 0.24]
					var cursor := 7.0
					while cursor + dash_len < (b0 - a0).length():
						var center_a := a0.lerp(b0, cursor / (b0 - a0).length())
						var center_b := a0.lerp(b0, (cursor + dash_len) / (b0 - a0).length())
						for lane_offset in lane_offsets:
							_add_road_quad(_marking_tool, center_a + Vector3(0.0, 0.16, 0.0) + side * lane_offset,
								center_b + Vector3(0.0, 0.16, 0.0) + side * lane_offset, 0.09, Vector3.UP, null)
						cursor += dash_gap
					if road_type in ["highway", "bridge"]:
						_add_route_median(a0, b0, (b0 - a0).length())
			if road_type == "race":
				_add_road_edge_lines(a0, b0, side, route_width * 0.80, "race_edge")
		_road_records.append({"name": label, "type": road_type, "width": route_width,
			"from": a, "to": b, "length": length})


func is_slippery(world_position: Vector3) -> bool:
	# Vehicle traction queries are safe for every world instance. Only explicitly
	# tagged wet/ice/mud/snow regions reduce traction; normal roads remain dry.
	for region in _region_records:
		var region_type := str(region.get("type", "")).to_lower()
		if region_type not in ["slippery", "ice", "mud", "wet", "snow"]:
			continue
		var center: Vector3 = region.get("center", Vector3.ZERO)
		var extent: Vector3 = region.get("extent", Vector3.ZERO)
		if absf(world_position.x - center.x) <= extent.x * 0.5 and absf(world_position.z - center.z) <= extent.z * 0.5 and absf(world_position.y - center.y) <= maxf(extent.y, 8.0) * 0.5:
			return true
	return false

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


func _add_triangle(tool: SurfaceTool, a: Vector3, b: Vector3, c: Vector3) -> void:
	var normal := (b - a).cross(c - a).normalized()
	tool.set_normal(normal)
	tool.add_vertex(a)
	tool.set_normal(normal)
	tool.add_vertex(b)
	tool.set_normal(normal)
	tool.add_vertex(c)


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


func _add_lamp(pos: Vector3) -> void:
	var height := 5.4
	var basis := Basis.IDENTITY
	_lamp_posts.append(Transform3D(basis.scaled(Vector3(0.14, height, 0.14)), pos + Vector3(0, height * 0.5, 0)))
	_lamp_heads.append(Transform3D(basis.scaled(Vector3(0.72, 0.12, 0.36)), pos + Vector3(0.42, height - 0.08, 0)))
	# Real local light sources are created for the unified city. Shadows stay
	# disabled and the short radius keeps the night scene affordable on Android.
	var glow := OmniLight3D.new()
	glow.name = "StreetLampGlow"
	glow.position = pos + Vector3(0.42, height - 0.22, 0)
	glow.light_color = Color("#ffd99a")
	glow.light_energy = 1.35
	glow.omni_range = 13.0
	glow.omni_attenuation = 1.8
	glow.shadow_enabled = false
	glow.visible = _night_lighting_enabled
	glow.add_to_group("world_street_lamp_light")
	var bulb := MeshInstance3D.new()
	bulb.name = "WarmLampBulb"
	var bulb_mesh := SphereMesh.new()
	bulb_mesh.radius = 0.11
	bulb_mesh.height = 0.22
	bulb.mesh = bulb_mesh
	var bulb_material := StandardMaterial3D.new()
	bulb_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	bulb_material.albedo_color = Color("#ffe4b0")
	bulb_material.emission_enabled = true
	bulb_material.emission = Color("#ffca79")
	bulb_material.emission_energy_multiplier = 2.0
	bulb.material_override = bulb_material
	glow.add_child(bulb)
	add_child(glow)


## Called by the root's authoritative day/night state. Lamps belong to the unified world root.
func set_night_lighting(enabled: bool) -> void:
	_night_lighting_enabled = enabled
	for node in get_tree().get_nodes_in_group("world_street_lamp_light"):
		if is_instance_valid(node):
			node.visible = enabled


func _add_tree(pos: Vector3, scale_value: float) -> void:
	# Use the licensed detailed coastal palm instead of the old cylinder + sphere
	# placeholder. The imported mesh is fitted to a consistent real-world height.
	_add_costa_vista_prop("models/nature/palm_tall.glb", pos, 8.0 * scale_value)


## Build reusable street furniture from the Costa Vista CC0 pack.
## Reusable environment props placed directly in the unified city root.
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


## Place the catalogued public and commercial landmarks in the continuous city.
## The catalogue coordinates are retained so existing gameplay entrances stay aligned.
func _create_commercial_venues() -> void:
	var venues: Array[Dictionary] = [
		{"id": "city_car_market", "asset": "external/cc0_buildings/mint/modern_shopping_mall.glb", "position": Vector3(-14,0,-14), "scale": 0.54},
		{"id": "standard_dealership", "asset": "external/cc0_buildings/mint/modern_commercial_building.glb", "position": Vector3(112,0,30), "scale": 0.62},
		{"id": "city_theatre", "asset": "external/cc0_buildings/movie_theater_building.glb", "position": Vector3(62,0,14), "scale": 0.58},
		{"id": "vehicle_auction", "asset": "external/cc0_buildings/concrete_parking_garage.glb", "position": Vector3(-120,0,-20), "scale": 0.62},
		{"id": "investment_exchange", "asset": "external/cc0_buildings/neoclassical_bank_building.glb", "position": Vector3(62,0,-14), "scale": 0.62},
		{"id": "restaurant_row", "asset": "external/cc0_buildings/mint/modern_coffee_shop.glb", "position": Vector3(150,0,-100), "scale": 0.34},
		{"id": "luxury_dealership", "asset": "external/cc0_buildings/glass_skyscraper_tower.glb", "position": Vector3(300,0,88), "scale": 0.48},
		{"id": "legendary_dealership", "asset": "external/cc0_buildings/hotel_building.glb", "position": Vector3(300,0,190), "scale": 0.52},
		{"id": "motorcycle_dealership", "asset": "external/cc0_buildings/corner_grocery_store.glb", "position": Vector3(-268,0,172), "scale": 0.60},
		{"id": "sports_dealership", "asset": "external/cc0_buildings/modern_office_skyscraper.glb", "position": Vector3(412,0,342), "scale": 0.50}
	]
	for venue in venues:
		_add_commercial_venue(str(venue["id"]), str(venue["asset"]),
			venue["position"] as Vector3, float(venue["scale"]))
	_create_ten_gang_headquarters()
	_create_city_retail_and_fuel_network()
	_create_vehicle_market_plaza()


func _create_vehicle_market_plaza() -> void:
	# Open-air used-car exchange: cars can enter the lot and reach five category markers.
	var center := Vector3(-14.0, 0.0, -14.0)
	# Place the drive-in lot north of the mall and connect it directly to the north arterial.
	_ground_patch("WISEVehicleMarketPlaza", center + Vector3(0.0, -0.045, -166.0), Vector2(220.0, 120.0), ASPHALT)
	for row in range(2):
		for col in range(10):
			var x := -86.0 + float(col) * 19.0
			var z := -218.0 + float(row) * 24.0
			_add_box(PAINT, Vector3(x, 0.045, z), Vector3(0.14, 0.035, 18.0))
	_add_box(PAINT, Vector3(-14.0, 0.045, -232.0), Vector3(190.0, 0.035, 0.16))
	_add_box(PAINT, Vector3(-14.0, 0.045, -208.0), Vector3(190.0, 0.035, 0.16))
	var canopy := MeshInstance3D.new()
	canopy.name = "WISEVehicleMarketCanopy"
	var canopy_mesh := BoxMesh.new()
	canopy_mesh.size = Vector3(196.0, 0.55, 1.2)
	canopy.mesh = canopy_mesh
	canopy.position = Vector3(-14.0, 7.0, -232.0)
	canopy.material_override = _colored_material(Color("#183442"), 0.25, 0.4)
	add_child(canopy)


func _create_civic_faction_landmarks() -> void:
	# Dedicated faction/civic exteriors stay separate from the commercial venues
	# and use hydrated project GLBs instead of the retired compact-city boxes.
	var sites: Array[Dictionary] = [
		{"id":"police_hq","name":"مركز الشرطة الرئيسي","role":"Police","asset":"user_pack/faction_buildings/city-police-station.glb","position":Vector3(-2800,0,2800),"scale":0.66},
		{"id":"army_hq","name":"القاعدة العسكرية الرئيسية","role":"Mountain Military","asset":"user_pack/new_city_bundle/buildings/aircraft_hangar.glb","position":Vector3(-2800,0,-2800),"scale":0.62},
		{"id":"republican_guard_hq","name":"مقر الحرس الجمهوري","role":"Republican Guard","asset":"user_pack/landmarks/قصر/domed-palace.glb","position":Vector3(2750,0,-4075),"scale":0.58},
		{"id":"ems_clinic","name":"عيادة الإسعاف","role":"EMS","asset":"external/cc0_buildings/hospital_building.glb","position":Vector3(180,0,-1362),"scale":0.46},
		{"id":"city_hall_annex","name":"مبنى البلدية","role":"Government","asset":"external/cc0_buildings/mint/city_hall_building.glb","position":Vector3(500,0,-800),"scale":0.72},
		{"id":"parliament","name":"مبنى البرلمان","role":"Government","asset":"external/cc0_buildings/mint/parliament_building.glb","position":Vector3(900,0,-800),"scale":0.72},
		{"id":"natural_history_museum","name":"متحف التاريخ الطبيعي","role":"Museum","asset":"external/cc0_buildings/mint/natural_history_museum.glb","position":Vector3(1300,0,-800),"scale":0.72}
	]
	for site in sites:
		var landmark := _add_city_asset(str(site["asset"]), site["position"] as Vector3, 0.0, float(site["scale"]))
		if landmark == null:
			push_warning("[CivicLandmark] Failed to place " + str(site["id"]))
			continue
		landmark.name = "CivicLandmark_" + str(site["id"])
		landmark.add_to_group("wise_city_civic_landmarks")
		landmark.set_meta("landmark_id", str(site["id"]))
		landmark.set_meta("landmark_name_ar", str(site["name"]))
		landmark.set_meta("landmark_role", str(site["role"]))
		var sign := Label3D.new()
		sign.name = "CivicLandmarkSign"
		sign.text = str(site["name"])
		sign.position = Vector3(0.0, 12.0, 0.0)
		sign.font_size = 30
		sign.outline_size = 5
		sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		sign.modulate = Color("#f3e2b8")
		landmark.add_child(sign)


func _create_ten_gang_headquarters() -> void:
	# Ten distinct physical gang properties: six primary HQs host the 36 server-assigned
	# private rooms; four satellite outposts add independent locations and parking.
	var gang_hqs: Array[Dictionary] = [
		{"id":"gang_hq_01","asset":"external/cc0_buildings/industrial_metal_warehouse.glb","position":Vector3(-3200,0,1250),"role":"primary"},
		{"id":"gang_hq_02","asset":"external/cc0_buildings/industrial_factory_building.glb","position":Vector3(-2320,0,-1070),"role":"primary"},
		{"id":"gang_hq_03","asset":"external/cc0_buildings/city_block_corner_building.glb","position":Vector3(-1070,0,180),"role":"primary"},
		{"id":"gang_hq_04","asset":"external/cc0_buildings/downtown_storefront_row.glb","position":Vector3(180,0,2680),"role":"primary"},
		{"id":"gang_hq_05","asset":"external/cc0_buildings/modern_office_skyscraper.glb","position":Vector3(2680,0,2680),"role":"primary"},
		{"id":"gang_hq_06","asset":"external/cc0_buildings/apartment_tower_block.glb","position":Vector3(-2320,0,-2320),"role":"primary"},
		{"id":"gang_hq_07","asset":"external/cc0_buildings/art_deco_skyscraper.glb","position":Vector3(180,0,-2320),"role":"satellite"},
		{"id":"gang_hq_08","asset":"external/cc0_buildings/glass_skyscraper_tower.glb","position":Vector3(2680,0,180),"role":"satellite"},
		{"id":"gang_hq_09","asset":"external/cc0_buildings/hotel_building.glb","position":Vector3(1430,0,1430),"role":"satellite"},
		{"id":"gang_hq_10","asset":"external/cc0_buildings/mid_rise_office_building.glb","position":Vector3(-2320,0,1430),"role":"satellite"}
	]
	for venue in gang_hqs:
		var venue_id := str(venue["id"])
		var hq_no := int(venue_id.trim_prefix("gang_hq_"))
		var is_primary := str(venue.get("role", "satellite")) == "primary"
		var hq_position: Vector3 = venue["position"] as Vector3
		var hq := _add_city_asset(str(venue["asset"]), hq_position, 0.0, 0.56)
		if hq == null:
			push_warning("[GangHQ] Failed to place " + venue_id)
			continue
		hq.name = "GangHeadquarters_" + venue_id
		hq.add_to_group("gang_headquarters")
		hq.set_meta("venue_id", venue_id)
		hq.set_meta("gang_id", hq_no)
		hq.set_meta("gang_hq_role", "primary" if is_primary else "satellite_outpost")
		hq.set_meta("asset_license_scope", "existing_project_asset")
		hq.set_meta("private_room_count", 6 if is_primary else 0)
		hq.set_meta("single_public_entrance", true)
		hq.set_meta("gang_hq_safe_zone", true)
		if is_primary:
			_create_gang_room_routing_anchors(hq, venue_id)
			_create_gang_hq_entry_trigger(hq, venue_id, hq_position)
		else:
			var outpost_sign := Label3D.new()
			outpost_sign.name = "GangSatelliteOutpostSign"
			outpost_sign.text = "مقر عصابة فرعي"
			outpost_sign.position = Vector3(0.0, 4.0, 12.0)
			outpost_sign.font_size = 22
			outpost_sign.outline_size = 5
			outpost_sign.modulate = Color("#e6c27a")
			hq.add_child(outpost_sign)
		_create_gang_hq_parking(venue_id, hq_position + Vector3(42.0, 0.0, 34.0))


func _create_gang_room_routing_anchors(hq: Node3D, venue_id: String) -> void:
	# Non-rendering room anchors are consumed by the interior scene/door router.
	for room_no in range(1, 7):
		var anchor := Node3D.new()
		anchor.name = "GangRoom_%02d" % room_no
		anchor.add_to_group("gang_private_room_anchor")
		anchor.set_meta("venue_id", venue_id)
		anchor.set_meta("room_no", room_no)
		anchor.set_meta("access_policy", "gang_id_server_authoritative")
		var hq_no := int(venue_id.trim_prefix("gang_hq_"))
		var room_position := Vector3(12000.0 + float(hq_no - 1) * 320.0, 0.0, 12000.0 + float(room_no - 1) * 48.0)
		_gang_hq_exit_spawns[str(hq_no)] = hq.global_position + Vector3(0.0, 1.2, 30.0)
		anchor.set_meta("destination_position", room_position + Vector3(0.0, 1.2, 0.0))
		_gang_hq_room_spawns["%d:%d" % [hq_no, room_no]] = room_position + Vector3(0.0, 1.2, 0.0)
		_create_gang_room_interior(anchor, hq_no, room_no, room_position)
		hq.add_child(anchor)


func get_gang_room_spawn(hq_no: int, room_no: int) -> Vector3:
	return _gang_hq_room_spawns.get("%d:%d" % [hq_no, room_no], Vector3.ZERO)


func activate_gang_room(hq_no: int, room_no: int) -> void:
	for room in get_tree().get_nodes_in_group("gang_private_room_interior"):
		if not is_instance_valid(room):
			continue
		var active := int(room.get_meta("hq_no", 0)) == hq_no and int(room.get_meta("room_no", 0)) == room_no
		room.visible = active
		if active:
			if _gang_target_tween != null and _gang_target_tween.is_running():
				_gang_target_tween.kill()
			var moving_target := room.get_node_or_null("TrainingTarget_02")
			if is_instance_valid(moving_target):
				_gang_target_tween = create_tween().set_loops()
				_gang_target_tween.tween_property(moving_target, "position:x", 4.0, 2.0).from(-4.0)
				_gang_target_tween.tween_property(moving_target, "position:x", -4.0, 2.0)


func _on_gang_safe_zone_body_entered(body: Node3D) -> void:
	if body.is_in_group("local_player"):
		body.set_meta("gang_safe_zone", true)


func _on_gang_safe_zone_body_exited(body: Node3D) -> void:
	if body.is_in_group("local_player"):
		body.set_meta("gang_safe_zone", false)


func _on_gang_room_exit_body_entered(body: Node3D, hq_no: int) -> void:
	if body.is_in_group("local_player"):
		exit_gang_hq(body)


func exit_gang_hq(body: Node3D) -> void:
	for room in get_tree().get_nodes_in_group("gang_private_room_interior"):
		if not is_instance_valid(room):
			continue
		if body.global_position.distance_to(room.global_position) <= 40.0:
			room.visible = false
			if _gang_target_tween != null and _gang_target_tween.is_running():
				_gang_target_tween.kill()
			body.set_meta("gang_safe_zone", false)
			var hq_no := int(room.get_meta("hq_no", 0))
			body.global_position = _gang_hq_exit_spawns.get(str(hq_no), Vector3.ZERO)
			body.velocity = Vector3.ZERO
			var dashboard := get_tree().get_first_node_in_group("gang_hq_dashboard")
			if is_instance_valid(dashboard) and dashboard.has_method("close_hq"):
				dashboard.call("close_hq")
			return


func _create_gang_hq_entry_trigger(hq: Node3D, venue_id: String, hq_position: Vector3) -> void:
	_gang_room_asset(hq, "res://assets/models/generated/interiors/security_metal_detector.glb", "GangHQMetalDetector", Vector3(0.0,0.0,17.0), 0.9)
	_gang_room_asset(hq, "res://assets/models/generated/interiors/security_turnstile.glb", "GangHQAccessTurnstile", Vector3(2.2,0.0,17.0), 0.85)
	_gang_room_asset(hq, "res://assets/models/wise_city_patrol_officer_generated.glb", "GangHQSecurityNPC", Vector3(-3.0,0.0,15.5), 0.9)
	for camera_offset in [Vector3(-11.0,5.2,-8.0), Vector3(11.0,5.2,-8.0), Vector3(-11.0,5.2,8.0), Vector3(11.0,5.2,8.0)]:
		_gang_room_asset(hq, "res://assets/models/generated/urban/cctv_security_pole.glb", "GangHQCamera_%d_%d" % [int(camera_offset.x), int(camera_offset.z)], camera_offset, 0.32)
	var entry := Area3D.new()
	entry.name = "SingleGangEntrance_" + venue_id
	entry.position = Vector3(0.0, 1.4, 20.0)
	entry.monitoring = true
	entry.monitorable = true
	entry.collision_layer = 0
	entry.collision_mask = 1
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(5.5, 3.0, 5.0)
	shape.shape = box
	entry.add_child(shape)
	entry.body_entered.connect(_on_gang_hq_entry_body_entered.bind(venue_id))
	hq.add_child(entry)
	var sign := Label3D.new()
	sign.name = "GangHQEntrySign"
	sign.text = "مقر العصابات | دخول الأعضاء"
	sign.position = Vector3(0.0, 4.2, 20.0)
	sign.font_size = 22
	sign.outline_size = 5
	sign.modulate = Color("#e6c27a")
	hq.add_child(sign)


func _on_gang_hq_entry_body_entered(body: Node3D, venue_id: String) -> void:
	if not body.is_in_group("local_player") or _gang_hq_entry_pending:
		return
	if not ApiClient.has_authenticated_session():
		return
	_gang_hq_entry_pending = true
	var request_error: Error = ApiClient.enter_v73_gang_hq()
	if request_error != OK:
		_gang_hq_entry_pending = false
		push_warning("[GangHQ] Entry request could not be started: " + str(request_error))


func finish_gang_hq_entry() -> void:
	_gang_hq_entry_pending = false


func _create_gang_room_interior(anchor: Node3D, hq_no: int, room_no: int, center: Vector3) -> void:
	var room := Node3D.new()
	room.name = "LuxuryGangInterior_%02d_%02d" % [hq_no, room_no]
	room.position = center
	room.add_to_group("gang_private_room_interior")
	room.visible = false
	room.set_meta("hq_no", hq_no)
	room.set_meta("room_no", room_no)
	room.set_meta("safe_zone", true)
	room.set_meta("gang_id_server_authoritative", true)
	add_child(room)
	var safe_area := Area3D.new()
	safe_area.name = "GangRoomSafeZone"
	safe_area.position = Vector3(0.0, 4.0, 0.0)
	safe_area.collision_layer = 0
	safe_area.collision_mask = 1
	var safe_shape := CollisionShape3D.new()
	var safe_box := BoxShape3D.new()
	safe_box.size = Vector3(27.0, 8.0, 19.0)
	safe_shape.shape = safe_box
	safe_area.add_child(safe_shape)
	safe_area.body_entered.connect(_on_gang_safe_zone_body_entered)
	safe_area.body_exited.connect(_on_gang_safe_zone_body_exited)
	room.add_child(safe_area)
	var dark := _gang_room_material(Color("#111925"), 0.72, 0.28)
	var wall := _gang_room_material(Color("#202b39"), 0.58, 0.34)
	var gold := _gang_room_material(Color("#c7a15a"), 0.72, 0.25, 0.45)
	var leather := _gang_room_material(Color("#3b3027"), 0.22, 0.5)
	var screen := _gang_room_material(Color("#123d46"), 0.18, 0.22, 0.25)
	_gang_room_box(room, "MarbleFloor", Vector3(0,-0.18,0), Vector3(28,0.36,20), dark)
	_gang_room_box(room, "RearWall", Vector3(0,4.5,-10), Vector3(28,9,0.45), wall)
	_gang_room_box(room, "LeftWall", Vector3(-14,4.5,0), Vector3(0.45,9,20), wall)
	_gang_room_box(room, "RightWall", Vector3(14,4.5,0), Vector3(0.45,9,20), wall)
	_gang_room_box(room, "FrontLeftWall", Vector3(-9,4.5,10), Vector3(10,9,0.45), wall)
	_gang_room_box(room, "FrontRightWall", Vector3(9,4.5,10), Vector3(10,9,0.45), wall)
	_gang_room_box(room, "Ceiling", Vector3(0,9.1,0), Vector3(28,0.35,20), dark)
	_create_gang_facility_access_layout(room, hq_no, room_no, wall, gold)
	_gang_room_box(room, "GoldRearTrim", Vector3(0,8.7,-9.68), Vector3(27,0.12,0.12), gold, false)
	_gang_room_asset(room, "res://assets/models/generated/interiors/executive_office_desk.glb", "LeaderExecutiveDesk", Vector3(0,0,-6.0), 1.0)
	_gang_room_asset(room, "res://assets/models/generated/interiors/ergonomic_office_chair.glb", "LeaderErgonomicChair", Vector3(0,0,-8.0), 0.9)
	_gang_room_asset(room, "res://assets/models/generated/interiors/four_drawer_filing_cabinet.glb", "GangVaultCabinet", Vector3(-10.5,0,-6.0), 1.1)
	_gang_room_asset(room, "res://assets/models/generated/interiors/desktop_monitor.glb", "ControlDisplayModel", Vector3(10.5,0,-6.0), 0.8)
	_gang_room_asset(room, "res://assets/models/generated/interiors/reception_counter_glass.glb", "GangStoreCounter", Vector3(-10.5,0,1.0), 0.75)
	_gang_room_asset(room, "res://assets/models/generated/interiors/police_equipment_locker.glb", "ArmoryLocker", Vector3(10.5,0,1.0), 0.9)
	_gang_room_asset(room, "res://assets/models/generated/interiors/office_bookcase.glb", "GangWardrobeCabinet", Vector3(-10.5,0,6.5), 0.85)
	_gang_room_box(room, "GangVaultAccessPanel", Vector3(-10.5,1.4,-5.0), Vector3(0.75,0.9,0.12), gold, false)
	_gang_room_box(room, "ControlConsoleBase", Vector3(10.5,0.65,-6.0), Vector3(2.0,0.25,1.2), wall)
	_gang_room_box(room, "ArmoryDisplayRail", Vector3(10.5,2.5,1.0), Vector3(3.0,0.12,0.18), gold, false)
	_gang_room_box(room, "TrainingMat", Vector3(0,0.08,3.0), Vector3(8.0,0.12,5.0), leather, false)
	var target_materials: Array[Material] = [
		_gang_room_material(Color("#d9d9d2"), 0.1, 0.4),
		_gang_room_material(Color("#b84b42"), 0.15, 0.35),
		_gang_room_material(Color("#252a32"), 0.35, 0.3)
	]
	for target_index in range(3):
		var target_root := Node3D.new()
		target_root.name = "TrainingTarget_%02d" % (target_index + 1)
		target_root.position = Vector3(float(target_index - 1) * 4.0, 2.7, -8.6)
		if target_index == 1:
			target_root.add_to_group("gang_training_moving_target")
		room.add_child(target_root)
		var target_board := MeshInstance3D.new()
		var target_disc := CylinderMesh.new()
		target_disc.top_radius = 0.9
		target_disc.bottom_radius = 0.9
		target_disc.height = 0.14
		target_board.mesh = target_disc
		target_board.rotation.x = PI * 0.5
		target_board.material_override = target_materials[0]
		target_root.add_child(target_board)
		var bullseye := MeshInstance3D.new()
		var center_disc := CylinderMesh.new()
		center_disc.top_radius = 0.28
		center_disc.bottom_radius = 0.28
		center_disc.height = 0.16
		bullseye.mesh = center_disc
		bullseye.rotation.x = PI * 0.5
		bullseye.position.z = -0.025
		bullseye.material_override = target_materials[1]
		target_root.add_child(bullseye)
	var exit_area := Area3D.new()
	exit_area.name = "GangRoomExit"
	exit_area.position = Vector3(0.0, 1.2, 8.6)
	exit_area.collision_layer = 0
	exit_area.collision_mask = 1
	var exit_shape := CollisionShape3D.new()
	var exit_box := BoxShape3D.new()
	exit_box.size = Vector3(4.0, 2.5, 1.5)
	exit_shape.shape = exit_box
	exit_area.add_child(exit_shape)
	exit_area.body_entered.connect(_on_gang_room_exit_body_entered.bind(hq_no))
	room.add_child(exit_area)
	var exit_label := Label3D.new()
	exit_label.text = "خروج"
	exit_label.position = Vector3(0.0, 2.8, 9.2)
	exit_label.font_size = 22
	exit_label.modulate = Color("#e6c27a")
	room.add_child(exit_label)
	_gang_room_box(room, "LeaderboardScreen", Vector3(0,3.6,-9.55), Vector3(6.0,2.5,0.16), screen, false)
	_gang_room_box(room, "RewardPedestal", Vector3(7.0,0.65,6.8), Vector3(1.8,1.3,1.8), gold)
	var emblem := Label3D.new()
	emblem.name = "GangRoomEmblem"
	emblem.text = "WISE CITY  |  GANG %02d" % [hq_no * 10 + room_no]
	emblem.position = Vector3(0,6.5,-9.55)
	emblem.font_size = 28
	emblem.outline_size = 6
	emblem.modulate = Color("#e6c27a")
	room.add_child(emblem)
	var light := OmniLight3D.new()
	light.name = "LuxuryCeilingLight"
	light.position = Vector3(0,7.6,0)
	light.light_color = Color("#f4d49a")
	light.light_energy = 1.7
	light.omni_range = 24.0
	room.add_child(light)



func _create_gang_facility_access_layout(room: Node3D, hq_no: int, room_no: int,
		wall_material: Material, gold_material: Material) -> void:
	# Five secured bays behind a full-height partition; the sixth door is the HQ entrance.
	var bay_centers: Array[float] = [-11.0, -5.5, 0.0, 5.5, 11.0]
	var door_width := 2.35
	var partition_z := -2.0
	var wall_y := 4.5
	var wall_height := 9.0
	var cursor := -13.75
	for center in bay_centers:
		var opening_left := center - door_width * 0.5
		if opening_left > cursor:
			var width := opening_left - cursor
			_gang_room_box(room, "FacilityPartition_%02d_%02d_%02d" % [hq_no, room_no, int(center + 20.0)],
				Vector3((cursor + opening_left) * 0.5, wall_y, partition_z),
				Vector3(width, wall_height, 0.38), wall_material)
		cursor = center + door_width * 0.5
	if cursor < 13.75:
		_gang_room_box(room, "FacilityPartitionEnd_%02d_%02d" % [hq_no, room_no],
			Vector3((cursor + 13.75) * 0.5, wall_y, partition_z),
			Vector3(13.75 - cursor, wall_height, 0.38), wall_material)
	for divider_index in range(4):
		var divider_x := -8.25 + float(divider_index) * 5.5
		_gang_room_box(room, "FacilityBayDivider_%02d_%02d_%02d" % [hq_no, room_no, divider_index],
			Vector3(divider_x, wall_y, -6.0), Vector3(0.32, wall_height, 7.6), wall_material)
	var facilities := [
		["briefing", "door_briefing", -11.0],
		["garage", "door_garage", -5.5],
		["armory", "door_armory", 0.0],
		["vault", "door_vault", 5.5],
		["command_room", "door_command_room", 11.0]
	]
	for item in facilities:
		_gang_room_create_facility_door(room, hq_no, room_no, str(item[0]), str(item[1]),
			Vector3(float(item[2]) - door_width * 0.5, 0.15, partition_z),
			door_width, 4.8, gold_material, Vector3(door_width * 0.5, 0.0, 1.55), 1.0)
	_gang_room_create_facility_door(room, hq_no, room_no, "hq_entry", "door_hq_entry",
		Vector3(-3.7, 0.15, 9.75), 7.4, 6.2, gold_material,
		Vector3(3.7, 0.0, -1.55), -1.0)


func _gang_room_create_facility_door(room: Node3D, hq_no: int, room_no: int,
		facility_key: String, door_key: String, hinge_position: Vector3,
		width: float, height: float, gold_material: Material,
		marker_offset: Vector3, open_direction: float) -> Node3D:
	var hinge := Node3D.new()
	hinge.name = "FacilityDoor_%02d_%02d_%s" % [hq_no, room_no, door_key]
	hinge.position = hinge_position
	hinge.add_to_group("gang_facility_door")
	hinge.set_meta("facility_key", facility_key)
	hinge.set_meta("door_key", door_key)
	hinge.set_meta("hq_no", hq_no)
	hinge.set_meta("room_no", room_no)
	hinge.set_meta("door_width", width)
	hinge.set_meta("marker_offset", marker_offset)
	var door_script := load("res://scripts/systems/gang_facility_door.gd") as Script
	if door_script != null:
		hinge.set_script(door_script)
	if hinge.has_method("set"):
		hinge.set("open_direction", open_direction)
	var panel_center := Vector3(width * 0.5, height * 0.5, 0.0)
	var metal := StandardMaterial3D.new()
	metal.albedo_color = Color("#263445")
	metal.metallic = 0.78
	metal.roughness = 0.24
	metal.clearcoat_enabled = true
	metal.clearcoat = 0.65
	metal.emission_enabled = true
	metal.emission = Color("#8e7549")
	metal.emission_energy_multiplier = 0.16
	var panel := MeshInstance3D.new()
	panel.name = "ArmoredDoorLeaf"
	var panel_mesh := BoxMesh.new()
	panel_mesh.size = Vector3(width, height, 0.22)
	panel.mesh = panel_mesh
	panel.position = panel_center
	panel.material_override = metal
	panel.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	hinge.add_child(panel)
	for trim_spec in [
		[Vector3(0.05, height * 0.5, 0.14), Vector3(0.08, height, 0.08)],
		[Vector3(width - 0.05, height * 0.5, 0.14), Vector3(0.08, height, 0.08)],
		[Vector3(width * 0.5, height - 0.05, 0.14), Vector3(width, 0.08, 0.08)]
	]:
		var trim := MeshInstance3D.new()
		var trim_mesh := BoxMesh.new()
		trim_mesh.size = trim_spec[1]
		trim.mesh = trim_mesh
		trim.position = trim_spec[0]
		trim.material_override = gold_material
		hinge.add_child(trim)
	var handle := MeshInstance3D.new()
	handle.name = "GoldDoorHandle"
	var handle_mesh := SphereMesh.new()
	handle_mesh.radius = 0.11
	handle_mesh.height = 0.22
	handle.mesh = handle_mesh
	handle.position = Vector3(width - 0.42, height * 0.48, 0.19)
	handle.material_override = gold_material
	hinge.add_child(handle)
	var body := StaticBody3D.new()
	body.name = "DoorLeafCollision"
	var collider := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = Vector3(width, height, 0.22)
	collider.shape = shape
	collider.position = panel_center
	body.add_child(collider)
	hinge.add_child(body)
	room.add_child(hinge)
	return hinge


func _gang_room_asset(parent: Node3D, asset_path: String, node_name: String, local_position: Vector3, uniform_scale: float) -> void:
	if not ResourceLoader.exists(asset_path):
		push_warning("[GangHQ] Missing interior asset: " + asset_path)
		return
	var packed := load(asset_path) as PackedScene
	if packed == null:
		push_warning("[GangHQ] Invalid interior asset scene: " + asset_path)
		return
	var instance := packed.instantiate() as Node3D
	if instance == null:
		return
	instance.name = node_name
	instance.position = local_position
	instance.scale = Vector3.ONE * uniform_scale
	parent.add_child(instance)


func _gang_room_material(color: Color, metallic: float, roughness: float, emission: float = 0.0) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.metallic = metallic
	material.roughness = roughness
	if emission > 0.0:
		material.emission_enabled = true
		material.emission = color
		material.emission_energy_multiplier = emission
	return material


func _gang_room_box(parent: Node3D, label: String, local_position: Vector3, dimensions: Vector3, material: Material, collision: bool = true) -> void:
	var visual := MeshInstance3D.new()
	visual.name = label
	var mesh := BoxMesh.new()
	mesh.size = dimensions
	visual.mesh = mesh
	visual.position = local_position
	visual.material_override = material
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	parent.add_child(visual)
	if collision:
		var body := StaticBody3D.new()
		body.name = label + "Collision"
		var collider := CollisionShape3D.new()
		var box := BoxShape3D.new()
		box.size = dimensions
		collider.shape = box
		body.add_child(collider)
		body.position = local_position
		parent.add_child(body)


func set_gang_activity_waypoint(objective: Dictionary) -> void:
	clear_gang_activity_waypoint()
	if objective.is_empty():
		return
	var marker := Node3D.new()
	marker.name = "GangActivityWaypoint"
	marker.add_to_group("gang_activity_waypoint")
	marker.position = Vector3(float(objective.get("target_x", 0.0)), 0.0, float(objective.get("target_z", 0.0)))
	var beacon := MeshInstance3D.new()
	var cylinder := CylinderMesh.new()
	cylinder.top_radius = 0.45
	cylinder.bottom_radius = 0.45
	cylinder.height = 6.0
	beacon.mesh = cylinder
	beacon.position.y = 3.0
	var material := StandardMaterial3D.new()
	material.albedo_color = Color("#d4af37")
	material.emission_enabled = true
	material.emission = Color("#d4af37")
	material.emission_energy_multiplier = 1.8
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	beacon.material_override = material
	marker.add_child(beacon)
	var label := Label3D.new()
	label.text = str(objective.get("title", "هدف العصابة"))
	label.position.y = 7.0
	label.font_size = 24
	label.outline_size = 6
	label.modulate = Color("#f4dfb0")
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	marker.add_child(label)
	add_child(marker)


func clear_gang_activity_waypoint() -> void:
	for marker in get_tree().get_nodes_in_group("gang_activity_waypoint"):
		if is_instance_valid(marker):
			marker.queue_free()


func _create_gang_hq_parking(venue_id: String, center: Vector3) -> void:
	var parking := Node3D.new()
	parking.name = "GangHQParking_" + venue_id
	parking.position = center
	parking.add_to_group("gang_headquarters_parking")
	parking.set_meta("venue_id", venue_id)
	parking.set_meta("parking_spaces", 3)
	add_child(parking)
	_ground_patch("GangHQParkingSurface_" + venue_id, center + Vector3(0.0, -0.025, 0.0), Vector2(28.0, 20.0), CONCRETE)
	for x_offset in [-13.5, -4.5, 4.5, 13.5]:
		_add_box(PAINT, center + Vector3(x_offset, 0.045, 0.0), Vector3(0.16, 0.035, 15.0))
	_add_box(PAINT, center + Vector3(0.0, 0.045, -7.5), Vector3(27.0, 0.035, 0.16))
	_add_box(PAINT, center + Vector3(0.0, 0.045, 7.5), Vector3(27.0, 0.035, 0.16))
	for x_offset in [-12.0, 12.0]:
		_add_cylinder_visual(METAL, center + Vector3(x_offset, 0.0, 9.0), 0.24, 0.8, 10)


func _create_city_retail_and_fuel_network() -> void:
	var shops: Array[Dictionary] = [
		{"id":"weapon_shop_01","name":"متجر الأسلحة والذخيرة 1","role":"Weapon Shop 01","kind":"weapon","asset":"external/cc0_buildings/downtown_storefront_row.glb","position":Vector3(-2690,0,-190),"scale":0.44},
		{"id":"weapon_shop_02","name":"متجر الأسلحة والذخيرة 2","role":"Weapon Shop 02","kind":"weapon","asset":"external/cc0_buildings/corner_grocery_store.glb","position":Vector3(-1440,0,2310),"scale":0.48},
		{"id":"weapon_shop_03","name":"متجر الأسلحة والذخيرة 3","role":"Weapon Shop 03","kind":"weapon","asset":"external/cc0_buildings/corner_cafe_building.glb","position":Vector3(-190,0,-2690),"scale":0.48},
		{"id":"pharmacy_01","name":"صيدلية 1","role":"Pharmacy 01","kind":"pharmacy","asset":"external/cc0_buildings/corner_cafe_building.glb","position":Vector3(-2690,0,1060),"scale":0.46},
		{"id":"pharmacy_02","name":"صيدلية 2","role":"Pharmacy 02","kind":"pharmacy","asset":"external/cc0_buildings/corner_grocery_store.glb","position":Vector3(-1440,0,-2690),"scale":0.46},
		{"id":"pharmacy_03","name":"صيدلية 3","role":"Pharmacy 03","kind":"pharmacy","asset":"external/cc0_buildings/downtown_storefront_row.glb","position":Vector3(-190,0,2310),"scale":0.42},
		{"id":"pharmacy_04","name":"صيدلية 4","role":"Pharmacy 04","kind":"pharmacy","asset":"external/cc0_buildings/supermarket_building.glb","position":Vector3(1060,0,-1440),"scale":0.40},
		{"id":"clothing_shop_01","name":"متجر الملابس 1","role":"Clothing Store 01","kind":"clothing","asset":"external/cc0_buildings/city_block_corner_building.glb","position":Vector3(-1440,0,1060),"scale":0.44},
		{"id":"clothing_shop_02","name":"متجر الملابس 2","role":"Clothing Store 02","kind":"clothing","asset":"external/cc0_buildings/shopping_mall_building.glb","position":Vector3(-190,0,-190),"scale":0.38},
		{"id":"clothing_shop_03","name":"متجر الملابس 3","role":"Clothing Store 03","kind":"clothing","asset":"external/cc0_buildings/corner_grocery_store.glb","position":Vector3(1060,0,-190),"scale":0.48},
	]
	for shop in shops:
		var landmark: Node3D = _add_commercial_venue(str(shop["id"]), str(shop["asset"]), shop["position"] as Vector3, float(shop["scale"]))
		if landmark != null:
			landmark.set_meta("shop_name_ar", str(shop["name"]))
			landmark.set_meta("shop_kind", str(shop["kind"]))
			landmark.set_meta("shop_role", str(shop["role"]))
			var sign := Label3D.new()
			sign.name = "ShopSign_" + str(shop["id"])
			sign.text = str(shop["name"])
			sign.position = Vector3(0.0, 9.0, 0.0)
			sign.font_size = 28
			sign.outline_size = 5
			sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
			sign.modulate = Color("#f4dfb0")
			landmark.add_child(sign)
	var premium_fuel: Array[Dictionary] = [
		{"id":"fuel_station_premium_01","position":Vector3(-2690,0,-2690)},
		{"id":"fuel_station_premium_02","position":Vector3(-1440,0,-190)},
		{"id":"fuel_station_premium_03","position":Vector3(1060,0,2310)},
		{"id":"fuel_station_premium_04","position":Vector3(2310,0,-1440)}
	]
	var standard_fuel: Array[Dictionary] = [
		{"id":"fuel_station_standard_01","position":Vector3(-2690,0,2310)},
		{"id":"fuel_station_standard_02","position":Vector3(-1440,0,-1440)},
		{"id":"fuel_station_standard_03","position":Vector3(-190,0,1060)},
		{"id":"fuel_station_standard_04","position":Vector3(1060,0,-2690)},
		{"id":"fuel_station_standard_05","position":Vector3(2310,0,1060)}
	]
	for station in premium_fuel:
		_create_fuel_station(str(station["id"]), station["position"] as Vector3, true)
	for station in standard_fuel:
		_create_fuel_station(str(station["id"]), station["position"] as Vector3, false)


func _create_fuel_station(station_id: String, center: Vector3, has_service_garages: bool) -> void:
	var station := Node3D.new()
	station.name = "FuelStation_" + station_id
	station.position = center
	station.add_to_group("wise_city_fuel_stations")
	station.set_meta("station_id", station_id)
	station.set_meta("station_class", "full_service" if has_service_garages else "fuel_only")
	station.set_meta("has_tuning_garage", has_service_garages)
	station.set_meta("has_repair_garage", has_service_garages)
	station.set_meta("pump_count", 4 if has_service_garages else 2)
	add_child(station)
	_ground_patch("FuelStationForecourt_" + station_id, center + Vector3(25.0, -0.03, 20.0), Vector2(180.0, 120.0), ASPHALT)
	var station_shop_assets: Array[String] = [
		"external/cc0_buildings/corner_grocery_store.glb",
		"external/cc0_buildings/corner_cafe_building.glb",
		"external/cc0_buildings/downtown_storefront_row.glb",
		"external/cc0_buildings/supermarket_building.glb"
	]
	var station_shop_asset := station_shop_assets[posmod(station_id.hash(), station_shop_assets.size())]
	var shop := _add_city_asset(station_shop_asset, center + Vector3(-42.0,0.0,0.0), 0.0, 0.36)
	if shop != null:
		shop.name = "FuelStationShop_" + station_id
		shop.add_to_group("wise_city_fuel_station_shops")
		shop.set_meta("station_id", station_id)
	var canopy := MeshInstance3D.new()
	canopy.name = "FuelCanopy"
	var canopy_mesh := BoxMesh.new()
	canopy_mesh.size = Vector3(62.0, 0.7, 32.0)
	canopy.mesh = canopy_mesh
	canopy.position = Vector3(24.0, 5.8, 0.0)
	canopy.material_override = _colored_material(Color("#d8d9d4"), 0.18, 0.5)
	station.add_child(canopy)
	for x in [-5.0, 53.0]:
		for z in [-13.0, 13.0]:
			var post := MeshInstance3D.new()
			var post_mesh := BoxMesh.new()
			post_mesh.size = Vector3(0.55, 5.5, 0.55)
			post.mesh = post_mesh
			post.position = Vector3(x, 2.75, z)
			post.material_override = _colored_material(Color("#777f83"), 0.72, 0.42)
			station.add_child(post)
	for pump_index in range(4 if has_service_garages else 2):
		var pump := Node3D.new()
		pump.name = "FuelPump_%02d" % (pump_index + 1)
		pump.position = Vector3(8.0 + float(pump_index % 2) * 22.0, 0.0, -7.0 if pump_index < 2 else 7.0)
		station.add_child(pump)
		var pedestal := MeshInstance3D.new()
		var pedestal_mesh := BoxMesh.new()
		pedestal_mesh.size = Vector3(1.15, 1.8, 0.9)
		pedestal.mesh = pedestal_mesh
		pedestal.position.y = 0.95
		pedestal.material_override = _colored_material(Color("#e4e8e8"), 0.08, 0.35)
		pump.add_child(pedestal)
		var display := MeshInstance3D.new()
		var display_mesh := BoxMesh.new()
		display_mesh.size = Vector3(0.72, 0.42, 0.08)
		display.mesh = display_mesh
		display.position = Vector3(0.0, 1.35, -0.49)
		display.material_override = _colored_material(Color("#123d45"), 0.1, 0.2)
		pump.add_child(display)
		var hose := MeshInstance3D.new()
		var hose_mesh := CylinderMesh.new()
		hose_mesh.top_radius = 0.045
		hose_mesh.bottom_radius = 0.045
		hose_mesh.height = 1.15
		hose.mesh = hose_mesh
		hose.position = Vector3(0.67, 0.92, 0.0)
		hose.material_override = _colored_material(Color("#202326"), 0.0, 0.8)
		pump.add_child(hose)
	if has_service_garages:
		var tuning := _add_city_asset("user_pack/new_city_bundle/buildings/workshop_building.glb", center + Vector3(92.0,0.0,-35.0), PI * 0.5, 0.34)
		var repair := _add_city_asset("user_pack/new_city_bundle/buildings/workshop_building.glb", center + Vector3(92.0,0.0,45.0), PI * 0.5, 0.34)
		if tuning != null:
			tuning.name = "FuelTuningGarage_" + station_id
			tuning.add_to_group("wise_city_service_garages")
			tuning.set_meta("station_id", station_id)
			tuning.set_meta("garage_service", "vehicle_tuning")
			_add_venue_sign(tuning, "كراج تعديل السيارات")
		if repair != null:
			repair.name = "FuelRepairGarage_" + station_id
			repair.add_to_group("wise_city_service_garages")
			repair.set_meta("station_id", station_id)
			repair.set_meta("garage_service", "vehicle_repair")
			_add_venue_sign(repair, "كراج تصليح السيارات")
	var sign := Label3D.new()
	sign.name = "FuelStationSign"
	sign.text = "محطة وايز المتكاملة" if has_service_garages else "محطة وقود"
	sign.position = Vector3(24.0, 8.0, -18.0)
	sign.font_size = 32
	sign.outline_size = 5
	sign.modulate = Color("#f1d18b")
	station.add_child(sign)


func _add_venue_sign(anchor: Node3D, text_value: String) -> void:
	var sign := Label3D.new()
	sign.name = "VenueSign"
	sign.text = text_value
	sign.position = Vector3(0.0, 8.0, 0.0)
	sign.font_size = 25
	sign.outline_size = 5
	sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	sign.modulate = Color("#f4dfb0")
	anchor.add_child(sign)


func _create_onestate_capture_points() -> void:
	var points: Array[Dictionary] = [
		{"id":"onestate_capture_01","name":"نقطة الاستيلاء الأولى","position":Vector3(-1000,0,-1000)},
		{"id":"onestate_capture_02","name":"نقطة الاستيلاء الثانية","position":Vector3(0,0,1500)},
		{"id":"onestate_capture_03","name":"نقطة الاستيلاء الثالثة","position":Vector3(0,0,3000)}
	]
	for point in points:
		var area := Area3D.new()
		area.name = "OneStateCapturePoint_" + str(point["id"])
		area.position = point["position"]
		area.monitoring = true
		area.monitorable = true
		area.add_to_group("onestate_capture_points")
		area.add_to_group("world_control_points")
		area.set_meta("control_point_id", str(point["id"]))
		area.set_meta("control_point_name", str(point["name"]))
		area.set_meta("capture_mode", "onestate_style_faction_control")
		area.set_meta("capture_radius_m", 85.0)
		var shape := CollisionShape3D.new()
		var cylinder := CylinderShape3D.new()
		cylinder.radius = 85.0
		cylinder.height = 12.0
		shape.shape = cylinder
		area.add_child(shape)
		add_child(area)
		var marker := MeshInstance3D.new()
		marker.name = "OneStateCaptureMarker_" + str(point["id"])
		var ring := TorusMesh.new()
		ring.inner_radius = 82.0
		ring.outer_radius = 85.0
		ring.rings = 4
		ring.ring_segments = 64
		marker.mesh = ring
		marker.position = point["position"] + Vector3(0.0, 0.25, 0.0)
		marker.material_override = _colored_material(Color("#e3b64c"), 0.12, 0.38)
		add_child(marker)
		var label := Label3D.new()
		label.name = "OneStateCaptureLabel_" + str(point["id"])
		label.text = str(point["name"])
		label.position = point["position"] + Vector3(0.0, 4.0, 0.0)
		label.font_size = 28
		label.outline_size = 5
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.modulate = Color("#f5d78d")
		add_child(label)


func _add_commercial_venue(venue_id: String, asset_path: String,
		world_position: Vector3, scale_value: float) -> Node3D:
	var landmark: Node3D = _add_city_asset(asset_path, world_position, 0.0, scale_value)
	if landmark == null:
		push_warning("[CityVenues] Unable to place venue: " + venue_id)
		return null
	landmark.name = "CommercialVenue_" + venue_id
	landmark.add_to_group("wise_city_commercial_venues")
	landmark.set_meta("venue_id", venue_id)
	landmark.set_meta("venue_asset", asset_path)
	return landmark


## Furnish the central pedestrian/commercial district with unique licensed CC0 props.
## Kept separate from foliage so the runtime asset audit can verify provenance.
func _create_costa_vista_street_furniture() -> void:
	var placements: Array[Dictionary] = [
		{"asset": "models/props/bench_park.glb", "position": Vector3(-34.0, 0.0, 22.0), "height": 1.15},
		{"asset": "models/props/bench_park.glb", "position": Vector3(34.0, 0.0, 22.0), "height": 1.15},
		{"asset": "models/props/bus_shelter.glb", "position": Vector3(-82.0, 0.0, -18.0), "height": 2.8},
		{"asset": "models/props/trash_bin.glb", "position": Vector3(-22.0, 0.0, -28.0), "height": 0.9},
		{"asset": "models/props/fire_hydrant.glb", "position": Vector3(46.0, 0.0, -34.0), "height": 0.85},
		{"asset": "models/props/cafe_table.glb", "position": Vector3(78.0, 0.0, 34.0), "height": 0.85},
		{"asset": "models/props/cafe_chair.glb", "position": Vector3(84.0, 0.0, 34.0), "height": 0.9},
		{"asset": "models/props/cafe_chair.glb", "position": Vector3(72.0, 0.0, 34.0), "height": 0.9}
	]
	var created := 0
	for placement in placements:
		var prop := _add_costa_vista_prop(str(placement["asset"]), placement["position"], float(placement["height"]))
		if prop != null:
			prop.name = "DowntownStreetFurniture_" + str(placement["asset"]).get_file().trim_suffix(".glb") + "_" + str(created + 1)
			created += 1
	if created < 3:
		push_warning("[CostaVista] Only %d licensed street-furniture props loaded in downtown" % created)


## Place licensed agave clusters in the dry outer districts and mountain approaches.
## These are separate from the urban park palms and use the same measured-bounds fitter.
func _create_costa_vista_foliage() -> void:
	var desert_clusters: Array[Vector3] = [
		Vector3(-1320.0, 0.0, 1080.0), Vector3(-1240.0, 0.0, 1160.0),
		Vector3(-1400.0, 0.0, 1200.0), Vector3(-1120.0, 0.0, 1280.0),
		Vector3(-980.0, 0.0, 1160.0), Vector3(-1480.0, 0.0, 980.0)
	]
	var mountain_approach_clusters: Array[Vector3] = [
		Vector3(1120.0, 0.0, -1260.0), Vector3(1240.0, 0.0, -1180.0),
		Vector3(1360.0, 0.0, -1300.0), Vector3(980.0, 0.0, -1380.0),
		Vector3(1440.0, 0.0, -1120.0), Vector3(1080.0, 0.0, -1080.0)
	]
	for index in range(desert_clusters.size()):
		var desert_scale := 0.82 + float(index % 3) * 0.12
		_add_costa_vista_prop("models/nature/plant_agave.glb", desert_clusters[index], 1.25 * desert_scale)
	for index in range(mountain_approach_clusters.size()):
		var mountain_scale := 0.90 + float(index % 2) * 0.16
		_add_costa_vista_prop("models/nature/plant_agave.glb", mountain_approach_clusters[index], 1.35 * mountain_scale)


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
	_add_region("مقر البلدية", "منطقة آمنة", "safe", Vector3(0,0,-112), Vector3(120,10,100), Color(0.26,0.84,0.55))
	_add_region("المستشفى المركزي", "منطقة آمنة", "safe", Vector3(0,0,-1362), Vector3(120,12,100), Color(0.26,0.84,0.55))
	_add_region("مركز الشرطة الرئيسي", "منطقة آمنة", "safe", Vector3(-2800,0,2800), Vector3(140,12,120), Color(0.26,0.84,0.55))
	_add_region("مركز المدينة التجاري", "منطقة عامة", "public", Vector3(0,0,0), Vector3(300,14,300), Color(0.14,0.78,0.79))
	_add_region("ميناء وايز التجاري", "منطقة خطرة", "danger", PORT_COMPLEX_CENTER, Vector3(620,14,1100), Color(0.93,0.46,0.24))

func _register_region_catalog() -> void:
	# Functional zones now sit inside one continuous metropolitan city.
	var entries: Array = [
		["مركز المدينة المالي", "منطقة عامة", "public", Vector3(0,0,0), Vector3(300,14,300), Color(0.12,0.74,0.75), ""],
		["مقر البلدية", "منطقة آمنة", "safe", Vector3(0,0,-112), Vector3(120,10,100), Color(0.26,0.84,0.55), ""],
		["المستشفى المركزي", "منطقة آمنة", "safe", Vector3(0,0,-1362), Vector3(120,12,100), Color(0.26,0.84,0.55), ""],
		["مركز الشرطة الرئيسي", "منطقة آمنة", "safe", Vector3(-2800,0,2800), Vector3(140,12,120), Color(0.26,0.84,0.55), ""],
		["ميناء وايز التجاري", "منطقة خطرة", "danger", PORT_COMPLEX_CENTER, Vector3(620,14,1100), Color(0.93,0.46,0.24), ""],
		["مطار وايز الدولي", "منطقة عامة", "public", AIRPORT_ISLAND_CENTER, Vector3(700,14,1050), Color(0.32,0.77,0.88), ""],
		["جزيرة الملاهي", "منطقة ترفيهية", "public", AMUSEMENT_ISLAND_CENTER, Vector3(1000,14,550), Color(0.32,0.77,0.88), ""],
		["منطقة السيطرة على الميناء", "منطقة عصابات — قتال وسيطرة", "gang", Vector3(-4200,0,0), Vector3(240,9,240), Color(0.92,0.29,0.25), "harbor_yard"],
		["منطقة السيطرة الجبلية", "منطقة عصابات — قتال وسيطرة", "gang", Vector3(0,0,-3200), Vector3(240,9,240), Color(0.88,0.28,0.22), "desert_relay"],
		["منطقة السيطرة الحضرية", "منطقة عصابات — قتال وسيطرة", "gang", Vector3(0,0,0), Vector3(240,9,240), Color(0.90,0.25,0.23), "north_market"]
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
		area.add_to_group("gang_territory") # Backward-compatible query group.
		area.add_to_group("capture_territory")
		area.set_meta("entry_scope", WiseTerritoryRules.ENTRY_SCOPE)
		area.set_meta("combat_allowed", WiseTerritoryRules.COMBAT_ALLOWED)
		area.set_meta("capture_eligible_faction", WiseTerritoryRules.CAPTURE_ELIGIBLE_FACTION)
		area.set_meta("capture_mode", WiseTerritoryRules.CAPTURE_MODE)
		area.set_meta("owner_payout", WiseTerritoryRules.owner_payout())
		area.set_meta("ownership_model", "gang_id")
		_create_capture_territory_boundary(area, extent)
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


func _create_capture_territory_boundary(area: Area3D, extent: Vector3) -> void:
	## Visible square perimeter; the authoritative capture volume remains queryable.
	var boundary := Node3D.new()
	boundary.name = "CaptureTerritorySquareBoundary"
	boundary.add_to_group("capture_territory_boundary")
	boundary.set_meta("boundary_shape", "square")
	boundary.set_meta("world_width", extent.x)
	boundary.set_meta("world_depth", extent.z)
	area.add_child(boundary)
	var line_material := _colored_material(Color(0.92, 0.16, 0.12, 1.0), 0.05, 0.38)
	line_material.emission_enabled = true
	line_material.emission = Color(0.75, 0.035, 0.02, 1.0)
	var thickness := 0.72
	var height := 0.22
	var half_x := extent.x * 0.5
	var half_z := extent.z * 0.5
	var edges := [
		{"name": "North", "size": Vector3(extent.x + thickness, height, thickness), "position": Vector3(0, 0.20, -half_z)},
		{"name": "South", "size": Vector3(extent.x + thickness, height, thickness), "position": Vector3(0, 0.20, half_z)},
		{"name": "East", "size": Vector3(thickness, height, extent.z + thickness), "position": Vector3(half_x, 0.20, 0)},
		{"name": "West", "size": Vector3(thickness, height, extent.z + thickness), "position": Vector3(-half_x, 0.20, 0)}
	]
	for edge in edges:
		var marker := MeshInstance3D.new()
		marker.name = "Boundary%s" % edge["name"]
		var mesh := BoxMesh.new()
		mesh.size = edge["size"]
		marker.mesh = mesh
		marker.position = edge["position"]
		marker.material_override = line_material
		marker.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		boundary.add_child(marker)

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
			if material_key == "military_olive":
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


func _create_instanced_props() -> void:
	_add_multimesh("StreetLights", _make_box_mesh(Vector3(0.14, 1.0, 0.14)), _lamp_posts, METAL, 0.0, 620.0)
	_add_multimesh("StreetLightHeads", _make_box_mesh(Vector3(1.0, 1.0, 1.0)), _lamp_heads, PAINT, 0.0, 360.0)
	_add_multimesh("TreeTrunks", _make_cylinder_mesh(Color("#70503a")), _tree_trunks, "tree_trunk", 0.0, 540.0)
	_add_multimesh("TreeCrowns", _make_sphere_mesh(Color("#294937")), _tree_crowns, "tree_crown", 0.0, 540.0)


func _make_box_mesh(size: Vector3) -> Mesh:
	var mesh := BoxMesh.new()
	mesh.size = size
	return mesh


func _make_cylinder_mesh(color: Color) -> Mesh:
	var mesh := CylinderMesh.new()
	mesh.top_radius = 0.12
	mesh.bottom_radius = 0.18
	mesh.height = 1.0
	mesh.radial_segments = 6
	var mat := _colored_material(color, 0.0, 0.94)
	mesh.material = mat
	return mesh


func _make_sphere_mesh(color: Color) -> Mesh:
	var mesh := SphereMesh.new()
	mesh.radius = 1.0
	mesh.height = 2.0
	mesh.radial_segments = 8
	mesh.rings = 5
	var mat := _colored_material(color, 0.0, 0.92)
	mesh.material = mat
	return mesh


func _add_multimesh(node_name: String, mesh: Mesh, transforms: Array[Transform3D], material_key: String, begin_distance: float, end_distance: float) -> void:
	if mesh == null or transforms.is_empty():
		return
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = transforms.size()
	for i in range(transforms.size()):
		mm.set_instance_transform(i, transforms[i])
	var instance := MultiMeshInstance3D.new()
	instance.name = node_name
	instance.multimesh = mm
	instance.visibility_range_begin = begin_distance
	instance.visibility_range_end = end_distance
	instance.visibility_range_end_margin = 15.0
	instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	if material_key in ["tree_trunk", "tree_crown"]:
		# Materials are embedded in their primitive meshes to avoid per-instance overrides.
		pass
	else:
		instance.material_override = _get_material(material_key)
	add_child(instance)
