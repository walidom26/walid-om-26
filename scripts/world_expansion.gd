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
const VEHICLE_VISUAL_FACTORY = preload("res://scripts/vehicle_visual_factory.gd")
const INTERACTION_ZONE_CATALOG = preload("res://scripts/systems/interaction_zone_catalog.gd")
const DIAMOND_FACILITY_WORLD = preload("res://scripts/systems/diamond_facility_world.gd")
const CITY_NEIGHBORHOOD_SPACING := 1250.0
const CITY_NEIGHBORHOOD_COUNT := 5
const WORLD_SIZE := Vector2(9000.0, 8500.0)
const ROAD_SURFACE_GRID_SIZE := 256.0
const MAINLAND_SIZE := Vector2(6800.0, 7000.0)
const AIRPORT_ISLAND_CENTER := Vector3(4100.0, 0.0, 0.0)
const AIRPORT_ISLAND_SIZE := Vector2(800.0, 1400.0)
const PORT_COMPLEX_CENTER := Vector3(-4200.0, 0.0, 0.0)
const PORT_COMPLEX_SIZE := Vector2(600.0, 1500.0)
const AMUSEMENT_ISLAND_CENTER := Vector3(1750.0, 0.0, 3850.0)
const AMUSEMENT_ISLAND_SIZE := Vector2(1100.0, 650.0)
const GUARD_ISLAND_CENTER := Vector3(2750.0, 0.0, -4000.0)
const GUARD_ISLAND_SIZE := Vector2(900.0, 450.0)

# Real-world fit envelopes for the checksum-pinned Mint CC0 architecture pack.
const MINT_BUILDING_BASE_BOUNDS := {
	"large-city-hospital": Vector3(110.0, 48.0, 88.0),
	"hospital-building": Vector3(82.0, 36.0, 68.0),
	"police-station-building": Vector3(68.0, 34.0, 58.0),
	"airport-terminal-building": Vector3(180.0, 42.0, 92.0),
	"apartment-tower-block": Vector3(46.0, 118.0, 42.0),
	"art-deco-skyscraper": Vector3(48.0, 132.0, 44.0),
	"brick-apartment-building": Vector3(34.0, 28.0, 30.0),
	"city-block-corner-building": Vector3(42.0, 30.0, 36.0),
	"hotel-building": Vector3(74.0, 82.0, 62.0),
	"modern-office-skyscraper": Vector3(58.0, 140.0, 52.0),
	"neoclassical-bank-building": Vector3(58.0, 38.0, 50.0),
	"restaurant-building": Vector3(32.0, 24.0, 30.0),
	"shopping-mall-building": Vector3(138.0, 42.0, 102.0)
}

var _materials: Dictionary = {}
var _visual_tools: Dictionary = {}
var _road_tool := SurfaceTool.new()
var _shoulder_tool := SurfaceTool.new()
var _marking_tool := SurfaceTool.new()
var _road_faces := PackedVector3Array()
var _road_records: Array[Dictionary] = []
var _road_spatial_index: Dictionary = {}
var _surface_wetness := 0.0
var _target_surface_wetness := 0.0
var _dry_asphalt_roughness := 0.95
var _dry_asphalt_specular := 0.35
var _region_records: Array[Dictionary] = []
var _rng := RandomNumberGenerator.new()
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
var _sidewalk_segment_count := 0
var _sidewalk_faces := PackedVector3Array()
var _crosswalk_tactile_stud_transforms: Array[Transform3D] = []
var _crosswalk_bollard_transforms: Array[Transform3D] = []
var _crosswalk_bollard_reflector_transforms: Array[Transform3D] = []
var _coastal_terrain_patch_count := 0
var _coastal_terrain_triangle_count := 0
var _coastal_terrain_collision_count := 0
var _mountain_guardrail_segments := 0
var _mountain_guardrail_posts := 0
var _gang_hq_entry_pending := false
var _gang_hq_room_spawns: Dictionary = {}
var _gang_hq_exit_spawns: Dictionary = {}
var _gang_target_tween: Tween
var _gang_training_last_shot_ms := 0
var _gang_training_hits := 0
var _gang_training_misses := 0
var _gang_training_score := 0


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
	_create_premium_pedestrian_crossings()
	_create_mountain_road_safety()
	_flush_geometry(true)
	_create_road_collision()
	_create_sidewalk_collision()
	_water_surface("OpenOcean", Vector3(0, -0.52, 0), WORLD_SIZE)
	_ground_patch("ContinuousMetroMainland", Vector3(0, -0.18, 0), MAINLAND_SIZE, GRASS)
	_ground_patch("WesternPortReclaimedCoast", Vector3(PORT_COMPLEX_CENTER.x, -0.17, PORT_COMPLEX_CENTER.z), PORT_COMPLEX_SIZE, GRASS)
	_ground_patch("EasternAirportIsland", Vector3(AIRPORT_ISLAND_CENTER.x, -0.18, AIRPORT_ISLAND_CENTER.z), AIRPORT_ISLAND_SIZE, GRASS)
	_ground_patch("AmusementIsland", Vector3(AMUSEMENT_ISLAND_CENTER.x, -0.18, AMUSEMENT_ISLAND_CENTER.z), AMUSEMENT_ISLAND_SIZE, GRASS)
	_create_coastal_terrain()
	_create_amusement_island()
	_create_airport_access_and_runway()
	_create_opposite_coast_port()
	_create_republican_guard_island()
	_register_region_catalog()
	_create_onestate_capture_points()
	_create_gang_influence_points()
	_create_gang_activity_sites()
	_load_city_reserved_positions()
	_create_complete_city()
	_create_civic_faction_landmarks()
	_create_civic_training_facilities()
	_create_mountain_military_complex()
	_create_traffic_infrastructure()
	_create_commercial_venues()
	DIAMOND_FACILITY_WORLD.build(self)
	_create_costa_vista_foliage()
	_create_polyhaven_world_detail()
	_create_costa_vista_street_furniture()
	_create_district_public_realm()
	_create_public_transit_stops()
	_create_instanced_props()
	_flush_geometry(false)
	print("[WISE METRO] world=single_continuous_city mainland=%s airport_island=%s bridge_m=990 port=west neighborhoods=%d buildings=%d roads=%d" % [
		str(MAINLAND_SIZE), str(AIRPORT_ISLAND_SIZE),
		CITY_NEIGHBORHOOD_COUNT * CITY_NEIGHBORHOOD_COUNT, _building_count, _road_records.size()])



## WISE CITY mountain military complex: guarded approach, elevated observation posts and a marked training yard.
func _create_mountain_road_safety() -> void:
	var route_points: Array[Vector3] = [
		Vector3(-3250,0,-1750), Vector3(-3200,0.8,-1950), Vector3(-3060,1.5,-2140),
		Vector3(-3000,2.2,-2360), Vector3(-2910,2.8,-2550), Vector3(-2800,3.0,-2800)
	]
	for i in range(route_points.size() - 1):
		var a := route_points[i]
		var b := route_points[i + 1]
		var delta := Vector3(b.x - a.x, 0.0, b.z - a.z)
		var segment_length := delta.length()
		if segment_length < 1.0:
			continue
		var direction := delta.normalized()
		var side := Vector3(-direction.z, 0.0, direction.x)
		var yaw := atan2(-direction.z, direction.x)
		var midpoint := (a + b) * 0.5
		for side_sign in [-1.0, 1.0]:
			var rail_center: Vector3 = midpoint + side * (10.1 * side_sign) + Vector3(0.0, 1.05, 0.0)
			_add_oriented_box(METAL, rail_center, Vector3(segment_length + 0.5, 0.18, 0.22), yaw)
			_mountain_guardrail_segments += 1
			var post_count := maxi(2, ceili(segment_length / 12.0))
			for post_index in range(post_count + 1):
				var t := float(post_index) / float(post_count)
				var post_pos: Vector3 = a.lerp(b, t) + side * (10.1 * side_sign) + Vector3(0.0, 0.48, 0.0)
				_add_oriented_box(METAL, post_pos, Vector3(0.18, 0.96, 0.18), yaw)
				_mountain_guardrail_posts += 1
	# Reflective route studs are batched into the road-marking surface.
	for point_index in range(route_points.size() - 1):
		var a := route_points[point_index]
		var b := route_points[point_index + 1]
		var length := Vector2(b.x - a.x, b.z - a.z).length()
		var studs := maxi(1, ceili(length / 18.0))
		for stud_index in range(studs):
			var t := (float(stud_index) + 0.5) / float(studs)
			var p := a.lerp(b, t) + Vector3(0.0, 0.16, 0.0)
			_add_box(PAINT, p, Vector3(0.34, 0.045, 0.34))


func _create_mountain_military_complex() -> void:
	var tower_positions: Array[Vector3] = [
		Vector3(-3190.0, 0.0, -2260.0),
		Vector3(-2630.0, 0.0, -2500.0),
		Vector3(-3140.0, 0.0, -2960.0),
		Vector3(-2520.0, 0.0, -3060.0)
	]
	for i in range(tower_positions.size()):
		_create_mountain_watchtower(i + 1, tower_positions[i])
	# Three clearly separated target bays inside the army training compound.
	var target_positions: Array[Vector3] = [
		Vector3(-2940.0, 0.0, -2920.0),
		Vector3(-2820.0, 0.0, -2920.0),
		Vector3(-2700.0, 0.0, -2920.0)
	]
	for i in range(target_positions.size()):
		_create_military_training_target(i + 1, target_positions[i])
	var range_area := Area3D.new()
	range_area.name = "MountainMilitaryTrainingRange"
	range_area.position = Vector3(-2820.0, 0.0, -2920.0)
	range_area.monitoring = false
	range_area.monitorable = true
	range_area.add_to_group("wise_city_military_training_range")
	range_area.set_meta("range_id", "mountain_training_range_01")
	range_area.set_meta("faction_access", "Army")
	range_area.set_meta("training_bays", 3)
	range_area.set_meta("combat_mode", "authorized_training_only")
	var range_shape := CollisionShape3D.new()
	var range_box := BoxShape3D.new()
	range_box.size = Vector3(360.0, 16.0, 190.0)
	range_shape.shape = range_box
	range_area.add_child(range_shape)
	add_child(range_area)


func _create_mountain_watchtower(tower_index: int, center: Vector3) -> void:
	var tower := Node3D.new()
	tower.name = "MountainWatchtower_%02d" % tower_index
	tower.position = center
	tower.add_to_group("wise_city_mountain_watchtowers")
	tower.set_meta("tower_index", tower_index)
	tower.set_meta("faction_access", "Army")
	add_child(tower)
	var shaft := MeshInstance3D.new()
	shaft.name = "ReinforcedConcreteShaft"
	var shaft_mesh := CylinderMesh.new()
	shaft_mesh.top_radius = 0.42
	shaft_mesh.bottom_radius = 0.62
	shaft_mesh.height = 8.0
	shaft_mesh.radial_segments = 10
	shaft.mesh = shaft_mesh
	shaft.position.y = 4.0
	shaft.material_override = _get_material(CONCRETE)
	tower.add_child(shaft)
	var platform := MeshInstance3D.new()
	platform.name = "ArmoredObservationDeck"
	var platform_mesh := CylinderMesh.new()
	platform_mesh.top_radius = 2.4
	platform_mesh.bottom_radius = 2.4
	platform_mesh.height = 0.38
	platform_mesh.radial_segments = 12
	platform.mesh = platform_mesh
	platform.position.y = 8.15
	platform.material_override = _get_material(METAL)
	tower.add_child(platform)
	var roof := MeshInstance3D.new()
	roof.name = "ObservationCanopy"
	var roof_mesh := CylinderMesh.new()
	roof_mesh.top_radius = 1.5
	roof_mesh.bottom_radius = 2.0
	roof_mesh.height = 0.5
	roof_mesh.radial_segments = 10
	roof.mesh = roof_mesh
	roof.position.y = 9.4
	roof.material_override = _colored_material(Color("#4d5941"), 0.9, 0.1)
	tower.add_child(roof)
	for post_angle in range(8):
		var angle: float = TAU * float(post_angle) / 8.0
		var post := MeshInstance3D.new()
		post.name = "DeckSafetyPost_%02d" % post_angle
		var post_mesh := CylinderMesh.new()
		post_mesh.top_radius = 0.07
		post_mesh.bottom_radius = 0.07
		post_mesh.height = 1.1
		post.mesh = post_mesh
		post.position = Vector3(cos(angle) * 2.05, 8.8, sin(angle) * 2.05)
		post.material_override = _get_material(METAL)
		tower.add_child(post)
	var beacon := OmniLight3D.new()
	beacon.name = "NightIdentificationBeacon"
	beacon.position.y = 10.1
	beacon.light_color = Color("#d4af37")
	beacon.light_energy = 0.7
	beacon.omni_range = 18.0
	beacon.shadow_enabled = false
	beacon.visible = _night_lighting_enabled
	beacon.add_to_group("world_street_lamp_light")
	tower.add_child(beacon)
	var blocker := StaticBody3D.new()
	blocker.name = "WatchtowerCollision"
	blocker.collision_layer = 1
	blocker.collision_mask = 1
	var blocker_shape := CollisionShape3D.new()
	var blocker_box := BoxShape3D.new()
	blocker_box.size = Vector3(1.3, 8.0, 1.3)
	blocker_shape.shape = blocker_box
	blocker_shape.position.y = 4.0
	blocker.add_child(blocker_shape)
	tower.add_child(blocker)


func _create_military_training_target(target_index: int, center: Vector3) -> void:
	var target := Node3D.new()
	target.name = "MilitaryTrainingTarget_%02d" % target_index
	target.position = center
	target.add_to_group("wise_city_military_training_targets")
	target.set_meta("target_index", target_index)
	target.set_meta("training_range_id", "mountain_training_range_01")
	add_child(target)
	for x_offset in [-0.9, 0.9]:
		var support := MeshInstance3D.new()
		support.name = "TargetSupport"
		var support_mesh := BoxMesh.new()
		support_mesh.size = Vector3(0.14, 2.8, 0.14)
		support.mesh = support_mesh
		support.position = Vector3(x_offset, 1.4, 0.0)
		support.material_override = _get_material(METAL)
		target.add_child(support)
	var board := MeshInstance3D.new()
	board.name = "ArmoredTargetBoard"
	var board_mesh := BoxMesh.new()
	board_mesh.size = Vector3(2.0, 1.35, 0.16)
	board.mesh = board_mesh
	board.position.y = 2.0
	board.material_override = _colored_material(Color("#4d5941"), 0.9, 0.1)
	target.add_child(board)
	var collision := StaticBody3D.new()
	collision.name = "TrainingTargetCollision"
	collision.collision_layer = 1
	collision.collision_mask = 1
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(2.0, 2.8, 0.22)
	shape.shape = box
	shape.position.y = 1.4
	collision.add_child(shape)
	target.add_child(collision)



## City traffic infrastructure: compact MultiMesh batching keeps the visual system affordable on mobile.
func _create_traffic_infrastructure() -> void:
	var pole_transforms: Array[Transform3D] = []
	var housing_transforms: Array[Transform3D] = []
	var red_transforms: Array[Transform3D] = []
	var amber_transforms: Array[Transform3D] = []
	var green_transforms: Array[Transform3D] = []
	var junction_coordinates: Array[float] = [-1500.0, 0.0, 1500.0]
	var junction_index := 0
	for junction_x in junction_coordinates:
		for junction_z in junction_coordinates:
			junction_index += 1
			var junction := Node3D.new()
			junction.name = "TrafficSignalJunction_%02d" % junction_index
			junction.position = Vector3(junction_x, 0.0, junction_z)
			junction.add_to_group("wise_city_traffic_signal_junctions")
			junction.set_meta("junction_id", "traffic_junction_%02d" % junction_index)
			junction.set_meta("signal_heads", 4)
			junction.set_meta("control_mode", "server_authoritative_cycle")
			junction.set_meta("phase_order", ["north_south_green", "north_south_amber", "all_red", "east_west_green", "east_west_amber", "all_red"])
			junction.set_meta("phase_durations_seconds", [22, 3, 1, 22, 3, 1])
			junction.set_meta("pedestrian_crossing_group", "wise_city_crosswalks")
			add_child(junction)
			for corner_x in [-1.0, 1.0]:
				for corner_z in [-1.0, 1.0]:
					var pole_position := Vector3(junction_x + corner_x * 20.0, 3.2, junction_z + corner_z * 20.0)
					var facing := atan2(-corner_z, -corner_x)
					var basis := Basis(Vector3.UP, facing)
					pole_transforms.append(Transform3D(basis.scaled(Vector3(0.18, 6.4, 0.18)), pole_position))
					var head_position := Vector3(junction_x + corner_x * 17.7, 4.75, junction_z + corner_z * 17.7)
					housing_transforms.append(Transform3D(basis.scaled(Vector3(0.72, 1.9, 0.42)), head_position))
					# Three non-animated lens meshes are intentionally dark; the server-owned
					# phase metadata is the contract for the live traffic controller.
					for lens_index in range(3):
						var lens_position := head_position + Vector3(0.0, 0.52 - float(lens_index) * 0.52, 0.28)
						var lens_transform := Transform3D(basis.scaled(Vector3(0.25, 0.25, 0.08)), lens_position)
						if lens_index == 0:
							red_transforms.append(lens_transform)
						elif lens_index == 1:
							amber_transforms.append(lens_transform)
						else:
							green_transforms.append(lens_transform)
					var head_marker := Node3D.new()
					head_marker.name = "SignalHead_%02d_%s_%s" % [junction_index, str(corner_x), str(corner_z)]
					head_marker.position = head_position
					head_marker.add_to_group("wise_city_traffic_signal_heads")
					head_marker.set_meta("junction_id", "traffic_junction_%02d" % junction_index)
					head_marker.set_meta("phase_controlled", true)
					junction.add_child(head_marker)
	_add_multimesh("TrafficSignalPoles", _make_box_mesh(Vector3.ONE), pole_transforms, METAL, 0.0, 520.0)
	_add_multimesh("TrafficSignalHousings", _make_box_mesh(Vector3.ONE), housing_transforms, "traffic_housing", 0.0, 420.0)
	_add_multimesh("TrafficSignalRedLenses", _make_box_mesh(Vector3.ONE), red_transforms, "traffic_lens_red", 0.0, 360.0)
	_add_multimesh("TrafficSignalAmberLenses", _make_box_mesh(Vector3.ONE), amber_transforms, "traffic_lens_amber", 0.0, 360.0)
	_add_multimesh("TrafficSignalGreenLenses", _make_box_mesh(Vector3.ONE), green_transforms, "traffic_lens_green", 0.0, 360.0)
	_create_traffic_stop_lines()
	_create_traffic_direction_signs()




## High-visibility stop bars and reflective lane studs at all signalized junction approaches.
func _create_traffic_stop_lines() -> void:
	var stud_transforms: Array[Transform3D] = []
	var stop_line_tool := SurfaceTool.new()
	stop_line_tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	var stop_line_count := 0
	var junction_coordinates: Array[float] = [-1500.0, 0.0, 1500.0]
	for junction_x in junction_coordinates:
		for junction_z in junction_coordinates:
			var junction := Node3D.new()
			junction.name = "TrafficStopMarkings_%d_%d" % [roundi(junction_x), roundi(junction_z)]
			junction.position = Vector3(junction_x, 0.0, junction_z)
			junction.add_to_group("wise_city_traffic_stop_line_junctions")
			junction.set_meta("approach_count", 4)
			junction.set_meta("marking_style", "high_visibility_solid_stop_bar")
			junction.set_meta("reflective_stud_spacing_m", 2.5)
			add_child(junction)
			var approaches: Array[Dictionary] = [
				{"center":Vector3(0.0, 0.205, -27.0), "along_x":true},
				{"center":Vector3(0.0, 0.205, 27.0), "along_x":true},
				{"center":Vector3(-27.0, 0.205, 0.0), "along_x":false},
				{"center":Vector3(27.0, 0.205, 0.0), "along_x":false}
			]
			for approach in approaches:
				var center: Vector3 = approach["center"]
				var a := junction.position + center
				var b := a + (Vector3(19.0, 0.0, 0.0) if bool(approach["along_x"]) else Vector3(0.0, 0.0, 19.0))
				_add_road_quad(stop_line_tool, a, b, 0.19, Vector3.UP, null)
				for stud_index in range(8):
					var along := -8.75 + float(stud_index) * 2.5
					var stud_position: Vector3 = junction.position + center
					if bool(approach["along_x"]):
						stud_position.x += along
					else:
						stud_position.z += along
					stud_position.y = 0.225
					stud_transforms.append(Transform3D(
						Basis.IDENTITY.scaled(Vector3(0.16, 0.035, 0.16)), stud_position))
				stop_line_count += 1
	var stop_line_mesh := stop_line_tool.commit()
	if stop_line_mesh != null:
		var stop_line_visual := MeshInstance3D.new()
		stop_line_visual.name = "TrafficStopBars"
		stop_line_visual.mesh = stop_line_mesh
		stop_line_visual.material_override = _get_material(PAINT)
		stop_line_visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		stop_line_visual.add_to_group("wise_city_traffic_stop_bar_visuals")
		add_child(stop_line_visual)
	_add_multimesh("TrafficStopLineReflectiveStuds", _make_box_mesh(Vector3.ONE),
		stud_transforms, "traffic_stop_reflector", 0.0, 160.0)
	print("[WISE TRAFFIC] stop_lines=", stop_line_count, " reflective_studs=", stud_transforms.size())

func _create_traffic_direction_signs() -> void:
	var sign_positions: Array[Vector3] = [
		Vector3(-1420.0, 4.2, -1515.0), Vector3(-80.0, 4.2, -1515.0),
		Vector3(1420.0, 4.2, -1515.0), Vector3(-1420.0, 4.2, 1515.0),
		Vector3(-80.0, 4.2, 1515.0), Vector3(1420.0, 4.2, 1515.0),
		Vector3(-1515.0, 4.2, -1420.0), Vector3(-1515.0, 4.2, 80.0),
		Vector3(-1515.0, 4.2, 1420.0), Vector3(1515.0, 4.2, -1420.0),
		Vector3(1515.0, 4.2, 80.0), Vector3(1515.0, 4.2, 1420.0),
		Vector3(-3000.0, 4.2, -2700.0), Vector3(3000.0, 4.2, -2700.0),
		Vector3(-3000.0, 4.2, 2700.0), Vector3(3000.0, 4.2, 2700.0),
		Vector3(3900.0, 4.2, 0.0), Vector3(-4200.0, 4.2, 0.0)
	]
	var destinations := ["وسط المدينة", "الميناء", "المطار", "المستشفى", "السوق", "الواجهة البحرية"]
	for index in range(sign_positions.size()):
		var sign := Node3D.new()
		sign.name = "TrafficDirectionSign_%02d" % (index + 1)
		sign.position = sign_positions[index]
		if absf(sign_positions[index].x) > absf(sign_positions[index].z):
			sign.rotation.y = PI * 0.5 if sign_positions[index].x < 0.0 else -PI * 0.5
		else:
			sign.rotation.y = 0.0 if sign_positions[index].z < 0.0 else PI
		sign.add_to_group("wise_city_traffic_direction_signs")
		sign.set_meta("sign_id", "direction_sign_%02d" % (index + 1))
		sign.set_meta("destination", destinations[index % destinations.size()])
		sign.set_meta("sign_type", "directional")
		add_child(sign)
		var board := MeshInstance3D.new()
		board.name = "ReflectiveDirectionalBoard"
		var board_mesh := BoxMesh.new()
		board_mesh.size = Vector3(3.2, 1.35, 0.12)
		board.mesh = board_mesh
		board.material_override = _get_material("traffic_sign_blue")
		sign.add_child(board)
		var label := Label3D.new()
		label.name = "ArabicDestinationLabel"
		label.text = destinations[index % destinations.size()] + "  →"
		label.font_size = 48
		label.pixel_size = 0.012
		label.position = Vector3(0.0, 0.0, 0.075)
		label.modulate = Color("#ffffff")
		label.outline_size = 8
		label.billboard = BaseMaterial3D.BILLBOARD_DISABLED
		sign.add_child(label)
		var pole := MeshInstance3D.new()
		pole.name = "SignSupportPole"
		var pole_mesh := CylinderMesh.new()
		pole_mesh.top_radius = 0.07
		pole_mesh.bottom_radius = 0.09
		pole_mesh.height = 3.6
		pole.mesh = pole_mesh
		pole.position.y = -2.0
		pole.material_override = _get_material(METAL)
		sign.add_child(pole)
		sign.set_meta("has_arabic_destination_label", true)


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


## Marked pedestrian crossings at the nine central arterial junctions.
## Geometry is batched into shared surfaces and MultiMeshes for Android.
func _create_premium_pedestrian_crossings() -> void:
	var junction_coordinates: Array[float] = [-1500.0, 0.0, 1500.0]
	var crossing_count := 0
	var stripe_count := 0
	for junction_x in junction_coordinates:
		for junction_z in junction_coordinates:
			var crossing := Node3D.new()
			crossing.name = "PremiumPedestrianCrossing_%d_%d" % [roundi(junction_x), roundi(junction_z)]
			crossing.position = Vector3(junction_x, 0.0, junction_z)
			crossing.add_to_group("wise_city_crosswalks")
			crossing.set_meta("crossing_style", "high_visibility_zebra")
			crossing.set_meta("stripe_count", 28)
			crossing.set_meta("stripe_span_m", 19.0)
			crossing.set_meta("tactile_stud_count", 96)
			crossing.set_meta("safety_bollard_count", 4)
			add_child(crossing)
			# East/west arms: zebra bars span the north/south carriageway width.
			for approach_x in [-14.5, 14.5]:
				for stripe_index in range(7):
					var stripe_z := -7.2 + float(stripe_index) * 2.4
					_add_box(PAINT, Vector3(junction_x + approach_x, 0.19, junction_z + stripe_z),
						Vector3(0.62, 0.035, 19.0))
					stripe_count += 1
			# North/south arms: zebra bars span the east/west carriageway width.
			for approach_z in [-14.5, 14.5]:
				for stripe_index in range(7):
					var stripe_x := -7.2 + float(stripe_index) * 2.4
					_add_box(PAINT, Vector3(junction_x + stripe_x, 0.19, junction_z + approach_z),
						Vector3(19.0, 0.035, 0.62))
					stripe_count += 1
			# Contrasting curb-transition pads with tactile warning studs.
			for pad_offset in [Vector3(-14.5, 0.13, -10.5), Vector3(14.5, 0.13, -10.5),
				Vector3(-14.5, 0.13, 10.5), Vector3(14.5, 0.13, 10.5)]:
				var pad_center: Vector3 = Vector3(junction_x, 0.0, junction_z) + pad_offset
				_add_box(STONE, pad_center, Vector3(2.0, 0.08, 1.8))
				for stud_row in range(4):
					for stud_col in range(6):
						var stud_position: Vector3 = pad_center + Vector3(-0.70 + float(stud_col) * 0.28,
							0.20, -0.51 + float(stud_row) * 0.34)
						_crosswalk_tactile_stud_transforms.append(Transform3D(
							Basis.IDENTITY.scaled(Vector3(0.12, 0.05, 0.12)), stud_position))
				# One short steel bollard protects each curb corner; its amber band is a separate batch.
				var corner_direction := Vector3(signf(pad_offset.x), 0.0, signf(pad_offset.z))
				var bollard_position: Vector3 = pad_center + corner_direction * 1.35 + Vector3(0.0, 0.39, 0.0)
				_crosswalk_bollard_transforms.append(Transform3D(
					Basis.IDENTITY.scaled(Vector3(0.22, 0.78, 0.22)), bollard_position))
				_crosswalk_bollard_reflector_transforms.append(Transform3D(
					Basis.IDENTITY.scaled(Vector3(0.25, 0.10, 0.25)),
					bollard_position + Vector3(0.0, 0.22, 0.0)))
			crossing_count += 1
	var bollard_collision := StaticBody3D.new()
	bollard_collision.name = "CrosswalkSafetyBollardCollision"
	bollard_collision.collision_layer = 1
	bollard_collision.collision_mask = 1
	bollard_collision.add_to_group("wise_city_crosswalk_safety_collision")
	for bollard_transform in _crosswalk_bollard_transforms:
		var collision_shape := CollisionShape3D.new()
		var bollard_shape := BoxShape3D.new()
		bollard_shape.size = Vector3(0.22, 0.78, 0.22)
		collision_shape.shape = bollard_shape
		collision_shape.position = bollard_transform.origin
		bollard_collision.add_child(collision_shape)
	add_child(bollard_collision)
	if crossing_count != 9 or stripe_count != 252:
		push_warning("[WISE ROAD DETAIL] pedestrian crossings=%d stripes=%d" % [crossing_count, stripe_count])
	else:
		print("[WISE ROAD DETAIL] premium_crossings=9 zebra_stripes=252 tactile_studs=",
			_crosswalk_tactile_stud_transforms.size(), " safety_bollards=", _crosswalk_bollard_transforms.size())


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
	_add_city_asset("external/cc0_mint/buildings/airport-terminal-building.glb",
		Vector3(4050.0, 0.0, -140.0), 0.0, 0.82)
	_add_city_asset("external/cc0_buildings/airport_control_tower.glb",
		Vector3(4050.0, 0.0, 180.0), 0.0, 0.78)
	_add_city_asset("external/cc0_buildings/concrete_parking_garage.glb",
		Vector3(4250.0, 0.0, -300.0), 0.0, 0.72)
	_add_city_asset("external/cc0_mint/buildings/hotel-building.glb",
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
	_add_city_asset("external/cc0_mint/buildings/restaurant-building.glb",
		AMUSEMENT_ISLAND_CENTER + Vector3(-260,0,190), 0.0, 0.58)
	_add_city_asset("external/cc0_mint/buildings/hotel-building.glb",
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
		Vector3(-1250,0,-112),
		Vector3(-2600,0,900), Vector3(-3400,0,2400), Vector3(1800,0,-1800)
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
		"external/cc0_mint/buildings/modern-office-skyscraper.glb",
		"external/cc0_mint/buildings/art-deco-skyscraper.glb",
		"external/cc0_mint/buildings/apartment-tower-block.glb",
		"external/cc0_mint/buildings/brick-apartment-building.glb",
		"external/cc0_mint/buildings/city-block-corner-building.glb",
		"external/cc0_mint/buildings/hotel-building.glb",
		"external/cc0_mint/buildings/restaurant-building.glb",
		"external/cc0_mint/buildings/shopping-mall-building.glb",
		"external/cc0_buildings/mid_rise_office_building.glb",
		"user_pack/new_city_bundle/buildings/apartment_block.glb",
		"user_pack/new_city_bundle/buildings/corner_shop_block.glb",
		"user_pack/new_city_bundle/buildings/workshop_building.glb",
		"external/cc0_buildings/downtown_storefront_row.glb",
		"external/cc0_buildings/corner_cafe_building.glb",
		"external/cc0_buildings/corner_grocery_store.glb",
		"external/cc0_buildings/public_library_building.glb",
		"external/cc0_buildings/movie_theater_building.glb",
		"external/cc0_buildings/modern_school_building.glb",
		"external/cc0_buildings/supermarket_building.glb",
		"external/cc0_buildings/concrete_parking_garage.glb",
		"external/cc0_buildings/industrial_factory_building.glb",
		"external/cc0_buildings/industrial_metal_warehouse.glb",
		"external/cc0_buildings/baseball_stadium.glb",
		"external/cc0_buildings/mint/modern_library_building.glb",
		"external/cc0_buildings/mint/modern_university_building.glb"
	]
	var used_asset_paths: Array[String] = []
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
			# Avoid repeating the same exterior within one neighborhood.
			for offset in range(tower_assets.size()):
				var candidate_index := posmod(pick + offset, tower_assets.size())
				var candidate_path := str(tower_assets[candidate_index])
				if not used_asset_paths.has(candidate_path):
					pick = candidate_index
					break
			var selected_asset_path := str(tower_assets[pick])
			used_asset_paths.append(selected_asset_path)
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
			var building := _add_city_asset(selected_asset_path, lot, yaw, scale_value)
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
		_add_city_asset("external/cc0_mint/buildings/neoclassical-bank-building.glb", center + Vector3(112,0,0), 0.0, 0.76)
	elif row == 1 and col == 2:
		var hospital := _add_city_asset("external/cc0_mint/buildings/large-city-hospital.glb", center + Vector3(0,0,-112), 0.0, 0.76)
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
	var barber_shop_count := 0
	var beauty_clinic_count := 0
	for venue in get_tree().get_nodes_in_group("wise_city_commercial_venues"):
		var venue_id := str(venue.get_meta("venue_id", ""))
		if venue_id.begins_with("weapon_shop_"): weapon_shop_count += 1
		if venue_id.begins_with("pharmacy_"): pharmacy_count += 1
		if venue_id.begins_with("clothing_shop_"): clothing_shop_count += 1
		if venue_id.begins_with("barber_shop_"): barber_shop_count += 1
		if venue_id.begins_with("beauty_clinic_"): beauty_clinic_count += 1
	return {
		"world_mode": "single_continuous_city",
		"onestate_capture_points": get_tree().get_nodes_in_group("onestate_capture_points").size(),
		"capture_zone_boundaries": get_tree().get_nodes_in_group("wise_city_capture_zone_boundaries").size(),
		"capture_cover_objects": get_tree().get_nodes_in_group("wise_city_capture_cover").size(),
		"capture_port_containers": get_tree().get_nodes_in_group("wise_city_capture_port_containers").size(),
		"gang_headquarters": get_tree().get_nodes_in_group("gang_headquarters").size(),
		"gang_hq_rooms_per_building": 6,
		"gang_hq_parking": get_tree().get_nodes_in_group("gang_headquarters_parking").size(),
		"civic_faction_landmarks": get_tree().get_nodes_in_group("wise_city_civic_landmarks").size(),
		"civic_training_facilities": get_tree().get_nodes_in_group("wise_city_civic_training_facilities").size(),
		"driving_training_checkpoints": get_tree().get_nodes_in_group("wise_city_driving_training_checkpoints").size(),
		"weapon_training_target_lanes": get_tree().get_nodes_in_group("wise_city_weapon_training_targets").size(),
		"civic_vehicle_parking": get_tree().get_nodes_in_group("wise_city_civic_vehicle_parking").size(),
		"civic_vehicle_access_zones": get_tree().get_nodes_in_group("wise_city_civic_vehicle_access_zones").size(),
		"weapon_shops": weapon_shop_count,
		"pharmacies": pharmacy_count,
		"clothing_shops": clothing_shop_count,
		"barber_shops": barber_shop_count,
		"beauty_clinics": beauty_clinic_count,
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
		"road_triangles": _road_faces.size() / 3,
		"sidewalk_segments": _sidewalk_segment_count,
		"sidewalk_collision_triangles": _sidewalk_faces.size() / 3,
		"coastal_terrain_patches": _coastal_terrain_patch_count,
		"coastal_terrain_triangles": _coastal_terrain_triangle_count,
		"coastal_terrain_collisions": _coastal_terrain_collision_count,
		"mountain_road_guardrail_segments": _mountain_guardrail_segments,
		"mountain_road_guardrail_posts": _mountain_guardrail_posts,
		"mountain_watchtowers": get_tree().get_nodes_in_group("wise_city_mountain_watchtowers").size(),
		"mountain_training_targets": get_tree().get_nodes_in_group("wise_city_military_training_targets").size(),
		"traffic_signal_junctions": get_tree().get_nodes_in_group("wise_city_traffic_signal_junctions").size(),
		"traffic_signal_heads": get_tree().get_nodes_in_group("wise_city_traffic_signal_heads").size(),
		"traffic_stop_line_junctions": get_tree().get_nodes_in_group("wise_city_traffic_stop_line_junctions").size(),
		"traffic_direction_signs": get_tree().get_nodes_in_group("wise_city_traffic_direction_signs").size(),
		"public_realm_districts": get_tree().get_nodes_in_group("wise_city_public_realm_districts").size(),
		"district_furniture": get_tree().get_nodes_in_group("wise_city_district_furniture").size(),
		"transit_stops": get_tree().get_nodes_in_group("wise_city_transit_stops").size(),
		"transit_routes": _get_transit_route_count(),
		"crosswalk_tactile_studs": _crosswalk_tactile_stud_transforms.size(),
		"crosswalk_safety_bollards": _crosswalk_bollard_transforms.size(),
		"crosswalk_bollard_reflectors": _crosswalk_bollard_reflector_transforms.size(),
		"crosswalk_safety_collision_shapes": _crosswalk_bollard_transforms.size()
	}


## Sculpted coastal berms and sandy shoulders, kept outside the arterial corridors.
## The same generated mesh supplies both the visible terrain and its physical collision.
func _create_coastal_terrain() -> void:
	var patches: Array[Dictionary] = [
		{"name":"NorthwestCoastalDunes", "center":Vector3(-1600.0, 0.0, -3415.0), "span":Vector2(2700.0, 110.0), "phase":0.4},
		{"name":"NortheastCoastalDunes", "center":Vector3(1450.0, 0.0, -3415.0), "span":Vector2(2300.0, 110.0), "phase":1.7},
		{"name":"SouthernCoastalDunes", "center":Vector3(0.0, 0.0, 3415.0), "span":Vector2(6200.0, 110.0), "phase":2.8},
		{"name":"WesternRockyShore", "center":Vector3(-3370.0, 0.0, 1700.0), "span":Vector2(110.0, 2500.0), "phase":3.6},
		{"name":"EasternRockyShore", "center":Vector3(3370.0, 0.0, 1700.0), "span":Vector2(110.0, 2500.0), "phase":4.5},
		{"name":"NorthCentralCoastalDunes", "center":Vector3(25.0, 0.0, -3415.0), "span":Vector2(500.0, 110.0), "phase":5.2}
	]
	for patch in patches:
		var patch_name := str(patch["name"])
		var center: Vector3 = patch["center"]
		var span: Vector2 = patch["span"]
		var phase := float(patch["phase"])
		var divisions_x := 32 if span.x > span.y else 6
		var divisions_z := 32 if span.y > span.x else 6
		var mesh_builder := SurfaceTool.new()
		mesh_builder.begin(Mesh.PRIMITIVE_TRIANGLES)
		for iz in range(divisions_z):
			for ix in range(divisions_x):
				var u0 := float(ix) / float(divisions_x)
				var u1 := float(ix + 1) / float(divisions_x)
				var v0 := float(iz) / float(divisions_z)
				var v1 := float(iz + 1) / float(divisions_z)
				var p00 := _coastal_terrain_vertex(center, span, u0, v0, phase)
				var p10 := _coastal_terrain_vertex(center, span, u1, v0, phase)
				var p01 := _coastal_terrain_vertex(center, span, u0, v1, phase)
				var p11 := _coastal_terrain_vertex(center, span, u1, v1, phase)
				mesh_builder.add_vertex(p00)
				mesh_builder.add_vertex(p01)
				mesh_builder.add_vertex(p11)
				mesh_builder.add_vertex(p00)
				mesh_builder.add_vertex(p11)
				mesh_builder.add_vertex(p10)
		mesh_builder.generate_normals()
		var dune_mesh := mesh_builder.commit()
		var dune_visual := MeshInstance3D.new()
		dune_visual.name = patch_name
		dune_visual.mesh = dune_mesh
		dune_visual.material_override = _get_material(SAND)
		dune_visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		dune_visual.add_to_group("wise_city_coastal_terrain")
		dune_visual.set_meta("terrain_style", "sculpted_coastal_berm")
		dune_visual.set_meta("terrain_span_m", span)
		add_child(dune_visual)
		var dune_body := StaticBody3D.new()
		dune_body.name = patch_name + "Collision"
		dune_body.collision_layer = 1
		dune_body.collision_mask = 1
		var dune_shape := CollisionShape3D.new()
		var dune_collision := ConcavePolygonShape3D.new()
		dune_collision.backface_collision = true
		dune_collision.set_faces(dune_mesh.get_faces())
		dune_shape.shape = dune_collision
		dune_body.add_child(dune_shape)
		dune_body.add_to_group("wise_city_coastal_terrain_collision")
		add_child(dune_body)
		_coastal_terrain_patch_count += 1
		_coastal_terrain_triangle_count += int(dune_mesh.get_faces().size() / 3)
		_coastal_terrain_collision_count += 1


func _coastal_terrain_vertex(center: Vector3, span: Vector2, u: float, v: float, phase: float) -> Vector3:
	var local_x := (u - 0.5) * span.x
	var local_z := (v - 0.5) * span.y
	var narrow_axis := (v - 0.5) * 2.0 if span.x >= span.y else (u - 0.5) * 2.0
	var shoulder := pow(maxf(0.0, 1.0 - absf(narrow_axis)), 1.65)
	var undulation := 0.78 + 0.22 * sin((u * 3.2 + v * 2.1) * PI + phase)
	var micro_relief := 0.16 * sin((u * 8.0 + phase) * PI) * cos((v * 5.0 - phase) * PI)
	var height := 0.18 + 2.65 * shoulder * undulation + micro_relief
	return Vector3(center.x + local_x, center.y + maxf(0.08, height), center.z + local_z)


func _create_sidewalk_collision() -> void:
	if _sidewalk_faces.is_empty():
		return
	var sidewalk_body := StaticBody3D.new()
	sidewalk_body.name = "ConnectedPedestrianSidewalkNetwork"
	sidewalk_body.collision_layer = 1
	sidewalk_body.collision_mask = 1
	sidewalk_body.add_to_group("wise_city_sidewalk_collision")
	var sidewalk_shape := CollisionShape3D.new()
	sidewalk_shape.name = "PedestrianSurfaceCollision"
	var sidewalk_mesh := ConcavePolygonShape3D.new()
	sidewalk_mesh.backface_collision = true
	sidewalk_mesh.set_faces(_sidewalk_faces)
	sidewalk_shape.shape = sidewalk_mesh
	sidewalk_body.add_child(sidewalk_shape)
	add_child(sidewalk_body)


func _setup_materials() -> void:
	_materials[ASPHALT] = _load_pbr_material_or_fallback(
		"res://assets/materials/external/polyhaven/asphalt_01.tres",
		_surface_material("Asphalt012", Color(0.32, 0.34, 0.36), 0.95))
	var asphalt_material := _materials[ASPHALT] as StandardMaterial3D
	if asphalt_material:
		_dry_asphalt_roughness = asphalt_material.roughness
		_dry_asphalt_specular = asphalt_material.metallic_specular
	_materials[CONCRETE] = _load_pbr_material_or_fallback(
		"res://assets/materials/external/polyhaven/concrete_tile_facade.tres",
		_surface_material("Concrete034", Color(0.55, 0.54, 0.50), 0.92))
	_materials[STONE] = _load_pbr_material_or_fallback(
		"res://assets/materials/external/polyhaven/pavement_02.tres",
		_surface_material("PavingStones138", Color(0.86, 0.82, 0.74), 0.88))
	_materials[GRASS] = _surface_material("Grass004", Color(0.34, 0.42, 0.28), 1.0)
	_materials[SAND] = _surface_material_from_paths(
		"res://assets/models/submitted_materials/expanded_kenney_buildings/fps-buildings-env-kit-main/environment/ground-textures/ambientcg/Ground037_2K-JPG/Ground037_2K-JPG_Color.jpg",
		"res://assets/models/submitted_materials/expanded_kenney_buildings/fps-buildings-env-kit-main/environment/ground-textures/ambientcg/Ground037_2K-JPG/Ground037_2K-JPG_NormalGL.jpg",
		"res://assets/models/submitted_materials/expanded_kenney_buildings/fps-buildings-env-kit-main/environment/ground-textures/ambientcg/Ground037_2K-JPG/Ground037_2K-JPG_Roughness.jpg",
		Color(0.82, 0.70, 0.53), 1.0)
	_materials[GLASS] = _colored_material(Color(0.10, 0.28, 0.36), 0.25, 0.35)
	_materials[METAL] = _colored_material(Color(0.20, 0.25, 0.28), 0.78, 0.45)
	_materials[PAINT] = _colored_material(Color(0.90, 0.77, 0.49), 0.06, 0.75)
	_materials[ROOF] = _colored_material(Color(0.27, 0.26, 0.24), 0.0, 0.93)
	_materials["wayfinding_board"] = _colored_material(Color("#174b3a"), 0.12, 0.42)
	_materials["traffic_housing"] = _colored_material(Color("#20272b"), 0.72, 0.38)
	_materials["traffic_lens_red"] = _colored_material(Color("#7b2020"), 0.0, 0.3)
	_materials["traffic_lens_amber"] = _colored_material(Color("#80601c"), 0.0, 0.3)
	_materials["traffic_lens_green"] = _colored_material(Color("#1e633c"), 0.0, 0.3)
	_materials["traffic_sign_white"] = _colored_material(Color("#e8e6dc"), 0.0, 0.65)
	_materials["traffic_sign_blue"] = _colored_material(Color("#174a72"), 0.08, 0.52)
	_materials["traffic_stop_reflector"] = _colored_material(Color("#f4e8bd"), 0.05, 0.28)
	_materials["tactile_warning"] = _colored_material(Color("#d9b45e"), 0.04, 0.82)


func _load_pbr_material_or_fallback(resource_path: String,
		fallback: StandardMaterial3D) -> StandardMaterial3D:
	if not ResourceLoader.exists(resource_path):
		return fallback
	var loaded := load(resource_path) as StandardMaterial3D
	if loaded == null:
		push_warning("Premium PBR material could not be loaded: %s" % resource_path)
		return fallback
	loaded.uv1_triplanar = true
	loaded.uv1_scale = Vector3(0.14, 0.14, 0.14)
	loaded.uv1_triplanar_sharpness = 0.62
	loaded.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	loaded.normal_scale = 0.55
	return loaded


func _surface_material(texture_id: String, tint: Color, roughness_value: float) -> StandardMaterial3D:
	if texture_id.is_empty():
		return _surface_material_from_paths("", "", "", tint, roughness_value)
	var root := "res://assets/textures/pbr/%s" % texture_id
	return _surface_material_from_paths(root + "_Color.jpg", root + "_NormalGL.jpg",
		root + "_Roughness.jpg", tint, roughness_value)


func _surface_material_from_paths(color_path: String, normal_path: String,
		roughness_path: String, tint: Color, roughness_value: float) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_color = tint
	mat.roughness = roughness_value
	mat.uv1_triplanar = true
	mat.uv1_scale = Vector3(0.14, 0.14, 0.14)
	if not color_path.is_empty() and ResourceLoader.exists(color_path):
		mat.albedo_texture = load(color_path) as Texture2D
	if not normal_path.is_empty() and ResourceLoader.exists(normal_path):
		mat.normal_enabled = true
		mat.normal_texture = load(normal_path) as Texture2D
		mat.normal_scale = 0.55
	if not roughness_path.is_empty() and ResourceLoader.exists(roughness_path):
		mat.roughness_texture = load(roughness_path) as Texture2D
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
	# Mountain military access: a winding, graded route from the northwest arterial to the mountain base.
	_add_route("طريق القاعدة العسكرية الجبلي", "highway", 18.0, [
		Vector3(-3250,0,-1750), Vector3(-3200,0.8,-1950), Vector3(-3060,1.5,-2140),
		Vector3(-3000,2.2,-2360), Vector3(-2910,2.8,-2550), Vector3(-2800,3.0,-2800)])
	_add_route("جسر جزيرة الملاهي", "bridge", 22.0, [
		Vector3(1750,0,3250), Vector3(1750,2,3340), Vector3(1750,3,3430),
		Vector3(1750,2,3520), Vector3(1750,0,3525)])
	_add_route("طريق جزيرة الملاهي الداخلي", "arterial", 18.0, [
		Vector3(1750,0,3525), Vector3(1750,0,3650), Vector3(1750,0,3850), Vector3(1750,0,4050)])
	_add_route("وصلة مدخل الحانة", "local", 12.0, [
		Vector3(1750,0,3885), Vector3(1825,0,3885), Vector3(1900,0,3885)])


func _add_city_asset(relative_path: String, position: Vector3, yaw: float = 0.0,
		scale_value: float = 1.0) -> Node3D:
	if relative_path.begins_with("external/cc0_mint/buildings/"):
		return _add_mint_city_asset(relative_path, position, yaw, scale_value)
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
	if relative_path.begins_with("external/cc0_buildings/") or relative_path.begins_with("external/cc0_mint/buildings/") or relative_path.begins_with("user_pack/new_city_bundle/buildings/"):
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


func _add_mint_city_asset(relative_path: String, position: Vector3, yaw: float,
		scale_value: float) -> Node3D:
	var path := CITY_MODEL_ROOT + relative_path
	var asset_id := relative_path.get_file().trim_suffix(".glb")
	var base_size: Vector3 = MINT_BUILDING_BASE_BOUNDS.get(asset_id, Vector3(42.0, 30.0, 36.0))
	var target_size := base_size * maxf(scale_value, 0.1)
	var anchor := USER_MATERIAL_FITTER.create_fitted(path, position, target_size, yaw)
	if anchor == null:
		push_warning("[PremiumCityAsset] Failed to fit licensed architecture: " + path)
		return null
	_city_asset_serial += 1
	anchor.name = "PremiumCityAsset_%s_%03d" % [asset_id.replace("-", "_"), _city_asset_serial]
	anchor.set_meta("city_asset_source", relative_path)
	anchor.set_meta("asset_license", "CC0-1.0")
	anchor.set_meta("asset_quality_tier", "premium_realistic_architecture")
	anchor.add_to_group("wise_city_premium_architecture")
	var fitted_bounds: Vector3 = anchor.get_meta("fitted_bounds", target_size)
	var blocker := StaticBody3D.new()
	blocker.name = "PremiumBuildingCollision"
	var collision := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = Vector3(maxf(fitted_bounds.x * 0.88, 1.0),
		maxf(fitted_bounds.y, 1.0), maxf(fitted_bounds.z * 0.88, 1.0))
	collision.shape = box
	collision.position.y = fitted_bounds.y * 0.5
	blocker.add_child(collision)
	anchor.add_child(blocker)
	# Keep the detailed architecture local to the player; distant skyline load is bounded for Android.
	for mesh_node in anchor.find_children("*", "MeshInstance3D", true, false):
		var mesh_instance := mesh_node as MeshInstance3D
		mesh_instance.visibility_range_end = 2200.0
		mesh_instance.visibility_range_end_margin = 240.0
		mesh_instance.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_SELF
	add_child(anchor)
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
			# Stone edge strips and continuous pedestrian sidewalks on urban arterial roads.
			# Kept in shared SurfaceTools so the Android renderer draws only a few batches.
			if road_type == "arterial":
				var sidewalk_y := 0.13
				var curb_offset := route_width * 0.5 + 0.18
				var sidewalk_offset := route_width * 0.5 + 2.05
				for side_sign in [-1.0, 1.0]:
					var curb_a: Vector3 = aa + side * (curb_offset * side_sign) + Vector3(0.0, sidewalk_y, 0.0)
					var curb_b: Vector3 = bb + side * (curb_offset * side_sign) + Vector3(0.0, sidewalk_y, 0.0)
					_add_road_quad(_get_visual_tool(STONE), curb_a, curb_b, 0.16, Vector3.UP, null)
					var walk_a: Vector3 = aa + side * (sidewalk_offset * side_sign) + Vector3(0.0, 0.045, 0.0)
					var walk_b: Vector3 = bb + side * (sidewalk_offset * side_sign) + Vector3(0.0, 0.045, 0.0)
					_add_road_quad(_get_visual_tool(CONCRETE), walk_a, walk_b, 1.65, Vector3.UP, null)
					var walk_left_a: Vector3 = walk_a + side * 1.65
					var walk_right_a: Vector3 = walk_a - side * 1.65
					var walk_left_b: Vector3 = walk_b + side * 1.65
					var walk_right_b: Vector3 = walk_b - side * 1.65
					_sidewalk_faces.append(walk_left_a)
					_sidewalk_faces.append(walk_left_b)
					_sidewalk_faces.append(walk_right_b)
					_sidewalk_faces.append(walk_left_a)
					_sidewalk_faces.append(walk_right_b)
					_sidewalk_faces.append(walk_right_a)
				_sidewalk_segment_count += 1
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
		_register_road_surface(_road_records.size() - 1, a, b, route_width)


func set_weather_surface_state(weather: String, intensity: float = 1.0) -> void:
	var normalized_weather := weather.strip_edges().to_lower()
	var strength := clampf(intensity, 0.0, 1.0)
	match normalized_weather:
		"rain":
			_target_surface_wetness = 0.76 * strength
		"storm":
			_target_surface_wetness = 0.94 * strength
		"snow":
			_target_surface_wetness = 0.84 * strength
		_:
			_target_surface_wetness = 0.0


func _process(delta: float) -> void:
	# Wet roads accumulate water faster than they dry after the rain stops.
	var wetting_rate := 0.20 if _target_surface_wetness > _surface_wetness else 0.018
	_surface_wetness = move_toward(_surface_wetness, _target_surface_wetness, wetting_rate * delta)
	var asphalt_material := _materials.get(ASPHALT) as StandardMaterial3D
	if asphalt_material:
		# A thin water film reduces roughness and adds restrained clearcoat sheen.
		# No mirror-like fake reflections or opaque blue puddle overlay.
		asphalt_material.roughness = lerpf(_dry_asphalt_roughness, 0.32, _surface_wetness)
		asphalt_material.metallic_specular = lerpf(_dry_asphalt_specular, 0.72, _surface_wetness)
		asphalt_material.clearcoat_enabled = _surface_wetness > 0.04
		asphalt_material.clearcoat = _surface_wetness * 0.58
		asphalt_material.clearcoat_roughness = lerpf(0.82, 0.24, _surface_wetness)


func _register_road_surface(index: int, start: Vector3, finish: Vector3, road_width: float) -> void:
	var min_x := int(floor(minf(start.x, finish.x) / ROAD_SURFACE_GRID_SIZE))
	var max_x := int(floor(maxf(start.x, finish.x) / ROAD_SURFACE_GRID_SIZE))
	var min_z := int(floor(minf(start.z, finish.z) / ROAD_SURFACE_GRID_SIZE))
	var max_z := int(floor(maxf(start.z, finish.z) / ROAD_SURFACE_GRID_SIZE))
	# Expand the segment bounds so wide roads near cell edges remain discoverable.
	var padding := int(ceil(road_width * 0.5 / ROAD_SURFACE_GRID_SIZE)) + 1
	for cell_x in range(min_x - padding, max_x + padding + 1):
		for cell_z in range(min_z - padding, max_z + padding + 1):
			var key := str(cell_x) + ":" + str(cell_z)
			if not _road_spatial_index.has(key):
				_road_spatial_index[key] = []
			_road_spatial_index[key].append(index)


func _is_on_road_surface(world_position: Vector3) -> bool:
	var cell_x := int(floor(world_position.x / ROAD_SURFACE_GRID_SIZE))
	var cell_z := int(floor(world_position.z / ROAD_SURFACE_GRID_SIZE))
	var key := str(cell_x) + ":" + str(cell_z)
	var candidates: Array = _road_spatial_index.get(key, [])
	var point := Vector2(world_position.x, world_position.z)
	for index in candidates:
		if index < 0 or index >= _road_records.size():
			continue
		var road: Dictionary = _road_records[index]
		var start: Vector3 = road.get("from", Vector3.ZERO)
		var finish: Vector3 = road.get("to", Vector3.ZERO)
		var a := Vector2(start.x, start.z)
		var b := Vector2(finish.x, finish.z)
		var segment := b - a
		var length_squared := segment.length_squared()
		if length_squared <= 0.001:
			continue
		var t := clampf((point - a).dot(segment) / length_squared, 0.0, 1.0)
		var nearest := a + segment * t
		if point.distance_squared_to(nearest) <= pow(float(road.get("width", 8.0)) * 0.5 + 1.0, 2.0):
			return true
	return false


func is_slippery(world_position: Vector3) -> bool:
	# Explicit ice/mud/wet zones remain slippery regardless of weather.
	for region in _region_records:
		var region_type := str(region.get("type", "")).to_lower()
		if region_type not in ["slippery", "ice", "mud", "wet", "snow"]:
			continue
		var center: Vector3 = region.get("center", Vector3.ZERO)
		var extent: Vector3 = region.get("extent", Vector3.ZERO)
		if absf(world_position.x - center.x) <= extent.x * 0.5 and absf(world_position.z - center.z) <= extent.z * 0.5 and absf(world_position.y - center.y) <= maxf(extent.y, 8.0) * 0.5:
			return true
	# Weather affects road grip only; dry off-road terrain is not made slippery
	# simply because rain is active elsewhere in the world.
	return _surface_wetness >= 0.55 and _is_on_road_surface(world_position)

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
		{"id": "city_car_market", "asset": "external/cc0_mint/buildings/shopping-mall-building.glb", "position": Vector3(-14,0,-14), "scale": 0.54},
		{"id": "standard_dealership", "asset": "external/cc0_mint/buildings/city-block-corner-building.glb", "position": Vector3(112,0,30), "scale": 0.62},
		{"id": "city_theatre", "asset": "external/cc0_buildings/movie_theater_building.glb", "position": Vector3(62,0,14), "scale": 0.58},
		{"id": "vehicle_auction", "asset": "external/cc0_buildings/concrete_parking_garage.glb", "position": Vector3(-120,0,-20), "scale": 0.62},
		{"id": "investment_exchange", "asset": "external/cc0_mint/buildings/neoclassical-bank-building.glb", "position": Vector3(62,0,-14), "scale": 0.62},
		{"id": "restaurant_row", "asset": "external/cc0_mint/buildings/restaurant-building.glb", "position": Vector3(150,0,-100), "scale": 0.34},
		{"id": "luxury_dealership", "asset": "external/cc0_mint/buildings/modern-office-skyscraper.glb", "position": Vector3(300,0,88), "scale": 0.48},
		{"id": "legendary_dealership", "asset": "external/cc0_mint/buildings/hotel-building.glb", "position": Vector3(300,0,190), "scale": 0.52},
		{"id": "motorcycle_dealership", "asset": "external/cc0_mint/buildings/city-block-corner-building.glb", "position": Vector3(-268,0,172), "scale": 0.60},
		{"id": "sports_dealership", "asset": "external/cc0_mint/buildings/art-deco-skyscraper.glb", "position": Vector3(412,0,342), "scale": 0.50},
		{"id": "commercial_dealership", "asset": "external/cc0_buildings/industrial_metal_warehouse.glb", "position": Vector3(-420,0,360), "scale": 0.58}
	]
	for venue in venues:
		_add_commercial_venue(str(venue["id"]), str(venue["asset"]),
			venue["position"] as Vector3, float(venue["scale"]))
	_create_six_gang_headquarters()
	_create_city_retail_and_fuel_network()
	_create_vehicle_market_plaza()


func set_diamond_bag_state(bag_payload: Dictionary) -> void:
	var facility := get_tree().get_first_node_in_group("wise_city_diamond_facility") as Node3D
	if not is_instance_valid(facility):
		return
	DIAMOND_FACILITY_WORLD.set_bag_state(facility, bag_payload)


func set_diamond_facility_state(facility_payload: Dictionary, bag_payload: Dictionary) -> void:
	var facility := get_tree().get_first_node_in_group("wise_city_diamond_facility") as Node3D
	if not is_instance_valid(facility):
		return
	DIAMOND_FACILITY_WORLD.set_facility_state(facility, facility_payload, bag_payload)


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
		{"id":"police_hq","name":"مركز الشرطة الرئيسي","role":"Police","asset":"external/cc0_mint/buildings/police-station-building.glb","position":Vector3(-2800,0,2800),"scale":0.66},
		{"id":"army_hq","name":"القاعدة العسكرية الرئيسية","role":"Mountain Military","asset":"user_pack/new_city_bundle/buildings/aircraft_hangar.glb","position":Vector3(-2800,0,-2800),"scale":0.62},
		{"id":"republican_guard_hq","name":"مقر الحرس الجمهوري","role":"Republican Guard","asset":"user_pack/landmarks/قصر/domed-palace.glb","position":Vector3(2750,0,-4075),"scale":0.58},
		{"id":"ems_clinic","name":"عيادة الإسعاف","role":"EMS","asset":"external/cc0_mint/buildings/hospital-building.glb","position":Vector3(180,0,-1362),"scale":0.46},
		{"id":"city_hall_annex","name":"مبنى البلدية","role":"Government","asset":"external/cc0_buildings/mint/city_hall_building.glb","position":Vector3(500,0,-800),"scale":0.72},
		{"id":"driving_school","name":"مدرسة وايز لتعليم السياقة","role":"Driving School","asset":"external/cc0_buildings/modern_school_building.glb","position":Vector3(-675,0,-820),"scale":0.70},
		{"id":"weapon_training","name":"مركز وايز لتدريب السلاح","role":"Weapon Training","asset":"user_pack/new_city_bundle/buildings/aircraft_hangar.glb","position":Vector3(1825,0,-820),"scale":0.62},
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
		_create_civic_vehicle_compound(str(site["id"]), site["position"] as Vector3, str(site["role"]))


func _create_civic_vehicle_compound(landmark_id: String, center: Vector3, access_role: String) -> void:
	var lot := Node3D.new()
	lot.name = "CivicVehicleParking_" + landmark_id
	lot.add_to_group("wise_city_civic_vehicle_parking")
	lot.set_meta("landmark_id", landmark_id)
	lot.set_meta("parking_spaces", 6)
	lot.set_meta("access_role", access_role)
	lot.set_meta("parking_mode", "static_server_authorized")
	add_child(lot)
	lot.global_position = center + Vector3(0.0, 0.0, 34.0)

	var asphalt := MeshInstance3D.new()
	asphalt.name = "CivicParkingAsphalt"
	var asphalt_mesh := BoxMesh.new()
	asphalt_mesh.size = Vector3(22.0, 0.14, 18.0)
	asphalt.mesh = asphalt_mesh
	asphalt.position.y = -0.07
	asphalt.material_override = _colored_material(Color("#292f35"), 0.08, 0.9)
	asphalt.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	lot.add_child(asphalt)

	var body := StaticBody3D.new()
	body.name = "CivicParkingCollision"
	body.collision_layer = 1
	body.collision_mask = 0
	body.position.y = -0.08
	var shape := CollisionShape3D.new()
	shape.name = "ParkingSurfaceShape"
	var box := BoxShape3D.new()
	box.size = Vector3(22.0, 0.16, 18.0)
	shape.shape = box
	body.add_child(shape)
	lot.add_child(body)

	var stripe_material := _colored_material(Color("#e8dfc9"), 0.04, 0.62)
	for row in range(2):
		for divider in range(4):
			var line := MeshInstance3D.new()
			line.name = "ParkingBayDivider_%d_%d" % [row, divider]
			var line_mesh := BoxMesh.new()
			line_mesh.size = Vector3(0.10, 0.025, 7.0)
			line.mesh = line_mesh
			line.position = Vector3(-9.0 + float(divider) * 6.0, 0.012, -4.2 + float(row) * 8.4)
			line.material_override = stripe_material
			line.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			lot.add_child(line)

	var area := Area3D.new()
	area.name = "CivicVehicleAccessArea"
	area.add_to_group("wise_city_civic_vehicle_access_zones")
	area.set_meta("landmark_id", landmark_id)
	area.set_meta("access_role", access_role)
	area.set_meta("authority", "server_required")
	area.set_meta("authorization_state", "not_connected")
	area.collision_layer = 1 << 18
	area.collision_mask = 1
	area.monitoring = true
	area.monitorable = true
	var area_shape := CollisionShape3D.new()
	area_shape.name = "VehicleAccessVolume"
	var area_box := BoxShape3D.new()
	area_box.size = Vector3(24.0, 3.0, 20.0)
	area_shape.shape = area_box
	area_shape.position.y = 1.5
	area.add_child(area_shape)
	lot.add_child(area)

	# Low-profile entrance bollards define the driveway without blocking vehicles.
	for side in [-1.0, 1.0]:
		var bollard := MeshInstance3D.new()
		bollard.name = "DrivewayBollard"
		var bollard_mesh := CylinderMesh.new()
		bollard_mesh.top_radius = 0.10
		bollard_mesh.bottom_radius = 0.15
		bollard_mesh.height = 0.72
		bollard.mesh = bollard_mesh
		bollard.position = Vector3(side * 10.4, 0.36, 8.1)
		bollard.material_override = _colored_material(Color("#b58a48"), 0.7, 0.3)
		bollard.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		lot.add_child(bollard)



func _create_civic_training_facilities() -> void:
	_create_driving_school_practice_course()
	_create_civic_weapon_training_range()


func _add_training_box(parent: Node3D, node_name: String, size: Vector3,
		local_position: Vector3, material: Material) -> MeshInstance3D:
	var visual := MeshInstance3D.new()
	visual.name = node_name
	var mesh := BoxMesh.new()
	mesh.size = size
	visual.mesh = mesh
	visual.position = local_position
	visual.material_override = material
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	parent.add_child(visual)
	return visual


func _add_training_cylinder(parent: Node3D, node_name: String, top_radius: float,
		bottom_radius: float, height: float, local_position: Vector3,
		material: Material) -> MeshInstance3D:
	var visual := MeshInstance3D.new()
	visual.name = node_name
	var mesh := CylinderMesh.new()
	mesh.top_radius = top_radius
	mesh.bottom_radius = bottom_radius
	mesh.height = height
	mesh.radial_segments = 20
	visual.mesh = mesh
	visual.position = local_position
	visual.material_override = material
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	parent.add_child(visual)
	return visual


func _add_training_collision_box(parent: Node3D, node_name: String, size: Vector3,
		local_position: Vector3) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = node_name
	body.position = local_position
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = size
	shape.shape = box
	body.add_child(shape)
	parent.add_child(body)
	return body


func _add_training_collision_cylinder(parent: Node3D, node_name: String, radius: float,
		height: float, local_position: Vector3) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = node_name
	body.position = local_position
	var shape := CollisionShape3D.new()
	var cylinder := CylinderShape3D.new()
	cylinder.radius = radius
	cylinder.height = height
	shape.shape = cylinder
	body.add_child(shape)
	parent.add_child(body)
	return body


func _create_driving_school_practice_course() -> void:
	var center := Vector3(-675.0, 0.0, -820.0)
	var course := Node3D.new()
	course.name = "WiseCityDrivingSchoolCourse"
	course.add_to_group("wise_city_driving_school_course")
	course.set_meta("course_type", "server_verified_six_checkpoint")
	course.set_meta("school_asset", "external/cc0_buildings/modern_school_building.glb")
	add_child(course)
	course.global_position = center

	var asphalt_material := _colored_material(Color("#303941"), 0.02, 0.94)
	var line_material := _colored_material(Color("#E7D5A1"), 0.08, 0.72)
	var gold_material := _colored_material(Color("#D4AF37"), 0.62, 0.34)
	var cone_material := _colored_material(Color("#E87532"), 0.04, 0.48)
	var reflector_material := _colored_material(Color("#F4E9C7"), 0.26, 0.30)

	# A compact manoeuvring apron beside the school entrance, with real collision.
	var apron := _add_training_box(course, "DrivingSchoolPracticeApron",
		Vector3(56.0, 0.16, 38.0), Vector3(78.0, -0.08, 34.0), asphalt_material)
	apron.add_to_group("wise_city_driving_training_surfaces")
	var apron_body := StaticBody3D.new()
	apron_body.name = "DrivingSchoolPracticeApronCollision"
	apron_body.position = Vector3(78.0, -0.08, 34.0)
	var apron_shape := CollisionShape3D.new()
	apron_shape.name = "CollisionShape3D"
	var apron_box := BoxShape3D.new()
	apron_box.size = Vector3(56.0, 0.16, 38.0)
	apron_shape.shape = apron_box
	apron_body.collision_layer = 1
	apron_body.collision_mask = 1
	apron_body.add_child(apron_shape)
	course.add_child(apron_body)

	# Marked parking bays and a stop line teach basic low-speed manoeuvres.
	for bay in range(4):
		_add_training_box(course, "DrivingSchoolParkingLine_%d" % bay,
			Vector3(0.12, 0.035, 8.0),
			Vector3(57.0 + float(bay) * 7.0, 0.012, 38.0), line_material)
	_add_training_box(course, "DrivingSchoolStopLine",
		Vector3(28.0, 0.035, 0.18), Vector3(78.0, 0.018, 17.0), line_material)
	_add_training_box(course, "DrivingSchoolLaneDivider",
		Vector3(0.14, 0.035, 22.0), Vector3(78.0, 0.018, 34.0), gold_material)

	# Reflective cones bound the practice pad without closing its vehicle entrance.
	for index in range(8):
		var side := -1.0 if index < 4 else 1.0
		var row := index % 4
		var cone_x := 53.0 + float(row) * 16.0
		var cone_z := 16.0 if side < 0.0 else 52.0
		_add_training_cylinder(course, "DrivingSchoolCone_%02d" % index,
			0.055, 0.22, 0.62, Vector3(cone_x, 0.31, cone_z), cone_material)
		_add_training_cylinder(course, "DrivingSchoolConeReflector_%02d" % index,
			0.14, 0.17, 0.075, Vector3(cone_x, 0.43, cone_z), reflector_material)
		_add_training_collision_cylinder(course, "DrivingSchoolConeCollision_%02d" % index,
			0.22, 0.62, Vector3(cone_x, 0.31, cone_z))

	var school_sign := Label3D.new()
	school_sign.name = "DrivingSchoolCourseSign"
	school_sign.text = "WISE CITY  •  مدرسة تعليم السياقة"
	school_sign.position = Vector3(78.0, 4.2, 58.0)
	school_sign.font_size = 34
	school_sign.outline_size = 7
	school_sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	school_sign.modulate = Color("#F2E2BD")
	course.add_child(school_sign)

	# Six understated route markers correspond one-to-one with the backend's
	# server-scored checkpoints; they sit beside the road rather than blocking it.
	var checkpoint_positions: Array[Vector3] = [
		Vector3(-750.0, 0.0, -610.0),
		Vector3(-500.0, 0.0, -500.0),
		Vector3(-250.0, 0.0, -500.0),
		Vector3(-250.0, 0.0, -100.0),
		Vector3(-500.0, 0.0, -100.0),
		Vector3(-675.0, 0.0, -820.0),
	]
	var checkpoint_titles: Array[String] = [
		"الخروج الآمن", "المسار الحضري", "التقاطع", "الشارع الرئيسي",
		"الانعطاف والعودة", "الاصطفاف النهائي",
	]
	for index in range(checkpoint_positions.size()):
		var marker := Node3D.new()
		marker.name = "DrivingTrainingCheckpoint_%02d" % (index + 1)
		marker.add_to_group("wise_city_driving_training_checkpoints")
		marker.set_meta("checkpoint_index", index)
		marker.set_meta("checkpoint_title_ar", checkpoint_titles[index])
		course.add_child(marker)
		marker.position = checkpoint_positions[index] - center
		var ring := _add_training_cylinder(marker, "CheckpointGroundRing",
			2.3, 2.3, 0.08, Vector3(0.0, 0.055, 0.0), gold_material)
		ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var number := Label3D.new()
		number.name = "CheckpointNumber"
		number.text = "%02d" % (index + 1)
		number.position = Vector3(0.0, 2.1, 0.0)
		number.font_size = 28
		number.outline_size = 6
		number.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		number.modulate = Color("#FFF0BD")
		marker.add_child(number)

	var school_audit := Node3D.new()
	school_audit.name = "DrivingSchoolPracticalTraining"
	school_audit.add_to_group("wise_city_civic_training_facilities")
	school_audit.set_meta("facility_id", "driving_school")
	school_audit.set_meta("checkpoint_count", checkpoint_positions.size())
	course.add_child(school_audit)


func _create_civic_weapon_training_range() -> void:
	var center := Vector3(1825.0, 0.0, -820.0)
	var range_root := Node3D.new()
	range_root.name = "WiseCityWeaponTrainingRange"
	range_root.add_to_group("wise_city_civic_training_facilities")
	range_root.add_to_group("wise_city_civic_weapon_training_range")
	range_root.set_meta("facility_id", "weapon_training")
	range_root.set_meta("target_lanes", 3)
	add_child(range_root)
	range_root.global_position = center

	var concrete_material := _colored_material(Color("#565D62"), 0.04, 0.88)
	var dark_metal := _colored_material(Color("#202A31"), 0.76, 0.38)
	var safety_gold := _colored_material(Color("#D4AF37"), 0.58, 0.34)
	var target_material := _colored_material(Color("#E8E3D3"), 0.03, 0.76)
	var target_red := _colored_material(Color("#A83A32"), 0.05, 0.48)
	var berm_material := _colored_material(Color("#766B55"), 0.0, 1.0)

	# Outdoor lanes extend from the WISE training hangar with a protected backstop.
	_add_training_box(range_root, "WeaponRangeConcreteApron",
		Vector3(88.0, 0.18, 76.0), Vector3(0.0, -0.09, -40.0), concrete_material)
	var apron_body := StaticBody3D.new()
	apron_body.name = "WeaponRangeApronCollision"
	apron_body.position = Vector3(0.0, -0.09, -40.0)
	var apron_shape := CollisionShape3D.new()
	var apron_box := BoxShape3D.new()
	apron_box.size = Vector3(88.0, 0.18, 76.0)
	apron_shape.shape = apron_box
	apron_body.add_child(apron_shape)
	range_root.add_child(apron_body)

	_add_training_box(range_root, "WeaponRangeBackstop",
		Vector3(88.0, 5.0, 8.0), Vector3(0.0, 2.35, -76.0), berm_material)
	_add_training_collision_box(range_root, "WeaponRangeBackstopCollision",
		Vector3(88.0, 5.0, 8.0), Vector3(0.0, 2.35, -76.0))
	_add_training_box(range_root, "WeaponRangeLeftSafetyWall",
		Vector3(1.2, 2.8, 72.0), Vector3(-43.0, 1.4, -40.0), dark_metal)
	_add_training_collision_box(range_root, "WeaponRangeLeftSafetyWallCollision",
		Vector3(1.2, 2.8, 72.0), Vector3(-43.0, 1.4, -40.0))
	_add_training_box(range_root, "WeaponRangeRightSafetyWall",
		Vector3(1.2, 2.8, 72.0), Vector3(43.0, 1.4, -40.0), dark_metal)
	_add_training_collision_box(range_root, "WeaponRangeRightSafetyWallCollision",
		Vector3(1.2, 2.8, 72.0), Vector3(43.0, 1.4, -40.0))
	_add_training_box(range_root, "WeaponRangeFiringLine",
		Vector3(84.0, 0.045, 0.28), Vector3(0.0, 0.035, -12.0), safety_gold)

	# Three separated lanes mirror the server's left/centre/right target layout.
	for divider_index in range(2):
		var divider_x := -13.0 + float(divider_index) * 26.0
		_add_training_box(range_root, "WeaponRangeLaneDivider_%d" % divider_index,
			Vector3(0.35, 1.7, 46.0), Vector3(divider_x, 0.85, -43.0), dark_metal)
		_add_training_collision_box(range_root, "WeaponRangeLaneDividerCollision_%d" % divider_index,
			Vector3(0.35, 1.7, 46.0), Vector3(divider_x, 0.85, -43.0))
	var lane_offsets: Array[float] = [-26.0, 0.0, 26.0]
	for lane_index in range(lane_offsets.size()):
		var lane_x := lane_offsets[lane_index]
		var target := StaticBody3D.new()
		target.name = "WeaponTrainingTargetLane_%d" % (lane_index + 1)
		target.add_to_group("wise_city_weapon_training_targets")
		target.set_meta("lane_index", lane_index)
		target.set_meta("server_lane_name", ["left", "centre", "right"][lane_index])
		target.position = Vector3(lane_x, 0.0, -66.0)
		range_root.add_child(target)

		# Stable metal uprights and crossbar support the replaceable target board.
		_add_training_box(target, "TargetStandLeft",
			Vector3(0.10, 2.2, 0.10), Vector3(-0.62, 1.1, 0.0), dark_metal)
		_add_training_box(target, "TargetStandRight",
			Vector3(0.10, 2.2, 0.10), Vector3(0.62, 1.1, 0.0), dark_metal)
		_add_training_box(target, "TargetStandCrossbar",
			Vector3(1.35, 0.10, 0.10), Vector3(0.0, 2.05, 0.0), dark_metal)
		_add_training_box(target, "TargetBoard",
			Vector3(1.12, 1.45, 0.12), Vector3(0.0, 1.25, 0.08), target_material)
		for ring_index in range(3):
			var ring := MeshInstance3D.new()
			ring.name = "TargetBullseye_%d" % ring_index
			var ring_mesh := CylinderMesh.new()
			var radius: float = [0.43, 0.29, 0.14][ring_index]
			ring_mesh.top_radius = radius
			ring_mesh.bottom_radius = radius
			ring_mesh.height = 0.035
			ring_mesh.radial_segments = 32
			ring.mesh = ring_mesh
			ring.rotation.x = PI * 0.5
			ring.position = Vector3(0.0, 1.27, 0.17 + float(ring_index) * 0.012)
			ring.material_override = target_red if ring_index != 1 else dark_metal
			target.add_child(ring)

		var hit_shape := CollisionShape3D.new()
		hit_shape.name = "TargetHitShape"
		var hit_box := BoxShape3D.new()
		hit_box.size = Vector3(1.15, 1.5, 0.2)
		hit_shape.shape = hit_box
		hit_shape.position = Vector3(0.0, 1.25, 0.08)
		target.add_child(hit_shape)

		var lane_label := Label3D.new()
		lane_label.name = "TargetLaneNumber"
		lane_label.text = "LANE  %02d" % (lane_index + 1)
		lane_label.position = Vector3(0.0, 2.65, 0.08)
		lane_label.font_size = 22
		lane_label.outline_size = 5
		lane_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		lane_label.modulate = Color("#F3E6C4")
		target.add_child(lane_label)

	_add_training_box(range_root, "WeaponRangeSafetyNotice",
		Vector3(11.0, 2.1, 0.18), Vector3(0.0, 1.25, 12.0), dark_metal)
	var range_sign := Label3D.new()
	range_sign.name = "WeaponRangeArabicSign"
	range_sign.text = "WISE CITY  •  ميدان تدريب الأهداف"
	range_sign.position = Vector3(0.0, 2.9, 12.2)
	range_sign.font_size = 32
	range_sign.outline_size = 7
	range_sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	range_sign.modulate = Color("#F2E2BD")
	range_root.add_child(range_sign)


func _create_six_gang_headquarters() -> void:
	var gang_hqs: Array[Dictionary] = [
		{"id":"gang_hq_01","asset":"external/cc0_buildings/industrial_metal_warehouse.glb","position":Vector3(-3200,0,1250)},
		{"id":"gang_hq_02","asset":"external/cc0_buildings/industrial_factory_building.glb","position":Vector3(-2320,0,-1070)},
		{"id":"gang_hq_03","asset":"external/cc0_mint/buildings/city-block-corner-building.glb","position":Vector3(-1070,0,180)},
		{"id":"gang_hq_04","asset":"external/cc0_buildings/downtown_storefront_row.glb","position":Vector3(180,0,2680)},
		{"id":"gang_hq_05","asset":"external/cc0_mint/buildings/modern-office-skyscraper.glb","position":Vector3(2680,0,2680)},
		{"id":"gang_hq_06","asset":"external/cc0_mint/buildings/apartment-tower-block.glb","position":Vector3(-2320,0,-2320)},
	]
	for venue in gang_hqs:
		var venue_id := str(venue["id"])
		var hq_no := int(venue_id.trim_prefix("gang_hq_"))
		var hq_position: Vector3 = venue["position"] as Vector3
		var hq := _add_city_asset(str(venue["asset"]), hq_position, 0.0, 0.56)
		if hq == null:
			push_warning("[GangHQ] Failed to place " + venue_id)
			continue
		hq.name = "GangHeadquarters_" + venue_id
		hq.add_to_group("gang_headquarters")
		hq.set_meta("venue_id", venue_id)
		hq.set_meta("hq_id", hq_no)
		hq.set_meta("gang_capacity", 6)
		hq.set_meta("private_room_count", 6)
		hq.set_meta("gang_hq_role", "primary")
		hq.set_meta("asset_license_scope", "existing_project_asset")
		hq.set_meta("single_public_entrance", true)
		hq.set_meta("gang_hq_safe_zone", true)
		_create_gang_room_routing_anchors(hq, venue_id)
		_create_gang_hq_entry_trigger(hq, venue_id, hq_position)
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
	if hq_no < 1 or hq_no > 6 or room_no < 1 or room_no > 6:
		return Vector3.ZERO
	# A cached coordinate is not enough: the actual private-room node must
	# exist before the client is allowed to teleport into that instance.
	for room in get_tree().get_nodes_in_group("gang_private_room_interior"):
		if is_instance_valid(room) and int(room.get_meta("hq_no", 0)) == hq_no and int(room.get_meta("room_no", 0)) == room_no:
			return _gang_hq_room_spawns.get("%d:%d" % [hq_no, room_no], Vector3.ZERO)
	return Vector3.ZERO


func activate_gang_room(hq_no: int, room_no: int) -> void:
	var local_player := get_tree().get_first_node_in_group("local_player")
	for room in get_tree().get_nodes_in_group("gang_private_room_interior"):
		if not is_instance_valid(room):
			continue
		var active := int(room.get_meta("hq_no", 0)) == hq_no and int(room.get_meta("room_no", 0)) == room_no
		var was_active: bool = bool(room.visible)
		room.visible = active
		_set_gang_room_runtime_enabled(room, active)
		if was_active and not active:
			if _gang_target_tween != null and _gang_target_tween.is_running():
				_gang_target_tween.kill()
			if is_instance_valid(local_player):
				local_player.set_meta("gang_safe_zone", false)
				set_gang_training_active(false)
		if active:
			if is_instance_valid(local_player):
				local_player.set_meta("gang_hq_no", hq_no)
				local_player.set_meta("gang_room_no", room_no)
				# Apply protection immediately on entry; do not wait for the
				# Area3D body_entered signal after the teleport.
				local_player.set_meta("gang_safe_zone", true)
			if _gang_target_tween != null and _gang_target_tween.is_running():
				_gang_target_tween.kill()
			var moving_target := room.get_node_or_null("TrainingTarget_02")
			if is_instance_valid(moving_target):
				_gang_target_tween = create_tween().set_loops()
				_gang_target_tween.tween_property(moving_target, "position:x", 4.0, 2.0).from(-4.0)
				_gang_target_tween.tween_property(moving_target, "position:x", -4.0, 2.0)


func set_gang_training_active(enabled: bool) -> void:
	var local_player := get_tree().get_first_node_in_group("local_player")
	if not is_instance_valid(local_player):
		return
	local_player.set_meta("gang_training_active", enabled and bool(local_player.get_meta("gang_safe_zone", false)))
	if not enabled:
		_gang_training_last_shot_ms = 0
		_gang_training_hits = 0
		_gang_training_misses = 0
		_gang_training_score = 0


func fire_gang_training_shot() -> Dictionary:
	# This is a local, non-lethal aim-practice simulation. It raycasts against
	# dedicated target hitboxes and deliberately does not submit score/rewards
	# to the backend; only a future authoritative weapon-hit pipeline may do that.
	var local_player := get_tree().get_first_node_in_group("local_player")
	if not is_instance_valid(local_player) or not bool(local_player.get_meta("gang_safe_zone", false)):
		return {"ok": false, "reason": "يجب أن تكون داخل غرفة التدريب الخاصة."}
	if not bool(local_player.get_meta("gang_training_active", false)):
		return {"ok": false, "reason": "ابدأ جلسة التدريب أولاً."}
	var now_ms := Time.get_ticks_msec()
	if now_ms - _gang_training_last_shot_ms < 220:
		return {"ok": false, "reason": "انتظر لحظة بين الطلقات التدريبية."}
	_gang_training_last_shot_ms = now_ms
	var camera := get_viewport().get_camera_3d()
	if not is_instance_valid(camera):
		return {"ok": false, "reason": "كاميرا التصويب غير متاحة."}
	var aim_point := get_viewport().get_visible_rect().size * 0.5
	var ray_origin := camera.project_ray_origin(aim_point)
	var ray_end := ray_origin + camera.project_ray_normal(aim_point) * 60.0
	var query := PhysicsRayQueryParameters3D.create(ray_origin, ray_end, 4)
	query.collide_with_areas = false
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	if hit.is_empty():
		_gang_training_misses += 1
		return {"ok": true, "hit": false, "hits": _gang_training_hits, "misses": _gang_training_misses,
			"score": _gang_training_score}
	var collider := hit.get("collider") as Node
	if not is_instance_valid(collider) or not collider is StaticBody3D or not collider.is_in_group("gang_training_target_hitbox"):
		_gang_training_misses += 1
		return {"ok": true, "hit": false, "hits": _gang_training_hits, "misses": _gang_training_misses,
			"score": _gang_training_score}
	var target_root := collider.get_parent() as Node3D
	if not is_instance_valid(target_root) or not target_root.is_in_group("gang_training_target"):
		_gang_training_misses += 1
		return {"ok": true, "hit": false, "hits": _gang_training_hits, "misses": _gang_training_misses,
			"score": _gang_training_score}
	var hit_position: Vector3 = hit.get("position", Vector3.ZERO)
	var local_hit: Vector3 = target_root.to_local(hit_position)
	var radius := Vector2(local_hit.x, local_hit.y).length()
	if radius > 0.9:
		_gang_training_misses += 1
		return {"ok": true, "hit": false, "hits": _gang_training_hits, "misses": _gang_training_misses,
			"score": _gang_training_score}
	var zone := "outer"
	var points := 2
	if radius <= 0.28:
		zone = "center"
		points = 10
	elif radius <= 0.58:
		zone = "inner"
		points = 5
	_gang_training_hits += 1
	_gang_training_score += points
	target_root.scale = Vector3.ONE * 1.08
	var feedback := create_tween()
	feedback.tween_property(target_root, "scale", Vector3.ONE, 0.14)
	return {"ok": true, "hit": true, "zone": zone, "points": points,
		"hits": _gang_training_hits, "misses": _gang_training_misses,
		"score": _gang_training_score, "target_index": int(target_root.get_meta("target_index", 0))}


func _set_gang_room_runtime_enabled(room: Node, enabled: bool) -> void:
	# Visibility alone does not disable physics bodies or Area3D monitoring.
	# Keep inactive private rooms completely out of the physics interaction set.
	for child in room.get_children():
		_set_gang_room_node_runtime_enabled(child, enabled)


func _set_gang_room_node_runtime_enabled(node: Node, enabled: bool) -> void:
	if node is CollisionShape3D:
		node.set_deferred("disabled", not enabled)
	elif node is Area3D:
		node.set_deferred("monitoring", enabled)
		node.set_deferred("monitorable", enabled)
	for child in node.get_children():
		_set_gang_room_node_runtime_enabled(child, enabled)


func _on_gang_safe_zone_body_entered(body: Node3D) -> void:
	if body.is_in_group("local_player"):
		body.set_meta("gang_safe_zone", true)


func _on_gang_safe_zone_body_exited(body: Node3D) -> void:
	if body.is_in_group("local_player"):
		body.set_meta("gang_safe_zone", false)
		set_gang_training_active(false)


func _on_gang_room_exit_body_entered(body: Node3D, hq_no: int, room_no: int) -> void:
	if body.is_in_group("local_player"):
		exit_gang_hq(body, hq_no, room_no)


func exit_gang_hq(body: Node3D, hq_no: int = -1, room_no: int = -1, revoke_server_session: bool = true) -> void:
	# UI exit requests may not carry room parameters; use the room identity
	# stored at successful entry rather than guessing from world proximity.
	if hq_no < 1:
		hq_no = int(body.get_meta("gang_hq_no", -1))
	if room_no < 1:
		room_no = int(body.get_meta("gang_room_no", -1))
	if hq_no < 1 or hq_no > 6 or room_no < 1 or room_no > 6:
		push_warning("[GangHQ] Refusing exit without a valid active room identity.")
		return
	# Revoke the server-side session as the player leaves. Local exit remains
	# available even if the request cannot be started; the server expiry is the fallback.
	if revoke_server_session:
		var exit_error: Error = ApiClient.exit_v85_gang_hq()
		if exit_error != OK:
			push_warning("[GangHQ] Server session exit request could not be started: " + str(exit_error))
	# Resolve the exact server-assigned room; never guess by proximity.
	for room in get_tree().get_nodes_in_group("gang_private_room_interior"):
		if not is_instance_valid(room):
			continue
		if int(room.get_meta("hq_no", 0)) != hq_no or int(room.get_meta("room_no", 0)) != room_no:
			continue
		room.visible = false
		_set_gang_room_runtime_enabled(room, false)
		if _gang_target_tween != null and _gang_target_tween.is_running():
			_gang_target_tween.kill()
		body.set_meta("gang_safe_zone", false)
		body.set_meta("gang_training_active", false)
		body.set_meta("gang_hq_no", -1)
		body.set_meta("gang_room_no", -1)
		body.global_position = _gang_hq_exit_spawns.get(str(hq_no), body.global_position)
		body.velocity = Vector3.ZERO
		var dashboard := get_tree().get_first_node_in_group("gang_hq_dashboard")
		if is_instance_valid(dashboard) and dashboard.has_method("close_hq"):
			dashboard.call("close_hq", false)
		return
	# If the room scene was unloaded or corrupted, do not strand the player
	# after revoking the server lease. Use the known HQ entrance fallback.
	push_warning("[GangHQ] Room node unavailable; using HQ exit fallback.")
	if _gang_target_tween != null and _gang_target_tween.is_running():
		_gang_target_tween.kill()
	body.set_meta("gang_safe_zone", false)
	body.set_meta("gang_training_active", false)
	body.set_meta("gang_hq_no", -1)
	body.set_meta("gang_room_no", -1)
	body.global_position = _gang_hq_exit_spawns.get(str(hq_no), body.global_position)
	body.velocity = Vector3.ZERO
	var fallback_dashboard := get_tree().get_first_node_in_group("gang_hq_dashboard")
	if is_instance_valid(fallback_dashboard) and fallback_dashboard.has_method("close_hq"):
		fallback_dashboard.call("close_hq", false)


func handle_gang_hq_session_lost() -> void:
	# The heartbeat handler runs after the server has already expired or
	# revoked the lease. Reuse the stored room identity and do not send a
	# second exit request with an invalid/expired token.
	var local_player := get_tree().get_first_node_in_group("local_player")
	if not is_instance_valid(local_player):
		return
	var hq_no := int(local_player.get_meta("gang_hq_no", -1))
	var room_no := int(local_player.get_meta("gang_room_no", -1))
	exit_gang_hq(local_player, hq_no, room_no, false)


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
		target_root.add_to_group("gang_training_target")
		target_root.set_meta("target_index", target_index + 1)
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
		var hitbox_body := StaticBody3D.new()
		hitbox_body.name = "TrainingTargetHitbox"
		hitbox_body.collision_layer = 4
		hitbox_body.collision_mask = 0
		hitbox_body.add_to_group("gang_training_target_hitbox")
		var hitbox_shape := CollisionShape3D.new()
		var hitbox_cylinder := CylinderShape3D.new()
		hitbox_cylinder.radius = 0.9
		hitbox_cylinder.height = 0.18
		hitbox_shape.shape = hitbox_cylinder
		hitbox_shape.rotation.x = PI * 0.5
		hitbox_body.add_child(hitbox_shape)
		target_root.add_child(hitbox_body)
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
	exit_area.body_entered.connect(_on_gang_room_exit_body_entered.bind(hq_no, room_no))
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
	_set_gang_room_runtime_enabled(room, false)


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
		{"id":"clothing_shop_01","name":"متجر الملابس 1","role":"Clothing Store 01","kind":"clothing","asset":"external/cc0_mint/buildings/city-block-corner-building.glb","position":Vector3(-1440,0,1060),"scale":0.44},
		{"id":"clothing_shop_02","name":"متجر الملابس 2","role":"Clothing Store 02","kind":"clothing","asset":"external/cc0_mint/buildings/shopping-mall-building.glb","position":Vector3(-190,0,-190),"scale":0.38},
		{"id":"clothing_shop_03","name":"متجر الملابس 3","role":"Clothing Store 03","kind":"clothing","asset":"external/cc0_buildings/corner_grocery_store.glb","position":Vector3(1060,0,-190),"scale":0.48},
		{"id":"weapon_shop_04","name":"متجر الأسلحة والذخيرة 4","role":"Weapon Shop 04","kind":"weapon","asset":"external/cc0_mint/buildings/city-block-corner-building.glb","position":Vector3(2310,0,2310),"scale":0.50},
		{"id":"clothing_shop_04","name":"متجر الملابس 4","role":"Clothing Store 04","kind":"clothing","asset":"external/cc0_mint/buildings/restaurant-building.glb","position":Vector3(2310,0,-2690),"scale":0.46},
		{"id":"barber_shop_01","name":"صالون الحلاقة الفاخر","role":"Barber Shop","kind":"barber","asset":"external/cc0_buildings/corner_cafe_building.glb","position":Vector3(190,0,-190),"scale":0.44},
		{"id":"beauty_clinic_01","name":"عيادة التجميل","role":"Beauty Clinic","kind":"beauty_clinic","asset":"external/cc0_mint/buildings/hotel-building.glb","position":Vector3(180,0,-1362),"scale":0.42},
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
	var zones: Array[Dictionary] = [
		{"id":"mountain","name":"استيلاء الجبل","center":Vector3(-3500.0, 0.0, -2700.0),
			"radius":45.0,"combat_diameter":250.0,"height":45.0,"interval":2.0,
			"bonus_streets":3,"bonus_rate":1.0,"reward":{"cash":15000,"influence":5,
			"shop_seconds":1800,"buff_id":"weapon_power","buff_percent":10,"buff_seconds":1200}},
		{"id":"city","name":"استيلاء المدينة","center":Vector3(0.0, 0.0, 0.0),
			"radius":37.5,"combat_diameter":180.0,"height":0.0,"interval":1.5,
			"bonus_streets":3,"bonus_rate":1.2,"control_ids":["city_street_01","city_street_02","city_street_03"],"reward":{"cash":10000,"influence":3,
			"shop_discount_percent":10,"shop_seconds":3600,"mission_seconds":1800}},
		{"id":"port","name":"استيلاء الميناء","center":Vector3(-4200.0, 0.0, 0.0),
			"radius":50.0,"combat_diameter":300.0,"height":0.0,"interval":1.0,
			"bonus_streets":3,"bonus_rate":1.3,"control_ids":["port_lane_01","port_lane_02","port_lane_03"],"reward":{"cash":20000,"influence":7,
			"trade_seconds":3600,"movement_percent":15,"buff_seconds":1200}}
	]
	for config in zones:
		var zone_id := str(config["id"])
		var center: Vector3 = config["center"] as Vector3
		if zone_id == "mountain":
			_create_capture_mountain_environment(center, float(config["height"]))
		elif zone_id == "city":
			_create_capture_city_environment(center)
		elif zone_id == "port":
			_create_capture_port_environment(center)
		var area := Area3D.new()
		area.name = "CaptureZone_" + zone_id.capitalize()
		area.position = center + Vector3(0.0, float(config["height"]), 0.0)
		area.monitoring = true
		area.monitorable = true
		area.add_to_group("onestate_capture_points")
		area.add_to_group("public_capture_points")
		area.add_to_group("world_control_points")
		area.add_to_group("wise_city_capture_zones")
		area.set_meta("capture_system", "public_faction_capture")
		area.set_meta("territory_system", "independent_from_gang_territories")
		area.set_meta("owner_display_policy", "government_generic_gang_named")
		area.set_meta("reward_policy", "government_participants_only_gang_all_members")
		area.set_meta("fixed_world_location", true)
		area.set_meta("open_to_all_eligible_factions", true)
		area.set_meta("control_point_id", "onestate_capture_" + zone_id)
		area.set_meta("capture_zone_id", zone_id)
		area.set_meta("control_point_name", str(config["name"]))
		area.set_meta("capture_mode", "onestate_style_faction_control")
		area.set_meta("capture_authority", "server_authoritative")
		area.set_meta("combat_policy", "pvp_when_contested")
		area.set_meta("combat_state_authority", "server_required")
		area.set_meta("capture_radius_m", float(config["radius"]))
		area.set_meta("capture_diameter_m", float(config["radius"]) * 2.0)
		area.set_meta("combat_envelope_diameter_m", float(config["combat_diameter"]))
		area.set_meta("capture_interval_seconds", float(config["interval"]))
		area.set_meta("capture_rate_percent", 1.0)
		area.set_meta("capture_decay_percent", 1.0)
		area.set_meta("capture_decay_interval_seconds", 3.0)
		area.set_meta("bonus_control_points_required", int(config["bonus_streets"]))
		area.set_meta("bonus_capture_rate_multiplier", float(config["bonus_rate"]))
		area.set_meta("reward_config", (config["reward"] as Dictionary).duplicate(true))
		var shape := CollisionShape3D.new()
		shape.name = "CaptureCylinder"
		var cylinder := CylinderShape3D.new()
		cylinder.radius = float(config["radius"])
		cylinder.height = 24.0 if zone_id != "mountain" else 34.0
		shape.shape = cylinder
		area.add_child(shape)
		add_child(area)
		_create_capture_zone_boundary(area, zone_id, float(config["radius"]), float(config["combat_diameter"]) * 0.5)
		var public_marker := MeshInstance3D.new()
		public_marker.name = "OneStateCaptureMarker_" + str(area.get_meta("control_point_id"))
		public_marker.position = center + Vector3(0.0, 0.22, 0.0)
		var public_ring := TorusMesh.new()
		public_ring.inner_radius = 84.2
		public_ring.outer_radius = 85.0
		public_ring.rings = 8
		public_ring.ring_segments = 128
		public_marker.mesh = public_ring
		public_marker.material_override = _colored_material(Color("#D4AF37"), 0.16, 0.36)
		var public_ring_material := public_marker.material_override as StandardMaterial3D
		public_ring_material.emission_enabled = true
		public_ring_material.emission = Color("#9b742b")
		add_child(public_marker)
		var label := Label3D.new()
		label.name = "CaptureZoneLabel_" + zone_id
		label.text = str(config["name"])
		label.position = center + Vector3(0.0, float(config["height"]) + 5.0, 0.0)
		label.font_size = 28
		label.outline_size = 6
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.modulate = Color("#f5d78d")
		label.add_to_group("wise_city_capture_zone_labels")
		label.set_meta("capture_zone_id", zone_id)
		label.set_meta("base_label", str(config["name"]))
		add_child(label)
		var service := get_node_or_null("/root/CaptureControlService")
		if service != null and service.has_method("register_zone"):
			service.call("register_zone", config)
		if service != null and service.has_method("bind_zone_area"):
			service.call("bind_zone_area", area, zone_id)


## Separate gang influence nodes, distributed around gang districts.
## They are not public capture circles and never move the mountain/city/port capture points.
func _create_gang_influence_points() -> void:
	var points: Array[Dictionary] = [
		{"id":"market_district","name":"نفوذ السوق","position":Vector3(700.0, 0.0, 650.0)},
		{"id":"industrial_zone","name":"نفوذ المنطقة الصناعية","position":Vector3(-2600.0, 0.0, 900.0)},
		{"id":"old_town","name":"نفوذ المدينة القديمة","position":Vector3(-900.0, 0.0, 1500.0)},
		{"id":"harbor","name":"نفوذ الواجهة البحرية","position":Vector3(-5000.0, 0.0, 800.0)},
		{"id":"harbor_warehouse","name":"نفوذ المستودعات","position":Vector3(-4900.0, 0.0, -700.0)},
		{"id":"hillside_outpost","name":"نفوذ المرتفعات","position":Vector3(-2500.0, 0.0, -1800.0)},
		{"id":"north_residential","name":"نفوذ الأحياء الشمالية","position":Vector3(1100.0, 0.0, -1600.0)},
		{"id":"south_plaza","name":"نفوذ الساحة الجنوبية","position":Vector3(1600.0, 0.0, 2800.0)}
	]
	for point in points:
		var marker := Node3D.new()
		marker.name = "GangInfluence_" + str(point["id"])
		marker.position = point["position"]
		marker.add_to_group("gang_influence_points")
		marker.set_meta("territory_key", str(point["id"]))
		marker.set_meta("territory_system", "gang_influence_only")
		marker.set_meta("public_capture_point", false)
		marker.set_meta("interaction_radius_m", 120.0)
		var ring := MeshInstance3D.new()
		ring.name = "GangInfluenceRing"
		var torus := TorusMesh.new()
		torus.inner_radius = 5.2
		torus.outer_radius = 5.8
		ring.mesh = torus
		var material := StandardMaterial3D.new()
		material.albedo_color = Color("#b88b42")
		material.emission_enabled = true
		material.emission = Color("#8c642d")
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		ring.material_override = material
		ring.position.y = 0.12
		marker.add_child(ring)
		var label := Label3D.new()
		label.name = "GangInfluenceLabel"
		label.text = str(point["name"])
		label.position.y = 2.4
		label.font_size = 18
		label.outline_size = 5
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.modulate = Color("#e2c27a")
		marker.add_child(label)
		add_child(marker)
		var influence_zone := INTERACTION_ZONE_CATALOG.make_custom_zone(
			self, "GangInfluenceInteraction_" + str(point["id"]),
			"نفوذ العصابة • " + str(point["name"]), "gang_influence_site",
			Color("#D4AF37"), "", 1, "", marker.global_position,
			{"territory_key":str(point["id"])}, "G")
		if is_instance_valid(influence_zone):
			influence_zone.set("detection_radius", 4.0)
			influence_zone.set("zone_id", StringName("gang_influence_" + str(point["id"])))


func _create_gang_activity_sites() -> void:
	# Three PvE activity sites are deliberately separate from the fixed public
	# capture circles (mountain, city and port) and from gang influence points.
	var sites: Array[Dictionary] = [
		{"key":"industrial_complex","name":"المجمع الصناعي","position":Vector3(-2600.0,0.0,900.0),"size":Vector2(180.0,140.0),"difficulty":"hard"},
		{"key":"smuggling_route","name":"مسار التهريب الساحلي","position":Vector3(-3400.0,0.0,2400.0),"size":Vector2(130.0,110.0),"difficulty":"dangerous"},
		{"key":"resource_yard","name":"ساحة الموارد","position":Vector3(1800.0,0.0,-1800.0),"size":Vector2(160.0,120.0),"difficulty":"easy"}
	]
	for site in sites:
		var center: Vector3 = site["position"]
		var key := str(site["key"])
		_ground_patch("GangActivityGround_" + key, center + Vector3(0.0,-0.045,0.0), site["size"], CONCRETE)
		var root := Node3D.new()
		root.name = "GangActivitySite_" + key
		root.position = center
		root.add_to_group("wise_city_gang_activity_sites")
		root.set_meta("site_key", key)
		root.set_meta("difficulty", str(site["difficulty"]))
		root.set_meta("public_capture_point", false)
		root.set_meta("gang_influence_point", false)
		add_child(root)
		# Distinct silhouettes and props make each site readable from the road.
		match key:
			"industrial_complex":
				_add_oriented_box(METAL, center + Vector3(-24.0,8.0,-16.0), Vector3(58.0,16.0,34.0), 0.0)
				_add_oriented_box(ROOF, center + Vector3(-24.0,16.2,-16.0), Vector3(61.0,1.0,37.0), 0.0)
				_add_oriented_box(METAL, center + Vector3(34.0,6.0,22.0), Vector3(38.0,12.0,24.0), 0.12)
				for silo in range(3):
					_add_cylinder_visual(METAL, center + Vector3(48.0 + float(silo)*13.0,0.0,-34.0), 5.0, 17.0, 20, 4.2)
				for fence_x in [-78.0,78.0]:
					_add_oriented_box(METAL, center + Vector3(fence_x,1.4,0.0), Vector3(0.35,2.8,112.0), 0.0)
				for crate in range(8):
					var x := -55.0 + float(crate % 4) * 24.0
					var z := 40.0 + float(crate / 4) * 13.0
					_add_box("container_526f80", center + Vector3(x,1.6,z), Vector3(18.0,3.2,10.0))
			"smuggling_route":
				_add_oriented_box(METAL, center + Vector3(-18.0,5.0,-12.0), Vector3(44.0,10.0,24.0), -0.18)
				_add_oriented_box("container_526f80", center + Vector3(26.0,2.7,18.0), Vector3(24.0,5.4,10.0), 0.22)
				_add_oriented_box("container_526f80", center + Vector3(48.0,2.7,18.0), Vector3(20.0,5.4,10.0), 0.22)
				_add_cylinder_visual(METAL, center + Vector3(-55.0,0.0,-28.0), 0.65, 19.0, 12, 0.45)
				_add_oriented_box(METAL, center + Vector3(-43.0,18.5,-28.0), Vector3(24.0,0.6,0.7), 0.0)
				_add_oriented_box(METAL, center + Vector3(-32.0,9.0,-28.0), Vector3(0.6,18.0,0.6), 0.0)
				_add_oriented_box(METAL, center + Vector3(-54.0,9.0,-28.0), Vector3(0.6,18.0,0.6), 0.0)
			"resource_yard":
				for pile in range(7):
					var px := -48.0 + float(pile % 4) * 28.0
					var pz := -26.0 + float(pile / 4) * 42.0
					_add_sphere_visual(STONE, center + Vector3(px,2.8,pz), Vector3(8.0,3.8,6.0))
				_add_oriented_box(METAL, center + Vector3(42.0,4.0,-22.0), Vector3(42.0,8.0,5.0), -0.22)
				_add_oriented_box(ROOF, center + Vector3(42.0,8.2,-22.0), Vector3(44.0,0.6,7.0), -0.22)
				_add_cylinder_visual(METAL, center + Vector3(-62.0,0.0,32.0), 4.0, 10.0, 16, 3.0)
		var sign := Label3D.new()
		sign.name = "GangActivitySign_" + key
		sign.text = str(site["name"]) + "\\nنشاط عصابات • " + str(site["difficulty"])
		sign.position = center + Vector3(0.0,5.0,-54.0)
		sign.font_size = 24
		sign.outline_size = 5
		sign.modulate = Color("#D4AF37")
		sign.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		add_child(sign)
		var zone := INTERACTION_ZONE_CATALOG.make_custom_zone(self,
			"GangActivity_" + key, "نشاط العصابات • " + str(site["name"]),
			"gang_activity_site", Color("#D4AF37"), "", 1, "",
			center + Vector3(0.0,0.1,0.0), {"site_key":key}, "G")
		if is_instance_valid(zone):
			zone.set("detection_radius", 5.0)
		if key == "smuggling_route":
			# The NPC anchor is spawned by main.gd; this is only its interaction marker.
			var buyer_position := center + Vector3(0.0,0.0,5.0)
			var buyer_zone := INTERACTION_ZONE_CATALOG.make_custom_zone(self,
				"GangRawDiamondBuyer", "تاجر الألماس الخام", "gang_diamond_sale",
				Color("#D4AF37"), "", 1, "", buyer_position,
				{"site_key":"smuggling_route"}, "D")
			if is_instance_valid(buyer_zone):
				buyer_zone.set("detection_radius", 4.0)


func _create_capture_zone_boundary(area: Area3D, zone_id: String, radius: float, outer_radius: float) -> void:
	var boundary := Node3D.new()
	boundary.name = "CaptureCircleBoundary_" + zone_id
	boundary.add_to_group("wise_city_capture_zone_boundaries")
	boundary.set_meta("boundary_shape", "circle")
	boundary.set_meta("capture_zone_id", zone_id)
	boundary.set_meta("radius_m", radius)
	boundary.set_meta("outer_combat_radius_m", outer_radius)
	area.add_child(boundary)
	var ring := MeshInstance3D.new()
	ring.name = "CaptureRadiusRing"
	var torus := TorusMesh.new()
	torus.inner_radius = radius - 0.65
	torus.outer_radius = radius
	torus.rings = 8
	torus.ring_segments = 96
	ring.mesh = torus
	ring.position.y = 0.18
	ring.material_override = _colored_material(Color("#e3b64c"), 0.18, 0.32)
	var ring_material := ring.material_override as StandardMaterial3D
	ring_material.emission_enabled = true
	ring_material.emission = Color("#c28b28")
	boundary.add_child(ring)
	var outer := MeshInstance3D.new()
	outer.name = "CombatEnvelopeGuide"
	var outer_torus := TorusMesh.new()
	outer_torus.inner_radius = outer_radius - 0.24
	outer_torus.outer_radius = outer_radius
	outer_torus.rings = 4
	outer_torus.ring_segments = 128
	outer.mesh = outer_torus
	outer.position.y = 45.0 * (132.0 - outer_radius) / (132.0 - 45.0) - 45.0 if zone_id == "mountain" else 0.12
	outer.material_override = _colored_material(Color("#b6a078"), 0.05, 0.75)
	outer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	boundary.add_child(outer)


func _add_capture_static_box(parent: Node3D, object_name: String, local_position: Vector3,
		size: Vector3, material: Material, collision_enabled: bool = true) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.name = object_name
	body.position = local_position
	var visual := MeshInstance3D.new()
	visual.name = "VisibleGeometry"
	var box_mesh := BoxMesh.new()
	box_mesh.size = size
	visual.mesh = box_mesh
	visual.material_override = material
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	body.add_child(visual)
	if collision_enabled:
		var collision := CollisionShape3D.new()
		collision.name = "CoverCollision"
		var box_shape := BoxShape3D.new()
		box_shape.size = size
		collision.shape = box_shape
		body.add_child(collision)
	parent.add_child(body)
	return body


func _add_capture_rock(parent: Node3D, object_name: String, local_position: Vector3,
		radius: float, height: float, large_cover: bool) -> void:
	var body := StaticBody3D.new()
	body.name = object_name
	body.position = local_position
	body.add_to_group("wise_city_capture_cover")
	body.add_to_group("wise_city_capture_mountain_cover")
	body.set_meta("cover_class", "primary" if large_cover else "secondary")
	var visual := MeshInstance3D.new()
	visual.name = "RockMesh"
	var sphere := SphereMesh.new()
	sphere.radius = radius
	sphere.height = height
	sphere.radial_segments = 12
	sphere.rings = 6
	visual.mesh = sphere
	visual.scale = Vector3(1.0, 0.82, 1.12)
	visual.material_override = _get_material(STONE)
	visual.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	body.add_child(visual)
	var collision := CollisionShape3D.new()
	var shape := SphereShape3D.new()
	shape.radius = radius
	collision.shape = shape
	body.add_child(collision)
	parent.add_child(body)


func _create_capture_mountain_environment(center: Vector3, mountain_height: float) -> void:
	var hill := StaticBody3D.new()
	hill.name = "MountainCaptureHill"
	hill.position = center
	hill.add_to_group("wise_city_capture_mountain_terrain")
	hill.set_meta("height_m", mountain_height)
	hill.set_meta("base_diameter_m", 264.0)
	var hill_mesh := MeshInstance3D.new()
	hill_mesh.name = "RockyMountainDome"
	var hill_cone := CylinderMesh.new()
	hill_cone.top_radius = 45.0
	hill_cone.bottom_radius = 132.0
	hill_cone.height = mountain_height
	hill_cone.radial_segments = 48
	hill_mesh.mesh = hill_cone
	hill_mesh.position.y = mountain_height * 0.5
	hill_mesh.material_override = _get_material(STONE)
	hill_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	hill.add_child(hill_mesh)
	var hill_collision := CollisionShape3D.new()
	var hill_shape := ConcavePolygonShape3D.new()
	hill_shape.set_faces(hill_cone.get_faces())
	hill_collision.shape = hill_shape
	hill_collision.position.y = mountain_height * 0.5
	hill.add_child(hill_collision)
	add_child(hill)
	# Three distinct ascent routes: broad switchback, narrow service stair and rocky scramble.
	for route_index in range(3):
		for step_index in range(10):
			var t := float(step_index + 1) / 10.0
			var angle: float = [-PI * 0.5, 0.15, PI * 0.78][route_index]
			var radius := lerpf(130.0, 48.0, t)
			var surface_y := mountain_height * (132.0 - radius) / (132.0 - 45.0)
			var pos := Vector3(cos(angle) * radius, surface_y + 0.06, sin(angle) * radius)
			var step_size := Vector3(8.0, 0.12, 4.2) if route_index == 0 else Vector3(3.8, 0.12, 2.8)
			var stair := _add_capture_static_box(hill, "MountainAscent_%d_Step_%02d" % [route_index + 1, step_index + 1],
				pos, step_size, _get_material(CONCRETE))
			stair.add_to_group("wise_city_capture_mountain_routes")
			stair.set_meta("ascent_route", ["main_wide","secondary_narrow","rock_scramble"][route_index])
			if route_index == 2:
				stair.set_meta("surface_style", "rough_rock_step")
	# Eight primary and twelve secondary rock-cover positions around the summit.
	for i in range(8):
		var angle := TAU * float(i) / 8.0
		var rock_radius := 31.0
		var surface_y := mountain_height
		var pos := Vector3(cos(angle) * rock_radius, surface_y + 1.0, sin(angle) * rock_radius)
		_add_capture_rock(hill, "MountainPrimaryCover_%02d" % (i + 1), pos, 3.8, 5.8, true)
	for i in range(12):
		var angle := TAU * float(i) / 12.0 + 0.18
		var rock_radius := 39.0
		var surface_y := mountain_height * sqrt(maxf(0.0, 1.0 - (rock_radius * rock_radius) / (132.0 * 132.0)))
		var pos := Vector3(cos(angle) * rock_radius, surface_y + 0.55, sin(angle) * rock_radius)
		_add_capture_rock(hill, "MountainSecondaryCover_%02d" % (i + 1), pos, 1.8, 2.7, false)
	var tower := Node3D.new()
	tower.name = "MountainCaptureWoodenWatchtower"
	var tower_radius := Vector2(13.0, 9.0).length()
	var tower_surface_y := mountain_height
	tower.position = Vector3(-13.0, tower_surface_y, 9.0)
	tower.add_to_group("wise_city_capture_landmarks")
	tower.add_to_group("wise_city_capture_watchtowers")
	tower.set_meta("tower_height_m", 6.0)
	hill.add_child(tower)
	_add_capture_static_box(tower, "WoodenTowerDeck", Vector3(0, 3.2, 0), Vector3(4.2, 0.3, 4.2), _colored_material(Color("#76583f"), 0.92, 0.0))
	for x in [-1.8, 1.8]:
		for z in [-1.8, 1.8]:
			_add_capture_static_box(tower, "WoodenTowerPost", Vector3(x, 1.6, z), Vector3(0.22, 3.2, 0.22), _colored_material(Color("#76583f"), 0.92, 0.0))
	_add_capture_static_box(tower, "WoodenTowerRoof", Vector3(0, 6.0, 0), Vector3(5.0, 0.25, 5.0), _colored_material(Color("#76583f"), 0.92, 0.0))
	var tent := _add_capture_static_box(hill, "AbandonedMountainTent",
		Vector3(18.0, mountain_height + 1.2, -13.0), Vector3(5.0, 2.4, 3.8), _colored_material(Color("#4d5941"), 0.9, 0.1), false)
	tent.add_to_group("wise_city_capture_landmarks")
	tent.add_to_group("wise_city_capture_abandoned_tents")
	var sniper := _add_capture_static_box(hill, "MountainSniperOverlook",
		Vector3(0.0, mountain_height + 0.3, -35.0), Vector3(10.0, 0.6, 7.0), _get_material(METAL))
	sniper.add_to_group("wise_city_capture_landmarks")
	sniper.add_to_group("wise_city_capture_sniper_spots")
	sniper.set_meta("position_role", "high_sniper_spot")
	var crate := Area3D.new()
	crate.name = "MountainAmmunitionSupplyCrate"
	crate.position = Vector3(9.0, mountain_height + 0.5, 18.0)
	crate.monitoring = true
	crate.add_to_group("wise_city_capture_supply_crates")
	crate.set_meta("crate_id", "mountain_ammo_crate_01")
	crate.set_meta("respawn_seconds", 300.0)
	crate.set_meta("authority", "server_required")
	var crate_visual := MeshInstance3D.new()
	var crate_mesh := BoxMesh.new()
	crate_mesh.size = Vector3(1.5, 1.0, 1.1)
	crate_visual.mesh = crate_mesh
	crate_visual.material_override = _colored_material(Color("#76583f"), 0.92, 0.0)
	crate.add_child(crate_visual)
	var crate_collision := CollisionShape3D.new()
	var crate_shape := BoxShape3D.new()
	crate_shape.size = Vector3(2.0, 2.0, 2.0)
	crate_collision.shape = crate_shape
	crate.add_child(crate_collision)
	hill.add_child(crate)
	var service := get_node_or_null("/root/CaptureControlService")
	if service != null and service.has_method("register_supply_crate"):
		service.call("register_supply_crate", "mountain_ammo_crate_01", crate, 300.0)


func _create_capture_wrecked_vehicle(parent: Node3D, index: int, local_position: Vector3, yaw: float) -> void:
	var wreck := StaticBody3D.new()
	wreck.name = "CityWreckedVehicle_%02d" % index
	wreck.position = local_position
	wreck.rotation.y = yaw
	wreck.add_to_group("wise_city_capture_wrecked_vehicles")
	wreck.add_to_group("wise_city_capture_cover")
	wreck.add_to_group("wise_city_capture_city_cover")
	wreck.set_meta("vehicle_state", "wrecked_static_cover")
	parent.add_child(wreck)
	var vehicle_collision := CollisionShape3D.new()
	vehicle_collision.name = "VehicleCollision"
	var vehicle_box := BoxShape3D.new()
	vehicle_box.size = Vector3(5.2, 1.6, 2.5)
	vehicle_collision.shape = vehicle_box
	vehicle_collision.position.y = 0.8
	wreck.add_child(vehicle_collision)
	var model_ids := ["compact_sedan", "family_suv", "delivery_van", "offroad_4x4",
		"taxi_sedan", "police_sedan", "sport_coupe", "family_sedan"]
	var paint_colors := ["#55483f", "#6b5143", "#485052", "#625a4d",
		"#554b38", "#4a5055", "#493d38", "#55514b"]
	if VEHICLE_VISUAL_FACTORY.apply_model(wreck, model_ids[(index - 1) % model_ids.size()],
			paint_colors[(index - 1) % paint_colors.size()]):
		return
	var rust := _colored_material(Color("#68483b"), 0.86, 0.28)
	var dark_rust := _colored_material(Color("#392f2c"), 0.94, 0.12)
	_add_capture_static_box(wreck, "BurnedVehicleChassis", Vector3(0.0, 0.78, 0.0),
		Vector3(5.2, 0.92, 2.45), rust)
	_add_capture_static_box(wreck, "DamagedPassengerCabin", Vector3(-0.25, 1.48, 0.0),
		Vector3(2.75, 0.72, 2.0), dark_rust)
	_add_capture_static_box(wreck, "BentFrontHood", Vector3(1.72, 1.18, 0.0),
		Vector3(1.35, 0.18, 2.15), rust)
	for x in [-1.72, 1.72]:
		for z in [-1.28, 1.28]:
			var wheel := StaticBody3D.new()
			wheel.name = "BurnedWheel"
			wheel.position = Vector3(x, 0.62, z)
			var wheel_mesh := MeshInstance3D.new()
			var tire := CylinderMesh.new()
			tire.top_radius = 0.62
			tire.bottom_radius = 0.62
			tire.height = 0.34
			tire.radial_segments = 12
			wheel_mesh.mesh = tire
			wheel_mesh.rotation.x = PI * 0.5
			wheel_mesh.material_override = _colored_material(Color("#1d2022"), 0.98, 0.0)
			wheel.add_child(wheel_mesh)
			var wheel_collision := CollisionShape3D.new()
			var wheel_shape := CylinderShape3D.new()
			wheel_shape.radius = 0.62
			wheel_shape.height = 0.34
			wheel_collision.shape = wheel_shape
			wheel_collision.rotation.x = PI * 0.5
			wheel.add_child(wheel_collision)
			wreck.add_child(wheel)
	var broken_glass := MeshInstance3D.new()
	broken_glass.name = "BrokenWindshield"
	var glass_mesh := BoxMesh.new()
	glass_mesh.size = Vector3(0.08, 0.62, 1.75)
	broken_glass.mesh = glass_mesh
	broken_glass.position = Vector3(0.42, 1.52, -0.02)
	broken_glass.rotation.z = -0.12
	broken_glass.material_override = _colored_material(Color("#293c42"), 0.2, 0.22)
	wreck.add_child(broken_glass)


func _create_capture_city_environment(center: Vector3) -> void:
	var district := Node3D.new()
	district.name = "CityCaptureUrbanCombatSet"
	district.position = center
	district.add_to_group("wise_city_capture_city_environment")
	add_child(district)
	# Three climbable two-storey structures; stair flights lead to connected roof-jump points.
	for i in range(3):
		var building := Node3D.new()
		building.name = "CityCaptureClimbableBuilding_%02d" % (i + 1)
		building.position = Vector3([-28.0, 0.0, 28.0][i], 0.0, [-12.0, 26.0, -10.0][i])
		building.add_to_group("wise_city_capture_climbable_buildings")
		building.set_meta("storeys", 2)
		building.set_meta("building_height_m", 7.2)
		district.add_child(building)
		_add_capture_static_box(building, "TwoStoreyBuildingShell", Vector3(0, 3.6, 0),
			Vector3(18.0, 7.2, 14.0), _get_material("concrete"), true)
		_add_capture_static_box(building, "AccessibleRoofDeck", Vector3(0, 7.35, 0),
			Vector3(18.5, 0.3, 14.5), _get_material(ROOF), false)
		for step_index in range(9):
			_add_capture_static_box(building, "ExternalRoofStair_%02d" % step_index,
				Vector3(-11.0 + float(step_index) * 1.25, 0.38 + float(step_index) * 0.78, 5.0),
				Vector3(3.2, 0.45, 2.4), _get_material(CONCRETE))
	# A low rooftop bridge links the second and third roofs as a deliberate jump route.
	var roof_jump := _add_capture_static_box(district, "CityRooftopJumpBridge",
		Vector3(0.0, 7.55, -11.0), Vector3(40.0, 0.35, 2.2), _get_material(METAL), true)
	roof_jump.add_to_group("wise_city_capture_landmarks")
	roof_jump.set_meta("jump_link", "building_01_to_building_03")
	# Eight wrecked vehicles: simple damaged silhouettes with physical cover collision.
	for i in range(8):
		var angle := TAU * float(i) / 8.0
		var pos := Vector3(cos(angle) * 51.0, 0.0, sin(angle) * 51.0)
		_create_capture_wrecked_vehicle(district, i + 1, pos, angle)
	# Six roadblocks plus twelve smaller secondary cover points.
	for i in range(6):
		var angle := TAU * float(i) / 6.0
		var pos := Vector3(cos(angle) * 34.0, 0.0, sin(angle) * 34.0)
		var barrier := _add_capture_static_box(district, "CityRoadBarrier_%02d" % (i + 1), pos,
			Vector3(5.0, 1.2, 0.8), _colored_material(Color("#d0a044"), 0.78, 0.12))
		barrier.add_to_group("wise_city_capture_city_barriers")
		barrier.add_to_group("wise_city_capture_cover")
		barrier.add_to_group("wise_city_capture_city_cover")
	for i in range(12):
		var angle := TAU * float(i) / 12.0
		var pos := Vector3(cos(angle) * 61.0, 0.0, sin(angle) * 61.0)
		var cover := _add_capture_static_box(district, "CitySecondaryCover_%02d" % (i + 1),
			pos, Vector3(1.5, 1.1, 1.5), _get_material(CONCRETE))
		cover.set_meta("cover_class", "secondary")
		cover.add_to_group("wise_city_capture_cover")
		cover.add_to_group("wise_city_capture_city_cover")
	var tavern := _add_capture_static_box(district, "CityCaptureCornerTavern",
		Vector3(0.0, 1.8, -59.0), Vector3(12.0, 3.6, 8.0), _colored_material(Color("#4a3430"), 0.92, 0.0), false)
	tavern.add_to_group("wise_city_capture_landmarks")
	tavern.add_to_group("wise_city_capture_taverns")
	var alley := _add_capture_static_box(district, "CityNarrowRearAlleyMarker",
		Vector3(0.0, 0.1, 42.0), Vector3(2.8, 0.2, 18.0), _get_material(ASPHALT), false)
	alley.add_to_group("wise_city_capture_landmarks")
	alley.add_to_group("wise_city_capture_narrow_alleys")
	alley.set_meta("passage_width_m", 2.8)
	for street_index in range(3):
		var street := Area3D.new()
		street.name = "CityCaptureMainStreet_%02d" % (street_index + 1)
		street.position = Vector3(-55.0 + float(street_index) * 55.0, 1.5, 0.0)
		street.add_to_group("wise_city_capture_control_streets")
		street.set_meta("capture_zone_id", "city")
		street.set_meta("street_id", "city_street_%02d" % (street_index + 1))
		street.set_meta("authority", "server_required")
		var street_shape := CollisionShape3D.new()
		var street_box := BoxShape3D.new()
		street_box.size = Vector3(10.0, 3.0, 90.0)
		street_shape.shape = street_box
		street.add_child(street_shape)
		district.add_child(street)


func _create_capture_port_environment(center: Vector3) -> void:
	var port := Node3D.new()
	port.name = "PortCaptureContainerYard"
	port.position = center
	port.add_to_group("wise_city_capture_port_environment")
	add_child(port)
	# 45 climbable freight containers in nine columns and five rows.
	for row in range(5):
		for column in range(9):
			var index := row * 9 + column + 1
			var pos := Vector3(-64.0 + float(column) * 16.0, 3.0, -38.0 + float(row) * 18.0)
			var container := _add_capture_static_box(port, "PortFreightContainer_%02d" % index,
				pos, Vector3(12.0, 6.0, 2.6), _colored_material(Color("#315a70"), 0.82, 0.25))
			container.add_to_group("wise_city_capture_port_containers")
			container.add_to_group("wise_city_capture_cover")
			container.set_meta("climbable_surface", true)
			container.set_meta("container_index", index)
			# Ladder rungs at selected columns provide deliberate access to container tops.
			if column in [1, 4, 7] and row in [0, 2, 4]:
				for rung in range(8):
					_add_capture_static_box(container, "ContainerLadderRung_%02d" % rung,
						Vector3(0.0, -2.65 + float(rung) * 0.72, 1.38),
						Vector3(0.65, 0.12, 0.12), _get_material(METAL))
	# Three narrow cargo lanes are separately represented for server-side lane-control checks.
	for lane_index in range(3):
		var lane := Area3D.new()
		lane.name = "PortNarrowCargoLane_%02d" % (lane_index + 1)
		lane.position = Vector3(-48.0 + float(lane_index) * 48.0, 1.5, 0.0)
		lane.add_to_group("wise_city_capture_control_lanes")
		lane.set_meta("capture_zone_id", "port")
		lane.set_meta("lane_id", "port_lane_%02d" % (lane_index + 1))
		lane.set_meta("authority", "server_required")
		var lane_shape := CollisionShape3D.new()
		var lane_box := BoxShape3D.new()
		lane_box.size = Vector3(3.0, 3.0, 80.0)
		lane_shape.shape = lane_box
		lane.add_child(lane_shape)
		port.add_child(lane)
	# Twenty-metre gantry crane, two heavy trucks and timber cargo stacks.
	var crane := Node3D.new()
	crane.name = "PortGantryCrane20m"
	crane.position = Vector3(0.0, 0.0, -66.0)
	crane.add_to_group("wise_city_capture_landmarks")
	crane.add_to_group("wise_city_capture_port_cranes")
	crane.set_meta("height_m", 20.0)
	port.add_child(crane)
	for x in [-8.0, 8.0]:
		_add_capture_static_box(crane, "CraneLeg", Vector3(x, 10.0, 0.0),
			Vector3(0.8, 20.0, 0.8), _get_material(METAL))
	_add_capture_static_box(crane, "CraneTopBeam", Vector3(0.0, 19.6, 0.0),
		Vector3(18.0, 0.8, 1.2), _get_material(METAL))
	for i in range(2):
		var truck := _add_capture_static_box(port, "PortHeavyTruck_%02d" % (i + 1),
			Vector3(-32.0 + float(i) * 64.0, 1.4, 62.0), Vector3(10.0, 2.8, 3.4),
			_colored_material(Color("#68483b"), 0.86, 0.28))
		truck.add_to_group("wise_city_capture_heavy_trucks")
	for i in range(12):
		_add_capture_static_box(port, "PortWoodenCargoCrate_%02d" % (i + 1),
			Vector3(-22.0 + float(i % 4) * 14.0, 1.0, 48.0 + float(floori(float(i) / 4.0)) * 5.0),
			Vector3(2.4, 2.0, 2.4), _colored_material(Color("#76583f"), 0.92, 0.0))
	var lookout := _add_capture_static_box(port, "PortContainerTopLookout",
		Vector3(0.0, 10.0, -8.0), Vector3(10.0, 0.5, 7.0), _get_material(METAL), true)
	lookout.add_to_group("wise_city_capture_landmarks")
	lookout.set_meta("position_role", "elevated_container_lookout")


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
	_create_commercial_entrance(landmark, venue_id)
	_create_commercial_parking(landmark, venue_id)
	return landmark


## Six marked customer spaces and a collision-backed forecourt beside each commercial venue.
## This is static parking infrastructure; vehicle ownership/slot reservation remains gameplay-owned.
func _create_commercial_parking(landmark: Node3D, venue_id: String) -> void:
	var parking := Node3D.new()
	parking.name = "CommercialParking_" + venue_id
	parking.add_to_group("wise_city_commercial_parking")
	parking.set_meta("venue_id", venue_id)
	parking.set_meta("parking_spaces", 6)
	parking.set_meta("parking_mode", "unreserved_static")
	add_child(parking)
	parking.global_position = landmark.global_position + Vector3(0.0, 0.0, 27.0)

	var asphalt := MeshInstance3D.new()
	asphalt.name = "CommercialParkingAsphalt"
	var asphalt_mesh := BoxMesh.new()
	asphalt_mesh.size = Vector3(25.0, 0.12, 19.0)
	asphalt.mesh = asphalt_mesh
	asphalt.position.y = -0.06
	asphalt.material_override = _colored_material(Color("#343a3e"), 0.06, 0.88)
	asphalt.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parking.add_child(asphalt)

	var parking_body := StaticBody3D.new()
	parking_body.name = "CommercialParkingCollision"
	parking_body.position.y = -0.08
	parking_body.collision_layer = 1
	parking_body.collision_mask = 0
	var parking_shape := CollisionShape3D.new()
	parking_shape.name = "ParkingSurfaceShape"
	var parking_box := BoxShape3D.new()
	parking_box.size = Vector3(25.0, 0.16, 19.0)
	parking_shape.shape = parking_box
	parking_body.add_child(parking_shape)
	parking.add_child(parking_body)

	var stripe_material := _colored_material(Color("#e7e1cf"), 0.04, 0.62)
	for slot_index in range(7):
		var stripe := MeshInstance3D.new()
		stripe.name = "ParkingBayDivider_%02d" % slot_index
		var stripe_mesh := BoxMesh.new()
		stripe_mesh.size = Vector3(0.11, 0.025, 6.2)
		stripe.mesh = stripe_mesh
		stripe.position = Vector3(-9.0 + float(slot_index) * 3.0, 0.012, -4.0)
		stripe.material_override = stripe_material
		stripe.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		parking.add_child(stripe)

	var end_line := MeshInstance3D.new()
	end_line.name = "ParkingBayEndLine"
	var end_mesh := BoxMesh.new()
	end_mesh.size = Vector3(18.0, 0.025, 0.11)
	end_line.mesh = end_mesh
	end_line.position = Vector3(0.0, 0.012, -7.1)
	end_line.material_override = stripe_material
	end_line.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parking.add_child(end_line)

	var curb_material := _colored_material(Color("#858b89"), 0.18, 0.72)
	for side in [-1.0, 1.0]:
		var curb := MeshInstance3D.new()
		curb.name = "ParkingEdgeKerb"
		var curb_mesh := BoxMesh.new()
		curb_mesh.size = Vector3(0.22, 0.18, 18.0)
		curb.mesh = curb_mesh
		curb.position = Vector3(side * 12.35, 0.04, 0.0)
		curb.material_override = curb_material
		curb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		parking.add_child(curb)

	for side in [-1.0, 1.0]:
		var bollard := MeshInstance3D.new()
		bollard.name = "ParkingEntranceBollard"
		var bollard_mesh := CylinderMesh.new()
		bollard_mesh.top_radius = 0.12
		bollard_mesh.bottom_radius = 0.16
		bollard_mesh.height = 0.85
		bollard.mesh = bollard_mesh
		bollard.position = Vector3(side * 11.0, 0.425, 8.0)
		bollard.material_override = _colored_material(Color("#b58a48"), 0.72, 0.3)
		bollard.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		parking.add_child(bollard)


## Authored access portal and queryable entry volume for each commercial building.
## The portal is visual/physical infrastructure; the actual interior transition remains server/gameplay-owned.
func _create_commercial_entrance(landmark: Node3D, venue_id: String) -> void:
	var portal := Node3D.new()
	portal.name = "CommercialEntrance_" + venue_id
	portal.add_to_group("wise_city_commercial_entrances")
	portal.set_meta("venue_id", venue_id)
	portal.set_meta("interaction_kind", "enter_commercial_venue")
	portal.set_meta("authority", "server_required")
	portal.set_meta("interior_transition", "not_connected")
	add_child(portal)
	portal.global_position = landmark.global_position + Vector3(0.0, 0.0, 7.0)

	var frame_material := _colored_material(Color("#b88b43"), 0.78, 0.28)
	var glass_material := _colored_material(Color("#172d38"), 0.42, 0.18)
	var threshold_material := _colored_material(Color("#e0b85e"), 0.32, 0.3)
	threshold_material.emission_enabled = true
	threshold_material.emission = Color("#8b6427")
	threshold_material.emission_energy_multiplier = 0.55

	for side in [-1.0, 1.0]:
		var pillar := MeshInstance3D.new()
		pillar.name = "BrushedGoldDoorJamb"
		var pillar_mesh := BoxMesh.new()
		pillar_mesh.size = Vector3(0.18, 2.9, 0.22)
		pillar.mesh = pillar_mesh
		pillar.position = Vector3(side * 1.18, 1.45, 0.0)
		pillar.material_override = frame_material
		pillar.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		portal.add_child(pillar)

	var header := MeshInstance3D.new()
	header.name = "GoldPortalHeader"
	var header_mesh := BoxMesh.new()
	header_mesh.size = Vector3(2.52, 0.18, 0.24)
	header.mesh = header_mesh
	header.position = Vector3(0.0, 2.88, 0.0)
	header.material_override = frame_material
	header.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	portal.add_child(header)

	var door := MeshInstance3D.new()
	door.name = "TintedGlassEntranceDoor"
	var door_mesh := BoxMesh.new()
	door_mesh.size = Vector3(2.12, 2.62, 0.075)
	door.mesh = door_mesh
	door.position = Vector3(0.0, 1.31, -0.08)
	door.material_override = glass_material
	door.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	portal.add_child(door)

	var threshold := MeshInstance3D.new()
	threshold.name = "IlluminatedEntranceThreshold"
	var threshold_mesh := BoxMesh.new()
	threshold_mesh.size = Vector3(2.42, 0.055, 0.72)
	threshold.mesh = threshold_mesh
	threshold.position = Vector3(0.0, 0.045, 0.22)
	threshold.material_override = threshold_material
	threshold.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	portal.add_child(threshold)

	var access_area := Area3D.new()
	access_area.name = "CommercialEntryInteractionArea"
	access_area.position = Vector3(0.0, 1.15, 1.15)
	access_area.monitoring = true
	access_area.monitorable = true
	access_area.collision_layer = 1 << 18
	access_area.collision_mask = 1
	access_area.add_to_group("wise_city_building_entry_areas")
	access_area.set_meta("venue_id", venue_id)
	access_area.set_meta("interaction_radius_m", 2.2)
	var access_shape := CollisionShape3D.new()
	access_shape.name = "PlayerAccessVolume"
	var access_box := BoxShape3D.new()
	access_box.size = Vector3(3.2, 2.5, 3.2)
	access_shape.shape = access_box
	access_area.add_child(access_shape)
	portal.add_child(access_area)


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


## Eight premium, licensed bus shelters placed on the actual arterial sidewalk corridors.
## This pass authors stop scenery and route identity only; vehicle dispatch/timetables remain a separate gameplay system.
func _create_public_transit_stops() -> void:
	var stop_placements: Array[Dictionary] = [
		{"id":"r1_01","route":"R1","route_name":"خط الواجهة البحرية","stop_name":"محطة الساحل الغربي","position":Vector3(-2250.0, 0.0, -1511.55),"yaw":0.0,"index":1},
		{"id":"r1_02","route":"R1","route_name":"خط الواجهة البحرية","stop_name":"محطة السوق القديم","position":Vector3(-750.0, 0.0, -1511.55),"yaw":0.0,"index":2},
		{"id":"r1_03","route":"R1","route_name":"خط الواجهة البحرية","stop_name":"محطة وسط المدينة","position":Vector3(750.0, 0.0, -1511.55),"yaw":0.0,"index":3},
		{"id":"r1_04","route":"R1","route_name":"خط الواجهة البحرية","stop_name":"محطة الحي الشرقي","position":Vector3(2250.0, 0.0, -1511.55),"yaw":0.0,"index":4},
		{"id":"r2_01","route":"R2","route_name":"خط الأحياء الشرقية","stop_name":"محطة المرتفعات","position":Vector3(1511.55, 0.0, -2250.0),"yaw":-PI * 0.5,"index":1},
		{"id":"r2_02","route":"R2","route_name":"خط الأحياء الشرقية","stop_name":"محطة الحي السكني","position":Vector3(1511.55, 0.0, -750.0),"yaw":-PI * 0.5,"index":2},
		{"id":"r2_03","route":"R2","route_name":"خط الأحياء الشرقية","stop_name":"محطة الحي الطبي","position":Vector3(1511.55, 0.0, 750.0),"yaw":-PI * 0.5,"index":3},
		{"id":"r2_04","route":"R2","route_name":"خط الأحياء الشرقية","stop_name":"محطة الجنوب الشرقي","position":Vector3(1511.55, 0.0, 2250.0),"yaw":-PI * 0.5,"index":4}
	]
	for placement in stop_placements:
		var stop := _add_costa_vista_prop(
			"models/props/bus_shelter.glb",
			placement["position"] as Vector3,
			2.8
		)
		if stop == null:
			push_warning("[WISE TRANSIT] Unable to load bus shelter: " + str(placement["id"]))
			continue
		stop.name = "TransitStop_" + str(placement["id"])
		stop.rotation.y = float(placement["yaw"])
		stop.add_to_group("wise_city_transit_stops")
		stop.set_meta("stop_id", str(placement["id"]))
		stop.set_meta("route_id", str(placement["route"]))
		stop.set_meta("route_name_ar", str(placement["route_name"]))
		stop.set_meta("stop_name_ar", str(placement["stop_name"]))
		stop.set_meta("stop_index", int(placement["index"]))
		stop.set_meta("road_offset_m", 11.55)
		stop.set_meta("stop_asset_style", "licensed_glass_and_steel_bus_shelter")
		stop.set_meta("service_state", "visual_stop_only")
		var board := MeshInstance3D.new()
		board.name = "TransitRouteBoard"
		var board_mesh := BoxMesh.new()
		board_mesh.size = Vector3(1.35, 0.72, 0.12)
		board.mesh = board_mesh
		board.position = Vector3(0.0, 2.18, 0.78)
		board.material_override = _colored_material(Color("#173a48"), 0.32, 0.34)
		board.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		stop.add_child(board)
		var label := Label3D.new()
		label.name = "TransitRouteBoardLabel"
		label.text = "WISE TRANSIT  •  " + str(placement["route"]) + "\n" + str(placement["stop_name"])
		label.font_size = 22
		label.pixel_size = 0.012
		label.outline_size = 4
		label.position = Vector3(0.0, 2.18, 0.855)
		label.modulate = Color("#fff3d8")
		label.billboard = BaseMaterial3D.BILLBOARD_DISABLED
		stop.add_child(label)
	print("[WISE TRANSIT] licensed bus shelters placed=", get_tree().get_nodes_in_group("wise_city_transit_stops").size())





## Licensed civic furniture in five public destinations.
func _create_district_public_realm() -> void:
	var districts: Array[Dictionary] = [
		{"id":"civic_square", "center":Vector3(175.0, 0.0, 95.0), "yaw":0.0},
		{"id":"medical_precinct", "center":Vector3(110.0, 0.0, -1450.0), "yaw":PI * 0.5},
		{"id":"police_precinct", "center":Vector3(-2700.0, 0.0, 2700.0), "yaw":-PI * 0.5},
		{"id":"harbor_prom", "center":Vector3(-4200.0, 0.0, 560.0), "yaw":PI},
		{"id":"amusement_entrance", "center":Vector3(1750.0, 0.0, 3900.0), "yaw":0.0}
	]
	var created := 0
	for district in districts:
		var center: Vector3 = district["center"]
		var yaw := float(district["yaw"])
		var placements: Array[Dictionary] = [
			{"asset":"models/props/bench_park.glb", "offset":Vector3(-8.0, 0.0, -3.0), "height":1.15},
			{"asset":"models/props/bench_park.glb", "offset":Vector3(8.0, 0.0, -3.0), "height":1.15},
			{"asset":"models/props/trash_bin.glb", "offset":Vector3(-11.0, 0.0, 6.0), "height":0.9},
			{"asset":"models/props/fire_hydrant.glb", "offset":Vector3(11.0, 0.0, 6.0), "height":0.85}
		]
		var district_node := Node3D.new()
		district_node.name = "PublicRealm_" + str(district["id"])
		district_node.position = center
		district_node.rotation.y = yaw
		district_node.add_to_group("wise_city_public_realm_districts")
		district_node.set_meta("district_id", str(district["id"]))
		district_node.set_meta("furniture_target_count", placements.size())
		add_child(district_node)
		for placement in placements:
			var local_offset: Vector3 = placement["offset"]
			var world_offset := Basis(Vector3.UP, yaw) * local_offset
			var prop := _add_costa_vista_prop(str(placement["asset"]),
				center + world_offset, float(placement["height"]))
			if prop == null:
				continue
			prop.name = "PublicRealm_%s_%s_%02d" % [
				str(district["id"]), str(placement["asset"]).get_file().trim_suffix(".glb"), created + 1]
			prop.rotation.y = yaw
			prop.add_to_group("wise_city_district_furniture")
			prop.set_meta("district_id", str(district["id"]))
			prop.set_meta("placement_class", "civic_public_realm")
			created += 1
	print("[WISE PUBLIC REALM] licensed props loaded=", created, " districts=", districts.size())


func _get_transit_route_count() -> int:
	var routes := {}
	for stop in get_tree().get_nodes_in_group("wise_city_transit_stops"):
		routes[str(stop.get_meta("route_id", ""))] = true
	return routes.size()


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



## V1 premium world-detail pass: licensed, textured Poly Haven CC0 assets.
## Instances are sparse and grouped so mobile profiling/LOD can target them independently.
func _create_polyhaven_world_detail() -> void:
	var placements: Array[Dictionary] = [
		# Coastal promenade: distinctive sculptural landmarks and a real timber pier.
		{"asset": "external/polyhaven/bronze_ray_statue/bronze_ray_statue_2k.gltf", "position": Vector3(520.0, 0.0, 2940.0), "yaw": 0.0, "scale": 0.72},
		{"asset": "external/polyhaven/bronze_whale_statue/bronze_whale_statue_2k.gltf", "position": Vector3(680.0, 0.0, 2940.0), "yaw": PI * 0.5, "scale": 0.68},
		{"asset": "external/polyhaven/modular_wooden_pier/modular_wooden_pier_2k.gltf", "position": Vector3(860.0, 0.0, 3060.0), "yaw": 0.0, "scale": 0.82},
		{"asset": "external/polyhaven/stone_fire_pit/stone_fire_pit_2k.gltf", "position": Vector3(430.0, 0.0, 3070.0), "yaw": 0.0, "scale": 0.72},
		{"asset": "external/polyhaven/coastal_cliff_01/coastal_cliff_01_2k.gltf", "position": Vector3(-3300.0, -1.0, 1180.0), "yaw": PI * 0.5, "scale": 1.35},
		{"asset": "external/polyhaven/coastal_cliff_01/coastal_cliff_01_2k.gltf", "position": Vector3(-3300.0, -1.0, -1180.0), "yaw": -PI * 0.5, "scale": 1.25},
		{"asset": "external/polyhaven/coastal_cliff_01/coastal_cliff_01_2k.gltf", "position": Vector3(3300.0, -1.0, 1120.0), "yaw": -PI * 0.5, "scale": 1.2},
		# Upscale civic gardens: varied species instead of repeated placeholder trees.
		{"asset": "external/polyhaven/pachira_aquatica_01/pachira_aquatica_01_2k.gltf", "position": Vector3(120.0, 0.0, 110.0), "yaw": 0.3, "scale": 0.88},
		{"asset": "external/polyhaven/pachira_aquatica_01/pachira_aquatica_01_2k.gltf", "position": Vector3(-120.0, 0.0, 110.0), "yaw": 2.2, "scale": 0.78},
		{"asset": "external/polyhaven/searsia_lucida/searsia_lucida_2k.gltf", "position": Vector3(145.0, 0.0, 145.0), "yaw": 0.4, "scale": 0.62},
		{"asset": "external/polyhaven/shrub_01/shrub_01_2k.gltf", "position": Vector3(-150.0, 0.0, 145.0), "yaw": 1.1, "scale": 0.7},
		{"asset": "external/polyhaven/shrub_02/shrub_02_2k.gltf", "position": Vector3(165.0, 0.0, 85.0), "yaw": 2.0, "scale": 0.66},
		{"asset": "external/polyhaven/shrub_04/shrub_04_2k.gltf", "position": Vector3(-165.0, 0.0, 85.0), "yaw": 0.8, "scale": 0.64},
		{"asset": "external/polyhaven/didelta_spinosa/didelta_spinosa_2k.gltf", "position": Vector3(190.0, 0.0, 130.0), "yaw": 0.0, "scale": 0.52},
		{"asset": "external/polyhaven/cheiridopsis_succulent/cheiridopsis_succulent_2k.gltf", "position": Vector3(-190.0, 0.0, 130.0), "yaw": 0.0, "scale": 0.48},
		# Mountain access and dry outer suburbs receive region-appropriate scrub.
		{"asset": "external/polyhaven/dry_branches_medium_01/dry_branches_medium_01_2k.gltf", "position": Vector3(1040.0, 0.0, -1480.0), "yaw": 0.2, "scale": 0.82},
		{"asset": "external/polyhaven/dry_branches_medium_01/dry_branches_medium_01_2k.gltf", "position": Vector3(1460.0, 0.0, -1540.0), "yaw": 1.8, "scale": 0.76},
		{"asset": "external/polyhaven/othonna_cerarioides/othonna_cerarioides_2k.gltf", "position": Vector3(-1540.0, 0.0, 1060.0), "yaw": 0.6, "scale": 0.62},
		{"asset": "external/polyhaven/othonna_cerarioides/othonna_cerarioides_2k.gltf", "position": Vector3(-1660.0, 0.0, 1190.0), "yaw": 1.3, "scale": 0.58},
		{"asset": "external/polyhaven/grass_medium_01/grass_medium_01_2k.gltf", "position": Vector3(-1450.0, 0.0, 1320.0), "yaw": 0.0, "scale": 0.7},
		{"asset": "external/polyhaven/grass_medium_02/grass_medium_02_2k.gltf", "position": Vector3(-1320.0, 0.0, 1390.0), "yaw": 0.8, "scale": 0.66},
		# Waterfront and civic architecture get authored decorative focal points.
		{"asset": "external/polyhaven/gothic_statue/gothic_statue_2k.gltf", "position": Vector3(0.0, 0.0, -180.0), "yaw": PI, "scale": 0.58},
		{"asset": "external/polyhaven/lion_head/lion_head_2k.gltf", "position": Vector3(45.0, 2.0, -178.0), "yaw": 0.0, "scale": 0.42},
		{"asset": "external/polyhaven/large_iron_gate/large_iron_gate_2k.gltf", "position": Vector3(2780.0, 0.0, -3890.0), "yaw": PI * 0.5, "scale": 0.72},
		{"asset": "external/polyhaven/utility_box_02/utility_box_02_2k.gltf", "position": Vector3(-4320.0, 0.0, 520.0), "yaw": 0.0, "scale": 0.62}
	]
	var loaded := 0
	for placement in placements:
		var asset_position: Vector3 = placement["position"]
		var asset := _add_city_asset(
			str(placement["asset"]),
			asset_position,
			float(placement["yaw"]),
			float(placement["scale"])
		)
		if asset != null:
			asset.add_to_group("wise_city_polyhaven_world_detail")
			asset.set_meta("world_detail_category", "premium_environment")
			loaded += 1
	if loaded < placements.size():
		push_warning("[WISE WORLD DETAIL] Loaded %d/%d licensed environment assets" % [loaded, placements.size()])
	else:
		print("[WISE WORLD DETAIL] premium CC0 environment assets loaded=", loaded)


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
	_add_multimesh("CrosswalkTactileWarningStuds", _make_box_mesh(Vector3.ONE), _crosswalk_tactile_stud_transforms, "tactile_warning", 0.0, 180.0)
	_add_multimesh("CrosswalkSafetyBollards", _make_box_mesh(Vector3.ONE), _crosswalk_bollard_transforms, METAL, 0.0, 220.0)
	_add_multimesh("CrosswalkSafetyBollardReflectors", _make_box_mesh(Vector3.ONE), _crosswalk_bollard_reflector_transforms, PAINT, 0.0, 220.0)


func _make_box_mesh(size: Vector3) -> Mesh:
	var mesh := BoxMesh.new()
	mesh.size = size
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
