extends Node3D
## V20 compatibility: preserve the account, appearance and touch-control journey.

const WALKER_SCRIPT = preload("res://scripts/player.gd")
const PEDESTRIAN_SCRIPT = preload("res://scripts/pedestrian.gd")
const CROWD_NPC_VISUAL_SCRIPT = preload("res://scripts/crowd_npc_visual.gd")
const VEHICLE_SCRIPT = preload("res://scripts/vehicle.gd")
const VEHICLE_VISUAL_FACTORY = preload("res://scripts/vehicle_visual_factory.gd")
const CHARACTER_VISUAL_SCRIPT = preload("res://scripts/character_visual.gd")
const PLAYER_EXPERIENCE_UI = preload("res://scripts/systems/player_experience_ui.gd")
const ADMIN_DASHBOARD = preload("res://scripts/systems/admin_dashboard.gd")
const V26_SOCIAL_DASHBOARD = preload("res://scripts/systems/v26_social_dashboard.gd")
const DISTRICT_BUILDER = preload("res://scripts/district_builder.gd")
const WORLD_EXPANSION = preload("res://scripts/world_expansion.gd")
const WEATHER_VISUALS = preload("res://scripts/systems/weather_visuals.gd")
const MATERIAL_QUALITY = preload("res://scripts/material_quality.gd")
const PBR_TEXTURE_ROOT := "res://assets/textures/pbr/"
const POLICE_HEADQUARTERS = preload("res://scripts/police_headquarters.gd")
const ARMY_HEADQUARTERS = preload("res://scripts/army_headquarters.gd")
const GUARD_FACILITIES = preload("res://scripts/republican_guard_facilities.gd")
const EMS_HOSPITAL = preload("res://scripts/systems/ems_hospital.gd")
const USER_MATERIAL_FITTER = preload("res://scripts/user_material_fitter.gd")
const CC0_ASSET_FACTORY = preload("res://scripts/cc0_asset_factory.gd")
const MECHANIC_TAXI_SERVICES = preload("res://scripts/systems/mechanic_taxi.gd")
const WORLD_AUDIO_SCRIPT = preload("res://scripts/systems/world_audio.gd")
const JOBS_SYSTEM = preload("res://scripts/systems/jobs_system.gd")
const RACING_DASHBOARD = preload("res://scripts/systems/racing_dashboard.gd")
const VEHICLE_DEALERSHIP_DASHBOARD = preload("res://scripts/systems/vehicle_dealership_dashboard.gd")
const PERSONAL_GARAGE_DASHBOARD = preload("res://scripts/systems/personal_garage_dashboard.gd")

var player: CharacterBody3D
var vehicle: CharacterBody3D
var camera_pivot: Node3D
var camera: Camera3D
var status_label: Label
var mode_label: Label
var hint_label: Label
var move_input := Vector2.ZERO
var held_forward := false
var held_back := false
var held_left := false
var held_right := false
var run_held := false
var in_vehicle := false
var vehicle_input := Vector2.ZERO
var touch_look_index := -1
var touch_look_delta := Vector2.ZERO
var _touch_points: Dictionary = {}
var _pinch_last_distance := 0.0
var interact_cooldown := 0.0
var buildings: Array[Node3D] = []
var district: Node3D
var world_expansion: Node3D
var district_night := false
## Screenshot/debug only: hides UI layers while a verification capture
## runs, then restores normal behaviour. Never on during play.
var capture_mode := false
var _hidden_for_capture: Array[CanvasLayer] = []
var interior_root: Node3D
var interior_active := false
var interior_origin := Vector3.ZERO
var active_interior_name := ""
var active_interior_role := ""
## Online building entry waits for the authoritative room-access response.
var pending_landmark: Dictionary = {}
var pending_landmark_access := false
var delivery_active := false
var delivery_target := Vector3(62, 0, -28)
var delivery_started_at := 0.0
var active_local_job_id := ""
var active_local_job_target := Vector3.ZERO
var active_local_job_started_at := 0.0
var rp_panel: Control
var player_name_label: Label
var online_panel: PanelContainer
var online_status_label: Label
var online_url_input: LineEdit
var online_email_input: LineEdit
var online_password_input: LineEdit
var online_name_input: LineEdit
var admin_target_input: LineEdit
var admin_reason_input: LineEdit
var admin_action_select: OptionButton
var remote_players: Dictionary = {}
var pedestrians: Array[CharacterBody3D] = []
var ticket_subject_input: LineEdit
var ticket_message_input: LineEdit
var chat_message_input: LineEdit
var chat_channel_select: OptionButton
var chat_recipient_input: LineEdit
var admin_ticket_id_input: LineEdit
var admin_ticket_status_select: OptionButton
var _position_save_elapsed := 0.0
var vehicle_panel: PanelContainer
var vehicle_id_input: LineEdit
var vehicle_buyer_input: LineEdit
var vehicle_price_input: LineEdit
var vehicle_offer_input: LineEdit
var vehicle_color_input: LineEdit
var vehicle_model_select: OptionButton
var faction_model_select: OptionButton
var active_server_vehicle_id := 0
var active_vehicle_lease_token := ""
var active_faction_lease_token := ""
var vehicle_state_elapsed := 0.0
var world_sync_elapsed := 0.0
var world_environment: WorldEnvironment
var world_sun: DirectionalLight3D
var weather_visuals: Node3D
var world_weather := "clear"
var world_audio: Node
var world_traffic_level := 1
var player_experience_ui: CanvasLayer
var admin_dashboard: CanvasLayer
var v26_social_dashboard: CanvasLayer
var touch_buttons: Dictionary = {}
var touch_settings: Dictionary = {"scale":1.0,"alpha":0.82,"positions":{},"shadows":true,"weather_effects":true,"crowd_effects":true,"low_end_mode":false}
var _pbr_texture_cache: Dictionary = {}
var police_hq_points: Array[Dictionary] = []
var police_hq_offset := Vector3.ZERO
var police_hq_floor := 0
var nearest_hq_point := -1
var pending_hq_action := ""
var pending_hq_floor := -1
var pending_swat_briefing := false
var pending_faction_command_panel := false
var police_equipment_view := "armory"
var police_custody_roster_view := false
var police_range_hits := 0
var police_range_status_label: Label
var army_hq_points: Array[Dictionary] = []
var army_hq_offset := Vector3.ZERO
var army_hq_floor := 0
var nearest_army_point := -1
var guard_points: Array[Dictionary] = []
var guard_offset := Vector3.ZERO
var guard_floor := 0
var nearest_guard_point := -1
var active_guard_site := ""
var ems_hospital: CanvasLayer
var mechanic_taxi_services: CanvasLayer
var hospital_points: Array[Dictionary] = []
var nearest_hospital_point := -1
var hospital_floor := 0
var racing_dashboard
var vehicle_dealership_dashboard
var personal_garage_dashboard
var auction_list_container: VBoxContainer
var vehicle_sale_offer_container: VBoxContainer

func _ready() -> void:
    world_audio = WORLD_AUDIO_SCRIPT.new()
    world_audio.name = "WorldAudio"
    add_child(world_audio)
    for arg in OS.get_cmdline_user_args():
        if arg == "--capture":
            capture_mode = true
    _build_environment()
    _build_city()
    _build_district()
    _build_player()
    _build_pedestrians()
    weather_visuals = WEATHER_VISUALS.new()
    weather_visuals.name = "WorldWeatherVisuals"
    add_child(weather_visuals)
    weather_visuals.configure(player, world_environment)
    _load_touch_settings()
    _build_vehicle()
    vehicle.collision_damage.connect(_on_vehicle_collision_damage)
    if is_instance_valid(world_expansion):
        world_expansion.call("set_stream_focus", player.global_position)
    _build_hud()
    ems_hospital = EMS_HOSPITAL.new()
    ems_hospital.name = "EmsHospital"
    add_child(ems_hospital)
    ems_hospital.configure(self)
    mechanic_taxi_services = MECHANIC_TAXI_SERVICES.new()
    mechanic_taxi_services.name = "MechanicTaxiServices"
    add_child(mechanic_taxi_services)
    mechanic_taxi_services.configure(self)
    ApiClient.request_finished.connect(_on_api_request_finished)
    racing_dashboard = RACING_DASHBOARD.new()
    racing_dashboard.name = "RacingDashboard"
    add_child(racing_dashboard)
    racing_dashboard.configure(self)
    vehicle_dealership_dashboard = VEHICLE_DEALERSHIP_DASHBOARD.new()
    vehicle_dealership_dashboard.name = "VehicleDealershipDashboard"
    add_child(vehicle_dealership_dashboard)
    vehicle_dealership_dashboard.configure(self)
    personal_garage_dashboard = PERSONAL_GARAGE_DASHBOARD.new()
    personal_garage_dashboard.name = "PersonalGarageDashboard"
    add_child(personal_garage_dashboard)
    personal_garage_dashboard.configure(self)
    personal_garage_dashboard.store_requested.connect(_on_personal_garage_store_requested)
    ApiClient.live_player_update.connect(_on_live_player_update)
    ApiClient.live_player_avatar.connect(_on_live_player_avatar)
    ApiClient.world_player_left.connect(_on_world_player_left)
    ApiClient.world_connection_changed.connect(_on_world_connection_changed)
    ApiClient.admin_notification.connect(_on_admin_notification)
    player_experience_ui = PLAYER_EXPERIENCE_UI.new()
    add_child(player_experience_ui)
    player_experience_ui.entered_world.connect(_on_player_entered_world)
    player_experience_ui.control_settings_requested.connect(_show_touch_settings)
    player_experience_ui.appearance_ready.connect(_apply_saved_appearance)
    admin_dashboard = ADMIN_DASHBOARD.new()
    add_child(admin_dashboard)
    v26_social_dashboard = V26_SOCIAL_DASHBOARD.new()
    add_child(v26_social_dashboard)
    player.add_to_group("player")
    _refresh_player_uniform()
    # Applied after the HUD exists so every overlay layer is included.
    if capture_mode:
        _apply_capture_hide()
    _set_status("جاهز — سجّل الدخول أو اختر اللعب المحلي")

func _build_environment() -> void:
    var world := WorldEnvironment.new()
    world_environment = world
    var env := Environment.new()
    env.background_mode = Environment.BG_SKY
    env.sky = Sky.new()
    var sky_material := ProceduralSkyMaterial.new()
    # A restrained blue-hour gradient gives the city more depth than the
    # default flat procedural sky while staying inexpensive on mobile GPUs.
    sky_material.sky_top_color = Color(0.12, 0.22, 0.36)
    sky_material.sky_horizon_color = Color(0.66, 0.76, 0.84)
    sky_material.ground_bottom_color = Color(0.10, 0.12, 0.14)
    sky_material.ground_horizon_color = Color(0.43, 0.47, 0.46)
    sky_material.sun_angle_max = 18.0
    sky_material.sun_curve = 0.12
    env.sky.sky_material = sky_material
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color(0.63, 0.70, 0.80)
    env.ambient_light_energy = 0.52
    env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
    env.tonemap_exposure = 1.05
    # Gentle aerial perspective separates distant blocks without hiding streets.
    env.fog_enabled = true
    env.fog_light_color = Color(0.68, 0.75, 0.82)
    env.fog_density = 0.0012
    env.fog_sun_scatter = 0.18
    world.environment = env
    add_child(world)

    var sun := DirectionalLight3D.new()
    world_sun = sun
    sun.rotation_degrees = Vector3(-48, -32, 0)
    sun.light_color = Color(1.0, 0.92, 0.80)
    sun.light_energy = 1.12
    sun.shadow_enabled = true
    sun.shadow_bias = 0.04
    add_child(sun)

func _build_city() -> void:
    _box("Terrain", Vector3(0, -0.45, 0), Vector3(560, 0.8, 560), Color(0.20, 0.36, 0.22))
    # Premium downtown grid: the two principal avenues are divided boulevards;
    # secondary streets stay compact so the tight blocks remain navigable.
    var asphalt := Color(0.105, 0.115, 0.13)
    var curb := Color(0.56, 0.56, 0.52)
    var boulevard_island := Color(0.34, 0.36, 0.34)
    for z in [-72, -48, -24, 0, 24, 48, 72]:
        var boulevard: bool = int(z) == 0
        var road_width := 12.8 if boulevard else 8.0
        _box("Street", Vector3(0, -0.02, z), Vector3(220, 0.14, road_width), asphalt)
        var sidewalk_offset := road_width * 0.5 + 1.35
        if boulevard:
            _box("BoulevardMedian", Vector3(0, 0.075, z), Vector3(220, 0.16, 1.35), boulevard_island)
            for lane_offset in [-4.15, 4.15]:
                _box("LaneDivider", Vector3(0, 0.075, z + lane_offset), Vector3(220, 0.025, 0.09), Color(0.86, 0.87, 0.82))
            sidewalk_offset = road_width * 0.5 + 1.35
        else:
            _box("CenterLine", Vector3(0, 0.06, z), Vector3(220, 0.025, 0.12), Color(0.95, 0.78, 0.38))
        _box("Sidewalk", Vector3(0, 0.12, z + sidewalk_offset), Vector3(220, 0.22, 2.2), curb)
        _box("Sidewalk", Vector3(0, 0.12, z - sidewalk_offset), Vector3(220, 0.22, 2.2), curb)
    for x in [-72, -48, -24, 0, 24, 48, 72]:
        var boulevard: bool = int(x) == 0
        var road_width := 12.8 if boulevard else 8.0
        _box("Street", Vector3(x, -0.01, 0), Vector3(road_width, 0.14, 220), asphalt)
        var sidewalk_offset := road_width * 0.5 + 1.35
        if boulevard:
            _box("BoulevardMedian", Vector3(x, 0.075, 0), Vector3(1.35, 0.16, 220), boulevard_island)
            for lane_offset in [-4.15, 4.15]:
                _box("LaneDivider", Vector3(x + lane_offset, 0.075, 0), Vector3(0.09, 0.025, 220), Color(0.86, 0.87, 0.82))
            sidewalk_offset = road_width * 0.5 + 1.35
        _box("Sidewalk", Vector3(x + sidewalk_offset, 0.12, 0), Vector3(2.2, 0.22, 220), curb)
        _box("Sidewalk", Vector3(x - sidewalk_offset, 0.12, 0), Vector3(2.2, 0.22, 220), curb)

    var rng := RandomNumberGenerator.new()
    rng.seed = 261026
    var palettes: Array[Color] = [
        Color(0.70, 0.68, 0.62), Color(0.56, 0.65, 0.73),
        Color(0.75, 0.62, 0.49), Color(0.54, 0.66, 0.57),
        Color(0.73, 0.73, 0.75), Color(0.66, 0.58, 0.53)
    ]
    # V27.1+: the procedural district supplies roads and residential fabric.
    # Commercial/entertainment landmarks stream as fitted GLB buildings by sector;
    # faction and civic landmarks remain in this base scene.
    buildings.clear()

    _make_landmark("POLICE HQ", Vector3(14, 2.5, 14), Vector3(14, 5, 11), Color(0.19, 0.30, 0.45), Color(0.1, 0.18, 0.28))
    _make_landmark("WISE MOSQUE", Vector3(-14, 2.4, 14), Vector3(13, 4.8, 11), Color(0.81, 0.77, 0.65), Color(0.18, 0.49, 0.44))
    _build_hospital_exterior()
    _make_landmark("REPUBLICAN GUARD HQ", Vector3(-62, 2.5, -14), Vector3(18, 5, 14), Color(0.25, 0.29, 0.32), Color(0.80, 0.70, 0.35))
    # Three visible levels mark the Republican Guard HQ. Detailed interiors are a later build phase.
    for floor_y in [1.2, 3.4, 5.6]:
        _box("GuardHQ_Floor", Vector3(-62, floor_y, -14), Vector3(17.6, 0.12, 13.6), Color(0.72, 0.70, 0.61))
    # Small park
    _box("Park", Vector3(0, 0.03, 36), Vector3(15, 0.1, 15), Color(0.17, 0.46, 0.22))
    for tree_pos in [Vector3(-5,0,32), Vector3(5,0,32), Vector3(-5,0,40), Vector3(5,0,40)]:
        _tree(tree_pos)
    _add_city_details()
    _build_outer_districts()
    pass
    _build_v18_connected_regions()
    _place_downtown_road_assets()
    _flush_decorations()

func _place_downtown_road_assets() -> void:
    # Break the imported median at each cross-street, preserving open junctions.
    var median_path := "res://assets/models/roads/median-barrier-glare-screen.glb"
    if not ResourceLoader.exists(median_path):
        push_warning("Road asset missing: " + median_path)
        return
    var packed := load(median_path) as PackedScene
    if packed == null:
        push_warning("Unable to load road median: " + median_path)
        return
    for axis in [0, 1]:
        for distance in range(-108, 109, 12):
            if absi(distance) % 24 < 9:
                continue
            var instance := packed.instantiate() as Node3D
            if instance == null:
                continue
            instance.name = "DowntownMedianBarrier"
            if axis == 0:
                instance.position = Vector3(float(distance), 0.02, 0)
                instance.rotation.y = 0.0
            else:
                instance.position = Vector3(0, 0.02, float(distance))
                instance.rotation.y = PI * 0.5
            instance.scale = Vector3.ONE * 0.72
            add_child(instance)
    var lamp_path := "res://assets/models/roads/twin-arm-highway-light.glb"
    if ResourceLoader.exists(lamp_path):
        var lamp_scene := load(lamp_path) as PackedScene
        if lamp_scene != null:
            for axis in [0, 1]:
                for distance in [-84, -36, 36, 84]:
                    for side in [-1.0, 1.0]:
                        var lamp := lamp_scene.instantiate() as Node3D
                        if lamp == null:
                            continue
                        lamp.name = "BoulevardTwinArmLight"
                        if axis == 0:
                            lamp.position = Vector3(float(distance), 0.0, side * 8.4)
                            lamp.rotation.y = 0.0
                        else:
                            lamp.position = Vector3(side * 8.4, 0.0, float(distance))
                            lamp.rotation.y = PI * 0.5
                        lamp.scale = Vector3.ONE * 0.48
                        add_child(lamp)

func _build_district() -> void:
    # The district is created exactly once, no matter how often this runs.
    if is_instance_valid(district):
        return
    district = Node3D.new()
    district.name = "RealisticDistrict"
    district.set_script(DISTRICT_BUILDER)
    add_child(district)
    # V26.2 already owns the terrain and the street grid, so the district adds
    # only the buildings, props and vegetation on top of it.
    district.build(Vector3.ZERO, false, _v26_occupied_spots())
    district.set_night(district_night)

## Reserved legacy and V54 venue footprints excluded from procedural building placement.
func _v26_occupied_spots() -> Array[Vector3]:
    return [
        Vector3(14, 0, 14), Vector3(-14, 0, 14), Vector3(14, 0, -14),
        Vector3(-14, 0, -14), Vector3(62, 0, 14), Vector3(-62, 0, 14),
        Vector3(62, 0, -14), Vector3(-62, 0, -14), Vector3(0, 0, 36),
        Vector3(82, 0, -48), Vector3(-82, 0, 48), Vector3(82, 0, 48),
        Vector3(-82, 0, -48), Vector3(165, 0, -225), Vector3(0, 0, 0),
        Vector3(112, 0, 30), Vector3(300, 0, 88), Vector3(-268, 0, 172),
        Vector3(412, 0, 342), Vector3(300, 0, 190), Vector3(150, 0, -100),
        Vector3(-150, 0, 190), Vector3(-260, 0, 225), Vector3(-120, 0, -20),
    ]

func _set_district_night(on: bool) -> void:
    district_night = on
    if is_instance_valid(district):
        district.set_night(on)
    if is_instance_valid(world_expansion):
        world_expansion.call("set_night_lighting", on)

## Applies capture hiding after _ready has built every layer.
func _apply_capture_hide() -> void:
    await get_tree().process_frame
    set_capture_mode(true)

## Hides or restores the HUD/overlay layers. Only used by the screenshot tool;
## nothing is freed or modified, so normal UI behaviour is untouched.
func set_capture_mode(on: bool) -> void:
    capture_mode = on
    if on:
        for node in get_children():
            if node is CanvasLayer and node.visible:
                node.visible = false
                _hidden_for_capture.append(node)
        print("[Capture] hidden UI layers: ", _hidden_for_capture.size())
    else:
        for layer in _hidden_for_capture:
            if is_instance_valid(layer):
                layer.visible = true
        _hidden_for_capture.clear()

## Turns the recorded decorative boxes into one MultiMesh per label/size/colour.
func _flush_decorations() -> void:
    var made := 0
    for key in _deco_queue:
        var e: Dictionary = _deco_queue[key]
        var spots: Array[Transform3D] = e["spots"]
        if spots.is_empty():
            continue
        var bm := BoxMesh.new()
        bm.size = e["size"]
        var mm := MultiMesh.new()
        mm.transform_format = MultiMesh.TRANSFORM_3D
        mm.mesh = bm
        mm.instance_count = spots.size()
        for i in range(spots.size()):
            mm.set_instance_transform(i, spots[i])
        var mmi := MultiMeshInstance3D.new()
        mmi.name = "Deco_" + str(e["label"])
        mmi.multimesh = mm
        mmi.material_override = _box_material(e["color"])
        mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        add_child(mmi)
        made += 1
    print("[Deco] batched labels=", made, " boxes=", _deco_queue.size())
    _deco_queue.clear()

func _add_city_details() -> void:
    # Street furniture and road markings give the grid a readable city scale.
    for z in [-60, -36, -12, 12, 36, 60]:
        for x in [-84, -60, -36, -12, 12, 36, 60, 84]:
            _streetlight(Vector3(x, 0, z + 3.8))
    for cross_x in [-48, -24, 0, 24, 48, 72]:
        for stripe in range(6):
            # Crosswalks belong inside the road at the intersection, not on the sidewalk.
            _box("CrosswalkStripe", Vector3(cross_x - 2.5 + stripe, 0.085, 0.0), Vector3(0.55, 0.025, 3.2), Color(0.88, 0.89, 0.86))
    # The central square uses one detailed imported bench model, instanced at three seats.
    _park_bench(Vector3(-7, 0, 35), PI * 0.5)
    _park_bench(Vector3(7, 0, 35), -PI * 0.5)
    _park_bench(Vector3(0, 0, 43), 0.0)
    # Parked traffic now sits in marked curbside pockets, never on a driving lane or sidewalk.
    _parked_car(Vector3(9,0.28,20.9), Color(0.12,0.32,0.72), "sport_coupe")
    _parked_car(Vector3(-9,0.28,-20.9), Color(0.84,0.72,0.18), "compact_sedan")
    _parked_car(Vector3(38.5,0.28,8.0), Color(0.18,0.52,0.36), "family_suv")
    _parked_car(Vector3(-38.5,0.28,-8.0), Color(0.68,0.22,0.16), "economy_hatch")


func _park_bench(pos: Vector3, yaw: float) -> void:
    const BENCH_PATH := "res://assets/models/props/urban_bench/wise_city_modern_park_bench.glb"
    if not ResourceLoader.exists(BENCH_PATH):
        push_warning("[City] urban bench asset unavailable; using the preserved primitive fallback")
        _legacy_park_bench(pos)
        return
    var packed := load(BENCH_PATH) as PackedScene
    if packed == null:
        push_warning("[City] urban bench asset failed to load; using the preserved primitive fallback")
        _legacy_park_bench(pos)
        return
    var instance := packed.instantiate()
    if not instance is Node3D:
        instance.free()
        push_warning("[City] urban bench root is not Node3D; using the preserved primitive fallback")
        _legacy_park_bench(pos)
        return
    var body := StaticBody3D.new()
    body.name = "UrbanBench_%d_%d" % [int(pos.x), int(pos.z)]
    body.position = pos
    body.rotation.y = yaw
    var visual := instance as Node3D
    visual.name = "BenchVisual"
    # The generated mesh is centred vertically; raise its bottom edge to ground level.
    visual.position.y = 0.45
    body.add_child(visual)
    var collision := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = Vector3(0.9, 0.9, 1.85)
    collision.shape = shape
    collision.position.y = 0.43
    body.add_child(collision)
    add_child(body)


func _legacy_park_bench(pos: Vector3) -> void:
    _box("ParkBenchSeat", pos + Vector3(0, 0.55, 0), Vector3(2.0, 0.16, 0.55), Color(0.36, 0.20, 0.11))
    _box("ParkBenchLeg", pos + Vector3(-0.65, 0.28, 0), Vector3(0.12, 0.55, 0.12), Color(0.12, 0.13, 0.14))
    _box("ParkBenchLeg", pos + Vector3(0.65, 0.28, 0), Vector3(0.12, 0.55, 0.12), Color(0.12, 0.13, 0.14))


func _build_outer_districts() -> void:
    # Extended districts around the central grid: industrial, residential, port and rural edge.
    for z in [-108, 108]:
        _box("OuterBoulevard", Vector3(0, -0.02, z), Vector3(300, 0.16, 10), Color(0.10,0.11,0.13))
        for x in range(-140, 141, 12):
            _box("BoulevardDash", Vector3(x,0.075,z), Vector3(5,0.025,0.16), Color(0.92,0.85,0.63))
    for x in [-108,108]:
        _box("OuterBoulevard", Vector3(x,-0.02,0), Vector3(10,0.16,300), Color(0.10,0.11,0.13))
    # Industrial zone and warehouse yards.
    for i in range(5):
        var x := -96.0 + i * 12.0
        _box("IndustrialWarehouse", Vector3(x,3.0,-78), Vector3(9,6,14), [Color(0.45,0.48,0.49),Color(0.53,0.43,0.32),Color(0.36,0.43,0.48)][i%3])
        _box("WarehouseRollDoor", Vector3(x,1.5,-70.88), Vector3(4.0,3.0,0.12), Color(0.17,0.19,0.21))
    # Residential block with smaller homes, gardens and fences.
    for i in range(6):
        var x := 76.0 + (i%3)*12.0
        var z := 70.0 + floori(float(i)/3.0)*14.0
        _box("ResidentialHouse", Vector3(x,2.0,z), Vector3(8,4,8), [Color(0.77,0.69,0.56),Color(0.68,0.74,0.72),Color(0.73,0.61,0.52)][i%3])
        _box("HouseRoof", Vector3(x,4.35,z), Vector3(8.8,0.45,8.8), Color(0.28,0.24,0.22))
        _box("HouseDoor", Vector3(x,1.0,z-4.08), Vector3(1.1,2.0,0.12), Color(0.24,0.17,0.12))
        _tree(Vector3(x+5,0,z+3))
    # Port/containers and a runway-like airport apron.
    _box("PortApron", Vector3(-130,-0.18,40), Vector3(50,0.2,68), Color(0.38,0.40,0.40))
    for i in range(12):
        var x := -148.0 + (i%4)*12.0
        var z := 18.0 + floori(float(i)/4.0)*15.0
        _box("ShippingContainer", Vector3(x,1.3,z), Vector3(10,2.6,12), [Color(0.57,0.20,0.14),Color(0.16,0.34,0.52),Color(0.73,0.53,0.18)][i%3])
    _box("AirportRunway", Vector3(130,-0.12,30), Vector3(25,0.18,120), Color(0.13,0.14,0.15))
    for z in range(-20,81,12):
        _box("RunwayMarking", Vector3(130,0.0,z), Vector3(0.7,0.025,5), Color(0.92,0.92,0.88))
    _make_landmark("MECHANIC GARAGE", Vector3(82,2.4,-48), Vector3(16,4.8,12), Color(0.32,0.37,0.40), Color(0.95,0.57,0.19))
    _make_landmark("CITY HALL", Vector3(-82,3.0,48), Vector3(18,6,13), Color(0.70,0.69,0.63), Color(0.23,0.40,0.56))
    _make_landmark("EMS CLINIC", Vector3(82,2.4,48), Vector3(15,4.8,12), Color(0.82,0.84,0.82), Color(0.72,0.16,0.18))
    _make_landmark("TAXI DEPOT", Vector3(-82,2.3,-48), Vector3(15,4.6,12), Color(0.72,0.63,0.28), Color(0.16,0.18,0.20))
    for i in range(8):
        _tree(Vector3(-142 + i*4,0,88))

func _build_v18_connected_regions() -> void:
    # A continuous outer ring and branch roads connect the existing city blocks to the new districts.
    _box("NorthSouthHighway", Vector3(0, -0.01, 0), Vector3(8.5, 0.18, 520), Color(0.075, 0.085, 0.095))
    _box("EastWestHighway", Vector3(0, -0.01, 0), Vector3(520, 0.18, 8.5), Color(0.075, 0.085, 0.095))
    for z in range(-240, 241, 18):
        _box("HighwayDash", Vector3(0, 0.09, z), Vector3(0.18, 0.025, 7), Color(0.94, 0.86, 0.65))
    for x in range(-240, 241, 18):
        _box("HighwayDash", Vector3(x, 0.09, 0), Vector3(7, 0.025, 0.18), Color(0.94, 0.86, 0.65))
    # Elevated bridge toward the port and airport side.
    _box("HarborBridgeDeck", Vector3(-150, 3.2, 0), Vector3(12, 0.45, 170), Color(0.28, 0.31, 0.34))
    for z in range(-80, 81, 20):
        _box("BridgePillar", Vector3(-150, 1.4, z), Vector3(1.2, 3.2, 1.2), Color(0.48, 0.49, 0.48))
    # Mountain sector to the north-east with a connected access road and military outpost.
    _box("MountainGround", Vector3(155, -0.18, -220), Vector3(150, 0.25, 120), Color(0.35, 0.39, 0.36))
    _box("MountainAccessRoad", Vector3(155, 0.0, -150), Vector3(9, 0.16, 150), Color(0.12, 0.13, 0.14))
    for i in range(7):
        var h := 18.0 + float((i * 7) % 5) * 5.0
        var x := 105.0 + float(i % 4) * 24.0
        var z := -230.0 + float(i / 4) * 34.0
        var mountain := MeshInstance3D.new()
        var mountain_mesh := PrismMesh.new()
        mountain_mesh.size = Vector3(48, h, 52)
        mountain.mesh = mountain_mesh
        mountain.position = Vector3(x, h * 0.5 - 1.0, z)
        var mountain_mat := StandardMaterial3D.new()
        mountain_mat.albedo_color = Color(0.34, 0.38, 0.37)
        mountain.material_override = mountain_mat
        mountain.visibility_range_end = 420.0
        add_child(mountain)
    _make_landmark("MOUNTAIN MILITARY OUTPOST", Vector3(165, 2.2, -225), Vector3(20, 4.4, 16), Color(0.30, 0.35, 0.31), Color(0.72, 0.70, 0.55))
    # Desert district: keep its landforms south of the residential neighborhoods.
    _box("DesertGround", Vector3(190, -0.20, 410), Vector3(180, 0.25, 150), Color(0.69, 0.56, 0.36))
    for i in range(9):
        var dune := MeshInstance3D.new()
        var dune_mesh := SphereMesh.new()
        dune_mesh.radius = 1.0
        dune_mesh.height = 1.0
        dune.mesh = dune_mesh
        dune.scale = Vector3(12.0 + float(i % 3) * 2.0, 1.5, 8.0 + float(i % 4) * 1.5)
        dune.position = Vector3(135.0 + float(i % 3) * 38.0, 0.75, 330.0 + float(i / 3) * 35.0)
        var dune_mat := StandardMaterial3D.new()
        dune_mat.albedo_color = Color(0.78, 0.64, 0.42)
        dune.material_override = dune_mat
        dune.visibility_range_end = 380.0
        add_child(dune)
    _make_landmark("DESERT RACE OUTPOST", Vector3(245, 2.0, 420), Vector3(18, 4, 14), Color(0.53, 0.39, 0.25), Color(0.91, 0.69, 0.32))
    # Snow region in the far north-west, reached by a dedicated road.
    _box("SnowAccessRoad", Vector3(-170, 0.0, -155), Vector3(10, 0.18, 160), Color(0.19, 0.20, 0.22))
    _box("SnowDistrictGround", Vector3(-185, -0.12, -235), Vector3(150, 0.22, 100), Color(0.78, 0.84, 0.88))
    _make_landmark("NORTHERN WINTER PALACE", Vector3(-185, 3.0, -235), Vector3(24, 6, 18), Color(0.75, 0.79, 0.82), Color(0.42, 0.60, 0.75))
    _box("WinterFestivalSquare", Vector3(-145, 0.02, -205), Vector3(34, 0.18, 28), Color(0.84, 0.88, 0.90))
    # A tunnel segment makes the highway continue through the ridge instead of ending at a prop.
    _box("TunnelRoad", Vector3(60, -0.02, -165), Vector3(12, 0.18, 72), Color(0.10, 0.11, 0.12))
    _box("TunnelRoof", Vector3(60, 5.0, -165), Vector3(14, 0.5, 72), Color(0.34, 0.36, 0.37))
    _box("TunnelLeftWall", Vector3(53.2, 2.5, -165), Vector3(0.5, 5, 72), Color(0.38, 0.40, 0.41))
    _box("TunnelRightWall", Vector3(66.8, 2.5, -165), Vector3(0.5, 5, 72), Color(0.38, 0.40, 0.41))
    # V37 open-world extension: connected driveable routes and original districts.
    world_expansion = Node3D.new()
    world_expansion.name = "WorldExpansion"
    world_expansion.set_script(WORLD_EXPANSION)
    add_child(world_expansion)
    world_expansion.call("build_world")

func _streetlight(pos: Vector3) -> void:
    _box("StreetLightPole", pos + Vector3(0,2.6,0), Vector3(0.14,5.2,0.14), Color(0.18,0.20,0.22))
    _box("StreetLightArm", pos + Vector3(0.65,5.0,0), Vector3(1.35,0.12,0.12), Color(0.18,0.20,0.22))
    _box("StreetLightLamp", pos + Vector3(1.22,4.92,0), Vector3(0.55,0.16,0.38), Color(0.96,0.88,0.62))

func _parked_car(pos: Vector3, color: Color, model_id: String = "compact_sedan") -> void:
    # Use the same licensed/in-project GLB fleet as player-owned vehicles.
    # This removes the old box-body/cylinder-wheel traffic placeholders.
    var parked := Node3D.new()
    parked.name = "ParkedVehicle_" + model_id
    parked.position = pos
    add_child(parked)
    var paint_hex := color.to_html(false)
    if not VEHICLE_VISUAL_FACTORY.apply_model(parked, model_id, paint_hex):
        push_warning("[City] parked vehicle model unavailable: " + model_id)

func _make_landmark(label: String, pos: Vector3, size: Vector3, color: Color, accent: Color) -> void:
    _box(label, pos, size, color)
    _box(label + "_Sign", Vector3(pos.x, pos.y + size.y * 0.22, pos.z - size.z / 2.0 - 0.08), Vector3(size.x * 0.62, 0.7, 0.12), accent)
    _box(label + "_Door", Vector3(pos.x, 1.2, pos.z - size.z / 2.0 - 0.09), Vector3(1.5, 2.4, 0.14), Color(0.10, 0.12, 0.15))
    # Front windows and columns make key buildings read as places rather than plain blocks.
    for wx in [-0.32, 0.0, 0.32]:
        _box(label + "_FacadeWindow", Vector3(pos.x + size.x * wx, pos.y + size.y * 0.08, pos.z - size.z / 2.0 - 0.11), Vector3(max(0.7, size.x * 0.13), 1.15, 0.08), Color(0.12, 0.23, 0.31))
    for cx in [-size.x * 0.42, size.x * 0.42]:
        _box(label + "_Column", Vector3(pos.x + cx, 1.35, pos.z - size.z / 2.0 - 0.16), Vector3(0.28, 2.7, 0.3), accent)
    if label == "WISE MOSQUE":
        _box("MosqueDome", Vector3(pos.x, pos.y + size.y / 2.0 + 0.9, pos.z), Vector3(4.5, 1.8, 4.5), Color(0.17, 0.52, 0.45))
        _box("Minaret", Vector3(pos.x + size.x / 2.0 - 0.8, 4.0, pos.z + 1.5), Vector3(1.1, 8.0, 1.1), color)
        _box("MosqueArch", Vector3(pos.x, 1.55, pos.z - size.z / 2.0 - 0.20), Vector3(2.7, 2.9, 0.18), Color(0.15,0.43,0.37))


func _set_ems_ambulance(enabled: bool) -> void:
    if not is_instance_valid(vehicle): return
    if enabled:
        if not ApiClient.access_token.is_empty():
            if active_faction_lease_token.is_empty():
                var dispatch_error: Error = ApiClient.dispatch_faction_vehicle("ems_van")
                if dispatch_error != OK: _set_status("تعذر إخراج مركبة الإسعاف من مرآب الفصيل: " + error_string(dispatch_error))
            return
        VEHICLE_VISUAL_FACTORY.apply_model(vehicle,"ems_van","#F4F4F0")
        vehicle.call("configure_vehicle",VEHICLE_VISUAL_FACTORY.get_model_config("ems_van"),{})
        vehicle.global_position = player.global_position + Vector3(3.0,0.55,0.0)
        vehicle.global_rotation.y = player.global_rotation.y
        vehicle.set("drive_enabled",false)
        _set_status("تم تجهيز سيارة الإسعاف AMB-001. اقترب من المركبة واضغط تفاعل لقيادتها.")
    else:
        if not ApiClient.access_token.is_empty() and not active_faction_lease_token.is_empty():
            ApiClient.return_faction_vehicle(active_faction_lease_token)
        elif ApiClient.access_token.is_empty():
            vehicle.set("drive_enabled",false)
            vehicle.global_position = Vector3(14,0.55,-25)
            vehicle.global_rotation.y = PI

func _build_hospital_exterior() -> void:
    var c := Vector3(14, 0, -14)
    var concrete := Color(0.77,0.81,0.82)
    var glass := Color(0.12,0.28,0.36)
    var red := Color(0.76,0.12,0.16)
    # Use the licensed, textured hospital GLB for the visible exterior.
    # The box bodies below remain invisible gameplay collision volumes only.
    var hospital_visual := USER_MATERIAL_FITTER.create_fitted(
        "res://assets/models/user_pack/new_city_bundle/buildings/hospital_building.glb",
        c + Vector3(0, 0.0, 0),
        Vector3(31.0, 16.0, 27.0)
    )
    if is_instance_valid(hospital_visual):
        hospital_visual.name = "WiseCityHospital_RealisticExterior"
        add_child(hospital_visual)
    else:
        push_warning("Hospital exterior GLB unavailable; keep collision shell and report missing asset.")
    _box_collision_only("Hospital_MainTower",c+Vector3(0,6.2,1.2),Vector3(25,12.4,17),concrete)
    _box_collision_only("Hospital_EmergencyWing",c+Vector3(0,2.5,-10),Vector3(23,5,7),Color(0.88,0.89,0.87))
    _box_collision_only("Hospital_ClinicalWing",c+Vector3(-13.4,4.2,3.5),Vector3(6.2,8.4,14),Color(0.83,0.86,0.86))
    _box_collision_only("Hospital_RoofParapet",c+Vector3(0,12.5,1.2),Vector3(25.5,0.45,17.5),Color(0.59,0.64,0.66))
    _box_collision_only("Hospital_MainCanopy",c+Vector3(0,3.1,-15),Vector3(13,0.42,5.5),red)
    _box_collision_only("Hospital_EntryGlass",c+Vector3(0,1.45,-10.63),Vector3(8.5,2.8,0.18),glass)
    for floor in range(1,5):
        var y := 1.3+float(floor)*2.35
        for x in [-10.0,-6.7,-3.4,3.4,6.7,10.0]:
            _box_collision_only("Hospital_FacadeWindow",c+Vector3(x,y,-7.48),Vector3(2,1.25,0.09),glass)
        _box_collision_only("Hospital_FloorBand",c+Vector3(0,y-0.82,-7.57),Vector3(24.5,0.12,0.16),Color(0.64,0.69,0.70))
    _box("Hospital_AmbulanceBayFloor",c+Vector3(0,0.08,-19.8),Vector3(28,0.16,12),Color(0.29,0.32,0.34))
    for x in [-8.0,8.0]:
        _box("Hospital_BayColumn",c+Vector3(x,2.2,-19.3),Vector3(0.48,4.4,0.5),Color(0.89,0.89,0.85))
    for x in [-10.0,-5.0,5.0,10.0]:
        _box("Hospital_StallLine",c+Vector3(x,0.18,-21.2),Vector3(0.12,0.04,7),Color(0.92,0.88,0.62))
    _box("Hospital_SignBacking",c+Vector3(0,10.8,-7.72),Vector3(14.5,1.35,0.25),Color(0.11,0.25,0.32))
    _box("Hospital_RedCross_H",c+Vector3(0,10.85,-7.9),Vector3(2.2,0.42,0.16),red)
    _box("Hospital_RedCross_V",c+Vector3(0,10.85,-7.92),Vector3(0.42,2.2,0.16),red)
    var sign := Label3D.new()
    sign.text = "WISE CITY GENERAL HOSPITAL\nEMERGENCY  •  24 HOURS"
    sign.position = c+Vector3(0,8.9,-7.7)
    sign.font_size = 34
    sign.modulate = Color(0.88,0.95,0.98)
    add_child(sign)
    var er_sign := Label3D.new()
    er_sign.text = "EMERGENCY  →  AMBULANCE ENTRANCE"
    er_sign.position = c+Vector3(0,4.15,-13.6)
    er_sign.font_size = 30
    er_sign.modulate = Color(1,0.84,0.28)
    add_child(er_sign)

func _tree(pos: Vector3) -> void:
    _box("TreeTrunk", pos + Vector3(0, 1.2, 0), Vector3(0.55, 2.4, 0.55), Color(0.29, 0.18, 0.10))
    var crown := MeshInstance3D.new()
    var sphere := SphereMesh.new()
    sphere.radius = 1.5
    sphere.height = 3.0
    crown.mesh = sphere
    crown.position = pos + Vector3(0, 3.0, 0)
    var mat := StandardMaterial3D.new()
    mat.albedo_color = Color(0.12, 0.35, 0.16)
    crown.material_override = mat
    add_child(crown)

## V26.2 made a new material for every box. Materials are now shared per
## colour, which keeps pixels identical while avoiding needless allocations.
var _box_materials := {}

## Purely decorative boxes (window bands, road markings) carry no collisions and
## no gameplay references, so their geometry is batched into MultiMeshes after
## the world is built. Landmarks, doors, signs and every interactive body stay
## exactly as they are.
const DECO_LABELS := [
    "WindowBand", "FacadeWindow", "Column", "Cornice", "HighwayDash",
    "CrosswalkStripe", "RunwayMarking", "BoulevardDash", "MosqueArch",
    "MosqueDome", "Minaret", "GuardHQ_Floor",
]
var _deco_queue := {}


func _box_material(color: Color) -> StandardMaterial3D:
    var key := color.to_html()
    if _box_materials.has(key):
        return _box_materials[key]
    var material := StandardMaterial3D.new()
    material.albedo_color = color
    material.roughness = 0.84
    _box_materials[key] = material
    return material


func _pbr_texture(file_name: String) -> Texture2D:
    if _pbr_texture_cache.has(file_name):
        return _pbr_texture_cache[file_name]
    var path := PBR_TEXTURE_ROOT + file_name
    var texture: Texture2D = load(path) as Texture2D if ResourceLoader.exists(path) else null
    _pbr_texture_cache[file_name] = texture
    return texture


func _box_surface_profile(label: String) -> String:
    match label:
        "Street", "Boulevard", "Highway", "Runway", "OuterBoulevard", "AirportRunway": return "asphalt"
        "Sidewalk", "Plaza", "Footpath": return "paving"
        "Terrain", "ParkGround", "Grass", "Park": return "grass"
        _: return ""


func _box_material_for_surface(label: String, color: Color) -> StandardMaterial3D:
    var profile := _box_surface_profile(label)
    if profile.is_empty():
        return _box_material(color)
    var key := "%s|%s" % [profile, color.to_html()]
    if _box_materials.has(key):
        return _box_materials[key]
    var texture_sets := {"asphalt": "Asphalt012", "paving": "PavingStones138", "grass": "Grass004"}
    var set_name: String = texture_sets[profile]
    var material := StandardMaterial3D.new()
    MATERIAL_QUALITY.configure_surface(
        material,
        profile,
        _pbr_texture("%s_Color.jpg" % set_name),
        _pbr_texture("%s_NormalGL.jpg" % set_name),
        _pbr_texture("%s_Roughness.jpg" % set_name)
    )
    if material.albedo_texture != null:
        material.albedo_color = color.lightened(0.5) if profile == "grass" else Color.WHITE
    else:
        material.albedo_color = color
    var repeat_scale := 0.12
    if profile == "paving": repeat_scale = 0.22
    if profile == "grass": repeat_scale = 0.10
    material.uv1_scale = Vector3(repeat_scale, repeat_scale, repeat_scale)
    _box_materials[key] = material
    return material


func _box(label: String, pos: Vector3, size: Vector3, color: Color) -> StaticBody3D:
    if label in DECO_LABELS:
        var key := "%s|%s|%s" % [label, str(size), color.to_html()]
        if not _deco_queue.has(key):
            _deco_queue[key] = {"label": label, "size": size, "color": color,
                "spots": [] as Array[Transform3D]}
        _deco_queue[key]["spots"].append(Transform3D(Basis.IDENTITY, pos))
        # A lightweight body keeps the original return value and scene shape.
        var stub := StaticBody3D.new()
        stub.name = label
        stub.position = pos
        add_child(stub)
        return stub
    var body := StaticBody3D.new()
    body.name = label
    body.position = pos
    var mesh_instance := MeshInstance3D.new()
    var mesh := BoxMesh.new()
    mesh.size = size
    mesh_instance.mesh = mesh
    mesh_instance.material_override = _box_material_for_surface(label, color)
    if label in ["Building", "WindowBand", "IndustrialWarehouse", "ResidentialHouse", "HouseRoof", "ShippingContainer", "StreetLightPole", "StreetLightArm", "StreetLightLamp", "TreeTrunk"]:
        mesh_instance.visibility_range_end = 320.0
        mesh_instance.visibility_range_end_margin = 30.0
        mesh_instance.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_DISABLED
    body.add_child(mesh_instance)
    var collision := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = size
    collision.shape = shape
    body.add_child(collision)
    add_child(body)
    return body

func _box_collision_only(label: String, pos: Vector3, size: Vector3, color: Color) -> StaticBody3D:
    var body := _box(label, pos, size, color)
    var visual := body.get_node_or_null("MeshInstance3D") as MeshInstance3D
    if visual != null:
        visual.visible = false
    return body

func _build_player() -> void:
    player = CharacterBody3D.new()
    player.name = "LocalPlayer"
    player.position = Vector3(0, 0.15, 8)
    player.set_script(WALKER_SCRIPT)
    add_child(player)

    var character_visual := Node3D.new()
    character_visual.name = "CharacterVisual"
    character_visual.set_script(CHARACTER_VISUAL_SCRIPT)
    player.add_child(character_visual)

    var collision := CollisionShape3D.new()
    var capsule_shape := CapsuleShape3D.new()
    capsule_shape.radius = 0.4
    capsule_shape.height = 1.85
    collision.shape = capsule_shape
    collision.position.y = 0.95
    player.add_child(collision)

    camera_pivot = Node3D.new()
    camera_pivot.name = "CameraPivot"
    camera_pivot.position.y = 1.45
    player.add_child(camera_pivot)
    camera = Camera3D.new()
    camera.name = "FollowCamera"
    camera.position = Vector3(0, 1.25, 6.8)
    camera.rotation_degrees.x = -11
    camera.fov = 72
    camera.current = true
    camera_pivot.add_child(camera)
    player.camera_pivot = camera_pivot

func _build_pedestrians() -> void:
    # Several independent male/female citizens make the city feel populated
    # even in offline mode. Each uses the same articulated rig as the player.
    # Routes stay on the inner sidewalk lanes of six city blocks.
    # Previous routes cut across road lanes at x/z +/-5; these are now sidewalk-only loops.
    var sidewalk_y := 0.28
    var routes: Array[Array] = [
        [Vector3(-42, sidewalk_y, 5.35), Vector3(-30, sidewalk_y, 5.35), Vector3(-30, sidewalk_y, 18.65), Vector3(-42, sidewalk_y, 18.65)],
        [Vector3(30, sidewalk_y, 5.35), Vector3(42, sidewalk_y, 5.35), Vector3(42, sidewalk_y, 18.65), Vector3(30, sidewalk_y, 18.65)],
        [Vector3(-42, sidewalk_y, -18.65), Vector3(-30, sidewalk_y, -18.65), Vector3(-30, sidewalk_y, -5.35), Vector3(-42, sidewalk_y, -5.35)],
        [Vector3(30, sidewalk_y, -18.65), Vector3(42, sidewalk_y, -18.65), Vector3(42, sidewalk_y, -5.35), Vector3(30, sidewalk_y, -5.35)],
        [Vector3(-18.65, sidewalk_y, 30), Vector3(-5.35, sidewalk_y, 30), Vector3(-5.35, sidewalk_y, 42), Vector3(-18.65, sidewalk_y, 42)],
        [Vector3(5.35, sidewalk_y, -42), Vector3(18.65, sidewalk_y, -42), Vector3(18.65, sidewalk_y, -30), Vector3(5.35, sidewalk_y, -30)]
    ]
    for i in range(routes.size()):
        var pedestrian := CharacterBody3D.new()
        pedestrian.name = "CityPedestrian_%02d" % i
        pedestrian.set_script(PEDESTRIAN_SCRIPT)
        var visual := Node3D.new()
        visual.name = "CharacterVisual"
        visual.set_script(CROWD_NPC_VISUAL_SCRIPT)
        visual.call("set_variant", i)
        pedestrian.add_child(visual)
        var collision := CollisionShape3D.new()
        var shape := CapsuleShape3D.new()
        shape.radius = 0.34
        shape.height = 1.75
        collision.shape = shape
        collision.position.y = 0.88
        pedestrian.add_child(collision)
        add_child(pedestrian)
        var typed_route: Array[Vector3] = []
        for point in routes[i]:
            typed_route.append(point)
        pedestrian.configure(typed_route, 1.25 + float(i % 3) * 0.3, i)
        pedestrians.append(pedestrian)

func _build_vehicle() -> void:
    vehicle = CharacterBody3D.new()
    vehicle.name = "TestCar"
    vehicle.position = Vector3(4, 0.55, 1)
    vehicle.set_script(VEHICLE_SCRIPT)
    add_child(vehicle)
    var collider := CollisionShape3D.new()
    collider.name = "VehicleCollision"
    var shape := BoxShape3D.new()
    shape.size = Vector3(2.0, 1.1, 3.8)
    collider.shape = shape
    collider.position.y = 0.55
    vehicle.add_child(collider)
    VEHICLE_VISUAL_FACTORY.apply_model(vehicle, "compact_sedan")
    vehicle.set("drive_enabled", false)

func _vehicle_box(parent: Node3D, label: String, pos: Vector3, size: Vector3, color: Color) -> void:
    var mi := MeshInstance3D.new()
    mi.name = label
    var mesh := BoxMesh.new()
    mesh.size = size
    mi.mesh = mesh
    mi.position = pos
    var mat := StandardMaterial3D.new()
    mat.albedo_color = color
    mi.material_override = mat
    parent.add_child(mi)

func _vehicle_wheel(parent: Node3D, pos: Vector3) -> void:
    var mi := MeshInstance3D.new()
    var mesh := CylinderMesh.new()
    mesh.top_radius = 0.34
    mesh.bottom_radius = 0.34
    mesh.height = 0.22
    mi.mesh = mesh
    mi.position = pos
    mi.rotation_degrees.z = 90
    var mat := StandardMaterial3D.new()
    mat.albedo_color = Color(0.035, 0.04, 0.045)
    mi.material_override = mat
    parent.add_child(mi)

func _build_hud() -> void:
    var layer := CanvasLayer.new()
    layer.name = "HUD"
    add_child(layer)
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    layer.add_child(root)

    var title := Label.new()
    title.text = "WISE CITY RP  •  V48"
    title.position = Vector2(20, 14)
    title.add_theme_font_size_override("font_size", 23)
    title.add_theme_color_override("font_color", Color.WHITE)
    root.add_child(title)

    status_label = Label.new()
    status_label.position = Vector2(20, 48)
    status_label.text = "جاري تجهيز المدينة..."
    status_label.add_theme_font_size_override("font_size", 15)
    status_label.add_theme_color_override("font_color", Color(1.0, 0.91, 0.65))
    root.add_child(status_label)

    mode_label = Label.new()
    mode_label.position = Vector2(20, 76)
    mode_label.text = "الوضع: مشي"
    mode_label.add_theme_font_size_override("font_size", 16)
    root.add_child(mode_label)

    hint_label = Label.new()
    hint_label.text = "اقترب من المباني للدخول | اسحب يمين الشاشة لتدوير الكاميرا"
    hint_label.position = Vector2(20, 104)
    hint_label.add_theme_font_size_override("font_size", 13)
    hint_label.add_theme_color_override("font_color", Color.WHITE)
    root.add_child(hint_label)

    _button(root, "↑", Vector2(82, -184), Vector2(62, 56), "forward")
    _button(root, "↓", Vector2(82, -54), Vector2(62, 56), "back")
    _button(root, "←", Vector2(18, -119), Vector2(58, 58), "left")
    _button(root, "→", Vector2(150, -119), Vector2(58, 58), "right")
    _button(root, "جري", Vector2(224, -82), Vector2(76, 58), "run")
    _button(root, "قفز", Vector2(224, -150), Vector2(76, 58), "jump")
    _button(root, "دخول/خروج", Vector2(-154, -82), Vector2(132, 58), "interact")
    _button(root, "فرامل", Vector2(-154, -150), Vector2(132, 58), "brake")
    _button(root, "فرملة يد", Vector2(-154, -218), Vector2(132, 58), "handbrake")
    _button(root, "أضواء", Vector2(-154, -286), Vector2(132, 58), "lights")
    _build_rp_menu(root)
    _build_vehicle_panel(root)
    _build_online_panel(root)

func _build_rp_menu(root: Control) -> void:
    var open_button := Button.new()
    open_button.text = "الهاتف"
    open_button.position = Vector2(get_viewport().get_visible_rect().size.x - 190, 18)
    open_button.size = Vector2(170, 48)
    open_button.add_theme_font_size_override("font_size", 17)
    root.add_child(open_button)
    var panel := PanelContainer.new()
    panel.name = "RPPanel"
    rp_panel = panel
    panel.position = Vector2(get_viewport().get_visible_rect().size.x - 300, 76)
    panel.size = Vector2(280, 510)
    panel.visible = false
    root.add_child(panel)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 6)
    panel.add_child(column)
    var heading := Label.new()
    heading.text = "WISE CITY • الهاتف والخدمات"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(heading)
    _menu_item(column, "الملف الشخصي / الحفظ", "profile")
    _menu_item(column, "الخريطة والمواقع", "map")
    _menu_item(column, "الوظائف المدنية", "jobs")
    _menu_item(column, "وظيفة سائق توصيل", "job_delivery")
    _menu_item(column, "وظيفة تاكسي", "job_taxi")
    _menu_item(column, "وظيفة ميكانيكي متنقل", "job_mechanic")
    _menu_item(column, "وظيفة نقل وشحن", "job_trucker")
    _menu_item(column, "الفصائل والتقديم", "factions")
    _menu_item(column, "نظام الجيش والقيادة", "army_system")
    _menu_item(column, "نظام الحرس الجمهوري", "guard_system")
    _menu_item(column, "البنك والمعاملات", "bank")
    _menu_item(column, "نداء الطوارئ", "dispatch")
    _menu_item(column, "استلام آخر بلاغ محلي", "dispatch_accept")
    _menu_item(column, "إغلاق آخر بلاغ محلي", "dispatch_close")
    _menu_item(column, "مزاد السيارات", "auction")
    _menu_item(column, "الأعمال والاستثمارات", "businesses")
    _menu_item(column, "سوق المركبات المستعملة", "used_vehicle_market")
    _menu_item(column, "استيلاء العصابة على المنطقة القريبة", "gang_capture")
    _menu_item(column, "إعدادات الحساسية", "settings")
    _menu_item(column, "بدء مهمة توصيل", "delivery")
    _menu_item(column, "إيداع 500 نقدًا", "deposit")
    _menu_item(column, "سحب 500 من البنك", "withdraw")
    _menu_item(column, "تغيير اسم الشخصية", "rename")
    _menu_item(column, "اختيار فصيل مدني", "factions_select")
    _menu_item(column, "العقارات والممتلكات", "property")
    _menu_item(column, "المخزون والملابس", "inventory")
    _menu_item(column, "الحالة القانونية", "legal")
    _menu_item(column, "سجل البلاغات", "dispatch_list")
    _menu_item(column, "مركباتي", "vehicles")
    _menu_item(column, "مرآب المركبات V19", "vehicle_panel")
    _menu_item(column, "سجل الإدارة المحلي", "audit")
    _menu_item(column, "الحساب والاتصال بالخادم", "online")
    _menu_item(column, "إغلاق القائمة", "close")
    open_button.pressed.connect(func():
        if is_instance_valid(player_experience_ui):
            player_experience_ui.toggle_phone()
        else:
            panel.visible = not panel.visible
    )

func _build_vehicle_panel(root: Control) -> void:
    vehicle_panel = PanelContainer.new()
    vehicle_panel.name = "VehicleGarageV19"
    vehicle_panel.position = Vector2(18, 148)
    vehicle_panel.size = Vector2(390, 535)
    vehicle_panel.visible = false
    root.add_child(vehicle_panel)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    vehicle_panel.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 6)
    scroll.add_child(column)
    var title := Label.new()
    title.text = "مرآب المركبات • الطلاء والترقيات"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(title)
    vehicle_model_select = OptionButton.new()
    var models := [
        ["سيدان وايز • 18,000","compact_sedan"],["هاتشباك اقتصادية • 12,000","economy_hatch"],
        ["سيدان عائلية • 24,000","family_sedan"],["كوبيه رياضية • 68,000","sport_coupe"],
        ["تنفيذية فاخرة • 92,000","luxury_sedan"],["دفع رباعي • 52,000","family_suv"],
        ["طرق وعرة • 46,000","offroad_4x4"],["بيك أب • 36,000","pickup"],
        ["كهربائية • 61,000","electric_sedan"],["دراجة رياضية • 9,000","sport_motorcycle"],
        ["تاكسي • 22,000","taxi_sedan"],["فان توصيل • 29,000","delivery_van"],
        ["حافلة • 90,000","city_bus"],["شاحنة نقل • 110,000","cargo_truck"]
    ]
    for item in models:
        vehicle_model_select.add_item(str(item[0]))
        vehicle_model_select.set_item_metadata(vehicle_model_select.item_count - 1, str(item[1]))
    column.add_child(vehicle_model_select)
    var preview_vehicle_button := Button.new()
    preview_vehicle_button.text = "معاينة شكل المركبة المحددة في العالم"
    preview_vehicle_button.pressed.connect(func():
        if not ApiClient.access_token.is_empty():
            _online_feedback("معاينة الطراز محلياً متاحة قبل تسجيل الدخول؛ استدعاء المركبة المتصلة يتطلب شراءها أو استلامها من الفصيل.")
            return
        var preview_id := str(vehicle_model_select.get_item_metadata(vehicle_model_select.selected))
        if VEHICLE_VISUAL_FACTORY.apply_model(vehicle, preview_id):
            vehicle.call("configure_vehicle", VEHICLE_VISUAL_FACTORY.get_model_config(preview_id), {})
            vehicle.global_position = player.global_position + Vector3(3.0, 0.55, 0.0)
            vehicle.global_rotation.y = player.global_rotation.y
            vehicle.set("drive_enabled", false)
            _online_feedback("تم تحميل معاينة " + preview_id + "؛ اقترب من المركبة واضغط دخول/خروج.")
    )
    column.add_child(preview_vehicle_button)
    var catalog_button := Button.new()
    catalog_button.text = "تحميل كتالوج المركبات من الخادم"
    catalog_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_vehicle_catalog()
        if err != OK: _online_feedback("تعذر تحميل الكتالوج: " + str(err))
    )
    column.add_child(catalog_button)
    var buy_button := Button.new()
    buy_button.text = "شراء المركبة المحددة من البنك"
    buy_button.pressed.connect(func():
        var model_id := str(vehicle_model_select.get_item_metadata(vehicle_model_select.selected))
        var err: Error = ApiClient.buy_vehicle(model_id)
        if err != OK: _online_feedback("تعذر الشراء: سجّل الدخول أو تحقق من رصيد البنك")
    )
    column.add_child(buy_button)
    var mine_button := Button.new()
    mine_button.text = "تحميل مرآبي ومركباتي"
    mine_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_my_vehicles()
        if err != OK: _online_feedback("تعذر تحميل المرآب: " + str(err))
    )
    column.add_child(mine_button)
    vehicle_id_input = LineEdit.new()
    vehicle_id_input.placeholder_text = "رقم المركبة من المرآب"
    vehicle_id_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(vehicle_id_input)
    var spawn_button := Button.new()
    spawn_button.text = "استدعاء المركبة بتأجير قيادة خادمي"
    spawn_button.pressed.connect(func():
        var err: Error = ApiClient.spawn_owned_vehicle(int(vehicle_id_input.text))
        if err != OK: _online_feedback("تعذر الاستدعاء: تحقق من الملكية أو من عدم وجود مركبة نشطة")
    )
    column.add_child(spawn_button)
    var store_button := Button.new()
    store_button.text = "إرجاع المركبة الحالية للمرآب"
    store_button.pressed.connect(func():
        var err: Error = ApiClient.store_owned_vehicle(active_server_vehicle_id, active_vehicle_lease_token)
        if err != OK: _online_feedback("لا توجد مركبة خادمية نشطة أو يوجد طلب جارٍ")
    )
    column.add_child(store_button)
    var lock_button := Button.new()
    lock_button.text = "قفل المركبة الحالية"
    lock_button.pressed.connect(func():
        var err: Error = ApiClient.set_owned_vehicle_lock(int(vehicle_id_input.text), true)
        if err != OK: _online_feedback("تعذر قفل المركبة")
    )
    column.add_child(lock_button)
    var unlock_button := Button.new()
    unlock_button.text = "فتح قفل المركبة الحالية"
    unlock_button.pressed.connect(func():
        var err: Error = ApiClient.set_owned_vehicle_lock(int(vehicle_id_input.text), false)
        if err != OK: _online_feedback("تعذر فتح القفل")
    )
    column.add_child(unlock_button)
    vehicle_color_input = LineEdit.new()
    vehicle_color_input.placeholder_text = "اللون HEX مثال #D02020"
    vehicle_color_input.text = "#D02020"
    column.add_child(vehicle_color_input)
    var customize_button := Button.new()
    customize_button.text = "تغيير لون المركبة المحفوظة"
    customize_button.pressed.connect(func():
        var err: Error = ApiClient.customize_owned_vehicle(int(vehicle_id_input.text), {"color":vehicle_color_input.text.strip_edges()})
        if err != OK: _online_feedback("تعذر تغيير اللون: خزّن المركبة أو تحقق من الرصيد")
    )
    column.add_child(customize_button)
    var tuning_title := Label.new()
    tuning_title.text = "ضبط الأداء • تتطلب تخزين المركبة • WC$"
    tuning_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(tuning_title)
    var tuning_options := [
        ["المحرك +1 • 2,400 (تزداد كل مستوى)", "engine"],
        ["الفرامل +1 • 1,600 (تزداد كل مستوى)", "brakes"],
        ["التعليق +1 • 1,800 (تزداد كل مستوى)", "suspension"],
        ["الأداء +1 • 3,000 (تزداد كل مستوى)", "performance"],
    ]
    for tuning_option in tuning_options:
        var tuning_button := Button.new()
        tuning_button.text = str(tuning_option[0])
        var upgrade_id := str(tuning_option[1])
        tuning_button.pressed.connect(func():
            var err: Error = ApiClient.upgrade_owned_vehicle(int(vehicle_id_input.text), upgrade_id)
            if err != OK:
                _online_feedback("تعذر طلب الترقية؛ تحقق من رقم المركبة والرصيد، وتأكد من تخزينها وأن مستواها أقل من 5.")
        )
        column.add_child(tuning_button)
    var insurance_button := Button.new()
    insurance_button.text = "تجديد التأمين أسبوعاً"
    insurance_button.pressed.connect(func():
        var err: Error = ApiClient.insure_owned_vehicle(int(vehicle_id_input.text), "renew")
        if err != OK: _online_feedback("تعذر تجديد التأمين")
    )
    column.add_child(insurance_button)
    vehicle_buyer_input = LineEdit.new()
    vehicle_buyer_input.placeholder_text = "رقم حساب المشتري"
    vehicle_buyer_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(vehicle_buyer_input)
    vehicle_price_input = LineEdit.new()
    vehicle_price_input.placeholder_text = "سعر البيع من البنك"
    vehicle_price_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(vehicle_price_input)
    var offer_button := Button.new()
    offer_button.text = "إنشاء عرض بيع للمشتري المحدد"
    offer_button.pressed.connect(func():
        var err: Error = ApiClient.create_vehicle_sale_offer(int(vehicle_id_input.text), int(vehicle_buyer_input.text), int(vehicle_price_input.text))
        if err != OK: _online_feedback("تعذر إنشاء عرض البيع")
    )
    column.add_child(offer_button)
    vehicle_offer_input = LineEdit.new()
    vehicle_offer_input.placeholder_text = "رقم عرض البيع لتأكيده"
    vehicle_offer_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(vehicle_offer_input)
    var confirm_sale_button := Button.new()
    confirm_sale_button.text = "تأكيد البيع/الشراء للطرف المسجّل"
    confirm_sale_button.pressed.connect(func():
        var err: Error = ApiClient.confirm_vehicle_sale_offer(int(vehicle_offer_input.text))
        if err != OK: _online_feedback("تعذر التأكيد: الطرفان المحددان فقط يستطيعان التأكيد")
    )
    column.add_child(confirm_sale_button)
    var offers_button := Button.new()
    offers_button.text = "عروض البيع بانتظار تأكيد الطرفين"
    offers_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_vehicle_sale_offers()
        if err != OK: _online_feedback("تعذر تحميل عروض البيع")
    )
    column.add_child(offers_button)
    faction_model_select = OptionButton.new()
    for item in [["شرطة سيدان","police_sedan"],["شرطة SUV","police_suv"],["SWAT","swat_van"],["الجيش","army_transport"],["الحرس","guard_suv"],["إسعاف","ems_van"],["إطفاء","fire_engine"],["ميكانيكي","mechanic_tow"],["تاكسي","taxi_minivan"]]:
        faction_model_select.add_item(str(item[0]))
        faction_model_select.set_item_metadata(faction_model_select.item_count - 1, str(item[1]))
    column.add_child(faction_model_select)
    var preview_faction_button := Button.new()
    preview_faction_button.text = "معاينة مركبة الفصيل المحددة"
    preview_faction_button.pressed.connect(func():
        if not ApiClient.access_token.is_empty():
            _online_feedback("معاينة مركبات الفصائل محلياً متاحة في وضع اللعب المحلي؛ الاستلام المتصل يتطلب عضوية ودواماً وصلاحية.")
            return
        var preview_id := str(faction_model_select.get_item_metadata(faction_model_select.selected))
        if VEHICLE_VISUAL_FACTORY.apply_model(vehicle, preview_id):
            vehicle.call("configure_vehicle", VEHICLE_VISUAL_FACTORY.get_model_config(preview_id), {})
            vehicle.global_position = player.global_position + Vector3(3.0, 0.55, 0.0)
            vehicle.global_rotation.y = player.global_rotation.y
            vehicle.set("drive_enabled", false)
            _online_feedback("تم تحميل معاينة مركبة الفصيل " + preview_id + ".")
    )
    column.add_child(preview_faction_button)
    var faction_catalog_button := Button.new()
    faction_catalog_button.text = "عرض مرآب الفصيل المصرح"
    faction_catalog_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_faction_vehicle_garage()
        if err != OK: _online_feedback("مرآب الفصيل يتطلب عضوية مقبولة وعلى رأس العمل")
    )
    column.add_child(faction_catalog_button)
    var faction_dispatch_button := Button.new()
    faction_dispatch_button.text = "استلام مركبة فصيل"
    faction_dispatch_button.pressed.connect(func():
        if active_server_vehicle_id > 0 or not active_faction_lease_token.is_empty():
            _online_feedback("أعد المركبة الحالية أولاً قبل استلام مركبة فصيل أخرى.")
            return
        var model_id := str(faction_model_select.get_item_metadata(faction_model_select.selected))
        var err: Error = ApiClient.dispatch_faction_vehicle(model_id)
        if err != OK: _online_feedback("مركبة الفصيل غير متاحة لهذه الرتبة أو الفصيلة")
    )
    column.add_child(faction_dispatch_button)
    var faction_return_button := Button.new()
    faction_return_button.text = "إعادة مركبة الفصيل"
    faction_return_button.pressed.connect(func():
        var err: Error = ApiClient.return_faction_vehicle(active_faction_lease_token)
        if err != OK: _online_feedback("لا توجد عهدة فصيل نشطة")
    )
    column.add_child(faction_return_button)
    var close_button := Button.new()
    close_button.text = "إغلاق المرآب"
    close_button.pressed.connect(func(): vehicle_panel.visible = false)
    column.add_child(close_button)


func _build_online_panel(root: Control) -> void:
    online_panel = PanelContainer.new()
    online_panel.name = "OnlineAccountPanel"
    online_panel.position = Vector2(get_viewport().get_visible_rect().size.x - 340, 132)
    online_panel.size = Vector2(320, 540)
    online_panel.visible = false
    root.add_child(online_panel)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    online_panel.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 7)
    scroll.add_child(column)
    var heading := Label.new()
    heading.text = "الحساب والاتصال بالخادم"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(heading)
    online_status_label = Label.new()
    online_status_label.text = "الخادم غير متصل — أدخل عنوان API المنشور"
    online_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(online_status_label)
    online_url_input = LineEdit.new()
    online_url_input.placeholder_text = "https://api.example.com"
    online_url_input.text = ApiClient.api_base_url
    column.add_child(online_url_input)
    var save_url := Button.new()
    save_url.text = "حفظ عنوان الخادم"
    save_url.pressed.connect(func():
        var ok: bool = ApiClient.configure_server(online_url_input.text)
        _online_feedback("تم حفظ العنوان" if ok else "عنوان غير صالح؛ استعمل http:// أو https://")
    )
    column.add_child(save_url)
    online_name_input = LineEdit.new()
    online_name_input.placeholder_text = "اسم الشخصية (للتسجيل)"
    column.add_child(online_name_input)
    online_email_input = LineEdit.new()
    online_email_input.placeholder_text = "البريد الإلكتروني"
    online_email_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_EMAIL_ADDRESS
    column.add_child(online_email_input)
    online_password_input = LineEdit.new()
    online_password_input.placeholder_text = "كلمة المرور — 10 أحرف على الأقل"
    online_password_input.secret = true
    column.add_child(online_password_input)
    var register_button := Button.new()
    register_button.text = "إنشاء حساب"
    register_button.pressed.connect(func():
        var err: Error = ApiClient.register_account(online_email_input.text, online_password_input.text, online_name_input.text)
        if err != OK: _online_feedback("تعذر إرسال الطلب: " + str(err))
    )
    column.add_child(register_button)
    var login_button := Button.new()
    login_button.text = "تسجيل الدخول"
    login_button.pressed.connect(func():
        var err: Error = ApiClient.login(online_email_input.text, online_password_input.text)
        if err != OK: _online_feedback("تعذر إرسال الطلب: " + str(err))
    )
    column.add_child(login_button)
    var profile_button := Button.new()
    profile_button.text = "تحميل ملفي المحفوظ من الخادم"
    profile_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_profile()
        if err != OK: _online_feedback("سجّل الدخول أولاً أو تحقق من الاتصال")
    )
    column.add_child(profile_button)
    var save_position_button := Button.new()
    save_position_button.text = "حفظ موقعي على الخادم"
    save_position_button.pressed.connect(func():
        var target := vehicle if in_vehicle else player
        var err: Error = ApiClient.save_player_position(target.global_position, target.rotation.y)
        if err != OK: _online_feedback("تعذر حفظ الموقع: تحقق من تسجيل الدخول")
    )
    column.add_child(save_position_button)
    var world_button := Button.new()
    world_button.text = "دخول العالم الجماعي المباشر"
    world_button.pressed.connect(func():
        var err: Error = ApiClient.start_world_session("main")
        if err != OK: _online_feedback("تعذر الاتصال بالعالم الجماعي")
    )
    column.add_child(world_button)
    var jobs_button := Button.new()
    jobs_button.text = "تحميل قائمة الوظائف من الخادم"
    jobs_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_jobs()
        if err != OK: _online_feedback("تعذر تحميل الوظائف")
    )
    column.add_child(jobs_button)
    var accept_job_button := Button.new()
    accept_job_button.text = "الالتحاق بوظيفة سائق توصيل"
    accept_job_button.pressed.connect(func():
        var err: Error = ApiClient.accept_job("delivery_driver")
        if err != OK: _online_feedback("سجّل الدخول لاختيار الوظيفة")
    )
    column.add_child(accept_job_button)
    var start_job_button := Button.new()
    start_job_button.text = "بدء مهمة عمل محفوظة بالخادم"
    start_job_button.pressed.connect(func():
        var err: Error = ApiClient.start_job()
        if err != OK: _online_feedback("اختر وظيفة أولاً أو تحقق من وجود مهمة نشطة")
    )
    column.add_child(start_job_button)
    var complete_job_button := Button.new()
    complete_job_button.text = "إنهاء المهمة واستلام الراتب"
    complete_job_button.pressed.connect(func():
        var err: Error = ApiClient.complete_job()
        if err != OK: _online_feedback("لا توجد مهمة قابلة للإكمال؛ يجب أن تستمر 30 ثانية على الأقل")
    )
    column.add_child(complete_job_button)
    var faction_button := Button.new()
    faction_button.text = "تقديم طلب انضمام للشرطة"
    faction_button.pressed.connect(func():
        var err: Error = ApiClient.apply_to_faction("police", "طلب انضمام من داخل اللعبة")
        if err != OK: _online_feedback("تعذر تقديم الطلب أو لديك طلب قيد الانتظار")
    )
    column.add_child(faction_button)
    var shop_button := Button.new()
    shop_button.text = "شراء ماء من المتجر"
    shop_button.pressed.connect(func():
        var err: Error = ApiClient.buy_shop_item("water")
        if err != OK: _online_feedback("تعذر الشراء؛ تحقق من تسجيل الدخول والرصيد")
    )
    column.add_child(shop_button)
    var vehicle_buy_button := Button.new()
    vehicle_buy_button.text = "شراء سيارة البداية"
    vehicle_buy_button.pressed.connect(func():
        var err: Error = ApiClient.buy_vehicle("compact_sedan")
        if err != OK: _online_feedback("تعذر شراء السيارة؛ تحقق من رصيد البنك")
    )
    column.add_child(vehicle_buy_button)
    var property_buy_button := Button.new()
    property_buy_button.text = "شراء شقة البداية"
    property_buy_button.pressed.connect(func():
        var err: Error = ApiClient.buy_property("studio_01")
        if err != OK: _online_feedback("تعذر شراء العقار؛ تحقق من رصيد البنك")
    )
    column.add_child(property_buy_button)
    var chat_title := Label.new()
    chat_title.text = "الدردشة المتصلة بالخادم"
    column.add_child(chat_title)
    chat_channel_select = OptionButton.new()
    for channel_data in [["عام", "general"], ["الفصيل", "faction"], ["العصابة", "gang"], ["بيع وشراء", "buy_sell"], ["خاص", "private"]]:
        chat_channel_select.add_item(channel_data[0])
        chat_channel_select.set_item_metadata(chat_channel_select.item_count - 1, channel_data[1])
    column.add_child(chat_channel_select)
    chat_message_input = LineEdit.new()
    chat_message_input.placeholder_text = "اكتب رسالتك"
    column.add_child(chat_message_input)
    chat_recipient_input = LineEdit.new()
    chat_recipient_input.placeholder_text = "رقم حساب المستلم للرسائل الخاصة"
    chat_recipient_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(chat_recipient_input)
    var chat_send_button := Button.new()
    chat_send_button.text = "إرسال رسالة"
    chat_send_button.pressed.connect(func():
        var channel := str(chat_channel_select.get_item_metadata(chat_channel_select.selected))
        var err: Error = ApiClient.send_chat(channel, chat_message_input.text, int(chat_recipient_input.text))
        if err != OK: _online_feedback("تعذر إرسال الرسالة؛ تحقق من تسجيل الدخول أو صلاحية القناة")
    )
    column.add_child(chat_send_button)
    var chat_load_button := Button.new()
    chat_load_button.text = "تحميل رسائل القناة"
    chat_load_button.pressed.connect(func():
        var channel := str(chat_channel_select.get_item_metadata(chat_channel_select.selected))
        var err: Error = ApiClient.fetch_chat(channel)
        if err != OK: _online_feedback("تعذر تحميل المحادثة")
    )
    column.add_child(chat_load_button)
    ticket_subject_input = LineEdit.new()
    ticket_subject_input.placeholder_text = "عنوان تذكرة الدعم"
    column.add_child(ticket_subject_input)
    ticket_message_input = LineEdit.new()
    ticket_message_input.placeholder_text = "اشرح مشكلتك (5 أحرف على الأقل)"
    column.add_child(ticket_message_input)
    var ticket_button := Button.new()
    ticket_button.text = "إرسال تذكرة للدعم"
    ticket_button.pressed.connect(func():
        var err: Error = ApiClient.create_support_ticket(ticket_subject_input.text, ticket_message_input.text)
        if err != OK: _online_feedback("تعذر إرسال التذكرة؛ سجّل الدخول وأكمل البيانات")
    )
    column.add_child(ticket_button)
    var admin_tickets_button := Button.new()
    admin_tickets_button.text = "عرض تذاكر اللاعبين (الإدارة)"
    admin_tickets_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_admin_tickets()
        if err != OK: _online_feedback("هذه الخاصية للإدارة المصرح لها فقط")
    )
    column.add_child(admin_tickets_button)
    admin_ticket_id_input = LineEdit.new()
    admin_ticket_id_input.placeholder_text = "رقم التذكرة لتحديثها"
    admin_ticket_id_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(admin_ticket_id_input)
    admin_ticket_status_select = OptionButton.new()
    admin_ticket_status_select.add_item("قيد المعالجة")
    admin_ticket_status_select.set_item_metadata(0, "in_progress")
    admin_ticket_status_select.add_item("مغلقة")
    admin_ticket_status_select.set_item_metadata(1, "closed")
    column.add_child(admin_ticket_status_select)
    var ticket_update_button := Button.new()
    ticket_update_button.text = "تحديث حالة التذكرة"
    ticket_update_button.pressed.connect(func():
        var ticket_id := int(admin_ticket_id_input.text)
        if ticket_id <= 0:
            _online_feedback("أدخل رقم تذكرة صحيحاً")
            return
        var state := str(admin_ticket_status_select.get_item_metadata(admin_ticket_status_select.selected))
        var err: Error = ApiClient.update_support_ticket(ticket_id, state)
        if err != OK: _online_feedback("تحديث التذكرة متاح للإدارة فقط")
    )
    column.add_child(ticket_update_button)
    var admin_title := Label.new()
    admin_title.text = "إدارة الخادم — للمصرّح لهم فقط"
    column.add_child(admin_title)
    admin_target_input = LineEdit.new()
    admin_target_input.placeholder_text = "رقم حساب اللاعب المستهدف"
    admin_target_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(admin_target_input)
    admin_action_select = OptionButton.new()
    var admin_actions := [["تحذير", "warn"], ["كتم", "mute"], ["رفع الكتم", "unmute"], ["سجن", "jail"], ["طرد", "kick"], ["حظر", "ban"], ["رفع الحظر", "unban"]]
    for action_data in admin_actions:
        admin_action_select.add_item(action_data[0])
        admin_action_select.set_item_metadata(admin_action_select.item_count - 1, action_data[1])
    column.add_child(admin_action_select)
    admin_reason_input = LineEdit.new()
    admin_reason_input.placeholder_text = "سبب الإجراء (إجباري)"
    column.add_child(admin_reason_input)
    var admin_send := Button.new()
    admin_send.text = "تنفيذ الإجراء وتسجيله بالخادم"
    admin_send.pressed.connect(func():
        var target_id := int(admin_target_input.text)
        var reason := admin_reason_input.text.strip_edges()
        if target_id <= 0 or reason.length() < 3:
            _online_feedback("أدخل رقم حساب صحيحاً وسبباً من 3 أحرف على الأقل")
            return
        var action := str(admin_action_select.get_item_metadata(admin_action_select.selected))
        var err: Error = ApiClient.submit_admin_action(target_id, action, reason)
        if err != OK: _online_feedback("تعذر إرسال إجراء الإدارة: " + str(err))
    )
    column.add_child(admin_send)
    var dashboards_title := Label.new()
    dashboards_title.text = "مراكز V26.1 التشغيلية — متصلة بالخادم وليست واجهات شكلية"
    dashboards_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    column.add_child(dashboards_title)
    var admin_dashboard_button := Button.new()
    admin_dashboard_button.text = "فتح لوحة الإدارة العربية الكاملة"
    admin_dashboard_button.pressed.connect(func():
        online_panel.visible = false
        if is_instance_valid(admin_dashboard): admin_dashboard.call("open")
    )
    column.add_child(admin_dashboard_button)
    var v26_dashboard_button := Button.new()
    v26_dashboard_button.text = "فتح مركز العلاقات والعالم V26"
    v26_dashboard_button.pressed.connect(func():
        online_panel.visible = false
        if is_instance_valid(v26_social_dashboard): v26_social_dashboard.call("open")
    )
    column.add_child(v26_dashboard_button)
    var close_button := Button.new()
    close_button.text = "إغلاق"
    close_button.pressed.connect(func(): online_panel.visible = false)
    column.add_child(close_button)

func _on_player_entered_world() -> void:
    if not ApiClient.access_token.is_empty():
        var err: Error = ApiClient.start_world_session("main")
        if err != OK:
            _set_status("تم تحميل الشخصية، لكن تعذر بدء جلسة العالم: " + str(err))
        else:
            _set_status("اكتملت رحلة الدخول — جارٍ الاتصال بالعالم الجماعي")
    else:
        var saved_position: Array = GameCore.profile.get("last_spawn", [])
        if saved_position.size() >= 3:
            var candidate := Vector3(float(saved_position[0]), float(saved_position[1]), float(saved_position[2]))
            if absf(candidate.x) < 260.0 and absf(candidate.z) < 260.0 and candidate.y >= -5.0 and candidate.y < 100.0:
                player.global_position = candidate
        _set_status("دخلت العالم المحلي — الحفظ الجماعي يحتاج حساباً وخادماً")

func _apply_saved_appearance(data: Dictionary) -> void:
    var visual := player.get_node_or_null("CharacterVisual")
    if visual and visual.has_method("apply_appearance"):
        visual.call("apply_appearance", data)
    _refresh_player_uniform()

func _refresh_player_uniform() -> void:
    if not is_instance_valid(player):
        return
    var visual := player.get_node_or_null("CharacterVisual")
    if not visual:
        return
    var faction := str(GameCore.profile.get("faction_id", GameCore.profile.get("faction", "Civilian"))).strip_edges().to_lower()
    var rank := int(GameCore.profile.get("faction_rank", GameCore.profile.get("rank", GameCore.profile.get("police_rank", 0))))
    var unit := str(GameCore.profile.get("faction_unit", GameCore.profile.get("unit_id", GameCore.profile.get("police_unit", "general"))))
    var on_duty := bool(GameCore.profile.get("faction_on_duty", GameCore.profile.get("police_on_duty", false))) or ApiClient.access_token.is_empty()
    var on_leave := bool(GameCore.profile.get("faction_on_leave", GameCore.profile.get("police_on_leave", false)))
    var uniform_data := GameCore.profile.duplicate(true)
    uniform_data["faction_id"] = faction
    uniform_data["rank"] = rank
    uniform_data["unit_id"] = unit
    uniform_data["on_duty"] = on_duty and not on_leave
    uniform_data["on_leave"] = on_leave
    if visual.has_method("use_supplied_role_model"):
        visual.call("use_supplied_role_model", uniform_data)
    if visual.has_method("apply_official_uniform"):
        visual.call("apply_official_uniform", uniform_data)

func _on_api_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if is_instance_valid(ems_hospital): ems_hospital.call("handle_api_result", operation, success, payload)
    if not success:
        if operation == "v40_faction_profile" and pending_swat_briefing:
            pending_swat_briefing = false
            _set_status("تعذر تحميل ملف وحدة SWAT: " + str(payload.get("detail", "خطأ اتصال")))
            return
        if operation == "v27_faction_roster" and pending_faction_command_panel:
            pending_faction_command_panel = false
            _set_status("تعذر تحميل قائمة أعضاء الفصيل: " + str(payload.get("detail", "خطأ اتصال")))
            return
        if operation == "v40_faction_appoint":
            _set_status("رفض الخادم التعيين: " + str(payload.get("detail", "تحقق من الرتبة والوحدة وصلاحيتك")))
            return
        if operation == "faction_membership":
            GameCore.profile.police_on_duty = false
            _refresh_player_uniform()
        if operation == "v27_faction_room_access":
            if not pending_hq_action.is_empty():
                pending_hq_action = ""
                pending_hq_floor = -1
                _set_status("رفض الخادم صلاحية مركز الشرطة: " + str(payload.get("detail", "تعذر التحقق")))
                return
            pending_landmark.clear()
            pending_landmark_access = false
            _set_status("رفض الخادم دخول المبنى: " + str(payload.get("detail", "تعذر التحقق من صلاحية الدخول")))
            return
        _online_feedback("فشل " + operation + ": " + str(payload.get("detail", payload)))
        return
    match operation:
        "register", "login":
            _online_feedback("تم التحقق من الحساب. جارٍ تحميل بيانات اللاعب...")
            ApiClient.fetch_profile()
        "profile":
            var profile_data: Dictionary = payload.get("profile", {})
            for key in ["faction", "rank", "police_rank", "unit_id", "police_unit", "leadership_role", "irc_badge"]:
                if profile_data.has(key): GameCore.profile[key] = profile_data[key]
            if not ApiClient.access_token.is_empty():
                GameCore.profile.police_on_duty = false
            var saved_position: Array = profile_data.get("last_position", [0.0, 0.15, 8.0])
            if saved_position.size() >= 3 and is_instance_valid(player):
                player.global_position = Vector3(float(saved_position[0]), float(saved_position[1]), float(saved_position[2]))
            _online_feedback("تم تحميل الملف: " + str(profile_data.get("display_name", "")) + " | البنك: " + str(profile_data.get("bank", 0)))
            if not ApiClient.access_token.is_empty():
                ApiClient.fetch_faction_membership()
                ApiClient.fetch_v40_faction_profile()
            _refresh_player_uniform()
        "faction_membership":
            if bool(payload.get("member", false)):
                var faction_id := str(payload.get("faction", "")).to_lower()
                var faction_labels := {"police":"Police", "army":"Army", "republican_guard":"Republican Guard", "ems":"EMS", "mechanic":"Mechanic", "taxi":"Taxi", "media":"Media", "government":"Government", "gang":"Gang"}
                GameCore.profile.faction = str(faction_labels.get(faction_id, "Civilian"))
                if faction_id == "police":
                    # Backend faction ranks are 1-based (rank 1 = trainee); the
                    # character uniform registry uses 0-based rank IDs.
                    GameCore.profile.police_rank = clampi(int(payload.get("rank", 1)) - 1, 0, 13)
                    GameCore.profile.police_unit = str(payload.get("unit_id", "general"))
                    GameCore.profile.police_on_duty = bool(payload.get("on_duty", false))
                    GameCore.profile.police_on_leave = bool(payload.get("on_leave", false))
                    GameCore.profile.leave_ends_at = int(payload.get("leave_ends_at", 0))
                else:
                    GameCore.profile.police_on_duty = false
                    GameCore.profile.police_on_leave = false
                    GameCore.profile.leave_ends_at = 0
            else:
                GameCore.profile.faction = "Civilian"
                GameCore.profile.police_rank = 0
                GameCore.profile.police_unit = ""
                GameCore.profile.police_on_duty = false
                GameCore.profile.police_on_leave = false
                GameCore.profile.leave_ends_at = 0
            _refresh_player_uniform()
        "v27_faction_roster":
            if pending_faction_command_panel:
                pending_faction_command_panel = false
                _show_faction_command_panel(payload)
        "v40_faction_appoint":
            _set_status("تم حفظ التعيين في سجل الفصيل من الخادم. جارٍ تحديث القائمة...")
            pending_faction_command_panel = true
            var updated_roster_error: Error = ApiClient.fetch_v27_faction_roster()
            if updated_roster_error != OK:
                pending_faction_command_panel = false
                _set_status("تم التعيين، لكن تعذر تحديث القائمة: " + str(updated_roster_error))
        "v40_faction_profile":
            if pending_swat_briefing:
                pending_swat_briefing = false
                _show_swat_briefing_panel(payload)
            var v40_member := bool(payload.get("member", false))
            if v40_member:
                var v40_faction_id := str(payload.get("faction_id", "")).to_lower()
                var v40_labels := {"police":"Police", "army":"Army", "republican_guard":"Republican Guard", "ems":"EMS"}
                GameCore.profile.faction = str(v40_labels.get(v40_faction_id, "Civilian"))
                GameCore.profile.faction_id = v40_faction_id
                GameCore.profile.faction_rank = int(payload.get("rank", 1))
                GameCore.profile.faction_unit = str(payload.get("unit_id", "general"))
                GameCore.profile.faction_on_duty = bool(payload.get("on_duty", false))
                GameCore.profile.faction_on_leave = bool(payload.get("on_leave", false))
                GameCore.profile.leave_ends_at = int(payload.get("leave_ends_at", 0)) if GameCore.profile.faction_on_leave else 0
                GameCore.profile.official_uniform = payload.get("uniform", {})
                if v40_faction_id == "police":
                    GameCore.profile.police_rank = clampi(int(payload.get("rank", 1)) - 1, 0, 13)
                    GameCore.profile.police_unit = str(payload.get("unit_id", "general"))
                    GameCore.profile.police_on_duty = bool(payload.get("on_duty", false))
                    GameCore.profile.police_on_leave = bool(payload.get("on_leave", false))
            else:
                GameCore.profile.faction = "Civilian"
                GameCore.profile.faction_on_duty = false
                GameCore.profile.faction_on_leave = false
                GameCore.profile.police_on_duty = false
                GameCore.profile.police_on_leave = false
            _refresh_player_uniform()
        "faction_leave_request": _online_feedback("تم إرسال طلب الإجازة إلى قيادة الفصيل.")
        "faction_leave_status":
            GameCore.profile.police_on_leave = bool(payload.get("on_leave", false))
            GameCore.profile.leave_ends_at = int(payload.get("ends_at", 0)) if GameCore.profile.police_on_leave else 0
            _refresh_player_uniform()
        "faction_leave_pending": _show_faction_leave_requests(payload)
        "faction_leave_review":
            _online_feedback("تم تسجيل قرار قيادة الفصيل بشأن الإجازة.")
            ApiClient.fetch_pending_faction_leaves()
        "transfer": _online_feedback("تم التحويل البنكي على الخادم.")
        "admin_action": _online_feedback("تم تنفيذ/تسجيل إجراء الإدارة حسب نوعه.")
        "save_position": _online_feedback("تم حفظ موقع الشخصية على الخادم.")
        "jobs": _online_feedback("قائمة الوظائف من الخادم: " + str(payload.get("items", [])))
        "start_job": _online_feedback("بدأت مهمة العمل رقم " + str(payload.get("run_id", "")) + "؛ أكملها بعد 30 ثانية على الأقل.")
        "complete_job": _online_feedback("اكتملت المهمة! مكافأتك: " + str(payload.get("reward", 0)) + " نقداً.")
        "faction_apply": _online_feedback("تم إرسال طلب الانضمام للفصيل للإدارة.")
        "v27_faction_duty_start":
            GameCore.profile.police_on_duty = true
            _refresh_player_uniform()
            _online_feedback("تم تسجيل بدء الدوام الشرطي على الخادم وتحديث الزي.")
        "v27_faction_duty_end":
            GameCore.profile.police_on_duty = false
            _refresh_player_uniform()
            _online_feedback("تم تسجيل نهاية الدوام الشرطي على الخادم وإخفاء تجهيزات الدوام.")
        "v27_faction_tasks": _show_faction_task_board(payload)
        "v27_faction_task_claim":
            _online_feedback("تم حجز المهمة للفصيل على الخادم. جارٍ تحديث لوحة المهام.")
            ApiClient.fetch_v27_faction_tasks()
        "v27_faction_task_complete":
            _online_feedback("تم حفظ تقرير المهمة واحتساب النقاط المؤهلة على الخادم.")
            ApiClient.fetch_v27_faction_tasks()
        "v27_faction_fleet": _show_faction_fleet(payload)
        "v27_faction_vehicle_return": _online_feedback("تم تسجيل إرجاع مركبة الفصيل وإقفال عهدتها على الخادم.")
        "my_fines": _show_police_fines(payload)
        "pay_fine":
            _online_feedback("تم تسجيل تسوية المخالفة على الخادم.")
            ApiClient.fetch_my_fines()
        "dispatch_list": _show_dispatch_calls(payload)
        "dispatch_update":
            _online_feedback("تم تحديث حالة البلاغ على الخادم.")
            ApiClient.fetch_dispatch_calls("police")
        "court_cases": _show_court_cases(payload)
        "court_file":
            _online_feedback("تم إنشاء ملف القضية على الخادم رقم " + str(payload.get("case_id", "")))
            ApiClient.fetch_court_cases()
        "court_evidence":
            _online_feedback("تم تسجيل الدليل وإرفاقه بسجل القضية على الخادم.")
            ApiClient.fetch_court_cases()
        "v23_police_equipment_catalog": _show_police_equipment(payload)
        "v23_police_equipment_purchase":
            _online_feedback("تم شراء العنصر بنقاط الشرطة. الرصيد المتبقي: " + str(payload.get("points", 0)))
            ApiClient.fetch_v23_police_equipment_catalog()
        "v23_police_equipment_issue":
            _online_feedback("استلمت عهدة " + str(payload.get("item_id", "")) + "؛ تعاد تلقائياً عند إنهاء الدوام.")
            ApiClient.fetch_v23_police_equipment_catalog()
        "v23_police_equipment_return":
            _online_feedback("تم إرجاع العهدة إلى مخزون الشرطة.")
            ApiClient.fetch_v23_police_equipment_catalog()
        "v23_police_points": _online_feedback("رصيد نقاط الشرطة: " + str(payload.get("points", 0)))
        "v23_training_exam": _show_faction_training_exam(payload)
        "v23_training_submit": _online_feedback("نتيجة التدريب: %d/%d — %s" % [int(payload.get("score", 0)), int(payload.get("total", 0)), "اجتياز مسجل على الخادم" if bool(payload.get("passed", false)) else "لم تجتز الاختبار؛ يمكنك المحاولة مرة أخرى"])
        "v23_police_custody_self": _show_police_custody_panel(payload, false)
        "v23_police_custody_roster": _show_police_custody_panel(payload, true)
        "v23_police_custody_book":
            _online_feedback("سُجل التوقيف خادمياً لمدة %d ثانية. يسري الحبس عند الحركة المتصلة/إعادة الاتصال." % int(payload.get("duration_seconds", 0)))
            ApiClient.fetch_v23_police_custody_roster()
        "v23_police_custody_surrender":
            _online_feedback("تم تسجيل التسليم الذاتي بناءً على أمر أو حكم قائم.")
            ApiClient.fetch_v23_police_custody_self()
        "v23_police_custody_release":
            _online_feedback("تم الإفراج بتصريح شرطي خادمي.")
            ApiClient.fetch_v23_police_custody_roster()
        "v23_police_warrant":
            _online_feedback("تم تحديث أمر البحث وسجل المطلوبين خادمياً.")
            ApiClient.fetch_v23_police_warrants()
        "v23_police_warrants": _show_police_warrants(payload)
        "shop_buy": _online_feedback("تم الشراء وإضافة الغرض إلى المخزون.")
        "vehicle_buy": _online_feedback("تم شراء المركبة وتسجيل ملكيتها.")
        "auction_list": _render_auction_list(payload)
        "auction_create":
            _online_feedback("تم إنشاء المزاد على الخادم. تُحجز المركبة حتى انتهاء المزاد.")
            ApiClient.fetch_auctions()
        "auction_bid":
            _online_feedback("تم تسجيل المزايدة وحجز المبلغ في البنك.")
            ApiClient.fetch_auctions()
        "auction_buy_now":
            _online_feedback("اكتمل الشراء الفوري ونقل ملكية المركبة.")
            ApiClient.fetch_auctions()
        "business_mine", "v22_businesses":
            _online_feedback("بيانات الأعمال والاستثمارات من الخادم: " + str(payload))
        "gang_territory_capture":
            _online_feedback(("تم الاستيلاء على المنطقة والسيطرة عليها! " if bool(payload.get("captured",false)) else "تقدم نفوذ العصابة: ") + str(payload.get("influence",0)) + "%")
            ApiClient.fetch_gang_territories()
        "vehicle_sale_offers": _render_vehicle_sale_offers(payload)
        "vehicle_sale_offer":
            _online_feedback("تم إنشاء عرض البيع المباشر. ينتظر تأكيد الطرفين.")
            ApiClient.fetch_vehicle_sale_offers()
        "vehicle_sale_confirm":
            _online_feedback("تم تسجيل التأكيد. إذا أكد الطرف الآخر أيضاً ستُنقل الملكية ويُحوّل المبلغ.")
            ApiClient.fetch_vehicle_sale_offers()
        "vehicle_sale_cancel":
            _online_feedback("تم إلغاء عرض البيع.")
            ApiClient.fetch_vehicle_sale_offers()
        "vehicle_catalog": _online_feedback("كتالوج الخادم: " + str(payload.get("items", []).size()) + " طرازاً قابلًا للشراء أو متاحاً للفصائل.")
        "vehicle_mine":
            var owned_list: Array = payload.get("items", [])
            if not owned_list.is_empty():
                var first_vehicle: Dictionary = owned_list[0]
                if is_instance_valid(vehicle_id_input) and vehicle_id_input.text.is_empty(): vehicle_id_input.text = str(first_vehicle.get("id", ""))
            _online_feedback("مرآبي: " + str(owned_list))
        "vehicle_spawn":
            var saved_vehicle: Dictionary = payload.get("vehicle", {})
            var spawn_position: Dictionary = saved_vehicle.get("position", {})
            active_server_vehicle_id = int(saved_vehicle.get("id", 0))
            active_vehicle_lease_token = str(payload.get("lease_token", ""))
            if is_instance_valid(vehicle_id_input): vehicle_id_input.text = str(active_server_vehicle_id)
            vehicle.global_position = Vector3(float(spawn_position.get("x", player.global_position.x + 3.0)), float(spawn_position.get("y", player.global_position.y)), float(spawn_position.get("z", player.global_position.z)))
            vehicle.rotation.y = float(spawn_position.get("heading", 0.0))
            vehicle.call("configure_vehicle", payload.get("model", {}), saved_vehicle)
            var model_id := str(saved_vehicle.get("model_id", "compact_sedan"))
            VEHICLE_VISUAL_FACTORY.apply_model(vehicle, model_id, str(saved_vehicle.get("color", "")))
            for child in vehicle.get_children():
                if child is SpotLight3D: child.visible = true
            _online_feedback("تم استدعاء المركبة " + str(saved_vehicle.get("plate", "")) + " بعهدة قيادة خادمية. أعدها إلى المرآب قبل انتهاء الجلسة.")
        "vehicle_state":
            vehicle.set("fuel_percent", float(payload.get("fuel", vehicle.get("fuel_percent"))))
        "vehicle_damage":
            vehicle.set("health_percent", float(payload.get("health", 1000)) / 10.0)
            _online_feedback("حُفظ ضرر التصادم على الخادم. سلامة المركبة: " + str(payload.get("health", 0)))
        "vehicle_store":
            vehicle.set("drive_enabled", false)
            in_vehicle = false
            if is_instance_valid(camera_pivot) and is_instance_valid(player): camera_pivot.reparent(player)
            player.set_physics_process(true); player.visible = true
            for child in vehicle.get_children():
                if child is SpotLight3D: child.visible = false
            active_server_vehicle_id = 0; active_vehicle_lease_token = ""
            _online_feedback("تم حفظ المركبة وإقفالها في المرآب.")
        "vehicle_sale_offer":
            vehicle_offer_input.text = str(payload.get("offer_id", ""))
            _online_feedback("أنشئ عرض البيع رقم " + str(payload.get("offer_id", "")) + ". لا تنتقل الملكية إلا بعد تأكيد الطرفين.")
        "vehicle_sale_offers": _online_feedback("عروض البيع النشطة: " + str(payload.get("items", [])))
        "vehicle_sale_confirm": _online_feedback("حالة عرض البيع: " + str(payload.get("status", "")) + " | تأكيد البائع: " + str(payload.get("seller_confirmed", false)) + " | تأكيد المشتري: " + str(payload.get("buyer_confirmed", false)))
        "vehicle_sale_cancel": _online_feedback("تم إلغاء عرض البيع.")
        "vehicle_custom": _online_feedback("تم حفظ التخصيص على الخادم بتكلفة WC$ " + str(payload.get("cost", 0)) + ".")
        "vehicle_upgrade": _online_feedback("تم تثبيت " + str(payload.get("upgrade", "")) + " للمستوى " + str(payload.get("level", 0)) + " بتكلفة WC$ " + str(payload.get("cost", 0)) + ".")
        "vehicle_insurance": _online_feedback("تم تحديث التأمين/المطالبة: " + str(payload))
        "vehicle_lock": _online_feedback("تم تحديث قفل المركبة على الخادم.")
        "faction_vehicle_garage": _online_feedback("مرآب الفصيل: " + str(payload.get("faction_id", "")) + " | " + str(payload.get("vehicles", [])))
        "faction_vehicle_dispatch":
            active_faction_lease_token = str(payload.get("lease_token", ""))
            var faction_model_id := str(payload.get("model_id", ""))
            if not faction_model_id.is_empty():
                VEHICLE_VISUAL_FACTORY.apply_model(vehicle, faction_model_id)
                vehicle.call("configure_vehicle", VEHICLE_VISUAL_FACTORY.get_model_config(faction_model_id), {})
                vehicle.global_position = player.global_position + Vector3(3.0, 0.55, 0.0)
                vehicle.global_rotation.y = player.global_rotation.y
                vehicle.set("drive_enabled", false)
            _online_feedback("تم تسليم " + faction_model_id + " بعهدة الفصيل. اقترب من المركبة واضغط دخول/خروج للقيادة.")
        "v27_faction_vehicle_checkout":
            active_faction_lease_token = str(payload.get("lease_token", ""))
            var v27_model_id := str(payload.get("model_id", ""))
            if not v27_model_id.is_empty():
                VEHICLE_VISUAL_FACTORY.apply_model(vehicle, v27_model_id)
                vehicle.call("configure_vehicle", VEHICLE_VISUAL_FACTORY.get_model_config(v27_model_id), {})
                vehicle.global_position = player.global_position + Vector3(3.0, 0.55, 0.0)
                vehicle.global_rotation.y = player.global_rotation.y
                vehicle.set("drive_enabled", false)
            _online_feedback("تم تسليم " + v27_model_id + " بعهدة V27 للفصيل. اقترب منها واضغط دخول/خروج.")
        "v27_faction_vehicle_return":
            active_faction_lease_token = ""
            vehicle.set("drive_enabled", false)
            if in_vehicle:
                in_vehicle = false
                if is_instance_valid(camera_pivot) and is_instance_valid(player): camera_pivot.reparent(player)
                camera_pivot.position = Vector3(0, 1.45, 0)
                player.global_position = vehicle.global_position + vehicle.global_basis.x * 2.5
                player.visible = true
                player.set_physics_process(true)
            _online_feedback("تم تسجيل إعادة مركبة الفصيل وإلغاء عهدتها.")
        "faction_vehicle_return":
            active_faction_lease_token = ""
            vehicle.set("drive_enabled", false)
            if in_vehicle:
                in_vehicle = false
                if is_instance_valid(camera_pivot) and is_instance_valid(player): camera_pivot.reparent(player)
                camera_pivot.position = Vector3(0, 1.45, 0)
                player.global_position = vehicle.global_position + vehicle.global_basis.x * 2.5
                player.visible = true
                player.set_physics_process(true)
            _online_feedback("تم تسجيل إعادة مركبة الفصيل وإلغاء عهدتها.")
        "property_buy": _online_feedback("تم شراء العقار وتسجيل ملكيته.")
        "accept_job": _online_feedback("تم تسجيل الوظيفة على الخادم.")
        "support_ticket": _online_feedback("تم فتح تذكرة دعم رقم " + str(payload.get("id", "")))
        "chat_send": _online_feedback("تم إرسال الرسالة إلى قناة " + str(chat_channel_select.get_item_text(chat_channel_select.selected)))
        "chat_fetch": _online_feedback("رسائل القناة: " + str(payload.get("items", [])))
        "admin_tickets": _online_feedback("تذاكر اللاعبين: " + str(payload))
        "update_ticket": _online_feedback("تم تحديث حالة التذكرة.")
        "v26_world_state": _apply_world_state(payload)
        "v26_incidents": _online_feedback("الحوادث النشطة في العالم: " + str(payload))
        "v27_faction_room_access":
            if not pending_hq_action.is_empty():
                _handle_hq_room_access(payload)
                return
            pending_landmark_access = false
            if bool(payload.get("allowed", false)) and not pending_landmark.is_empty():
                var target: Dictionary = pending_landmark.duplicate(true)
                pending_landmark.clear()
                var target_position: Vector3 = target.get("pos", Vector3.ZERO)
                if player.global_position.distance_to(target_position) <= 15.0:
                    _enter_interior(str(target.get("name", "المبنى")), str(target.get("role", "")), target_position)
                    _set_status("تم التحقق من صلاحية الدخول من الخادم: " + str(payload.get("reason", "authorized")))
                else:
                    _set_status("انتهت صلاحية طلب الدخول لأنك ابتعدت عن المدخل.")
            else:
                pending_landmark.clear()
                _set_status("لا تملك صلاحية دخول هذا المكان: " + str(payload.get("reason", "denied")))
        "v26_events": _online_feedback("الفعاليات المجدولة: " + str(payload))
        "v26_world_set":
            _apply_world_state(payload)
            _online_feedback("تم تغيير حالة العالم على الخادم والمشهد.")
        "v26_incident_create": _online_feedback("تم إنشاء حادثة خادمية وستظهر للاعبين المتصلين: " + str(payload))
        _: _online_feedback("نجح الطلب: " + operation)

func _on_personal_garage_store_requested(vehicle_id: int) -> void:
    if vehicle_id <= 0 or active_server_vehicle_id != vehicle_id or active_vehicle_lease_token.is_empty():
        personal_garage_dashboard.store_request_failed("هذه ليست المركبة النشطة حالياً أو انتهت عهدة القيادة.")
        _online_feedback("يجب أن تكون هذه المركبة هي المركبة النشطة التي تقودها لإرجاعها.")
        return
    var err := ApiClient.store_owned_vehicle(vehicle_id, active_vehicle_lease_token)
    if err != OK:
        personal_garage_dashboard.store_request_failed("تعذر إرسال طلب الإرجاع: " + str(err))
        _online_feedback("تعذر إرسال طلب إرجاع المركبة: " + str(err))

func _on_vehicle_collision_damage(amount: int, _remaining_health: float, impact_speed: float) -> void:
    if active_server_vehicle_id <= 0 or active_vehicle_lease_token.is_empty():
        return
    var err: Error = ApiClient.report_vehicle_damage(active_server_vehicle_id, active_vehicle_lease_token, amount, impact_speed)
    if err != OK:
        _online_feedback("تعذر مزامنة ضرر التصادم حالياً: " + str(err))

func _online_feedback(message: String) -> void:
    if is_instance_valid(online_status_label):
        online_status_label.text = message
    _set_status(message)

func _menu_item(parent: VBoxContainer, caption: String, action: String) -> void:
    var button := Button.new()
    button.text = caption
    button.custom_minimum_size = Vector2(250, 38)
    button.pressed.connect(func(): _handle_menu(action))
    parent.add_child(button)

func _handle_menu(action: String) -> void:
    match action:
        "online":
            if is_instance_valid(online_panel):
                online_panel.visible = not online_panel.visible
        "vehicle_panel":
            if is_instance_valid(vehicle_panel):
                vehicle_panel.visible = not vehicle_panel.visible
        "profile":
            GameCore.profile.last_spawn = [player.global_position.x, player.global_position.y, player.global_position.z]
            var saved := GameCore.save_local()
            _set_status("الملف: " + str(GameCore.profile.name) + " | نقد: " + str(GameCore.profile.cash) + " | البنك: " + str(GameCore.profile.bank) + (" | تم الحفظ" if saved else " | تعذر الحفظ"))
        "map": _set_status("خريطة المدية: وسط المدينة ومعارض السيارات العادية والفاخرة والرياضية والأسطورية والدراجات، سوق المستعمل والمزاد، المطاعم والمسرح ومركز الاستثمار؛ الحي الراقي والمدينة القديمة والردهة ومقر العصابة، الميناء والمطار والصحراء والحي الشمالي.")
        "jobs":
            _set_status("الوظائف المحلية: توصيل، تاكسي، ميكانيكي متنقل، نقل وشحن، مزارع وصياد. اختر وظيفة لبدء نقطة عمل.")
        "job_delivery": _start_local_job("delivery", "Delivery Driver", Vector3(62, 0, -28), "مركز التداول")
        "job_taxi": _start_local_job("taxi", "Taxi Driver", Vector3(-82, 0, -48), "مركز سيارات الأجرة")
        "job_mechanic": _start_local_job("mechanic", "Mobile Mechanic", Vector3(82, 0, -63), "مركز صيانة الميكانيك")
        "job_trucker": _start_local_job("trucker", "Trucker", Vector3(-298, 0, -82), "ميناء وايز الصناعي")
        "factions": _set_status("الفصائل: الشرطة (SWAT وحدة تابعة لها)، الجيش، الحرس الجمهوري المستقل، EMS، الحكومة، الإعلام، الميكانيكي، التاكسي والعصابات. لا توجد فصيلة حماية مدنية.")
        "army_system": _show_army_command_window()
        "guard_system": _show_guard_command_window()
        "bank": _set_status("الرصيد النقدي: " + str(GameCore.profile.cash) + " | رصيد البنك: " + str(GameCore.profile.bank) + ". استخدم أزرار الإيداع والسحب لإجراء معاملة محلية.")
        "delivery":
            _start_local_job("delivery", "Delivery Driver", Vector3(62, 0, -28), "مركز التداول")
        "deposit":
            var deposit_ok: bool = GameCore.deposit(500)
            _set_status(("تم إيداع 500. " if deposit_ok else "تعذر الإيداع: تحقق من النقد المتاح. ") + "النقد " + str(GameCore.profile.cash) + " | البنك " + str(GameCore.profile.bank))
        "withdraw":
            var withdraw_ok: bool = GameCore.withdraw(500)
            _set_status(("تم سحب 500. " if withdraw_ok else "تعذر السحب: رصيد البنك غير كافٍ. ") + "النقد " + str(GameCore.profile.cash) + " | البنك " + str(GameCore.profile.bank))
        "rename":
            var dialog := AcceptDialog.new()
            dialog.title = "اسم الشخصية"
            dialog.dialog_text = "الاسم الحالي: " + str(GameCore.profile.name) + "\nيمكن تغيير الاسم من ملف الحفظ في هذه النسخة التجريبية."
            add_child(dialog)
            dialog.popup_centered()
        "factions_select":
            var options := ["Civilian", "Police", "Army", "Republican Guard", "EMS", "Mechanic", "Taxi", "Media", "Government", "Gang"]
            var next_index: int = (options.find(str(GameCore.profile.get("faction", "Civilian"))) + 1) % options.size()
            GameCore.apply_faction(options[next_index])
            if options[next_index] == "Police":
                GameCore.profile.police_rank = 0
                GameCore.profile.police_on_duty = true
                GameCore.save_local()
            _refresh_player_uniform()
            _set_status("الفصيل المحلي المحدد: " + str(GameCore.profile.faction) + ". هذا اختيار تجريبي وليس قبولًا إداريًا حقيقيًا.")
        "property":
            var props: Array = GameCore.profile.get("properties", [])
            var owned_count := 0
            for property in props:
                if bool(property.get("owned", false)):
                    owned_count += 1
            var result: Dictionary = GameCore.purchase_property("APT-001", "شقة البداية", 25000)
            if bool(result.get("ok", false)):
                _set_status("تم شراء شقة البداية وحفظ المالك والمفاتيح. المتبقي نقداً: " + str(GameCore.profile.cash))
            elif str(result.get("reason", "")) == "owned":
                _set_status("العقار مملوك لك. عدد العقارات المملوكة: " + str(owned_count))
            else:
                _set_status("تعذر شراء شقة البداية: الرصيد النقدي غير كافٍ (السعر 25000، نقدك " + str(GameCore.profile.cash) + ").")
        "inventory":
            var items: Array = GameCore.profile.get("inventory", [])
            if GameCore.add_inventory_item("water", 1):
                items = GameCore.profile.get("inventory", [])
                _set_status("تمت إضافة ماء إلى المخزون. يمكنك استخدامه من نفس الزر لاحقاً. المحتويات: " + str(items))
            else:
                if GameCore.use_inventory_item("water", 1):
                    _set_status("تم استخدام زجاجة ماء وإزالتها من المخزون. المحتويات: " + str(GameCore.profile.get("inventory", [])))
                else:
                    _set_status("المخزون فارغ. تعذر إضافة العنصر المحلي.")
        "legal":
            _set_status("الحالة القانونية: المطلوب " + str(GameCore.profile.get("wanted", 0)) + " | مدة السجن " + str(GameCore.profile.get("jail_seconds", 0)) + " ثانية. لا يوجد نظام محكمة متصل بالخادم.")
        "dispatch_list":
            var open_count := 0
            var accepted_count := 0
            for call in GameCore.dispatch_calls:
                if str(call.get("status", "")) == "open": open_count += 1
                elif str(call.get("status", "")) == "accepted": accepted_count += 1
            _set_status("سجل البلاغات المحلي: " + str(GameCore.dispatch_calls.size()) + " | مفتوح: " + str(open_count) + " | مستلم: " + str(accepted_count) + " | مغلق محفوظ محلياً.")
        "vehicles":
            if not ApiClient.access_token.is_empty():
                var vehicle_err: Error = ApiClient.fetch_my_vehicles()
                if vehicle_err != OK: _set_status("تعذر تحميل المرآب: " + str(vehicle_err))
            else:
                _set_status("المركبة الحمراء نموذج قيادة محلي غير مملوك خادمياً. سجّل الدخول واستخدم مرآب V19 لاستدعاء مركبة مسجلة.")
        "dispatch":
            var call_id: int = GameCore.create_dispatch("مساعدة مدنية", player.global_position, "طلب مساعدة مدنية من اللاعب")
            _set_status("تم إنشاء بلاغ محلي رقم " + str(call_id) + ". يمكن لوحدة محلية استلامه ثم إغلاقه.")
        "dispatch_accept":
            var accepted_id := -1
            for call in GameCore.dispatch_calls:
                if str(call.get("status", "")) == "open":
                    accepted_id = int(call.get("id", -1))
                    break
            var accepted_ok := accepted_id >= 0 and GameCore.accept_dispatch(accepted_id, "local_unit_" + str(GameCore.profile.get("faction", "civilian")))
            _set_status("تم استلام البلاغ المحلي رقم " + str(accepted_id) if accepted_ok else "لا يوجد بلاغ مفتوح مناسب للاستلام.")
        "dispatch_close":
            var closed_id := -1
            var closing_unit := "local_unit_" + str(GameCore.profile.get("faction", "civilian"))
            for call in GameCore.dispatch_calls:
                if str(call.get("status", "")) == "accepted" and str(call.get("unit", "")) == closing_unit:
                    closed_id = int(call.get("id", -1))
                    break
            var closed_ok := closed_id >= 0 and GameCore.close_dispatch(closed_id, closing_unit)
            _set_status("تم إغلاق البلاغ المحلي رقم " + str(closed_id) if closed_ok else "لا يوجد بلاغ مستلم من وحدتك لإغلاقه.")
        "auction":
            var auction_error: Error = ApiClient.fetch_auctions()
            _set_status("جارٍ تحميل مزادات المركبات من الخادم..." if auction_error == OK else "تعذر تحميل المزادات: " + str(auction_error))
        "businesses":
            var business_error: Error = ApiClient.fetch_v22_businesses()
            _set_status("جارٍ تحميل محفظة الأعمال والاستثمارات..." if business_error == OK else "تعذر تحميل الأعمال: " + str(business_error))
        "used_vehicle_market":
            var market_error: Error = ApiClient.fetch_auctions()
            _set_status("جارٍ تحميل عروض المركبات المستعملة..." if market_error == OK else "تعذر تحميل السوق: " + str(market_error))
        "gang_capture":
            if ApiClient.access_token.is_empty():
                _set_status("سجّل الدخول وادخل جلسة اللعب الجماعي قبل محاولة الاستيلاء.")
            else:
                var territory_key := _nearest_gang_territory_key()
                if territory_key.is_empty():
                    _set_status("أنت خارج مناطق الاستيلاء. انتقل إلى ساحة الحاويات أو محطة الإرسال القديمة أو الحي الشمالي.")
                else:
                    var capture_error: Error = ApiClient.capture_gang_territory(territory_key)
                    _set_status("تم إرسال طلب الاستيلاء على " + territory_key + "؛ الخادم سيتحقق من موقعك وعضويتك ورتبتك." if capture_error == OK else "تعذر إرسال طلب الاستيلاء: " + str(capture_error))
        "settings": _show_touch_settings()
        "audit": _set_status("عدد أحداث السجل المحلي: " + str(GameCore.audit_log.size()) + ".")
        "close":
            if is_instance_valid(rp_panel):
                rp_panel.visible = false

func _start_local_job(job_id: String, job_name: String, target: Vector3, target_name: String) -> void:
    if not JOBS_SYSTEM.JOBS.has(job_id):
        _set_status("هذه الوظيفة غير متاحة حالياً.")
        return
    if not active_local_job_id.is_empty():
        _set_status("لديك مهمة نشطة. أكملها أولاً عند نقطة التسليم.")
        return
    GameCore.set_job(job_name)
    active_local_job_id = job_id
    active_local_job_target = target
    active_local_job_started_at = Time.get_unix_time_from_system()
    delivery_active = job_id == "delivery"
    delivery_target = target
    delivery_started_at = active_local_job_started_at
    _set_status("بدأت وظيفة %s. توجه إلى %s واضغط دخول/خروج عند الوصول." % [job_name, target_name])

func _complete_local_job_if_ready(landmark_role: String) -> bool:
    if active_local_job_id.is_empty() or not is_instance_valid(player):
        return false
    if player.global_position.distance_to(active_local_job_target) > 16.0:
        return false
    var elapsed := maxf(10.0, Time.get_unix_time_from_system() - active_local_job_started_at)
    var quality := clampf(1.0 - (elapsed - 10.0) / 180.0, 0.25, 1.0)
    var reward := JOBS_SYSTEM.calculate_reward(active_local_job_id, quality, 3)
    if reward <= 0:
        return false
    GameCore.earn_cash(reward, "إكمال وظيفة محلية: " + active_local_job_id)
    GameCore.add_audit("local job completed", active_local_job_id, landmark_role)
    var job_name := str(GameCore.profile.get("job", active_local_job_id))
    active_local_job_id = ""
    active_local_job_target = Vector3.ZERO
    active_local_job_started_at = 0.0
    delivery_active = false
    _set_status("اكتملت وظيفة %s. المكافأة WC$%d — النقد الحالي WC$%d." % [job_name, reward, int(GameCore.profile.get("cash", 0))])
    return true

func _button(root: Control, caption: String, offset: Vector2, size: Vector2, action: String) -> void:
    var b := Button.new()
    b.text = caption
    b.size = size
    b.set_meta("default_size", size)
    var screen := get_viewport().get_visible_rect().size
    b.position = Vector2(screen.x + offset.x, screen.y + offset.y) if offset.x < 0 else Vector2(offset.x, screen.y + offset.y)
    b.set_meta("default_position", b.position)
    b.size = size * float(touch_settings.get("scale", 1.0))
    b.modulate.a = float(touch_settings.get("alpha", 0.82))
    touch_buttons[action] = b
    var stored_positions: Dictionary = touch_settings.get("positions", {})
    if stored_positions.has(action):
        var normalized: Vector2 = stored_positions[action]
        b.position = Vector2(normalized.x * screen.x, normalized.y * screen.y)
    b.add_theme_font_size_override("font_size", 18)
    root.add_child(b)
    b.button_down.connect(func(): _action(action, true))
    b.button_up.connect(func(): _action(action, false))

func _load_touch_settings() -> void:
    var config := ConfigFile.new()
    if config.load("user://wise_city_controls_v20.cfg") != OK:
        return
    touch_settings.scale = clampf(float(config.get_value("controls", "scale", 1.0)), 0.7, 1.5)
    touch_settings.alpha = clampf(float(config.get_value("controls", "alpha", 0.82)), 0.25, 1.0)
    touch_settings.shadows = bool(config.get_value("graphics", "shadows", true))
    touch_settings.weather_effects = bool(config.get_value("graphics", "weather_effects", true))
    touch_settings.crowd_effects = bool(config.get_value("graphics", "crowd_effects", true))
    touch_settings.low_end_mode = bool(config.get_value("graphics", "low_end_mode", false))
    if is_instance_valid(world_sun): world_sun.shadow_enabled = touch_settings.shadows
    var positions: Dictionary = {}
    for action in ["forward","back","left","right","run","jump","interact","brake","handbrake","lights"]:
        if config.has_section_key("positions", action):
            var value: Variant = config.get_value("positions", action)
            if value is Array and value.size() == 2:
                positions[action] = Vector2(float(value[0]), float(value[1]))
    touch_settings.positions = positions

func _show_touch_settings() -> void:
    var dialog := AcceptDialog.new()
    dialog.title = "تخصيص أزرار التحكم"
    dialog.dialog_text = "الحجم والشفافية والموقع النسبي للشاشة — تُحفظ على هذا الجهاز."
    var content := VBoxContainer.new()
    content.custom_minimum_size = Vector2(280, 260)
    dialog.add_child(content)
    var action_select := OptionButton.new()
    var actions := [["أمام","forward"],["خلف","back"],["يسار","left"],["يمين","right"],["جري","run"],["قفز","jump"],["تفاعل","interact"],["فرامل","brake"],["فرملة يد","handbrake"],["أضواء","lights"]]
    for entry in actions:
        action_select.add_item(entry[0])
        action_select.set_item_metadata(action_select.item_count - 1, entry[1])
    content.add_child(action_select)
    var size_slider := HSlider.new()
    size_slider.min_value = 0.7; size_slider.max_value = 1.5; size_slider.step = 0.05
    size_slider.value = float(touch_settings.scale)
    _labeled_control(content, "حجم الأزرار", size_slider)
    var alpha_slider := HSlider.new()
    alpha_slider.min_value = 0.25; alpha_slider.max_value = 1.0; alpha_slider.step = 0.05
    alpha_slider.value = float(touch_settings.alpha)
    _labeled_control(content, "شفافية الأزرار", alpha_slider)
    var shadows_toggle := CheckButton.new(); shadows_toggle.text = "الظلال الديناميكية"; shadows_toggle.button_pressed = bool(touch_settings.shadows); content.add_child(shadows_toggle)
    var weather_toggle := CheckButton.new(); weather_toggle.text = "مؤثرات الطقس"; weather_toggle.button_pressed = bool(touch_settings.weather_effects); content.add_child(weather_toggle)
    var crowd_toggle := CheckButton.new(); crowd_toggle.text = "الحشود والتأثيرات المحيطة"; crowd_toggle.button_pressed = bool(touch_settings.crowd_effects); content.add_child(crowd_toggle)
    var low_end_toggle := CheckButton.new(); low_end_toggle.text = "وضع الجهاز الضعيف"; low_end_toggle.button_pressed = bool(touch_settings.low_end_mode); content.add_child(low_end_toggle)
    var x_slider := HSlider.new(); x_slider.min_value = 0; x_slider.max_value = 100; x_slider.step = 1
    var y_slider := HSlider.new(); y_slider.min_value = 0; y_slider.max_value = 100; y_slider.step = 1
    _labeled_control(content, "موقع أفقي للشاشة %", x_slider)
    _labeled_control(content, "موقع عمودي للشاشة %", y_slider)
    var load_position := func(_index: int):
        var key := str(action_select.get_item_metadata(action_select.selected))
        var positions: Dictionary = touch_settings.get("positions", {})
        var viewport_size := get_viewport().get_visible_rect().size
        var p: Vector2 = positions.get(key, (touch_buttons[key] as Control).position / viewport_size)
        x_slider.value = p.x * 100.0
        y_slider.value = p.y * 100.0
    action_select.item_selected.connect(load_position)
    load_position.call(0)
    var save_button := Button.new(); save_button.text = "تطبيق وحفظ"
    save_button.pressed.connect(func():
        var key := str(action_select.get_item_metadata(action_select.selected))
        var positions: Dictionary = touch_settings.get("positions", {})
        positions[key] = Vector2(x_slider.value / 100.0, y_slider.value / 100.0)
        touch_settings.positions = positions
        touch_settings.scale = size_slider.value
        touch_settings.alpha = alpha_slider.value
        touch_settings.shadows = shadows_toggle.button_pressed
        touch_settings.weather_effects = weather_toggle.button_pressed
        touch_settings.crowd_effects = crowd_toggle.button_pressed
        touch_settings.low_end_mode = low_end_toggle.button_pressed
        if is_instance_valid(world_sun): world_sun.shadow_enabled = shadows_toggle.button_pressed
        V26WorldService.set_preferences(true, false, weather_toggle.button_pressed, crowd_toggle.button_pressed, low_end_toggle.button_pressed)
        for button_key in touch_buttons:
            var control: Control = touch_buttons[button_key]
            control.size = control.get_meta("default_size", control.size) * size_slider.value
            control.modulate.a = alpha_slider.value
        _apply_touch_positions()
        _save_touch_settings()
        dialog.hide()
        _set_status("حُفظت إعدادات التحكم على الجهاز.")
    )
    content.add_child(save_button)
    var reset_button := Button.new(); reset_button.text = "إعادة الضبط للقيم الافتراضية"
    reset_button.pressed.connect(func():
        touch_settings = {"scale":1.0,"alpha":0.82,"positions":{},"shadows":true,"weather_effects":true,"crowd_effects":true,"low_end_mode":false}
        if is_instance_valid(world_sun): world_sun.shadow_enabled = true
        for key in touch_buttons:
            var control: Control = touch_buttons[key]
            control.size = control.get_meta("default_size", control.size)
            control.position = control.get_meta("default_position", control.position)
            control.modulate.a = 0.82
            control.remove_meta("base_scale")
        var config := ConfigFile.new(); config.save("user://wise_city_controls_v20.cfg")
        dialog.hide()
        _set_status("أُعيدت أزرار التحكم إلى الوضع الافتراضي.")
    )
    content.add_child(reset_button)
    add_child(dialog)
    dialog.popup_centered()

func _labeled_control(parent: VBoxContainer, title_text: String, control: Control) -> Control:
    var row := VBoxContainer.new()
    var label := Label.new(); label.text = title_text
    row.add_child(label); row.add_child(control)
    parent.add_child(row)
    return row

func _apply_touch_positions() -> void:
    var positions: Dictionary = touch_settings.get("positions", {})
    var screen := get_viewport().get_visible_rect().size
    for key in positions:
        if touch_buttons.has(key):
            var p: Vector2 = positions[key]
            (touch_buttons[key] as Control).position = Vector2(p.x * screen.x, p.y * screen.y)

func _save_touch_settings() -> void:
    var config := ConfigFile.new()
    config.set_value("controls", "scale", touch_settings.scale)
    config.set_value("controls", "alpha", touch_settings.alpha)
    config.set_value("graphics", "shadows", touch_settings.shadows)
    config.set_value("graphics", "weather_effects", touch_settings.weather_effects)
    config.set_value("graphics", "crowd_effects", touch_settings.crowd_effects)
    config.set_value("graphics", "low_end_mode", touch_settings.low_end_mode)
    for key in touch_settings.positions:
        var p: Vector2 = touch_settings.positions[key]
        config.set_value("positions", key, [p.x, p.y])
    config.save("user://wise_city_controls_v20.cfg")

func _action(action: String, pressed: bool) -> void:
    match action:
        "forward": held_forward = pressed
        "back": held_back = pressed
        "left": held_left = pressed
        "right": held_right = pressed
        "run": run_held = pressed
        "jump":
            if pressed and is_instance_valid(player) and not in_vehicle:
                player.set("jump_requested", true)
        "interact":
            if pressed:
                _toggle_vehicle()
        "brake":
            if vehicle and in_vehicle:
                vehicle.set("brake_held", pressed)
        "handbrake":
            if vehicle and in_vehicle:
                vehicle.set("handbrake_held", pressed)
        "lights":
            if pressed:
                _toggle_headlights()

func _toggle_headlights() -> void:
    var new_state := false
    for child in vehicle.get_children():
        if child is SpotLight3D:
            new_state = not child.visible
            break
    for child in vehicle.get_children():
        if child is SpotLight3D:
            child.visible = new_state
    _set_status("الأضواء الأمامية " + ("مضاءة" if new_state else "مطفأة"))

func _toggle_vehicle() -> void:
    if not player:
        return
    if interior_active:
        if active_interior_name == "مركز الشرطة":
            _interact_police_hq()
            return
        if active_interior_name == "القاعدة العسكرية الرئيسية":
            _interact_army_hq()
            return
        if active_interior_name == "مستشفى وايز سيتي العام":
            _interact_hospital()
            return
        if active_interior_name == "مقر الحرس الجمهوري" or active_interior_name == "القصر السيادي":
            _interact_guard_site()
            return
        _exit_interior()
        return
    if not in_vehicle and not ApiClient.access_token.is_empty() and active_server_vehicle_id <= 0 and active_faction_lease_token.is_empty():
        _set_status("القيادة المتصلة تتطلب مركبة مملوكة أو مركبة فصيل مستلمة من المرآب.")
        return
    if not in_vehicle and vehicle and player.global_position.distance_to(vehicle.global_position) >= 5.0:
        if _try_enter_landmark():
            return
    if not vehicle:
        _try_enter_landmark()
        return
    if not in_vehicle:
        if player.global_position.distance_to(vehicle.global_position) < 5.0:
            in_vehicle = true
            player.visible = false
            player.set_physics_process(false)
            vehicle.set("drive_enabled", true)
            camera_pivot.reparent(vehicle)
            camera_pivot.position = Vector3(0, 2.8, 7.0)
            camera_pivot.rotation = Vector3.ZERO
            _set_status("دخلت المركبة. استخدم W/A/S/D أو أزرار الشاشة؛ أعد المركبة للمرآب لإنهاء العهدة.")
        else:
            _set_status("اقترب من المركبة ثم اضغط دخول/خروج.")
    else:
        in_vehicle = false
        camera_pivot.reparent(player)
        camera_pivot.position = Vector3(0, 1.45, 0)
        player.global_position = vehicle.global_position + vehicle.global_basis.x * 2.5
        player.visible = true
        player.set_physics_process(true)
        vehicle.set("drive_enabled", false)
        _set_status("خرجت من السيارة.")

func _try_enter_landmark() -> bool:
    var landmarks := [
        {"name":"مركز الشرطة","pos":Vector3(14,0,14),"role":"Police"},
        {"name":"المسجد الكبير","pos":Vector3(-14,0,14),"role":"Mosque"},
        {"name":"مستشفى وايز سيتي العام","pos":Vector3(14,0,-31),"role":"Hospital"},
        {"name":"مقر الحرس الجمهوري","pos":Vector3(-62,0,-14),"role":"Republican Guard"},
        {"name":"دار البلدية","pos":Vector3(-82,0,48),"role":"Government"},
        {"name":"عيادة الإسعاف","pos":Vector3(82,0,48),"role":"EMS"},
        {"name":"الموقع العسكري الجبلي","pos":Vector3(165,0,-225),"role":"Mountain Military"},
        {"name":"مركز صيانة الميكانيك","pos":Vector3(82,0,-63),"role":"Mechanic"},
        {"name":"مركز سيارات الأجرة","pos":Vector3(-82,0,-48),"role":"Taxi"},
        {"name":"شقة واحة ريزيدنس","pos":Vector3(234,0,122),"role":"Apartment"},
        {"name":"مخفر الصحراء","pos":Vector3(205,0,205),"role":"Desert Outpost"},
        {"name":"القصر الشتوي","pos":Vector3(-185,0,-235),"role":"Winter Palace"}
    ]
    landmarks.append_array(_load_city_venue_landmarks())
    var nearest: Dictionary = {}
    var best_distance := 999999.0
    for item in landmarks:
        var distance: float = player.global_position.distance_to(item.pos)
        if distance < best_distance:
            best_distance = distance
            nearest = item
    if best_distance > 12.0:
        _set_status("اقترب من باب أحد المباني المهمة ثم اضغط دخول/خروج.")
        return false
    if not active_local_job_id.is_empty() and player.global_position.distance_to(active_local_job_target) <= 16.0:
        if _complete_local_job_if_ready(str(nearest.role)):
            return true
    if delivery_active and str(nearest.role) == "Trading Center":
        var elapsed := Time.get_unix_time_from_system() - delivery_started_at
        var reward := 450 + mini(int(elapsed), 300)
        GameCore.earn_cash(reward, "إكمال مهمة توصيل محلية")
        delivery_active = false
        _set_status("اكتملت مهمة التوصيل! مكافأة " + str(reward) + " نقدًا. الرصيد " + str(GameCore.profile.cash))
    var access := _landmark_access(str(nearest.role))
    if not access.is_empty() and not ApiClient.access_token.is_empty():
        if pending_landmark_access:
            _set_status("جارٍ التحقق من طلب الدخول السابق...")
            return true
        pending_landmark = nearest.duplicate(true)
        pending_landmark_access = true
        var request_error: Error = ApiClient.check_v27_faction_room_access(str(access.faction_id), str(access.room_id))
        if request_error != OK:
            pending_landmark.clear()
            pending_landmark_access = false
            _set_status("تعذر إرسال طلب التحقق من دخول المبنى: " + str(request_error))
        else:
            _set_status("جارٍ التحقق من بطاقة الدخول والرتبة على الخادم...")
        return true
    _enter_interior(str(nearest.name), str(nearest.role), nearest.pos)
    return true



func _nearest_gang_territory_key() -> String:
    if not is_instance_valid(player):
        return ""
    var territories := [
        {"key":"harbor_yard","position":Vector3(-380,0,-28),"radius":50.0},
        {"key":"desert_relay","position":Vector3(322,0,229),"radius":42.0},
        {"key":"north_market","position":Vector3(-34,0,-375),"radius":35.0}
    ]
    var best_key := ""
    var best_distance := 999999.0
    for territory in territories:
        var distance := player.global_position.distance_to(territory.position)
        if distance <= float(territory.radius) and distance < best_distance:
            best_distance = distance
            best_key = str(territory.key)
    return best_key

func _load_city_venue_landmarks() -> Array[Dictionary]:
    var result: Array[Dictionary] = []
    var catalog_path := "res://data/city_venues_catalog.json"
    if not FileAccess.file_exists(catalog_path):
        push_warning("[CityVenues] Missing venue catalog: " + catalog_path)
        return result
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(catalog_path))
    if not parsed is Dictionary:
        push_warning("[CityVenues] Invalid venue catalog JSON.")
        return result
    for record in parsed.get("venues", []):
        if not record is Dictionary:
            continue
        var coordinates: Array = record.get("entry_position", record.get("position", []))
        if coordinates.size() != 3:
            continue
        var entry := Vector3(float(coordinates[0]), float(coordinates[1]), float(coordinates[2]))
        result.append({
            "name": str(record.get("name_ar", record.get("id", "موقع"))),
            "pos": entry,
            "role": str(record.get("role", "")),
            "venue_id": str(record.get("id", ""))
        })
    return result

func _landmark_access(role: String) -> Dictionary:
    # Public reception rooms are still checked by the authoritative server.
    # This mapping links existing city entrances to their actual faction room IDs.
    match role:
        "Police": return {"faction_id":"police", "room_id":"public_lobby"}
        "Hospital": return {"faction_id":"ems", "room_id":"reception"}
        "Republican Guard": return {"faction_id":"republican_guard", "room_id":"reception"}
        "Government": return {"faction_id":"government", "room_id":"citizen_services"}
        "EMS": return {"faction_id":"ems", "room_id":"reception"}
        "Mountain Military": return {"faction_id":"army", "room_id":"gate"}
        "Winter Palace": return {"faction_id":"republican_guard", "room_id":"ceremonial_hall"}
        "Mechanic": return {"faction_id":"mechanic", "room_id":"service_reception"}
        "Taxi": return {"faction_id":"taxi", "room_id":"dispatch_desk"}
        "Gang HQ": return {"faction_id":"gang", "room_id":"crew_room"}
    return {}

func _enter_interior(display_name: String, role: String, origin: Vector3) -> void:
    interior_origin = origin
    active_interior_name = display_name
    active_interior_role = role
    interior_active = true
    interior_root = Node3D.new()
    interior_root.name = "GeneratedInterior"
    add_child(interior_root)
    # A dedicated furnished interior room, generated at a remote coordinate to avoid the city geometry.
    var offset := Vector3(0, -150, 0)
    if role == "Police":
        police_hq_offset = offset
        police_hq_floor = 0
        police_hq_points = POLICE_HEADQUARTERS.build(interior_root, offset)
        player.global_position = offset + Vector3(0, 0.25, 5.5)
        _set_status("مركز الشرطة الرئيسي — أربعة طوابق. اقترب من دائرة زرقاء واضغط تفاعل.")
        return
    if role == "Mountain Military":
        army_hq_offset = offset
        army_hq_floor = 0
        army_hq_points = ARMY_HEADQUARTERS.build(interior_root, offset)
        active_interior_name = "القاعدة العسكرية الرئيسية"
        player.global_position = offset + Vector3(0, 0.25, 5.5)
        _set_status("القاعدة العسكرية الرئيسية — استخدم الدوائر الذهبية للدوام والمهام والتجهيزات.")
        return
    if role == "Republican Guard":
        guard_offset = offset
        guard_floor = 0
        active_guard_site = "hq"
        guard_points = GUARD_FACILITIES.build_headquarters(interior_root, offset)
        active_interior_name = "مقر الحرس الجمهوري"
        player.global_position = offset + Vector3(0, 0.25, 5.5)
        _set_status("مقر الحرس الجمهوري — دخول الغرف والمهام والتصاريح يتحقق من الخادم.")
        return
    if role == "Winter Palace":
        guard_offset = offset
        guard_floor = 0
        active_guard_site = "palace"
        guard_points = GUARD_FACILITIES.build_palace(interior_root, offset)
        active_interior_name = "القصر السيادي"
        player.global_position = offset + Vector3(0, 0.25, 12.0)
        _set_status("القصر السيادي — الحراسة والمراسم والتصاريح خادمية.")
        return
    if role == "Hospital":
        active_interior_name = "مستشفى وايز سيتي العام"
        _build_hospital_interior(offset)
        player.global_position = offset + Vector3(0,0.25,9.5)
        _set_status("المستشفى العام — اقترب من لوحة القسم واضغط تفاعل.")
        return
    if role == "Apartment":
        _build_apartment_interior(offset)
        player.global_position = offset + Vector3(0,0.25,3.5)
        _set_status("شقتك في واحة ريزيدنس — اضغط دخول/خروج للعودة إلى المبنى.")
        return
    if role == "Auction Hall" or role == "Car Market":
        _build_auction_interior(offset)
        player.global_position = offset + Vector3(0,0.25,7.0)
        _set_status("سوق المركبات المستعملة — العروض والمزايدات ونقل الملكية تتم عبر الخادم.")
        return
    if role in ["Standard Dealership", "Luxury Dealership", "Motorcycle Dealership", "Sports Dealership", "Legendary Dealership"]:
        _build_dealership_interior(offset, role)
        player.global_position = offset + Vector3(0,0.25,11.0)
        _set_status("دخلت المعرض: " + display_name + " — اختر مركبة للمعاينة أو الشراء من البنك.")
        return
    _interior_box("InteriorFloor", offset + Vector3(0,-0.12,0), Vector3(20,0.25,18), Color(0.38,0.39,0.40))
    _interior_box("InteriorBackWall", offset + Vector3(0,2.0,-9), Vector3(20,4,0.25), Color(0.72,0.72,0.69))
    _interior_box("InteriorLeftWall", offset + Vector3(-10,2.0,0), Vector3(0.25,4,18), Color(0.65,0.67,0.68))
    _interior_box("InteriorRightWall", offset + Vector3(10,2.0,0), Vector3(0.25,4,18), Color(0.65,0.67,0.68))
    _interior_box("InteriorCeiling", offset + Vector3(0,4.1,0), Vector3(20,0.2,18), Color(0.82,0.82,0.79))
    _interior_box("InteriorWelcomeDesk", offset + Vector3(0,0.65,-3.0), Vector3(5.5,1.2,1.1), Color(0.25,0.20,0.15))
    _interior_box("InteriorScreen", offset + Vector3(0,2.45,-8.82), Vector3(5.0,1.4,0.08), Color(0.12,0.24,0.30))
    for x in [-7.0,-4.5,4.5,7.0]:
        _interior_box("InteriorPillar", offset + Vector3(x,1.9,-6.0), Vector3(0.35,3.8,0.35), Color(0.49,0.48,0.43))
    # Room label is visible in-world and its furniture differs by venue.
    var sign := Label3D.new()
    sign.text = display_name + "\n" + _interior_subtitle(role)
    sign.position = offset + Vector3(0,3.1,-8.65)
    sign.font_size = 48
    sign.modulate = Color(1.0,0.88,0.55)
    interior_root.add_child(sign)
    if role == "Restaurant":
        _interior_box("RestaurantServiceCounter", offset + Vector3(0,0.65,-5.5), Vector3(8.0,1.3,1.2), Color(0.30,0.20,0.13))
        _interior_box("RestaurantMenuBoard", offset + Vector3(0,2.4,-8.75), Vector3(5.0,1.5,0.12), Color(0.12,0.20,0.19))
        for row in range(2):
            for col in range(3):
                var table_pos := offset + Vector3(-5.5 + col*5.5,0.0,-1.0 + row*6.0)
                _interior_box("RestaurantTable", table_pos + Vector3(0,0.78,0), Vector3(1.5,0.12,1.5), Color(0.28,0.17,0.11))
                for side in [-1.0,1.0]:
                    _add_vinish_furniture("chairs/bentwood-chair", table_pos + Vector3(side*1.25,0,0), PI*0.5, Vector3(0.7,0.95,0.7))
        _build_food_service_panel("مطعم وايز • الطلب من الخادم", [["sandwich","طلب وجبة"],["water","طلب ماء"]])
    elif role == "Bar":
        _interior_box("LoungeBarCounter", offset + Vector3(0,0.72,-5.0), Vector3(9.0,1.4,1.4), Color(0.20,0.12,0.09))
        _interior_box("LoungeBackBar", offset + Vector3(0,2.3,-8.5), Vector3(8.0,2.4,0.35), Color(0.25,0.16,0.10))
        _add_vinish_furniture("sofas/curved-velvet-sofa", offset + Vector3(0,0,3.0), PI, Vector3(2.8,1.0,1.2))
        for x in [-5.5,5.5]:
            _add_vinish_furniture("chairs/wingback-chair", offset + Vector3(x,0,2.4), PI, Vector3(0.95,1.1,1.0))
        for x in [-4.0,0.0,4.0]:
            _add_vinish_furniture("chairs/counter-stool", offset + Vector3(x,0,-2.7), PI, Vector3(0.58,0.92,0.58))
        _build_food_service_panel("وايز لاونج • مشروبات غير كحولية", [["water","طلب مشروب"],["sandwich","طلب وجبة خفيفة"]])
    elif role == "Trading Center":
        _interior_box("TradingMarketWall", offset + Vector3(0,2.4,-8.7), Vector3(13.0,3.0,0.16), Color(0.06,0.16,0.20))
        _interior_box("TradingTicker", offset + Vector3(0,3.65,-8.55), Vector3(10.0,0.35,0.12), Color(0.10,0.48,0.39))
        for x in [-5.0,0.0,5.0]:
            _interior_box("TradingDesk", offset + Vector3(x,0.58,0.5), Vector3(3.2,1.0,1.1), Color(0.22,0.25,0.27))
            _add_vinish_furniture("chairs/stacking-chair", offset + Vector3(x,0,2.0), PI, Vector3(0.55,0.9,0.6))
        var business_button := Button.new()
        business_button.text = "تحديث محفظة الأعمال والاستثمارات"
        business_button.pressed.connect(func():
            var err: Error = ApiClient.fetch_v22_businesses()
            if err != OK: _set_status("تعذر جلب محفظة الأعمال: " + str(err))
        )
        var collect_button := Button.new()
        collect_button.text = "جمع أرباح الأعمال"
        collect_button.pressed.connect(func():
            var err: Error = ApiClient.collect_business_income()
            if err != OK: _set_status("تعذر جمع الأرباح: " + str(err))
        )
        var withdraw_button := Button.new()
        withdraw_button.text = "سحب أرباح الأعمال"
        withdraw_button.pressed.connect(func():
            var err: Error = ApiClient.withdraw_business_income()
            if err != OK: _set_status("تعذر سحب الأرباح: " + str(err))
        )
        var layer := CanvasLayer.new()
        layer.layer = 20
        interior_root.add_child(layer)
        var panel := PanelContainer.new()
        panel.position = Vector2(18,90)
        panel.size = Vector2(360,540)
        layer.add_child(panel)
        var scroll := ScrollContainer.new()
        panel.add_child(scroll)
        var button_column := VBoxContainer.new()
        scroll.add_child(button_column)
        button_column.add_child(business_button)
        button_column.add_child(collect_button)
        button_column.add_child(withdraw_button)
        var trade_heading := Label.new()
        trade_heading.text = "التداول المباشر بين اللاعبين • مركبات"
        button_column.add_child(trade_heading)
        var trade_vehicle_id := LineEdit.new()
        trade_vehicle_id.placeholder_text = "رقم مركبتك المخزنة"
        trade_vehicle_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
        button_column.add_child(trade_vehicle_id)
        var trade_buyer_id := LineEdit.new()
        trade_buyer_id.placeholder_text = "رقم حساب المشتري"
        trade_buyer_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
        button_column.add_child(trade_buyer_id)
        var trade_price := LineEdit.new()
        trade_price.placeholder_text = "سعر البيع WC$"
        trade_price.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
        button_column.add_child(trade_price)
        var create_trade := Button.new()
        create_trade.text = "إنشاء عرض بيع مباشر"
        create_trade.pressed.connect(func():
            if ApiClient.access_token.is_empty():
                _set_status("سجّل الدخول لإنشاء عرض تداول.")
                return
            var vehicle_value := int(trade_vehicle_id.text)
            var buyer_value := int(trade_buyer_id.text)
            var price_value := int(trade_price.text)
            var err: Error = ApiClient.create_vehicle_sale_offer(vehicle_value,buyer_value,price_value)
            if err != OK: _set_status("تعذر إنشاء العرض: " + str(err))
            else: _set_status("تم إرسال عرض البيع إلى الخادم...")
        )
        button_column.add_child(create_trade)
        var refresh_trades := Button.new()
        refresh_trades.text = "تحديث عروض البيع الموجهة إليّ"
        refresh_trades.pressed.connect(func():
            var err: Error = ApiClient.fetch_vehicle_sale_offers()
            if err != OK: _set_status("تعذر جلب عروض التداول: " + str(err))
        )
        button_column.add_child(refresh_trades)
        vehicle_sale_offer_container = VBoxContainer.new()
        vehicle_sale_offer_container.name = "VehicleSaleOffers"
        button_column.add_child(vehicle_sale_offer_container)
        if not ApiClient.access_token.is_empty():
            ApiClient.fetch_vehicle_sale_offers()
    elif role == "Gang HQ":
        _interior_box("GangOpsTable", offset + Vector3(0,0.6,0.0), Vector3(7.0,1.0,2.0), Color(0.15,0.17,0.18))
        _interior_box("GangTerritoryBoard", offset + Vector3(0,2.1,-8.7), Vector3(7.0,2.2,0.14), Color(0.10,0.20,0.22))
        _interior_box("GangStorageDoor", offset + Vector3(-7.5,1.5,-2.0), Vector3(0.2,3.0,3.0), Color(0.18,0.20,0.21))
        for x in [-5.0,-2.5,2.5,5.0]:
            _add_vinish_furniture("chairs/wingback-chair", offset + Vector3(x,0,2.5), PI, Vector3(0.95,1.1,1.0))
        var territory_button := Button.new()
        territory_button.text = "تحديث خريطة نفوذ العصابات"
        territory_button.pressed.connect(func():
            var err: Error = ApiClient.fetch_gang_territories()
            if err != OK: _set_status("تعذر جلب مناطق النفوذ: " + str(err))
        )
        var gang_layer := CanvasLayer.new()
        gang_layer.layer = 20
        interior_root.add_child(gang_layer)
        var gang_panel := PanelContainer.new()
        gang_panel.position = Vector2(18,110)
        gang_panel.size = Vector2(340,90)
        gang_layer.add_child(gang_panel)
        gang_panel.add_child(territory_button)
    elif role == "Theatre":
        _interior_box("Stage", offset + Vector3(0,0.35,-6.4), Vector3(12,0.7,3), Color(0.28,0.12,0.15))
        for row in range(3):
            for col in range(7):
                _add_vinish_furniture("chairs/wingback-chair",
                    offset + Vector3(-6 + col*2.0,0.0,1 + row*2.0),
                    PI, Vector3(0.95,1.1,1.0))
    elif role == "Mosque":
        for row in range(3):
            _interior_box("PrayerRow", offset + Vector3(0,0.04,-1.0 + row*2.0), Vector3(13,0.04,0.08), Color(0.15,0.48,0.35))
    elif role == "Hospital":
        for x in [-5,0,5]:
            _interior_box("HospitalBed", offset + Vector3(x,0.45,2.0), Vector3(2.2,0.5,3.2), Color(0.85,0.88,0.88))
    elif role == "Republican Guard":
        _interior_box("GuardBriefingTable", offset + Vector3(0,0.55,1.0), Vector3(8,1.0,2.0), Color(0.25,0.27,0.26))
        for x in [-6,-3,3,6]:
            _interior_box("GuardChair", offset + Vector3(x,0.45,1.0), Vector3(0.8,0.9,0.8), Color(0.15,0.18,0.17))
        # Three visible floor markers; real stair/elevator access is not yet implemented.
        for floor_y in [0.25, 1.55, 2.85]:
            _interior_box("GuardHQLevel", offset + Vector3(0,floor_y,-3.0), Vector3(15,0.12,4.0), Color(0.56,0.58,0.56))
        _interior_box("GuardArmoredVehicle", offset + Vector3(0,0.75,-3.0), Vector3(4.0,1.2,2.4), Color(0.23,0.29,0.25))
        _interior_box("GuardOpsDesk", offset + Vector3(-4,2.1,-3.0), Vector3(3.0,0.8,1.2), Color(0.18,0.22,0.24))
        _interior_box("GuardMeetingScreen", offset + Vector3(4,3.45,-7.0), Vector3(4.0,1.0,0.12), Color(0.10,0.23,0.30))
    elif role == "Government":
        _interior_box("CityHallCounter", offset + Vector3(0,0.65,-3.0), Vector3(8.0,1.2,1.0), Color(0.38,0.34,0.27))
        for x in [-5.5,5.5]:
            _interior_box("GovernmentOfficeDesk", offset + Vector3(x,0.55,1.0), Vector3(2.8,1.0,1.2), Color(0.30,0.23,0.16))
        _add_vinish_furniture("sofas/tufted-leather-sofa", offset + Vector3(0,0,2.7),
            PI, Vector3(2.2,0.95,1.0))
        _add_vinish_furniture("chairs/wingback-chair", offset + Vector3(-3.7,0,2.3),
            PI * 0.5, Vector3(0.95,1.1,1.0))
        _add_vinish_furniture("chairs/wingback-chair", offset + Vector3(3.7,0,2.3),
            -PI * 0.5, Vector3(0.95,1.1,1.0))
    elif role == "EMS":
        for x in [-5.0,0.0,5.0]:
            _interior_box("EMSBed", offset + Vector3(x,0.35,1.5), Vector3(2.2,0.45,3.0), Color(0.83,0.88,0.89))
            _interior_box("EMSMonitor", offset + Vector3(x,1.35,-1.0), Vector3(0.8,1.0,0.25), Color(0.12,0.35,0.36))
    elif role == "Mechanic":
        for x in [-5.5, 0.0, 5.5]:
            _interior_box("MechanicServiceBay", offset + Vector3(x,0.12,1.0), Vector3(4.2,0.24,6.0), Color(0.24,0.27,0.29))
            _interior_box("MechanicToolCabinet", offset + Vector3(x,1.0,-3.5), Vector3(1.8,2.0,0.65), Color(0.78,0.38,0.12))
            _add_vinish_furniture("chairs/counter-stool",
                offset + Vector3(x,0,4.2), PI, Vector3(0.58,0.92,0.58))
        _interior_box("MechanicReception", offset + Vector3(0,0.65,-6.0), Vector3(6.0,1.2,1.0), Color(0.26,0.29,0.31))
    elif role == "Taxi":
        _interior_box("TaxiDispatchCounter", offset + Vector3(0,0.65,-4.5), Vector3(7.0,1.2,1.0), Color(0.25,0.28,0.30))
        for x in [-5.0, 0.0, 5.0]:
            _add_vinish_furniture("chairs/stacking-chair",
                offset + Vector3(x,0,1.5), PI, Vector3(0.55,0.9,0.6))
        _interior_box("TaxiDispatchScreen", offset + Vector3(0,2.0,-8.7), Vector3(4.5,1.5,0.12), Color(0.10,0.28,0.33))
    elif role == "Mountain Military":
        _interior_box("MountainOpsTable", offset + Vector3(0,0.6,0.5), Vector3(7.0,1.0,2.0), Color(0.25,0.30,0.26))
        _interior_box("MountainMapBoard", offset + Vector3(0,2.0,-8.7), Vector3(5.0,2.0,0.12), Color(0.22,0.38,0.30))
    elif role == "Desert Outpost":
        _interior_box("DesertCounter", offset + Vector3(0,0.6,-3.0), Vector3(5.0,1.1,1.0), Color(0.43,0.31,0.20))
        _interior_box("DesertRaceBoard", offset + Vector3(0,2.0,-8.7), Vector3(4.0,1.6,0.12), Color(0.70,0.47,0.22))
    elif role == "Winter Palace":
        _interior_box("WinterCeremonyStage", offset + Vector3(0,0.35,-5.5), Vector3(9.0,0.7,2.5), Color(0.52,0.62,0.70))
        for x in [-6.0,6.0]:
            _interior_box("WinterPillar", offset + Vector3(x,2.0,-4.0), Vector3(0.55,4.0,0.55), Color(0.80,0.84,0.87))
    player.global_position = offset + Vector3(0,0.25,5.5)
    _set_status("دخلت: " + display_name + " | اضغط دخول/خروج للعودة إلى المدينة.")

func _interior_box(label: String, pos: Vector3, size: Vector3, color: Color) -> StaticBody3D:
    var body := StaticBody3D.new()
    body.name = label
    body.position = pos
    var mesh_instance := MeshInstance3D.new()
    var mesh := BoxMesh.new()
    mesh.size = size
    mesh_instance.mesh = mesh
    var mat := StandardMaterial3D.new()
    mat.albedo_color = color
    mesh_instance.material_override = mat
    body.add_child(mesh_instance)
    var collision := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = size
    collision.shape = shape
    body.add_child(collision)
    interior_root.add_child(body)
    return body


func _interior_collision_box(label: String, pos: Vector3, size: Vector3, color: Color) -> StaticBody3D:
    var body := _interior_box(label, pos, size, color)
    var visual := body.get_node_or_null("MeshInstance3D") as MeshInstance3D
    if visual != null:
        visual.visible = false
    return body


func _add_fitted_user_material(relative_path: String, pos: Vector3, target_size: Vector3,
        yaw: float = 0.0) -> Node3D:
    var path := "res://assets/models/user_pack/new_city_bundle/" + relative_path + ".glb"
    var instance: Node3D = USER_MATERIAL_FITTER.create_fitted(path, pos, target_size, yaw)
    if is_instance_valid(instance) and is_instance_valid(interior_root):
        interior_root.add_child(instance)
    return instance


func _add_vinish_furniture(relative_path: String, pos: Vector3, yaw: float = 0.0,
        collision_size: Vector3 = Vector3.ZERO) -> Node3D:
    if not is_instance_valid(interior_root):
        return null
    var asset_path := "res://assets/models/user_pack/vinish_interior_furniture/" + relative_path + ".glb"
    if not ResourceLoader.exists(asset_path):
        push_warning("[InteriorFurniture] Missing licensed furniture: " + asset_path)
        return null
    var packed := load(asset_path) as PackedScene
    if packed == null:
        push_warning("[InteriorFurniture] Could not import furniture: " + asset_path)
        return null
    var prop := StaticBody3D.new()
    prop.name = "InteriorFurniture_" + relative_path.replace("/", "_").replace("-", "_")
    prop.position = pos
    prop.rotation.y = yaw
    var visual := packed.instantiate() as Node3D
    if visual == null:
        prop.free()
        push_warning("[InteriorFurniture] Furniture root is not Node3D: " + asset_path)
        return null
    prop.add_child(visual)
    if collision_size.x > 0.0 and collision_size.y > 0.0 and collision_size.z > 0.0:
        var collision := CollisionShape3D.new()
        var shape := BoxShape3D.new()
        shape.size = collision_size
        collision.shape = shape
        collision.position.y = collision_size.y * 0.5
        prop.add_child(collision)
    prop.set_meta("asset_source", asset_path)
    prop.set_meta("asset_license", "CC BY 4.0")
    prop.set_meta("asset_creator", "vinish.dev")
    prop.add_to_group("world_vinish_interior_furniture")
    interior_root.add_child(prop)
    return prop


func _render_vehicle_sale_offers(payload: Dictionary) -> void:
    if not is_instance_valid(vehicle_sale_offer_container):
        _online_feedback("تم تحديث عروض التداول. افتح مركز الاستثمار لعرضها.")
        return
    for child in vehicle_sale_offer_container.get_children():
        child.queue_free()
    var items: Array = payload.get("items", [])
    if items.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد عروض بيع مباشرة معلقة لحسابك."
        vehicle_sale_offer_container.add_child(empty)
        return
    for offer in items:
        if not offer is Dictionary:
            continue
        var offer_id := int(offer.get("id",0))
        var line := Label.new()
        line.text = "عرض #" + str(offer_id) + " • مركبة #" + str(offer.get("vehicle_id",0)) + "\nالبائع: " + str(offer.get("seller_id",0)) + " • المشتري: " + str(offer.get("buyer_id",0)) + "\nالسعر: " + str(offer.get("price",0)) + " WC$"
        vehicle_sale_offer_container.add_child(line)
        var state := Label.new()
        state.text = "تأكيد البائع: " + ("نعم" if bool(offer.get("seller_confirmed",false)) else "لا") + " | تأكيد المشتري: " + ("نعم" if bool(offer.get("buyer_confirmed",false)) else "لا")
        vehicle_sale_offer_container.add_child(state)
        var confirm_button := Button.new()
        confirm_button.text = "تأكيد العرض من حسابي"
        confirm_button.pressed.connect(_confirm_vehicle_sale_offer.bind(offer_id))
        vehicle_sale_offer_container.add_child(confirm_button)
        var cancel_button := Button.new()
        cancel_button.text = "إلغاء العرض"
        cancel_button.pressed.connect(_cancel_vehicle_sale_offer.bind(offer_id))
        vehicle_sale_offer_container.add_child(cancel_button)


func _confirm_vehicle_sale_offer(offer_id: int) -> void:
    var err: Error = ApiClient.confirm_vehicle_sale_offer(offer_id)
    if err != OK: _set_status("تعذر تأكيد عرض البيع: " + str(err))


func _cancel_vehicle_sale_offer(offer_id: int) -> void:
    var err: Error = ApiClient.cancel_vehicle_sale_offer(offer_id)
    if err != OK: _set_status("تعذر إلغاء عرض البيع: " + str(err))



func _build_food_service_panel(title_text: String, items: Array) -> void:
    var layer := CanvasLayer.new()
    layer.layer = 22
    interior_root.add_child(layer)
    var panel := PanelContainer.new()
    panel.position = Vector2(18,110)
    panel.size = Vector2(320,180)
    layer.add_child(panel)
    var column := VBoxContainer.new()
    panel.add_child(column)
    var heading := Label.new()
    heading.text = title_text
    column.add_child(heading)
    for item in items:
        var item_id := str(item[0])
        var item_label := str(item[1])
        var order_button := Button.new()
        order_button.text = item_label
        order_button.pressed.connect(_order_venue_item.bind(item_id,item_label))
        column.add_child(order_button)


func _order_venue_item(item_id: String, item_label: String) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لطلب " + item_label + " وحفظه في المخزون.")
        return
    var err: Error = ApiClient.buy_shop_item(item_id)
    if err != OK:
        _set_status("تعذر إرسال طلب " + item_label + ": " + str(err))
    else:
        _set_status("تم إرسال طلب " + item_label + " إلى الخادم. انتظر تأكيد الشراء.")



func _build_auction_interior(offset: Vector3) -> void:
    _interior_box("AuctionHallFloor", offset + Vector3(0,-0.12,0), Vector3(28,0.24,22), Color(0.20,0.22,0.25))
    _interior_box("AuctionStage", offset + Vector3(0,0.35,-7.0), Vector3(14,0.7,3.0), Color(0.33,0.25,0.15))
    _interior_box("AuctionDisplayWall", offset + Vector3(0,2.8,-10.7), Vector3(14,4.8,0.18), Color(0.07,0.16,0.21))
    _interior_box("AuctionGoldTrim", offset + Vector3(0,5.25,-10.55), Vector3(12,0.18,0.16), Color(0.72,0.55,0.24))
    for x in [-9.0,9.0]:
        for z in [0.0,5.0]:
            _add_vinish_furniture("chairs/wingback-chair", offset + Vector3(x,0,z), PI, Vector3(0.95,1.1,1.0))
    var display := Node3D.new()
    display.name = "AuctionFeaturedVehicle"
    display.position = offset + Vector3(0,0.18,-4.0)
    interior_root.add_child(display)
    VEHICLE_VISUAL_FACTORY.apply_model(display,"sport_coupe")
    var layer := CanvasLayer.new()
    layer.layer = 25
    interior_root.add_child(layer)
    var panel := PanelContainer.new()
    panel.name = "AuctionHousePanel"
    panel.position = Vector2(18,92)
    panel.size = Vector2(365,540)
    layer.add_child(panel)
    var scroll := ScrollContainer.new()
    panel.add_child(scroll)
    var column := VBoxContainer.new()
    scroll.add_child(column)
    var heading := Label.new()
    heading.text = "مزاد وايز للمركبات • مزايدة آمنة"
    column.add_child(heading)
    var refresh := Button.new()
    refresh.text = "تحديث المزادات المفتوحة"
    refresh.pressed.connect(func():
        var err: Error = ApiClient.fetch_auctions()
        if err != OK: _set_status("تعذر تحديث المزادات: " + str(err))
    )
    column.add_child(refresh)
    var vehicle_id := LineEdit.new()
    vehicle_id.placeholder_text = "رقم مركبتك المخزنة في المرآب"
    vehicle_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(vehicle_id)
    var start_price := LineEdit.new()
    start_price.placeholder_text = "سعر بداية المزاد (WC$)"
    start_price.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(start_price)
    var buy_now := LineEdit.new()
    buy_now.placeholder_text = "سعر الشراء الفوري (اختياري)"
    buy_now.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(buy_now)
    var create_button := Button.new()
    create_button.text = "عرض مركبتي في المزاد لمدة 24 ساعة"
    create_button.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("سجّل الدخول أولاً لإنشاء مزاد.")
            return
        var id_value := int(vehicle_id.text)
        var start_value := int(start_price.text)
        var buy_value := int(buy_now.text)
        if id_value <= 0 or start_value <= 0:
            _set_status("أدخل رقم مركبة مخزنة وسعر بداية صحيحاً.")
            return
        var err: Error = ApiClient.create_auction("vehicle",id_value,"WISE CITY • Vehicle",start_value,buy_value,24)
        if err != OK: _set_status("تعذر إنشاء المزاد: " + str(err))
        else: _set_status("تم إرسال طلب إنشاء المزاد إلى الخادم...")
    )
    column.add_child(create_button)
    var divider := HSeparator.new()
    column.add_child(divider)
    var list_title := Label.new()
    list_title.text = "المزادات المفتوحة"
    column.add_child(list_title)
    auction_list_container = VBoxContainer.new()
    auction_list_container.name = "AuctionListings"
    column.add_child(auction_list_container)
    if not ApiClient.access_token.is_empty():
        ApiClient.fetch_auctions()
    else:
        var login_hint := Label.new()
        login_hint.text = "يمكن استعراض المزادات بعد الاتصال بالخادم."
        auction_list_container.add_child(login_hint)


func _render_auction_list(payload: Dictionary) -> void:
    if not is_instance_valid(auction_list_container):
        _online_feedback("تم تحديث المزادات على الخادم. افتح قاعة المزاد لعرضها.")
        return
    for child in auction_list_container.get_children():
        child.queue_free()
    var items: Array = payload.get("items", [])
    if items.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد مزادات مفتوحة حالياً."
        auction_list_container.add_child(empty)
        return
    for listing in items:
        if not listing is Dictionary:
            continue
        var listing_id := int(listing.get("id",0))
        var start_value := int(listing.get("start_price",0))
        var highest := int(listing.get("highest_bid",0))
        var buy_value := int(listing.get("buy_now_price",0))
        var minimum := maxi(start_value,highest+1)
        var card := VBoxContainer.new()
        var title := Label.new()
        title.text = "#" + str(listing_id) + " • " + str(listing.get("title","مركبة")) + "\nبداية: " + str(start_value) + " | أعلى مزايدة: " + str(highest)
        card.add_child(title)
        var bid_button := Button.new()
        bid_button.text = "زايد " + str(minimum) + " WC$"
        bid_button.pressed.connect(_bid_on_auction.bind(listing_id,minimum))
        card.add_child(bid_button)
        if buy_value > 0:
            var buy_button := Button.new()
            buy_button.text = "شراء فوري • " + str(buy_value) + " WC$"
            buy_button.pressed.connect(_buy_auction_now.bind(listing_id))
            card.add_child(buy_button)
        auction_list_container.add_child(card)


func _bid_on_auction(listing_id: int, amount: int) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول للمزايدة.")
        return
    var err: Error = ApiClient.bid_auction(listing_id,amount)
    if err != OK: _set_status("تعذر إرسال المزايدة: " + str(err))


func _buy_auction_now(listing_id: int) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول للشراء الفوري.")
        return
    var err: Error = ApiClient.buy_auction_now(listing_id)
    if err != OK: _set_status("تعذر إرسال طلب الشراء: " + str(err))



func _showroom_models_for_role(role: String) -> Array[String]:
    match role:
        "Standard Dealership":
            return ["compact_sedan","economy_hatch","family_sedan","family_suv","pickup","offroad_4x4"]
        "Luxury Dealership":
            return ["luxury_sedan","electric_sedan","luxury_limousine"]
        "Motorcycle Dealership":
            return ["sport_motorcycle","chopper_motorcycle","scooter_motorcycle","moped_motorcycle","enduro_motorcycle"]
        "Sports Dealership":
            return ["sport_coupe","grand_tourer","drag_coupe","track_day_coupe","rear_engine_sports_coupe"]
        "Legendary Dealership":
            return ["hypercar","grand_tourer","luxury_limousine"]
    return []


func _showroom_model_label(model_id: String) -> String:
    var labels := {
        "compact_sedan":"سيدان وايز","economy_hatch":"هاتشباك اقتصادية","family_sedan":"سيدان عائلية",
        "family_suv":"دفع رباعي عائلي","pickup":"بيك أب","offroad_4x4":"طرق وعرة",
        "luxury_sedan":"سيدان تنفيذية فاخرة","electric_sedan":"سيدان كهربائية","luxury_limousine":"ليموزين فاخرة",
        "sport_motorcycle":"دراجة رياضية","chopper_motorcycle":"دراجة كروزر","scooter_motorcycle":"سكوتر",
        "moped_motorcycle":"دراجة خفيفة","enduro_motorcycle":"دراجة إندورو",
        "sport_coupe":"كوبيه رياضية","grand_tourer":"جراند تورر","drag_coupe":"كوبيه دراغ",
        "track_day_coupe":"كوبيه حلبات","rear_engine_sports_coupe":"كوبيه بمحرك خلفي","hypercar":"هايبركار أسطورية"
    }
    return str(labels.get(model_id, model_id))


func _build_dealership_interior(offset: Vector3, role: String) -> void:
    var model_ids := _showroom_models_for_role(role)
    _interior_box("ShowroomFloor", offset + Vector3(0,-0.12,0), Vector3(34,0.24,26), Color(0.20,0.22,0.24))
    _interior_box("ShowroomBackWall", offset + Vector3(0,3.4,-13), Vector3(34,6.8,0.25), Color(0.10,0.14,0.18))
    _interior_box("ShowroomLeftWall", offset + Vector3(-17,3.4,0), Vector3(0.25,6.8,26), Color(0.22,0.25,0.27))
    _interior_box("ShowroomRightWall", offset + Vector3(17,3.4,0), Vector3(0.25,6.8,26), Color(0.22,0.25,0.27))
    _interior_box("ShowroomGlassFacade", offset + Vector3(0,3.0,12.9), Vector3(33,6.0,0.16), Color(0.10,0.24,0.31))
    _interior_box("ShowroomGoldCanopy", offset + Vector3(0,6.4,11.8), Vector3(34,0.28,2.2), Color(0.65,0.48,0.22))
    _interior_box("ShowroomBrandWall", offset + Vector3(0,5.1,-12.75), Vector3(16,1.2,0.18), Color(0.08,0.20,0.25))
    var title := Label3D.new()
    title.text = "WISE CITY • " + role.to_upper()
    title.position = offset + Vector3(0,5.15,-12.55)
    title.font_size = 42
    title.modulate = Color(0.96,0.82,0.53)
    interior_root.add_child(title)
    for index in range(model_ids.size()):
        var model_id := model_ids[index]
        var row := index / 3
        var col := index % 3
        var display_position := offset + Vector3(-10.0 + float(col)*10.0,0.12,6.0 - float(row)*9.0)
        _interior_box("ShowroomDisplayPlinth", display_position + Vector3(0,0.10,0), Vector3(6.0,0.20,7.0), Color(0.34,0.37,0.39))
        var display := Node3D.new()
        display.name = "ShowroomVehicle_" + model_id
        display.position = display_position + Vector3(0,0.18,0)
        display.rotation.y = PI
        interior_root.add_child(display)
        if not VEHICLE_VISUAL_FACTORY.apply_model(display, model_id):
            push_warning("[Showroom] Vehicle model unavailable: " + model_id)
        display.set_meta("showroom_model_id", model_id)
        var label := Label3D.new()
        label.text = _showroom_model_label(model_id)
        label.position = display_position + Vector3(0,1.5,-3.8)
        label.font_size = 25
        label.outline_size = 5
        label.modulate = Color(0.95,0.91,0.80)
        interior_root.add_child(label)
    for x in [-13.0,13.0]:
        var spot := SpotLight3D.new()
        spot.position = offset + Vector3(x,6.0,0)
        spot.rotation_degrees = Vector3(-70,0,0)
        spot.spot_range = 18.0
        spot.spot_angle = 52.0
        spot.light_energy = 1.4
        spot.light_color = Color(1.0,0.86,0.65)
        interior_root.add_child(spot)
    _add_vinish_furniture("sofas/tufted-leather-sofa", offset + Vector3(0,0,-8.5), PI, Vector3(2.4,1.0,1.1))
    _build_showroom_purchase_panel(role, model_ids)


func _build_showroom_purchase_panel(role: String, model_ids: Array[String]) -> void:
    var layer := CanvasLayer.new()
    layer.layer = 25
    interior_root.add_child(layer)
    var panel := PanelContainer.new()
    panel.name = "ShowroomPurchasePanel"
    panel.position = Vector2(18,100)
    panel.size = Vector2(330,420)
    layer.add_child(panel)
    var column := VBoxContainer.new()
    panel.add_child(column)
    var heading := Label.new()
    heading.text = "شراء من " + role + " • الدفع من البنك"
    column.add_child(heading)
    for model_id in model_ids:
        var purchase := Button.new()
        purchase.text = "شراء " + _showroom_model_label(model_id)
        purchase.pressed.connect(_purchase_showroom_vehicle.bind(model_id))
        column.add_child(purchase)
    var close_button := Button.new()
    close_button.text = "إغلاق قائمة الشراء"
    close_button.pressed.connect(func(): layer.queue_free())
    column.add_child(close_button)


func _purchase_showroom_vehicle(model_id: String) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لشراء المركبة وحفظ ملكيتها في حسابك.")
        return
    var err: Error = ApiClient.buy_vehicle(model_id)
    if err != OK:
        _set_status("تعذر إرسال طلب شراء " + _showroom_model_label(model_id) + ": " + str(err))
    else:
        _set_status("تم إرسال طلب شراء " + _showroom_model_label(model_id) + " إلى الخادم. انتظر تأكيد العملية.")



func _build_apartment_interior(o: Vector3) -> void:
    var warm_wall := Color(0.70, 0.67, 0.60)
    _interior_box("Apartment_Floor", o + Vector3(0,-0.12,0), Vector3(12,0.24,10), Color(0.48,0.43,0.36))
    _interior_collision_box("Apartment_BackBoundary", o + Vector3(0,2.1,-5), Vector3(12,4.2,0.25), warm_wall)
    _interior_collision_box("Apartment_LeftBoundary", o + Vector3(-6,2.1,0), Vector3(0.25,4.2,10), warm_wall)
    _interior_collision_box("Apartment_RightBoundary", o + Vector3(6,2.1,0), Vector3(0.25,4.2,10), warm_wall)
    _interior_collision_box("Apartment_FrontBoundaryLeft", o + Vector3(-4.5,2.1,5), Vector3(3,4.2,0.25), warm_wall)
    _interior_collision_box("Apartment_FrontBoundaryRight", o + Vector3(4.5,2.1,5), Vector3(3,4.2,0.25), warm_wall)
    var room := _add_fitted_user_material("buildings/apartment_room", o, Vector3(12,4.3,10))
    if not is_instance_valid(room):
        _interior_box("Apartment_FallbackTable", o + Vector3(0,0.55,1.2), Vector3(1.6,1.1,1.0), Color(0.26,0.19,0.13))
        _add_vinish_furniture("sofas/corner-sofa", o + Vector3(0,0,-1.6),
            0.0, Vector3(2.9,0.95,2.2))
        _add_vinish_furniture("chairs/wingback-chair", o + Vector3(-4.1,0,1.4),
            -PI * 0.35, Vector3(0.95,1.1,1.0))
        _add_vinish_furniture("chairs/wingback-chair", o + Vector3(4.1,0,1.4),
            PI * 0.35, Vector3(0.95,1.1,1.0))
    var sign := Label3D.new()
    sign.text = "واحة ريزيدنس\nشقة سكنية مفروشة"
    sign.position = o + Vector3(0,3.1,-4.4)
    sign.font_size = 28
    sign.modulate = Color(1.0,0.88,0.65)
    interior_root.add_child(sign)


func _build_hospital_interior(o: Vector3) -> void:
    var white := Color(0.88,0.90,0.89)
    var wall := Color(0.78,0.83,0.83)
    var teal := Color(0.08,0.38,0.40)
    var blue := Color(0.12,0.27,0.36)
    _interior_box("Hospital_LobbyFloor",o+Vector3(0,-0.12,0),Vector3(32,0.24,26),Color(0.63,0.67,0.66))
    _interior_box("Hospital_LobbyCeiling",o+Vector3(0,4.4,0),Vector3(32,0.22,26),white)
    _interior_box("Hospital_BackWall",o+Vector3(0,2.1,-13),Vector3(32,4.2,0.25),wall)
    _interior_box("Hospital_LeftWall",o+Vector3(-16,2.1,0),Vector3(0.25,4.2,26),wall)
    _interior_box("Hospital_RightWall",o+Vector3(16,2.1,0),Vector3(0.25,4.2,26),wall)
    _interior_collision_box("Hospital_ReceptionDeskCollider",o+Vector3(0,0.65,-8),Vector3(8,1.3,1.2),blue)
    _add_fitted_user_material("hospital/reception_desk",o+Vector3(0,0,-8),Vector3(8,3,2.2))
    _interior_box("Hospital_ReceptionScreen",o+Vector3(0,2.2,-12.7),Vector3(9,1.25,0.1),teal)
    _add_fitted_user_material("hospital/curved_reception_desk",o+Vector3(-11.8,0,-5.3),Vector3(4.2,2.4,2.0))
    _interior_collision_box("Hospital_TriageCounterCollider",o+Vector3(-11.8,0.6,-5.3),Vector3(3.4,1.2,1),teal)
    _add_fitted_user_material("hospital/waiting_chairs",o+Vector3(0,0,5),Vector3(14,2.2,3.6))
    for x in [-11,-8,8,11]:
        _interior_collision_box("Hospital_WaitingSeatCollider",o+Vector3(x,0.48,5),Vector3(2.4,0.9,0.75),blue)
    # Room partitions leave door-width gaps so the player can walk to every treatment area.
    for x in [-10.6,-3.6,3.6,10.6]:
        _interior_box("Hospital_ClinicalPartition",o+Vector3(x,1.55,-3),Vector3(0.18,3.1,10),wall)
    for x in [-9,-4,4,9]:
        _interior_box("Hospital_ClinicalCrossWall",o+Vector3(x,1.55,2.2),Vector3(4.3,3.1,0.18),wall)
    for x in [-7.0,0.0,7.0]:
        CC0_ASSET_FACTORY.add_model(interior_root,"medical","adjustable-hospital-bed",o+Vector3(x,0,-0.25),Vector3(2.3,1.4,3.5))
        CC0_ASSET_FACTORY.add_model(interior_root,"medical","medical-stethoscope",o+Vector3(x-1.2,0.92,1.15),Vector3(0.32,0.12,0.32))
        CC0_ASSET_FACTORY.add_model(interior_root,"medical","plastic-medical-syringe",o+Vector3(x-1.0,0.88,1.15),Vector3(0.22,0.08,0.22))
    _interior_box("Hospital_ORFloor",o+Vector3(10.2,0.015,7.4),Vector3(10.7,0.06,10.8),Color(0.20,0.39,0.38))
    _interior_box("Hospital_OperatingTable",o+Vector3(10.2,0.72,7.2),Vector3(2.7,0.55,4.2),Color(0.85,0.88,0.86))
    _interior_box("Hospital_SurgicalLamp",o+Vector3(10.2,3.35,7.2),Vector3(3.2,0.25,1.4),Color(0.91,0.89,0.70))
    _interior_box("Hospital_ORMonitor",o+Vector3(13.6,1.55,6),Vector3(0.65,1.2,0.25),blue)
    for z in [5.0,9.0]:
        CC0_ASSET_FACTORY.add_model(interior_root,"medical","adjustable-hospital-bed",o+Vector3(-10.5,0,z),Vector3(2.3,1.4,3.5))
    CC0_ASSET_FACTORY.add_model(interior_root,"medical","steel-wheelchair",o+Vector3(12.7,0,3.2),Vector3(0.95,1.25,1.0))
    _interior_box("Hospital_PharmaceuticalCabinet",o+Vector3(-13.5,1.1,10.5),Vector3(2,2.2,0.7),Color(0.74,0.80,0.77))
    _interior_box("Hospital_Elevator",o+Vector3(0,1.5,10.2),Vector3(3.2,3,0.25),blue)
    _interior_box("Hospital_UpperFloor",o+Vector3(0,4.65,0),Vector3(31.5,0.22,25.5),Color(0.66,0.70,0.69))
    _interior_box("Hospital_UpperCeiling",o+Vector3(0,8.9,0),Vector3(32,0.2,26),white)
    _interior_box("Hospital_UpperLeftWall",o+Vector3(-16,6.7,0),Vector3(0.25,4.1,26),wall)
    _interior_box("Hospital_UpperRightWall",o+Vector3(16,6.7,0),Vector3(0.25,4.1,26),wall)
    _interior_box("Hospital_UpperBackWall",o+Vector3(0,6.7,-13),Vector3(32,4.1,0.25),wall)
    _interior_box("Hospital_UpperEastPartition",o+Vector3(4.8,6.2,0),Vector3(0.18,3.1,23),wall)
    _interior_box("Hospital_UpperWardPartition",o+Vector3(-4.8,6.2,2),Vector3(0.18,3.1,18),wall)
    for z in [-7.0,-1.0,5.0]:
        CC0_ASSET_FACTORY.add_model(interior_root,"medical","adjustable-hospital-bed",o+Vector3(-10.0,4.65,z),Vector3(2.3,1.4,3.5))
    _interior_box("Hospital_UpperNurseStation",o+Vector3(10.3,5.3,-5),Vector3(4.5,1.1,1.0),blue)
    _interior_box("Hospital_UpperOfficeDesk",o+Vector3(10.5,5.25,5),Vector3(3,1,1.4),Color(0.35,0.27,0.19))
    # Modular upper-floor extension follows the supplied floor plan: wards, treatment and staff rooms.
    var upper_floor := Color(0.66,0.70,0.69)
    _interior_box("Hospital_UpperCorridorExtensionFloor",o+Vector3(0,4.65,28),Vector3(14,0.22,32),upper_floor)
    _interior_box("Hospital_UpperWardFloor",o+Vector3(-14,4.65,32),Vector3(14,0.22,16),upper_floor)
    _interior_box("Hospital_UpperOperatingFloor",o+Vector3(14,4.65,32),Vector3(14,0.22,16),Color(0.60,0.69,0.67))
    _interior_box("Hospital_UpperMeetingFloor",o+Vector3(14,4.65,48),Vector3(14,0.22,16),upper_floor)
    _interior_box("Hospital_UpperMeetingConnectorFloor",o+Vector3(10.5,4.65,41.5),Vector3(7,0.22,7),upper_floor)
    _add_fitted_user_material("hospital/corridor_straight",o+Vector3(0,4.9,18),Vector3(12,4.2,12))
    _add_fitted_user_material("hospital/corridor_tee",o+Vector3(0,4.9,30),Vector3(12,4.2,12))
    _add_fitted_user_material("hospital/corridor_end_doors",o+Vector3(0,4.9,40.5),Vector3(12,4.2,9))
    _add_fitted_user_material("hospital/ward",o+Vector3(-14,4.9,32),Vector3(14,5,16))
    _add_fitted_user_material("hospital/operating_theatre",o+Vector3(14,4.9,32),Vector3(14,5,16))
    _add_fitted_user_material("hospital/meeting_room",o+Vector3(14,4.9,48),Vector3(14,5,15))
    var title := Label3D.new()
    title.text = "WISE CITY GENERAL HOSPITAL\nER  •  TRIAGE  •  IMAGING  •  SURGERY  •  WARDS"
    title.position = o+Vector3(0,3.1,-12.7)
    title.font_size = 26
    title.modulate = Color(0.82,0.95,0.94)
    interior_root.add_child(title)
    hospital_floor = 0
    hospital_points = [
        {"name":"مدخل المستشفى / الخروج","pos":o+Vector3(0,0.3,11),"action":"exit","floor":0},
        {"name":"استقبال المستشفى","pos":o+Vector3(0,0.4,-6.5),"action":"reception","floor":0},
        {"name":"فرز الحالات والطوارئ","pos":o+Vector3(-12,0.3,-3),"action":"triage","floor":0},
        {"name":"غرفة الفحص","pos":o+Vector3(-6.8,0.3,-0.4),"action":"exam","floor":0},
        {"name":"غرفة العمليات","pos":o+Vector3(10.2,0.3,7.2),"action":"surgery","floor":0},
        {"name":"جناح التنويم","pos":o+Vector3(-10.5,0.3,7.2),"action":"ward","floor":0},
        {"name":"الصيدلية","pos":o+Vector3(-13,0.3,10.2),"action":"pharmacy","floor":0},
        {"name":"المصاعد والطابق العلوي","pos":o+Vector3(0,0.3,8),"action":"elevator","floor":0},
        {"name":"مصعد الطابق الأرضي","pos":o+Vector3(0,4.9,8),"action":"elevator","floor":1},
        {"name":"جناح التنويم العلوي","pos":o+Vector3(-10,4.9,-1),"action":"ward","floor":1},
        {"name":"ممر الطابق الأول","pos":o+Vector3(0,4.9,18),"action":"ward","floor":1},
        {"name":"جناح المرضى","pos":o+Vector3(-14,4.9,32),"action":"ward","floor":1},
        {"name":"غرفة العمليات","pos":o+Vector3(14,4.9,32),"action":"surgery","floor":1},
        {"name":"قاعة اجتماعات الطاقم","pos":o+Vector3(14,4.9,48),"action":"admin","floor":1},
        {"name":"محطة التمريض العلوية","pos":o+Vector3(10.3,4.9,-5),"action":"exam","floor":1},
        {"name":"إدارة المستشفى","pos":o+Vector3(10.5,4.9,5),"action":"admin","floor":1}
    ]
    for point in hospital_points:
        var marker := Label3D.new()
        marker.text = "◆  " + str(point.name)
        marker.position = point.pos+Vector3(0,2.2,0)
        marker.font_size = 22
        marker.modulate = Color(0.92,0.97,0.90)
        interior_root.add_child(marker)

func _update_hospital_prompt() -> void:
    nearest_hospital_point = -1
    var nearest_distance := 3.0
    for i in range(hospital_points.size()):
        if int(hospital_points[i].get("floor",0)) != hospital_floor: continue
        var d: float = player.global_position.distance_to(hospital_points[i].pos)
        if d < nearest_distance:
            nearest_distance = d
            nearest_hospital_point = i
    if nearest_hospital_point >= 0:
        _set_status("مستشفى وايز سيتي — %s | اضغط تفاعل للخدمة" % hospital_points[nearest_hospital_point].name)
    else:
        _set_status("مستشفى وايز سيتي — اقترب من لوحة القسم. اضغط التفاعل قرب المدخل للخروج.")

func _interact_hospital() -> void:
    if nearest_hospital_point < 0:
        _exit_interior()
        return
    match str(hospital_points[nearest_hospital_point].action):
        "exit": _exit_interior()
        "reception": ems_hospital.call("_toggle")
        "triage", "exam", "ward": ems_hospital.call("_examine")
        "surgery": ems_hospital.call("_treat_hospital")
        "pharmacy": _set_status("الصيدلية: صرف المستلزمات الطبية عبر سجل الحالة.")
        "elevator": _use_hospital_elevator()
        "admin": _set_status("إدارة المستشفى: سجلات المناوبات والموظفين متاحة من لوحة هيئة الإسعاف.")

func _use_hospital_elevator() -> void:
    hospital_floor = 1 - hospital_floor
    var floor_y := 4.9 if hospital_floor == 1 else 0.3
    player.global_position = interior_origin + Vector3(0,floor_y,8.0)
    _set_status("المصعد: وصلت إلى " + ("الطابق العلوي — أجنحة المرضى والإدارة." if hospital_floor == 1 else "الطابق الأرضي — الطوارئ والعيادات."))

func _interior_subtitle(role: String) -> String:
    match role:
        "Police": return "الاستقبال • البلاغات • مكاتب الضباط"
        "Mosque": return "قاعة الصلاة"
        "Hospital": return "الاستقبال • العلاج"
        "Theatre": return "المسرح • المقاعد"
        "Auction Hall": return "منصة عرض المركبات"
        "Car Market": return "معرض المركبات"
        "Trading Center": return "الخدمات التجارية"
        "Republican Guard": return "مرآب مدرعات • عمليات • قاعة اجتماعات"
        "Government": return "الخدمات الحكومية • استقبال المواطنين"
        "EMS": return "الاستقبال الطبي • العلاج والإسعاف"
        "Mechanic": return "استقبال الصيانة • حظائر الإصلاح • مخزن الأدوات"
        "Taxi": return "مكتب توزيع الرحلات • استراحة السائقين"
        "Mountain Military": return "مراقبة الجبال • غرفة العمليات"
        "Desert Outpost": return "مركز الصحراء • فعاليات السباق"
        "Winter Palace": return "القصر الشتوي • قاعة المراسم"
    return "WISE CITY"

func _update_police_hq_prompt() -> void:
    nearest_hq_point = -1
    var best_distance := 999.0
    for i in range(police_hq_points.size()):
        var point: Dictionary = police_hq_points[i]
        var distance := player.global_position.distance_to(point.position)
        if distance < best_distance:
            best_distance = distance
            nearest_hq_point = i
    if best_distance <= 2.8 and nearest_hq_point >= 0:
        hint_label.text = str(police_hq_points[nearest_hq_point].title) + " — اضغط E أو زر تفاعل"
    else:
        hint_label.text = "الطابق %d | اقترب من دائرة زرقاء للتفاعل أو المصعد للتنقل" % police_hq_floor

func _interact_police_hq() -> void:
    if nearest_hq_point < 0 or nearest_hq_point >= police_hq_points.size():
        _set_status("اقترب من دائرة زرقاء واضحة داخل المركز أولاً.")
        return
    var point: Dictionary = police_hq_points[nearest_hq_point]
    var action := str(point.action)
    match action:
        "exit": _exit_interior()
        "elevator": _show_police_hq_elevator()
        "apply":
            if ApiClient.access_token.is_empty():
                _set_status("سجّل الدخول أولاً لإرسال طلب توظيف محفوظ على الخادم.")
            else:
                var err: Error = ApiClient.apply_to_faction("police", "طلب انضمام من مركز الشرطة")
                if err != OK: _set_status("تعذر إرسال طلب الشرطة: " + str(err))
        "fines", "citizen_services":
            if ApiClient.access_token.is_empty(): _set_status("خدمة المخالفات تتطلب اتصالاً بحسابك.")
            else: ApiClient.fetch_my_fines()
        "missions":
            if ApiClient.access_token.is_empty(): _set_status("لوحة المهام المحفوظة تتطلب حساباً واتصالاً بالخادم.")
            else: ApiClient.fetch_v27_faction_tasks()
        "dispatch":
            if ApiClient.access_token.is_empty(): _set_status("البلاغات تتطلب اتصالاً بحسابك.")
            else: ApiClient.fetch_dispatch_calls("police")
        "garage":
            if ApiClient.access_token.is_empty(): _set_status("مرآب الفصيل يتطلب تسجيل الدخول وعضوية شرطة.")
            else: ApiClient.fetch_v27_faction_fleet()
        "return_vehicle":
            if ApiClient.access_token.is_empty(): _set_status("إرجاع مركبة الفصيل يتطلب اتصالاً بالخادم.")
            else:
                var return_error: Error = ApiClient.return_v27_faction_vehicle()
                if return_error != OK: _set_status("لا توجد عهدة مركبة صالحة للإرجاع: " + str(return_error))
        "duty": _show_police_duty_actions()
        "investigations": _request_hq_room_access(action, str(point.room_id), police_hq_floor)
        "swat": _request_hq_room_access(action, str(point.room_id), police_hq_floor)
        "leadership": _request_hq_room_access(action, str(point.room_id), police_hq_floor)
        "armory", "weapon_shop":
            police_equipment_view = "shop" if action == "weapon_shop" else "armory"
            if ApiClient.access_token.is_empty(): _set_status("مخزون وتجهيزات الشرطة يتطلب تسجيل الدخول.")
            else:
                var equipment_error: Error = ApiClient.fetch_v23_police_equipment_catalog()
                if equipment_error != OK: _set_status("تعذر تحميل مخزون الشرطة: " + str(equipment_error))
        "training":
            if ApiClient.access_token.is_empty(): _set_status("الاختبار الشرطي محفوظ على الخادم ويتطلب تسجيل الدخول.")
            else:
                var exam_error: Error = ApiClient.fetch_v23_training_exam("police_basic")
                if exam_error != OK: _set_status("تعذر بدء اختبار الشرطة: " + str(exam_error))
        "range": _show_police_range_training()
        "custody":
            police_custody_roster_view = false
            if ApiClient.access_token.is_empty(): _set_status("خدمات التوقيف تتطلب تسجيل الدخول.")
            else:
                var custody_error: Error = ApiClient.fetch_v23_police_custody_self()
                if custody_error != OK: _set_status("تعذر تحميل حالة التوقيف: " + str(custody_error))
        "warrants":
            if ApiClient.access_token.is_empty(): _set_status("نظام المطلوبين يتطلب تسجيل الدخول.")
            else:
                var warrants_error: Error = ApiClient.fetch_v23_police_warrants()
                if warrants_error != OK: _set_status("تعذر تحميل قائمة المطلوبين: " + str(warrants_error))
        _: _set_status("هذه النقطة موجودة، لكن لا توجد خدمة خادمية موصولة بها بعد.")

func _show_police_hq_elevator() -> void:
    var window := Window.new()
    window.title = "مصعد مركز الشرطة"
    window.size = Vector2i(380, 350)
    window.unresizable = true
    add_child(window)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 10)
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("margin_left", 18)
    column.add_theme_constant_override("margin_right", 18)
    column.add_theme_constant_override("margin_top", 18)
    column.add_theme_constant_override("margin_bottom", 18)
    window.add_child(column)
    var heading := Label.new()
    heading.text = "اختر الطابق — الوصول للقيادة يتحقق منه الخادم"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(heading)
    var floor_names := ["0 — المرآب والتجهيز", "1 — الاستقبال والخدمات", "2 — العمليات والوحدات", "3 — القيادة العليا"]
    for floor_index in range(4):
        var button := Button.new()
        button.text = floor_names[floor_index]
        button.custom_minimum_size.y = 48
        button.pressed.connect(func():
            window.queue_free()
            if floor_index == 3:
                _request_hq_room_access("floor", "chief_office", 3)
            else:
                _move_to_police_hq_floor(floor_index)
        )
        column.add_child(button)
    window.popup_centered()

func _move_to_police_hq_floor(floor_index: int) -> void:
    police_hq_floor = clampi(floor_index, 0, 3)
    player.global_position = police_hq_offset + Vector3(12.2, float(police_hq_floor) * 4.25 + 0.3, 3.0)
    _set_status("وصل المصعد إلى الطابق %d. استخدم الدوائر الزرقاء للخدمات." % police_hq_floor)

func _request_hq_room_access(action: String, room_id: String, floor_index: int) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("يجب تسجيل الدخول للتحقق من صلاحية هذه المنطقة على الخادم.")
        return
    if not pending_hq_action.is_empty() or pending_landmark_access:
        _set_status("جارٍ إكمال تحقق صلاحية سابق؛ انتظر قليلاً.")
        return
    pending_hq_action = action
    pending_hq_floor = floor_index
    var err: Error = ApiClient.check_v27_faction_room_access("police", room_id)
    if err != OK:
        pending_hq_action = ""
        pending_hq_floor = -1
        _set_status("تعذر إرسال طلب الصلاحية: " + str(err))
    else:
        _set_status("جارٍ التحقق من الرتبة والوحدة والدوام على الخادم...")

func _handle_hq_room_access(payload: Dictionary) -> void:
    var action := pending_hq_action
    var floor_index := pending_hq_floor
    pending_hq_action = ""
    pending_hq_floor = -1
    if not bool(payload.get("allowed", false)):
        _set_status("رفض الخادم الوصول: " + str(payload.get("reason", "denied")))
        return
    match action:
        "floor": _move_to_police_hq_floor(floor_index)
        "investigations":
            _set_status("تم التحقق من صلاحية التحقيقات. جارٍ تحميل سجلات القضايا المتاحة...")
            ApiClient.fetch_court_cases()
        "swat":
            _set_status("تم التحقق من تصريح SWAT. جارٍ تحميل ملف الوحدة...")
            pending_swat_briefing = true
            var swat_profile_error: Error = ApiClient.fetch_v40_faction_profile()
            if swat_profile_error != OK:
                pending_swat_briefing = false
                _set_status("تعذر تحميل ملف وحدة SWAT: " + str(swat_profile_error))
        "leadership":
            _set_status("تم التحقق من صلاحية القيادة. جارٍ تحميل سجل الأعضاء...")
            pending_faction_command_panel = true
            var roster_error: Error = ApiClient.fetch_v27_faction_roster()
            if roster_error != OK:
                pending_faction_command_panel = false
                _set_status("تعذر تحميل سجل الأعضاء: " + str(roster_error))


func _show_faction_command_panel(roster: Dictionary) -> void:
    var faction_id := str(roster.get("faction_id", GameCore.profile.faction_id)).to_lower()
    var faction_rank := int(GameCore.profile.faction_rank)
    var faction_names := {"police":"قيادة الشرطة", "army":"قيادة الجيش", "ems":"إدارة الإسعاف", "republican_guard":"قيادة الحرس الجمهوري"}
    var units := {
        "police":[["عام","general"],["الدوريات","patrol"],["المرور","traffic"],["التحقيقات","investigations"],["التدريب FTO","fto"],["SWAT","swat"],["القوات الخاصة UFS","ufs"]],
        "army":[["عام","general"],["المشاة","infantry"],["التدريب","training"],["أمن القاعدة","base_security"],["الإمداد","logistics"],["العمليات","operations"]],
        "ems":[["عام","general"],["الإسعاف","ambulance"],["الطوارئ","emergency"],["الفرز الطبي","triage"],["المركز الطبي","medical_center"],["النقل","transport"]],
        "republican_guard":[["عام","general"],["الحماية الشخصية","personal_protection"],["حماية الحكومة","government_protection"],["المواكب","convoy"],["المراسم","ceremonial"],["العمليات","operations"],["الآليات الثقيلة","heavy_vehicles"]]
    }
    var window := Window.new()
    window.title = "إدارة أعضاء " + str(faction_names.get(faction_id, "الفصيل"))
    window.size = Vector2i(620, 650)
    window.unresizable = false
    add_child(window)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 16)
    margin.add_theme_constant_override("margin_right", 16)
    margin.add_theme_constant_override("margin_top", 14)
    margin.add_theme_constant_override("margin_bottom", 14)
    margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    window.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    margin.add_child(column)
    var heading := Label.new()
    heading.text = "سجل الأعضاء والترقيات والتعيين في الوحدات"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(heading)
    var roster_box := RichTextLabel.new()
    roster_box.bbcode_enabled = false
    roster_box.fit_content = false
    roster_box.custom_minimum_size = Vector2(0, 190)
    roster_box.size_flags_vertical = Control.SIZE_EXPAND_FILL
    var members: Array = roster.get("members", [])
    if members.is_empty():
        roster_box.text = "لا يوجد أعضاء مسجلون في هذا الفصيل."
    else:
        var lines: PackedStringArray = ["المعرّف | الرتبة | الوحدة | الحالة"]
        for member_data in members:
            lines.append("%s | %s | %s | %s" % [str(member_data.get("account_id", "")), str(member_data.get("rank", "")), str(member_data.get("unit_id", "general")), ("في الدوام" if bool(member_data.get("on_duty", false)) else "خارج الدوام")])
        roster_box.text = "\n".join(lines)
    column.add_child(roster_box)
    column.add_child(HSeparator.new())
    var account_label := Label.new()
    account_label.text = "معرّف حساب العضو المستهدف"
    column.add_child(account_label)
    var account_input := LineEdit.new()
    account_input.placeholder_text = "مثال: 125"
    column.add_child(account_input)
    var rank_label := Label.new()
    rank_label.text = "الرتبة الجديدة (رتبتك الحالية: %d)" % faction_rank
    column.add_child(rank_label)
    var rank_input := SpinBox.new()
    rank_input.min_value = 1
    rank_input.max_value = max(1, faction_rank - 1)
    rank_input.value = max(1, faction_rank - 1)
    rank_input.step = 1
    column.add_child(rank_input)
    var unit_label := Label.new()
    unit_label.text = "الوحدة المعتمدة"
    column.add_child(unit_label)
    var unit_select := OptionButton.new()
    for unit_item in units.get(faction_id, [["عام", "general"]]):
        unit_select.add_item(str(unit_item[0]))
        unit_select.set_item_metadata(unit_select.item_count - 1, str(unit_item[1]))
    column.add_child(unit_select)
    var reason_label := Label.new()
    reason_label.text = "سبب القرار (إلزامي للتوثيق)"
    column.add_child(reason_label)
    var reason_input := LineEdit.new()
    reason_input.placeholder_text = "اكتب سبباً واضحاً لا يقل عن 5 أحرف"
    column.add_child(reason_input)
    var buttons := HBoxContainer.new()
    column.add_child(buttons)
    var submit := Button.new()
    submit.text = "حفظ التعيين"
    submit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    submit.custom_minimum_size.y = 46
    submit.pressed.connect(func():
        var account_id := int(account_input.text.strip_edges())
        var reason := reason_input.text.strip_edges()
        if account_id <= 0 or reason.length() < 5:
            _set_status("أدخل معرّف عضو صحيحاً وسبباً لا يقل عن 5 أحرف.")
            return
        var selected_unit := str(unit_select.get_item_metadata(unit_select.selected))
        var request_error: Error = ApiClient.appoint_v40_faction_member(account_id, int(rank_input.value), selected_unit, reason)
        if request_error != OK:
            _set_status("تعذر إرسال قرار التعيين: " + str(request_error))
            return
        window.queue_free()
        _set_status("جارٍ التحقق من الترقية والوحدة وتسجيل القرار على الخادم...")
    )
    buttons.add_child(submit)
    var refresh := Button.new()
    refresh.text = "تحديث القائمة"
    refresh.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    refresh.custom_minimum_size.y = 46
    refresh.pressed.connect(func():
        pending_faction_command_panel = true
        var refresh_error: Error = ApiClient.fetch_v27_faction_roster()
        if refresh_error != OK:
            pending_faction_command_panel = false
            _set_status("تعذر تحديث قائمة الأعضاء: " + str(refresh_error))
    )
    buttons.add_child(refresh)
    var close := Button.new()
    close.text = "إغلاق"
    close.custom_minimum_size.y = 42
    close.pressed.connect(window.queue_free)
    column.add_child(close)
    window.popup_centered()


func _show_swat_briefing_panel(profile: Dictionary) -> void:
    var faction_id := str(profile.get("faction_id", ""))
    var unit_id := str(profile.get("unit_id", "general"))
    var rank := int(profile.get("rank", 0))
    var on_duty := bool(profile.get("on_duty", false))
    var qualified := faction_id == "police" and unit_id == "swat" and rank >= 7 and on_duty
    if not qualified:
        _set_status("تم رفض فتح لوحة SWAT: يلزم الانتماء لوحدة SWAT والرتبة 7 أو أعلى والدوام الفعال.")
        return
    var window := Window.new()
    window.title = "غرفة عمليات SWAT"
    window.size = Vector2i(460, 390)
    window.unresizable = false
    add_child(window)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 10)
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    window.add_child(column)
    var heading := Label.new()
    heading.text = "إحاطة الوحدة الخاصة — SWAT"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(heading)
    var details := Label.new()
    details.text = "الرتبة: %d | الوحدة: SWAT | الحالة: في الدوام\\nالتصريح: مؤكد من الخادم" % rank
    details.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(details)
    column.add_child(HSeparator.new())
    var missions := Button.new()
    missions.text = "مهام الوحدة والدوريات"
    missions.custom_minimum_size.y = 48
    missions.pressed.connect(func():
        window.queue_free()
        var err: Error = ApiClient.fetch_v27_faction_tasks()
        if err != OK: _set_status("تعذر تحميل مهام الوحدة: " + str(err))
    )
    column.add_child(missions)
    var dispatch := Button.new()
    dispatch.text = "بلاغات ونداءات العمليات"
    dispatch.custom_minimum_size.y = 48
    dispatch.pressed.connect(func():
        window.queue_free()
        var err: Error = ApiClient.fetch_dispatch_calls("police")
        if err != OK: _set_status("تعذر تحميل البلاغات: " + str(err))
    )
    column.add_child(dispatch)
    var warrants := Button.new()
    warrants.text = "قائمة المطلوبين وأوامر البحث"
    warrants.custom_minimum_size.y = 48
    warrants.pressed.connect(func():
        window.queue_free()
        var err: Error = ApiClient.fetch_v23_police_warrants()
        if err != OK: _set_status("تعذر تحميل المطلوبين: " + str(err))
    )
    column.add_child(warrants)
    var close := Button.new()
    close.text = "إغلاق"
    close.custom_minimum_size.y = 42
    close.pressed.connect(window.queue_free)
    column.add_child(close)
    window.popup_centered()

func _show_police_duty_actions() -> void:
    var window := Window.new()
    window.title = "حالة دوام الشرطة"
    window.size = Vector2i(420, 420)
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    window.add_child(column)
    var title := Label.new()
    title.text = "إدارة الدوام والإجازة من الخادم"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(title)
    var start_button := Button.new()
    start_button.text = "بدء الدوام"
    start_button.pressed.connect(func():
        window.queue_free()
        var err: Error = ApiClient.start_v27_faction_duty()
        if err != OK: _set_status("تعذر بدء الدوام: " + str(err))
    )
    column.add_child(start_button)
    var end_button := Button.new()
    end_button.text = "إنهاء الدوام"
    end_button.pressed.connect(func():
        window.queue_free()
        var err: Error = ApiClient.end_v27_faction_duty()
        if err != OK: _set_status("تعذر إنهاء الدوام: " + str(err))
    )
    column.add_child(end_button)
    var leave_reason := LineEdit.new()
    leave_reason.placeholder_text = "سبب الإجازة (5 أحرف على الأقل)"
    column.add_child(leave_reason)
    var leave_duration := SpinBox.new()
    leave_duration.min_value = 1
    leave_duration.max_value = 336
    leave_duration.step = 1
    leave_duration.value = 24
    leave_duration.suffix = " ساعة"
    column.add_child(leave_duration)
    var request_leave_button := Button.new()
    request_leave_button.text = "إرسال طلب إجازة للقيادة"
    request_leave_button.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("طلب الإجازة يتطلب اتصالاً بحسابك.")
            return
        var request_error: Error = ApiClient.request_faction_leave(leave_reason.text, int(leave_duration.value))
        if request_error != OK: _set_status("تعذر إرسال طلب الإجازة: " + str(request_error))
        window.queue_free()
    )
    column.add_child(request_leave_button)
    var pending_leave_button := Button.new()
    pending_leave_button.text = "طلبات الإجازة المعلقة (للقيادة)"
    pending_leave_button.pressed.connect(func():
        window.queue_free()
        var pending_error: Error = ApiClient.fetch_pending_faction_leaves()
        if pending_error != OK: _set_status("تعذر تحميل طلبات الإجازة: " + str(pending_error))
    )
    column.add_child(pending_leave_button)
    window.popup_centered()

func _show_faction_leave_requests(payload: Dictionary) -> void:
    var window := Window.new()
    window.title = "طلبات الإجازة — قيادة الفصيل"
    window.size = Vector2i(520, 460)
    window.unresizable = false
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    window.add_child(column)
    var requests: Array = payload.get("requests", [])
    var header := Label.new()
    header.text = "الطلبات المعلقة: %d — لا يمكن مراجعة طلب من فصيل آخر." % requests.size()
    column.add_child(header)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(list)
    if requests.is_empty():
        var empty_label := Label.new()
        empty_label.text = "لا توجد طلبات معلقة حالياً."
        list.add_child(empty_label)
    for entry in requests:
        var request_box := VBoxContainer.new()
        request_box.add_theme_constant_override("separation", 4)
        var info := Label.new()
        info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        info.text = "عضو #%s | %s | %s ساعة" % [str(entry.get("account_id", "?")), str(entry.get("reason", "")), str(entry.get("duration_hours", 24))]
        request_box.add_child(info)
        var actions := HBoxContainer.new()
        var approve := Button.new()
        approve.text = "موافقة"
        var leave_id := int(entry.get("leave_id", 0))
        approve.pressed.connect(func():
            var review_error: Error = ApiClient.review_faction_leave(leave_id, "approve")
            if review_error != OK: _set_status("تعذرت الموافقة: " + str(review_error))
            window.queue_free()
        )
        actions.add_child(approve)
        var reject := Button.new()
        reject.text = "رفض"
        reject.pressed.connect(func():
            var review_error: Error = ApiClient.review_faction_leave(leave_id, "reject")
            if review_error != OK: _set_status("تعذر رفض الطلب: " + str(review_error))
            window.queue_free()
        )
        actions.add_child(reject)
        request_box.add_child(actions)
        list.add_child(request_box)
    window.popup_centered()

func _show_faction_task_board(payload: Dictionary) -> void:
    var window := Window.new()
    window.title = "مهام " + str({"police":"الشرطة","army":"الجيش","ems":"الإسعاف","republican_guard":"الحرس الجمهوري","mechanic":"الميكانيك","taxi":"سيارات الأجرة","media":"الإعلام","government":"الإدارة","gang":"العصابة"}.get(str(payload.get("faction_id", "")), "الفصيل"))
    window.size = Vector2i(480, 520)
    window.unresizable = false
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    window.add_child(column)
    var header := Label.new()
    header.text = "احجز مهمة متاحة لفصيلك، نفّذها داخل RP، ثم أرسل تقرير الإتمام. الخادم يتحقق من الرتبة والوحدة والدوام."
    header.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(header)
    var duty_state := Label.new()
    duty_state.text = "حالة الدوام: " + ("في الدوام" if bool(payload.get("on_duty", false)) else "خارج الدوام — يلزم بدء الدوام لاستلام المهام")
    duty_state.horizontal_alignment = HORIZONTAL_ALIGNMENT.CENTER
    column.add_child(duty_state)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(list)
    var tasks: Array = payload.get("tasks", [])
    if tasks.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد مهام متاحة حالياً."
        list.add_child(empty)
    for task in tasks:
        if not task is Dictionary: continue
        var task_id := int(task.get("id", 0))
        var task_title := str(task.get("title", "مهمة"))
        var task_description := str(task.get("description", ""))
        var task_unit := str(task.get("unit_id", "general"))
        var task_min_rank := int(task.get("min_rank", 1))
        var task_button := Button.new()
        var task_status := str(task.get("status", "open"))
        task_button.text = task_title + (" — حجز المهمة" if task_status == "open" else " — إرسال تقرير الإتمام" if task_status == "claimed" else " — مكتملة")
        task_button.disabled = not bool(task.get("available", false)) or not task_status in ["open", "claimed"]
        task_button.custom_minimum_size.y = 52
        var detail := Label.new()
        detail.text = task_description + "\nالوحدة: %s | الرتبة المطلوبة: %d" % [task_unit, task_min_rank]
        detail.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        list.add_child(detail)
        var captured_task_id := task_id
        var captured_status := task_status
        task_button.pressed.connect(func():
            if captured_status == "claimed":
                _show_task_report_form(captured_task_id, str({"police":"الشرطة","army":"الجيش","ems":"الإسعاف","republican_guard":"الحرس الجمهوري","mechanic":"الميكانيك","taxi":"سيارات الأجرة","media":"الإعلام","government":"الإدارة","gang":"العصابة"}.get(str(payload.get("faction_id", "")), "الفصيل")))
            else:
                window.queue_free()
                var err: Error = ApiClient.claim_v27_faction_task(captured_task_id)
                if err != OK: _set_status("تعذر حجز المهمة: " + str(err))
        )
        list.add_child(task_button)
    window.popup_centered()

func _show_police_fines(payload: Dictionary) -> void:
    var window := Window.new()
    window.title = "مخالفاتي المرورية"
    window.size = Vector2i(460, 430)
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    window.add_child(column)
    var heading := Label.new()
    heading.text = "راجع السبب والمبلغ والحالة. الدفع يُخصم من رصيدك النقدي على الخادم."
    heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(heading)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(list)
    var fines: Array = payload.get("items", [])
    if fines.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد مخالفات مسجلة على الحساب."
        list.add_child(empty)
    for fine in fines:
        if not fine is Dictionary: continue
        var fine_id := int(fine.get("id", 0))
        var paid := bool(fine.get("paid", false))
        var button := Button.new()
        button.text = "#%d | %s | %s WCR | %s" % [fine_id, str(fine.get("reason", "مخالفة")), str(fine.get("amount", 0)), "مسددة" if paid else "اضغط للتسوية"]
        button.disabled = paid
        button.custom_minimum_size.y = 48
        var captured_fine_id := fine_id
        button.pressed.connect(func():
            window.queue_free()
            var err: Error = ApiClient.pay_traffic_fine(captured_fine_id)
            if err != OK: _set_status("تعذر تسوية المخالفة: " + str(err))
        )
        list.add_child(button)
    window.popup_centered()

func _show_faction_fleet(payload: Dictionary) -> void:
    var window := Window.new()
    window.title = "مرآب أسطول " + str({"police":"الشرطة","army":"الجيش","ems":"الإسعاف","republican_guard":"الحرس الجمهوري"}.get(str(payload.get("faction_id", "")), "الفصيل"))
    window.size = Vector2i(460, 460)
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    window.add_child(column)
    var active: Dictionary = payload.get("active_checkout", {})
    var header := Label.new()
    header.text = "العهدة النشطة: " + (str(active.get("model_id", "لا توجد")) if not active.is_empty() else "لا توجد")
    column.add_child(header)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(list)
    for vehicle_data in payload.get("vehicles", []):
        if not vehicle_data is Dictionary: continue
        var model_id := str(vehicle_data.get("model_id", ""))
        var vehicle_label := str(vehicle_data.get("label", model_id))
        var available := bool(vehicle_data.get("available_to_member", false))
        var button := Button.new()
        button.text = vehicle_label + (" — استلام" if available and active.is_empty() else " — غير متاحة حسب الرتبة/الوحدة/الدوام")
        button.disabled = not available or not active.is_empty()
        button.custom_minimum_size.y = 50
        var captured_model := model_id
        button.pressed.connect(func():
            window.queue_free()
            var err: Error = ApiClient.checkout_v27_faction_vehicle(captured_model)
            if err != OK: _set_status("تعذر استلام المركبة: " + str(err))
        )
        list.add_child(button)
    window.popup_centered()

func _exit_interior() -> void:
    if is_instance_valid(interior_root):
        interior_root.queue_free()
    interior_root = null
    interior_active = false
    var exit_offset := Vector3(0,0.3,9.0)
    if active_interior_role in ["Hospital", "Mechanic", "Apartment"]:
        exit_offset = Vector3(0,0.3,-4.0)
    player.global_position = interior_origin + exit_offset
    _set_status("خرجت من " + active_interior_name + ".")
    active_interior_name = ""
    active_interior_role = ""

func _process(delta: float) -> void:
    if is_instance_valid(world_expansion) and is_instance_valid(player):
        var stream_target: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
        world_expansion.call("set_stream_focus", stream_target.global_position)
    _position_save_elapsed += delta
    var race_position_target: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
    if is_instance_valid(racing_dashboard) and is_instance_valid(race_position_target):
        racing_dashboard.update_local_position(race_position_target.global_position)
    var position_save_interval := 1.5 if is_instance_valid(racing_dashboard) and racing_dashboard.is_live_racing() else 20.0
    if _position_save_elapsed >= position_save_interval and not ApiClient.access_token.is_empty():
        _position_save_elapsed = 0.0
        var save_target: Node3D = vehicle if in_vehicle else player
        ApiClient.save_player_position(save_target.global_position, save_target.rotation.y)
    if in_vehicle and active_server_vehicle_id > 0 and not active_vehicle_lease_token.is_empty():
        vehicle_state_elapsed += delta
        if vehicle_state_elapsed >= 10.0:
            vehicle_state_elapsed = 0.0
            var movement_speed := float(vehicle.get("speed"))
            ApiClient.save_owned_vehicle_state(active_server_vehicle_id, active_vehicle_lease_token, vehicle.global_position, vehicle.rotation.y, absf(movement_speed))
    if not ApiClient.access_token.is_empty():
        world_sync_elapsed += delta
        if world_sync_elapsed >= 15.0:
            world_sync_elapsed = 0.0
            V26WorldService.world_state()
            V26WorldService.incidents()
    move_input = Vector2(float(held_right) - float(held_left), float(held_back) - float(held_forward))
    if is_instance_valid(player):
        var sync_target: Node3D = vehicle if in_vehicle else player
        if not in_vehicle:
            var local_animation_state := "run" if bool(player.get("is_sprinting")) and move_input.length() > 0.01 else ("walk" if move_input.length() > 0.01 else "idle")
            ApiClient.send_world_input(move_input, run_held, local_animation_state)
        else:
            ApiClient.send_world_position(sync_target.global_position, sync_target.rotation.y)
    _update_remote_players(delta)
    var character_visual := player.get_node_or_null("CharacterVisual")
    if character_visual and character_visual.has_method("set_motion"):
        character_visual.call("set_motion", Vector2(player.velocity.x, player.velocity.z).length(), player.is_on_floor())
        if character_visual.has_method("set_surface_alignment"):
            character_visual.call("set_surface_alignment", player.get_floor_normal())
        if character_visual.has_method("set_animation_state"):
            character_visual.call("set_animation_state", "run" if bool(player.get("is_sprinting")) and player.velocity.length() > 0.2 else ("walk" if player.velocity.length() > 0.2 else "idle"))
    if interior_active and active_interior_name == "مركز الشرطة":
        _update_police_hq_prompt()
    elif interior_active and active_interior_name == "القاعدة العسكرية الرئيسية":
        _update_army_hq_prompt()
    elif interior_active and (active_interior_name == "مقر الحرس الجمهوري" or active_interior_name == "القصر السيادي"):
        _update_guard_prompt()
    elif interior_active and active_interior_name == "مستشفى وايز سيتي العام":
        _update_hospital_prompt()
    if interior_active:
        mode_label.text = "داخل المبنى: " + active_interior_name
        player.set("mobile_input", move_input)
        player.set("run_held", run_held)
    elif in_vehicle:
        vehicle.set("drive_input", move_input)
        mode_label.text = "الوضع: قيادة | " + str(vehicle.call("speed_kmh")) + " كم/س | ناقل " + str(vehicle.call("gear_label")) + " | وقود " + str(int(float(vehicle.get("fuel_percent")))) + "%"
    else:
        player.set("mobile_input", move_input)
        player.set("run_held", run_held)
        mode_label.text = "الوضع: مشي" + (" | ركض" if bool(player.get("is_sprinting")) else "") + " | طاقة " + str(int(float(player.get("stamina")))) + "%"
    if not active_local_job_id.is_empty() and player.global_position.distance_to(active_local_job_target) < 16.0:
        hint_label.text = "أنت قرب نقطة الوظيفة: اضغط دخول/خروج لتسليم المهمة"
    else:
        hint_label.text = "قفز: زر قفز/Space | اسحب يمين الشاشة للدوران والقرص للتقريب"

func _on_live_player_update(account_id: int, position: Vector3, heading: float, animation_state: String = "") -> void:
    if account_id <= 0: return
    var remote: Node3D = remote_players.get(account_id)
    if not is_instance_valid(remote):
        remote = Node3D.new()
        remote.name = "RemotePlayer_" + str(account_id)
        var character := CHARACTER_VISUAL_SCRIPT.new() as Node3D
        character.name = "CharacterVisual"
        remote.add_child(character)
        character.call_deferred("set_variant", account_id)
        add_child(remote)
        remote.global_position = position
        remote.rotation.y = heading
        remote.set_meta("remote_target_position", position)
        remote.set_meta("remote_target_heading", heading)
        remote.set_meta("remote_last_update", Time.get_ticks_msec() / 1000.0)
        remote.set_meta("remote_animation_state", animation_state)
        remote_players[account_id] = remote
    else:
        remote.set_meta("remote_target_position", position)
        remote.set_meta("remote_target_heading", heading)
        remote.set_meta("remote_last_update", Time.get_ticks_msec() / 1000.0)
        if not animation_state.is_empty():
            remote.set_meta("remote_animation_state", animation_state)

func _on_live_player_avatar(account_id: int, avatar: Dictionary) -> void:
    if account_id <= 0 or avatar.is_empty():
        return
    var remote: Node3D = remote_players.get(account_id)
    if not is_instance_valid(remote):
        remote = Node3D.new()
        remote.name = "RemotePlayer_" + str(account_id)
        var character := CHARACTER_VISUAL_SCRIPT.new() as Node3D
        character.name = "CharacterVisual"
        remote.add_child(character)
        add_child(remote)
        remote_players[account_id] = remote
    remote.set_meta("avatar", avatar.duplicate(true))
    var visual := remote.get_node_or_null("CharacterVisual")
    if visual and visual.has_method("apply_network_appearance"):
        visual.call("apply_network_appearance", avatar)

func _update_remote_players(delta: float) -> void:
    var now := Time.get_ticks_msec() / 1000.0
    for account_id in remote_players.keys():
        var remote: Node3D = remote_players[account_id]
        if not is_instance_valid(remote):
            remote_players.erase(account_id)
            continue
        var target: Vector3 = remote.get_meta("remote_target_position", remote.global_position)
        var heading := float(remote.get_meta("remote_target_heading", remote.rotation.y))
        var error_distance := remote.global_position.distance_to(target)
        if error_distance > 18.0:
            remote.global_position = target
        else:
            var blend := 1.0 - exp(-delta / 0.10)
            remote.global_position = remote.global_position.lerp(target, blend)
        remote.rotation.y = lerp_angle(remote.rotation.y, heading, 1.0 - exp(-delta / 0.10))
        var character := remote.get_node_or_null("CharacterVisual")
        if character and character.has_method("set_motion"):
            var age := maxf(0.001, now - float(remote.get_meta("remote_last_update", now)))
            var estimated_speed := minf(7.2, error_distance / age)
            character.call("set_motion", estimated_speed, true)
            if character.has_method("set_animation_state"):
                var explicit_state := str(remote.get_meta("remote_animation_state", ""))
                character.call("set_animation_state", explicit_state if explicit_state in ["idle", "walk", "run", "sit", "stand", "interact", "work", "combat", "fall", "down"] else ("run" if estimated_speed > 5.4 else ("walk" if estimated_speed > 0.15 else "idle")))
            if character.has_method("set_lod_distance") and is_instance_valid(player):
                character.call("set_lod_distance", remote.global_position.distance_to(player.global_position))

func _on_world_player_left(account_id: int) -> void:
    if account_id <= 0: return
    var remote: Node3D = remote_players.get(account_id)
    if is_instance_valid(remote):
        remote.queue_free()
    remote_players.erase(account_id)

func _on_world_connection_changed(connected: bool) -> void:
    if connected:
        _set_status("متصل بالعالم الجماعي المباشر — مزامنة مواقع اللاعبين")
    else:
        if ApiClient.access_token.is_empty():
            _set_status("العالم المحلي — سجّل الدخول للاتصال باللاعبين الآخرين")

func _apply_world_state(payload: Dictionary) -> void:
    var state: Dictionary = payload.get("state", payload)
    var day_seconds := float(state.get("day_seconds", 43200))
    var hour := day_seconds / 3600.0
    var daylight := clampf(sin((hour - 6.0) * PI / 12.0) * 0.5 + 0.5, 0.08, 1.0)
    world_weather = str(state.get("weather", "clear"))
    if is_instance_valid(world_audio):
        world_audio.call("set_world_state", hour, world_weather)
    world_traffic_level = int(state.get("traffic_level", 1))
    if is_instance_valid(world_sun):
        world_sun.light_energy = lerpf(0.16, 1.0, daylight)
        world_sun.rotation_degrees = Vector3(-18.0 - daylight * 52.0, -32.0, 0.0)
        world_sun.light_color = Color("#9bb9ff") if daylight < 0.35 else Color("#fff0c2")
    _set_district_night(daylight < 0.32)
    if is_instance_valid(weather_visuals):
        weather_visuals.set_weather(world_weather, bool(touch_settings.get("weather_effects", true)))
    if is_instance_valid(world_environment):
        var weather_tint := {"clear":Color(0.69,0.74,0.82),"rain":Color(0.42,0.50,0.62),"snow":Color(0.74,0.80,0.88),"fog":Color(0.55,0.60,0.62),"storm":Color(0.25,0.30,0.40)}
        world_environment.environment.ambient_light_color = weather_tint.get(world_weather, Color(0.69,0.74,0.82))
        world_environment.environment.ambient_light_energy = lerpf(0.12, 0.45, daylight)
    _set_status("العالم: " + world_weather + " | الساعة " + str(int(hour)) + ":00 | الازدحام " + str(world_traffic_level))

func _on_admin_notification(action: String, reason: String, duration_seconds: int) -> void:
    var labels := {"warn":"تحذير إداري", "mute":"تم كتمك", "unmute":"تم رفع الكتم", "jail":"تم سجنك", "kick":"تم طردك", "ban":"تم حظرك", "unban":"تم رفع الحظر"}
    _set_status(str(labels.get(action, "إشعار إداري")) + " | السبب: " + reason + " | المدة: " + str(duration_seconds) + " ثانية")

func _set_status(value: String) -> void:
    if status_label:
        status_label.text = value

func _touch_control_at(point: Vector2) -> bool:
    for action in touch_buttons:
        var button: Control = touch_buttons[action]
        if is_instance_valid(button) and button.visible and button.get_global_rect().has_point(point):
            return true
    for panel in [rp_panel, vehicle_panel, online_panel]:
        if is_instance_valid(panel) and panel.visible and panel.get_global_rect().has_point(point):
            return true
    return is_instance_valid(player_experience_ui) and player_experience_ui.visible


func _input(event: InputEvent) -> void:
    if event is InputEventScreenTouch:
        if event.pressed:
            var screen_width := get_viewport().get_visible_rect().size.x
            if event.position.x > screen_width * 0.52 and not _touch_control_at(event.position):
                _touch_points[event.index] = event.position
            else:
                _touch_points.erase(event.index)
            if _touch_points.size() >= 2:
                touch_look_index = -1
                var ids := _touch_points.keys()
                _pinch_last_distance = Vector2(_touch_points[ids[0]]).distance_to(Vector2(_touch_points[ids[1]]))
            elif _touch_points.has(event.index):
                touch_look_index = event.index
        else:
            _touch_points.erase(event.index)
            if event.index == touch_look_index:
                touch_look_index = -1
            if _touch_points.size() < 2:
                _pinch_last_distance = 0.0
    elif event is InputEventScreenDrag:
        if _touch_points.has(event.index):
            _touch_points[event.index] = event.position
        if _touch_points.size() >= 2:
            var ids := _touch_points.keys()
            var pinch_distance := Vector2(_touch_points[ids[0]]).distance_to(Vector2(_touch_points[ids[1]]))
            if _pinch_last_distance > 0.0 and is_instance_valid(camera):
                camera.position.z = clampf(camera.position.z - (pinch_distance - _pinch_last_distance) * 0.018, 4.0, 11.0)
            _pinch_last_distance = pinch_distance
        elif event.index == touch_look_index:
            _rotate_camera(event.relative)
    elif event is InputEventMouseMotion and Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT):
        _rotate_camera(event.relative)
    elif event is InputEventMouseButton and event.pressed and is_instance_valid(camera):
        if event.button_index == MOUSE_BUTTON_WHEEL_UP:
            camera.position.z = maxf(4.0, camera.position.z - 0.6)
        elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
            camera.position.z = minf(11.0, camera.position.z + 0.6)
    elif event is InputEventKey and event.pressed and not event.echo:
        if event.keycode == KEY_E:
            _toggle_vehicle()
        elif event.keycode == KEY_L:
            _toggle_headlights()
        elif event.keycode == KEY_SPACE and get_viewport().gui_get_focus_owner() == null and is_instance_valid(player) and not in_vehicle:
            player.set("jump_requested", true)
        elif event.keycode == KEY_ESCAPE and is_instance_valid(rp_panel):
            rp_panel.visible = false

func _rotate_camera(delta_pos: Vector2) -> void:
    if not camera_pivot:
        return
    camera_pivot.rotation.y -= delta_pos.x * 0.004
    var cam := camera_pivot.get_node_or_null("FollowCamera") as Camera3D
    if cam:
        cam.rotation.x = clamp(cam.rotation.x - delta_pos.y * 0.003, -0.5, 0.25)

func _notification(what: int) -> void:
    if what == NOTIFICATION_WM_CLOSE_REQUEST or what == NOTIFICATION_APPLICATION_PAUSED:
        if is_instance_valid(player):
            var save_target: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
            GameCore.profile.last_spawn = [save_target.global_position.x, save_target.global_position.y, save_target.global_position.z]
            if not ApiClient.access_token.is_empty():
                ApiClient.save_player_position(save_target.global_position, save_target.rotation.y)
        GameCore.save_local()


func _police_window(title_text: String, size: Vector2i = Vector2i(500, 540)) -> Dictionary:
    var window := Window.new()
    window.title = title_text
    window.size = size
    window.unresizable = false
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    window.add_child(column)
    return {"window": window, "column": column}

func _show_police_equipment(payload: Dictionary) -> void:
    var ui := _police_window("مخزون وتجهيزات الشرطة", Vector2i(540, 580))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var header := Label.new()
    header.text = "نقاط الشرطة: %d | الرتبة: %d | الوحدة: %s | الدوام: %s" % [int(payload.get("points", 0)), int(payload.get("rank", 0)), str(payload.get("unit_id", "عام")), "نشط" if bool(payload.get("on_duty", false)) else "منتهٍ"]
    header.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    header.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(header)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    list.layout_direction = Control.LAYOUT_DIRECTION_RTL
    scroll.add_child(list)
    var labels := {"radio":"جهاز اتصال لاسلكي", "body_armor":"درع واقٍ", "service_pistol":"مسدس خدمة — سجل عتاد RP فقط", "taser":"تيزر تدريبي — سجل عتاد RP فقط", "swat_carbine":"بندقية تدريبية — سجل عتاد RP فقط"}
    for entry in payload.get("items", []):
        if not entry is Dictionary: continue
        var item_id := str(entry.get("item_id", ""))
        var row := VBoxContainer.new()
        row.add_theme_constant_override("separation", 4)
        list.add_child(row)
        var info := Label.new()
        info.text = "%s | التكلفة: %d نقطة | المخزون: %d | بحوزتك: %d | الرتبة المطلوبة: %d%s" % [str(labels.get(item_id, item_id)), int(entry.get("points", 0)), int(entry.get("quantity_available", 0)), int(entry.get("issued_quantity", 0)), int(entry.get("rank", 1)), " | غير مؤهل حالياً" if not bool(entry.get("eligible", false)) else ""]
        info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        info.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        row.add_child(info)
        var buttons := HBoxContainer.new()
        buttons.layout_direction = Control.LAYOUT_DIRECTION_RTL
        row.add_child(buttons)
        var issued := int(entry.get("issued_quantity", 0))
        var issue_button := Button.new()
        issue_button.text = "استلام عهدة" if issued <= 0 else "إرجاع العهدة"
        issue_button.custom_minimum_size.y = 44
        issue_button.disabled = not bool(entry.get("eligible", false)) or (issued <= 0 and not bool(payload.get("on_duty", false)))
        var captured_item := item_id
        var was_issued := issued > 0
        issue_button.pressed.connect(func():
            window.queue_free()
            var result: Error = ApiClient.return_v23_police_equipment(captured_item) if was_issued else ApiClient.issue_v23_police_equipment(captured_item)
            if result != OK: _set_status("تعذر تحديث العهدة: " + str(result))
        )
        buttons.add_child(issue_button)
        var buy_button := Button.new()
        buy_button.text = "شراء بالنقاط"
        buy_button.custom_minimum_size.y = 44
        buy_button.disabled = not bool(entry.get("eligible", false)) or bool(entry.get("owned", false)) or int(entry.get("quantity_available", 0)) <= 0
        buy_button.pressed.connect(func():
            window.queue_free()
            var result: Error = ApiClient.purchase_v23_police_equipment(captured_item)
            if result != OK: _set_status("تعذر إرسال طلب الشراء: " + str(result))
        )
        buttons.add_child(buy_button)
    window.popup_centered()

func _show_faction_training_exam(payload: Dictionary) -> void:
    var ui := _police_window("اختبار الفصيل: " + str(payload.get("title", "التدريب")), Vector2i(560, 600))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var course_id := str(payload.get("course_id", "police_basic"))
    var heading := Label.new()
    heading.text = "اختر الإجابة المناسبة؛ التصحيح وحفظ الاجتياز يتمان على الخادم. درجة النجاح: %d" % int(payload.get("pass_score", 0))
    heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(heading)
    var answers: Dictionary = {}
    for question in payload.get("questions", []):
        if not question is Dictionary: continue
        var question_id := str(question.get("id", ""))
        var prompt := Label.new()
        prompt.text = str(question.get("prompt", ""))
        prompt.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        column.add_child(prompt)
        var options := OptionButton.new()
        options.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        options.layout_direction = Control.LAYOUT_DIRECTION_RTL
        for option in question.get("options", []): options.add_item(str(option))
        options.select(0)
        var captured_question_id := question_id
        options.item_selected.connect(func(index: int): answers[captured_question_id] = index)
        answers[question_id] = 0
        column.add_child(options)
    var submit := Button.new()
    submit.text = "إرسال الإجابات للتصحيح الخادمي"
    submit.custom_minimum_size.y = 48
    submit.pressed.connect(func():
        window.queue_free()
        var err: Error = ApiClient.submit_v23_training_exam(course_id, answers)
        if err != OK: _set_status("تعذر إرسال الاختبار: " + str(err))
    )
    column.add_child(submit)
    window.popup_centered()

func _show_police_custody_panel(payload: Dictionary, show_roster: bool) -> void:
    var ui := _police_window("سجل التوقيف والإفراج" if show_roster else "حالة التوقيف الشخصية", Vector2i(540, 560))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    if not show_roster:
        var active := bool(payload.get("active", false))
        var status := Label.new()
        status.text = "حالة التوقيف: %s" % ("نشط — المتبقي %d ثانية" % int(payload.get("seconds_remaining", 0)) if active else "لا يوجد توقيف نشط")
        status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        column.add_child(status)
        if active:
            var reason := Label.new()
            reason.text = "السبب: " + str(payload.get("reason", ""))
            reason.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            column.add_child(reason)
        var surrender := Button.new()
        surrender.text = "تسليم ذاتي (يتطلب أمراً أو حكماً قائماً)"
        surrender.custom_minimum_size.y = 48
        surrender.pressed.connect(func():
            window.queue_free()
            var err: Error = ApiClient.surrender_v23_police_custody()
            if err != OK: _set_status("تعذر إرسال طلب التسليم الذاتي: " + str(err))
        )
        column.add_child(surrender)
        var manage := Button.new()
        manage.text = "فتح سجل التوقيف وإجراءات الضبط (للمصرح لهم)"
        manage.custom_minimum_size.y = 48
        manage.pressed.connect(func():
            window.queue_free()
            var err: Error = ApiClient.fetch_v23_police_custody_roster()
            if err != OK: _set_status("تعذر تحميل سجل التوقيف: " + str(err))
        )
        column.add_child(manage)
    else:
        var roster: Array = payload.get("items", [])
        if roster.is_empty():
            var empty := Label.new()
            empty.text = "لا توجد سجلات توقيف نشطة."
            column.add_child(empty)
        for booking in roster:
            if not booking is Dictionary: continue
            var line := Label.new()
            line.text = "الحساب #%d | متبقٍ %d ثانية | %s" % [int(booking.get("target_account_id", 0)), int(booking.get("seconds_remaining", 0)), str(booking.get("reason", ""))]
            line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            column.add_child(line)
            var release := Button.new()
            release.text = "إفراج مصرح للحساب #%d" % int(booking.get("target_account_id", 0))
            release.custom_minimum_size.y = 44
            var release_id := int(booking.get("target_account_id", 0))
            release.pressed.connect(func():
                window.queue_free()
                var err: Error = ApiClient.release_v23_police_custody(release_id)
                if err != OK: _set_status("تعذر طلب الإفراج: " + str(err))
            )
            column.add_child(release)
        column.add_child(HSeparator.new())
        var form_title := Label.new()
        form_title.text = "تسجيل توقيف جديد — يتحقق الخادم من الصلاحيات والمدة"
        column.add_child(form_title)
        var account_input := LineEdit.new()
        account_input.placeholder_text = "رقم حساب اللاعب"
        account_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
        column.add_child(account_input)
        var reason_input := LineEdit.new()
        reason_input.placeholder_text = "سبب موثق (5 أحرف على الأقل)"
        column.add_child(reason_input)
        var duration_input := SpinBox.new()
        duration_input.min_value = 60
        duration_input.max_value = 86400
        duration_input.step = 60
        duration_input.value = 300
        duration_input.prefix = "المدة بالثواني: "
        column.add_child(duration_input)
        var book := Button.new()
        book.text = "إرسال طلب التوقيف للخادم"
        book.custom_minimum_size.y = 48
        book.pressed.connect(func():
            var account_id := int(account_input.text)
            var reason_text := reason_input.text.strip_edges()
            var duration := int(duration_input.value)
            window.queue_free()
            var err: Error = ApiClient.book_v23_police_custody(account_id, reason_text, duration)
            if err != OK: _set_status("بيانات التوقيف غير صالحة أو تعذر إرسالها: " + str(err))
        )
        column.add_child(book)
    window.popup_centered()

func _show_police_warrants(payload: Dictionary) -> void:
    var ui := _police_window("سجل المطلوبين وأوامر البحث", Vector2i(540, 560))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var warrants: Array = payload.get("items", [])
    if warrants.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد أوامر بحث نشطة."
        column.add_child(empty)
    for item in warrants:
        if not item is Dictionary: continue
        var text := Label.new()
        text.text = "الحساب #%d | خطورة %d | %s" % [int(item.get("target_account_id", 0)), int(item.get("severity", 1)), str(item.get("reason", ""))]
        text.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        column.add_child(text)
        var close_button := Button.new()
        close_button.text = "إغلاق أمر الحساب #%d" % int(item.get("target_account_id", 0))
        var close_id := int(item.get("target_account_id", 0))
        close_button.pressed.connect(func():
            window.queue_free()
            var err: Error = ApiClient.manage_v23_police_warrant(close_id, "إغلاق بعد مراجعة السجل", 1, "close")
            if err != OK: _set_status("تعذر إغلاق أمر البحث: " + str(err))
        )
        column.add_child(close_button)
    column.add_child(HSeparator.new())
    var account_input := LineEdit.new()
    account_input.placeholder_text = "رقم حساب المطلوب"
    account_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(account_input)
    var reason_input := LineEdit.new()
    reason_input.placeholder_text = "سبب أمر البحث (5 أحرف على الأقل)"
    column.add_child(reason_input)
    var severity := SpinBox.new()
    severity.min_value = 1
    severity.max_value = 5
    severity.value = 1
    severity.prefix = "درجة الخطورة: "
    column.add_child(severity)
    var issue := Button.new()
    issue.text = "إصدار أمر بحث خادمي"
    issue.custom_minimum_size.y = 48
    issue.pressed.connect(func():
        var target_id := int(account_input.text)
        var reason := reason_input.text.strip_edges()
        var level := int(severity.value)
        window.queue_free()
        var err: Error = ApiClient.manage_v23_police_warrant(target_id, reason, level, "issue")
        if err != OK: _set_status("تعذر إرسال أمر البحث: " + str(err))
    )
    column.add_child(issue)
    window.popup_centered()

func _show_court_cases(payload: Dictionary) -> void:
    var ui := _police_window("ملفات التحقيق والقضايا", Vector2i(560, 600))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var cases: Array = payload.get("items", [])
    if cases.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد قضايا ظاهرة لهذا الحساب أو لوحدة التحقيقات."
        column.add_child(empty)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    list.layout_direction = Control.LAYOUT_DIRECTION_RTL
    scroll.add_child(list)
    for item in cases:
        if not item is Dictionary: continue
        var summary := Label.new()
        summary.text = "القضية #%d | المتهم #%d | %s | الحالة: %s\n%s" % [int(item.get("id", 0)), int(item.get("defendant_id", 0)), str(item.get("charge", "")), str(item.get("status", "")), str(item.get("details", ""))]
        summary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        summary.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        list.add_child(summary)
        var evidence := Button.new()
        evidence.text = "إضافة دليل للقضية #%d" % int(item.get("id", 0))
        var case_id := int(item.get("id", 0))
        evidence.pressed.connect(func(): _show_evidence_form(case_id))
        list.add_child(evidence)
        list.add_child(HSeparator.new())
    var create := Button.new()
    create.text = "فتح قضية جديدة (لوحدة التحقيقات المصرح لها)"
    create.custom_minimum_size.y = 48
    create.pressed.connect(func(): _show_new_case_form())
    column.add_child(create)
    window.popup_centered()

func _show_new_case_form() -> void:
    var ui := _police_window("فتح ملف قضية", Vector2i(500, 400))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var defendant := LineEdit.new()
    defendant.placeholder_text = "رقم حساب المتهم"
    defendant.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(defendant)
    var charge := LineEdit.new()
    charge.placeholder_text = "التهمة (3 أحرف على الأقل)"
    column.add_child(charge)
    var details := TextEdit.new()
    details.placeholder_text = "تفاصيل وملخص التحقيق (5 أحرف على الأقل)"
    details.custom_minimum_size.y = 160
    column.add_child(details)
    var submit := Button.new()
    submit.text = "إرسال القضية للتحقق الخادمي"
    submit.custom_minimum_size.y = 48
    submit.pressed.connect(func():
        var defendant_id := int(defendant.text)
        var charge_text := charge.text.strip_edges()
        var details_text := details.text.strip_edges()
        window.queue_free()
        var err: Error = ApiClient.file_court_case(defendant_id, charge_text, details_text)
        if err != OK: _set_status("تعذر إرسال ملف القضية: " + str(err))
    )
    column.add_child(submit)
    window.popup_centered()

func _show_evidence_form(case_id: int) -> void:
    var ui := _police_window("إرفاق دليل للقضية #%d" % case_id, Vector2i(500, 400))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var evidence_type := LineEdit.new()
    evidence_type.placeholder_text = "نوع الدليل، مثل: إفادة أو سجل أو صورة"
    column.add_child(evidence_type)
    var description := TextEdit.new()
    description.placeholder_text = "وصف الدليل ومصدره (5 أحرف على الأقل)"
    description.custom_minimum_size.y = 180
    column.add_child(description)
    var submit := Button.new()
    submit.text = "إرسال الدليل للتحقق الخادمي"
    submit.custom_minimum_size.y = 48
    submit.pressed.connect(func():
        var kind := evidence_type.text.strip_edges()
        var details := description.text.strip_edges()
        window.queue_free()
        var err: Error = ApiClient.submit_case_evidence(case_id, kind, details)
        if err != OK: _set_status("تعذر إرفاق الدليل: " + str(err))
    )
    column.add_child(submit)
    window.popup_centered()

func _show_police_range_training() -> void:
    police_range_hits = 0
    var ui := _police_window("ميدان التدريب الشرطي — 10 أهداف", Vector2i(460, 600))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var notice := Label.new()
    notice.text = "تدريب محلي آمن: اختر كل هدف مرة واحدة. لا توجد ذخيرة أو إطلاق نار أو مكافأة/ترقية؛ يعتمد التأهيل الرسمي على الاختبار الخادمي."
    notice.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(notice)
    police_range_status_label = Label.new()
    police_range_status_label.text = "الأهداف: 0/10"
    column.add_child(police_range_status_label)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(list)
    for index in range(10):
        var target := Button.new()
        target.text = "تدريب على الهدف %02d" % (index + 1)
        target.custom_minimum_size.y = 48
        var target_button := target
        target.pressed.connect(func():
            if target_button.disabled: return
            target_button.disabled = true
            police_range_hits += 1
            if is_instance_valid(police_range_status_label): police_range_status_label.text = "الأهداف: %d/10" % police_range_hits
            if police_range_hits >= 10:
                _online_feedback("أكملت التدريب المحلي على 10 أهداف. هذا لا يمنح ترخيصاً أو نقاطاً؛ قدّم اختبار التأهيل الخادمي.")
        )
        list.add_child(target)
    window.popup_centered()

func _show_dispatch_calls(payload: Dictionary) -> void:
    var ui := _police_window("بلاغات الشرطة", Vector2i(540, 540))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var calls: Array = payload.get("items", [])
    if calls.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد بلاغات مفتوحة أو مستلمة حالياً."
        column.add_child(empty)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    list.layout_direction = Control.LAYOUT_DIRECTION_RTL
    scroll.add_child(list)
    for call_data in calls:
        if not call_data is Dictionary: continue
        var call_id := int(call_data.get("id", 0))
        var status := str(call_data.get("status", "open"))
        var position: Dictionary = call_data.get("position", {})
        var summary := Label.new()
        summary.text = "بلاغ #%d | %s | المبلّغ #%d | موقع: %.1f، %.1f، %.1f\n%s" % [call_id, "مفتوح" if status == "open" else "مستلم", int(call_data.get("caller_id", 0)), float(position.get("x", 0.0)), float(position.get("y", 0.0)), float(position.get("z", 0.0)), str(call_data.get("description", ""))]
        summary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        summary.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        list.add_child(summary)
        var action_button := Button.new()
        action_button.text = "استلام البلاغ" if status == "open" else "إغلاق البلاغ المكتمل"
        action_button.custom_minimum_size.y = 48
        var captured_call_id := call_id
        var next_status := "accepted" if status == "open" else "resolved"
        action_button.pressed.connect(func():
            window.queue_free()
            var err: Error = ApiClient.update_dispatch_call(captured_call_id, next_status)
            if err != OK: _set_status("تعذر تحديث البلاغ: " + str(err))
        )
        list.add_child(action_button)
        list.add_child(HSeparator.new())
    window.popup_centered()


func _show_task_report_form(task_id: int, faction_name: String = "الفصيل") -> void:
    var ui := _police_window("تقرير إتمام مهمة " + faction_name, Vector2i(500, 380))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var report := TextEdit.new()
    report.placeholder_text = "اكتب وصف ما تم في سياق RP (5 أحرف على الأقل). الخادم يتحقق من الإسناد والدوام ويسجل التقرير."
    report.custom_minimum_size.y = 210
    column.add_child(report)
    var submit := Button.new()
    submit.text = "إرسال التقرير وإتمام المهمة"
    submit.custom_minimum_size.y = 48
    submit.pressed.connect(func():
        var report_text := report.text.strip_edges()
        window.queue_free()
        var err: Error = ApiClient.complete_v27_faction_task(task_id, report_text)
        if err != OK: _set_status("تعذر إرسال تقرير المهمة: " + str(err))
    )
    column.add_child(submit)
    window.popup_centered()


# --- V37 Army Faction -------------------------------------------------------
func _update_army_hq_prompt() -> void:
    nearest_army_point = -1
    var best_distance := 999.0
    for i in range(army_hq_points.size()):
        var point: Dictionary = army_hq_points[i]
        var distance := player.global_position.distance_to(point.position)
        if distance < best_distance:
            best_distance = distance
            nearest_army_point = i
    if best_distance <= 2.8 and nearest_army_point >= 0:
        hint_label.text = str(army_hq_points[nearest_army_point].title) + " — اضغط E أو زر تفاعل"
    else:
        hint_label.text = "القاعدة العسكرية | الطابق %d | اقترب من دائرة ذهبية" % army_hq_floor

func _interact_army_hq() -> void:
    if nearest_army_point < 0 or nearest_army_point >= army_hq_points.size():
        _set_status("اقترب من دائرة ذهبية داخل القاعدة أولاً.")
        return
    var action := str(army_hq_points[nearest_army_point].action)
    match action:
        "exit": _exit_interior()
        "duty": _show_army_duty_window()
        "training": _show_army_training_window()
        "vehicle": _show_army_vehicle_window()
        "missions": _show_army_missions_window()
        "armory": _show_army_armory_window()
        "records": _show_army_records_window()
        "leadership": _show_army_leadership_window()
        "elevator": _show_army_elevator()

func _army_window(title_text: String, size: Vector2i = Vector2i(560, 600)) -> Dictionary:
    var window := Window.new()
    window.title = title_text
    window.size = size
    add_child(window)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    window.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    scroll.add_child(column)
    return {"window": window, "column": column}

func _army_label(column: VBoxContainer, text_value: String) -> void:
    var label := Label.new()
    label.text = text_value
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    column.add_child(label)

func _show_army_command_window() -> void:
    var ui := _army_window("WISE CITY ARMY | نظام القيادة والخدمة")
    var column: VBoxContainer = ui.column
    _army_label(column, ArmyFactionSystem.summary())
    _army_label(column, "الرتب: %d | الوحدات: %d | المهام: %d" % [ArmyFactionSystem.RANKS.size(), ArmyFactionSystem.UNITS.size(), ArmyFactionSystem.MISSIONS.size()])
    for unit_id in ArmyFactionSystem.UNITS:
        var unit: Dictionary = ArmyFactionSystem.UNITS[unit_id]
        _army_label(column, "• %s — %s" % [str(unit.name), str(unit.description)])
    var apply := Button.new()
    apply.text = "إرسال طلب انضمام للجيش"
    apply.pressed.connect(func(): _set_status("تم إرسال طلب الجيش محلياً" if ArmyFactionSystem.apply("طلب من لوحة الهاتف") else "لديك طلب سابق أو عضوية قائمة"))
    column.add_child(apply)
    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): ui.window.queue_free())
    column.add_child(close)
    ui.window.popup_centered()

func _show_army_duty_window() -> void:
    var ui := _army_window("الدوام والإجازة العسكرية", Vector2i(500, 360))
    var column: VBoxContainer = ui.column
    _army_label(column, ArmyFactionSystem.summary())
    var start := Button.new()
    start.text = "بدء الدوام"
    start.disabled = bool(ArmyFactionSystem.state.on_duty)
    start.pressed.connect(func(): _set_status("بدأ دوام الجيش" if ArmyFactionSystem.start_duty() else "تعذر بدء الدوام: تحقق من العضوية أو الإجازة"))
    column.add_child(start)
    var end := Button.new()
    end.text = "إنهاء الدوام وإرجاع العهدة"
    end.pressed.connect(func(): _set_status("تم إنهاء الدوام" if ArmyFactionSystem.end_duty() else "لا يوجد دوام فعال"))
    column.add_child(end)
    var leave := Button.new()
    leave.text = "طلب إجازة V36 لمدة 10 دقائق"
    leave.pressed.connect(func(): _set_status("تم تفعيل الإجازة" if ArmyFactionSystem.request_leave(600, "إجازة شخصية موثقة") else "الإجازة تتطلب رتبة قيادة وخروجاً من الدوام"))
    column.add_child(leave)
    ui.window.popup_centered()

func _show_army_training_window() -> void:
    var ui := _army_window("التدريب والاختبارات العسكرية", Vector2i(520, 420))
    var column: VBoxContainer = ui.column
    _army_label(column, "اختر التأهيل المطلوب. الأسئلة والتصحيح وحفظ النتيجة تتم على الخادم؛ لا تُمنح شهادة بنتيجة محلية ثابتة.")
    var courses := [
        {"id":"army_basic","name":"التأهيل العسكري الأساسي"},
        {"id":"army_logistics","name":"تأهيل الإمداد والتموين"}
    ]
    for course in courses:
        var course_id := str(course.id)
        var button := Button.new()
        button.text = "بدء الاختبار: " + str(course.name)
        var captured_course := course_id
        button.pressed.connect(func():
            if ApiClient.access_token.is_empty():
                _set_status("سجّل الدخول أولاً لبدء اختبار عسكري محفوظ على الخادم.")
                return
            var err: Error = ApiClient.fetch_v23_training_exam(captured_course)
            if err != OK: _set_status("تعذر فتح الاختبار: " + str(err))
        )
        column.add_child(button)
    ui.window.popup_centered()

func _show_army_vehicle_window() -> void:
    var ui := _army_window("مرآب الآليات العسكرية", Vector2i(520, 420))
    var column: VBoxContainer = ui.column
    for vehicle_id in ArmyFactionSystem.VEHICLES:
        var item: Dictionary = ArmyFactionSystem.VEHICLES[vehicle_id]
        var button := Button.new()
        button.text = "%s | تصريح رتبة %d" % [str(item.name), int(item.min_rank)]
        button.pressed.connect(func(): _set_status("تم إصدار تصريح " + vehicle_id if ArmyFactionSystem.request_vehicle(vehicle_id) else "لا تملك صلاحية هذه الآلية"))
        column.add_child(button)
    ui.window.popup_centered()

func _show_army_missions_window() -> void:
    var ui := _army_window("مركز العمليات والمهام", Vector2i(560, 520))
    var column: VBoxContainer = ui.column
    for mission_id in ArmyFactionSystem.MISSIONS:
        var item: Dictionary = ArmyFactionSystem.MISSIONS[mission_id]
        var button := Button.new()
        button.text = "%s | مكافأة %d" % [str(item.title), int(item.reward)]
        button.pressed.connect(func(): _set_status("تم استلام المهمة" if ArmyFactionSystem.claim_mission(mission_id) else "لا تملك رتبة/وحدة أو لديك مهمة نشطة"))
        column.add_child(button)
    var complete := Button.new()
    complete.text = "إكمال المهمة الحالية بتقرير RP"
    complete.pressed.connect(func():
        var reward := ArmyFactionSystem.complete_mission("تم تنفيذ المهمة ميدانياً وتوثيق النتيجة")
        _set_status("اكتملت المهمة ومكافأتها " + str(reward))
    )
    column.add_child(complete)
    ui.window.popup_centered()

func _show_army_armory_window() -> void:
    var ui := _army_window("مستودع المعدات حسب الصلاحية", Vector2i(520, 460))
    var column: VBoxContainer = ui.column
    for item_id in ArmyFactionSystem.EQUIPMENT:
        var item: Dictionary = ArmyFactionSystem.EQUIPMENT[item_id]
        var button := Button.new()
        button.text = "%s | رتبة %d" % [str(item.name), int(item.min_rank)]
        button.pressed.connect(func(): _set_status("تم استلام " + item_id if ArmyFactionSystem.claim_equipment(item_id) else "مرفوض: الدوام أو الرتبة أو الوحدة لا تسمح"))
        column.add_child(button)
    ui.window.popup_centered()

func _show_army_records_window() -> void:
    var ui := _army_window("سجل الخدمة والمخالفات والعقوبات", Vector2i(650, 620))
    var column: VBoxContainer = ui.column
    _army_label(column, "سجل الخدمة:")
    for record in ArmyFactionSystem.state.service_log:
        _army_label(column, "%s — %s — %s" % [str(record.at), str(record.action), str(record.details)])
    _army_label(column, "المخالفات: " + str(ArmyFactionSystem.state.violations.size()))
    ui.window.popup_centered()

func _show_army_leadership_window() -> void:
    var ui := _army_window("قيادة الجيش والتعيينات", Vector2i(560, 520))
    var column: VBoxContainer = ui.column
    _army_label(column, "الصلاحيات: " + ("قيادة كاملة" if ArmyFactionSystem.has_permission("leadership") else "قراءة محدودة"))
    for unit_id in ArmyFactionSystem.UNITS:
        var button := Button.new()
        button.text = "تعيين: " + str(ArmyFactionSystem.UNITS[unit_id].name)
        button.pressed.connect(func(): _set_status("تم تعيينك في " + str(ArmyFactionSystem.UNITS[unit_id].name) if ArmyFactionSystem.assign_unit(unit_id) else "لا تملك صلاحية التعيين"))
        column.add_child(button)
    ui.window.popup_centered()

func _show_army_elevator() -> void:
    var ui := _army_window("مصعد القاعدة العسكرية", Vector2i(420, 300))
    var column: VBoxContainer = ui.column
    for floor in range(3):
        var button := Button.new()
        button.text = "الطابق " + str(floor)
        button.pressed.connect(func():
            army_hq_floor = floor
            player.global_position = army_hq_offset + Vector3(15, float(floor) * 4.0 + 0.3, 0)
            ui.window.queue_free()
        )
        column.add_child(button)
    ui.window.popup_centered()

# --- Republican Guard V37 ---------------------------------------------------
func _update_guard_prompt() -> void:
    nearest_guard_point = -1
    var best_distance := 999.0
    for i in range(guard_points.size()):
        var point: Dictionary = guard_points[i]
        var distance := player.global_position.distance_to(point.position)
        if distance < best_distance:
            best_distance = distance
            nearest_guard_point = i
    if best_distance <= 2.8 and nearest_guard_point >= 0:
        hint_label.text = str(guard_points[nearest_guard_point].title) + " — اضغط E أو زر تفاعل"
    else:
        hint_label.text = active_interior_name + " | اقترب من دائرة ذهبية"

func _interact_guard_site() -> void:
    if nearest_guard_point < 0 or nearest_guard_point >= guard_points.size():
        _set_status("اقترب من دائرة ذهبية داخل مرفق الحرس أولاً.")
        return
    var action := str(guard_points[nearest_guard_point].action)
    match action:
        "exit": _exit_interior()
        "access": _show_guard_access_window()
        "duty_training": _show_guard_duty_training_window()
        "vehicles": _show_guard_vehicle_window()
        "missions": _show_guard_missions_window()
        "permits": _show_guard_permits_window()
        "records": _show_guard_records_window()
        "command": _show_guard_command_window()
        "palace_permit": _show_guard_palace_permit_window()
        "ceremony": _show_guard_ceremony_window()
        "protect_person": _show_guard_protection_window()
        "elevator": _show_guard_elevator()

func _guard_window(title_text: String, size: Vector2i = Vector2i(620, 560)) -> Dictionary:
    var window := Window.new()
    window.title = title_text
    window.size = size
    add_child(window)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    window.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    scroll.add_child(column)
    return {"window":window, "column":column}

func _guard_label(column: VBoxContainer, text_value: String) -> void:
    var label := Label.new()
    label.text = text_value
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    column.add_child(label)

func _guard_request_status(operation: String, error: Error) -> void:
    if error != OK:
        _set_status("تعذر إرسال طلب الحرس (%s): %s" % [operation, str(error)])
    else:
        _set_status("تم إرسال طلب الحرس إلى الخادم: " + operation)

func _show_guard_command_window() -> void:
    var ui := _guard_window("الحرس الجمهوري | القيادة والصلاحيات")
    var column: VBoxContainer = ui.column
    _guard_label(column, "كل البيانات والصلاحيات والتعيينات والتحققات مصدرها الخادم authoritative server.")
    for operation in ["fetch_faction_capabilities", "fetch_v23_guard_headquarters", "fetch_v27_faction_roster", "fetch_faction_action_log"]:
        var button := Button.new()
        button.text = {"fetch_faction_capabilities":"عرض الصلاحيات والرتب", "fetch_v23_guard_headquarters":"عرض مرافق الحرس والغرف", "fetch_v27_faction_roster":"عرض سجل الأعضاء والتعيينات", "fetch_faction_action_log":"عرض سجل إجراءات الفصيل"}[operation]
        button.pressed.connect(func(): _guard_request_status(operation, Callable(ApiClient, operation).call()))
        column.add_child(button)
    var leave := Button.new()
    leave.text = "طلب إجازة V36 لمدة 24 ساعة"
    leave.pressed.connect(func(): _guard_request_status("طلب الإجازة", ApiClient.request_faction_leave("إجازة حرس موثقة", 24)))
    column.add_child(leave)
    ui.window.popup_centered()

func _show_guard_access_window() -> void:
    var ui := _guard_window("بوابة الحرس | التحقق من دخول المقر", Vector2i(560, 380))
    var column: VBoxContainer = ui.column
    _guard_label(column, "سيطلب الخادم العضوية والرتبة والتعيين والتصريح قبل السماح بالغرف الحساسة.")
    var access := Button.new()
    access.text = "فحص صلاحية الدخول من الخادم"
    access.pressed.connect(func(): _guard_request_status("فحص دخول المقر", ApiClient.fetch_guard_headquarters_access()))
    column.add_child(access)
    var capabilities := Button.new()
    capabilities.text = "تحديث الصلاحيات والقدرات"
    capabilities.pressed.connect(func(): _guard_request_status("القدرات", ApiClient.fetch_faction_capabilities()))
    column.add_child(capabilities)
    ui.window.popup_centered()

func _show_guard_duty_training_window() -> void:
    var ui := _guard_window("الدوام والتدريب والاختبارات", Vector2i(580, 520))
    var column: VBoxContainer = ui.column
    _guard_label(column, "بدء الدوام والاختبار والترقية لا تُمنح محلياً؛ الخادم يتحقق من العضوية والإجازة والنتيجة.")
    var start := Button.new(); start.text = "بدء دوام الحرس"
    start.pressed.connect(func(): _guard_request_status("بدء الدوام", ApiClient.start_v27_faction_duty())); column.add_child(start)
    var end := Button.new(); end.text = "إنهاء الدوام"
    end.pressed.connect(func(): _guard_request_status("إنهاء الدوام", ApiClient.end_v27_faction_duty())); column.add_child(end)
    var status := Button.new(); status.text = "فحص حالة الدوام"
    status.pressed.connect(func(): _guard_request_status("حالة الدوام", ApiClient.fetch_v27_faction_duty_status())); column.add_child(status)
    var courses := [
        {"id":"guard_security","name":"تأهيل حراسة المنشآت"},
        {"id":"guard_convoy","name":"تأهيل المرافقة والمواكب"}
    ]
    for course in courses:
        var captured_course := str(course.id)
        var exam := Button.new()
        exam.text = "بدء الاختبار: " + str(course.name)
        exam.pressed.connect(func():
            if ApiClient.access_token.is_empty():
                _set_status("سجّل الدخول أولاً لبدء اختبار الحرس المحفوظ على الخادم.")
                return
            var err: Error = ApiClient.fetch_v23_training_exam(captured_course)
            if err != OK: _set_status("تعذر فتح الاختبار: " + str(err))
        )
        column.add_child(exam)
    ui.window.popup_centered()

func _show_guard_vehicle_window() -> void:
    var ui := _guard_window("مرآب مركبات الحرس الجمهوري", Vector2i(600, 500))
    var column: VBoxContainer = ui.column
    _guard_label(column, "إصدار المركبة والتصريح يتمان من الخادم وفق الرتبة والوحدة وحالة الدوام.")
    var fleet := Button.new(); fleet.text = "عرض الأسطول المتاح"
    fleet.pressed.connect(func(): _guard_request_status("الأسطول", ApiClient.fetch_v27_faction_fleet())); column.add_child(fleet)
    for model_id in ["guard_suv", "guard_armored"]:
        var checkout := Button.new(); checkout.text = "طلب إخراج " + model_id
        var captured_model: String = str(model_id)
        checkout.pressed.connect(func(): _guard_request_status("إخراج " + captured_model, ApiClient.checkout_v27_faction_vehicle(captured_model))); column.add_child(checkout)
    var return_button := Button.new(); return_button.text = "إرجاع المركبة الحالية"
    return_button.pressed.connect(func(): _guard_request_status("إرجاع المركبة", ApiClient.return_v27_faction_vehicle())); column.add_child(return_button)
    ui.window.popup_centered()

func _show_guard_missions_window() -> void:
    var ui := _guard_window("عمليات الحماية والمواكب ونقاط التفتيش", Vector2i(620, 500))
    var column: VBoxContainer = ui.column
    for mission in [{"key":"palace_security","title":"حماية القصر"},{"key":"official_protection","title":"حراسة شخصية رسمية"},{"key":"convoy_security","title":"تأمين موكب رسمي"},{"key":"checkpoint","title":"تشغيل نقطة تفتيش"},{"key":"gate_guard","title":"حراسة بوابة"}]:
        var button := Button.new(); button.text = "بدء مهمة: " + str(mission.title)
        var captured_key := str(mission.key)
        button.pressed.connect(func(): _guard_request_status("مهمة " + captured_key, ApiClient.create_v23_guard_mission(captured_key, 0, "تم الطلب من مقر الحرس"))); column.add_child(button)
    ui.window.popup_centered()

func _show_guard_permits_window() -> void:
    var ui := _guard_window("تصاريح المناطق الحساسة", Vector2i(600, 520))
    var column: VBoxContainer = ui.column
    _guard_label(column, "طلب التصريح لا يفتح الباب محلياً؛ القرار النهائي للخادم حسب الرتبة والغرفة وسبب الزيارة.")
    for room in [{"floor":0,"id":"gate"},{"floor":1,"id":"operations"},{"floor":1,"id":"vehicle_bay"},{"floor":2,"id":"command"},{"floor":2,"id":"ceremonial_hall"}]:
        var button := Button.new(); button.text = "طلب تصريح غرفة %s | طابق %d" % [str(room.id), int(room.floor)]
        var captured_floor := int(room.floor); var captured_room := str(room.id)
        button.pressed.connect(func(): _guard_request_status("تصريح " + captured_room, ApiClient.create_v23_guard_permit(captured_floor, captured_room, 0, "مهمة حرس موثقة"))); column.add_child(button)
    ui.window.popup_centered()

func _show_guard_palace_permit_window() -> void:
    var ui := _guard_window("تصريح دخول القصر السيادي", Vector2i(560, 360))
    var column: VBoxContainer = ui.column
    _guard_label(column, "الممر حساس: التحقق من ceremonial_hall يتم خادمياً قبل السماح بالدخول.")
    var verify := Button.new(); verify.text = "طلب تحقق قاعة المراسم"
    verify.pressed.connect(func(): _guard_request_status("تصريح القصر", ApiClient.create_v23_guard_permit(2, "ceremonial_hall", 0, "مهمة مراسم رسمية"))); column.add_child(verify)
    ui.window.popup_centered()

func _show_guard_ceremony_window() -> void:
    var ui := _guard_window("قاعة المراسم الرسمية", Vector2i(560, 360))
    var column: VBoxContainer = ui.column
    _guard_label(column, "المراسم محمية خادمياً، ويمكن تسجيل مهمة حماية القصر أو موكب رسمي.")
    var mission := Button.new(); mission.text = "تسجيل مهمة حماية مراسم"
    mission.pressed.connect(func(): _guard_request_status("مهمة مراسم", ApiClient.create_v23_guard_mission("ceremony_security", 0, "تأمين قاعة المراسم"))); column.add_child(mission)
    ui.window.popup_centered()

func _show_guard_protection_window() -> void:
    var ui := _guard_window("حراسة الشخصيات الرسمية", Vector2i(560, 360))
    var column: VBoxContainer = ui.column
    var target := LineEdit.new(); target.placeholder_text = "رقم حساب الشخصية الرسمية"; column.add_child(target)
    var submit := Button.new(); submit.text = "بدء مهمة الحماية"
    submit.pressed.connect(func():
        var target_id := int(target.text)
        _guard_request_status("حماية شخصية", ApiClient.create_v23_guard_mission("official_protection", target_id, "حراسة شخصية رسمية")))
    column.add_child(submit)
    ui.window.popup_centered()

func _show_guard_records_window() -> void:
    var ui := _guard_window("سجلات الحراسة والمهام والمخالفات", Vector2i(680, 560))
    var column: VBoxContainer = ui.column
    var log := Button.new(); log.text = "تحديث سجل إجراءات الفصيل من الخادم"
    log.pressed.connect(func(): _guard_request_status("السجل", ApiClient.fetch_faction_action_log(100))); column.add_child(log)
    var roster := Button.new(); roster.text = "تحديث سجل الأعضاء والتعيينات"
    roster.pressed.connect(func(): _guard_request_status("التعيينات", ApiClient.fetch_v27_faction_roster())); column.add_child(roster)
    var leave := Button.new(); leave.text = "عرض حالة الإجازة"
    leave.pressed.connect(func(): _guard_request_status("حالة الإجازة", ApiClient.fetch_faction_leave_status())); column.add_child(leave)
    ui.window.popup_centered()

func _show_guard_elevator() -> void:
    var ui := _guard_window("مصعد مرافق الحرس", Vector2i(420, 300))
    var column: VBoxContainer = ui.column
    for floor in range(3):
        var button := Button.new(); button.text = "الطابق " + str(floor)
        var captured_floor := floor
        button.pressed.connect(func():
            guard_floor = captured_floor
            player.global_position = guard_offset + Vector3(15, float(captured_floor) * 4.2 + 0.3, 0)
            ui.window.queue_free())
        column.add_child(button)
    ui.window.popup_centered()
