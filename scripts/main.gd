extends Node3D
## V20 compatibility: preserve the account, appearance and touch-control journey.

const WALKER_SCRIPT = preload("res://scripts/player.gd")
const VEHICLE_SCRIPT = preload("res://scripts/vehicle.gd")
const VEHICLE_VISUAL_FACTORY = preload("res://scripts/vehicle_visual_factory.gd")
const CHARACTER_VISUAL_SCRIPT = preload("res://scripts/character_visual.gd")
const PLAYER_EXPERIENCE_UI = preload("res://scripts/systems/player_experience_ui.gd")
const ADMIN_DASHBOARD = preload("res://scripts/systems/admin_dashboard.gd")
const V26_SOCIAL_DASHBOARD = preload("res://scripts/systems/v26_social_dashboard.gd")
const BUSINESS_DASHBOARD = preload("res://scripts/systems/business_dashboard.gd")
const DISTRICT_BUILDER = preload("res://scripts/district_builder.gd")
const WORLD_EXPANSION = preload("res://scripts/world_expansion.gd")
const WORLD_MAP_OVERLAY = preload("res://scripts/systems/world_map_overlay.gd")
const WEATHER_VISUALS = preload("res://scripts/systems/weather_visuals.gd")
const MATERIAL_QUALITY = preload("res://scripts/material_quality.gd")
const PBR_TEXTURE_ROOT := "res://assets/textures/pbr/"
const DIAMOND_FACILITY_CENTER := Vector3(3000.0, 0.0, -1640.0)
const POLICE_HEADQUARTERS = preload("res://scripts/police_headquarters.gd")
const ARMY_HEADQUARTERS = preload("res://scripts/army_headquarters.gd")
const GUARD_FACILITIES = preload("res://scripts/republican_guard_facilities.gd")
const EMS_HOSPITAL = preload("res://scripts/systems/ems_hospital.gd")
const USER_MATERIAL_FITTER = preload("res://scripts/user_material_fitter.gd")
const MECHANIC_TAXI_SERVICES = preload("res://scripts/systems/mechanic_taxi.gd")
const WORLD_AUDIO_SCRIPT = preload("res://scripts/systems/world_audio.gd")
const JOBS_SYSTEM = preload("res://scripts/systems/jobs_system.gd")
const CHALLENGE_COURSE_SCRIPT = preload("res://scripts/systems/challenge_course_manager.gd")
const RACING_DASHBOARD = preload("res://scripts/systems/racing_dashboard.gd")
const VEHICLE_DEALERSHIP_DASHBOARD = preload("res://scripts/systems/vehicle_dealership_dashboard.gd")
const PERSONAL_GARAGE_DASHBOARD = preload("res://scripts/systems/personal_garage_dashboard.gd")
const LAW_ENFORCEMENT_DASHBOARD = preload("res://scripts/systems/law_enforcement_dashboard.gd")
const INTERACTION_ZONE_SCENE = preload("res://scenes/zones/InteractionZone.tscn")
const INTERACTION_ZONE_CATALOG = preload("res://scripts/systems/interaction_zone_catalog.gd")
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")
const FACTION_TEST_PANEL = preload("res://scripts/ui/faction_test_panel.gd")
const GAMEPLAY_SYSTEMS_PANEL = preload("res://scripts/ui/gameplay_systems_panel.gd")
const LUXURY_REAL_ESTATE_DASHBOARD = preload("res://scripts/ui/luxury_real_estate_dashboard.gd")
const DOCUMENT_WALLET_DASHBOARD = preload("res://scripts/ui/document_wallet_dashboard.gd")
const PROPERTY_FURNITURE_TOUCH_STUDIO = preload("res://scripts/ui/property_furniture_touch_studio.gd")
const FACTION_RECRUITMENT_PANEL = preload("res://scripts/ui/faction_recruitment_panel.gd")
const FACTION_ARMORY_PANEL = preload("res://scripts/ui/faction_armory_panel.gd")
const MEDICAL_STOCKROOM_PANEL = preload("res://scripts/ui/medical_stockroom_panel.gd")
const FACTION_ROSTER_PANEL = preload("res://scripts/ui/faction_roster_panel.gd")
const RADIO_DASHBOARD_V67 = preload("res://scripts/systems/radio_dashboard_v67.gd")
const SURVIVAL_NEEDS_HUD = preload("res://scripts/systems/survival_needs_hud.gd")
const INVENTORY_DASHBOARD = preload("res://scripts/systems/inventory_dashboard.gd")
const QUICK_ACTION_MENU = preload("res://scripts/systems/quick_action_menu.gd")
const LUXURY_CHAT_DASHBOARD = preload("res://scripts/systems/luxury_chat_dashboard.gd")
const GANG_HQ_DASHBOARD = preload("res://scripts/systems/gang_hq_dashboard.gd")
const GANG_INVITE_INBOX_SCRIPT = preload("res://scripts/systems/gang_invite_inbox.gd")

var player: CharacterBody3D
var vehicle: CharacterBody3D
var _vehicle_collision_layer_before_storage := 1
var _vehicle_collision_mask_before_storage := 1
var camera_pivot: Node3D
var camera_spring_arm: SpringArm3D
var camera: Camera3D
const CAMERA_DRIVE_FOV_BASE := 72.0
const CAMERA_DRIVE_FOV_BONUS := 5.0
const CAMERA_DRIVE_FOV_SPEED_KMH := 180.0
const CAMERA_FOV_RESPONSE := 5.0
var status_label: Label
var game_clock_label: Label
var _game_clock_refresh_elapsed := 0.0
var mode_label: Label
var hint_label: Label
var move_input := Vector2.ZERO
var held_forward := false
var held_back := false
var held_left := false
var held_right := false
var run_held := false
var in_vehicle := false
var _player_collision_layer_before_vehicle := 1
var _player_collision_mask_before_vehicle := 1
var vehicle_input := Vector2.ZERO
var touch_look_index := -1
var touch_look_delta := Vector2.ZERO
var _touch_points: Dictionary = {}
var _pinch_last_distance := 0.0
var interact_cooldown := 0.0
var buildings: Array[Node3D] = []
var district: Node3D
var world_expansion: Node3D
var world_map_overlay: Control
var world_map_layer: CanvasLayer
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
var active_interior_id := ""
var active_interior_floor := -1
var active_business_id := 0
var active_business_key := ""
var active_business_base_y := -900.0
var pending_authoritative_interior_entry := false
var pending_authoritative_interior_exit := false
var pending_authoritative_floor_move: Dictionary = {}
var pending_hq_room_id := ""
## Online building entry waits for the authoritative room-access response.
var pending_landmark: Dictionary = {}
var pending_landmark_access := false
var delivery_active := false
var delivery_target := Vector3(62, 0, -28)
var delivery_started_at := 0.0
var active_local_job_id := ""
var active_local_job_target := Vector3.ZERO
var active_local_job_started_at := 0.0
var contract_waypoint: Node3D
var live_event_waypoint: Node3D
var diamond_state_poll_timer: Timer
var diamond_state_request_pending := false
var rp_panel: Control
var player_name_label: Label
var online_panel: PanelContainer
var online_status_label: Label
var online_jobs_container: VBoxContainer
var online_job_status_label: Label
var job_waypoint_label: Label
var gps_waypoint_label: Label
var gps_waypoint_active := false
var gps_waypoint_reachable := false
var gps_waypoint_next_position := Vector3.ZERO
var gps_waypoint_destination := Vector3.ZERO
var gps_waypoint_route_distance := 0.0
var online_url_input: LineEdit
var online_email_input: LineEdit
var online_password_input: LineEdit
var online_name_input: LineEdit
var admin_target_input: LineEdit
var admin_reason_input: LineEdit
var admin_action_select: OptionButton
var remote_players: Dictionary = {}
var combat_selected_weapon_id := "sidearm"
var pending_combat_weapon_id := ""
var combat_weapon_menu: PopupMenu
var combat_fire_cooldown := 0.0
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
var active_v100_faction_lease := false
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
var business_dashboard
var activity_board_panel: PanelContainer
var activity_board_status_label: Label
var activity_board_list: VBoxContainer
var touch_buttons: Dictionary = {}
var social_action_menu: PopupMenu
var touch_settings: Dictionary = {"scale":1.0,"alpha":0.82,"positions":{},"shadows":true,"weather_effects":true,"low_end_mode":false,"graphics_profile":"balanced","camera_speed_effect":true}
var _pbr_texture_cache: Dictionary = {}
var police_hq_points: Array[Dictionary] = []
var police_hq_offset := Vector3.ZERO
var police_hq_floor := 0
var nearest_hq_point := -1
var pending_hq_action := ""
var pending_hq_faction_id := ""
var pending_hq_floor := -1
var pending_faction_command_panel := false
var police_equipment_view := "armory"
var police_custody_roster_view := false
var police_range_hits := 0
var police_range_status_label: Label
var army_hq_points: Array[Dictionary] = []
var army_current_operation_id := 0
var army_current_operation_next_stage := ""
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
var racing_dashboard: CanvasLayer
var vehicle_dealership_dashboard: CanvasLayer
var personal_garage_dashboard: CanvasLayer
var law_enforcement_dashboard: CanvasLayer
var active_emote_state := ""
var active_emote_remaining := 0.0
var is_handcuffed := false
var hospital_points: Array[Dictionary] = []
var nearest_hospital_point := -1
var hospital_floor := 0
var hospital_interior_offset := Vector3(0, -600, 0)
var auction_list_container: VBoxContainer
var vehicle_sale_offer_container: VBoxContainer
var _showroom_price_cache: Dictionary = {}
var challenge_course: Node3D
var challenge_panel: PanelContainer
var challenge_event_select: OptionButton
var challenge_status_label: Label
var active_challenge_event_id := ""
var pending_challenge_checkpoint := 0
var pending_quick_action := ""
var pending_document_type := "identity"
var active_dispatch_service := "police"
var gang_threat_overlay: CanvasLayer
var personal_parking_zone: Area3D
var active_parking_spawn_position := Vector3.ZERO
var faction_test_panel: CanvasLayer
var faction_recruitment_panel: CanvasLayer
var faction_armory_panel: CanvasLayer
var medical_stockroom_panel: CanvasLayer
var faction_roster_panel: CanvasLayer
var radio_dashboard_v67: CanvasLayer
var survival_needs_hud: CanvasLayer
var inventory_dashboard: CanvasLayer
var luxury_chat_dashboard: CanvasLayer
var gang_hq_dashboard: CanvasLayer
var gang_invite_inbox: CanvasLayer
var luxury_real_estate_dashboard: CanvasLayer
var document_wallet_dashboard: CanvasLayer
var property_furniture_touch_studio: CanvasLayer
var active_property_id := ""

func _ready() -> void:
    if not get_tree().node_added.is_connected(_on_wise_city_ui_node_added):
        get_tree().node_added.connect(_on_wise_city_ui_node_added)
    world_audio = WORLD_AUDIO_SCRIPT.new()
    world_audio.name = "WorldAudio"
    add_child(world_audio)
    for arg in OS.get_cmdline_user_args():
        if arg == "--capture":
            capture_mode = true
    _build_environment()
    _build_city()
    _build_player()
    player.add_to_group("local_player")
    _setup_interaction_zones()
    weather_visuals = WEATHER_VISUALS.new()
    weather_visuals.name = "WorldWeatherVisuals"
    add_child(weather_visuals)
    weather_visuals.configure(player, world_environment)
    _load_touch_settings()
    _apply_graphics_runtime()
    if not VoiceInterviewSystem.world_voice_state_changed.is_connected(_on_world_voice_state_changed):
        VoiceInterviewSystem.world_voice_state_changed.connect(_on_world_voice_state_changed)
    if not VoiceInterviewSystem.speaking_changed.is_connected(_on_remote_voice_speaking_changed):
        VoiceInterviewSystem.speaking_changed.connect(_on_remote_voice_speaking_changed)
    _build_vehicle()
    vehicle.collision_damage.connect(_on_vehicle_collision_damage)
    challenge_course = CHALLENGE_COURSE_SCRIPT.new()
    challenge_course.name = "CarChallengeCourse"
    add_child(challenge_course)
    challenge_course.configure(player, vehicle)
    challenge_course.checkpoint_reached.connect(_on_car_challenge_checkpoint_reached)
    _build_hud()
    world_map_layer = CanvasLayer.new()
    world_map_layer.name = "WorldMapLayer"
    world_map_layer.layer = 10
    add_child(world_map_layer)
    world_map_overlay = WORLD_MAP_OVERLAY.new()
    world_map_overlay.name = "WorldMapOverlay"
    world_map_layer.add_child(world_map_overlay)
    world_map_overlay.connect("gps_guidance_changed", _on_gps_guidance_changed)
    if is_instance_valid(world_expansion):
        var world_summary: Dictionary = world_expansion.call("get_world_summary")
        world_map_overlay.call("set_world_roads", world_summary.get("roads", []))
        world_map_overlay.call("set_world_regions", world_summary.get("regions", []))
    radio_dashboard_v67 = RADIO_DASHBOARD_V67.new()
    radio_dashboard_v67.name = "FactionGangRadioV67"
    add_child(radio_dashboard_v67)
    survival_needs_hud = SURVIVAL_NEEDS_HUD.new()
    survival_needs_hud.name = "SurvivalNeedsHUD"
    add_child(survival_needs_hud)
    survival_needs_hud.configure(self)
    inventory_dashboard = INVENTORY_DASHBOARD.new()
    inventory_dashboard.name = "InventoryDashboard"
    add_child(inventory_dashboard)
    inventory_dashboard.configure(self)
    _setup_city_weapon_shop_zones()
    luxury_chat_dashboard = LUXURY_CHAT_DASHBOARD.new()
    luxury_chat_dashboard.name = "LuxuryChatDashboard"
    add_child(luxury_chat_dashboard)
    faction_recruitment_panel = FACTION_RECRUITMENT_PANEL.new()
    faction_recruitment_panel.name = "FactionRecruitmentPanel"
    add_child(faction_recruitment_panel)
    faction_recruitment_panel.call("configure", self)
    faction_armory_panel = FACTION_ARMORY_PANEL.new()
    faction_armory_panel.name = "FactionArmoryPanel"
    add_child(faction_armory_panel)
    medical_stockroom_panel = MEDICAL_STOCKROOM_PANEL.new()
    medical_stockroom_panel.name = "MedicalStockroomPanel"
    add_child(medical_stockroom_panel)
    faction_roster_panel = FACTION_ROSTER_PANEL.new()
    faction_roster_panel.name = "FactionRosterPanel"
    add_child(faction_roster_panel)
    faction_roster_panel.call("configure", self)
    ems_hospital = EMS_HOSPITAL.new()
    ems_hospital.name = "EmsHospital"
    add_child(ems_hospital)
    ems_hospital.configure(self)
    mechanic_taxi_services = MECHANIC_TAXI_SERVICES.new()
    mechanic_taxi_services.name = "MechanicTaxiServices"
    add_child(mechanic_taxi_services)
    mechanic_taxi_services.configure(self)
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
    gang_hq_dashboard = GANG_HQ_DASHBOARD.new()
    gang_hq_dashboard.name = "GangHQDashboard"
    add_child(gang_hq_dashboard)
    gang_hq_dashboard.add_to_group("gang_hq_dashboard")
    gang_hq_dashboard.exit_requested.connect(_on_gang_hq_exit_requested)
    gang_invite_inbox = GANG_INVITE_INBOX_SCRIPT.new()
    gang_invite_inbox.name = "GangInviteInbox"
    add_child(gang_invite_inbox)
    ApiClient.request_finished.connect(_on_api_request_finished)
    if not FactionRecruitmentSystem.outfit_changed.is_connected(_on_recruitment_outfit_changed):
        FactionRecruitmentSystem.outfit_changed.connect(_on_recruitment_outfit_changed)
    if not ContractSystem.contract_accepted.is_connected(_on_contract_accepted):
        ContractSystem.contract_accepted.connect(_on_contract_accepted)
    if not ContractSystem.contract_completed.is_connected(_on_contract_completed):
        ContractSystem.contract_completed.connect(_on_contract_completed)
    if not ContractSystem.contract_failed.is_connected(_on_contract_failed):
        ContractSystem.contract_failed.connect(_on_contract_failed)
    if not VitalsVehicleSystem.vehicle_action_requested.is_connected(_on_vitals_vehicle_action_requested):
        VitalsVehicleSystem.vehicle_action_requested.connect(_on_vitals_vehicle_action_requested)
    if not RPChatService.rp_action_accepted.is_connected(_on_rp_chat_action_accepted):
        RPChatService.rp_action_accepted.connect(_on_rp_chat_action_accepted)
    if not RPChatService.chat_request_rejected.is_connected(_on_rp_chat_request_rejected):
        RPChatService.chat_request_rejected.connect(_on_rp_chat_request_rejected)
    ApiClient.live_player_update.connect(_on_live_player_update)
    ApiClient.live_player_interior_changed.connect(_on_live_player_interior_changed)
    ApiClient.live_player_avatar.connect(_on_live_player_avatar)
    ApiClient.world_player_left.connect(_on_world_player_left)
    ApiClient.world_connection_changed.connect(_on_world_connection_changed)
    ApiClient.world_protocol_notice.connect(_on_world_protocol_notice)
    if not ApiClient.world_chat_received.is_connected(_on_world_chat_bubble_received):
        ApiClient.world_chat_received.connect(_on_world_chat_bubble_received)
    ApiClient.admin_notification.connect(_on_admin_notification)
    if not ApiClient.faction_payroll_received.is_connected(_on_faction_payroll_received):
        ApiClient.faction_payroll_received.connect(_on_faction_payroll_received)
    if not ApiClient.custody_notice.is_connected(_on_custody_notice):
        ApiClient.custody_notice.connect(_on_custody_notice)
    player_experience_ui = PLAYER_EXPERIENCE_UI.new()
    add_child(player_experience_ui)
    player_experience_ui.entered_world.connect(_on_player_entered_world)
    player_experience_ui.control_settings_requested.connect(_show_touch_settings)
    player_experience_ui.map_requested.connect(_show_map_from_phone)
    player_experience_ui.appearance_ready.connect(_apply_saved_appearance)
    admin_dashboard = ADMIN_DASHBOARD.new()
    add_child(admin_dashboard)
    v26_social_dashboard = V26_SOCIAL_DASHBOARD.new()
    add_child(v26_social_dashboard)
    v26_social_dashboard.connect("event_waypoint_requested", _on_live_event_waypoint_requested)
    business_dashboard = BUSINESS_DASHBOARD.new()
    business_dashboard.name = "BusinessDashboard"
    add_child(business_dashboard)
    business_dashboard.configure(player)
    if not business_dashboard.interior_transition_requested.is_connected(_on_business_interior_transition):
        business_dashboard.interior_transition_requested.connect(_on_business_interior_transition)
    luxury_real_estate_dashboard = LUXURY_REAL_ESTATE_DASHBOARD.new()
    luxury_real_estate_dashboard.name = "LuxuryRealEstateDashboard"
    add_child(luxury_real_estate_dashboard)
    luxury_real_estate_dashboard.configure(self)
    document_wallet_dashboard = DOCUMENT_WALLET_DASHBOARD.new()
    document_wallet_dashboard.name = "LuxuryDocumentWallet"
    add_child(document_wallet_dashboard)
    law_enforcement_dashboard = LAW_ENFORCEMENT_DASHBOARD.new()
    law_enforcement_dashboard.name = "LawEnforcementDashboard"
    add_child(law_enforcement_dashboard)
    faction_test_panel = FACTION_TEST_PANEL.new()
    faction_test_panel.name = "FactionTestPanel"
    add_child(faction_test_panel)
    player.add_to_group("player")
    _refresh_player_uniform()
    # Applied after the HUD exists so every overlay layer is included.
    if capture_mode:
        _apply_capture_hide()
    _set_status("جاهز — أكمل إعداد الحساب للمتابعة إلى المدينة")

func _setup_interaction_zones() -> void:
    if not InteractionZones.zone_activated.is_connected(_on_interaction_zone_activated):
        InteractionZones.zone_activated.connect(_on_interaction_zone_activated)
    var parking := _create_city_marker("PersonalParkingBay_01", "موقف مركباتك", "personal_garage",
        player.global_position + Vector3(0.0, -0.12, 2.5),
        {"spawn_position": player.global_position + Vector3(0.0, -0.12, 2.5)}, Color("#F2C94C"), "P", true, 3.6)
    personal_parking_zone = parking
    active_parking_spawn_position = parking.global_position
    _create_city_entry_markers()
    _create_city_parking_markers()
    _create_vehicle_market_markers()
    _build_gang_territory_zones()

func _create_city_marker(zone_id: String, title: String, action: String, position: Vector3,
        payload: Dictionary = {}, marker_color: Color = Color("#F2C94C"), icon: String = "E",
        parking_style: bool = false, radius: float = 4.2, parent: Node = null) -> Area3D:
    var zone := INTERACTION_ZONE_SCENE.instantiate() as Area3D
    if zone == null:
        push_warning("[CityMarkers] Unable to instantiate interaction marker: " + zone_id)
        return null
    zone.name = zone_id
    zone.set("zone_id", StringName(zone_id))
    zone.set("zone_title", title)
    zone.set("action_key", StringName(action))
    zone.set("activation_payload", payload.duplicate(true))
    zone.set("required_faction", "")
    zone.set("minimum_rank", 1)
    zone.set("permission_key", "")
    zone.set("zone_color", marker_color)
    zone.set("icon_text", icon)
    zone.set("parking_style", parking_style)
    zone.set("detection_radius", radius)
    var zone_parent: Node = self if parent == null else parent
    zone_parent.add_child(zone)
    zone.global_position = position
    if parking_style:
        var pad := MeshInstance3D.new()
        pad.name = "ParkingPad"
        var pad_mesh := PlaneMesh.new()
        pad_mesh.size = Vector2(11.0, 7.0)
        pad.mesh = pad_mesh
        pad.position.y = -0.075
        var pad_material := StandardMaterial3D.new()
        pad_material.albedo_color = Color("#30363B")
        pad_material.roughness = 0.94
        pad.material_override = pad_material
        pad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        zone.add_child(pad)
        zone.add_to_group("wise_city_parking_markers")
    return zone

func _create_city_entry_markers() -> void:
    var catalog_path := "res://data/city_venues_catalog.json"
    if not FileAccess.file_exists(catalog_path):
        push_warning("[CityMarkers] Missing city venue catalog.")
        return
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(catalog_path))
    if not parsed is Dictionary:
        push_warning("[CityMarkers] City venue catalog JSON is invalid.")
        return
    for record in parsed.get("venues", []):
        if not record is Dictionary:
            continue
        var coordinates: Array = record.get("entry_position", record.get("position", []))
        if coordinates.size() != 3:
            continue
        var venue_id := str(record.get("id", ""))
        var role := str(record.get("role", ""))
        var category := str(record.get("category", ""))
        var title := str(record.get("name_ar", venue_id))
        if venue_id.is_empty() or role.is_empty():
            continue
        var entry := Vector3(float(coordinates[0]), float(coordinates[1]), float(coordinates[2]))
        var color := Color("#F2C94C")
        if role.begins_with("Gang HQ "):
            color = Color("#FF6D00")
        elif role.contains("Dealership") or role == "Car Market":
            color = Color("#42C7FF")
        elif role in ["Police", "Mountain Military", "Republican Guard", "Hospital", "EMS"]:
            color = Color("#54D6A0")
        if category == "beauty_clinic":
            color = Color("#B89CFF")
        elif category == "barber_shop":
            color = Color("#E4B59B")
        var venue_action := "landmark_entry"
        if category == "clothing_shop":
            venue_action = "wardrobe_store"
        elif category == "pharmacy_shop":
            venue_action = "pharmacy_store"
        elif category == "beauty_clinic":
            venue_action = "appearance_clinic"
        elif category == "barber_shop":
            venue_action = "barber_shop"
        var marker_prefix := "صيدلية • " if category == "pharmacy_shop" else ("تسوق • " if category == "clothing_shop" else ("تجميل • " if category == "beauty_clinic" else ("حلاقة • " if category == "barber_shop" else "دخول • ")))
        var marker_icon := "W" if category == "clothing_shop" else ("C" if category == "beauty_clinic" else ("B" if category == "barber_shop" else "E"))
        if category == "fuel_station":
            var station_coordinates: Array = record.get("position", [])
            if station_coordinates.size() != 3:
                push_warning("[FuelStations] Missing station center for " + venue_id)
                continue
            var station_center := Vector3(
                float(station_coordinates[0]),
                float(station_coordinates[1]),
                float(station_coordinates[2]),
            )
            var pump_marker := _create_city_marker(
                "FuelPumpInteraction_" + venue_id,
                "تعبئة الوقود • " + title,
                "fuel_station_service",
                station_center + Vector3(8.0, 0.08, -7.0),
                {"venue_id":venue_id,"name":title},
                Color("#42C7FF"), "F", false, 5.2,
            )
            if is_instance_valid(pump_marker):
                pump_marker.add_to_group("wise_city_fuel_service_markers")
            if venue_id.begins_with("fuel_station_premium_"):
                var repair_marker := _create_city_marker(
                    "RepairBayInteraction_" + venue_id,
                    "كراج التصليح • " + title,
                    "vehicle_repair_station",
                    station_center + Vector3(80.0, 0.08, 45.0),
                    {"venue_id":venue_id,"name":title},
                    Color("#54D6A0"), "R", false, 5.2,
                )
                if is_instance_valid(repair_marker):
                    repair_marker.add_to_group("wise_city_repair_service_markers")
                var tuning_marker := _create_city_marker(
                    "TuningBayInteraction_" + venue_id,
                    "كراج التعديل • " + title,
                    "vehicle_tuning_station",
                    station_center + Vector3(80.0, 0.08, -35.0),
                    {"venue_id":venue_id,"name":title},
                    Color("#D4AF37"), "T", false, 5.2,
                )
                if is_instance_valid(tuning_marker):
                    tuning_marker.add_to_group("wise_city_tuning_service_markers")
            continue
        var marker := _create_city_marker("CityEntry_" + venue_id, marker_prefix + title,
            venue_action, entry, {"name":title,"role":role,"position":entry,"venue_id":venue_id,"category":category},
            color, marker_icon, false, 4.8)
        if is_instance_valid(marker):
            marker.add_to_group("wise_city_entry_markers")
    var civic_entries: Array[Dictionary] = [
        {"id":"police_hq","name":"مركز الشرطة الرئيسي","role":"Police","position":Vector3(-2800,0,2808)},
        {"id":"city_hall","name":"مقر البلدية","role":"Government","position":Vector3(0,0,-104)},
        {"id":"hospital","name":"المستشفى المركزي","role":"Hospital","position":Vector3(0,0,-1354)},
        {"id":"ems_clinic","name":"عيادة الإسعاف","role":"EMS","position":Vector3(180,0,-1354)},
        {"id":"guard_hq","name":"مقر الحرس الجمهوري","role":"Republican Guard","position":Vector3(2750,0,-4067)},
        {"id":"army_hq","name":"القاعدة العسكرية الرئيسية","role":"Mountain Military","position":Vector3(-2800,0,-2792)},
        {"id":"amusement_theatre","name":"مسرح جزيرة الملاهي","role":"Theatre","position":Vector3(1420,0,3780)}
    ]
    for site in civic_entries:
        var pos: Vector3 = site["position"]
        var civic_marker := _create_city_marker("CityEntry_" + str(site["id"]), "دخول • " + str(site["name"]),
            "landmark_entry", pos, {"name":str(site["name"]),"role":str(site["role"]),"position":pos,"venue_id":str(site["id"])},
            Color("#54D6A0"), "E", false, 4.8)
        if is_instance_valid(civic_marker):
            civic_marker.add_to_group("wise_city_entry_markers")

func _create_city_parking_markers() -> void:
    var sites: Array[Dictionary] = [
        {"id":"police_front","name":"موقف أمام مركز الشرطة","pos":Vector3(-2845,0,2832)},
        {"id":"army_front","name":"موقف أمام القاعدة العسكرية","pos":Vector3(-2845,0,-2832)},
        {"id":"guard_front","name":"موقف أمام الحرس الجمهوري","pos":Vector3(2825,0,-4040)},
        {"id":"hospital_front","name":"موقف المستشفى والعيادة","pos":Vector3(205,0,-1390)},
        {"id":"theatre_front","name":"موقف مسرح جزيرة الملاهي","pos":Vector3(1470,0,3810)},
        {"id":"downtown_theatre_front","name":"موقف المسرح وسط المدينة","pos":Vector3(110,0,48)},
        {"id":"lounge_front","name":"موقف الحانة","pos":Vector3(1940,0,3925)},
        {"id":"downtown_public_01","name":"موقف وسط المدينة 1","pos":Vector3(-650,0,-650)},
        {"id":"downtown_public_02","name":"موقف وسط المدينة 2","pos":Vector3(650,0,-650)},
        {"id":"downtown_public_03","name":"موقف وسط المدينة 3","pos":Vector3(-650,0,650)},
        {"id":"downtown_public_04","name":"موقف وسط المدينة 4","pos":Vector3(650,0,650)},
        {"id":"north_public_01","name":"موقف الحي الشمالي","pos":Vector3(-1250,0,-2500)},
        {"id":"east_public_01","name":"موقف الحي الشرقي","pos":Vector3(2500,0,-1250)},
        {"id":"south_public_01","name":"موقف الحي الجنوبي","pos":Vector3(1250,0,2500)},
        {"id":"west_public_01","name":"موقف الحي الغربي","pos":Vector3(-2500,0,1250)}
    ]
    for site in sites:
        var site_position: Vector3 = site["pos"]
        var marker := _create_city_marker("Parking_" + str(site["id"]), str(site["name"]),
            "personal_garage", site_position, {"spawn_position":site_position}, Color("#F2C94C"), "P", true, 4.5)
        if is_instance_valid(marker):
            marker.add_to_group("wise_city_parking_markers")
        if str(site["id"]) in ["police_front", "army_front", "guard_front", "hospital_front"]:
            var faction_marker := _create_city_marker("FactionGarage_" + str(site["id"]),
                "مرآب مركبات الفصيل", "faction_garage", site_position + Vector3(0.0,0.0,-6.0),
                {"site":str(site["id"])}, Color("#54D6A0"), "F", false, 4.5)
            if is_instance_valid(faction_marker):
                faction_marker.add_to_group("wise_city_faction_garage_markers")
    var catalog_path := "res://data/city_venues_catalog.json"
    if not FileAccess.file_exists(catalog_path):
        return
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(catalog_path))
    if not parsed is Dictionary:
        return
    for record in parsed.get("venues", []):
        if not record is Dictionary:
            continue
        var category := str(record.get("category", ""))
        var id := str(record.get("id", ""))
        var building: Array = record.get("building_position", record.get("position", []))
        if building.size() != 3:
            continue
        var venue_parking_position := Vector3(float(building[0]), 0.0, float(building[2]))
        if category == "gang_headquarters":
            venue_parking_position += Vector3(42.0, 0.0, 34.0)
        elif category in ["weapon_shop", "pharmacy_shop", "clothing_shop"]:
            venue_parking_position += Vector3(22.0, 0.0, 24.0)
        elif category == "vehicle_dealership":
            venue_parking_position += Vector3(28.0, 0.0, 30.0)
        else:
            continue
        var venue_marker := _create_city_marker("Parking_" + id, "موقف • " + str(record.get("name_ar", id)),
            "personal_garage", venue_parking_position, {"spawn_position":venue_parking_position}, Color("#F2C94C"), "P", true, 4.5)
        if is_instance_valid(venue_marker):
            venue_marker.add_to_group("wise_city_parking_markers")
func _create_vehicle_market_markers() -> void:
    var dealer_sites: Array[Dictionary] = [
        {"id":"regular","title":"معرض السيارات العادية","pos":Vector3(-84,0,-180),"icon":"1"},
        {"id":"luxury","title":"معرض السيارات الفاخرة","pos":Vector3(-42,0,-180),"icon":"2"},
        {"id":"motorcycles","title":"معرض الدراجات النارية","pos":Vector3(0,0,-180),"icon":"3"},
        {"id":"sports","title":"معرض السيارات الرياضية","pos":Vector3(42,0,-180),"icon":"4"},
        {"id":"legendary","title":"معرض السيارات الأسطورية","pos":Vector3(84,0,-180),"icon":"★"}
    ]
    for site in dealer_sites:
        var pos: Vector3 = site["pos"]
        var marker := _create_city_marker("VehicleMarketLogo_" + str(site["id"]),
            str(site["title"]), "vehicle_showroom", pos, {"dealership_id":str(site["id"])},
            Color("#43D9FF"), str(site["icon"]), false, 5.0)
        if is_instance_valid(marker):
            marker.add_to_group("wise_city_market_showroom_markers")

func _build_gang_territory_zones() -> void:
    var territories := [
        {"key":"harbor_yard","title":"استيلاء الميناء","position":Vector3(-4200.0, 0.04, 0.0)},
        {"key":"desert_relay","title":"استيلاء الجبل","position":Vector3(0.0, 0.04, -3200.0)},
        {"key":"north_market","title":"استيلاء المدينة","position":Vector3(0.0, 0.04, 0.0)}
    ]
    for territory in territories:
        var key := str(territory["key"])
        var zone := INTERACTION_ZONE_CATALOG.make_custom_zone(
            self, "GangTurf_" + key, str(territory["title"]), "gang_turf_capture",
            Color("#FF6D00"), "gang", 3, "gang_turf",
            territory["position"], {"faction":"gang","territory_key":key}, "!")
        if is_instance_valid(zone):
            zone.set("detection_radius", 4.0)
            zone.set("zone_id", StringName("gang_turf_" + key))

func _on_interaction_zone_activated(zone_id: StringName, action_key: StringName, payload: Dictionary) -> void:
    var action_text := str(action_key)
    if action_text.begins_with("diamond_"):
        var interaction_key := action_text.trim_prefix("diamond_")
        if ApiClient.access_token.is_empty():
            _set_status("عملية منشأة الألماس تتطلب تسجيل الدخول والاتصال بخادم اللعب.")
        elif interaction_key == "vault_keypad":
            _prompt_diamond_vault_code()
        else:
            var diamond_error: Error = ApiClient.interact_v96_diamond(interaction_key)
            if diamond_error != OK:
                _set_status("تعذر إرسال تفاعل المنشأة: " + error_string(diamond_error))
        return
    if action_key == &"weapon_shop":
        if is_instance_valid(inventory_dashboard):
            inventory_dashboard.call("open_weapon_shop", str(payload.get("venue_id", zone_id)))
            _set_status("متجر الأسلحة • %s" % str(payload.get("venue_name", zone_id)))
        else:
            _set_status("واجهة متجر الأسلحة غير جاهزة.")
        return
    if action_key == &"wardrobe_store":
        if is_instance_valid(player_experience_ui):
            player_experience_ui.call("open_wardrobe_app")
        else:
            _set_status("واجهة متجر الملابس غير جاهزة حالياً.")
        return
    if action_key == &"pharmacy_store":
        if is_instance_valid(inventory_dashboard):
            inventory_dashboard.call(
                "open_city_pharmacy",
                str(payload.get("venue_id", "")),
                str(payload.get("name", "الصيدلية")),
            )
        else:
            _set_status("واجهة الصيدلية غير جاهزة حالياً.")
        return
    if action_key in [&"fuel_station_service", &"vehicle_repair_station", &"vehicle_tuning_station"]:
        if not is_instance_valid(personal_garage_dashboard):
            _set_status("واجهة خدمات المركبات غير جاهزة حالياً.")
            return
        var service_kind := "fuel" if action_key == &"fuel_station_service" else ("repair" if action_key == &"vehicle_repair_station" else "tuning")
        personal_garage_dashboard.call(
            "open_station_service",
            str(payload.get("venue_id", "")),
            service_kind,
            str(payload.get("name", "محطة وايز")),
        )
        return
    if action_key == &"appearance_clinic":
        if is_instance_valid(player_experience_ui):
            player_experience_ui.call("open_appearance_service_app", "beauty_clinic")
        else:
            _set_status("واجهة عيادة التجميل غير جاهزة حالياً.")
        return
    if action_key == &"barber_shop":
        if is_instance_valid(player_experience_ui):
            player_experience_ui.call("open_appearance_service_app", "barber")
        else:
            _set_status("واجهة الحلاق غير جاهزة حالياً.")
        return
    if action_key == &"landmark_entry":
        var target_position: Vector3 = payload.get("position", Vector3.ZERO)
        _request_enter_landmark(str(payload.get("name", "المبنى")), str(payload.get("role", "")), target_position)
        return
    if action_key == &"landmark_exit":
        _exit_interior()
        return
    if action_key == &"faction_recruitment":
        var faction_id := str(payload.get("faction_id", ""))
        if is_instance_valid(faction_recruitment_panel):
            faction_recruitment_panel.call("open_faction_application", faction_id)
        else:
            _set_status("واجهة الانضمام إلى الفصائل غير جاهزة.")
        return
    if action_key == &"vehicle_showroom":
        if is_instance_valid(vehicle_dealership_dashboard):
            vehicle_dealership_dashboard.call("open_dealership", str(payload.get("dealership_id", "regular")))
        return
    if action_key == &"faction_garage":
        if ApiClient.access_token.is_empty():
            _set_status("مرآب الفصيل يتطلب تسجيل الدخول وعضوية مقبولة وعلى رأس العمل.")
        else:
            var garage_error: Error = ApiClient.fetch_faction_vehicle_garage()
            if garage_error != OK:
                _set_status("تعذر فتح مرآب الفصيل: " + str(garage_error))
        return
    if action_key == &"personal_garage":
        var requested_spawn: Variant = payload.get("spawn_position", Vector3.ZERO)
        active_parking_spawn_position = Vector3.ZERO
        if typeof(requested_spawn) == TYPE_VECTOR3:
            active_parking_spawn_position = requested_spawn
        if active_parking_spawn_position == Vector3.ZERO:
            var active_zone := get_node_or_null(NodePath(String(zone_id))) as Area3D
            if is_instance_valid(active_zone):
                active_parking_spawn_position = active_zone.global_position
        if is_instance_valid(personal_garage_dashboard):
            personal_garage_dashboard.call("_toggle_panel")
        return
    var point_index := int(payload.get("point_index", -1))
    match str(payload.get("faction", "")):
        "police":
            nearest_hq_point = point_index
            _interact_police_hq()
        "army":
            nearest_army_point = point_index
            _interact_army_hq()
        "republican_guard":
            nearest_guard_point = point_index
            _interact_guard_site()
        "hospital":
            nearest_hospital_point = point_index
            _interact_hospital()
        "gang":
            if action_key == &"gang_turf_capture":
                var territory_key := str(payload.get("territory_key", ""))
                if territory_key.is_empty():
                    _set_status("علامة السيطرة لا تحتوي على معرّف منطقة صالح.")
                elif ApiClient.access_token.is_empty():
                    _set_status("تسجيل الدخول مطلوب لبدء السيطرة على المنطقة.")
                else:
                    var capture_error: Error = ApiClient.capture_gang_territory(territory_key)
                    _set_status("أُرسل طلب السيطرة على %s؛ الخادم يتحقق من موقعك وعضويتك ورتبتك." % territory_key if capture_error == OK else "رفض إرسال طلب السيطرة: " + error_string(capture_error))
            else:
                _set_status("هذه العلامة مخصصة لخدمات العصابات.")
        "commerce":
            match action_key:
                &"bar_stage": _show_emote_window()
                &"auction":
                    var auction_panel := interior_root.get_node_or_null("AuctionHousePanel") if is_instance_valid(interior_root) else null
                    if is_instance_valid(auction_panel): auction_panel.visible = true
                    else: _set_status("لوحة المزاد غير جاهزة داخل هذا المبنى.")
                &"vehicle_market":
                    if is_instance_valid(vehicle_dealership_dashboard): vehicle_dealership_dashboard.call("_toggle_panel")
                &"player_trade":
                    if is_instance_valid(personal_garage_dashboard):
                        personal_garage_dashboard.call("_toggle_panel")
                        _set_status("فتح المرآب لإدارة عروض البيع الآمنة؛ نقل الملكية لا يتم إلا بعد تأكيد الطرفين من الخادم.")
                    else:
                        _set_status("واجهة التداول الآمن غير جاهزة حالياً.")
                &"trading":
                    if ApiClient.access_token.is_empty(): _set_status("سوق التداول يتطلب تسجيل الدخول.")
                    else:
                        var trading_error: Error = ApiClient.fetch_v22_businesses()
                        if trading_error != OK: _set_status("تعذر تحميل سوق التداول: " + str(trading_error))
                _: _set_status("تم التعرف على نقطة التجارة؛ الإجراء المحدد غير متاح بعد.")
        _:
            _set_status("هذه العلامة لا تملك إجراءً مرتبطاً بعد.")

func _start_diamond_state_poll() -> void:
    if ApiClient.access_token.is_empty():
        return
    if not is_instance_valid(diamond_state_poll_timer):
        diamond_state_poll_timer = Timer.new()
        diamond_state_poll_timer.name = "DiamondFacilityStatePoll"
        diamond_state_poll_timer.wait_time = 8.0
        diamond_state_poll_timer.one_shot = false
        diamond_state_poll_timer.timeout.connect(_poll_diamond_state)
        add_child(diamond_state_poll_timer)
    diamond_state_poll_timer.start()
    _request_diamond_state()

func _poll_diamond_state() -> void:
    if ApiClient.access_token.is_empty() or not is_instance_valid(player):
        if is_instance_valid(diamond_state_poll_timer):
            diamond_state_poll_timer.stop()
        return
    if player.global_position.distance_to(DIAMOND_FACILITY_CENTER) > 260.0:
        return
    _request_diamond_state()

func _request_diamond_state() -> void:
    if diamond_state_request_pending or ApiClient.access_token.is_empty():
        return
    diamond_state_request_pending = true
    var result: Error = ApiClient.fetch_v96_diamond_state()
    if result != OK:
        diamond_state_request_pending = false
        _set_status("تعذر إرسال تحديث منشأة الألماس: " + error_string(result))


func _prompt_diamond_vault_code() -> void:
    var dialog := ConfirmationDialog.new()
    dialog.name = "DiamondVaultCodeDialog"
    dialog.title = "خزنة منشأة وايز"
    dialog.dialog_text = "أدخل الرمز الأمني المكوّن من أربعة أرقام الذي استخرجه التقني من لوحة الإدارة."
    dialog.min_size = Vector2i(320, 180)
    var input := LineEdit.new()
    input.name = "VaultCodeInput"
    input.placeholder_text = "0000"
    input.max_length = 4
    input.alignment = HORIZONTAL_ALIGNMENT_CENTER
    input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    var stack := VBoxContainer.new()
    var note := Label.new()
    note.text = "ثلاث محاولات فقط؛ الخطأ يرفع الإنذار."
    stack.add_child(note)
    stack.add_child(input)
    dialog.add_child(stack)
    dialog.confirmed.connect(func():
        var code := input.text.strip_edges()
        if code.length() != 4 or not code.is_valid_int():
            _set_status("الرمز يجب أن يتكون من أربعة أرقام.")
        else:
            var result: Error = ApiClient.interact_v96_diamond("vault_keypad", code)
            if result != OK:
                _set_status("تعذر إرسال رمز الخزنة: " + error_string(result))
        dialog.queue_free()
    )
    dialog.canceled.connect(func(): dialog.queue_free())
    add_child(dialog)
    dialog.popup_centered()

func get_personal_parking_spawn_position() -> Vector3:
    var parking_position := active_parking_spawn_position
    if parking_position == Vector3.ZERO and is_instance_valid(personal_parking_zone):
        parking_position = personal_parking_zone.global_position
    if parking_position == Vector3.ZERO:
        return player.global_position + Vector3(3.0, 0.0, 0.0)
    return parking_position + Vector3(0.0, 0.55, 4.0)

func get_active_vehicle_lease_token_for(vehicle_id: int) -> String:
    if vehicle_id == active_server_vehicle_id:
        return active_vehicle_lease_token
    return ""

func get_nearby_tuning_station_id() -> String:
    if not is_instance_valid(player):
        return ""
    var check_position: Vector3 = vehicle.global_position if in_vehicle and is_instance_valid(vehicle) else player.global_position
    for marker in get_tree().get_nodes_in_group("wise_city_tuning_service_markers"):
        if not is_instance_valid(marker) or not marker is Area3D:
            continue
        if check_position.distance_to(marker.global_position) > 8.0:
            continue
        var payload: Variant = marker.get("activation_payload")
        if payload is Dictionary:
            var station_id := str(payload.get("venue_id", ""))
            if station_id.begins_with("fuel_station_premium_"):
                return station_id
    return ""

func get_nearby_vehicle_service_station_id(service_kind: String) -> String:
    if not is_instance_valid(player) or service_kind not in ["fuel", "repair", "tuning"]:
        return ""
    var check_position: Vector3 = vehicle.global_position if in_vehicle and is_instance_valid(vehicle) else player.global_position
    var marker_group := "wise_city_fuel_service_markers" if service_kind == "fuel" else ("wise_city_repair_service_markers" if service_kind == "repair" else "wise_city_tuning_service_markers")
    for marker in get_tree().get_nodes_in_group(marker_group):
        if not is_instance_valid(marker) or not marker is Area3D:
            continue
        if check_position.distance_to(marker.global_position) > 7.0:
            continue
        var payload: Variant = marker.get("activation_payload")
        if not payload is Dictionary:
            continue
        var station_id := str(payload.get("venue_id", ""))
        if service_kind == "fuel" and (station_id.begins_with("fuel_station_premium_") or station_id.begins_with("fuel_station_standard_")):
            return station_id
        if service_kind in ["repair", "tuning"] and station_id.begins_with("fuel_station_premium_"):
            return station_id
    return ""

func can_spawn_personal_vehicle() -> bool:
    if not is_instance_valid(player):
        _set_status("موقف المركبات غير جاهز حالياً.")
        return false
    if in_vehicle:
        _set_status("أوقف المركبة الحالية واخرج منها قبل استدعاء مركبة أخرى من المرآب.")
        return false
    var parking_position := active_parking_spawn_position
    if parking_position == Vector3.ZERO and is_instance_valid(personal_parking_zone):
        parking_position = personal_parking_zone.global_position
    if parking_position == Vector3.ZERO or player.global_position.distance_to(parking_position) > 7.0:
        _set_status("اقترب من الشعار الدائري لموقف السيارات لإخراج مركبتك.")
        return false
    var spawn_position := get_personal_parking_spawn_position()
    var clearance := BoxShape3D.new()
    clearance.size = Vector3(2.5, 1.9, 5.0)
    var query := PhysicsShapeQueryParameters3D.new()
    query.shape = clearance
    query.transform = Transform3D(Basis.IDENTITY, spawn_position + Vector3(0.0, 0.95, 0.0))
    query.collision_mask = 1
    query.exclude = [player.get_rid()]
    var occupied := get_world_3d().direct_space_state.intersect_shape(query, 8)
    if not occupied.is_empty():
        _set_status("موقف الإخراج غير فارغ. أزل العوائق قبل إخراج السيارة.")
        return false
    return true

func _on_rp_chat_action_accepted(kind: String, text: String) -> void:
    RPChatService.show_overhead(player, kind, text)
    _online_feedback("تم اعتماد الأمر التمثيلي من الخادم.")

func _on_rp_chat_request_rejected(reason: String) -> void:
    _online_feedback("تعذر إرسال الدردشة: " + reason)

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
    # The 76.5 km² continuous metropolitan world is the sole world root.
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
    player.position = Vector3(125.0, 0.15, -1125.0) # Open reserved park in the Civic Center district.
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
    camera_spring_arm = SpringArm3D.new()
    camera_spring_arm.name = "CameraSpringArm"
    camera_spring_arm.position = Vector3(0, 1.25, 0)
    camera_spring_arm.spring_length = 6.8
    camera_spring_arm.margin = 0.2
    camera_spring_arm.collision_mask = 1
    var camera_probe := SphereShape3D.new()
    camera_probe.radius = 0.28
    camera_spring_arm.shape = camera_probe
    camera_pivot.add_child(camera_spring_arm)

    camera = Camera3D.new()
    camera.name = "FollowCamera"
    camera.position = Vector3.ZERO
    camera.rotation_degrees.x = -11
    camera.fov = 72
    camera.current = true
    camera_spring_arm.add_child(camera)
    player.camera_pivot = camera_pivot

## City population is exclusively real network-connected players.
## No ambient pedestrians or AI-controlled civilian/faction NPCs are spawned.

func _build_vehicle() -> void:
    vehicle = CharacterBody3D.new()
    vehicle.name = "TestCar"
    vehicle.position = Vector3(4, 0.55, 1)
    vehicle.set_script(VEHICLE_SCRIPT)
    add_child(vehicle)
    _vehicle_collision_layer_before_storage = vehicle.collision_layer
    _vehicle_collision_mask_before_storage = vehicle.collision_mask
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
    title.text = "WISE CITY RP  •  V63"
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

    var game_clock_panel := PanelContainer.new()
    game_clock_panel.name = "GameClockPanel"
    game_clock_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
    game_clock_panel.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
    game_clock_panel.anchor_left = 0.5
    game_clock_panel.anchor_right = 0.5
    game_clock_panel.anchor_top = 1.0
    game_clock_panel.anchor_bottom = 1.0
    game_clock_panel.offset_left = -190
    game_clock_panel.offset_top = -48
    game_clock_panel.offset_right = 190
    game_clock_panel.offset_bottom = -12
    var clock_style := StyleBoxFlat.new()
    clock_style.bg_color = Color(0.025, 0.04, 0.055, 0.76)
    clock_style.border_color = Color(0.78, 0.66, 0.38, 0.72)
    clock_style.set_border_width_all(1)
    clock_style.set_corner_radius_all(10)
    clock_style.content_margin_left = 12
    clock_style.content_margin_right = 12
    clock_style.content_margin_top = 4
    clock_style.content_margin_bottom = 4
    game_clock_panel.add_theme_stylebox_override("panel", clock_style)
    root.add_child(game_clock_panel)

    game_clock_label = Label.new()
    game_clock_label.name = "GameClockLabel"
    game_clock_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    game_clock_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    game_clock_label.add_theme_font_size_override("font_size", 13)
    game_clock_label.add_theme_color_override("font_color", Color(1.0, 0.93, 0.72))
    game_clock_label.add_theme_color_override("font_outline_color", Color(0.015, 0.02, 0.025, 0.95))
    game_clock_label.add_theme_constant_override("outline_size", 2)
    game_clock_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
    game_clock_panel.add_child(game_clock_label)
    _refresh_game_clock_label()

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

    job_waypoint_label = Label.new()
    job_waypoint_label.name = "CivilianJobWaypointHUD"
    job_waypoint_label.position = Vector2(20, 130)
    job_waypoint_label.custom_minimum_size = Vector2(340, 30)
    job_waypoint_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    job_waypoint_label.add_theme_font_size_override("font_size", 14)
    job_waypoint_label.add_theme_color_override("font_color", Color("#8fe6ff"))
    job_waypoint_label.visible = false
    root.add_child(job_waypoint_label)

    gps_waypoint_label = Label.new()
    gps_waypoint_label.name = "RoadNetworkGPSGuidanceHUD"
    gps_waypoint_label.position = Vector2(20, 162)
    gps_waypoint_label.custom_minimum_size = Vector2(360, 30)
    gps_waypoint_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    gps_waypoint_label.add_theme_font_size_override("font_size", 13)
    gps_waypoint_label.add_theme_color_override("font_color", Color("#f0c96a"))
    gps_waypoint_label.visible = false
    root.add_child(gps_waypoint_label)

    _button(root, "↑", Vector2(82, -184), Vector2(62, 56), "forward")
    _button(root, "↓", Vector2(82, -54), Vector2(62, 56), "back")
    _button(root, "←", Vector2(18, -119), Vector2(58, 58), "left")
    _button(root, "→", Vector2(150, -119), Vector2(58, 58), "right")
    _button(root, "جري", Vector2(224, -82), Vector2(76, 58), "run")
    _button(root, "قفز", Vector2(224, -150), Vector2(76, 58), "jump")
    _button(root, "🎯 إطلاق", Vector2(224, -218), Vector2(104, 58), "combat_fire")
    _button(root, "↻ تلقيم", Vector2(224, -286), Vector2(104, 58), "combat_reload")
    _button(root, "🔫 اختيار السلاح", Vector2(224, -354), Vector2(150, 58), "combat_weapon")
    combat_weapon_menu = PopupMenu.new()
    combat_weapon_menu.add_item("المسدس الشخصي المجاني", 0)
    combat_weapon_menu.add_item("مسدس عادي — شخصي / عهدة", 1)
    combat_weapon_menu.add_item("مسدس ثقيل — شخصي", 2)
    combat_weapon_menu.add_item("مسدس مدمج — شخصي", 3)
    combat_weapon_menu.add_item("مسدس تكتيكي — شخصي", 4)
    combat_weapon_menu.add_item("مسدس نخبة — شخصي", 5)
    combat_weapon_menu.add_item("Uzi — شخصي", 6)
    combat_weapon_menu.add_item("Taser — عهدة الفصيل", 7)
    combat_weapon_menu.add_item("SMG Advanced — شخصي / عهدة", 8)
    combat_weapon_menu.add_item("M4 — شخصي / عهدة", 9)
    combat_weapon_menu.add_item("AKM — شخصي / عهدة", 10)
    combat_weapon_menu.id_pressed.connect(_on_combat_weapon_menu_selected)
    root.add_child(combat_weapon_menu)
    _button(root, "🛡 درع خفيف", Vector2(-320, -82), Vector2(132, 54), "armor_light")
    _button(root, "🛡 درع متوسط", Vector2(-320, -144), Vector2(132, 54), "armor_medium")
    _button(root, "🛡 درع ثقيل", Vector2(-320, -206), Vector2(132, 54), "armor_heavy")
    _button(root, "حالة الدرع", Vector2(-320, -268), Vector2(132, 54), "armor_status")
    _button(root, "نزع الدرع", Vector2(-320, -330), Vector2(132, 54), "armor_unequip")
    _button(root, "دخول/خروج", Vector2(-154, -82), Vector2(132, 58), "interact")
    _button(root, "فرامل", Vector2(-154, -150), Vector2(132, 58), "brake")
    _button(root, "فرملة يد", Vector2(-154, -218), Vector2(132, 58), "handbrake")
    _button(root, "أضواء", Vector2(-154, -286), Vector2(132, 58), "lights")
    _button(root, "🎙 اضغط للتحدث", Vector2(-174, -360), Vector2(154, 58), "voice")
    _button(root, "📻 اضغط للإرسال", Vector2(-174, -424), Vector2(154, 58), "radio")
    _button(root, "فتح/إغلاق اللاسلكي", Vector2(-174, -488), Vector2(154, 54), "radio_panel")
    var quick_action_menu := QUICK_ACTION_MENU.new()
    quick_action_menu.name = "MobileQuickActionMenu"
    root.add_child(quick_action_menu)
    quick_action_menu.configure(self, root, touch_buttons.get("voice"))
    _button(root, "＋", Vector2(-76, -548), Vector2(52, 52), "social_plus")
    social_action_menu = PopupMenu.new()
    social_action_menu.add_item("إضافة صديق", 1)
    social_action_menu.add_item("إرسال نقود", 2)
    social_action_menu.id_pressed.connect(func(item_id: int):
        if is_instance_valid(player_experience_ui):
            player_experience_ui.call("open_social_app", "contacts" if item_id == 1 else "bank")
    )
    root.add_child(social_action_menu)
    _build_rp_menu(root)
    _build_vehicle_panel(root)
    _build_online_panel(root)
    _build_challenge_panel(root)
    _build_activity_board_panel(root)
    var gameplay_panel := GAMEPLAY_SYSTEMS_PANEL.new()
    gameplay_panel.name = "GameplaySystemsPanel"
    root.add_child(gameplay_panel)
    gameplay_panel.call("configure", self)

func _build_activity_board_panel(root: Control) -> void:
    activity_board_panel = PanelContainer.new()
    activity_board_panel.name = "V51ActivityBoard"
    var view_size := get_viewport().get_visible_rect().size
    activity_board_panel.position = Vector2(maxf(12.0, view_size.x - 448.0), 64.0)
    activity_board_panel.size = Vector2(minf(430.0, view_size.x - 24.0), maxf(220.0, view_size.y - 84.0))
    activity_board_panel.visible = false
    activity_board_panel.layout_direction = Control.LAYOUT_DIRECTION_RTL
    var shell := StyleBoxFlat.new()
    shell.bg_color = Color(0.035, 0.055, 0.085, 0.97)
    shell.border_color = Color(0.72, 0.57, 0.29, 0.95)
    shell.set_border_width_all(2)
    shell.set_corner_radius_all(14)
    shell.content_margin_left = 14
    shell.content_margin_right = 14
    shell.content_margin_top = 12
    shell.content_margin_bottom = 12
    activity_board_panel.add_theme_stylebox_override("panel", shell)
    root.add_child(activity_board_panel)

    var layout := VBoxContainer.new()
    layout.add_theme_constant_override("separation", 8)
    activity_board_panel.add_child(layout)

    var heading := Label.new()
    heading.text = "WISE CITY  •  لوحة الأنشطة"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 21)
    heading.add_theme_color_override("font_color", Color(0.93, 0.78, 0.47))
    layout.add_child(heading)

    activity_board_status_label = Label.new()
    activity_board_status_label.text = "حمّل الأنشطة والفعاليات المتاحة في المدينة."
    activity_board_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    activity_board_status_label.add_theme_color_override("font_color", Color(0.84, 0.86, 0.88))
    layout.add_child(activity_board_status_label)

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    layout.add_child(scroll)
    activity_board_list = VBoxContainer.new()
    activity_board_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    activity_board_list.add_theme_constant_override("separation", 7)
    scroll.add_child(activity_board_list)

    var footer := HBoxContainer.new()
    var refresh := Button.new()
    refresh.text = "تحديث"
    refresh.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    refresh.pressed.connect(func():
        var err: Error = ApiClient.v51_activity_board()
        if err != OK:
            _set_activity_board_status("تعذر تحديث اللوحة: " + str(err))
    )
    footer.add_child(refresh)
    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): activity_board_panel.visible = false)
    footer.add_child(close)
    layout.add_child(footer)


func _set_activity_board_status(message: String) -> void:
    if is_instance_valid(activity_board_status_label):
        activity_board_status_label.text = message


func _render_activity_board(payload: Dictionary) -> void:
    if not is_instance_valid(activity_board_list):
        return
    for child in activity_board_list.get_children():
        child.queue_free()
    var sections := [
        {"key": "events", "title": "فعاليات المجتمع", "empty": "لا توجد فعاليات مجدولة حالياً."},
        {"key": "groups", "title": "المجموعات الاجتماعية", "empty": "لا توجد مجموعات مفتوحة حالياً."},
        {"key": "challenges", "title": "تحديات المدينة", "empty": "لا توجد تحديات نشطة حالياً."}
    ]
    var total := 0
    for section in sections:
        var section_title := Label.new()
        section_title.text = str(section.title)
        section_title.add_theme_font_size_override("font_size", 17)
        section_title.add_theme_color_override("font_color", Color(0.93, 0.78, 0.47))
        activity_board_list.add_child(section_title)
        var entries: Array = payload.get(str(section.key), [])
        if entries.is_empty():
            var empty_label := Label.new()
            empty_label.text = str(section.empty)
            empty_label.add_theme_font_size_override("font_size", 12)
            empty_label.add_theme_color_override("font_color", Color(0.65, 0.70, 0.76))
            activity_board_list.add_child(empty_label)
            continue
        for raw_entry in entries:
            if not raw_entry is Dictionary:
                continue
            var entry: Dictionary = raw_entry
            total += 1
            var card := PanelContainer.new()
            var card_style := StyleBoxFlat.new()
            card_style.bg_color = Color(0.075, 0.105, 0.145, 0.98)
            card_style.border_color = Color(0.25, 0.34, 0.43, 1.0)
            card_style.set_border_width_all(1)
            card_style.set_corner_radius_all(8)
            card_style.content_margin_left = 9
            card_style.content_margin_right = 9
            card_style.content_margin_top = 7
            card_style.content_margin_bottom = 7
            card.add_theme_stylebox_override("panel", card_style)
            activity_board_list.add_child(card)
            var content := VBoxContainer.new()
            content.add_theme_constant_override("separation", 3)
            card.add_child(content)
            var name_label := Label.new()
            name_label.text = str(entry.get("title", entry.get("name", "نشاط المدينة")))
            name_label.add_theme_font_size_override("font_size", 15)
            name_label.add_theme_color_override("font_color", Color(0.95, 0.82, 0.56))
            content.add_child(name_label)
            var details := ""
            if str(section.key) == "events":
                details = "الموقع: %s  •  الحالة: %s" % [str(entry.get("location_key", "غير محدد")), str(entry.get("status", "مجدول"))]
            elif str(section.key) == "groups":
                details = "النشاط: %s  •  الأعضاء: %s" % [str(entry.get("activity_key", "عام")), str(entry.get("member_count", 0))]
            else:
                details = "%s  •  المسجلون: %s / %s" % [str(entry.get("category", "تحدي")), str(entry.get("registered_count", 0)), str(entry.get("capacity", "—"))]
            var detail_label := Label.new()
            detail_label.text = details
            detail_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            detail_label.add_theme_font_size_override("font_size", 12)
            detail_label.add_theme_color_override("font_color", Color(0.76, 0.81, 0.87))
            content.add_child(detail_label)
            var state_label := Label.new()
            state_label.text = "أنت مشارك / عضو" if bool(entry.get("joined", false)) else "متاح للاستكشاف — استخدم نظام النشاط الأصلي"
            state_label.add_theme_font_size_override("font_size", 11)
            state_label.add_theme_color_override("font_color", Color(0.68, 0.82, 0.73) if bool(entry.get("joined", false)) else Color(0.72, 0.76, 0.81))
            content.add_child(state_label)
    _set_activity_board_status("تم تحميل %d نشاطاً من الخادم. هذه اللوحة للعرض؛ التسجيل يتم عبر نظام كل نشاط." % total)


func _build_challenge_panel(root: Control) -> void:
    challenge_panel = PanelContainer.new()
    challenge_panel.name = "CarChallengePanel"
    challenge_panel.position = Vector2(24, 150)
    challenge_panel.size = Vector2(360, 420)
    challenge_panel.visible = false
    root.add_child(challenge_panel)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    challenge_panel.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    scroll.add_child(column)
    var heading := Label.new()
    heading.text = "دوري سباقات وايز سيتي"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 19)
    column.add_child(heading)
    challenge_status_label = Label.new()
    challenge_status_label.text = "اختر فعالية. يلزم حساب متصل ومركبة قابلة للقيادة لبدء السباق."
    challenge_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(challenge_status_label)
    challenge_event_select = OptionButton.new()
    var events := [
        ["سباق شوارع المدينة", "city_sprint"],
        ["دريفت الصحراء", "desert_drift"],
        ["القيادة الدقيقة", "precision_park"],
        ["ساحة الاستعراض", "stunt_arena"]
    ]
    for event in events:
        challenge_event_select.add_item(str(event[0]))
        challenge_event_select.set_item_metadata(challenge_event_select.item_count - 1, str(event[1]))
    column.add_child(challenge_event_select)
    _challenge_button(column, "تحديث الفعاليات", func():
        var err := ApiClient.fetch_challenge_catalog()
        if err != OK: _set_challenge_status("تعذر تحميل الفعاليات: " + error_string(err))
    )
    _challenge_button(column, "التسجيل في الفعالية", func():
        if ApiClient.access_token.is_empty():
            _set_challenge_status("يجب تسجيل الدخول قبل التسجيل في السباق.")
            return
        active_challenge_event_id = _selected_car_challenge_id()
        var err := ApiClient.join_car_challenge(active_challenge_event_id)
        if err != OK: _set_challenge_status("تعذر إرسال التسجيل: " + error_string(err))
    )
    _challenge_button(column, "بدء السباق (يتطلب مركبة)", func():
        if ApiClient.access_token.is_empty():
            _set_challenge_status("يجب تسجيل الدخول أولاً.")
            return
        if not in_vehicle or not is_instance_valid(vehicle) or not bool(vehicle.get("drive_enabled")):
            _set_challenge_status("اجلس في مقعد السائق وشغّل مركبة قبل بدء السباق.")
            return
        active_challenge_event_id = _selected_car_challenge_id()
        var err := ApiClient.start_car_challenge(active_challenge_event_id)
        if err != OK: _set_challenge_status("تعذر بدء السباق: " + error_string(err))
        else: _set_challenge_status("جارٍ التحقق من تسجيلك وفتح محاولة السباق...")
    )
    _challenge_button(column, "لوحة أفضل الأوقات", func():
        var err := ApiClient.fetch_car_challenge_leaderboard(_selected_car_challenge_id())
        if err != OK: _set_challenge_status("تعذر تحميل لوحة النتائج: " + error_string(err))
    )
    _challenge_button(column, "إغلاق", func(): challenge_panel.visible = false)


func _challenge_button(parent: VBoxContainer, caption: String, action: Callable) -> void:
    var button := Button.new()
    button.text = caption
    button.custom_minimum_size.y = 42
    parent.add_child(button)
    button.pressed.connect(action)


func _selected_car_challenge_id() -> String:
    if not is_instance_valid(challenge_event_select) or challenge_event_select.item_count == 0:
        return "city_sprint"
    return str(challenge_event_select.get_item_metadata(challenge_event_select.selected))


func _set_challenge_status(message: String) -> void:
    if is_instance_valid(challenge_status_label):
        challenge_status_label.text = message
    _set_status(message)


func _on_car_challenge_checkpoint_reached(checkpoint_index: int) -> void:
    if pending_challenge_checkpoint != 0 or ApiClient.active_challenge_run_id <= 0:
        return
    pending_challenge_checkpoint = checkpoint_index
    var err := ApiClient.submit_car_challenge_checkpoint(checkpoint_index)
    if err != OK:
        pending_challenge_checkpoint = 0
        challenge_course.confirm_checkpoint(checkpoint_index, false)
        _set_challenge_status("تعذر إرسال نقطة التحقق؛ أعد المرور بها: " + error_string(err))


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
    _menu_item(column, "الشرطة والحرس: الكلبشات والمطلوبون والسجن", "law_enforcement")
    _menu_item(column, "التحيات والرقص والحركات", "emotes")
    _menu_item(column, "الخريطة والمواقع", "map")
    _menu_item(column, "الوظائف المدنية", "jobs")
    _menu_item(column, "سباقات السيارات والتحديات", "car_racing")
    _menu_item(column, "لوحة الأنشطة والفعاليات", "activity_board")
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



func _on_quick_action_requested(action_key: String) -> void:
    match action_key:
        "interactions":
            _show_emote_window()
        "documents":
            _show_quick_document_type_picker()
        "dispatch":
            var faction_id := str(PermissionManager.profile.get("faction_id")).to_lower() if PermissionManager.profile != null else "civilian"
            active_dispatch_service = "security" if faction_id == "republican_guard" else faction_id
            if not active_dispatch_service in ["police", "ems", "security"]:
                _set_status("صندوق البلاغات غير متاح لفصيلك.")
            elif ApiClient.access_token.is_empty():
                _set_status("يجب تسجيل الدخول لعرض البلاغات.")
            else:
                var dispatch_error: Error = ApiClient.fetch_dispatch_calls(active_dispatch_service)
                if dispatch_error != OK: _set_status("تعذر تحميل البلاغات: " + error_string(dispatch_error))
        "cuff", "uncuff", "fines", "jail", "medical_treat", "medical_revive", "medical_sell_medicine", "medical_sell_pills", "invite_faction", "invite_gang", "gang_threat":
            _fetch_nearby_for_quick_action(action_key)
        _:
            _set_status("إجراء غير معروف: " + action_key)


func _show_quick_document_type_picker() -> void:
    var dialog := Window.new()
    dialog.title = "اختيار الوثيقة المطلوبة"
    dialog.size = Vector2i(340, 230)
    var margin := MarginContainer.new()
    margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    margin.add_theme_constant_override("margin_left", 14)
    margin.add_theme_constant_override("margin_right", 14)
    margin.add_theme_constant_override("margin_top", 14)
    margin.add_theme_constant_override("margin_bottom", 14)
    dialog.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 10)
    margin.add_child(column)
    var prompt := Label.new()
    prompt.text = "حدد نوع الوثيقة التي تريد طلبها من اللاعب القريب."
    prompt.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(prompt)
    var choice := OptionButton.new()
    choice.add_item("بطاقة التعريف", 0)
    choice.add_item("رخصة السياقة", 1)
    choice.add_item("رخصة السلاح", 2)
    column.add_child(choice)
    var submit := Button.new()
    submit.text = "اختيار لاعب قريب"
    submit.pressed.connect(func():
        pending_document_type = ["identity", "driving_license", "weapon_permit"][choice.get_selected_id()]
        dialog.queue_free()
        _fetch_nearby_for_quick_action("documents")
    )
    column.add_child(submit)
    var cancel := Button.new()
    cancel.text = "إلغاء"
    cancel.pressed.connect(func(): dialog.queue_free())
    column.add_child(cancel)
    dialog.close_requested.connect(func(): dialog.queue_free())
    add_child(dialog)
    dialog.popup_centered()


func _fetch_nearby_for_quick_action(action_key: String) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("يجب تسجيل الدخول أولاً.")
        return
    pending_quick_action = action_key
    var request_error: Error = ApiClient.fetch_nearby_players(12.0)
    if request_error != OK:
        pending_quick_action = ""
        _set_status("تعذر تحميل اللاعبين القريبين: " + error_string(request_error))
    else:
        _set_status("جارٍ تحميل اللاعبين المتصلين في محيطك...")


func _show_nearby_quick_action_picker(payload: Dictionary) -> void:
    var players_nearby: Array = payload.get("players", []) if payload.get("players", []) is Array else []
    if players_nearby.is_empty():
        pending_quick_action = ""
        _set_status("لا يوجد لاعب متصل قريب منك حالياً.")
        return
    var action_key := pending_quick_action
    var dialog := Window.new()
    dialog.title = "اختر لاعباً قريباً"
    dialog.size = Vector2i(340, 300)
    dialog.min_size = Vector2i(300, 240)
    var margin := MarginContainer.new()
    margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    margin.add_theme_constant_override("margin_left", 12)
    margin.add_theme_constant_override("margin_right", 12)
    margin.add_theme_constant_override("margin_top", 12)
    margin.add_theme_constant_override("margin_bottom", 12)
    dialog.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    margin.add_child(column)
    var note := Label.new()
    note.text = "القائمة تعرض لاعبي الغرفة الحالية ضمن 12 متراً فقط."
    note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(note)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(list)
    for item in players_nearby:
        if not item is Dictionary:
            continue
        var target_id := int(item.get("account_id", 0))
        if target_id <= 0:
            continue
        var display_name := str(item.get("display_name", "لاعب"))
        var target_faction := str(item.get("faction_id", "civilian"))
        var distance := float(item.get("distance_m", 0.0))
        var target_button := Button.new()
        target_button.text = "%s  •  %.1f م" % [display_name, distance]
        target_button.custom_minimum_size.y = 42
        target_button.pressed.connect(func():
            dialog.hide()
            _execute_nearby_quick_action(action_key, target_id, display_name, target_faction)
            dialog.queue_free()
        )
        list.add_child(target_button)
    var close_button := Button.new()
    close_button.text = "إلغاء"
    close_button.pressed.connect(func():
        pending_quick_action = ""
        dialog.queue_free()
    )
    column.add_child(close_button)
    add_child(dialog)
    dialog.close_requested.connect(func():
        pending_quick_action = ""
        dialog.queue_free()
    )
    dialog.popup_centered()


func _execute_nearby_quick_action(action_key: String, target_id: int, display_name: String, target_faction: String = "civilian") -> void:
    pending_quick_action = ""
    var request_error: Error = ERR_INVALID_PARAMETER
    match action_key:
        "documents":
            request_error = ApiClient.request_rp_documents(target_id, pending_document_type)
        "invite_faction":
            var faction_id := str(PermissionManager.profile.get("faction_id")).to_lower() if PermissionManager.profile != null else ""
            request_error = ApiClient.invite_rp_faction(target_id, faction_id)
        "invite_gang":
            request_error = ApiClient.invite_rp_gang(target_id)
        "gang_threat":
            request_error = ApiClient.threaten_rp_player(target_id)
        "cuff":
            request_error = ApiClient.police_set_restraint(target_id, "cuff", "تقييد ميداني")
        "uncuff":
            request_error = ApiClient.police_set_restraint(target_id, "uncuff", "فك تقييد ميداني")
        "fines":
            _show_quick_fine_dialog(target_id, display_name)
            return
        "jail":
            _show_quick_jail_dialog(target_id, display_name, target_faction)
            return
        "medical_treat":
            request_error = ApiClient.treat_v23_ems_patient(target_id, "علاج ميداني")
        "medical_revive":
            request_error = ApiClient.revive_v23_ems_patient(target_id, "إنعاش ميداني")
        "medical_sell_medicine":
            request_error = ApiClient.create_rp_medical_sale(target_id, "medicine", 1)
        "medical_sell_pills":
            request_error = ApiClient.create_rp_medical_sale(target_id, "pills", 1)
    if request_error == OK:
        _set_status("تم إرسال الإجراء إلى الخادم للاعب %s." % display_name)
    else:
        _set_status("تعذر إرسال الإجراء: " + error_string(request_error))


func _show_quick_fine_dialog(target_id: int, display_name: String) -> void:
    var dialog := Window.new()
    dialog.title = "إصدار مخالفة — " + display_name
    dialog.size = Vector2i(360, 330)
    var margin := MarginContainer.new()
    margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    margin.add_theme_constant_override("margin_left", 12)
    margin.add_theme_constant_override("margin_right", 12)
    margin.add_theme_constant_override("margin_top", 12)
    margin.add_theme_constant_override("margin_bottom", 12)
    dialog.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 9)
    margin.add_child(column)
    var category_label := Label.new()
    category_label.text = "تصنيف المخالفة"
    column.add_child(category_label)
    var category := OptionButton.new()
    category.add_item("جنحة", 0)
    category.add_item("انتهاك", 1)
    category.add_item("جناية", 2)
    column.add_child(category)
    var code_label := Label.new()
    code_label.text = "رقم المخالفة"
    column.add_child(code_label)
    var code := LineEdit.new()
    code.placeholder_text = "مثال: 1.1"
    code.max_length = 12
    column.add_child(code)
    var reason := LineEdit.new()
    reason.placeholder_text = "سبب المخالفة بالتفصيل"
    column.add_child(reason)
    var amount := SpinBox.new()
    amount.min_value = 100
    amount.max_value = 100000
    amount.step = 100
    amount.value = 1000
    amount.suffix = " WC$"
    column.add_child(amount)
    var issue := Button.new()
    issue.text = "تأكيد وإصدار المخالفة"
    issue.pressed.connect(func():
        var clean_code := code.text.strip_edges()
        var code_pattern := RegEx.new()
        code_pattern.compile("^[0-9]+\\.[0-9]+$")
        if not code_pattern.search(clean_code):
            _set_status("أدخل رقم مخالفة صحيحاً مثل 1.1.")
            return
        if reason.text.strip_edges().length() < 3:
            _set_status("اكتب سبب المخالفة قبل التأكيد.")
            return
        var category_name: String = ["جنحة", "انتهاك", "جناية"][category.get_selected_id()]
        var full_reason := "%s | رقم %s | %s" % [category_name, clean_code, reason.text.strip_edges()]
        var err: Error = ApiClient.issue_v23_police_fine(target_id, full_reason, int(amount.value))
        if err == OK:
            dialog.queue_free()
            _set_status("أُرسلت المخالفة إلى الخادم للتسجيل في سجل اللاعب.")
        else:
            _set_status("تعذر إصدار المخالفة: " + error_string(err))
    )
    column.add_child(issue)
    var cancel := Button.new()
    cancel.text = "إلغاء"
    cancel.pressed.connect(func(): dialog.queue_free())
    column.add_child(cancel)
    add_child(dialog)
    dialog.popup_centered()


func _show_quick_jail_dialog(target_id: int, display_name: String, target_faction: String = "civilian") -> void:
    var dialog := Window.new()
    dialog.title = "إيداع السجن — " + display_name
    dialog.size = Vector2i(350, 290)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 9)
    dialog.add_child(column)
    var faction_id := str(PermissionManager.profile.get("faction_id")).to_lower() if PermissionManager.profile != null else ""
    var duration := OptionButton.new()
    var durations := [10, 20, 40] if faction_id == "republican_guard" else [5, 10, 20]
    for minutes in durations:
        duration.add_item("%d دقيقة" % minutes, minutes)
    column.add_child(duration)
    var facility := OptionButton.new()
    facility.add_item("السجن المدني", 0)
    if faction_id == "republican_guard":
        facility.add_item("السجن الحكومي", 1)
        var protected_target := target_faction in ["police", "army", "ems", "medical", "government", "republican_guard", "mechanic", "taxi", "media"]
        facility.select(1 if protected_target else 0)
    column.add_child(facility)
    var reason := LineEdit.new()
    reason.placeholder_text = "سبب الإيداع"
    reason.text = "مخالفة موثقة"
    column.add_child(reason)
    var submit := Button.new()
    submit.text = "تأكيد الإيداع"
    submit.pressed.connect(func():
        var prison_type := "government" if facility.get_selected_id() == 1 else "civilian"
        var err: Error = ApiClient.transfer_player_to_custody(target_id, prison_type, reason.text.strip_edges(), duration.get_selected_id())
        if err == OK:
            dialog.queue_free()
            _set_status("أُرسل طلب الإيداع؛ الخادم سيتحقق من الأصفاد والجهة والمدة والطاقة الاستيعابية.")
        else:
            _set_status("تعذر إرسال الإيداع: " + error_string(err))
    )
    column.add_child(submit)
    var cancel := Button.new()
    cancel.text = "إلغاء"
    cancel.pressed.connect(func(): dialog.queue_free())
    column.add_child(cancel)
    add_child(dialog)
    dialog.popup_centered()


func _show_rp_document_requests(payload: Dictionary) -> void:
    var document_labels := {"identity":"بطاقة التعريف", "driving_license":"رخصة السياقة", "weapon_permit":"رخصة السلاح"}
    var requests: Array = payload.get("requests", [])
    for request in requests:
        if not request is Dictionary: continue
        var request_id := int(request.get("id", 0))
        if request_id <= 0: continue
        var document_type := str(request.get("document_type", "identity"))
        var dialog := ConfirmationDialog.new()
        dialog.title = "طلب وثيقة رسمي"
        dialog.dialog_text = "طلبت منك جهة %s تقديم: %s. هل توافق على عرضها؟" % [
            str(request.get("faction_id", "جهة رسمية")), str(document_labels.get(document_type, "وثيقة"))
        ]
        dialog.confirmed.connect(func(): ApiClient.respond_rp_documents(request_id, true))
        dialog.canceled.connect(func(): ApiClient.respond_rp_documents(request_id, false))
        add_child(dialog)
        dialog.popup_centered()
    var accepted: Array = payload.get("accepted", [])
    for item in accepted:
        if item is Dictionary:
            _show_rp_document_card(item.get("documents", {}), str(item.get("document_type", "identity")))
    var declined: Array = payload.get("declined", [])
    for item in declined:
        if item is Dictionary:
            _online_feedback("رفض اللاعب رقم %s تقديم الوثيقة المطلوبة." % str(item.get("target_id", "—")))


func _show_rp_document_card(documents: Dictionary, document_type: String = "identity") -> void:
    var identity: Dictionary = documents.get("identity", {})
    var faction_card_value: Variant = documents.get("faction_card", {})
    var faction_card: Dictionary = faction_card_value if faction_card_value is Dictionary else {}
    var driving_license: Dictionary = documents.get("driving_license", {}) if documents.get("driving_license", {}) is Dictionary else {}
    var weapon_permit: Dictionary = documents.get("weapon_permit", {}) if documents.get("weapon_permit", {}) is Dictionary else {}
    var dialog := AcceptDialog.new()
    dialog.title = "الوثيقة المعتمدة"
    match document_type:
        "driving_license":
            dialog.dialog_text = "رخصة السياقة\nالنوع: %s\nالحالة: %s" % [
                str(driving_license.get("license_type", "غير محدد")),
                str(driving_license.get("status", "غير متوفر"))
            ]
        "weapon_permit":
            dialog.dialog_text = "رخصة السلاح\nالحالة: %s" % str(weapon_permit.get("status", "غير متوفر"))
        _:
            dialog.dialog_text = "بطاقة التعريف\nالاسم: %s\nرقم الحساب: %s\nالمستوى: %s" % [
                str(identity.get("display_name", "لاعب")),
                str(identity.get("account_id", "")),
                str(identity.get("level", 1))
            ]
    if not faction_card.is_empty():
        dialog.dialog_text += "\nالفصيل: %s\nالرتبة: %s" % [
            str(faction_card.get("faction_id", "مدني")), str(faction_card.get("rank", "—"))
        ]
    add_child(dialog)
    dialog.popup_centered()


func _show_rp_gang_invites(payload: Dictionary) -> void:
    var invites: Array = payload.get("invites", [])
    for invite in invites:
        if not invite is Dictionary: continue
        var invite_id := int(invite.get("id", 0))
        if invite_id <= 0: continue
        var dialog := ConfirmationDialog.new()
        dialog.title = "دعوة انضمام إلى عصابة"
        dialog.dialog_text = "دعوة للانضمام إلى عصابة %s [%s]. هل تقبل؟" % [
            str(invite.get("gang_name", "عصابة")), str(invite.get("gang_tag", ""))
        ]
        dialog.confirmed.connect(func(): ApiClient.respond_rp_gang_invite(invite_id, true))
        dialog.canceled.connect(func(): ApiClient.respond_rp_gang_invite(invite_id, false))
        add_child(dialog)
        dialog.popup_centered()


func _show_rp_faction_invites(payload: Dictionary) -> void:
    var invites: Array = payload.get("invites", [])
    for invite in invites:
        if not invite is Dictionary: continue
        var invite_id := int(invite.get("id", 0))
        if invite_id <= 0: continue
        var dialog := ConfirmationDialog.new()
        dialog.title = "دعوة انضمام إلى فصيل"
        dialog.dialog_text = "دعوة لبدء إجراءات التوظيف في: %s. القبول لا يمنح عضوية مباشرة؛ يجب إكمال الجولة والمقابلة الصوتية أولاً." % str(invite.get("faction_id", "فصيل"))
        dialog.confirmed.connect(func(): ApiClient.respond_rp_faction_invite(invite_id, true))
        dialog.canceled.connect(func(): ApiClient.respond_rp_faction_invite(invite_id, false))
        add_child(dialog)
        dialog.popup_centered()


func _show_rp_medical_sales(payload: Dictionary) -> void:
    var sales: Array = payload.get("sales", [])
    for sale in sales:
        if not sale is Dictionary: continue
        var sale_id := int(sale.get("id", 0))
        if sale_id <= 0: continue
        var item_id := str(sale.get("item_id", "medicine"))
        var item_name := "حبوب علاجية" if item_id == "pills" else ("حقيبة إسعاف" if item_id == "medkit" else ("ضماد" if item_id == "bandage" else "دواء"))
        var dialog := ConfirmationDialog.new()
        dialog.title = "عرض بيع من الفصيل الطبي"
        dialog.dialog_text = "عرض: %s × %s\nالسعر الإجمالي: %s WC$\nهل تقبل الشراء؟" % [
            item_name, str(sale.get("quantity", 1)), str(sale.get("total", 0))
        ]
        dialog.confirmed.connect(func(): ApiClient.respond_rp_medical_sale(sale_id, true))
        dialog.canceled.connect(func(): ApiClient.respond_rp_medical_sale(sale_id, false))
        add_child(dialog)
        dialog.popup_centered()


func _show_emote_window() -> void:
    if is_handcuffed:
        _set_status("لا يمكنك تنفيذ التحيات أو الرقص وأنت مكبّل.")
        return
    if in_vehicle:
        _set_status("اخرج من المركبة قبل تنفيذ الحركة.")
        return
    var window := Window.new()
    window.title = "التحيات والحركات"
    window.size = Vector2i(340, 520)
    window.unresizable = true
    add_child(window)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    window.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(column)
    var intro := Label.new()
    intro.text = "اختر حركة. تظهر للاعبين القريبين عبر مزامنة العالم."
    intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(intro)
    var emoji_title := Label.new()
    emoji_title.text = "الإيموجيات السريعة"
    emoji_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(emoji_title)
    var emoji_grid := GridContainer.new()
    emoji_grid.columns = 5
    emoji_grid.add_theme_constant_override("h_separation", 5)
    emoji_grid.add_theme_constant_override("v_separation", 5)
    column.add_child(emoji_grid)
    for emoji in ["😀", "😃", "😄", "😁", "😆", "😅", "🤣", "😂", "🙂", "🙃", "😉", "😊", "😍", "🥰", "😘", "😎", "🤩", "🥳", "😏", "😢", "😭", "😡", "🤬", "😱", "😴", "🤔", "🤫", "🤗", "😇", "🤝", "🙏", "👏", "🙌", "👍", "👎", "👊", "✊", "🤟", "🤘", "👌", "❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "💔", "💖", "🔥", "💯", "✨", "⭐", "🎉", "🎊", "🏆", "⚽", "🏎️", "🚗", "🚕", "🚓", "🚑", "🚒", "🚁", "✈️", "🚢", "🏍️", "🛠️", "💊", "💉", "🩺", "🏥", "🚨", "⚠️", "✅", "❌", "⛔", "🔒", "🔑", "📱", "💰", "💎", "🌹", "☀️", "🌙", "☕", "🍔", "🍕", "🎮", "🎵", "📸", "👮", "🫡"]:
        var emoji_text := str(emoji)
        var emoji_button := Button.new()
        emoji_button.text = emoji_text
        emoji_button.custom_minimum_size = Vector2(48, 42)
        emoji_button.pressed.connect(func():
            var emoji_error: Error = ApiClient.send_world_chat("nearby", emoji_text)
            if emoji_error == OK:
                _set_status("تم إرسال الإيموجي للاعبين القريبين.")
            else:
                _set_status("تعذر إرسال الإيموجي: " + error_string(emoji_error))
            window.hide()
        )
        emoji_grid.add_child(emoji_button)
    var action_title := Label.new()
    action_title.text = "الرقصات والتحيات ورفع اليدين"
    action_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(action_title)
    var actions := [
        ["تحية ودية", "greet", 3.0],
        ["تلويح باليد", "wave", 4.0],
        ["تحية عسكرية", "salute", 3.0],
        ["رقص", "dance", 6.0],
        ["تصفيق", "clap", 4.0],
        ["رفع اليدين", "hands_up", 5.0]
    ]
    for item in actions:
        var action_button := Button.new()
        action_button.text = str(item[0])
        action_button.custom_minimum_size = Vector2(280, 42)
        var state := str(item[1])
        var duration := float(item[2])
        action_button.pressed.connect(func():
            _play_emote(state, duration)
            window.hide()
        )
        column.add_child(action_button)
    var close_button := Button.new()
    close_button.text = "إغلاق"
    close_button.pressed.connect(window.hide)
    column.add_child(close_button)
    window.popup_centered()

func _play_emote(state: String, duration: float) -> void:
    if is_handcuffed or in_vehicle or not is_instance_valid(player):
        _set_status("هذه الحركة غير متاحة في وضعك الحالي.")
        return
    if move_input.length() > 0.05 or Vector2(player.velocity.x, player.velocity.z).length() > 0.65:
        _set_status("توقف عن الحركة أولاً لتنفيذ التحية.")
        return
    var allowed := ["greet", "wave", "salute", "dance", "clap", "hands_up", "point", "phone", "sit", "laugh", "kneel"]
    if not state in allowed:
        return
    active_emote_state = state
    active_emote_remaining = clampf(duration, 1.0, 12.0)
    var visual := player.get_node_or_null("CharacterVisual")
    if visual and visual.has_method("set_animation_state"):
        visual.call("set_animation_state", state)
    ApiClient.send_world_input(Vector2.ZERO, false, state)
    _set_status("تم تشغيل الحركة: " + state + " — أوقفها بالحركة أو انتظر انتهاءها.")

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
        var station_id := get_nearby_tuning_station_id()
        if station_id.is_empty():
            _online_feedback("تغيير اللون متاح فقط عند كراج التعديل في إحدى المحطات المتكاملة.")
            return
        var err: Error = ApiClient.customize_owned_vehicle(
            int(vehicle_id_input.text),
            {"color":vehicle_color_input.text.strip_edges()},
            station_id,
        )
        if err != OK: _online_feedback("تعذر تغيير اللون: تحقق من قربك من كراج التعديل وخزّن المركبة.")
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
            var station_id := get_nearby_tuning_station_id()
            if station_id.is_empty():
                _online_feedback("الترقيات متاحة فقط داخل كراج التعديل في إحدى المحطات المتكاملة.")
                return
            var err: Error = ApiClient.upgrade_owned_vehicle(int(vehicle_id_input.text), upgrade_id, station_id)
            if err != OK:
                _online_feedback("تعذر طلب الترقية؛ تحقق من كراج التعديل والرصيد وتخزين المركبة ومستوى الترقية.")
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
        var err: Error = ApiClient.start_world_session()
        if err != OK: _online_feedback("تعذر الاتصال بالعالم الجماعي")
    )
    column.add_child(world_button)
    var jobs_button := Button.new()
    jobs_button.text = "تحديث قائمة الوظائف المدنية"
    jobs_button.pressed.connect(func():
        var err: Error = ApiClient.fetch_v22_jobs()
        if err != OK: _online_feedback("تعذر تحميل الوظائف المدنية")
    )
    column.add_child(jobs_button)
    online_job_status_label = Label.new()
    online_job_status_label.text = "اختر وظيفة من القائمة بعد تحميلها"
    online_job_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(online_job_status_label)
    online_jobs_container = VBoxContainer.new()
    online_jobs_container.add_theme_constant_override("separation", 5)
    column.add_child(online_jobs_container)
    var start_job_button := Button.new()
    start_job_button.text = "بدء وردية العمل المحفوظة بالخادم"
    start_job_button.pressed.connect(func():
        var err: Error = ApiClient.start_v22_job()
        if err != OK: _online_feedback("اختر وظيفة أولاً أو أنهِ الوردية النشطة")
    )
    column.add_child(start_job_button)
    var progress_job_button := Button.new()
    progress_job_button.text = "تسجيل مرحلة العمل التالية"
    progress_job_button.pressed.connect(func():
        var run_id := ApiClient.active_v22_job_run_id
        var stage_number := ApiClient.active_v22_job_stage + 1
        var request_key := "wisejob-" + str(Time.get_ticks_usec())
        var err: Error = ApiClient.progress_v22_job(run_id, stage_number, request_key)
        if err != OK: _online_feedback("لا توجد وردية نشطة أو يوجد طلب آخر قيد التنفيذ")
    )
    column.add_child(progress_job_button)
    var complete_job_button := Button.new()
    complete_job_button.text = "إنهاء الوردية واستلام الراتب"
    complete_job_button.pressed.connect(func():
        var err: Error = ApiClient.complete_v22_job(ApiClient.active_v22_job_run_id)
        if err != OK: _online_feedback("أكمل مراحل العمل وانتظر المدة المطلوبة قبل استلام الراتب")
    )
    column.add_child(complete_job_button)
    var faction_button := Button.new()
    faction_button.text = "تقديم طلب انضمام للشرطة"
    faction_button.pressed.connect(func():
        var err: Error = ApiClient.apply_to_faction("police", false)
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
    chat_title.text = "مركز المحادثات الفاخر"
    column.add_child(chat_title)
    var open_luxury_chat := Button.new()
    open_luxury_chat.text = "💬 فتح مركز الشات"
    open_luxury_chat.custom_minimum_size = Vector2(0, 44)
    open_luxury_chat.pressed.connect(func():
        if is_instance_valid(luxury_chat_dashboard):
            luxury_chat_dashboard.call("open_chat")
    )
    column.add_child(open_luxury_chat)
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
    var admin_actions := [["تحذير", "warn"], ["كتم الدردشة", "mute"], ["رفع كتم الدردشة", "unmute"], ["كتم الصوت", "voice_mute"], ["رفع كتم الصوت", "voice_unmute"], ["سجن", "jail"], ["طرد", "kick"], ["حظر", "ban"], ["رفع الحظر", "unban"]]
    for action_data in admin_actions:
        admin_action_select.add_item(action_data[0])
        admin_action_select.set_item_metadata(admin_action_select.item_count - 1, action_data[1])
    column.add_child(admin_action_select)
    var admin_duration_input := LineEdit.new()
    admin_duration_input.placeholder_text = "المدة بالدقائق (0 = دائم، السجن الافتراضي 60)"
    admin_duration_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(admin_duration_input)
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
        var duration_minutes := clampi(int(admin_duration_input.text) if admin_duration_input.text.is_valid_int() else 0, 0, 525600)
        var err: Error = ApiClient.submit_admin_action(target_id, action, reason, duration_minutes * 60)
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

# Do not spawn local pedestrian NPCs into the playable world; population is network-connected players only.
func _on_player_entered_world() -> void:
    if not ApiClient.access_token.is_empty():
        # Returning characters resume their last server-validated position.
        # New characters remain on the onboarding route and must not inherit a
        # default or another character's spawn position.
        if bool(GameCore.profile.get("resume_last_position", false)):
            var saved_position: Array = GameCore.profile.get("last_spawn", [])
            if saved_position.size() >= 3:
                var candidate := Vector3(float(saved_position[0]), float(saved_position[1]), float(saved_position[2]))
                if absf(candidate.x) < 4500.0 and absf(candidate.z) < 4250.0 and candidate.y >= -5.0 and candidate.y < 100.0:
                    player.global_position = candidate
        elif bool(GameCore.profile.get("onboarding_completed", false)):
            # First-time characters begin at the central hospital entrance.
            player.global_position = Vector3(0.0, 0.15, -1330.0)
        var err: Error = ApiClient.start_world_session() # Keep the world selected for this server.
        if err != OK:
            _set_status("تم تحميل الشخصية، لكن تعذر بدء جلسة العالم: " + str(err))
        else:
            _set_status("اكتملت رحلة الدخول — جارٍ الاتصال بالعالم الجماعي")
    else:
        var saved_position: Array = GameCore.profile.get("last_spawn", [])
        if saved_position.size() >= 3:
            var candidate := Vector3(float(saved_position[0]), float(saved_position[1]), float(saved_position[2]))
            if absf(candidate.x) < 4500.0 and absf(candidate.z) < 4250.0 and candidate.y >= -5.0 and candidate.y < 100.0:
                player.global_position = candidate
        _set_status("دخلت العالم المحلي — الحفظ الجماعي يحتاج حساباً وخادماً")

func _show_map_from_phone() -> void:
    if is_instance_valid(world_map_overlay):
        world_map_overlay.call("set_expanded", true)
        _set_status("خريطة المدينة الحية — اضغط الخريطة لتصغيرها")

func _apply_saved_appearance(data: Dictionary) -> void:
    var visual := player.get_node_or_null("CharacterVisual")
    if visual and visual.has_method("apply_appearance"):
        visual.call("apply_appearance", data)
    _refresh_player_uniform()

func _on_recruitment_outfit_changed(uniform: Dictionary) -> void:
    if uniform.is_empty():
        _refresh_player_uniform()
        return
    if not is_instance_valid(player):
        return
    var visual := player.get_node_or_null("CharacterVisual")
    if not is_instance_valid(visual):
        return
    if visual.has_method("use_supplied_role_model"):
        visual.call("use_supplied_role_model", uniform)
    if visual.has_method("apply_official_uniform"):
        visual.call("apply_official_uniform", uniform)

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

func _on_gang_hq_exit_requested() -> void:
    if is_instance_valid(world_expansion) and is_instance_valid(player):
        world_expansion.call("exit_gang_hq", player)


func _on_api_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if is_instance_valid(ems_hospital): ems_hospital.call("handle_api_result", operation, success, payload)
    if is_instance_valid(faction_armory_panel): faction_armory_panel.call("handle_api_result", operation, success, payload)
    if is_instance_valid(medical_stockroom_panel): medical_stockroom_panel.call("handle_api_result", operation, success, payload)
    if operation == "v96_event_register" and success and str(payload.get("event_key", "")) == "diamond_facility":
        _start_diamond_state_poll()
        return
    if operation == "v96_diamond_state":
        diamond_state_request_pending = false
        if not success:
            var diamond_error_text := str(payload.get("detail", payload))
            if is_instance_valid(player):
                player.set_meta("diamond_facility_registered", false)
                player.set_meta("diamond_bag_carrier", false)
            if diamond_error_text.contains("الفريق غير مكتمل") or diamond_error_text.contains("يجب أن يتكون الفريق"):
                if is_instance_valid(diamond_state_poll_timer): diamond_state_poll_timer.stop()
            elif diamond_error_text.contains("تسجيل الحالة يفتح"):
                if is_instance_valid(diamond_state_poll_timer): diamond_state_poll_timer.stop()
            _set_status("تعذر تحديث حالة منشأة الألماس: " + diamond_error_text)
            return
        var bag_data: Variant = payload.get("bag", {})
        var facility_data: Dictionary = payload.get("facility", {})
        if is_instance_valid(world_expansion) and bag_data is Dictionary:
            world_expansion.call("set_diamond_facility_state", facility_data, bag_data)
        if is_instance_valid(player) and bag_data is Dictionary:
            player.set_meta("diamond_facility_registered", true)
            player.set_meta("diamond_bag_carrier",
                int(bag_data.get("carrier_account_id", 0)) == int(ApiClient.current_account_id)
                and str(bag_data.get("status", "")) == "carried")
        var bag_status := str(bag_data.get("status", ""))
        if bag_status == "delivered" and is_instance_valid(diamond_state_poll_timer):
            diamond_state_poll_timer.stop()
            if is_instance_valid(player):
                player.set_meta("diamond_facility_registered", false)
                player.set_meta("diamond_bag_carrier", false)
        _set_status("منشأة الألماس • %s • الإنذار %d/3 • الحقيبة: %s" % [
            str(facility_data.get("phase", "غير معروفة")),
            int(facility_data.get("alarm_level", 0)),
            str(bag_data.get("status", "غير معروفة"))
        ])
        return
    if operation == "v96_diamond_interact":
        if not success:
            _set_status("رفض الخادم تفاعل منشأة الألماس: " + str(payload.get("detail", payload)))
            return
        if not bool(payload.get("success", true)):
            _set_status(str(payload.get("notice_ar", "تعذر إكمال التفاعل.")))
        elif payload.has("vault_code"):
            _set_status("رمز الخزنة السري لفريقك: %s • لا تشاركه إلا عبر قناة العصابة الآمنة." % str(payload.get("vault_code", "")))
        else:
            _set_status(str(payload.get("notice_ar", "تم اعتماد التفاعل.")))
        ApiClient.fetch_v96_diamond_state()
        return
    if operation == "v96_diamond_alert":
        if success:
            if not bool(payload.get("throttled", false)):
                _set_status("إنذار منشأة الألماس %d/3 • %s" % [
                    int(payload.get("alarm_level", 0)),
                    str(payload.get("notice_ar", "تم رصد حركة."))
                ])
                ApiClient.fetch_v96_diamond_state()
        return
    if not success:
        if operation == "nearby_players":
            pending_quick_action = ""
            _set_status("تعذر تحميل اللاعبين القريبين: " + str(payload.get("detail", payload)))
            return
        if operation == "v73_gang_hq_enter":
            if is_instance_valid(world_expansion): world_expansion.call("finish_gang_hq_entry")
            _set_status("لا يمكنك دخول مقر العصابة: " + str(payload.get("detail", "تحقق من عضويتك واتصالك")))
            return
        if operation == "v85_gang_hq_heartbeat":
            # The API client clears the invalid lease token on heartbeat failure.
            # Eject locally as well so a revoked member cannot remain inside a private room.
            if is_instance_valid(world_expansion) and world_expansion.has_method("handle_gang_hq_session_lost"):
                world_expansion.call("handle_gang_hq_session_lost")
            _set_status("انتهت صلاحية جلسة مقر العصابة أو تم سحب العضوية. أُعيدت شخصيتك إلى المدخل.")
            return
        if operation == "v51_activity_board":
            _set_activity_board_status("تعذر تحميل لوحة الأنشطة: " + str(payload.get("detail", payload)))
        if operation == "faction_membership":
            GameCore.profile.police_on_duty = false
            _refresh_player_uniform()
        if operation == "v27_faction_roster" and pending_faction_command_panel:
            pending_faction_command_panel = false
            _set_status("تعذر تحميل قائمة أعضاء الفصيل: " + str(payload.get("detail", "خطأ اتصال")))
            return
        if operation == "v40_faction_appoint":
            _set_status("رفض الخادم التعيين: " + str(payload.get("detail", "تحقق من الرتبة والوحدة وصلاحيتك")))
            return
        if operation == "challenge_checkpoint":
            if pending_challenge_checkpoint > 0:
                challenge_course.confirm_checkpoint(pending_challenge_checkpoint, false)
                pending_challenge_checkpoint = 0
            _set_challenge_status("رفض الخادم نقطة التحقق: " + str(payload.get("detail", "أعد المحاولة")))
            return
        if operation == "challenge_start":
            ApiClient.active_challenge_run_id = 0
            _set_challenge_status("تعذر بدء السباق: " + str(payload.get("detail", "تحقق من التسجيل")))
            return
        if operation == "v290_interior_enter":
            pending_authoritative_interior_entry = false
            pending_landmark.clear()
            _set_status("رفض الخادم انتقال الدخول: " + str(payload.get("detail", "تعذر إنشاء جلسة المبنى المشتركة")))
            return
        if operation == "v290_interior_exit":
            pending_authoritative_interior_exit = false
            _set_status("تعذر تثبيت الخروج الخادمي: " + str(payload.get("detail", "ابقَ داخل المبنى وأعد المحاولة")))
            return
        if operation == "v290_interior_floor":
            pending_authoritative_floor_move.clear()
            _set_status("رفض الخادم انتقال المصعد: " + str(payload.get("detail", "تحقق من صلاحية الطابق")))
            return
        if operation == "v27_faction_room_access":
            if not pending_hq_action.is_empty():
                pending_hq_action = ""
                pending_hq_faction_id = ""
                pending_hq_floor = -1
                pending_hq_room_id = ""
                _set_status("رفض الخادم صلاحية غرفة الفصيل: " + str(payload.get("detail", "تعذر التحقق")))
                return
            pending_landmark.clear()
            pending_landmark_access = false
            _set_status("رفض الخادم دخول المبنى: " + str(payload.get("detail", "تعذر التحقق من صلاحية الدخول")))
            return
        if operation == "v24_loadout":
            pending_combat_weapon_id = ""
        _online_feedback("فشل " + operation + ": " + str(payload.get("detail", payload)))
        return
    match operation:
        "v24_fire":
            _set_status("إصابة مسجلة: ضرر %d | صحة الهدف %d | الدرع امتص %d" % [
                int(payload.get("damage", 0)), int(payload.get("target_health", 0)),
                int(payload.get("armor_absorbed", 0))
            ])
        "v24_loadout":
            if not pending_combat_weapon_id.is_empty():
                combat_selected_weapon_id = pending_combat_weapon_id
                pending_combat_weapon_id = ""
            _set_status("السلاح المجهز: %s | المخزن %d | الاحتياطي %d" % [
                str(payload.get("weapon_id", combat_selected_weapon_id)),
                int(payload.get("ammo", 0)), int(payload.get("reserve_ammo", 0))
            ])
        "v24_reload":
            _set_status("اكتمل التلقيم: %d / %d طلقة" % [
                int(payload.get("ammo", 0)), int(payload.get("reserve_ammo", 0))
            ])
        "v24_armor_equip":
            _set_status("تم تجهيز %s: حماية %d%% | متانة %d%% | المصدر: %s" % [
                str(payload.get("item_id", "الدرع")), int(payload.get("protection_percent", 0)),
                int(payload.get("durability", 0)),
                "شخصي" if str(payload.get("source_kind", payload.get("source", ""))) == "personal" else "عهدة الفصيل"
            ])
        "v24_armor_status":
            var armor_state: Dictionary = payload.get("armor", {}) if payload.get("armor", {}) is Dictionary else {}
            if bool(payload.get("equipped", false)) and not armor_state.is_empty():
                _set_status("درع مجهز: %s | حماية %d%% | متانة %d%% | %s" % [
                    str(armor_state.get("item_id", "—")), int(armor_state.get("protection_percent", 0)),
                    int(armor_state.get("durability", 0)),
                    "شخصي" if str(armor_state.get("source_kind", "")) == "personal" else "فصيل"
                ])
            else:
                _set_status("لا يوجد درع مجهز حالياً.")
        "v24_armor_unequip":
            _set_status("تم نزع الدرع. حالة الإرجاع للمخزون: " + (
                "نعم" if bool(payload.get("returned_to_inventory", false)) else "لا — انتهت عهدة الفصيل أو لم يعد المصدر صالحاً."
            ))
        "nearby_players":
            _show_nearby_quick_action_picker(payload)
        "rp_documents_request":
            _online_feedback("تم إرسال طلب الوثيقة المحددة؛ لا تُعرض بيانات اللاعب إلا بعد موافقته.")
        "rp_documents_pending":
            _show_rp_document_requests(payload)
        "rp_documents_respond":
            if payload.has("documents"):
                _show_rp_document_card(payload.get("documents", {}))
            else:
                _online_feedback("تم تسجيل ردك على طلب الوثائق.")
        "rp_faction_invite":
            _online_feedback("تم إرسال دعوة الفصيل، وتنتظر قبول اللاعب.")
        "rp_gang_profile":
            if bool(payload.get("member", false)):
                var gang_public_rank := int(payload.get("rank", 10))
                GameCore.profile.faction = "Gang"
                GameCore.profile.faction_id = "gang"
                GameCore.profile.faction_rank = gang_public_rank
                GameCore.profile.faction_on_duty = true
                PermissionManager.apply_server_profile({"faction_id":"gang","rank":gang_public_rank})
            elif PermissionManager.profile != null and str(PermissionManager.profile.get("faction_id")) == "gang":
                GameCore.profile.faction = "Civilian"
                GameCore.profile.faction_id = "civilian"
                GameCore.profile.faction_rank = 1
                GameCore.profile.faction_on_duty = false
                PermissionManager.apply_server_profile({"faction_id":"civilian","rank":1})
            _refresh_player_uniform()
        "rp_gang_invite":
            _online_feedback("تم إرسال دعوة العصابة، وتنتظر موافقة اللاعب.")
        "rp_gang_invites_pending":
            _show_rp_gang_invites(payload)
        "rp_gang_invite_respond":
            _online_feedback("تم تسجيل رد دعوة العصابة.")
            ApiClient.fetch_rp_gang_profile()
        "rp_gang_threat":
            _online_feedback("وصل إشعار التهديد إلى اللاعب المستهدف لمدة أربع ثوانٍ.")
        "rp_faction_invites_pending":
            _show_rp_faction_invites(payload)
        "rp_faction_invite_respond":
            _online_feedback("تم تسجيل رد الدعوة وتحديث عضوية الفصيل.")
            ApiClient.fetch_faction_membership()
        "rp_medical_sale":
            _online_feedback("تم إرسال عرض بيع المستلزمات الطبية، وينتظر موافقة المشتري.")
        "rp_medical_sales_pending":
            _show_rp_medical_sales(payload)
        "rp_medical_sale_respond":
            _online_feedback("تمت معالجة عرض البيع وتحديث المخزون والمحفظة.")
        "v73_gang_hq_enter":
            var destination: Dictionary = payload.get("destination", {}) if payload.get("destination", {}) is Dictionary else {}
            var hq_no := int(destination.get("hq_no", 0))
            var room_no := int(destination.get("room_no", 0))
            var room_spawn := Vector3.ZERO
            if is_instance_valid(world_expansion) and world_expansion.has_method("get_gang_room_spawn"):
                room_spawn = world_expansion.call("get_gang_room_spawn", hq_no, room_no)
            if hq_no < 1 or hq_no > 6 or room_no < 1 or room_no > 6 or room_spawn == Vector3.ZERO:
                # The backend has already issued a V85 lease. If this client
                # cannot resolve the exact local room, revoke that lease now
                # instead of leaving a phantom active session until TTL expiry.
                ApiClient.exit_v85_gang_hq()
                if is_instance_valid(world_expansion): world_expansion.call("finish_gang_hq_entry")
                _set_status("تعذر تحديد غرفتك الخاصة. أُلغيت جلسة الدخول ولم يتم نقلك إلى موقع غير صالح.")
                return
            world_expansion.call("activate_gang_room", hq_no, room_no)
            player.global_position = room_spawn
            player.velocity = Vector3.ZERO
            if is_instance_valid(world_expansion): world_expansion.call("finish_gang_hq_entry")
            ApiClient.fetch_v73_gang_hq()
            _set_status("مرحباً بك في مقر عصابتك — المقر %d | الغرفة %d" % [hq_no, room_no])
            gang_hq_dashboard.call("open_hq")
        "v51_activity_board":
            _render_activity_board(payload)
        "challenge_catalog":
            var available_events: Array = payload.get("events", []) if payload.get("events", []) is Array else []
            _set_challenge_status("تم تحميل %d فعاليات من الخادم. سباقات السيارات الأربعة متاحة للاختيار." % available_events.size())
        "challenge_join":
            _set_challenge_status("تم تسجيلك في الفعالية. ادخل مركبة ثم اضغط بدء السباق.")
        "challenge_start":
            if ApiClient.active_challenge_run_id <= 0 or not challenge_course.activate_course(active_challenge_event_id):
                ApiClient.active_challenge_run_id = 0
                _set_challenge_status("تعذر تجهيز مسار السباق؛ لم تبدأ المحاولة.")
            else:
                pending_challenge_checkpoint = 0
                _set_challenge_status("بدأ السباق! اعبر البوابات بالترتيب. تمنح مكافأة خادمية لأول 3 محاولات مكتملة يومياً.")
        "challenge_checkpoint":
            if pending_challenge_checkpoint > 0:
                var accepted_checkpoint := pending_challenge_checkpoint
                pending_challenge_checkpoint = 0
                challenge_course.confirm_checkpoint(accepted_checkpoint, true)
                if str(payload.get("status", "")) == "completed":
                    var prize := int(payload.get("reward", 0))
                    var prize_text := "حصلت على %d نقداً و%d خبرة." % [prize, int(payload.get("xp_awarded", 0))] if prize > 0 else "اكتملت محاولات الجوائز اليومية؛ لا توجد جائزة نقدية إضافية اليوم."
                    _set_challenge_status("اكتمل السباق! الزمن: %d ثانية. %s" % [int(int(payload.get("elapsed_ms", 0)) / 1000), prize_text])
                else:
                    _set_challenge_status("تم اعتماد نقطة التحقق %d / 5." % accepted_checkpoint)
        "challenge_leaderboard":
            var results: Array = payload.get("results", []) if payload.get("results", []) is Array else []
            var lines: Array[String] = ["أفضل أوقات السباق — توقيت الخادم:"]
            for row in results.slice(0, 5):
                lines.append("%d. %s — %.2f ثانية" % [int(row.get("rank", 0)), str(row.get("player", "Player")), float(row.get("elapsed_ms", 0)) / 1000.0])
            _set_challenge_status("\n".join(lines) if results.size() > 0 else "لا توجد نتائج مكتملة لهذه الفعالية بعد.")
        "register", "login":
            _online_feedback("تم التحقق من الحساب. جارٍ تحميل بيانات اللاعب...")
            ApiClient.fetch_profile()
        "medical_supply_issue":
            _set_status("اعتمد الخادم صرف حقيبة إسعاف واحدة. تمت إضافتها إلى مخزونك اليومي.")
        "profile":
            var profile_data: Dictionary = payload.get("profile", {})
            for key in ["faction", "rank", "police_rank", "unit_id", "police_unit", "leadership_role", "irc_badge", "level", "xp", "cash", "bank", "job", "wanted", "jail_until", "display_name"]:
                if profile_data.has(key): GameCore.profile[key] = profile_data[key]
            if profile_data.has("display_name"):
                GameCore.profile["name"] = str(profile_data.get("display_name", GameCore.profile.get("name", "Citizen")))
            GameCore.save_local()
            if not ApiClient.access_token.is_empty():
                GameCore.profile.police_on_duty = false
            var saved_position: Array = profile_data.get("last_position", [0.0, 0.15, 8.0])
            if saved_position.size() >= 3 and is_instance_valid(player):
                player.global_position = Vector3(float(saved_position[0]), float(saved_position[1]), float(saved_position[2]))
            _online_feedback("تم تحميل الملف: " + str(profile_data.get("display_name", "")) + " | البنك: " + str(profile_data.get("bank", 0)))
            if not ApiClient.access_token.is_empty():
                ApiClient.fetch_faction_membership()
                ApiClient.fetch_v40_faction_profile()
                ApiClient.fetch_v22_job_state()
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
            var permission_faction := str(payload.get("faction", "")).to_lower() if bool(payload.get("member", false)) else "civilian"
            var permission_rank := maxi(0, int(payload.get("rank", 1)) - 1) if bool(payload.get("member", false)) else 0
            GameCore.profile["rank"] = permission_rank
            GameCore.profile["faction_rank"] = permission_rank
            PermissionManager.apply_server_profile({"faction_id":permission_faction,"rank":permission_rank})
            _refresh_player_uniform()
        "v27_faction_roster":
            if pending_faction_command_panel:
                pending_faction_command_panel = false
                _show_faction_command_panel(payload)
            else:
                _show_army_roster(payload)
        "v40_faction_appoint":
            _set_status("تم حفظ التعيين في سجل الفصيل من الخادم. جارٍ تحديث القائمة...")
            pending_faction_command_panel = true
            var updated_roster_error: Error = ApiClient.fetch_v27_faction_roster()
            if updated_roster_error != OK:
                pending_faction_command_panel = false
                _set_status("تم التعيين، لكن تعذر تحديث القائمة: " + str(updated_roster_error))
        "v40_faction_profile":
            var v40_member := bool(payload.get("member", false))
            if v40_member:
                var v40_faction_id := str(payload.get("faction_id", "")).to_lower()
                var v40_labels := {"police":"Police", "army":"Army", "republican_guard":"Republican Guard", "ems":"EMS"}
                GameCore.profile.faction = str(v40_labels.get(v40_faction_id, "Civilian"))
                GameCore.profile.faction_id = v40_faction_id
                GameCore.profile.faction_rank = clampi(int(payload.get("rank", 1)) - 1, 0, 13)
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
            var permission_faction_v40 := str(payload.get("faction_id", "")).to_lower() if v40_member else "civilian"
            var permission_rank_v40 := maxi(0, int(payload.get("rank", 1)) - 1) if v40_member else 0
            PermissionManager.apply_server_profile({"faction_id":permission_faction_v40,"rank":permission_rank_v40})
            if not v40_member:
                ApiClient.fetch_rp_gang_profile()
            _refresh_player_uniform()
        "faction_leave_request":
            _online_feedback("تم إرسال طلب الإجازة إلى قيادة الفصيل.")
            ApiClient.fetch_faction_leave_status()
        "faction_leave_status":
            var leave_is_active := bool(payload.get("on_leave", false))
            var leave_faction_id := str(payload.get("faction_id", GameCore.profile.get("faction_id", ""))).to_lower()
            GameCore.profile.faction_on_leave = leave_is_active
            if leave_faction_id == "police":
                GameCore.profile.police_on_leave = leave_is_active
            GameCore.profile.leave_ends_at = int(payload.get("ends_at", 0)) if leave_is_active else 0
            _refresh_player_uniform()
            _online_feedback("حالة الإجازة: " + str(payload.get("status", "لا يوجد طلب")) + (" | إجازة سارية" if leave_is_active else ""))
        "faction_leave_pending": _show_faction_leave_pending(payload)
        "faction_leave_review":
            _online_feedback("تم تسجيل قرار قيادة الفصيل بشأن الإجازة.")
            ApiClient.fetch_pending_faction_leaves()
        "transfer": _online_feedback("تم التحويل البنكي على الخادم.")
        "admin_action": _online_feedback("تم تنفيذ/تسجيل إجراء الإدارة حسب نوعه.")
        "save_position": _online_feedback("تم حفظ موقع الشخصية على الخادم.")
        "jobs": _online_feedback("قائمة الوظائف من الخادم: " + str(payload.get("items", [])))
        "start_job": _online_feedback("بدأت مهمة العمل رقم " + str(payload.get("run_id", "")) + "؛ أكملها بعد 30 ثانية على الأقل.")
        "complete_job": _online_feedback("اكتملت المهمة! مكافأتك: " + str(payload.get("reward", 0)) + " نقداً.")
        "v22_jobs":
            _show_v22_jobs(payload)
            _online_feedback("تم تحميل قائمة الوظائف المدنية من الخادم.")
        "v22_job_state":
            if ApiClient.active_v22_job_run_id > 0:
                var shift_text := "الوظيفة: %s | الوردية: %d | المرحلة التالية: %d/%d | إنجاز اليوم: %d/%d | دخل اليوم: %d WC$ | رتبة المهنة: %d (باقي %d ورديات للترقية)" % [str(payload.get("job_id", "")), ApiClient.active_v22_job_run_id, ApiClient.active_v22_job_stage + 1, int(payload.get("required_stages", 0)), int(payload.get("daily_completed", 0)), int(payload.get("daily_limit", 8)), int(payload.get("daily_earnings", 0)), int(payload.get("career_rank", 1)), int(payload.get("career_next_rank_at", 10))]
                if is_instance_valid(online_job_status_label): online_job_status_label.text = shift_text
                _online_feedback("استُعيدت ورديتك المحفوظة. " + shift_text)
            else:
                var selected_job := str(payload.get("job_id", "Unemployed"))
                var career_text := "وظيفتك الحالية: %s | ورديات اليوم: %d/%d | المتبقي: %d | دخل اليوم: %d WC$ | رتبة المهنة: %d" % [selected_job, int(payload.get("daily_completed", 0)), int(payload.get("daily_limit", 8)), int(payload.get("daily_remaining", 8)), int(payload.get("daily_earnings", 0)), int(payload.get("career_rank", 1))]
                if is_instance_valid(online_job_status_label): online_job_status_label.text = career_text
                _online_feedback("تم تحديث مسارك المهني: " + career_text)
        "v22_accept_job":
            _online_feedback("تم تسجيل الوظيفة الجديدة على الخادم.")
            ApiClient.fetch_v22_job_state()
        "v22_start_job":
            _online_feedback("بدأت وردية العمل رقم " + str(payload.get("run_id", "")) + ". نفّذ مراحلها بالتتابع.")
            ApiClient.fetch_v22_job_state()
        "v22_job_progress":
            _online_feedback("تم اعتماد المرحلة: " + str(payload.get("stage_name", "")) + " (" + str(payload.get("completed_stages", 0)) + "/" + str(payload.get("required_stages", 0)) + ").")
            ApiClient.fetch_v22_job_state()
        "v22_job_complete":
            _online_feedback("اكتملت الوردية! استلمت " + str(payload.get("reward", 0)) + " نقداً و " + str(payload.get("xp", 0)) + " خبرة.")
            ApiClient.fetch_v22_job_state()
        "v22_job_abandon":
            _online_feedback("تم إلغاء الوردية دون مكافأة.")
            ApiClient.fetch_v22_job_state()
        "faction_apply": _online_feedback("تم إرسال طلب الانضمام للفصيل للإدارة.")
        "v27_faction_duty_start":
            GameCore.profile.faction_on_duty = true
            if str(payload.get("faction_id", "")) == "police":
                GameCore.profile.police_on_duty = true
            _refresh_player_uniform()
            _online_feedback("تم تسجيل بدء دوام الفصيل على الخادم.")
            ApiClient.fetch_v27_faction_duty_status()
        "v27_faction_duty_end":
            GameCore.profile.faction_on_duty = false
            if str(payload.get("faction_id", "")) == "police":
                GameCore.profile.police_on_duty = false
            if bool(payload.get("vehicle_returned", false)):
                _clear_faction_vehicle_after_server_return()
            _refresh_player_uniform()
            _online_feedback("تم إنهاء الدوام وإرجاع العهدة والمركبة تلقائياً حسب سجلات الخادم.")
            ApiClient.fetch_v27_faction_duty_status()
        "v27_faction_duty_status":
            GameCore.profile.faction_on_duty = bool(payload.get("on_duty", false))
            if str(payload.get("faction_id", "")).to_lower() == "police":
                GameCore.profile.police_on_duty = bool(payload.get("on_duty", false))
            _refresh_player_uniform()
            _online_feedback("حالة الدوام: " + ("نشط" if bool(payload.get("on_duty", false)) else "منتهٍ") + " | مدة الحضور: " + str(int(payload.get("elapsed_seconds", 0))) + " ثانية.")
        "v27_faction_tasks": _show_police_task_board(payload)
        "v27_faction_task_claim":
            _online_feedback("تم حجز المهمة على الخادم. بعد تنفيذ RP سجّل تقريرها من واجهة المهام.")
            ApiClient.fetch_v27_faction_tasks()
        "v27_faction_task_complete":
            _online_feedback("تم إرسال تقرير المهمة إلى قيادة الفصيل للمراجعة. لا تُضاف النقاط ولا تُفتح الخطوة التالية قبل الاعتماد.")
            ApiClient.fetch_v27_faction_tasks()
        "v27_faction_task_review":
            if str(payload.get("decision", "")) == "approve":
                _online_feedback("اعتمدت القيادة المهمة وأضيفت %d نقطة خدمة إلى سجل العضو." % int(payload.get("points_awarded", 0)))
            else:
                _online_feedback("رُفض التقرير وأُعيدت المهمة للعضو دون نقاط. راجع سبب الرفض.")
            ApiClient.fetch_v27_faction_tasks()
        "v27_faction_fleet": _show_police_fleet(payload)
        "v27_faction_vehicle_return":
            _clear_faction_vehicle_after_server_return()
            _online_feedback("تم تسجيل إرجاع مركبة الفصيل وإقفال عهدتها على الخادم.")
            ApiClient.fetch_v27_faction_fleet()
        "v27_faction_rank_update":
            _online_feedback("تم تحديث رتبة العضو بعد تحقق صلاحية القيادة.")
            ApiClient.fetch_v27_faction_roster()
        "v27_faction_unit_update":
            _online_feedback("تم تحديث وحدة العضو على الخادم.")
            ApiClient.fetch_v27_faction_roster()
        "v42_faction_member_promote":
            _online_feedback("تمت ترقية العضو وتسجيل القرار.")
            ApiClient.fetch_v27_faction_roster()
        "v42_faction_member_demote":
            _online_feedback("تم تخفيض رتبة العضو وتسجيل القرار.")
            ApiClient.fetch_v27_faction_roster()
        "v42_faction_member_reprimand":
            _online_feedback("تم تسجيل الإنذار الإداري.")
            ApiClient.fetch_v27_faction_roster()
        "v42_faction_member_expel":
            _online_feedback("تم فصل العضو من الفصيل وتسجيل القرار.")
            ApiClient.fetch_v27_faction_roster()
        "my_fines": _show_police_fines(payload)
        "pay_fine":
            _online_feedback("تم تسجيل تسوية المخالفة على الخادم.")
            ApiClient.fetch_my_fines()
        "dispatch_list": _show_dispatch_calls(payload)
        "dispatch_update":
            _online_feedback("تم تحديث حالة البلاغ على الخادم.")
            ApiClient.fetch_dispatch_calls(active_dispatch_service)
        "court_cases": _show_court_cases(payload)
        "court_file":
            _online_feedback("تم إنشاء ملف القضية على الخادم رقم " + str(payload.get("case_id", "")))
            ApiClient.fetch_court_cases()
        "court_evidence":
            _online_feedback("تم تسجيل الدليل وإرفاقه بسجل القضية على الخادم.")
            ApiClient.fetch_court_cases()
        "v95_army_operation_start":
            army_current_operation_id = int(payload.get("operation_id", 0))
            army_current_operation_next_stage = str(payload.get("next_stage", ""))
            _online_feedback("بدأت العملية العسكرية رقم %d. المرحلة الأولى: %s" % [army_current_operation_id, army_current_operation_next_stage])
        "v95_army_operation_join":
            _online_feedback("تم الانضمام إلى فريق العملية العسكرية على الخادم.")
            ApiClient.fetch_v95_army_operations_me()
        "v95_army_operation_stage":
            var returned_stage: Variant = payload.get("next_stage", null)
            army_current_operation_next_stage = str(returned_stage) if returned_stage != null else ""
            _online_feedback("تم اعتماد المرحلة %d من %d." % [int(payload.get("completed_stages", 0)), int(payload.get("required_stages", 0))])
        "v95_army_operation_report":
            army_current_operation_next_stage = ""
            _online_feedback("تم رفع تقرير العملية إلى قيادة الجيش للمراجعة.")
            ApiClient.fetch_v95_army_operations_me()
        "v95_army_operations_catalog":
            var army_ops: Array = payload.get("operations", [])
            var eligible_ops: Array[String] = []
            for op in army_ops:
                if bool(op.get("eligible", false)): eligible_ops.append(str(op.get("name", op.get("id", ""))))
            _online_feedback("تم تحديث كتالوج الجيش. العمليات المؤهلة: " + (str(eligible_ops) if not eligible_ops.is_empty() else "لا توجد؛ تحقق من الوحدة والدورات والرتبة."))
        "v95_army_operations_me":
            var army_rows: Array = payload.get("items", []) if payload.get("items", []) is Array else []
            var latest: Dictionary = army_rows[0] if not army_rows.is_empty() else {}
            var active_operation: Dictionary = {}
            for operation_row in army_rows:
                if str(operation_row.get("status", "")) == "active":
                    active_operation = operation_row
                    break
            if not active_operation.is_empty():
                army_current_operation_id = int(active_operation.get("id", 0))
                var cfg_stages := {"base_security":["briefing","checkpoint","perimeter_patrol","debrief"],"training_exercise":["safety_briefing","practical_drill","instructor_review"],"logistics":["load_manifest","dispatch_convoy","delivery_confirmation","return_inventory"],"search_and_rescue":["incident_briefing","search_area","assist_civilians","ems_handover"],"joint_ceremony":["command_briefing","site_sweep","joint_coordination","event_closeout"]}
                var stage_list: Array = cfg_stages.get(str(active_operation.get("mission_id", "")), [])
                var completed := int(active_operation.get("completed_stages", 0))
                army_current_operation_next_stage = str(stage_list[completed]) if completed < stage_list.size() else ""
                _online_feedback("العملية النشطة #%d: %s | المراحل %d/%d" % [army_current_operation_id, str(active_operation.get("mission_id", "")), completed, int(active_operation.get("required_stages", 0))])
            else:
                army_current_operation_id = 0
                army_current_operation_next_stage = ""
                if not latest.is_empty():
                    _online_feedback("لا توجد عملية نشطة. آخر عملية #%d: %s | الحالة %s" % [int(latest.get("id", 0)), str(latest.get("mission_id", "")), str(latest.get("status", ""))])
                else:
                    _online_feedback("لا توجد عمليات مسجلة في حسابك.")
        "v95_army_operations_pending":
            var pending_ops: Array = payload.get("items", []) if payload.get("items", []) is Array else []
            var pending_ids: Array[String] = []
            for op in pending_ops: pending_ids.append("#" + str(op.get("id", 0)) + " " + str(op.get("mission_id", "")))
            _online_feedback("عمليات بانتظار المراجعة: " + (str(pending_ids) if not pending_ids.is_empty() else "لا توجد عمليات معلقة."))
        "v95_army_operation_review":
            _online_feedback("تم تسجيل قرار القيادة للعملية #" + str(payload.get("operation_id", "")) + ": " + str(payload.get("status", "")))
            ApiClient.fetch_v95_army_operations_me()
        "v95_army_operation_cancel":
            army_current_operation_next_stage = ""
            _online_feedback("تم إلغاء العملية العسكرية #" + str(payload.get("operation_id", "")) + ".")
            ApiClient.fetch_v95_army_operations_me()
        "v23_armory": _show_army_armory(payload)
        "v23_armory_change":
            _online_feedback("تم تحديث مخزون الجيش والعهدة على الخادم.")
            ApiClient.fetch_v23_armory()
        "v23_faction_records": _show_army_records(payload)
        "v41_faction_service_points_ledger": _show_army_service_points(payload)
        "v41_faction_progression": _show_faction_progression(payload)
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
        "guard_discipline_profile": _show_guard_discipline_profile(payload)
        "guard_member_dismiss":
            _online_feedback("تم فصل العضو نهائياً ومنعه من العودة إلى الحرس الجمهوري.")
        "police_wanted": _show_guard_wanted(payload)
        "v23_police_fine": _online_feedback("تم إصدار المخالفة وتسجيلها في سجل اللاعب المالي.")
        "police_wanted_update": _online_feedback("تم تحديث مستوى المطلوبية في سجل الخادم.")
        "police_restraints": _online_feedback("تم تحديث حالة الأصفاد من الخادم.")
        "police_custody":
            _online_feedback("تم نقل اللاعب إلى منشأة التوقيف المحددة.")
            ApiClient.fetch_police_wanted()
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
            if is_instance_valid(vehicle_offer_input):
                vehicle_offer_input.text = str(payload.get("offer_id", ""))
            _online_feedback("تم إنشاء عرض البيع المباشر. ينتظر تأكيد الطرفين.")
            ApiClient.fetch_vehicle_sale_offers()
        "vehicle_sale_confirm":
            if str(payload.get("status", "")) == "completed":
                _online_feedback("اكتمل البيع ونُقلت ملكية المركبة إلى المشتري وحُوّل المبلغ للطرفين.")
                ApiClient.fetch_my_vehicles()
            else:
                _online_feedback("تم تسجيل تأكيدك. تنتظر العملية تأكيد الطرف الآخر قبل نقل الملكية.")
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
            vehicle.visible = true
            vehicle.set_physics_process(true)
            vehicle.collision_layer = _vehicle_collision_layer_before_storage
            vehicle.collision_mask = _vehicle_collision_mask_before_storage
            if is_instance_valid(vehicle_id_input): vehicle_id_input.text = str(active_server_vehicle_id)
            vehicle.global_position = Vector3(float(spawn_position.get("x", player.global_position.x + 3.0)), float(spawn_position.get("y", player.global_position.y)), float(spawn_position.get("z", player.global_position.z)))
            vehicle.rotation.y = float(spawn_position.get("heading", 0.0))
            vehicle.call("configure_vehicle", payload.get("model", {}), saved_vehicle)
            var model_id := str(saved_vehicle.get("model_id", "compact_sedan"))
            VEHICLE_VISUAL_FACTORY.apply_model(vehicle, model_id, str(saved_vehicle.get("color", "")))
            VitalsVehicleSystem.set_vehicle_snapshot(str(active_server_vehicle_id), {
                "fuel": float(saved_vehicle.get("fuel", 100.0)),
                "health": float(saved_vehicle.get("health", 1000.0)) / 10.0,
                "locked": bool(saved_vehicle.get("locked", false)),
                "engine_on": false,
                "damaged": float(saved_vehicle.get("health", 1000.0)) < 350.0
            })
            for child in vehicle.get_children():
                if child is SpotLight3D: child.visible = true
            _online_feedback("تم استدعاء المركبة " + str(saved_vehicle.get("plate", "")) + " بعهدة قيادة خادمية. أعدها إلى المرآب قبل انتهاء الجلسة.")
        "vehicle_state":
            vehicle.set("fuel_percent", float(payload.get("fuel", vehicle.get("fuel_percent"))))
            if active_server_vehicle_id > 0:
                var vehicle_snapshot: Dictionary = VitalsVehicleSystem.vehicle_states.get(str(active_server_vehicle_id), {}).duplicate(true)
                vehicle_snapshot["fuel"] = float(payload.get("fuel", vehicle_snapshot.get("fuel", 100.0)))
                VitalsVehicleSystem.set_vehicle_snapshot(str(active_server_vehicle_id), vehicle_snapshot)
        "vehicle_damage":
            vehicle.set("health_percent", float(payload.get("health", 1000)) / 10.0)
            if active_server_vehicle_id > 0:
                var damaged_snapshot: Dictionary = VitalsVehicleSystem.vehicle_states.get(str(active_server_vehicle_id), {}).duplicate(true)
                damaged_snapshot["health"] = float(payload.get("health", 1000)) / 10.0
                damaged_snapshot["damaged"] = float(damaged_snapshot["health"]) < 35.0
                VitalsVehicleSystem.set_vehicle_snapshot(str(active_server_vehicle_id), damaged_snapshot)
            _online_feedback("حُفظ ضرر التصادم على الخادم. سلامة المركبة: " + str(payload.get("health", 0)))
        "vehicle_store":
            vehicle.set("drive_enabled", false)
            vehicle.set_physics_process(false)
            vehicle.visible = false
            vehicle.collision_layer = 0
            vehicle.collision_mask = 0
            in_vehicle = false
            vehicle.remove_from_group("local_player_vehicle")
            player.collision_layer = _player_collision_layer_before_vehicle
            player.collision_mask = _player_collision_mask_before_vehicle
            if is_instance_valid(camera_pivot) and is_instance_valid(player): camera_pivot.reparent(player)
            camera_pivot.position = Vector3(0, 1.45, 0)
            camera_spring_arm.position = Vector3(0, 1.25, 0)
            player.global_position = vehicle.global_position + vehicle.global_basis.x * 2.5
            player.set_physics_process(true); player.visible = true
            for child in vehicle.get_children():
                if child is SpotLight3D: child.visible = false
            active_server_vehicle_id = 0; active_vehicle_lease_token = ""
            _online_feedback("تم حفظ المركبة وإقفالها في المرآب.")
        "vehicle_service":
            var service_snapshot: Dictionary = VitalsVehicleSystem.vehicle_states.get(str(active_server_vehicle_id), {}).duplicate(true) if active_server_vehicle_id > 0 else {}
            if payload.has("fuel"):
                if is_instance_valid(vehicle):
                    vehicle.set("fuel_percent", float(payload.get("fuel", vehicle.get("fuel_percent"))))
                service_snapshot["fuel"] = float(payload.get("fuel", service_snapshot.get("fuel", 100.0)))
            if payload.has("health"):
                if is_instance_valid(vehicle):
                    vehicle.set("health_percent", float(payload.get("health", 1000)) / 10.0)
                service_snapshot["health"] = float(payload.get("health", 1000)) / 10.0
                service_snapshot["damaged"] = float(service_snapshot["health"]) < 35.0
            if active_server_vehicle_id > 0:
                VitalsVehicleSystem.set_vehicle_snapshot(str(active_server_vehicle_id), service_snapshot)
            _online_feedback("تم تنفيذ خدمة المركبة في الموقع المصرح. التكلفة: WC$ " + str(payload.get("cost", 0)) + ".")
        "vehicle_custom": _online_feedback("تم حفظ التخصيص على الخادم بتكلفة WC$ " + str(payload.get("cost", 0)) + ".")
        "vehicle_upgrade": _online_feedback("تم تثبيت " + str(payload.get("upgrade", "")) + " للمستوى " + str(payload.get("level", 0)) + " بتكلفة WC$ " + str(payload.get("cost", 0)) + ".")
        "vehicle_insurance": _online_feedback("تم تحديث التأمين/المطالبة: " + str(payload))
        "vehicle_lock": _online_feedback("تم تحديث قفل المركبة على الخادم.")
        "v100_fleet_telemetry":
            if is_instance_valid(vehicle):
                vehicle.set("fuel_percent", float(payload.get("fuel_percent", vehicle.get("fuel_percent"))))
                vehicle.set("health_percent", float(payload.get("health", 1000)) / 10.0)
                vehicle.set("odometer_m", float(payload.get("odometer_m", vehicle.get("odometer_m"))))
            if bool(payload.get("baseline", false)) and not active_faction_lease_token.is_empty():
                var live_inspection_error: Error = ApiClient.v57_inspect_faction_vehicle_live(active_faction_lease_token)
                if live_inspection_error != OK:
                    _online_feedback("تعذر حفظ فحص استلام المركبة من القياسات الحية: " + str(live_inspection_error))
        "v100_fleet_collision":
            if is_instance_valid(vehicle):
                vehicle.set("health_percent", float(payload.get("health", 1000)) / 10.0)
        "faction_vehicle_garage": _show_faction_vehicle_garage(payload)
        "faction_vehicle_dispatch":
            active_faction_lease_token = str(payload.get("lease_token", ""))
            active_v100_faction_lease = not active_faction_lease_token.is_empty()
            var faction_model_id := str(payload.get("model_id", ""))
            if not faction_model_id.is_empty():
                vehicle.visible = true
                vehicle.set_physics_process(true)
                vehicle.collision_layer = _vehicle_collision_layer_before_storage
                vehicle.collision_mask = _vehicle_collision_mask_before_storage
                VEHICLE_VISUAL_FACTORY.apply_model(vehicle, faction_model_id)
                vehicle.call("configure_vehicle", VEHICLE_VISUAL_FACTORY.get_model_config(faction_model_id), {})
                vehicle.global_position = player.global_position + Vector3(3.0, 0.55, 0.0)
                vehicle.global_rotation.y = player.global_rotation.y
                vehicle.set("drive_enabled", false)
                if active_v100_faction_lease:
                    var baseline_error: Error = ApiClient.v100_faction_fleet_telemetry(active_faction_lease_token, vehicle.global_position, vehicle.rotation.y, 0.0)
                    if baseline_error != OK: _online_feedback("تعذر إنشاء خط أساس قياس المركبة: " + str(baseline_error))
            _online_feedback("تم تسليم " + faction_model_id + " بعهدة الفصيل. اقترب من المركبة واضغط دخول/خروج للقيادة.")
        "v27_faction_vehicle_checkout":
            active_faction_lease_token = str(payload.get("lease_token", ""))
            active_v100_faction_lease = not active_faction_lease_token.is_empty()
            vehicle_state_elapsed = 0.0
            var v27_model_id := str(payload.get("model_id", ""))
            if not v27_model_id.is_empty():
                vehicle.visible = true
                vehicle.set_physics_process(true)
                vehicle.collision_layer = _vehicle_collision_layer_before_storage
                vehicle.collision_mask = _vehicle_collision_mask_before_storage
                VEHICLE_VISUAL_FACTORY.apply_model(vehicle, v27_model_id)
                vehicle.call("configure_vehicle", VEHICLE_VISUAL_FACTORY.get_model_config(v27_model_id), {})
                vehicle.global_position = player.global_position + Vector3(3.0, 0.55, 0.0)
                vehicle.global_rotation.y = player.global_rotation.y
                vehicle.set("drive_enabled", false)
                if active_v100_faction_lease:
                    var v27_baseline_error: Error = ApiClient.v100_faction_fleet_telemetry(active_faction_lease_token, vehicle.global_position, vehicle.rotation.y, 0.0)
                    if v27_baseline_error != OK: _online_feedback("تعذر إنشاء خط أساس قياس المركبة: " + str(v27_baseline_error))
            _online_feedback("تم تسليم " + v27_model_id + " بعهدة V27 للفصيل. اقترب منها واضغط دخول/خروج.")
        "faction_vehicle_return":
            active_faction_lease_token = ""
            active_v100_faction_lease = false
            vehicle_state_elapsed = 0.0
            vehicle.set("drive_enabled", false)
            vehicle.set_physics_process(false)
            vehicle.visible = false
            vehicle.collision_layer = 0
            vehicle.collision_mask = 0
            if in_vehicle:
                in_vehicle = false
                vehicle.remove_from_group("local_player_vehicle")
                player.collision_layer = _player_collision_layer_before_vehicle
                player.collision_mask = _player_collision_mask_before_vehicle
                if is_instance_valid(camera_pivot) and is_instance_valid(player): camera_pivot.reparent(player)
                camera_pivot.position = Vector3(0, 1.45, 0)
                camera_spring_arm.position = Vector3(0, 1.25, 0)
                player.global_position = vehicle.global_position + vehicle.global_basis.x * 2.5
                player.visible = true
                player.set_physics_process(true)
            _online_feedback("تم تسجيل إعادة مركبة الفصيل وإلغاء عهدتها.")
        "property_buy": _online_feedback("تم شراء العقار وتسجيل ملكيته.")
        "accept_job": _online_feedback("تم تسجيل الوظيفة على الخادم.")
        "support_ticket": _online_feedback("تم فتح تذكرة دعم رقم " + str(payload.get("id", "")))
        "chat_send", "chat_fetch":
            pass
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
                var target_position: Vector3 = target.get("pos", Vector3.ZERO)
                if player.global_position.distance_to(target_position) > 15.0:
                    pending_landmark.clear()
                    _set_status("انتهت صلاحية طلب الدخول لأنك ابتعدت عن المدخل.")
                    return
                var authoritative_id := _authoritative_interior_id_for_role(str(target.get("role", "")))
                if not authoritative_id.is_empty() and not ApiClient.access_token.is_empty():
                    if pending_authoritative_interior_entry:
                        _set_status("جارٍ إنشاء جلسة المبنى المشتركة...")
                        return
                    var enter_error: Error = ApiClient.enter_v290_interior(authoritative_id)
                    if enter_error != OK:
                        pending_landmark.clear()
                        _set_status("تعذر إرسال انتقال المبنى الخادمي: " + str(enter_error))
                    else:
                        pending_authoritative_interior_entry = true
                        _set_status("تم التحقق من الباب. جارٍ إنشاء نسخة المبنى المشتركة على الخادم...")
                    return
                pending_landmark.clear()
                _enter_interior(str(target.get("name", "المبنى")), str(target.get("role", "")), target_position)
                _set_remote_visibility_for_active_interior()
                _set_status("تم التحقق من صلاحية الدخول: " + str(payload.get("reason", "authorized")))
            else:
                pending_landmark.clear()
                _set_status("لا تملك صلاحية دخول هذا المكان: " + str(payload.get("reason", "denied")))
        "v290_interior_enter":
            pending_authoritative_interior_entry = false
            if bool(payload.get("success", false)) and not pending_landmark.is_empty():
                var target: Dictionary = pending_landmark.duplicate(true)
                pending_landmark.clear()
                _enter_interior(str(target.get("name", "المبنى")), str(target.get("role", "")), target.get("pos", Vector3.ZERO))
                active_interior_floor = int(payload.get("interior_floor", 0))
                var authoritative_position: Dictionary = payload.get("position", {})
                if authoritative_position.has("x") and authoritative_position.has("y") and authoritative_position.has("z"):
                    player.global_position = Vector3(float(authoritative_position.x), float(authoritative_position.y), float(authoritative_position.z))
                _set_remote_visibility_for_active_interior()
                _set_status("تم الدخول إلى نسخة المبنى المشتركة على الخادم.")
            else:
                pending_landmark.clear()
                _set_status("رفض الخادم تثبيت الدخول إلى المبنى.")
        "v290_interior_exit":
            pending_authoritative_interior_exit = false
            if bool(payload.get("success", false)):
                var return_position: Dictionary = payload.get("position", {})
                if return_position.has("x") and return_position.has("y") and return_position.has("z"):
                    _apply_local_interior_exit(Vector3(float(return_position.x), float(return_position.y), float(return_position.z)), true)
                else:
                    _set_status("وصل تأكيد الخروج دون موضع عودة صالح؛ أعد المحاولة.")
            else:
                _set_status("لم يعتمد الخادم الخروج من المبنى.")
        "v290_interior_floor":
            if bool(payload.get("success", false)) and not pending_authoritative_floor_move.is_empty():
                var floor_move: Dictionary = pending_authoritative_floor_move.duplicate(true)
                pending_authoritative_floor_move.clear()
                match str(floor_move.get("action", "")):
                    "floor": _move_to_police_hq_floor(int(floor_move.get("floor_index", 0)))
                    "army_elevator": _move_to_army_hq_floor(int(floor_move.get("floor_index", 0)))
                    "guard_elevator": _move_to_guard_hq_floor(int(floor_move.get("floor_index", 0)))
                    "hospital_elevator": _move_to_hospital_floor(int(floor_move.get("floor_index", 0)))
                active_interior_floor = int(payload.get("floor_index", floor_move.get("floor_index", 0)))
                var floor_position: Dictionary = payload.get("position", {})
                if floor_position.has("x") and floor_position.has("y") and floor_position.has("z"):
                    player.global_position = Vector3(float(floor_position.x), float(floor_position.y), float(floor_position.z))
                _set_remote_visibility_for_active_interior()
                _set_status("تمت مزامنة الطابق مع خادم المبنى واللاعبين الموجودين داخله.")
            else:
                pending_authoritative_floor_move.clear()
                _set_status("تعذر تأكيد انتقال المصعد على الخادم.")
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

func _on_vitals_vehicle_action_requested(vehicle_id: String, action: String, _value: Variant) -> void:
    if action in ["repair", "refuel"]:
        if vehicle_id.to_int() != active_server_vehicle_id or active_server_vehicle_id <= 0 or active_vehicle_lease_token.length() < 32:
            VitalsVehicleSystem.reject_pending_vehicle_action(vehicle_id, "يلزم قيادة مركبتك بعقد خادمي نشط لتنفيذ الخدمة.")
            return
        if not in_vehicle or not is_instance_valid(vehicle):
            VitalsVehicleSystem.reject_pending_vehicle_action(vehicle_id, "اجلس في المركبة وأوقفها عند مرفق الخدمة.")
            return
        var service_kind := "repair" if action == "repair" else "fuel"
        var station_id := get_nearby_vehicle_service_station_id(service_kind)
        if station_id.is_empty():
            VitalsVehicleSystem.reject_pending_vehicle_action(
                vehicle_id,
                "اقترب بالمركبة من مضخة الوقود أو كراج التصليح الصحيح في محطة وايز.",
            )
            return
        var service_error := ApiClient.service_owned_vehicle(
            active_server_vehicle_id, action, station_id, active_vehicle_lease_token
        )
        if service_error != OK:
            VitalsVehicleSystem.reject_pending_vehicle_action(vehicle_id, "تعذر إرسال الخدمة إلى الخادم: " + error_string(service_error))
            return
        _set_status("أُرسل طلب الخدمة إلى " + station_id + "؛ يتحقق الخادم من المركبة وموقع المضخة/الكراج.")
        return
    if action not in ["engine_start", "engine_stop"]:
        return
    if vehicle_id.to_int() != active_server_vehicle_id or active_server_vehicle_id <= 0 or active_vehicle_lease_token.is_empty():
        VitalsVehicleSystem.vehicle_action_rejected.emit(vehicle_id, "يلزم امتلاك عهدة قيادة خادمية نشطة.")
        return
    if not in_vehicle:
        VitalsVehicleSystem.vehicle_action_rejected.emit(vehicle_id, "اجلس في مقعد السائق قبل تشغيل المحرك أو إطفائه.")
        return
    var should_run := action == "engine_start"
    vehicle.set("drive_enabled", should_run)
    if not should_run:
        vehicle.set("drive_input", Vector2.ZERO)
    var engine_state: Dictionary = VitalsVehicleSystem.vehicle_states.get(vehicle_id, {}).duplicate(true)
    engine_state["engine_on"] = should_run
    VitalsVehicleSystem.set_vehicle_snapshot(vehicle_id, engine_state)
    _set_status("تم تشغيل المحرك." if should_run else "تم إطفاء المحرك.")

func _on_vehicle_collision_damage(amount: int, _remaining_health: float, impact_speed: float) -> void:
    if active_v100_faction_lease and not active_faction_lease_token.is_empty():
        var faction_error: Error = ApiClient.v100_faction_fleet_collision(active_faction_lease_token, amount, impact_speed)
        if faction_error != OK:
            _online_feedback("تعذر مزامنة ضرر مركبة الفصيل: " + str(faction_error))
        return
    if active_server_vehicle_id <= 0 or active_vehicle_lease_token.is_empty():
        return
    var err: Error = ApiClient.report_vehicle_damage(active_server_vehicle_id, active_vehicle_lease_token, amount, impact_speed)
    if err != OK:
        _online_feedback("تعذر مزامنة ضرر التصادم حالياً: " + str(err))

func _show_v22_jobs(payload: Dictionary) -> void:
    if not is_instance_valid(online_jobs_container):
        return
    for child in online_jobs_container.get_children():
        child.queue_free()
    var items: Array = payload.get("items", []) if payload.get("items", []) is Array else []
    if items.is_empty():
        var empty_label := Label.new()
        empty_label.text = "لا توجد وظائف متاحة من الخادم حالياً."
        online_jobs_container.add_child(empty_label)
        return
    if ApiClient.active_v22_job_run_id > 0:
        var active_shift_notice := Label.new()
        active_shift_notice.text = "لديك وردية نشطة. أكملها أو ألغها قبل اختيار مهنة أخرى."
        active_shift_notice.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        online_jobs_container.add_child(active_shift_notice)
        var abandon_button := Button.new()
        abandon_button.text = "إلغاء الوردية النشطة دون مكافأة"
        abandon_button.pressed.connect(func():
            var abandon_error: Error = ApiClient.abandon_v22_job(ApiClient.active_v22_job_run_id)
            if abandon_error != OK: _online_feedback("تعذر إلغاء الوردية: " + str(abandon_error))
        )
        online_jobs_container.add_child(abandon_button)
    var player_level := int(GameCore.profile.get("level", 1))
    for item in items:
        if not item is Dictionary:
            continue
        var job_id := str(item.get("id", ""))
        if job_id.is_empty():
            continue
        var job_name := str(item.get("name", job_id))
        var min_level := int(item.get("min_level", 1))
        var pay_min := int(item.get("pay_min", 0))
        var pay_max := int(item.get("pay_max", 0))
        var route := str(item.get("route", ""))
        var location := str(item.get("location", ""))
        var stages: Array = item.get("stages", []) if item.get("stages", []) is Array else []
        var stage_text := ""
        for stage_name in stages:
            if not stage_text.is_empty():
                stage_text += " • "
            stage_text += str(stage_name)
        var card := VBoxContainer.new()
        card.add_theme_constant_override("separation", 2)
        var details := Label.new()
        details.text = "%s\nالأجر: %d–%d | المستوى المطلوب: %d\nالمقر: %s\nالمسار: %s\nالمراحل: %s" % [job_name, pay_min, pay_max, min_level, location, route, stage_text]
        details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        card.add_child(details)
        var choose_button := Button.new()
        choose_button.text = "أكمل ورديتك الحالية" if ApiClient.active_v22_job_run_id > 0 else "اختيار " + job_name
        choose_button.disabled = player_level < min_level or ApiClient.active_v22_job_run_id > 0
        choose_button.pressed.connect(_on_v22_job_selected.bind(job_id))
        card.add_child(choose_button)
        online_jobs_container.add_child(card)

func _on_v22_job_selected(job_id: String) -> void:
    var err: Error = ApiClient.accept_v22_job(job_id)
    if err != OK:
        _online_feedback("تعذر اختيار الوظيفة؛ تحقق من المستوى والاتصال.")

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
        "law_enforcement":
            if is_instance_valid(law_enforcement_dashboard):
                law_enforcement_dashboard.toggle_panel()
        "activity_board":
            if is_instance_valid(activity_board_panel):
                activity_board_panel.visible = not activity_board_panel.visible
                if activity_board_panel.visible:
                    var board_error: Error = ApiClient.v51_activity_board()
                    if board_error != OK:
                        _set_activity_board_status("تعذر إرسال طلب لوحة الأنشطة: " + str(board_error))
        "emotes": _show_emote_window()
        "profile":
            GameCore.profile.last_spawn = [player.global_position.x, player.global_position.y, player.global_position.z]
            var saved := GameCore.save_local()
            _set_status("الملف: " + str(GameCore.profile.name) + " | نقد: " + str(GameCore.profile.cash) + " | البنك: " + str(GameCore.profile.bank) + (" | تم الحفظ" if saved else " | تعذر الحفظ"))
        "map": _set_status("خريطة المدية: وسط المدينة ومعارض السيارات العادية والفاخرة والرياضية والأسطورية والدراجات، سوق المستعمل والمزاد، المطاعم والمسرح ومركز الاستثمار؛ الحي الراقي والمدينة القديمة والردهة ومقر العصابة، الميناء والمطار والصحراء والحي الشمالي.")
        "jobs":
            _set_status("الوظائف المحلية: توصيل، تاكسي، ميكانيكي متنقل، نقل وشحن ومزارع. سباقات السيارات متاحة من قائمة التحديات.")
        "car_racing":
            if is_instance_valid(challenge_panel):
                challenge_panel.visible = not challenge_panel.visible
                if challenge_panel.visible and ApiClient.access_token.is_empty():
                    _set_challenge_status("سجّل الدخول أولاً للتسجيل وبدء سباق معتمد من الخادم.")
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

func _on_live_event_waypoint_requested(active: bool, target: Vector3, caption: String) -> void:
    _clear_live_event_waypoint()
    if not active:
        return
    live_event_waypoint = Node3D.new()
    live_event_waypoint.name = "ActiveLiveEventWaypoint"
    live_event_waypoint.position = Vector3(target.x, 0.12, target.z)
    add_child(live_event_waypoint)

    var ring_mesh := TorusMesh.new()
    ring_mesh.inner_radius = 1.65
    ring_mesh.outer_radius = 2.15
    ring_mesh.rings = 36
    ring_mesh.ring_segments = 16
    var ring := MeshInstance3D.new()
    ring.name = "LiveEventGoldRing"
    ring.mesh = ring_mesh
    var ring_material := StandardMaterial3D.new()
    ring_material.albedo_color = Color("#D4AF37")
    ring_material.emission_enabled = true
    ring_material.emission = Color("#D4AF37")
    ring_material.emission_energy_multiplier = 2.6
    ring.material_override = ring_material
    live_event_waypoint.add_child(ring)

    var beacon := OmniLight3D.new()
    beacon.name = "LiveEventBeacon"
    beacon.position.y = 2.8
    beacon.light_color = Color("#E9D9A6")
    beacon.light_energy = 1.35
    beacon.omni_range = 10.0
    live_event_waypoint.add_child(beacon)

    var text_label := Label3D.new()
    text_label.name = "LiveEventDestinationLabel"
    text_label.text = caption
    text_label.position.y = 3.5
    text_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    text_label.font_size = 52
    text_label.outline_size = 9
    text_label.modulate = Color("#FFF1C4")
    live_event_waypoint.add_child(text_label)

func _clear_live_event_waypoint() -> void:
    if is_instance_valid(live_event_waypoint):
        live_event_waypoint.queue_free()
    live_event_waypoint = null

func _on_contract_accepted(_contract_id: String) -> void:
    var active: Dictionary = ContractSystem.active_contract
    if active.is_empty():
        return
    _set_contract_waypoint(
        Vector3(float(active.get("target_x", 0.0)), 0.0, float(active.get("target_z", 0.0))),
        str(active.get("destination", "نقطة التسليم"))
    )

func _on_contract_completed(_contract_id: String, _reward_cash: int, _reward_xp: int) -> void:
    _clear_contract_waypoint()

func _on_contract_failed(_contract_id: String, _reason: String) -> void:
    _clear_contract_waypoint()

func _set_contract_waypoint(target: Vector3, caption: String) -> void:
    _clear_contract_waypoint()
    contract_waypoint = Node3D.new()
    contract_waypoint.name = "ActiveContractWaypoint"
    contract_waypoint.position = Vector3(target.x, 0.12, target.z)
    add_child(contract_waypoint)
    var ring_mesh := TorusMesh.new()
    ring_mesh.inner_radius = 1.7
    ring_mesh.outer_radius = 2.15
    ring_mesh.rings = 32
    ring_mesh.ring_segments = 12
    var ring := MeshInstance3D.new()
    ring.name = "GlowingDestinationRing"
    ring.mesh = ring_mesh
    var ring_material := StandardMaterial3D.new()
    ring_material.albedo_color = Color(0.08, 0.72, 0.95, 0.9)
    ring_material.emission_enabled = true
    ring_material.emission = Color(0.04, 0.48, 0.9)
    ring_material.emission_energy_multiplier = 2.2
    ring_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    ring.material_override = ring_material
    contract_waypoint.add_child(ring)
    var beacon := OmniLight3D.new()
    beacon.name = "DestinationBeacon"
    beacon.position.y = 2.2
    beacon.light_color = Color(0.12, 0.62, 0.95)
    beacon.light_energy = 1.1
    beacon.omni_range = 8.0
    contract_waypoint.add_child(beacon)
    var text_label := Label3D.new()
    text_label.name = "DestinationLabel"
    text_label.text = caption
    text_label.position.y = 3.0
    text_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    text_label.font_size = 48
    text_label.outline_size = 8
    text_label.modulate = Color(0.82, 0.95, 1.0)
    contract_waypoint.add_child(text_label)

func _clear_contract_waypoint() -> void:
    if is_instance_valid(contract_waypoint):
        contract_waypoint.queue_free()
    contract_waypoint = null

func _start_local_job(job_id: String, job_name: String, target: Vector3, target_name: String) -> void:
    if not ApiClient.access_token.is_empty():
        _set_status("الوظائف المحلية متاحة دون اتصال فقط. استخدم لوحة العقود للمهام ذات المكافآت المعتمدة من الخادم.")
        return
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
    touch_settings.camera_speed_effect = bool(config.get_value("camera", "speed_effect", true))
    touch_settings.shadows = bool(config.get_value("graphics", "shadows", true))
    touch_settings.weather_effects = bool(config.get_value("graphics", "weather_effects", true))
    touch_settings.low_end_mode = bool(config.get_value("graphics", "low_end_mode", false))
    touch_settings.graphics_profile = str(config.get_value("graphics", "profile", "custom"))
    if not ["performance", "balanced", "quality", "custom"].has(touch_settings.graphics_profile):
        touch_settings.graphics_profile = "custom"
    var positions: Dictionary = {}
    for action in ["forward","back","left","right","run","jump","interact","brake","handbrake","lights"]:
        if config.has_section_key("positions", action):
            var value: Variant = config.get_value("positions", action)
            if value is Array and value.size() == 2:
                positions[action] = Vector2(float(value[0]), float(value[1]))
    touch_settings.positions = positions

func _show_touch_settings() -> void:
    var dialog := AcceptDialog.new()
    dialog.title = "إعدادات التحكم والرسوم"
    dialog.dialog_text = "اختر مستوى الرسوم المناسب لهاتفك، ثم خصّص أزرار اللعب. تُحفظ الإعدادات على هذا الجهاز."
    var dialog_viewport_size := get_viewport().get_visible_rect().size
    var settings_width := clampf(dialog_viewport_size.x * 0.86, 220.0, 360.0)
    var settings_height := clampf(dialog_viewport_size.y * 0.60, 170.0, 420.0)
    var scroll := ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(settings_width, settings_height)
    scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
    dialog.add_child(scroll)

    var content := VBoxContainer.new()
    content.custom_minimum_size = Vector2(maxf(settings_width - 18.0, 202.0), 410.0)
    content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    content.add_theme_constant_override("separation", 7)
    scroll.add_child(content)

    var graphics_heading := Label.new()
    graphics_heading.text = "جودة الرسوم"
    graphics_heading.add_theme_font_size_override("font_size", 18)
    graphics_heading.add_theme_color_override("font_color", Color("#D4AF37"))
    content.add_child(graphics_heading)

    var graphics_profile := OptionButton.new()
    var profile_options := [["الأداء","performance"],["متوازن","balanced"],["جودة أعلى","quality"],["مخصص","custom"]]
    for option in profile_options:
        graphics_profile.add_item(option[0])
        graphics_profile.set_item_metadata(graphics_profile.item_count - 1, option[1])
    var selected_profile_index := 1
    for i in range(graphics_profile.item_count):
        if str(graphics_profile.get_item_metadata(i)) == str(touch_settings.get("graphics_profile", "balanced")):
            selected_profile_index = i
            break
    graphics_profile.select(selected_profile_index)
    content.add_child(graphics_profile)

    var profile_description := Label.new()
    profile_description.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    profile_description.add_theme_color_override("font_color", Color("#AAB3C2"))
    content.add_child(profile_description)

    var shadows_toggle := CheckButton.new()
    shadows_toggle.text = "الظلال الديناميكية"
    shadows_toggle.button_pressed = bool(touch_settings.shadows)
    content.add_child(shadows_toggle)
    var weather_toggle := CheckButton.new()
    weather_toggle.text = "مؤثرات الطقس"
    weather_toggle.button_pressed = bool(touch_settings.weather_effects)
    content.add_child(weather_toggle)
    var low_end_toggle := CheckButton.new()
    low_end_toggle.text = "وضع الجهاز الضعيف"
    low_end_toggle.button_pressed = bool(touch_settings.low_end_mode)
    content.add_child(low_end_toggle)

    var camera_effect_toggle := CheckButton.new()
    camera_effect_toggle.text = "تأثير السرعة في الكاميرا"
    camera_effect_toggle.button_pressed = bool(touch_settings.get("camera_speed_effect", true))
    content.add_child(camera_effect_toggle)

    var profile_guard := {"applying": false}
    var apply_profile_to_controls := func(index: int) -> void:
        var profile_id := str(graphics_profile.get_item_metadata(index))
        profile_guard["applying"] = true
        match profile_id:
            "performance":
                shadows_toggle.button_pressed = false
                weather_toggle.button_pressed = true
                low_end_toggle.button_pressed = true
                profile_description.text = "أداء أكثر سلاسة: ظلال أقل وجسيمات طقس مخفّضة للأجهزة محدودة الموارد."
            "balanced":
                shadows_toggle.button_pressed = true
                weather_toggle.button_pressed = true
                low_end_toggle.button_pressed = false
                profile_description.text = "توازن بين وضوح المدينة والمؤثرات وسلاسة اللعب على الهاتف."
            "quality":
                shadows_toggle.button_pressed = true
                weather_toggle.button_pressed = true
                low_end_toggle.button_pressed = false
                profile_description.text = "جودة مرئية أعلى: تفاصيل مطر وثلج وضباب أكثر كثافة مع ظلال ديناميكية."
            _:
                profile_description.text = "إعداد يدوي: غيّر الظلال والطقس ووضع الجهاز كما يناسب هاتفك."
        profile_guard["applying"] = false
    graphics_profile.item_selected.connect(apply_profile_to_controls)
    apply_profile_to_controls.call(selected_profile_index)

    for toggle in [shadows_toggle, weather_toggle, low_end_toggle]:
        toggle.toggled.connect(func(_pressed: bool):
            if not bool(profile_guard["applying"]):
                graphics_profile.select(3)
                profile_description.text = "إعداد يدوي: التغييرات الحالية ستُحفظ كما هي."
        )

    var controls_heading := Label.new()
    controls_heading.text = "تخصيص أزرار التحكم"
    controls_heading.add_theme_font_size_override("font_size", 18)
    controls_heading.add_theme_color_override("font_color", Color("#D4AF37"))
    content.add_child(controls_heading)

    var action_select := OptionButton.new()
    var actions := [["أمام","forward"],["خلف","back"],["يسار","left"],["يمين","right"],["جري","run"],["قفز","jump"],["تفاعل","interact"],["فرامل","brake"],["فرملة يد","handbrake"],["أضواء","lights"]]
    for entry in actions:
        action_select.add_item(entry[0])
        action_select.set_item_metadata(action_select.item_count - 1, entry[1])
    content.add_child(action_select)

    var size_slider := HSlider.new()
    size_slider.min_value = 0.7
    size_slider.max_value = 1.5
    size_slider.step = 0.05
    size_slider.value = float(touch_settings.scale)
    _labeled_control(content, "حجم الأزرار", size_slider)

    var alpha_slider := HSlider.new()
    alpha_slider.min_value = 0.25
    alpha_slider.max_value = 1.0
    alpha_slider.step = 0.05
    alpha_slider.value = float(touch_settings.alpha)
    _labeled_control(content, "شفافية الأزرار", alpha_slider)

    var x_slider := HSlider.new()
    x_slider.min_value = 0
    x_slider.max_value = 100
    x_slider.step = 1
    var y_slider := HSlider.new()
    y_slider.min_value = 0
    y_slider.max_value = 100
    y_slider.step = 1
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

    var save_button := Button.new()
    save_button.text = "تطبيق وحفظ"
    save_button.pressed.connect(func():
        var key := str(action_select.get_item_metadata(action_select.selected))
        var positions: Dictionary = touch_settings.get("positions", {})
        positions[key] = Vector2(x_slider.value / 100.0, y_slider.value / 100.0)
        touch_settings.positions = positions
        touch_settings.scale = size_slider.value
        touch_settings.alpha = alpha_slider.value
        touch_settings.graphics_profile = str(graphics_profile.get_item_metadata(graphics_profile.selected))
        touch_settings.shadows = shadows_toggle.button_pressed
        touch_settings.weather_effects = weather_toggle.button_pressed
        touch_settings.low_end_mode = low_end_toggle.button_pressed
        touch_settings.camera_speed_effect = camera_effect_toggle.button_pressed
        _apply_graphics_runtime()
        V26WorldService.set_preferences(true, false, weather_toggle.button_pressed, false, low_end_toggle.button_pressed)
        for button_key in touch_buttons:
            var control: Control = touch_buttons[button_key]
            control.size = control.get_meta("default_size", control.size) * size_slider.value
            control.modulate.a = alpha_slider.value
        _apply_touch_positions()
        _save_touch_settings()
        dialog.hide()
        _set_status("حُفظت إعدادات التحكم والرسوم على الجهاز.")
    )
    content.add_child(save_button)

    var reset_button := Button.new()
    reset_button.text = "إعادة الضبط للقيم الافتراضية"
    reset_button.pressed.connect(func():
        touch_settings = {"scale":1.0,"alpha":0.82,"positions":{},"shadows":true,"weather_effects":true,"low_end_mode":false,"graphics_profile":"balanced"}
        for key in touch_buttons:
            var control: Control = touch_buttons[key]
            control.size = control.get_meta("default_size", control.size)
            control.position = control.get_meta("default_position", control.position)
            control.modulate.a = 0.82
            control.remove_meta("base_scale")
        _apply_graphics_runtime()
        _save_touch_settings()
        dialog.hide()
        _set_status("أُعيدت إعدادات التحكم والرسوم إلى الوضع المتوازن.")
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
    config.set_value("graphics", "low_end_mode", touch_settings.low_end_mode)
    config.set_value("graphics", "profile", touch_settings.get("graphics_profile", "balanced"))
    config.set_value("camera", "speed_effect", touch_settings.get("camera_speed_effect", true))
    for key in touch_settings.positions:
        var p: Vector2 = touch_settings.positions[key]
        config.set_value("positions", key, [p.x, p.y])
    config.save("user://wise_city_controls_v20.cfg")

func _apply_graphics_runtime() -> void:
    var profile := str(touch_settings.get("graphics_profile", "balanced"))
    if profile == "custom":
        profile = "performance" if bool(touch_settings.get("low_end_mode", false)) else "balanced"
    if is_instance_valid(world_sun):
        world_sun.shadow_enabled = bool(touch_settings.get("shadows", true))
        var shadow_distance := 68.0
        var shadow_fade_start := 0.78
        var shadow_mode := DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
        match profile:
            "performance":
                shadow_distance = 42.0
                shadow_fade_start = 0.68
                shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
            "quality":
                shadow_distance = 92.0
                shadow_fade_start = 0.82
                shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
        world_sun.directional_shadow_max_distance = shadow_distance
        world_sun.directional_shadow_fade_start = shadow_fade_start
        world_sun.directional_shadow_mode = shadow_mode
    if is_instance_valid(weather_visuals):
        weather_visuals.call("set_graphics_profile", profile)
        weather_visuals.call("set_effects_enabled", bool(touch_settings.get("weather_effects", true)))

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
        "combat_fire":
            if pressed:
                _request_combat_fire()
        "combat_reload":
            if pressed:
                _request_combat_reload()
        "combat_weapon":
            if pressed and is_instance_valid(combat_weapon_menu):
                var viewport_size := get_viewport().get_visible_rect().size
                combat_weapon_menu.position = Vector2(maxf(8.0, viewport_size.x - 250.0), maxf(8.0, viewport_size.y - 430.0))
                combat_weapon_menu.popup()
        "armor_light":
            if pressed:
                _request_combat_armor("armor_light")
        "armor_medium":
            if pressed:
                _request_combat_armor("armor_medium")
        "armor_heavy":
            if pressed:
                _request_combat_armor("armor_heavy_100")
        "armor_status":
            if pressed:
                _request_combat_armor_status()
        "armor_unequip":
            if pressed:
                _request_combat_armor_unequip()
        "voice":
            VoiceInterviewSystem.set_world_push_to_talk(pressed)
            var voice_button: Button = touch_buttons.get("voice")
            if is_instance_valid(voice_button):
                voice_button.text = "🎙 تتحدث الآن" if pressed else "🎙 اضغط للتحدث"
                voice_button.modulate = Color(1.0, 0.82, 0.1) if pressed else Color.WHITE
        "radio":
            VoiceInterviewSystem.set_radio_push_to_talk(pressed)
            var radio_button: Button = touch_buttons.get("radio")
            if is_instance_valid(radio_button):
                radio_button.text = "📻 ترسل الآن" if pressed else "📻 اضغط للإرسال"
                radio_button.modulate = Color(1.0, 0.82, 0.1) if pressed else Color.WHITE
        "radio_panel":
            if pressed and is_instance_valid(radio_dashboard_v67):
                radio_dashboard_v67.call("_toggle_panel")
        "quick_menu":
            if pressed and is_instance_valid(rp_panel):
                rp_panel.visible = not rp_panel.visible
        "social_plus":
            if pressed and is_instance_valid(social_action_menu):
                var viewport_size := get_viewport().get_visible_rect().size
                social_action_menu.position = Vector2(maxf(8.0, viewport_size.x - 220.0), maxf(8.0, viewport_size.y - 440.0))
                social_action_menu.popup()

func _on_faction_payroll_received(amount: int, xp_amount: int) -> void:
    _set_status("تم إيداع راتب الفصيل: %d$ وإضافة %d XP إلى حسابك." % [amount, xp_amount])

func _on_world_voice_state_changed(state: String, _message: String) -> void:
    _set_voice_indicator(player, state == "talking")
    var voice_button: Button = touch_buttons.get("voice")
    if not is_instance_valid(voice_button):
        return
    match state:
        "connecting":
            voice_button.text = "🎙 جار الاتصال..."
            voice_button.modulate = Color.WHITE
        "connected":
            voice_button.text = "🎙 اضغط للتحدث"
            voice_button.modulate = Color.WHITE
        "talking":
            voice_button.text = "🎙 تتحدث الآن"
            voice_button.modulate = Color(1.0, 0.82, 0.1)
        "permission":
            voice_button.text = "🎙 اسمح بالميكروفون"
            voice_button.modulate = Color.WHITE
        "error", "unavailable":
            voice_button.text = "🎙 الصوت غير متاح"
            voice_button.modulate = Color.WHITE
        "disconnected":
            voice_button.text = "🎙 إعادة الاتصال"
            voice_button.modulate = Color.WHITE

func _on_remote_voice_speaking_changed(account_id: int, speaking: bool) -> void:
    var remote: Node3D = remote_players.get(account_id)
    if is_instance_valid(remote):
        _set_voice_indicator(remote, speaking)

func _set_voice_indicator(target: Node3D, speaking: bool) -> void:
    if not is_instance_valid(target):
        return
    var indicator := target.get_node_or_null("VoiceSpeakingIndicator") as Label3D
    if speaking and indicator == null:
        indicator = Label3D.new()
        indicator.name = "VoiceSpeakingIndicator"
        indicator.text = "● يتحدث"
        indicator.position = Vector3(0, 3.15, 0)
        indicator.billboard = BaseMaterial3D.BILLBOARD_ENABLED
        indicator.font_size = 36
        indicator.outline_size = 8
        indicator.modulate = Color(1.0, 0.82, 0.1)
        target.add_child(indicator)
    if is_instance_valid(indicator):
        indicator.visible = speaking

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
            _player_collision_layer_before_vehicle = player.collision_layer
            _player_collision_mask_before_vehicle = player.collision_mask
            player.collision_layer = 0
            player.collision_mask = 0
            vehicle.add_to_group("local_player_vehicle")
            player.visible = false
            player.set_physics_process(false)
            vehicle.set("drive_enabled", true)
            if active_server_vehicle_id > 0:
                var engine_state: Dictionary = VitalsVehicleSystem.vehicle_states.get(str(active_server_vehicle_id), {}).duplicate(true)
                engine_state["engine_on"] = true
                VitalsVehicleSystem.set_vehicle_snapshot(str(active_server_vehicle_id), engine_state)
            camera_pivot.reparent(vehicle)
            camera_pivot.position = Vector3(0, 1.2, 0)
            camera_pivot.rotation = Vector3.ZERO
            camera_spring_arm.position = Vector3(0, 0.7, 0)
            _set_status("دخلت المركبة. استخدم W/A/S/D أو أزرار الشاشة؛ أعد المركبة للمرآب لإنهاء العهدة.")
        else:
            _set_status("اقترب من المركبة ثم اضغط دخول/خروج.")
    else:
        in_vehicle = false
        vehicle.remove_from_group("local_player_vehicle")
        player.collision_layer = _player_collision_layer_before_vehicle
        player.collision_mask = _player_collision_mask_before_vehicle
        camera_pivot.reparent(player)
        camera_pivot.position = Vector3(0, 1.45, 0)
        camera_spring_arm.position = Vector3(0, 1.25, 0)
        player.global_position = vehicle.global_position + vehicle.global_basis.x * 2.5
        player.visible = true
        player.set_physics_process(true)
        vehicle.set("drive_enabled", false)
        if active_server_vehicle_id > 0:
            var engine_state: Dictionary = VitalsVehicleSystem.vehicle_states.get(str(active_server_vehicle_id), {}).duplicate(true)
            engine_state["engine_on"] = false
            VitalsVehicleSystem.set_vehicle_snapshot(str(active_server_vehicle_id), engine_state)
        _set_status("خرجت من السيارة.")

func _try_enter_landmark() -> bool:
    var landmarks := [
        {"name":"مركز الشرطة الرئيسي","pos":Vector3(-2800,0,2808),"role":"Police"},
        {"name":"مقر البلدية","pos":Vector3(0,0,-104),"role":"Government"},
        {"name":"المستشفى المركزي","pos":Vector3(0,0,-1354),"role":"Hospital"},
        {"name":"عيادة الإسعاف","pos":Vector3(180,0,-1354),"role":"EMS"},
        {"name":"مقر الحرس الجمهوري","pos":Vector3(2750,0,-4067),"role":"Republican Guard"},
        {"name":"القاعدة العسكرية الرئيسية","pos":Vector3(-2800,0,-2792),"role":"Mountain Military"},
        {"name":"مسرح جزيرة الملاهي","pos":Vector3(1420,0,3780),"role":"Theatre"}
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
    return _request_enter_landmark(str(nearest.name), str(nearest.role), nearest.pos)

func _request_enter_landmark(display_name: String, role: String, target_position: Vector3) -> bool:
    if in_vehicle:
        _set_status("أوقف المركبة في الموقف القريب ثم ادخل المبنى سيراً على الأقدام.")
        return false
    if not active_local_job_id.is_empty() and player.global_position.distance_to(active_local_job_target) <= 16.0:
        if _complete_local_job_if_ready(role):
            return true
    if delivery_active and role == "Trading Center":
        var elapsed := Time.get_unix_time_from_system() - delivery_started_at
        var reward := 450 + mini(int(elapsed), 300)
        GameCore.earn_cash(reward, "إكمال مهمة توصيل محلية")
        delivery_active = false
        _set_status("اكتملت مهمة التوصيل! مكافأة " + str(reward) + " نقدًا. الرصيد " + str(GameCore.profile.cash))
    var access := _landmark_access(role)
    var target := {"name":display_name,"role":role,"pos":target_position}
    if not access.is_empty() and not ApiClient.access_token.is_empty():
        if pending_landmark_access:
            _set_status("جارٍ التحقق من طلب الدخول السابق...")
            return true
        pending_landmark = target.duplicate(true)
        pending_landmark_access = true
        var request_error: Error = ApiClient.check_v27_faction_room_access(str(access.faction_id), str(access.room_id))
        if request_error != OK:
            pending_landmark.clear()
            pending_landmark_access = false
            _set_status("تعذر إرسال طلب التحقق من دخول المبنى: " + str(request_error))
        else:
            _set_status("جارٍ التحقق من بطاقة الدخول والرتبة على الخادم...")
        return true
    _enter_interior(display_name, role, target_position)
    return true



func _nearest_gang_territory_key() -> String:
    if not is_instance_valid(player):
        return ""
    var territories := [
        {"key":"harbor_yard","position":Vector3(-4200,0,0),"radius":120.0},
        {"key":"desert_relay","position":Vector3(0,0,-3200),"radius":120.0},
        {"key":"north_market","position":Vector3(0,0,0),"radius":120.0}
    ]
    var best_key := ""
    var best_distance := 999999.0
    for territory in territories:
        var distance := player.global_position.distance_to(territory.position)
        if distance <= float(territory.radius) and distance < best_distance:
            best_distance = distance
            best_key = str(territory.key)
    return best_key

func _setup_city_weapon_shop_zones() -> void:
    var catalog_path := "res://data/city_venues_catalog.json"
    if not FileAccess.file_exists(catalog_path):
        push_warning("[WeaponShops] Missing city venue catalog.")
        return
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(catalog_path))
    if not parsed is Dictionary:
        push_warning("[WeaponShops] Invalid city venue catalog.")
        return
    for record in parsed.get("venues", []):
        if not record is Dictionary or str(record.get("category", "")) != "weapon_shop":
            continue
        var coordinates: Array = record.get("entry_position", record.get("position", []))
        if coordinates.size() != 3:
            continue
        var venue_id := str(record.get("id", "weapon_shop"))
        var zone := InteractionZone.new()
        zone.name = "WeaponShopZone_" + venue_id
        zone.zone_id = StringName(venue_id)
        zone.zone_title = str(record.get("name_ar", "متجر الأسلحة"))
        zone.action_key = &"weapon_shop"
        zone.required_faction = ""
        zone.minimum_rank = 0
        zone.permission_key = ""
        zone.activation_payload = {
            "venue_id": venue_id,
            "venue_name": str(record.get("name_ar", "متجر الأسلحة")),
            "category": "weapon_shop"
        }
        zone.zone_color = Color("#D4AF37")
        zone.icon_text = "🔫"
        zone.detection_radius = 3.4
        zone.position = Vector3(float(coordinates[0]), float(coordinates[1]), float(coordinates[2]))
        add_child(zone)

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

func _authoritative_interior_id_for_role(role: String) -> String:
    match role:
        "Police": return "police_hq"
        "Mountain Military": return "army_hq"
        "Republican Guard": return "republican_guard_hq"
        "Winter Palace": return "republican_guard_palace"
        "Hospital": return "ems_hospital"
    return ""

func _set_remote_visibility_for_active_interior() -> void:
    for account_id in remote_players.keys():
        var remote: Node3D = remote_players.get(account_id)
        if not is_instance_valid(remote):
            continue
        var remote_interior := str(remote.get_meta("remote_interior_id", ""))
        var remote_floor := int(remote.get_meta("remote_interior_floor", -1))
        remote.visible = remote_interior == active_interior_id and (active_interior_id.is_empty() or remote_floor == active_interior_floor)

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
    if role.begins_with("Gang HQ "):
        return {"faction_id":"gang", "room_id":"crew_room"}
    return {}

func _add_interview_room_marker(local_position: Vector3, marker_color: Color) -> void:
    if not is_instance_valid(interior_root):
        return
    var marker := Node3D.new()
    marker.name = "FactionVoiceInterviewRoomMarker"
    marker.position = local_position
    interior_root.add_child(marker)
    var ring_mesh := TorusMesh.new()
    ring_mesh.inner_radius = 0.48
    ring_mesh.outer_radius = 0.62
    ring_mesh.rings = 20
    ring_mesh.ring_segments = 10
    var ring := MeshInstance3D.new()
    ring.mesh = ring_mesh
    var material := StandardMaterial3D.new()
    material.albedo_color = marker_color
    material.emission_enabled = true
    material.emission = marker_color
    material.emission_energy_multiplier = 1.5
    ring.material_override = material
    marker.add_child(ring)
    var label := Label3D.new()
    label.text = "غرفة المقابلات الصوتية"
    label.position.y = 1.8
    label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    label.font_size = 28
    label.outline_size = 6
    label.modulate = marker_color.lightened(0.45)
    marker.add_child(label)

func _interior_offset_for_role(role: String) -> Vector3:
    var offset_y := -3000.0
    match role:
        "Police": offset_y = -150.0
        "Mountain Military": offset_y = -300.0
        "Republican Guard": offset_y = -450.0
        "Hospital": offset_y = -600.0
        "Winter Palace": offset_y = -750.0
        "Apartment": offset_y = -900.0
        "BusinessStore": offset_y = active_business_base_y
        "Auction Hall", "Car Market": offset_y = -1050.0
        "Standard Dealership": offset_y = -1200.0
        "Luxury Dealership": offset_y = -1350.0
        "Motorcycle Dealership": offset_y = -1500.0
        "Sports Dealership": offset_y = -1650.0
        "Legendary Dealership": offset_y = -1800.0
        "Commercial Dealership": offset_y = -3150.0
        "Theatre": offset_y = -1950.0
        "Mosque": offset_y = -2100.0
        "Government": offset_y = -2250.0
        "Mechanic": offset_y = -2400.0
        "Taxi": offset_y = -2550.0
        "EMS": offset_y = -2700.0
        "Desert Outpost": offset_y = -2850.0
    return Vector3(0.0, offset_y, 0.0)

func _add_recruitment_marker(faction_id: String, local_position: Vector3, marker_color: Color) -> void:
    if not is_instance_valid(interior_root):
        return
    var faction_names := {
        "police": "الشرطة",
        "ems": "الإسعاف",
        "army": "الجيش",
        "republican_guard": "الحرس الجمهوري"
    }
    var faction_name := str(faction_names.get(faction_id, "الفصيل"))
    var marker := _create_city_marker(
        "FactionRecruitmentMarker_" + faction_id,
        "الانضمام إلى " + faction_name,
        "faction_recruitment",
        local_position,
        {"faction_id": faction_id},
        marker_color,
        "E",
        false,
        3.8,
        interior_root
    )
    if is_instance_valid(marker):
        marker.set("minimum_rank", 0)
        marker.add_to_group("wise_city_faction_recruitment_markers")
        var label := Label3D.new()
        label.name = "FactionRecruitmentLabel"
        label.text = "الانضمام إلى " + faction_name
        label.position.y = 2.05
        label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
        label.font_size = 28
        label.outline_size = 6
        label.modulate = marker_color.lightened(0.35)
        label.no_depth_test = true
        marker.add_child(label)

func _enter_interior(display_name: String, role: String, origin: Vector3) -> void:
    interior_origin = origin
    active_interior_name = display_name
    active_interior_role = role
    active_interior_id = _authoritative_interior_id_for_role(role)
    active_interior_floor = 0
    interior_active = true
    interior_root = Node3D.new()
    interior_root.name = "GeneratedInterior"
    add_child(interior_root)
    # A dedicated furnished interior room, generated at a remote coordinate to avoid the city geometry.
    var offset := _interior_offset_for_role(role)
    var exit_marker := _create_city_marker("InteriorExit_" + str(Time.get_ticks_msec()),
        "خروج إلى المدينة", "landmark_exit", offset + Vector3(0.0, 0.05, 7.5),
        {"return_to_city":true}, Color("#43D9FF"), "E", false, 4.2, interior_root)
    if is_instance_valid(exit_marker):
        exit_marker.add_to_group("wise_city_interior_exit_markers")
    if role in ["Police", "Mountain Military", "Republican Guard", "Hospital"]:
        var faction_garage_marker := _create_city_marker("InteriorFactionGarage_" + role.replace(" ", "_"),
            "مرآب مركبات الفصيل", "faction_garage", offset + Vector3(7.0, 0.05, -4.0),
            {"faction_role":role}, Color("#54D6A0"), "F", false, 4.2, interior_root)
        if is_instance_valid(faction_garage_marker):
            faction_garage_marker.add_to_group("wise_city_faction_garage_markers")
    if role == "Police":
        police_hq_offset = offset
        police_hq_floor = 0
        police_hq_points = POLICE_HEADQUARTERS.build(interior_root, offset)
        _add_fitted_mint_asset("interiors", "police_station_interior", offset + Vector3(-10.0, 0.05, -5.0), Vector3(5.73, 2.523, 5.1))
        _add_recruitment_marker("police", offset + Vector3(0, 4.28, 8.5), Color("#0088FF"))
        _add_interview_room_marker(offset + Vector3(-10.5, 4.3, -7.0), Color("#0088FF"))
        player.global_position = offset + Vector3(0, 0.25, 5.5)
        _set_status("مركز الشرطة الرئيسي — أربعة طوابق. اقترب من دائرة زرقاء واضغط تفاعل.")
        return
    if role == "Mountain Military":
        army_hq_offset = offset
        army_hq_floor = 0
        army_hq_points = ARMY_HEADQUARTERS.build(interior_root, offset)
        _add_recruitment_marker("army", offset + Vector3(0, 0.12, -8.0), Color("#00C853"))
        _add_interview_room_marker(offset + Vector3(-10.0, 4.1, -6.0), Color("#00C853"))
        active_interior_name = "القاعدة العسكرية الرئيسية"
        player.global_position = offset + Vector3(0, 0.25, 5.5)
        _set_status("القاعدة العسكرية الرئيسية — استخدم الدوائر الذهبية للدوام والمهام والتجهيزات.")
        return
    if role == "Republican Guard":
        guard_offset = offset
        guard_floor = 0
        active_guard_site = "hq"
        guard_points = GUARD_FACILITIES.build_headquarters(interior_root, offset)
        _add_fitted_mint_asset("interiors", "prison_cell_interior", offset + Vector3(-11.0, 0.05, -4.5), Vector3(1.86, 1.74, 2.46))
        _add_fitted_mint_asset("interiors", "prison_cell_interior", offset + Vector3(11.0, 0.05, -4.5), Vector3(3.8, 2.8, 4.0))
        _add_recruitment_marker("republican_guard", offset + Vector3(-10, 0.12, 4.6), Color("#2B303A"))
        _add_interview_room_marker(offset + Vector3(0.0, 4.1, -5.0), Color("#2B303A"))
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
        hospital_interior_offset = offset
        active_interior_name = "مستشفى وايز سيتي العام"
        _build_hospital_interior(offset)
        _add_recruitment_marker("ems", offset + Vector3(0, 0.12, -5.0), Color("#FF1744"))
        _add_interview_room_marker(offset + Vector3(14.0, 4.95, 48.0), Color("#FF1744"))
        player.global_position = offset + Vector3(0,0.25,9.5)
        _set_status("المستشفى العام — اقترب من لوحة القسم واضغط تفاعل.")
        return
    if role == "Apartment":
        _build_apartment_interior(offset)
        player.global_position = offset + Vector3(0,0.25,3.5)
        _set_status("شقتك في واحة ريزيدنس — اضغط دخول/خروج للعودة إلى المبنى.")
        return
    if role == "BusinessStore":
        _build_business_interior(offset)
        player.global_position = offset + Vector3(0,0.25,0.0)
        _set_status("المتجر المشترك — صالة الزبائن ومنطقة الموظفين محمية بصلاحيات الخادم.")
        return
    if role == "Auction Hall" or role == "Car Market":
        _build_auction_interior(offset)
        player.global_position = offset + Vector3(0,0.25,7.0)
        _set_status("سوق المركبات المستعملة — العروض والمزايدات ونقل الملكية تتم عبر الخادم.")
        return
    if role in ["Standard Dealership", "Luxury Dealership", "Motorcycle Dealership", "Sports Dealership", "Legendary Dealership", "Commercial Dealership"]:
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
        _add_fitted_mint_asset("interiors", "pub_bar_interior", offset + Vector3(0,0,-5.0), Vector3(7.64,2.968,4.36))
        _add_vinish_furniture("sofas/curved-velvet-sofa", offset + Vector3(0,0,3.0), PI, Vector3(2.8,1.0,1.2))
        for x in [-5.5,5.5]:
            _add_vinish_furniture("chairs/wingback-chair", offset + Vector3(x,0,2.4), PI, Vector3(0.95,1.1,1.0))
        _build_food_service_panel("وايز لاونج • مشروبات غير كحولية", [["water","طلب مشروب"],["sandwich","طلب وجبة خفيفة"]])
        INTERACTION_ZONE_CATALOG.make_custom_zone(interior_root, "BarStageInteraction", "المسرح والرقص", "bar_stage", Color("#FFD600"), "", 1, "", offset + Vector3(0, 0.08, 2.0), {"faction":"commerce"}, "$")
    elif role == "Trading Center":
        _interior_box("TradingMarketWall", offset + Vector3(0,2.4,-8.7), Vector3(13.0,3.0,0.16), Color(0.06,0.16,0.20))
        _interior_box("TradingTicker", offset + Vector3(0,3.65,-8.55), Vector3(10.0,0.35,0.12), Color(0.10,0.48,0.39))
        for x in [-5.0,0.0,5.0]:
            _interior_box("TradingDesk", offset + Vector3(x,0.58,0.5), Vector3(3.2,1.0,1.1), Color(0.22,0.25,0.27))
            _add_vinish_furniture("chairs/stacking-chair", offset + Vector3(x,0,2.0), PI, Vector3(0.55,0.9,0.6))
        INTERACTION_ZONE_CATALOG.make_custom_zone(interior_root, "TradingCenterInteraction", "سوق التداول والأعمال", "trading", Color("#FFD600"), "", 1, "", offset + Vector3(0, 0.08, 1.5), {"faction":"commerce"}, "$")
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
        INTERACTION_ZONE_CATALOG.make_custom_zone(interior_root, "TheatreStageInteraction", "المسرح والحركات الجماعية", "bar_stage", Color("#FFD600"), "", 1, "", offset + Vector3(0, 0.08, -4.0), {"faction":"commerce","venue":"theatre"}, "$")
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
        _add_fitted_mint_asset("interiors", "office_reception_lobby", offset + Vector3(0,0,-3.0), Vector3(4.76,3.126,3.64))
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
        _add_fitted_mint_asset("interiors", "dental_clinic_room", offset + Vector3(9.0,0.0,1.5), Vector3(3.8,4.4,4.75))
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

func _on_business_interior_transition(payload: Dictionary) -> void:
    var action := str(payload.get("action", ""))
    var position_data: Dictionary = payload.get("position", {})
    if action == "enter":
        if interior_active or not is_instance_valid(player):
            _set_status("أغلق المبنى الحالي قبل فتح المتجر.")
            return
        active_business_id = int(payload.get("business_id", 0))
        active_business_key = str(payload.get("business_key", ""))
        active_business_base_y = float(position_data.get("y", -900.0))
        _enter_interior(str(payload.get("name_ar", "متجر المدينة")), "BusinessStore", player.global_position)
        active_interior_id = str(payload.get("interior_id", ""))
        active_interior_floor = int(payload.get("interior_floor", 0))
        if is_instance_valid(business_dashboard):
            business_dashboard.set_store_interior_context(active_interior_id, active_business_id, active_interior_floor)
        if position_data.has("x") and position_data.has("y") and position_data.has("z"):
            player.global_position = Vector3(float(position_data.x), float(position_data.y), float(position_data.z))
        _set_remote_visibility_for_active_interior()
        _set_status("دخلت المتجر المشترك. الزبائن في الصالة، والمالك والموظفون النشطون يمكنهم فتح منطقة العمل.")
    elif action == "staff_area" or action == "customer_area":
        if not interior_active or active_business_id != int(payload.get("business_id", 0)):
            _set_status("المتجر الحالي لا يطابق المنطقة المطلوبة.")
            return
        active_interior_floor = int(payload.get("interior_floor", 1 if action == "staff_area" else 0))
        if is_instance_valid(business_dashboard):
            business_dashboard.set_store_interior_context(active_interior_id, active_business_id, active_interior_floor)
        if position_data.has("x") and position_data.has("y") and position_data.has("z"):
            player.global_position = Vector3(float(position_data.x), float(position_data.y), float(position_data.z))
        _set_remote_visibility_for_active_interior()
        if action == "staff_area":
            _set_status("منطقة الموظفين — صلاحيات التشغيل والملكية محفوظة على الخادم.")
        else:
            _set_status("عدت إلى صالة الزبائن — بيانات المخزون والمبيعات لا تزال خادمية.")
    elif action == "exit":
        pending_authoritative_interior_exit = false
        if position_data.has("x") and position_data.has("y") and position_data.has("z"):
            _apply_local_interior_exit(Vector3(float(position_data.x), float(position_data.y), float(position_data.z)), true)
        else:
            _set_status("وصل تأكيد الخروج دون موضع خارجي صالح؛ أعد المحاولة.")


func _add_business_asset(asset_path: String, position: Vector3, yaw: float = 0.0, scale_value: float = 1.0) -> Node3D:
    if not ResourceLoader.exists(asset_path) or not is_instance_valid(interior_root):
        return null
    var packed := load(asset_path) as PackedScene
    if packed == null:
        return null
    var node := packed.instantiate() as Node3D
    if node == null:
        return null
    node.position = position
    node.rotation.y = yaw
    node.scale = Vector3.ONE * scale_value
    interior_root.add_child(node)
    return node


func _build_business_interior(offset: Vector3) -> void:
    # Two connected levels: a customer-facing retail floor and a controlled
    # staff mezzanine. Imported CC0/attributed GLB furnishings provide real
    # silhouettes; collision geometry remains separate and lightweight.
    var retail_floor := Color("#252D34")
    var wall_color := Color("#E6E2D8")
    var trim_color := Color("#B99A58")
    _interior_box("BusinessRetailFloor", offset + Vector3(0,-0.10,0), Vector3(20,0.20,16), retail_floor)
    _interior_box("BusinessRearWall", offset + Vector3(0,1.9,-8), Vector3(20,3.8,0.22), wall_color)
    _interior_box("BusinessLeftWall", offset + Vector3(-10,1.9,0), Vector3(0.22,3.8,16), wall_color)
    _interior_box("BusinessRightWall", offset + Vector3(10,1.9,0), Vector3(0.22,3.8,16), wall_color)
    _interior_box("BusinessCeiling", offset + Vector3(0,3.9,0), Vector3(20,0.18,16), Color("#303943"))
    _interior_box("BusinessGoldFrontTrim", offset + Vector3(0,0.18,7.82), Vector3(20,0.18,0.22), trim_color)

    # The customer counter, stocked display shelves and waiting zone use real
    # imported furnishing assets instead of placeholder cubes.
    _add_business_asset("res://assets/models/generated/interiors/reception_counter_glass.glb", offset + Vector3(0,0,-4.2), PI)
    _add_business_asset("res://assets/models/generated/interiors/office_bookcase.glb", offset + Vector3(-7.2,0,-2.0), PI * 0.5, 0.92)
    _add_business_asset("res://assets/models/generated/interiors/office_bookcase.glb", offset + Vector3(7.2,0,-2.0), -PI * 0.5, 0.92)
    _add_business_asset("res://assets/models/generated/interiors/public_waiting_chair.glb", offset + Vector3(-5.4,0,4.8), 0.0, 0.92)
    _add_business_asset("res://assets/models/generated/interiors/public_waiting_chair.glb", offset + Vector3(5.4,0,4.8), 0.0, 0.92)
    _add_business_asset("res://assets/models/generated/interiors/retractable_queue_barrier.glb", offset + Vector3(-2.2,0,0.6), 0.0, 0.9)
    _add_business_asset("res://assets/models/generated/interiors/retractable_queue_barrier.glb", offset + Vector3(2.2,0,0.6), 0.0, 0.9)
    _add_business_asset("res://assets/models/generated/interiors/recessed_led_ceiling_panel.glb", offset + Vector3(-5.5,3.68,-3.5), 0.0, 1.1)
    _add_business_asset("res://assets/models/generated/interiors/recessed_led_ceiling_panel.glb", offset + Vector3(5.5,3.68,-3.5), 0.0, 1.1)
    _add_business_asset("res://assets/models/generated/interiors/interior_wall_clock.glb", offset + Vector3(0,2.9,-7.82), 0.0, 0.75)
    _add_business_asset("res://assets/models/generated/interiors/wall_split_air_conditioner.glb", offset + Vector3(7.5,3.0,-7.7), 0.0, 0.85)

    match active_business_key:
        "corner_cafe":
            _add_business_asset("res://assets/models/user_pack/costa_vista_cc0/models/props/cafe_table.glb", offset + Vector3(-4.5,0,3.0), 0.0, 0.9)
            _add_business_asset("res://assets/models/user_pack/costa_vista_cc0/models/props/cafe_table.glb", offset + Vector3(4.5,0,3.0), 0.0, 0.9)
            for x in [-6.0,-3.0,3.0,6.0]:
                _add_business_asset("res://assets/models/user_pack/costa_vista_cc0/models/props/cafe_chair.glb", offset + Vector3(x,0,4.7), PI, 0.82)
        "auto_detail":
            _interior_box("DetailServiceLaneA", offset + Vector3(-5.7,0.02,-0.7), Vector3(4.5,0.05,7.0), Color("#354B52"))
            _interior_box("DetailServiceLaneB", offset + Vector3(5.7,0.02,-0.7), Vector3(4.5,0.05,7.0), Color("#354B52"))
            _add_business_asset("res://assets/models/generated/interiors/fire_extinguisher_cabinet.glb", offset + Vector3(8.8,0,-6.8), 0.0, 0.85)
        "market_store":
            for z in [-1.0,1.5,4.0]:
                _add_business_asset("res://assets/models/generated/interiors/office_bookcase.glb", offset + Vector3(-6.5,0,z), PI * 0.5, 0.78)
                _add_business_asset("res://assets/models/generated/interiors/office_bookcase.glb", offset + Vector3(6.5,0,z), -PI * 0.5, 0.78)

    # Staff mezzanine. This is a physically separate floor and receives its
    # own authoritative floor index from V291.
    # A compact side stair visually connects the retail level to the staff mezzanine.
    for step_index in range(8):
        var step_y := 0.25 + float(step_index) * 0.48
        var step_z := 6.1 - float(step_index) * 1.15
        _interior_box("BusinessMezzanineStep_%02d" % step_index,
            offset + Vector3(-7.5,step_y,step_z), Vector3(2.0,0.28,1.15), Color("#74634A"))
    _interior_box("BusinessStairRailLeft", offset + Vector3(-8.7,2.05,1.5), Vector3(0.12,3.7,0.28), trim_color)
    _interior_box("BusinessStairRailRight", offset + Vector3(-6.3,2.05,1.5), Vector3(0.12,3.7,0.28), trim_color)
    var staff_offset := offset + Vector3(0,4.0,0)
    _interior_box("BusinessStaffFloor", staff_offset + Vector3(0,-0.10,0), Vector3(20,0.20,16), Color("#303944"))
    _interior_box("BusinessStaffRearWall", staff_offset + Vector3(0,1.9,-8), Vector3(20,3.8,0.22), wall_color)
    _interior_box("BusinessStaffLeftWall", staff_offset + Vector3(-10,1.9,0), Vector3(0.22,3.8,16), wall_color)
    _interior_box("BusinessStaffRightWall", staff_offset + Vector3(10,1.9,0), Vector3(0.22,3.8,16), wall_color)
    _interior_box("BusinessStaffCeiling", staff_offset + Vector3(0,3.9,0), Vector3(20,0.18,16), Color("#303943"))
    _add_business_asset("res://assets/models/generated/interiors/executive_office_desk.glb", staff_offset + Vector3(6.5,0,-1.0), PI, 0.95)
    _add_business_asset("res://assets/models/generated/interiors/ergonomic_office_chair.glb", staff_offset + Vector3(6.5,0,1.4), 0.0, 0.9)
    _add_business_asset("res://assets/models/generated/interiors/four_drawer_filing_cabinet.glb", staff_offset + Vector3(-6.8,0,-4.2), 0.0, 0.88)
    _add_business_asset("res://assets/models/generated/interiors/office_bookcase.glb", staff_offset + Vector3(-6.8,0,-1.0), 0.0, 0.9)
    _add_business_asset("res://assets/models/generated/interiors/staff_notice_board.glb", staff_offset + Vector3(0,1.4,-7.78), 0.0, 0.95)
    _add_business_asset("res://assets/models/generated/interiors/desktop_monitor.glb", staff_offset + Vector3(6.5,1.1,-1.2), 0.0, 0.75)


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


func _add_fitted_mint_asset(category: String, asset_name: String, pos: Vector3,
        target_size: Vector3, yaw: float = 0.0) -> Node3D:
    var path := "res://assets/models/external/cc0_" + category + "/mint/" + asset_name + ".glb"
    if not ResourceLoader.exists(path):
        push_warning("[MintCC0] Missing imported asset: " + path)
        return null
    var instance: Node3D = USER_MATERIAL_FITTER.create_fitted(path, pos, target_size, yaw)
    if is_instance_valid(instance) and is_instance_valid(interior_root):
        instance.set_meta("asset_license", "CC0 1.0 Universal")
        instance.set_meta("asset_source", "Mint")
        interior_root.add_child(instance)
        if category == "medical" or asset_name == "prison_cell_interior":
            var blocker := StaticBody3D.new()
            blocker.name = "MintMedicalCollision_" + asset_name
            blocker.position = pos
            blocker.rotation.y = yaw
            var collision := CollisionShape3D.new()
            var shape := BoxShape3D.new()
            shape.size = target_size
            collision.shape = shape
            blocker.add_child(collision)
            interior_root.add_child(blocker)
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
    INTERACTION_ZONE_CATALOG.make_custom_zone(interior_root, "AuctionInteraction", "المزاد الحي", "auction", Color("#FFD600"), "", 1, "", offset + Vector3(0, 0.08, 4.5), {"faction":"commerce"}, "$")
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
    var sale_heading := Label.new()
    sale_heading.text = "بيع مباشر بين اللاعبين • نقل ملكية آمن"
    column.add_child(sale_heading)
    var sale_vehicle_id := LineEdit.new()
    sale_vehicle_id.placeholder_text = "رقم سيارتك المخزنة في المرآب"
    sale_vehicle_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(sale_vehicle_id)
    var sale_buyer_id := LineEdit.new()
    sale_buyer_id.placeholder_text = "رقم حساب المشتري"
    sale_buyer_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(sale_buyer_id)
    var sale_price := LineEdit.new()
    sale_price.placeholder_text = "سعر البيع WC$"
    sale_price.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(sale_price)
    var create_sale_offer := Button.new()
    create_sale_offer.text = "إنشاء عرض بيع مباشر"
    create_sale_offer.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("سجّل الدخول لإنشاء عرض بيع.")
            return
        var vehicle_value := int(sale_vehicle_id.text)
        var buyer_value := int(sale_buyer_id.text)
        var price_value := int(sale_price.text)
        if vehicle_value <= 0 or buyer_value <= 0 or price_value <= 0:
            _set_status("أدخل رقم مركبة مخزنة ورقم المشتري وسعراً صحيحاً.")
            return
        var sale_error: Error = ApiClient.create_vehicle_sale_offer(vehicle_value, buyer_value, price_value)
        if sale_error != OK:
            _set_status("تعذر إنشاء عرض البيع: " + str(sale_error))
        else:
            _set_status("أُرسل عرض البيع. لن تنتقل الملكية حتى يؤكد البائع والمشتري.")
    )
    column.add_child(create_sale_offer)
    var sale_offer_id := LineEdit.new()
    sale_offer_id.placeholder_text = "رقم عرض البيع لتأكيده أو إلغائه"
    sale_offer_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(sale_offer_id)
    var confirm_sale := Button.new()
    confirm_sale.text = "تأكيد البيع / الشراء"
    confirm_sale.pressed.connect(func():
        var offer_value := int(sale_offer_id.text)
        if offer_value <= 0:
            _set_status("أدخل رقم عرض صحيحاً.")
            return
        var confirm_error: Error = ApiClient.confirm_vehicle_sale_offer(offer_value)
        if confirm_error != OK:
            _set_status("تعذر تأكيد العرض: " + str(confirm_error))
    )
    column.add_child(confirm_sale)
    var cancel_sale := Button.new()
    cancel_sale.text = "إلغاء عرض البيع"
    cancel_sale.pressed.connect(func():
        var offer_value := int(sale_offer_id.text)
        if offer_value <= 0:
            _set_status("أدخل رقم عرض صحيحاً.")
            return
        var cancel_error: Error = ApiClient.cancel_vehicle_sale_offer(offer_value)
        if cancel_error != OK:
            _set_status("تعذر إلغاء العرض: " + str(cancel_error))
    )
    column.add_child(cancel_sale)
    var refresh_sale_offers := Button.new()
    refresh_sale_offers.text = "تحديث عروض البيع"
    refresh_sale_offers.pressed.connect(func():
        var refresh_error: Error = ApiClient.fetch_vehicle_sale_offers()
        if refresh_error != OK:
            _set_status("تعذر تحميل عروض البيع: " + str(refresh_error))
    )
    column.add_child(refresh_sale_offers)
    vehicle_sale_offer_container = VBoxContainer.new()
    vehicle_sale_offer_container.name = "VehicleSaleOffersInMarket"
    column.add_child(vehicle_sale_offer_container)
    if not ApiClient.access_token.is_empty():
        ApiClient.fetch_vehicle_sale_offers()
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
    # Keep the in-world dealership displays aligned with backend /vehicles/showrooms.
    # Every civilian model appears in exactly one dealership and faction fleets stay private.
    match role:
        "Standard Dealership":
            return ["compact_sedan","economy_hatch","family_sedan","family_suv","pickup","offroad_4x4","electric_sedan","taxi_sedan","delivery_van","city_bus","cargo_truck"]
        "Luxury Dealership":
            return ["luxury_sedan","luxury_limousine"]
        "Motorcycle Dealership":
            return ["sport_motorcycle","chopper_motorcycle","scooter_motorcycle","moped_motorcycle","enduro_motorcycle"]
        "Sports Dealership":
            return ["sport_coupe","grand_tourer","drag_coupe","track_day_coupe","rear_engine_sports_coupe"]
        "Legendary Dealership":
            return ["hypercar","spectral_gt_rs"]
        "Commercial Dealership":
            return ["delivery_van","city_bus","cargo_truck"]
    return []


func _showroom_model_label(model_id: String) -> String:
    var labels := {
        "compact_sedan":"سيدان وايز","economy_hatch":"هاتشباك اقتصادية","family_sedan":"سيدان عائلية",
        "family_suv":"دفع رباعي عائلي","pickup":"بيك أب","offroad_4x4":"طرق وعرة",
        "luxury_sedan":"سيدان تنفيذية فاخرة","electric_sedan":"سيدان كهربائية","luxury_limousine":"ليموزين فاخرة",
        "sport_motorcycle":"دراجة رياضية","chopper_motorcycle":"دراجة كروزر","scooter_motorcycle":"سكوتر",
        "moped_motorcycle":"دراجة خفيفة","enduro_motorcycle":"دراجة إندورو",
        "sport_coupe":"كوبيه رياضية","grand_tourer":"جراند تورر","drag_coupe":"كوبيه دراغ",
        "track_day_coupe":"كوبيه حلبات","rear_engine_sports_coupe":"كوبيه بمحرك خلفي","hypercar":"هايبركار أسطورية","spectral_gt_rs":"Spectral GT RS",
        "taxi_sedan":"سيارة أجرة","delivery_van":"شاحنة توصيل","city_bus":"حافلة المدينة","cargo_truck":"شاحنة نقل بضائع"
    }
    return str(labels.get(model_id, model_id))


func _showroom_model_price(model_id: String) -> int:
    if _showroom_price_cache.has(model_id):
        return int(_showroom_price_cache[model_id])
    var catalog_path := "res://data/vehicles_catalog.json"
    if not FileAccess.file_exists(catalog_path):
        push_warning("[Showroom] Vehicle price catalogue is missing.")
        return 0
    var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(catalog_path))
    if not parsed is Dictionary:
        push_warning("[Showroom] Vehicle price catalogue is invalid.")
        return 0
    for entry in parsed.get("models", []):
        if entry is Dictionary and str(entry.get("id", "")) == model_id:
            var price := int(entry.get("price", 0))
            _showroom_price_cache[model_id] = price
            return price
    _showroom_price_cache[model_id] = 0
    push_warning("[Showroom] No price found for vehicle model: " + model_id)
    return 0


func _build_dealership_interior(offset: Vector3, role: String) -> void:
    var model_ids := _showroom_models_for_role(role)
    INTERACTION_ZONE_CATALOG.make_custom_zone(interior_root, "DealershipInteraction_" + role.replace(" ", "_"), "معرض السيارات • عرض وشراء", "vehicle_market", Color("#FFD600"), "", 1, "", offset + Vector3(0, 0.08, 8.0), {"faction":"commerce","dealership":role}, "$")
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
        label.text = _showroom_model_label(model_id) + "\nالسعر: " + str(_showroom_model_price(model_id)) + " WC$"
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
    column.add_theme_constant_override("separation", 8)
    panel.add_child(column)
    var heading := Label.new()
    heading.text = "شراء من " + role + " • الدفع من البنك"
    column.add_child(heading)
    var scroll := ScrollContainer.new()
    scroll.name = "ShowroomVehicleListScroll"
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.custom_minimum_size = Vector2(300, 300)
    column.add_child(scroll)
    var vehicle_list := VBoxContainer.new()
    vehicle_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(vehicle_list)
    for model_id in model_ids:
        var purchase := Button.new()
        purchase.text = "شراء " + _showroom_model_label(model_id)
        purchase.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        purchase.pressed.connect(_purchase_showroom_vehicle.bind(model_id))
        vehicle_list.add_child(purchase)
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
    # Basement level: ambulance parking, medical supply store and staff access.
    _interior_box("Hospital_GarageFloor",o+Vector3(0,-5.12,0),Vector3(32,0.24,26),Color(0.25,0.29,0.30))
    _interior_box("Hospital_GarageCeiling",o+Vector3(0,-0.72,0),Vector3(32,0.22,26),Color(0.78,0.81,0.80))
    _interior_box("Hospital_GarageBackWall",o+Vector3(0,-2.9,-13),Vector3(32,4.2,0.25),wall)
    _interior_box("Hospital_GarageLeftWall",o+Vector3(-16,-2.9,0),Vector3(0.25,4.2,26),wall)
    _interior_box("Hospital_GarageRightWall",o+Vector3(16,-2.9,0),Vector3(0.25,4.2,26),wall)
    _add_fitted_user_material("hospital/parking_garage",o+Vector3(0,-5.0,0),Vector3(30,4.0,24))
    # Dedicated ambulance bays remain clear of the lift and pedestrian route.
    for bay_x in [-10.0,-3.5,3.5,10.0]:
        _interior_box("Hospital_AmbulanceBayMarking",o+Vector3(bay_x,-4.985,-7.0),Vector3(0.12,0.025,8.0),Color(0.92,0.91,0.76))
    _add_fitted_mint_asset("medical", "ambulance_medical_stretcher", o + Vector3(-10.0, -5.0, 5.0), Vector3(1.21, 1.55, 1.9))
    _interior_collision_box("Hospital_MedicalStoreCounterCollider",o+Vector3(-11.5,-4.35,6.5),Vector3(5.0,1.3,1.2),teal)
    _add_fitted_user_material("hospital/reception_desk",o+Vector3(-11.5,-5.0,6.5),Vector3(5.0,2.6,1.8))
    _interior_box("Hospital_MedicalStoreSign",o+Vector3(-11.5,-1.35,5.2),Vector3(4.5,0.12,0.12),teal)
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
        _add_fitted_mint_asset("medical", "adjustable_hospital_bed", o + Vector3(x,0.0,-0.25), Vector3(0.93,1.09,1.88))
        _interior_box("Hospital_VitalMonitor",o+Vector3(x+1.2,1.45,-2.5),Vector3(0.75,1.05,0.22),Color(0.10,0.18,0.20))
        _interior_box("Hospital_MonitorScreen",o+Vector3(x+1.2,1.52,-2.63),Vector3(0.55,0.38,0.04),Color(0.13,0.72,0.56))
        _interior_box("Hospital_InstrumentCart",o+Vector3(x-1.2,0.58,1.15),Vector3(0.8,1,0.65),Color(0.73,0.77,0.77))
    _interior_box("Hospital_RadiologyFloor",o+Vector3(10.2,0.015,7.4),Vector3(10.7,0.06,10.8),Color(0.20,0.39,0.38))
    _add_fitted_mint_asset("medical", "ct_scanner_machine", o + Vector3(10.2,0.0,7.2), Vector3(1.88,1.75,1.61))
    _interior_box("Hospital_RadiologyMonitor",o+Vector3(13.6,1.55,6),Vector3(0.65,1.2,0.25),blue)
    for z in [5.0,9.0]:
        _add_fitted_mint_asset("medical", "adjustable_hospital_bed", o + Vector3(-10.5,0.0,z), Vector3(0.93,1.09,1.88))
        _interior_box("Hospital_WardMonitor",o+Vector3(-8.9,1.45,z-0.8),Vector3(0.6,1,0.22),teal)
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
        _interior_box("Hospital_UpperWardBed",o+Vector3(-10.0,4.98,z),Vector3(2.2,0.45,3.1),Color(0.83,0.89,0.91))
        _interior_box("Hospital_UpperWardMonitor",o+Vector3(-8.5,6.0,z-0.7),Vector3(0.62,0.95,0.22),teal)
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
    hospital_floor = 1
    hospital_points = [
        {"name":"مرآب سيارات الإسعاف","pos":o+Vector3(-3.5,-4.7,-7),"action":"ambulance_bay","floor":0},
        {"name":"مخرج المرآب إلى المدينة","pos":o+Vector3(0,-4.7,11),"action":"garage_exit","floor":0},
        {"name":"مخزن المستلزمات الطبية","pos":o+Vector3(-11.5,-4.7,6.5),"action":"medical_store","floor":0},
        {"name":"مصعد المستشفى","pos":o+Vector3(0,-4.7,8),"action":"elevator","floor":0},
        {"name":"مدخل المستشفى / الخروج","pos":o+Vector3(0,0.3,11),"action":"exit","floor":1},
        {"name":"استقبال المستشفى","pos":o+Vector3(0,0.4,-6.5),"action":"reception","floor":1},
        {"name":"فرز الحالات والطوارئ","pos":o+Vector3(-12,0.3,-3),"action":"triage","floor":1},
        {"name":"غرفة الفحص","pos":o+Vector3(-6.8,0.3,-0.4),"action":"exam","floor":1},
        {"name":"غرفة العمليات","pos":o+Vector3(10.2,0.3,7.2),"action":"surgery","floor":1},
        {"name":"جناح التنويم","pos":o+Vector3(-10.5,0.3,7.2),"action":"ward","floor":1},
        {"name":"الصيدلية","pos":o+Vector3(-13,0.3,10.2),"action":"pharmacy","floor":1},
        {"name":"المصاعد والطابق العلوي","pos":o+Vector3(0,0.3,8),"action":"elevator","floor":1},
        {"name":"مصعد الطابق الأرضي","pos":o+Vector3(0,4.9,8),"action":"elevator","floor":2},
        {"name":"جناح التنويم العلوي","pos":o+Vector3(-10,4.9,-1),"action":"ward","floor":2},
        {"name":"ممر الطابق الأول","pos":o+Vector3(0,4.9,18),"action":"ward","floor":2},
        {"name":"جناح المرضى","pos":o+Vector3(-14,4.9,32),"action":"ward","floor":2},
        {"name":"غرفة العمليات","pos":o+Vector3(14,4.9,32),"action":"surgery","floor":2},
        {"name":"قاعة اجتماعات الطاقم","pos":o+Vector3(14,4.9,48),"action":"admin","floor":2},
        {"name":"محطة التمريض العلوية","pos":o+Vector3(10.3,4.9,-5),"action":"exam","floor":2},
        {"name":"إدارة المستشفى","pos":o+Vector3(10.5,4.9,5),"action":"admin","floor":2}
    ]
    for i in range(hospital_points.size()):
        var point: Dictionary = hospital_points[i]
        var action := str(point.get("action", ""))
        var required_faction := ""
        var permission_key := ""
        var minimum_rank := 1
        if action in ["ambulance_bay", "medical_store", "pharmacy"]:
            required_faction = "ems"
            permission_key = "ems_ambulance" if action == "ambulance_bay" else "ems_duty"
            minimum_rank = 2 if action == "ambulance_bay" else 1
        elif action == "admin":
            required_faction = "ems"
            permission_key = "ems_duty"
            minimum_rank = 5
        INTERACTION_ZONE_CATALOG.make_custom_zone(interior_root, "HospitalInteraction_%s_%d" % [action, i], str(point.get("name", "خدمة طبية")), action, Color("#FF1744"), required_faction, minimum_rank, permission_key, point.get("pos", o), {"faction":"hospital","point_index":i}, "+")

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
        "exit", "garage_exit": _exit_interior()
        "ambulance_bay": _request_faction_room_access("ems", "ambulance_bay", "ambulance_bay", hospital_floor)
        "medical_store": _request_faction_room_access("ems", "medical_store", "medical_supply_store", hospital_floor)
        "pharmacy": _request_faction_room_access("ems", "pharmacy", "pharmacy", hospital_floor)
        "reception": ems_hospital.call("_toggle")
        "triage", "exam", "ward": ems_hospital.call("_examine")
        "surgery": _request_faction_room_access("ems", "surgery", "emergency", hospital_floor)
        "elevator": _use_hospital_elevator()
        "admin": _request_faction_room_access("ems", "admin", "medical_director", hospital_floor)


func _issue_hospital_medical_supply() -> void:
    # Online inventory is server-authoritative. Do not grant local-only items to an online character.
    if not ApiClient.access_token.is_empty():
        var issue_error: Error = ApiClient.issue_medical_supply()
        if issue_error != OK:
            _set_status("تعذر إرسال طلب صرف المستلزمات إلى الخادم: " + error_string(issue_error))
        else:
            _set_status("أُرسل طلب صرف حقيبة الإسعاف إلى الخادم. انتظر اعتماد الصرف قبل استخدامها.")
        return
    if str(GameCore.profile.get("faction", "")) not in ["EMS", "Medical"]:
        _set_status("مخزن المستلزمات مخصص لأعضاء هيئة الإسعاف فقط.")
        return
    if not is_instance_valid(ems_hospital) or str(ems_hospital.get("current_rank")) == "مواطن" or not bool(ems_hospital.get("on_duty")):
        _set_status("يجب قبول العضوية وبدء المناوبة قبل صرف حقيبة الإسعاف.")
        return
    var today := Time.get_date_string_from_system()
    if str(GameCore.profile.get("medical_supply_issue_day", "")) == today and bool(GameCore.profile.get("medical_supply_issued_today", false)):
        _set_status("تم صرف حقيبة الإسعاف اليومية لهذا الموظف بالفعل.")
        return
    if not GameCore.add_inventory_item("medical_kit", 1):
        _set_status("تعذر إضافة حقيبة الإسعاف إلى المخزون؛ تحقق من مساحة المخزون.")
        return
    GameCore.profile["medical_supply_issue_day"] = today
    GameCore.profile["medical_supply_issued_today"] = true
    GameCore.add_audit("medical supply issued", "medical_kit", "EMS hospital stockroom")
    GameCore.save_local()
    _set_status("تم صرف حقيبة إسعاف واحدة وحفظها في مخزونك. الصرف التالي بعد تجدد الحصة اليومية.")


func _use_hospital_elevator() -> void:
    var window := Window.new()
    window.title = "مصعد المستشفى | اختر الطابق"
    window.size = Vector2i(440, 300)
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    window.add_child(column)
    var floor_titles := ["0 — المرآب والمستلزمات", "1 — الاستقبال والعيادات والطوارئ", "2 — السجلات والأجنحة والإدارة"]
    var room_ids := ["medical_supply_store", "reception", "patient_ward"]
    for floor in range(3):
        var captured_floor := floor
        var button := Button.new()
        button.text = floor_titles[captured_floor]
        button.custom_minimum_size.y = 48
        button.pressed.connect(func():
            _request_faction_room_access("ems", "hospital_elevator", room_ids[captured_floor], captured_floor)
            window.queue_free()
        )
        column.add_child(button)
    window.popup_centered()


func _interior_subtitle(role: String) -> String:
    match role:
        "Police": return "الاستقبال • البلاغات • مكاتب الضباط"
        "Mosque": return "قاعة الصلاة"
        "Hospital": return "الاستقبال • العلاج"
        "Commercial Dealership": return "فانات التوصيل • الحافلات • شاحنات البضائع"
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
                var err: Error = ApiClient.apply_to_faction("police", false)
                if err != OK: _set_status("تعذر إرسال طلب الشرطة: " + str(err))
        "fines", "citizen_services":
            if ApiClient.access_token.is_empty(): _set_status("خدمة المخالفات تتطلب اتصالاً بحسابك.")
            else: ApiClient.fetch_my_fines()
        "missions", "dispatch": _request_hq_room_access(action, "patrol_dispatch", police_hq_floor)
        "garage", "return_vehicle": _request_hq_room_access(action, "fleet_garage", police_hq_floor)
        "duty": _show_police_duty_actions()
        "investigations": _request_hq_room_access(action, str(point.room_id), police_hq_floor)
        "swat": _request_hq_room_access(action, str(point.room_id), police_hq_floor)
        "leadership": _request_hq_room_access(action, str(point.room_id), police_hq_floor)
        "armory":
            if is_instance_valid(faction_armory_panel):
                faction_armory_panel.call("open_for_faction", "police")
            else:
                _set_status("مستودع الشرطة غير جاهز حالياً.")
        "weapon_shop":
            police_equipment_view = "shop"
            var equipment_error: Error = ApiClient.fetch_v23_police_equipment_catalog()
            if equipment_error != OK: _set_status("تعذر تحميل متجر الشرطة: " + str(equipment_error))
        "training":
            var training_error: Error = ApiClient.fetch_v23_training_exam("police_basic")
            if training_error != OK: _set_status("تعذر تحميل اختبار الشرطة: " + str(training_error))
        "range": _show_police_range_training()
        "custody":
            police_custody_roster_view = false
            var custody_error: Error = ApiClient.fetch_v23_police_custody_self()
            if custody_error != OK: _set_status("تعذر تحميل حالة التوقيف: " + str(custody_error))
        "warrants":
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
    var floor_room_ids := ["public_lobby", "traffic_office", "operations_command", "chief_office"]
    for floor_index in range(4):
        var captured_floor := floor_index
        var button := Button.new()
        button.text = floor_names[captured_floor]
        button.custom_minimum_size.y = 48
        button.pressed.connect(func():
            window.queue_free()
            _request_hq_room_access("floor", floor_room_ids[captured_floor], captured_floor)
        )
        column.add_child(button)
    window.popup_centered()

func _move_to_police_hq_floor(floor_index: int) -> void:
    police_hq_floor = clampi(floor_index, 0, 3)
    player.global_position = police_hq_offset + Vector3(12.2, float(police_hq_floor) * 4.25 + 0.3, 3.0)
    _set_status("وصل المصعد إلى الطابق %d. استخدم الدوائر الزرقاء للخدمات." % police_hq_floor)

func _request_hq_room_access(action: String, room_id: String, floor_index: int) -> void:
    _request_faction_room_access("police", action, room_id, floor_index)

func _request_faction_room_access(faction_id: String, action: String, room_id: String, floor_index: int = -1) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("يجب تسجيل الدخول للتحقق من صلاحية الغرفة من خادم الفصيل.")
        return
    if not pending_hq_action.is_empty() or pending_landmark_access or not pending_authoritative_floor_move.is_empty():
        _set_status("هناك تحقق صلاحية سابق قيد التنفيذ؛ انتظر نتيجته.")
        return
    pending_hq_action = action
    pending_hq_faction_id = faction_id
    pending_hq_floor = floor_index
    pending_hq_room_id = room_id
    var err: Error = ApiClient.check_v27_faction_room_access(faction_id, room_id)
    if err != OK:
        pending_hq_action = ""
        pending_hq_faction_id = ""
        pending_hq_floor = -1
        pending_hq_room_id = ""
        _set_status("تعذر إرسال طلب صلاحية الغرفة: " + str(err))
    else:
        _set_status("جارٍ التحقق خادمياً من الفصيل والرتبة والوحدة والدوام...")

func _handle_hq_room_access(payload: Dictionary) -> void:
    var action := pending_hq_action
    var faction_id := pending_hq_faction_id
    var floor_index := pending_hq_floor
    var room_id := pending_hq_room_id
    pending_hq_action = ""
    pending_hq_faction_id = ""
    pending_hq_floor = -1
    pending_hq_room_id = ""
    if not bool(payload.get("allowed", false)):
        var reasons := {
            "wrong_faction":"عضويتك ليست في هذا الفصيل.",
            "outside_facility":"يجب الاقتراب من مقر الفصيل وطلب الخدمة من داخله.",
            "off_duty":"يجب بدء المناوبة قبل دخول هذه الغرفة.",
            "rank_too_low":"رتبتك الحالية لا تسمح بدخول هذه الغرفة.",
            "wrong_unit":"هذه الغرفة مخصصة لوحدة تخصصية محددة."
        }
        var reason := str(payload.get("reason", "denied"))
        _set_status("رفض الخادم الدخول: " + str(reasons.get(reason, "لا تملك صلاحية الغرفة.")))
        return
    if action in ["floor", "army_elevator", "guard_elevator", "hospital_elevator"] and not active_interior_id.is_empty():
        var floor_error: Error = ApiClient.move_v290_interior_floor(faction_id, room_id, floor_index)
        if floor_error != OK:
            _set_status("تعذر إرسال انتقال المصعد الخادمي: " + str(floor_error))
        else:
            pending_authoritative_floor_move = {
                "action":action,
                "faction_id":faction_id,
                "room_id":room_id,
                "floor_index":floor_index
            }
            _set_status("تم اعتماد صلاحية الطابق. جارٍ مزامنة المصعد مع اللاعبين داخل المبنى...")
        return
    match faction_id:
        "police": _handle_authorized_police_room(action, floor_index)
        "army": _handle_authorized_army_room(action, floor_index)
        "republican_guard": _handle_authorized_guard_room(action, floor_index)
        "ems": _handle_authorized_ems_room(action, floor_index)
        _: _set_status("لا توجد خدمة مرتبطة بهذا الفصيل.")

func _handle_authorized_police_room(action: String, floor_index: int) -> void:
    match action:
        "floor": _move_to_police_hq_floor(floor_index)
        "investigations":
            _set_status("تم اعتماد صلاحية التحقيقات. جارٍ تحميل القضايا.")
            ApiClient.fetch_court_cases()
        "warrants":
            var warrants_error: Error = ApiClient.fetch_v23_police_warrants()
            if warrants_error != OK: _set_status("تعذر تحميل قائمة المطلوبين: " + str(warrants_error))
        "swat": _set_status("تم اعتماد صلاحية SWAT. افتح مهمة العمليات الخاصة من لوحة الفصيل.")
        "missions":
            var task_error: Error = ApiClient.fetch_v27_faction_tasks()
            if task_error != OK: _set_status("تعذر تحميل مهام الشرطة: " + str(task_error))
        "dispatch":
            var dispatch_error: Error = ApiClient.fetch_dispatch_calls("police")
            if dispatch_error != OK: _set_status("تعذر تحميل البلاغات: " + str(dispatch_error))
        "garage":
            var garage_error: Error = ApiClient.fetch_v27_faction_fleet()
            if garage_error != OK: _set_status("تعذر تحميل الأسطول: " + str(garage_error))
        "return_vehicle":
            var return_error: Error = ApiClient.return_v27_faction_vehicle()
            if return_error != OK: _set_status("تعذر إرجاع المركبة: " + str(return_error))
        "armory", "weapon_shop":
            police_equipment_view = "shop" if action == "weapon_shop" else "armory"
            var equipment_error: Error = ApiClient.fetch_v23_police_equipment_catalog()
            if equipment_error != OK: _set_status("تعذر تحميل مخزون الشرطة: " + str(equipment_error))
        "training":
            var exam_error: Error = ApiClient.fetch_v23_training_exam("police_basic")
            if exam_error != OK: _set_status("تعذر بدء اختبار الشرطة: " + str(exam_error))
        "range": _show_police_range_training()
        "custody":
            police_custody_roster_view = false
            var custody_error: Error = ApiClient.fetch_v23_police_custody_self()
            if custody_error != OK: _set_status("تعذر تحميل حالة التوقيف: " + str(custody_error))
        "leadership":
            pending_faction_command_panel = true
            var roster_error: Error = ApiClient.fetch_v27_faction_roster()
            if roster_error != OK:
                pending_faction_command_panel = false
                _set_status("تعذر تحميل سجل الأعضاء: " + str(roster_error))
        _: _set_status("تم اعتماد صلاحية الغرفة.")

func _handle_authorized_army_room(action: String, floor_index: int) -> void:
    match action:
        "army_elevator": _move_to_army_hq_floor(floor_index)
        "training": _show_army_training_window()
        "vehicle": _show_army_vehicle_window()
        "missions": _show_army_missions_window()
        "armory":
            if is_instance_valid(faction_armory_panel):
                faction_armory_panel.call("open_for_faction", "army")
            else:
                _show_army_armory_window()
        "records": _show_army_records_window()
        "leadership": _show_army_leadership_window()
        _: _set_status("تم اعتماد صلاحية غرفة الجيش.")

func _move_to_army_hq_floor(floor_index: int) -> void:
    army_hq_floor = clampi(floor_index, 0, 2)
    player.global_position = army_hq_offset + Vector3(15, float(army_hq_floor) * 4.0 + 0.3, 0)
    _set_status("وصلت إلى طابق القاعدة العسكرية %d بعد التحقق من صلاحية الوصول." % army_hq_floor)

func _handle_authorized_guard_room(action: String, floor_index: int) -> void:
    match action:
        "guard_elevator": _move_to_guard_hq_floor(floor_index)
        "access": _show_guard_access_window()
        "duty_training": _show_guard_duty_training_window()
        "vehicles": _show_guard_vehicle_window()
        "armory":
            if is_instance_valid(faction_armory_panel):
                faction_armory_panel.call("open_for_faction", "republican_guard")
            else:
                _set_status("مستودع الحرس الجمهوري غير جاهز حالياً.")
        "missions": _show_guard_missions_window()
        "permits": _show_guard_permits_window()
        "protect_person": _show_guard_protection_window()
        "records": _show_guard_records_window()
        "command": _show_guard_command_window()
        "civilian_prison": _show_guard_custody_window("civilian")
        "government_prison": _show_guard_custody_window("government")
        "palace_permit": _show_guard_palace_permit_window()
        "ceremony": _show_guard_ceremony_window()
        _: _set_status("تم اعتماد صلاحية غرفة الحرس.")

func _move_to_guard_hq_floor(floor_index: int) -> void:
    guard_floor = clampi(floor_index, 0, 2)
    player.global_position = guard_offset + Vector3(15, float(guard_floor) * 4.2 + 0.3, 0)
    _set_status("وصلت إلى طابق مرافق الحرس %d بعد التحقق من صلاحية الوصول." % guard_floor)

func _handle_authorized_ems_room(action: String, floor_index: int) -> void:
    match action:
        "hospital_elevator": _move_to_hospital_floor(floor_index)
        "medical_store": _issue_hospital_medical_supply()
        "ambulance_bay": ApiClient.fetch_v27_faction_fleet()
        "surgery": ems_hospital.call("_treat_hospital")
        "pharmacy":
            if is_instance_valid(medical_stockroom_panel):
                medical_stockroom_panel.call("open_stockroom")
            else:
                _set_status("مستودع هيئة الإسعاف غير جاهز حالياً.")
        "admin": ems_hospital.call("_open_server_roster")
        _: _set_status("تم اعتماد صلاحية الغرفة الطبية.")

func _move_to_hospital_floor(floor_index: int) -> void:
    hospital_floor = clampi(floor_index, 0, 2)
    var floor_y := -4.7 if hospital_floor == 0 else (0.3 if hospital_floor == 1 else 4.9)
    player.global_position = hospital_interior_offset + Vector3(0, floor_y, 8.0)
    var floor_label := "المرآب ومخزن المستلزمات" if hospital_floor == 0 else ("الطوارئ والاستقبال والعيادات" if hospital_floor == 1 else "أجنحة المرضى والإدارة والاجتماعات")
    _set_status("تم التحقق من الوصول إلى: " + floor_label)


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
    var finance_button := Button.new()
    finance_button.text = "الخزينة والمستودعات • الإدارة المالية"
    finance_button.custom_minimum_size.y = 46
    finance_button.pressed.connect(_open_faction_finance_panel)
    column.add_child(finance_button)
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
    # GameCore.profile.faction_rank is already normalized to the public 0..13 range.
    # A leader may appoint only below their own public rank; rank 13 may appoint through 12.
    rank_input.min_value = 0
    rank_input.max_value = clampi(faction_rank - 1, 0, 13)
    rank_input.value = clampi(faction_rank - 1, 0, 13)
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
    var leave_duration := OptionButton.new()
    leave_duration.add_item("12 ساعة", 12)
    leave_duration.add_item("24 ساعة", 24)
    leave_duration.add_item("3 أيام", 72)
    leave_duration.select(1)
    column.add_child(leave_duration)
    var request_leave_button := Button.new()
    request_leave_button.text = "إرسال طلب إجازة للقيادة"
    request_leave_button.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("طلب الإجازة يتطلب اتصالاً بحسابك.")
            return
        if leave_reason.text.strip_edges().length() < 5:
            _set_status("اكتب سبباً واضحاً لا يقل عن 5 أحرف.")
            return
        var request_error: Error = ApiClient.request_faction_leave(leave_reason.text.strip_edges(), leave_duration.get_selected_id())
        if request_error != OK:
            _set_status("تعذر إرسال طلب الإجازة: " + str(request_error))
            return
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

func _show_police_task_board(payload: Dictionary) -> void:
    var window := Window.new()
    var faction_names := {"police":"الشرطة","army":"الجيش","republican_guard":"الحرس الجمهوري","ems":"الإسعاف"}
    var faction_id := str(payload.get("faction_id", ""))
    var faction_colors := {"police":Color("#4C9BE8"), "army":Color("#68B879"), "republican_guard":Color("#D4AF37"), "ems":Color("#E36B70")}
    var faction_accent: Color = faction_colors.get(faction_id, Color("#D4AF37"))
    window.title = "مهام " + str(faction_names.get(faction_id, "الفصيل"))
    window.size = Vector2i(480, 560)
    window.unresizable = false
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 10)
    window.add_child(column)

    var heading := Label.new()
    heading.text = "مهام الخدمة"
    heading.add_theme_font_size_override("font_size", 22)
    heading.add_theme_color_override("font_color", faction_accent)
    column.add_child(heading)

    var tasks: Array = payload.get("tasks", [])
    var open_count := 0
    var active_count := 0
    var review_count := 0
    for task in tasks:
        if not task is Dictionary:
            continue
        var status := str(task.get("status", "open"))
        if status == "open":
            open_count += 1
        elif status == "claimed":
            active_count += 1
        elif status == "pending_review":
            review_count += 1

    var summary := Label.new()
    summary.text = "متاحة %d   •   قيد التنفيذ %d   •   قيد المراجعة %d" % [open_count, active_count, review_count]
    summary.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(summary)

    var identity := Label.new()
    var public_rank := int(GameCore.profile.faction_rank)
    var duty_active := bool(GameCore.profile.faction_on_duty)
    identity.text = "%s  •  الرتبة %d/13  •  %s" % [str(faction_names.get(faction_id, "الفصيل")), clampi(public_rank, 0, 13), "في الدوام" if duty_active else "خارج الدوام"]
    identity.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    identity.add_theme_color_override("font_color", faction_accent)
    column.add_child(identity)

    var overview_actions := GridContainer.new()
    overview_actions.columns = 2
    overview_actions.add_theme_constant_override("h_separation", 8)
    overview_actions.add_theme_constant_override("v_separation", 6)
    column.add_child(overview_actions)

    var duty_button := Button.new()
    duty_button.text = "إنهاء الدوام" if duty_active else "بدء الدوام"
    duty_button.custom_minimum_size.y = 42
    duty_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    duty_button.pressed.connect(func():
        var duty_error: Error = ApiClient.end_v27_faction_duty() if duty_active else ApiClient.start_v27_faction_duty()
        if duty_error != OK:
            _set_status("تعذر تغيير حالة الدوام: " + str(duty_error))
        else:
            _set_status("أُرسل طلب تحديث الدوام إلى الخادم؛ ستتحدث الحالة بعد تأكيده.")
    )
    overview_actions.add_child(duty_button)

    var progression_button := Button.new()
    progression_button.text = "تقدم الرتبة"
    progression_button.custom_minimum_size.y = 42
    progression_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    progression_button.pressed.connect(func():
        var progression_error: Error = ApiClient.fetch_v41_faction_progression()
        if progression_error != OK:
            _set_status("تعذر تحميل تقدم الرتبة: " + str(progression_error))
    )
    overview_actions.add_child(progression_button)

    var salary_button := Button.new()
    salary_button.text = "التحقق من الراتب المستحق"
    salary_button.custom_minimum_size.y = 42
    salary_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    salary_button.pressed.connect(func():
        if not bool(GameCore.profile.faction_on_duty):
            _set_status("ابدأ دوام الفصيل أولاً؛ الراتب الدوري لا يُصرف خارج الدوام.")
            return
        var salary_error: Error = ApiClient.poll_faction_payroll()
        if salary_error != OK:
            _set_status("تعذر التحقق من الراتب: " + str(salary_error))
        else:
            _set_status("جارٍ التحقق من استحقاق راتب الثلاثين دقيقة من الخادم.")
    )
    overview_actions.add_child(salary_button)
    var ledger_button := Button.new()
    ledger_button.text = "سجل نقاط الخدمة"
    ledger_button.custom_minimum_size.y = 42
    ledger_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    ledger_button.pressed.connect(func():
        var ledger_error: Error = ApiClient.fetch_v41_faction_service_points_ledger(20)
        if ledger_error != OK:
            _set_status("تعذر تحميل سجل النقاط: " + str(ledger_error))
    )
    overview_actions.add_child(ledger_button)

    var roster_button := Button.new()
    roster_button.text = "أعضاء الفصيل"
    roster_button.custom_minimum_size.y = 42
    roster_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    roster_button.pressed.connect(func():
        if is_instance_valid(faction_roster_panel):
            faction_roster_panel.call("open_panel")
        else:
            _set_status("لوحة أعضاء الفصيل غير متاحة حالياً.")
    )
    overview_actions.add_child(roster_button)

    var fleet_button := Button.new()
    fleet_button.text = "مركبات الفصيل"
    fleet_button.custom_minimum_size.y = 42
    fleet_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    fleet_button.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("أسطول الفصيل يتطلب تسجيل الدخول.")
            return
        var fleet_error: Error = ApiClient.fetch_v27_faction_fleet()
        if fleet_error != OK:
            _set_status("تعذر تحميل مركبات الفصيل: " + str(fleet_error))
    )
    overview_actions.add_child(fleet_button)

    var refresh := Button.new()
    refresh.text = "تحديث المهام والدوام"
    refresh.custom_minimum_size.y = 42
    refresh.pressed.connect(func():
        var refresh_error: Error = ApiClient.fetch_v27_faction_tasks()
        if refresh_error != OK:
            _set_status("تعذر تحديث المهام: " + str(refresh_error))
        var duty_refresh_error: Error = ApiClient.fetch_v27_faction_duty_status()
        if duty_refresh_error != OK:
            _set_status("تعذر تحديث حالة الدوام: " + str(duty_refresh_error))
    )
    column.add_child(refresh)

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    list.add_theme_constant_override("separation", 8)
    scroll.add_child(list)

    if tasks.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد مهام متاحة حالياً. عد لاحقاً أو تحقق من حالة دوامك."
        empty.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        list.add_child(empty)

    for task in tasks:
        if not task is Dictionary:
            continue
        var task_id := int(task.get("id", 0))
        var task_title := str(task.get("title", "مهمة فصيل"))
        var task_status := str(task.get("status", "open"))
        var reward_points := int(task.get("points_reward", 0))
        var evidence_required := bool(task.get("evidence_required", false))
        var evidence_verified := bool(task.get("evidence_verified", false))
        var available := bool(task.get("available", false))

        var card := PanelContainer.new()
        card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        var card_column := VBoxContainer.new()
        card_column.add_theme_constant_override("separation", 5)
        card.add_child(card_column)

        var title_label := Label.new()
        title_label.text = task_title
        title_label.add_theme_font_size_override("font_size", 17)
        title_label.add_theme_color_override("font_color", faction_accent)
        title_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        card_column.add_child(title_label)

        var description := Label.new()
        description.text = str(task.get("description", "نفّذ المهمة ضمن دورك داخل الفصيل."))
        description.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        card_column.add_child(description)

        var status_label := Label.new()
        var status_text := "متاحة للتنفيذ" if task_status == "open" else "قيد التنفيذ" if task_status == "claimed" else "قيد مراجعة القيادة" if task_status == "pending_review" else "مكتملة"
        status_label.text = status_text + ("   •   مكافأة %d نقطة" % reward_points if reward_points > 0 else "")
        card_column.add_child(status_label)

        var action := Button.new()
        action.custom_minimum_size.y = 44
        action.text = "حجز المهمة" if task_status == "open" else "إرسال تقرير الإنجاز" if task_status == "claimed" else "بانتظار المراجعة" if task_status == "pending_review" else "مكتملة"
        action.disabled = not available or task_status not in ["open", "claimed"]
        var captured_task_id := task_id
        var captured_status := task_status
        action.pressed.connect(func():
            window.queue_free()
            if captured_status == "claimed":
                _show_task_report_form(captured_task_id)
            else:
                var claim_error: Error = ApiClient.claim_v27_faction_task(captured_task_id)
                if claim_error != OK:
                    _set_status("تعذر حجز المهمة: " + str(claim_error))
        )
        card_column.add_child(action)

        if evidence_required:
            var evidence_label := Label.new()
            evidence_label.text = ("✓ تم إنجاز المطلوب: " if evidence_verified else "المطلوب قبل التقرير: ") + str(task.get("evidence_label", "تنفيذ الإجراء داخل اللعبة"))
            evidence_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            evidence_label.add_theme_color_override("font_color", Color("#79C99A") if evidence_verified else Color("#E6BE63"))
            card_column.add_child(evidence_label)
            if task_status == "claimed" and not evidence_verified:
                var action_key := str(task.get("evidence_action", ""))
                if not action_key.is_empty():
                    var evidence_button := Button.new()
                    evidence_button.text = "تنفيذ المطلوب"
                    evidence_button.custom_minimum_size.y = 40
                    var captured_faction := faction_id
                    var captured_title := task_title
                    var captured_action_key := action_key
                    var captured_target_required := bool(task.get("evidence_target_required", false))
                    evidence_button.pressed.connect(func():
                        window.queue_free()
                        _show_task_evidence_action_form(captured_faction, captured_action_key, captured_title, captured_target_required)
                    )
                    card_column.add_child(evidence_button)

        if task_status == "pending_review" and bool(task.get("review_available", false)):
            var review_button := Button.new()
            review_button.text = "مراجعة تقرير العضو"
            review_button.custom_minimum_size.y = 40
            var review_task_id := task_id
            var captured_review_report := str(task.get("review_report", ""))
            review_button.pressed.connect(func():
                window.queue_free()
                _show_task_review_form(review_task_id, captured_review_report)
            )
            card_column.add_child(review_button)

        list.add_child(card)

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
        button.text = "#%d | %s | %s $ | %s" % [fine_id, str(fine.get("reason", "مخالفة")), str(fine.get("amount", 0)), "مسددة" if paid else "اضغط للتسوية"]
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

func _show_faction_vehicle_garage(payload: Dictionary) -> void:
    var window := Window.new()
    window.title = "مرآب مركبات الفصيل • " + str(payload.get("faction_id", ""))
    window.size = Vector2i(480, 520)
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    window.add_child(column)
    var heading := Label.new()
    heading.text = "المركبات المسموح بها حسب الفصيل والرتبة والدوام. الاستلام وإرجاع المركبة موثقان على الخادم."
    heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(heading)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var list := VBoxContainer.new()
    list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(list)
    var vehicles: Array = payload.get("vehicles", []) if payload.get("vehicles", []) is Array else []
    if vehicles.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد مركبات متاحة لهذه العضوية أو لم يتم تفعيل الدوام."
        list.add_child(empty)
    for entry in vehicles:
        if not entry is Dictionary:
            continue
        var model_id := str(entry.get("id", ""))
        if model_id.is_empty():
            continue
        var label := str(entry.get("label", entry.get("name", model_id)))
        var button := Button.new()
        button.text = "استلام • " + label
        button.custom_minimum_size.y = 48
        button.disabled = in_vehicle or active_server_vehicle_id > 0 or not active_faction_lease_token.is_empty()
        button.pressed.connect(func():
            if in_vehicle or active_server_vehicle_id > 0 or not active_faction_lease_token.is_empty():
                _online_feedback("اخرج من المركبة الحالية وأعد أي مركبة عهدة قبل استلام مركبة فصيل أخرى.")
                return
            var dispatch_error: Error = ApiClient.dispatch_faction_vehicle(model_id)
            if dispatch_error != OK:
                _online_feedback("تعذر استلام المركبة: " + str(dispatch_error))
            else:
                window.queue_free()
        )
        list.add_child(button)
    var close := Button.new()
    close.text = "إغلاق المرآب"
    close.pressed.connect(func(): window.queue_free())
    column.add_child(close)
    window.popup_centered()

func _clear_faction_vehicle_after_server_return() -> void:
    active_faction_lease_token = ""
    active_v100_faction_lease = false
    vehicle_state_elapsed = 0.0
    ApiClient.active_v27_faction_lease_token = ""
    if is_instance_valid(vehicle):
        vehicle.set("drive_enabled", false)
        vehicle.set_physics_process(false)
        vehicle.visible = false
        vehicle.collision_layer = 0
        vehicle.collision_mask = 0
    if in_vehicle:
        in_vehicle = false
        if is_instance_valid(vehicle):
            vehicle.remove_from_group("local_player_vehicle")
        if is_instance_valid(player):
            player.collision_layer = _player_collision_layer_before_vehicle
            player.collision_mask = _player_collision_mask_before_vehicle
            if is_instance_valid(camera_pivot):
                camera_pivot.reparent(player)
                camera_pivot.position = Vector3(0, 1.45, 0)
            if is_instance_valid(camera_spring_arm):
                camera_spring_arm.position = Vector3(0, 1.25, 0)
            if is_instance_valid(vehicle):
                player.global_position = vehicle.global_position + vehicle.global_basis.x * 2.5
            player.visible = true
            player.set_physics_process(true)

func _show_police_fleet(payload: Dictionary) -> void:
    var window := Window.new()
    window.title = "مرآب أسطول " + str(payload.get("faction_id", "الفصيل"))
    window.size = Vector2i(460, 460)
    add_child(window)
    var column := VBoxContainer.new()
    column.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    column.add_theme_constant_override("separation", 8)
    window.add_child(column)
    var active_value: Variant = payload.get("active_checkout", null)
    var active: Dictionary = active_value if active_value is Dictionary else {}
    var header := Label.new()
    header.text = "العهدة النشطة: " + (str(active.get("model_id", "لا توجد")) if not active.is_empty() else "لا توجد")
    column.add_child(header)
    if not active.is_empty():
        var return_vehicle := Button.new()
        return_vehicle.text = "إرجاع الآلية الحالية وإقفال العهدة"
        return_vehicle.custom_minimum_size.y = 48
        return_vehicle.pressed.connect(func():
            window.queue_free()
            var err := ApiClient.return_v27_faction_vehicle()
            if err != OK: _set_status("تعذر إرجاع الآلية: " + str(err))
        )
        column.add_child(return_vehicle)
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

func get_property_record(property_id: String) -> Dictionary:
    for property in GameCore.profile.get("properties", []):
        if str(property.get("id", "")) == property_id:
            return property.duplicate(true)
    return {}


func refresh_property_furniture_scene(property_id: String) -> Node3D:
    if not is_instance_valid(interior_root):
        return null
    var renderer: Node3D = GameCore.attach_property_furniture_renderer(interior_root, property_id)
    if not is_instance_valid(renderer):
        return null
    # Each room has its own local transform space, so furniture positions remain
    # stable when the player switches rooms or the apartment layout is adjusted.
    var room_offsets := {
        "living_room": Vector3(0.0, 0.0, 0.0),
        "bedroom": Vector3(-3.0, 0.0, -3.0),
        "kitchen": Vector3(3.0, 0.0, -3.0),
        "dining_room": Vector3(3.0, 0.0, 2.0),
        "office": Vector3(-3.0, 0.0, 2.0),
        "bathroom": Vector3(4.0, 0.0, 0.0),
        "balcony": Vector3(0.0, 0.0, 4.0)
    }
    for room_id in room_offsets.keys():
        var room_root := Node3D.new()
        room_root.name = "Room_" + str(room_id)
        room_root.position = room_offsets[room_id]
        renderer.add_child(room_root)
    renderer.call("rebuild")
    return renderer


func open_owned_property(property_id: String) -> void:
    if not GameCore.property_can_enter(property_id):
        _set_status("لا تملك صلاحية دخول هذا العقار. تحقق من المفاتيح أو حالة الباب.")
        return
    var property := get_property_record(property_id)
    if property.is_empty():
        _set_status("العقار غير موجود في سجل ممتلكات الشخصية.")
        return
    if interior_active:
        _exit_interior()
    active_property_id = property_id
    _enter_interior(str(property.get("name", "عقاري")), "Apartment", player.global_position)
    var renderer := refresh_property_furniture_scene(property_id)
    if not is_instance_valid(renderer):
        _set_status("تعذر تجهيز مشهد أثاث العقار.")
        return
    property_furniture_touch_studio = PROPERTY_FURNITURE_TOUCH_STUDIO.new()
    property_furniture_touch_studio.name = "PropertyFurnitureTouchStudio"
    add_child(property_furniture_touch_studio)
    property_furniture_touch_studio.call("configure", self, property_id, renderer, camera)
    _set_status("دخلت عقارك. اسحب قطع الأثاث باللمس لمعاينتها وتثبيتها داخل الغرف.")


func _exit_interior() -> void:
    if not active_interior_id.is_empty() and not ApiClient.access_token.is_empty():
        if pending_authoritative_interior_exit:
            _set_status("جارٍ تأكيد الخروج من المبنى على الخادم...")
            return
        if not ApiClient.is_world_connected():
            _set_status("لا يمكن الخروج بأمان أثناء انقطاع اتصال العالم. أعد الاتصال ثم استخدم باب الخروج.")
            return
        var exit_error: Error = ApiClient.exit_v291_business() if active_interior_id.begins_with("business:") else ApiClient.exit_v290_interior()
        if exit_error != OK:
            _set_status("تعذر إرسال انتقال الخروج الخادمي: " + str(exit_error))
            return
        pending_authoritative_interior_exit = true
        _set_status("جارٍ تثبيت موضع العودة عند مدخل المبنى...")
        return
    _apply_local_interior_exit()

func _apply_local_interior_exit(server_position: Vector3 = Vector3.ZERO, use_server_position: bool = false) -> void:
    if is_instance_valid(business_dashboard):
        business_dashboard.set_store_interior_context("", 0, -1)
    if is_instance_valid(property_furniture_touch_studio):
        property_furniture_touch_studio.queue_free()
    property_furniture_touch_studio = null
    active_property_id = ""
    if is_instance_valid(interior_root):
        interior_root.queue_free()
    interior_root = null
    interior_active = false
    var exit_offset := Vector3(0,0.3,9.0)
    if active_interior_role in ["Hospital", "Mechanic", "Apartment"]:
        exit_offset = Vector3(0,0.3,-4.0)
    player.global_position = server_position if use_server_position else interior_origin + exit_offset
    active_interior_id = ""
    active_interior_floor = -1
    active_business_id = 0
    active_business_key = ""
    active_business_base_y = -900.0
    pending_authoritative_interior_exit = false
    _set_remote_visibility_for_active_interior()
    _set_status("خرجت من " + active_interior_name + ".")
    active_interior_name = ""
    active_interior_role = ""

func _update_job_waypoint_hud() -> void:
    if not is_instance_valid(job_waypoint_label):
        return
    var waypoint: Dictionary = ApiClient.active_v22_job_waypoint
    if waypoint.is_empty() or not is_instance_valid(player):
        job_waypoint_label.visible = false
        return
    var moving_actor: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
    var target_x := float(waypoint.get("x", moving_actor.global_position.x))
    var target_z := float(waypoint.get("z", moving_actor.global_position.z))
    var target_position := Vector3(target_x, moving_actor.global_position.y, target_z)
    var offset := Vector2(target_x - moving_actor.global_position.x, target_z - moving_actor.global_position.z)
    var distance := offset.length()
    var direction := _job_waypoint_direction(moving_actor, target_position, distance)
    var stage_text := " • المرحلة %d" % maxi(1, ApiClient.active_v22_job_stage + 1)
    var waypoint_name := str(waypoint.get("name", "نقطة العمل"))
    var arrival_text := " • وصلت" if distance <= 3.0 else ""
    job_waypoint_label.text = "%s  GPS الوظيفة: %s%s  •  %.0f م%s" % [direction, waypoint_name, stage_text, distance, arrival_text]
    job_waypoint_label.visible = true


func _on_gps_guidance_changed(active: bool, next_position: Vector3, destination: Vector3, road_distance_m: float, reachable: bool) -> void:
    gps_waypoint_active = active
    gps_waypoint_next_position = next_position
    gps_waypoint_destination = destination
    gps_waypoint_route_distance = road_distance_m
    gps_waypoint_reachable = reachable
    _update_gps_waypoint_hud()


func _update_gps_waypoint_hud() -> void:
    if not is_instance_valid(gps_waypoint_label):
        return
    if not gps_waypoint_active or not is_instance_valid(player):
        gps_waypoint_label.visible = false
        return
    gps_waypoint_label.visible = true
    if not gps_waypoint_reachable:
        gps_waypoint_label.text = "GPS • لا يوجد مسار بري متصل إلى الوجهة"
        return
    var moving_actor: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
    var distance_to_turn := moving_actor.global_position.distance_to(gps_waypoint_next_position)
    var direction := _job_waypoint_direction(moving_actor, gps_waypoint_next_position, distance_to_turn)
    var arrival_text := " • وصلت" if moving_actor.global_position.distance_to(gps_waypoint_destination) <= 8.0 else ""
    gps_waypoint_label.text = "%s GPS • %.0f م إلى المنعطف • %.1f كم إجمالي%s" % [
        direction, distance_to_turn, gps_waypoint_route_distance / 1000.0, arrival_text
    ]


func _job_waypoint_direction(actor: Node3D, target_position: Vector3, distance: float) -> String:
    if distance <= 3.0:
        return "✓"
    var offset := Vector2(target_position.x - actor.global_position.x, target_position.z - actor.global_position.z)
    if offset.length_squared() <= 0.0001:
        return "✓"
    # Godot's forward axis is -Z; positive yaw turns the actor toward -X.
    var world_bearing := atan2(offset.x, -offset.y)
    var relative_bearing := wrapf(world_bearing + actor.global_rotation.y, -PI, PI)
    var magnitude := absf(relative_bearing)
    if magnitude <= PI / 8.0:
        return "↑"
    if magnitude >= PI * 7.0 / 8.0:
        return "↓"
    if relative_bearing > 0.0:
        return "↗" if magnitude < PI * 5.0 / 8.0 else "→"
    return "↖" if magnitude < PI * 5.0 / 8.0 else "←"


func _process(delta: float) -> void:
    combat_fire_cooldown = maxf(0.0, combat_fire_cooldown - delta)
    _update_camera_presentation(delta)
    _update_job_waypoint_hud()
    _update_gps_waypoint_hud()
    if is_instance_valid(world_map_overlay) and is_instance_valid(player):
        var map_target: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
        world_map_overlay.call("set_player_state", map_target.global_position, map_target.rotation.y)
    _game_clock_refresh_elapsed += delta
    if _game_clock_refresh_elapsed >= 0.5:
        _game_clock_refresh_elapsed = 0.0
        _refresh_game_clock_label()
    if is_instance_valid(player):
        var voice_position_target: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
        VoiceInterviewSystem.update_local_voice_position(voice_position_target.global_position, active_interior_id, active_interior_floor)
    if in_vehicle and is_instance_valid(player) and is_instance_valid(vehicle):
        # Keep the player node authoritative while the vehicle is the physical trigger body.
        player.global_position = vehicle.global_position
        player.global_rotation = vehicle.global_rotation
    if is_instance_valid(player) and interior_active:
        FactionRecruitmentSystem.update_local_position(player.global_position, active_interior_role, delta)
    _position_save_elapsed += delta
    var race_position_target: Node3D = vehicle if in_vehicle and is_instance_valid(vehicle) else player
    if is_instance_valid(racing_dashboard) and is_instance_valid(race_position_target):
        racing_dashboard.update_local_position(race_position_target.global_position)
    var position_save_interval := 3.0 if is_instance_valid(racing_dashboard) and racing_dashboard.is_live_racing() else 20.0
    if _position_save_elapsed >= 20.0 and not ApiClient.access_token.is_empty():
        _position_save_elapsed = 0.0
        var save_target: Node3D = vehicle if in_vehicle else player
        ApiClient.save_player_position(save_target.global_position, save_target.rotation.y)
    if in_vehicle and active_v100_faction_lease and not active_faction_lease_token.is_empty():
        vehicle_state_elapsed += delta
        if vehicle_state_elapsed >= 2.0:
            vehicle_state_elapsed = 0.0
            var faction_speed := absf(float(vehicle.get("speed")))
            var telemetry_error: Error = ApiClient.v100_faction_fleet_telemetry(active_faction_lease_token, vehicle.global_position, vehicle.rotation.y, faction_speed)
            if telemetry_error != OK:
                _online_feedback("تعذر مزامنة حالة مركبة الفصيل: " + str(telemetry_error))
    elif in_vehicle and active_server_vehicle_id > 0 and not active_vehicle_lease_token.is_empty():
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
        active_emote_remaining = maxf(0.0, active_emote_remaining - delta)
        if move_input.length() > 0.05 or in_vehicle:
            active_emote_state = ""
            active_emote_remaining = 0.0
        if not in_vehicle:
            var locomotion_state := "run" if bool(player.get("is_sprinting")) and move_input.length() > 0.01 else ("walk" if move_input.length() > 0.01 else "idle")
            var local_animation_state := "cuffed" if is_handcuffed else (active_emote_state if active_emote_remaining > 0.0 else locomotion_state)
            ApiClient.send_world_input(Vector2.ZERO if is_handcuffed else move_input, false if is_handcuffed else run_held, local_animation_state)
        else:
            ApiClient.send_world_position(sync_target.global_position, sync_target.rotation.y)
    _update_remote_players(delta)
    var character_visual := player.get_node_or_null("CharacterVisual")
    if character_visual and character_visual.has_method("set_motion"):
        character_visual.call("set_motion", Vector2(player.velocity.x, player.velocity.z).length(), player.is_on_floor())
        if character_visual.has_method("set_surface_alignment"):
            character_visual.call("set_surface_alignment", player.get_floor_normal())
        if character_visual.has_method("set_animation_state"):
            var visual_locomotion := "run" if bool(player.get("is_sprinting")) and player.velocity.length() > 0.2 else ("walk" if player.velocity.length() > 0.2 else "idle")
            var visual_state := "cuffed" if is_handcuffed else (active_emote_state if active_emote_remaining > 0.0 else visual_locomotion)
            character_visual.call("set_animation_state", visual_state)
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

func _update_camera_presentation(delta: float) -> void:
    if not is_instance_valid(camera):
        return
    var target_fov := CAMERA_DRIVE_FOV_BASE
    if bool(touch_settings.get("camera_speed_effect", true)) and in_vehicle and is_instance_valid(vehicle) and vehicle.has_method("speed_kmh"):
        var speed_kmh := clampf(float(vehicle.call("speed_kmh")), 0.0, CAMERA_DRIVE_FOV_SPEED_KMH)
        var speed_ratio := speed_kmh / CAMERA_DRIVE_FOV_SPEED_KMH
        target_fov += CAMERA_DRIVE_FOV_BONUS * speed_ratio
    var blend := 1.0 - exp(-CAMERA_FOV_RESPONSE * maxf(delta, 0.0))
    camera.fov = lerpf(camera.fov, target_fov, clampf(blend, 0.0, 1.0))

func _on_world_chat_bubble_received(channel: String, account_id: int, message: String, sender_name: String) -> void:
    if channel not in ["general", "nearby"] or sender_name == "سجل الإجراءات" or account_id <= 0 or message.strip_edges().is_empty():
        return
    var speaker: Node3D = player if account_id == ApiClient.current_account_id else remote_players.get(account_id)
    if is_instance_valid(speaker):
        var decoded := RPChatService.decode_message(message)
        RPChatService.show_overhead(speaker, str(decoded.get("kind", "chat")), str(decoded.get("text", message)))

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
        remote.position = position
        remote.rotation.y = heading
        remote.set_meta("remote_target_position", position)
        remote.set_meta("remote_target_heading", heading)
        remote.set_meta("remote_last_update", Time.get_ticks_msec() / 1000.0)
        remote.set_meta("remote_animation_state", animation_state)
        remote.set_meta("remote_interior_id", "")
        remote.set_meta("remote_interior_floor", -1)
        remote.visible = active_interior_id.is_empty()
        remote_players[account_id] = remote
    else:
        remote.set_meta("remote_target_position", position)
        remote.set_meta("remote_target_heading", heading)
        remote.set_meta("remote_last_update", Time.get_ticks_msec() / 1000.0)
        var remote_interior := str(remote.get_meta("remote_interior_id", ""))
        var remote_floor := int(remote.get_meta("remote_interior_floor", -1))
        remote.visible = remote_interior == active_interior_id and (active_interior_id.is_empty() or remote_floor == active_interior_floor)
        if not animation_state.is_empty():
            remote.set_meta("remote_animation_state", animation_state)

func _on_live_player_interior_changed(account_id: int, interior_id: String, floor_index: int) -> void:
    var remote: Node3D = remote_players.get(account_id)
    if not is_instance_valid(remote):
        return
    remote.set_meta("remote_interior_id", interior_id)
    remote.set_meta("remote_interior_floor", floor_index)
    remote.visible = interior_id == active_interior_id and (active_interior_id.is_empty() or floor_index == active_interior_floor)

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
    _update_remote_nameplate(remote, avatar)
    var visual := remote.get_node_or_null("CharacterVisual")
    if visual and visual.has_method("apply_network_appearance"):
        visual.call("apply_network_appearance", avatar)

func _update_remote_nameplate(remote: Node3D, metadata: Dictionary) -> void:
    if not is_instance_valid(remote):
        return
    var player_label := remote.get_node_or_null("PlayerNameplate") as Label3D
    if player_label == null:
        player_label = Label3D.new()
        player_label.name = "PlayerNameplate"
        player_label.position = Vector3(0, 3.55, 0)
        player_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
        player_label.font_size = 30
        player_label.outline_size = 7
        remote.add_child(player_label)
    var display_name := str(metadata.get("display_name", "")).strip_edges()
    player_label.text = display_name if not display_name.is_empty() else "لاعب"
    player_label.modulate = Color("#22C55E") if bool(metadata.get("is_friend", false)) else Color("#FFFFFF")

    var gang_label := remote.get_node_or_null("GangNameplate") as Label3D
    var gang_name := str(metadata.get("gang_name", "")).strip_edges()
    if gang_name.is_empty():
        if is_instance_valid(gang_label):
            gang_label.visible = false
        return
    if gang_label == null:
        gang_label = Label3D.new()
        gang_label.name = "GangNameplate"
        gang_label.position = Vector3(0, 3.12, 0)
        gang_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
        gang_label.font_size = 23
        gang_label.outline_size = 6
        remote.add_child(gang_label)
    gang_label.text = gang_name
    var relation := str(metadata.get("gang_relation", "neutral")).to_lower()
    match relation:
        "allied", "ally", "alliance":
            gang_label.modulate = Color("#3B82F6")
        "enemy", "hostile":
            gang_label.modulate = Color("#EF4444")
        _:
            gang_label.modulate = Color("#F59E0B")
    gang_label.visible = true

func _update_remote_players(delta: float) -> void:
    var now := Time.get_ticks_msec() / 1000.0
    for account_id in remote_players.keys():
        var remote: Node3D = remote_players[account_id]
        if not is_instance_valid(remote):
            remote_players.erase(account_id)
            continue
        var target: Vector3 = remote.get_meta("remote_target_position", remote.position)
        var heading := float(remote.get_meta("remote_target_heading", remote.rotation.y))
        var error_distance := remote.position.distance_to(target)
        if error_distance > 18.0:
            remote.position = target
        else:
            var blend := 1.0 - exp(-delta / 0.10)
            remote.position = remote.position.lerp(target, blend)
        remote.rotation.y = lerp_angle(remote.rotation.y, heading, 1.0 - exp(-delta / 0.10))
        var character := remote.get_node_or_null("CharacterVisual")
        if character and character.has_method("set_motion"):
            var age := maxf(0.001, now - float(remote.get_meta("remote_last_update", now)))
            var estimated_speed := minf(7.2, error_distance / age)
            character.call("set_motion", estimated_speed, true)
            if character.has_method("set_animation_state"):
                var explicit_state := str(remote.get_meta("remote_animation_state", ""))
                var supported_states := ["idle", "walk", "run", "sit", "stand", "interact", "work", "combat", "fall", "down", "greet", "wave", "salute", "dance", "clap", "hands_up", "point", "phone", "laugh", "kneel", "cuffed"]
                character.call("set_animation_state", explicit_state if explicit_state in supported_states else ("run" if estimated_speed > 5.4 else ("walk" if estimated_speed > 0.15 else "idle")))
            if character.has_method("set_lod_distance") and is_instance_valid(player):
                character.call("set_lod_distance", remote.position.distance_to(player.position))

func _on_world_player_left(account_id: int) -> void:
    if account_id <= 0: return
    var remote: Node3D = remote_players.get(account_id)
    if is_instance_valid(remote):
        remote.queue_free()
    remote_players.erase(account_id)

func _on_world_protocol_notice(kind: String, payload: Dictionary) -> void:
    if kind == "interior_transition":
        var transition_action := str(payload.get("action", ""))
        if transition_action in ["custody_exit", "admin_exit"]:
            var return_position: Dictionary = payload.get("position", {})
            if return_position.has("x") and return_position.has("y") and return_position.has("z"):
                var server_position := Vector3(float(return_position.x), float(return_position.y), float(return_position.z))
                if interior_active:
                    _apply_local_interior_exit(server_position, true)
                elif is_instance_valid(player):
                    player.global_position = server_position
        return
    if kind == "gang_threat":
        _show_gang_threat_overlay(str(payload.get("attacker_name", "لاعب")))
    elif kind == "rp_document_request_notice":
        ApiClient.fetch_rp_pending_documents()
    elif kind == "rp_document_accepted":
        ApiClient.fetch_rp_pending_documents()
    elif kind == "rp_document_declined":
        _set_status("رفض اللاعب رقم %s تقديم الوثيقة المطلوبة." % str(payload.get("target_id", "—")))
    elif kind == "rp_faction_invite_notice":
        ApiClient.fetch_rp_pending_faction_invites()
    elif kind == "rp_faction_invite_response":
        _set_status("رد اللاعب على دعوة الفصيل: " + ("قبل بدء إجراءات التوظيف في " + str(payload.get("faction_id", "الفصيل")) + "؛ العضوية بعد اجتياز المقابلة الصوتية." if bool(payload.get("accepted", false)) else "رفض الدعوة"))
    elif kind == "rp_medical_sale_notice":
        ApiClient.fetch_rp_pending_medical_sales()
    elif kind == "rp_medical_sale_response":
        _set_status("رد المشتري على عرض الدواء: " + ("تمت الموافقة وإتمام البيع." if bool(payload.get("accepted", false)) else "تم رفض العرض."))
    elif kind == "rp_gang_invite_notice":
        ApiClient.fetch_rp_pending_gang_invites()
    elif kind == "rp_gang_invite_response":
        _set_status("رد اللاعب على دعوة العصابة: " + ("قبل الدعوة" if bool(payload.get("accepted", false)) else "رفض الدعوة"))
    elif kind == "gang_security_notice":
        _set_status("تنبيه أمني: تم تسجيل وجودك قرب مدخل مقر العصابة رقم %s." % str(payload.get("hq_no", "—")))
    elif kind == "gang_security_alert":
        _set_status("إنذار المقر %s: محاولة دخول من %s (#%s)." % [
            str(payload.get("hq_no", "—")), str(payload.get("actor_name", "لاعب")),
            str(payload.get("actor_account_id", "—"))])
    elif kind == "restraint_update":
        is_handcuffed = bool(payload.get("restrained", false))
        active_emote_state = "cuffed" if is_handcuffed else ""
        active_emote_remaining = 0.0
        if is_handcuffed:
            _set_status("تم تقييد شخصيتك بالأصفاد. لا يمكنك الحركة حتى فكها.")
        else:
            _set_status("تم فك الأصفاد. يمكنك الحركة مجدداً.")
    elif kind == "input_rejected" and str(payload.get("reason", "")) == "restrained":
        is_handcuffed = true
        _set_status("حركتك موقوفة بسبب الأصفاد. اطلب من الضابط فكها.")
    elif kind == "world_state_update":
        _apply_world_state(payload)
    elif kind == "world_incident":
        var incident: Dictionary = payload.get("incident", {})
        _set_status("بلاغ حيّ | " + str(incident.get("incident_type", "حادث")) + " | الموقع: " + str(incident.get("location_key", "غير محدد")) + " | الخطورة: " + str(incident.get("severity", 1)))


func _show_gang_threat_overlay(attacker_name: String) -> void:
    if is_instance_valid(gang_threat_overlay):
        gang_threat_overlay.queue_free()
    var active_overlay := CanvasLayer.new()
    gang_threat_overlay = active_overlay
    active_overlay.layer = 120
    add_child(active_overlay)
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    active_overlay.add_child(root)
    var tint := ColorRect.new()
    tint.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    tint.color = Color(0.72, 0.02, 0.04, 0.38)
    tint.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.add_child(tint)
    var label := Label.new()
    label.text = "👊 تم تهديدك من قبل " + attacker_name
    label.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
    label.position = Vector2(-260, -42)
    label.size = Vector2(520, 84)
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    label.add_theme_font_size_override("font_size", 24)
    label.add_theme_color_override("font_color", Color("#FFFFFF"))
    root.add_child(label)
    var tween := create_tween()
    tween.tween_interval(3.6)
    tween.tween_property(tint, "modulate:a", 0.0, 0.4)
    tween.parallel().tween_property(label, "modulate:a", 0.0, 0.4)
    tween.finished.connect(func():
        if is_instance_valid(active_overlay):
            active_overlay.queue_free()
        if gang_threat_overlay == active_overlay:
            gang_threat_overlay = null
    )


func _on_world_connection_changed(connected: bool) -> void:
    if connected:
        _set_status("متصل بالعالم الجماعي المباشر — مزامنة مواقع اللاعبين")
    else:
        if ApiClient.access_token.is_empty():
            _set_status("العالم المحلي — سجّل الدخول للاتصال باللاعبين الآخرين")

func _apply_world_state(payload: Dictionary) -> void:
    var state: Dictionary = payload.get("state", payload)
    if state.has("day_seconds"):
        GameClock.set_server_day_seconds(int(state.get("day_seconds", 43200)))
    var game_clock: Dictionary = GameClock.datetime_dict()
    var hour := float(game_clock.get("hour", 12)) + float(game_clock.get("minute", 0)) / 60.0
    var daylight := clampf(sin((hour - 6.0) * PI / 12.0) * 0.5 + 0.5, 0.08, 1.0)
    world_weather = str(state.get("weather", "clear"))
    if is_instance_valid(world_audio):
        world_audio.call("set_world_state", hour, world_weather)
    world_traffic_level = int(state.get("traffic_level", 1))
    if is_instance_valid(vehicle) and vehicle.has_method("set_world_lighting"):
        vehicle.call("set_world_lighting", daylight, world_weather)
    if is_instance_valid(world_sun):
        world_sun.light_energy = lerpf(0.16, 1.0, daylight)
        world_sun.rotation_degrees = Vector3(-18.0 - daylight * 52.0, -32.0, 0.0)
        world_sun.light_color = Color("#9bb9ff") if daylight < 0.35 else Color("#fff0c2")
    _set_district_night(daylight < 0.32)
    var weather_intensity := clampf(float(state.get("weather_intensity", 1.0)), 0.0, 1.0)
    var weather_wind := Vector3(
        float(state.get("weather_wind_x", 0.0)),
        0.0,
        float(state.get("weather_wind_z", 0.0))
    )
    if is_instance_valid(weather_visuals):
        weather_visuals.set_weather(world_weather, bool(touch_settings.get("weather_effects", true)), weather_intensity, weather_wind)
    if is_instance_valid(world_expansion) and world_expansion.has_method("set_weather_surface_state"):
        world_expansion.call("set_weather_surface_state", world_weather, weather_intensity)
    if is_instance_valid(world_environment):
        var weather_tint := {"clear":Color(0.69,0.74,0.82),"rain":Color(0.42,0.50,0.62),"snow":Color(0.74,0.80,0.88),"fog":Color(0.55,0.60,0.62),"storm":Color(0.25,0.30,0.40)}
        world_environment.environment.ambient_light_color = weather_tint.get(world_weather, Color(0.69,0.74,0.82))
        world_environment.environment.ambient_light_energy = lerpf(0.12, 0.45, daylight)
    _set_status("العالم: " + world_weather + " | الساعة " + str(int(hour)) + ":00 | الازدحام " + str(world_traffic_level))

func _on_admin_notification(action: String, reason: String, duration_seconds: int) -> void:
    var labels := {"warn":"تحذير إداري", "mute":"تم كتم الدردشة", "unmute":"تم رفع كتم الدردشة", "voice_mute":"تم كتم الدردشة الصوتية", "voice_unmute":"تم رفع كتم الدردشة الصوتية", "jail":"تم إيداعك السجن بقرار إداري", "kick":"تم طردك بقرار إداري", "ban":"تم حظرك بقرار إداري", "unban":"تم رفع الحظر"}
    var title := str(labels.get(action, "إشعار إداري"))
    if is_instance_valid(luxury_chat_dashboard):
        luxury_chat_dashboard.call("show_system_notice", "الإدارة", title, reason, duration_seconds)
    _set_status(title + " | السبب: " + reason + " | المدة: " + str(duration_seconds) + " ثانية")

func _on_custody_notice(source_faction: String, reason: String, duration_seconds: int, facility: String) -> void:
    var source_labels := {"police":"الشرطة","republican_guard":"الحرس الجمهوري"}
    var source := str(source_labels.get(source_faction.strip_edges().to_lower(), "جهة إنفاذ القانون"))
    var title := "تم توقيفك ونقلك إلى مركز الاحتجاز"
    if facility == "police_civilian":
        title = "تم توقيفك ونقلك إلى مركز احتجاز الشرطة"
    elif facility == "guard_civilian":
        title = "تم توقيفك ونقلك إلى سجن الحرس الجمهوري"
    elif facility == "guard_government":
        title = "تم توقيفك ونقلك إلى السجن الحكومي للحرس الجمهوري"
    if is_instance_valid(luxury_chat_dashboard):
        luxury_chat_dashboard.call("show_system_notice", source, title, reason, duration_seconds)
    _set_status(source + " | " + title + " | " + reason)

func _set_status(value: String) -> void:
    if status_label:
        status_label.text = value

func _refresh_game_clock_label() -> void:
    if is_instance_valid(game_clock_label):
        game_clock_label.text = "%s  |  %s  %s" % [GameClock.label_text(), GameClock.date_text(), GameClock.time_text(true)]

func _touch_control_at(point: Vector2) -> bool:
    for action in touch_buttons:
        var button: Control = touch_buttons[action]
        if is_instance_valid(button) and button.visible and button.get_global_rect().has_point(point):
            return true
    for panel in [rp_panel, vehicle_panel, online_panel, challenge_panel]:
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
                camera_spring_arm.spring_length = clampf(camera_spring_arm.spring_length - (pinch_distance - _pinch_last_distance) * 0.018, 4.0, 11.0)
            _pinch_last_distance = pinch_distance
        elif event.index == touch_look_index:
            _rotate_camera(event.relative)
    elif event is InputEventMouseMotion and Input.is_mouse_button_pressed(MOUSE_BUTTON_RIGHT):
        _rotate_camera(event.relative)
    elif event is InputEventMouseButton and event.pressed and is_instance_valid(camera):
        if event.button_index == MOUSE_BUTTON_WHEEL_UP:
            camera_spring_arm.spring_length = maxf(4.0, camera_spring_arm.spring_length - 0.6)
        elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
            camera_spring_arm.spring_length = minf(11.0, camera_spring_arm.spring_length + 0.6)
    elif event is InputEventKey and event.pressed and not event.echo:
        if event.keycode == KEY_E:
            _toggle_vehicle()
        elif event.keycode == KEY_L:
            _toggle_headlights()
        elif event.keycode == KEY_SPACE and get_viewport().gui_get_focus_owner() == null and is_instance_valid(player) and not in_vehicle:
            player.set("jump_requested", true)
        elif event.keycode == KEY_F and get_viewport().gui_get_focus_owner() == null:
            _request_combat_fire()
        elif event.keycode == KEY_R and get_viewport().gui_get_focus_owner() == null:
            _request_combat_reload()
        elif event.keycode == KEY_ESCAPE and is_instance_valid(rp_panel):
            rp_panel.visible = false

func _find_combat_target() -> int:
    if not is_instance_valid(camera) or not is_instance_valid(player) or in_vehicle:
        return 0
    var origin := camera.global_position
    var forward := -camera.global_transform.basis.z.normalized()
    var best_account_id := 0
    var best_depth := INF
    var space := get_world_3d().direct_space_state
    for account_key in remote_players.keys():
        var remote: Node3D = remote_players.get(account_key)
        if not is_instance_valid(remote):
            continue
        var target_point := remote.global_position + Vector3.UP * 1.05
        var offset := target_point - origin
        var depth := offset.dot(forward)
        if depth <= 0.0 or depth > 110.0:
            continue
        var perpendicular := (offset - forward * depth).length()
        if perpendicular > maxf(0.65, depth * 0.018):
            continue
        var query := PhysicsRayQueryParameters3D.create(origin, target_point)
        query.collision_mask = 1
        query.exclude = [player.get_rid()]
        var obstruction := space.intersect_ray(query)
        if not obstruction.is_empty():
            var obstruction_distance := origin.distance_to(obstruction.position)
            if obstruction_distance + 0.45 < offset.length():
                continue
        if depth < best_depth:
            best_depth = depth
            best_account_id = int(account_key)
    return best_account_id

func _request_combat_armor(item_id: String) -> void:
    if not is_instance_valid(player) or in_vehicle or is_handcuffed:
        _set_status("لا يمكنك تجهيز الدرع في وضعك الحالي.")
        return
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لتجهيز الدرع.")
        return
    var request_error: Error = V24Service.combat_equip_armor(item_id)
    if request_error != OK:
        _set_status("تعذر إرسال طلب تجهيز الدرع: " + str(request_error))
    else:
        _set_status("جارٍ التحقق من ملكية الدرع وتجهيزه...")

func _request_combat_armor_status() -> void:
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لعرض حالة الدرع.")
        return
    var request_error: Error = V24Service.combat_armor_status()
    if request_error != OK:
        _set_status("تعذر تحميل حالة الدرع: " + str(request_error))

func _request_combat_armor_unequip() -> void:
    if not is_instance_valid(player) or in_vehicle or is_handcuffed:
        _set_status("لا يمكنك نزع الدرع في وضعك الحالي.")
        return
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لنزع الدرع.")
        return
    var request_error: Error = V24Service.combat_unequip_armor()
    if request_error != OK:
        _set_status("تعذر إرسال طلب نزع الدرع: " + str(request_error))
    else:
        _set_status("جارٍ إرجاع الدرع إلى المخزون وفق مصدر ملكيته...")

func _on_combat_weapon_menu_selected(item_id: int) -> void:
    var weapons := ["sidearm", "pistol_standard", "pistol_heavy", "pistol_compact",
        "pistol_tactical", "pistol_elite", "uzi", "taser", "smg_advanced", "m4", "akm"]
    if item_id < 0 or item_id >= weapons.size():
        return
    _request_combat_weapon_equip(weapons[item_id])

func _request_combat_weapon_equip(weapon_id: String) -> void:
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لاختيار السلاح.")
        return
    if not is_instance_valid(player) or in_vehicle or is_handcuffed:
        _set_status("أوقف المركبة وفك القيود قبل تبديل السلاح.")
        return
    pending_combat_weapon_id = weapon_id
    var request_error: Error = V24Service.combat_loadout(weapon_id)
    if request_error != OK:
        pending_combat_weapon_id = ""
        _set_status("تعذر إرسال طلب تجهيز السلاح: " + str(request_error))
    else:
        _set_status("جارٍ التحقق من ملكية السلاح والذخيرة لدى الخادم...")

func _request_combat_reload() -> void:
    if not is_instance_valid(player) or in_vehicle or is_handcuffed:
        _set_status("لا يمكنك إعادة التلقيم في وضعك الحالي.")
        return
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لإعادة التلقيم.")
        return
    var request_error: Error = V24Service.combat_reload()
    if request_error != OK:
        _set_status("تعذر إرسال طلب التلقيم: " + str(request_error))
    else:
        _set_status("جارٍ التحقق من الذخيرة وإعادة التلقيم من الخادم...")

func _request_combat_fire() -> void:
    if combat_fire_cooldown > 0.0:
        return
    if not is_instance_valid(player) or in_vehicle or is_handcuffed:
        _set_status("لا يمكنك إطلاق النار في وضعك الحالي.")
        return
    if ApiClient.access_token.is_empty():
        _set_status("سجّل الدخول أولاً لاستخدام القتال.")
        return
    var target_id := _find_combat_target()
    if target_id <= 0:
        _set_status("وجّه الكاميرا نحو لاعب قريب ومرئي للتصويب.")
        return
    combat_fire_cooldown = 0.25
    var request_error: Error = V24Service.combat_fire(target_id, combat_selected_weapon_id, 20)
    if request_error != OK:
        _set_status("تعذر إرسال طلب الإطلاق: " + str(request_error))
    else:
        _set_status("تم إرسال طلب الإطلاق إلى الخادم — الهدف #%d" % target_id)

func _rotate_camera(delta_pos: Vector2) -> void:
    if not camera_pivot:
        return
    camera_pivot.rotation.y -= delta_pos.x * 0.004
    if is_instance_valid(camera):
        camera.rotation.x = clampf(camera.rotation.x - delta_pos.y * 0.003, -0.5, 0.25)

func _notification(what: int) -> void:
    var input_focus_lost := (
        what == NOTIFICATION_WM_WINDOW_FOCUS_OUT
        or what == NOTIFICATION_APPLICATION_FOCUS_OUT
        or what == NOTIFICATION_APPLICATION_PAUSED
        or what == NOTIFICATION_WM_CLOSE_REQUEST
    )
    if input_focus_lost:
        # A touch button may not emit button_up when Android backgrounds the app
        # or the window loses focus. Always release both voice channels.
        VoiceInterviewSystem.set_world_push_to_talk(false)
        VoiceInterviewSystem.set_radio_push_to_talk(false)
        for action in ["voice", "radio"]:
            var held_button: Button = touch_buttons.get(action)
            if is_instance_valid(held_button):
                held_button.text = "🎙 اضغط للتحدث" if action == "voice" else "📻 اضغط للإرسال"
                held_button.modulate = Color.WHITE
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
        var cuff_button := Button.new()
        cuff_button.text = "تقييد اللاعب بالأصفاد"
        cuff_button.pressed.connect(func():
            var restraint_error: Error = ApiClient.police_set_restraint(int(account_input.text), "cuff", reason_input.text)
            if restraint_error != OK: _set_status("تعذر تقييد اللاعب: " + str(restraint_error))
        )
        column.add_child(cuff_button)
        var uncuff_button := Button.new()
        uncuff_button.text = "فك الأصفاد"
        uncuff_button.pressed.connect(func():
            var restraint_error: Error = ApiClient.police_set_restraint(int(account_input.text), "uncuff", reason_input.text)
            if restraint_error != OK: _set_status("تعذر فك الأصفاد: " + str(restraint_error))
        )
        column.add_child(uncuff_button)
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

func _show_police_training_courses() -> void:
    var ui := _police_window("أكاديمية الشرطة | التأهيلات المهنية", Vector2i(520, 430))
    var column: VBoxContainer = ui["column"]
    var heading := Label.new()
    heading.text = "اختر الدورة المناسبة للرتبة. الاختبار والتصحيح والشهادة تُحفظ على الخادم."
    heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(heading)
    var courses := [
        {"id":"police_basic","name":"التأهيل الشرطي الأساسي"},
        {"id":"police_traffic","name":"تأهيل المرور والتحقيقات المرورية"},
        {"id":"swat_qualification","name":"تأهيل القوات الخاصة"},
    ]
    for course in courses:
        var button := Button.new()
        button.text = "بدء الاختبار: " + str(course.name)
        var captured_course := str(course.id)
        button.pressed.connect(func():
            if ApiClient.access_token.is_empty():
                _set_status("سجّل الدخول أولاً لحفظ نتيجة الاختبار.")
                return
            var err: Error = ApiClient.fetch_v23_training_exam(captured_course)
            if err != OK:
                _set_status("تعذر فتح الاختبار: " + str(err))
        )
        column.add_child(button)
    ui.window.popup_centered()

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
    var service_labels := {"police":"بلاغات الشرطة", "ems":"بلاغات الإسعاف", "security":"بلاغات الحماية"}
    var window_title := str(service_labels.get(active_dispatch_service, "البلاغات"))
    var ui := _police_window(window_title, Vector2i(540, 540))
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


func _show_task_review_form(task_id: int, submitted_report: String) -> void:
    var ui := _police_window("مراجعة تقرير مهمة الفصيل", Vector2i(500, 360))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var report_view := Label.new()
    report_view.text = "تقرير العضو:\n" + submitted_report
    report_view.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    report_view.custom_minimum_size.y = 110
    column.add_child(report_view)
    var note := LineEdit.new()
    note.placeholder_text = "سبب الاعتماد أو الرفض (5 أحرف على الأقل)"
    column.add_child(note)
    var approve := Button.new()
    approve.text = "اعتماد المهمة وإضافة نقاطها"
    approve.custom_minimum_size.y = 48
    approve.pressed.connect(func():
        var reason := note.text.strip_edges()
        var err := ApiClient.review_v27_faction_task(task_id, "approve", reason)
        if err != OK:
            _set_status("تعذر اعتماد المهمة: " + str(err))
            return
        window.queue_free()
    )
    column.add_child(approve)
    var reject := Button.new()
    reject.text = "رفض التقرير وإعادة المهمة للعضو"
    reject.custom_minimum_size.y = 48
    reject.pressed.connect(func():
        var reason := note.text.strip_edges()
        var err := ApiClient.review_v27_faction_task(task_id, "reject", reason)
        if err != OK:
            _set_status("تعذر رفض التقرير: " + str(err))
            return
        window.queue_free()
    )
    column.add_child(reject)
    window.popup_centered()

func _show_task_evidence_action_form(faction_id: String, action_key: String, task_title: String, target_required: bool) -> void:
    var ui := _police_window("تنفيذ إجراء المهمة: " + task_title, Vector2i(500, 390))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var target := LineEdit.new()
    target.placeholder_text = "رقم حساب اللاعب القريب" if target_required else "لا يحتاج إلى لاعب مستهدف"
    target.editable = target_required
    if target_required:
        column.add_child(target)
    var details := TextEdit.new()
    details.placeholder_text = "تفاصيل الإجراء داخل اللعب (8 أحرف على الأقل)"
    details.custom_minimum_size.y = 130
    column.add_child(details)
    var submit := Button.new()
    submit.text = "تنفيذ الإجراء وتسجيل الدليل على الخادم"
    submit.custom_minimum_size.y = 48
    submit.pressed.connect(func():
        var target_id := int(target.text.strip_edges()) if target_required else 0
        if target_required and target_id <= 0:
            _set_status("أدخل رقم حساب اللاعب المستهدف القريب.")
            return
        var note := details.text.strip_edges()
        if faction_id != "ems" or action_key != "medical_supply_issue":
            if note.length() < 5:
                _set_status("أدخل تفاصيل الإجراء قبل الإرسال.")
                return
        var err: Error = ERR_INVALID_PARAMETER
        match faction_id:
            "police":
                err = ApiClient.perform_v23_police_action(action_key, target_id, note)
            "army":
                err = ApiClient.create_v23_army_mission(action_key, note)
            "republican_guard":
                err = ApiClient.create_v23_guard_mission(action_key, target_id, note)
            "ems":
                if action_key == "patient_intake":
                    err = ApiClient.create_v23_ems_intake(target_id, note, "routine")
                elif action_key == "transport":
                    err = ApiClient.transport_v23_ems_patient(target_id, note)
                elif action_key == "medical_supply_issue":
                    err = ApiClient.issue_medical_supply()
        if err != OK:
            _set_status("تعذر تنفيذ إجراء المهمة: " + str(err))
            return
        window.queue_free()
        ApiClient.fetch_v27_faction_tasks()
    )
    column.add_child(submit)
    window.popup_centered()

func _show_task_report_form(task_id: int) -> void:
    var ui := _police_window("تقرير إتمام مهمة الفصيل", Vector2i(500, 380))
    var window: Window = ui["window"]
    var column: VBoxContainer = ui["column"]
    var report := TextEdit.new()
    report.placeholder_text = "اكتب ما أنجزته فعلياً في المهمة، واذكر تفاصيل RP التي يمكن للقيادة مراجعتها. التقرير لا يمنح نقاطاً قبل الاعتماد."
    report.custom_minimum_size.y = 210
    column.add_child(report)
    var submit := Button.new()
    submit.text = "إرسال التقرير إلى قيادة الفصيل"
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
        _set_status("اقترب من دائرة خضراء داخل القاعدة أولاً.")
        return
    var action := str(army_hq_points[nearest_army_point].action)
    match action:
        "exit": _exit_interior()
        "duty": _show_army_duty_window()
        "training": _show_army_training_window()
        "vehicle": _show_army_vehicle_window()
        "missions": _show_army_missions_window()
        "armory", "army_armory":
            if is_instance_valid(faction_armory_panel):
                faction_armory_panel.call("open_for_faction", "army")
            else:
                _set_status("مستودع الجيش غير جاهز حالياً.")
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

func _show_army_roster(payload: Dictionary) -> void:
    var ui := _army_window("سجل أعضاء الجيش والرتب والوحدات", Vector2i(600, 620))
    var column: VBoxContainer = ui.column
    var members: Array = payload.get("members", [])
    _army_label(column, "عدد الأعضاء المعروضين: " + str(members.size()))
    for member_value in members:
        if not member_value is Dictionary: continue
        var member: Dictionary = member_value
        var account_id := int(member.get("account_id", 0))
        var public_rank := clampi(int(member.get("rank", 1)) - 1, 0, 13)
        _army_label(column, "العضو #%d | الرتبة العامة %d/13 | الوحدة: %s | الدوام: %s" % [account_id, public_rank, str(member.get("unit_id", "general")), "نشط" if bool(member.get("on_duty", false)) else "منتهٍ"])
        var actions := HBoxContainer.new()
        var unit_button := Button.new()
        unit_button.text = "تعيين وحدة"
        unit_button.pressed.connect(func():
            var err: Error = ApiClient.set_v27_faction_member_unit(account_id, "infantry")
            if err != OK: _set_status("تعذر تحديث وحدة العضو: " + str(err))
        )
        actions.add_child(unit_button)
        for action_name in ["promote", "demote", "reprimand", "expel"]:
            var action_button := Button.new()
            action_button.text = {"promote":"ترقية","demote":"تخفيض","reprimand":"إنذار","expel":"فصل"}[action_name]
            var captured_action: String = str(action_name)
            action_button.pressed.connect(func():
                var err: Error = ApiClient.manage_v42_faction_member(captured_action, account_id, "قرار قيادة موثق من لوحة الجيش")
                if err != OK: _set_status("تعذر تنفيذ الإجراء: " + str(err))
            )
            actions.add_child(action_button)
        column.add_child(actions)
    ui.window.popup_centered()

func _show_army_armory(payload: Dictionary) -> void:
    var ui := _army_window("مستودع الجيش والعهدة", Vector2i(560, 560))
    var column: VBoxContainer = ui.column
    _army_label(column, "الفصيل: " + str(payload.get("faction_id", "army")))
    var items: Array = payload.get("items", [])
    var entries: Array = payload.get("entries", [])
    for item_value in items:
        if not item_value is Dictionary: continue
        var item: Dictionary = item_value
        var item_id := str(item.get("item_id", ""))
        _army_label(column, "%s | الكمية المتاحة: %d" % [item_id, int(item.get("quantity", 0))])
        var issue := Button.new()
        issue.text = "استلام عهدة واحدة"
        issue.disabled = int(item.get("quantity", 0)) <= 0
        issue.pressed.connect(func():
            var err: Error = ApiClient.change_v23_armory(item_id, 1, "issue")
            if err != OK: _set_status("تعذر استلام العهدة: " + str(err))
        )
        column.add_child(issue)
    _army_label(column, "آخر القيود المسترجعة:")
    for entry_value in entries:
        if entry_value is Dictionary:
            var entry: Dictionary = entry_value
            _army_label(column, "%s | %s | %s" % [str(entry.get("item_id", "")), str(entry.get("action", "")), str(entry.get("created_at", ""))])
    ui.window.popup_centered()

func _show_army_records(payload: Dictionary) -> void:
    var ui := _army_window("سجل الخدمة الرسمي", Vector2i(600, 560))
    var column: VBoxContainer = ui.column
    var rows: Array = payload.get("items", []) if payload.get("items", []) is Array else []
    if rows.is_empty() and payload.get("records", []) is Array:
        rows = payload.get("records", [])
    for row_value in rows:
        if row_value is Dictionary:
            var row: Dictionary = row_value
            _army_label(column, "%s | %s | %s" % [str(row.get("action", "")), str(row.get("details", "")), str(row.get("created_at", ""))])
    if rows.is_empty(): _army_label(column, "لا توجد سجلات خدمة متاحة.")
    ui.window.popup_centered()

func _show_army_service_points(payload: Dictionary) -> void:
    var ui := _army_window("سجل نقاط خدمة الفصيل", Vector2i(560, 520))
    var column: VBoxContainer = ui.column
    _army_label(column, "رصيد نقاط الخدمة: " + str(payload.get("balance", payload.get("points", 0))))
    var entries: Array = payload.get("entries", [])
    for entry_value in entries:
        if entry_value is Dictionary:
            var entry: Dictionary = entry_value
            _army_label(column, "%s | %+d | %s" % [str(entry.get("reason", entry.get("action", ""))), int(entry.get("points", 0)), str(entry.get("created_at", ""))])
    if entries.is_empty(): _army_label(column, "لا توجد قيود نقاط حديثة.")
    ui.window.popup_centered()

func _show_faction_progression(payload: Dictionary) -> void:
    var faction_id := str(payload.get("faction_id", ""))
    var faction_names := {"police":"الشرطة", "army":"الجيش", "republican_guard":"الحرس الجمهوري", "ems":"الإسعاف"}
    var faction_colors := {"police":Color("#4C9BE8"), "army":Color("#68B879"), "republican_guard":Color("#D4AF37"), "ems":Color("#E36B70")}
    var faction_name := str(faction_names.get(faction_id, "الفصيل"))
    var accent: Color = faction_colors.get(faction_id, Color("#D4AF37"))
    var rank_number := clampi(int(payload.get("rank_number", 0)), 0, 13)
    var rank_name := str(payload.get("rank_name", "غير محدد"))
    var next_rank: Variant = payload.get("next_rank", null)
    var next_rank_name := str(next_rank.get("rank_name", "أعلى رتبة")) if next_rank is Dictionary else "أعلى رتبة"
    var ui := _army_window("المسار المهني | " + faction_name, Vector2i(560, 620))
    var column: VBoxContainer = ui.column
    column.add_theme_constant_override("separation", 9)

    var heading := Label.new()
    heading.text = faction_name + "  •  " + rank_name + "  •  %d/13" % rank_number
    heading.add_theme_font_size_override("font_size", 20)
    heading.add_theme_color_override("font_color", accent)
    heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(heading)

    var intro := Label.new()
    intro.text = "مسارك داخل هذا الفصيل فقط. النقاط والخبرة والمهام تُحتسب من سجلات الخادم، ولا تنتقل إلى فصيل آخر."
    intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(intro)

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    var body := VBoxContainer.new()
    body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_theme_constant_override("separation", 10)
    scroll.add_child(body)

    var points := maxi(0, int(payload.get("service_points", 0)))
    var points_required := int(payload.get("next_rank_required_points", 0))
    var xp := maxi(0, int(payload.get("faction_xp", 0)))
    var xp_required := int(payload.get("next_rank_required_xp", 0))
    var tasks_done := maxi(0, int(payload.get("unique_tasks_completed", 0)))
    var tasks_required := int(payload.get("next_rank_required_tasks", 0))
    var task_types_done := maxi(0, int(payload.get("unique_task_types_completed", 0)))
    var task_types_required := int(payload.get("required_task_types", 0))

    var progress_card := PanelContainer.new()
    body.add_child(progress_card)
    var progress_column := VBoxContainer.new()
    progress_column.add_theme_constant_override("separation", 6)
    progress_card.add_child(progress_column)
    var next_heading := Label.new()
    next_heading.text = "الهدف التالي: " + next_rank_name
    next_heading.add_theme_color_override("font_color", accent)
    next_heading.add_theme_font_size_override("font_size", 17)
    progress_column.add_child(next_heading)

    var points_label := Label.new()
    points_label.text = "نقاط الخدمة: %d%s" % [points, (" / %d" % points_required) if points_required > 0 else " • الحدث غير متاح"]
    progress_column.add_child(points_label)
    var points_bar := ProgressBar.new()
    points_bar.show_percentage = false
    points_bar.custom_minimum_size.y = 14
    points_bar.max_value = maxf(1.0, float(points_required))
    points_bar.value = minf(float(points), points_bar.max_value)
    points_bar.visible = points_required > 0
    progress_column.add_child(points_bar)
    if points_required > 0:
        var points_remaining := maxi(0, int(payload.get("points_remaining", 0)))
        var points_remaining_label := Label.new()
        points_remaining_label.text = "المتبقي لعتبة النقاط: %d" % points_remaining
        points_remaining_label.add_theme_color_override("font_color", Color("#AAB3C2"))
        progress_column.add_child(points_remaining_label)
    elif rank_number < 13:
        var points_unconfigured := Label.new()
        points_unconfigured.text = "عتبة نقاط الرتبة التالية غير مضبوطة حالياً."
        points_unconfigured.add_theme_color_override("font_color", Color("#E6BE63"))
        progress_column.add_child(points_unconfigured)

    var xp_label := Label.new()
    xp_label.text = "خبرة الفصيل: %d%s" % [xp, (" / %d" % xp_required) if xp_required > 0 else " • الحدث غير متاح"]
    progress_column.add_child(xp_label)
    var xp_bar := ProgressBar.new()
    xp_bar.show_percentage = false
    xp_bar.custom_minimum_size.y = 14
    xp_bar.max_value = maxf(1.0, float(xp_required))
    xp_bar.value = minf(float(xp), xp_bar.max_value)
    xp_bar.visible = xp_required > 0
    progress_column.add_child(xp_bar)
    if xp_required > 0:
        var xp_remaining := maxi(0, int(payload.get("xp_remaining", 0)))
        var xp_remaining_label := Label.new()
        xp_remaining_label.text = "الخبرة المتبقية: %d" % xp_remaining
        xp_remaining_label.add_theme_color_override("font_color", Color("#AAB3C2"))
        progress_column.add_child(xp_remaining_label)

    var tasks_label := Label.new()
    tasks_label.text = "المهام الفريدة: %d / %d   •   أنواع المهام: %d / %d" % [tasks_done, tasks_required, task_types_done, task_types_required]
    tasks_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    progress_column.add_child(tasks_label)
    var tasks_bar := ProgressBar.new()
    tasks_bar.show_percentage = false
    tasks_bar.custom_minimum_size.y = 14
    tasks_bar.max_value = maxf(1.0, float(tasks_required))
    tasks_bar.value = minf(float(tasks_done), tasks_bar.max_value)
    tasks_bar.visible = tasks_required > 0
    progress_column.add_child(tasks_bar)
    if tasks_required > 0:
        var tasks_remaining := maxi(0, int(payload.get("tasks_remaining", 0)))
        var tasks_remaining_label := Label.new()
        tasks_remaining_label.text = "المهام الفريدة المتبقية: %d" % tasks_remaining
        tasks_remaining_label.add_theme_color_override("font_color", Color("#AAB3C2"))
        progress_column.add_child(tasks_remaining_label)

    var state := Label.new()
    if rank_number >= 13:
        state.text = "وصلت إلى أعلى رتبة في هذا الفصيل."
    elif bool(payload.get("succession_required", false)):
        state.text = "الرتبة التالية قيادية وتتطلب شغور المنصب واعتماد القيادة."
    elif bool(payload.get("promotion_eligible", false)):
        state.text = "اكتملت شروط الخبرة والمهام؛ تبقى مراجعة القيادة وإجراءات الترقية."
    else:
        state.text = "أكمل متطلبات الخبرة والمهام والنقاط المتاحة قبل طلب مراجعة القيادة."
    state.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    state.add_theme_color_override("font_color", Color("#79C99A") if bool(payload.get("promotion_eligible", false)) or rank_number >= 13 else Color("#E6BE63"))
    progress_column.add_child(state)

    if not bool(payload.get("thresholds_configured", false)) and rank_number < 13:
        var config_warning := Label.new()
        config_warning.text = "تنبيه: عتبات نقاط الترقية غير مضبوطة على الخادم؛ لا تعتمد على شريط النقاط وحده."
        config_warning.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        config_warning.add_theme_color_override("font_color", Color("#E6BE63"))
        progress_column.add_child(config_warning)

    var catalog_title := Label.new()
    catalog_title.text = "سُلّم رتب " + faction_name
    catalog_title.add_theme_color_override("font_color", accent)
    catalog_title.add_theme_font_size_override("font_size", 17)
    body.add_child(catalog_title)
    var catalog: Array = payload.get("rank_catalog", []) if payload.get("rank_catalog", []) is Array else []
    for item in catalog:
        if not item is Dictionary:
            continue
        var item_rank := int(item.get("rank_number", -1))
        var rank_row := PanelContainer.new()
        var row := HBoxContainer.new()
        row.add_theme_constant_override("separation", 8)
        rank_row.add_child(row)
        var rank_label := Label.new()
        rank_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        rank_label.text = "%02d  •  %s" % [item_rank, str(item.get("rank_name", "رتبة"))]
        if bool(item.get("is_current", false)):
            rank_label.text += "  — رتبتك الحالية"
            rank_label.add_theme_color_override("font_color", accent)
        elif bool(item.get("is_next", false)):
            rank_label.text += "  — التالية"
            rank_label.add_theme_color_override("font_color", Color("#79C99A"))
        row.add_child(rank_label)
        var requirement := Label.new()
        var required_points: Variant = item.get("required_points", null)
        requirement.text = "XP %s  •  نقاط %s" % [str(item.get("required_xp", "—")), str(required_points) if required_points != null else "غير مضبوط"]
        requirement.add_theme_color_override("font_color", Color("#AAB3C2"))
        row.add_child(requirement)
        body.add_child(rank_row)

    var close := Button.new()
    close.text = "إغلاق"
    close.custom_minimum_size.y = 44
    close.pressed.connect(func(): ui.window.queue_free())
    column.add_child(close)
    ui.window.popup_centered()


func _show_faction_leave_pending(payload: Dictionary) -> void:
    _show_faction_leave_requests(payload)

func _show_army_command_window() -> void:
    var ui := _army_window("WISE CITY ARMY | نظام القيادة والخدمة")
    var column: VBoxContainer = ui.column
    _army_label(column, "طلبات التجنيد تُرسل إلى الخادم وتخضع لمسار المقابلة الصوتية قبل اعتماد العضوية.")
    var apply := Button.new()
    apply.text = "إرسال طلب انضمام للجيش"
    apply.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("يجب تسجيل الدخول أولاً.")
            return
        var err: Error = ApiClient.sign_faction_recruitment("army")
        if err != OK: _set_status("تعذر إرسال طلب التجنيد: " + str(err))
    )
    column.add_child(apply)
    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): ui.window.queue_free())
    column.add_child(close)
    ui.window.popup_centered()

func _show_army_duty_window() -> void:
    var ui := _army_window("الدوام والإجازة العسكرية", Vector2i(520, 440))
    var column: VBoxContainer = ui.column
    _army_label(column, "حالة الدوام والإجازة تُقرأ وتُحفظ من الخادم.")
    var refresh := Button.new()
    refresh.text = "تحديث حالة الدوام والإجازة"
    refresh.pressed.connect(func():
        ApiClient.fetch_v27_faction_duty_status()
        ApiClient.fetch_faction_leave_status()
    )
    column.add_child(refresh)
    var start := Button.new()
    start.text = "بدء الدوام"
    start.pressed.connect(func():
        var err: Error = ApiClient.start_v27_faction_duty()
        if err != OK: _set_status("تعذر بدء الدوام: " + str(err))
    )
    column.add_child(start)
    var end := Button.new()
    end.text = "إنهاء الدوام وإرجاع العهدة"
    end.pressed.connect(func():
        var err: Error = ApiClient.end_v27_faction_duty()
        if err != OK: _set_status("تعذر إنهاء الدوام: " + str(err))
    )
    column.add_child(end)
    var leave_reason := LineEdit.new()
    leave_reason.placeholder_text = "سبب الإجازة (5 أحرف على الأقل)"
    column.add_child(leave_reason)
    var leave_duration := OptionButton.new()
    leave_duration.add_item("12 ساعة", 12)
    leave_duration.add_item("24 ساعة", 24)
    leave_duration.add_item("3 أيام", 72)
    leave_duration.select(1)
    column.add_child(leave_duration)
    var leave := Button.new()
    leave.text = "إرسال طلب إجازة إلى القيادة"
    leave.pressed.connect(func():
        var err: Error = ApiClient.request_faction_leave(leave_reason.text, leave_duration.get_selected_id())
        if err != OK: _set_status("تعذر إرسال طلب الإجازة: " + str(err))
    )
    column.add_child(leave)
    ApiClient.fetch_v27_faction_duty_status()
    ApiClient.fetch_faction_leave_status()
    ui.window.popup_centered()

func _show_army_training_window() -> void:
    var ui := _army_window("التدريب والاختبارات العسكرية", Vector2i(520, 420))
    var column: VBoxContainer = ui.column
    _army_label(column, "اختر التأهيل المطلوب. الأسئلة والتصحيح وحفظ النتيجة تتم على الخادم؛ لا تُمنح شهادة بنتيجة محلية ثابتة.")
    var courses := [
        {"id":"army_basic","name":"التأهيل العسكري الأساسي"},
        {"id":"army_logistics","name":"تأهيل الإمداد والتموين"},
        {"id":"army_security","name":"أمن المنشآت العسكرية"},
        {"id":"army_field_first_aid","name":"الإسعافات الأولية الميدانية"},
        {"id":"army_operations","name":"إدارة العمليات العسكرية"}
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
    _army_label(column, "الأسطول والتصاريح المتاحة تُحمّل من الخادم وفق الرتبة والوحدة والدوام.")
    var refresh := Button.new()
    refresh.text = "تحميل أسطول الجيش"
    refresh.pressed.connect(func():
        var err: Error = ApiClient.fetch_v27_faction_fleet()
        if err != OK: _set_status("تعذر تحميل أسطول الجيش: " + str(err))
    )
    column.add_child(refresh)
    var err: Error = ApiClient.fetch_v27_faction_fleet()
    if err != OK: _set_status("تعذر تحميل أسطول الجيش: " + str(err))
    ui.window.popup_centered()

func _show_army_missions_window() -> void:
    var ui := _army_window("مهام الجيش اليومية", Vector2i(480, 520))
    var column: VBoxContainer = ui.column
    if ApiClient.access_token.is_empty():
        _army_label(column, "سجّل الدخول أولاً لعرض مهام الجيش.")
        ui.window.popup_centered()
        return
    _army_label(column, "اختر مهمة، نفّذها داخل المدينة أو القاعدة، ثم أرسل تقرير الإنجاز. تظهر المكافأة بعد اعتماد المهمة.")
    var refresh := Button.new()
    refresh.text = "عرض المهام المتاحة"
    refresh.custom_minimum_size.y = 46
    refresh.pressed.connect(func():
        var request_error: Error = ApiClient.fetch_v27_faction_tasks()
        if request_error != OK:
            _set_status("تعذر تحميل مهام الجيش: " + str(request_error))
    )
    column.add_child(refresh)
    var request_error: Error = ApiClient.fetch_v27_faction_tasks()
    if request_error != OK:
        _army_label(column, "تعذر الاتصال بلوحة المهام. حاول التحديث.")
    ui.window.popup_centered()

func _show_army_armory_window() -> void:
    var ui := _army_window("مستودع المعدات حسب الصلاحية", Vector2i(520, 460))
    var column: VBoxContainer = ui.column
    _army_label(column, "المخزون والعهدة الفعلية تُحمّل من الخادم.")
    var refresh := Button.new()
    refresh.text = "تحديث المستودع"
    refresh.pressed.connect(func():
        var err: Error = ApiClient.fetch_v23_armory()
        if err != OK: _set_status("تعذر تحميل المستودع: " + str(err))
    )
    column.add_child(refresh)
    var item_id := LineEdit.new()
    item_id.placeholder_text = "معرّف العنصر لاستلامه أو إرجاعه"
    column.add_child(item_id)
    var quantity := SpinBox.new()
    quantity.min_value = 1
    quantity.max_value = 5
    quantity.value = 1
    column.add_child(quantity)
    var action := OptionButton.new()
    action.add_item("استلام عهدة", 0)
    action.add_item("إرجاع عهدة", 1)
    column.add_child(action)
    var change := Button.new()
    change.text = "تنفيذ حركة العهدة على الخادم"
    change.pressed.connect(func():
        var action_name := "issue" if action.get_selected_id() == 0 else "return"
        var change_error: Error = ApiClient.change_v23_armory(item_id.text.strip_edges(), int(quantity.value), action_name)
        if change_error != OK: _set_status("تعذر تحديث العهدة: " + str(change_error))
    )
    column.add_child(change)
    var records := Button.new()
    records.text = "عرض سجل الخدمة ونقاط الفصيل"
    records.pressed.connect(func():
        ApiClient.fetch_v23_faction_records(50)
        ApiClient.fetch_v41_faction_service_points_ledger(20)
    )
    column.add_child(records)
    var err: Error = ApiClient.fetch_v23_armory()
    if err != OK: _set_status("تعذر تحميل المستودع: " + str(err))
    ui.window.popup_centered()

func _show_army_records_window() -> void:
    var ui := _army_window("سجل الخدمة والمخالفات والعقوبات", Vector2i(650, 620))
    var column: VBoxContainer = ui.column
    _army_label(column, "سجل الخدمة والعقوبات ونقاط الفصيل من السجلات الرسمية.")
    var refresh := Button.new()
    refresh.text = "تحميل السجلات الخادمية"
    refresh.pressed.connect(func():
        ApiClient.fetch_v23_faction_records(50)
        ApiClient.fetch_v41_faction_service_points_ledger(20)
    )
    column.add_child(refresh)
    ApiClient.fetch_v23_faction_records(50)
    ApiClient.fetch_v41_faction_service_points_ledger(20)
    ui.window.popup_centered()

func _show_army_leadership_window() -> void:
    var ui := _army_window("قيادة الجيش والتعيينات", Vector2i(560, 560))
    var column: VBoxContainer = ui.column
    _army_label(column, "الرتب والتعيينات ومراجعة الإجازات تُتحقق وتُحفظ على الخادم.")
    var roster_button := Button.new()
    roster_button.text = "سجل أعضاء الجيش والترقيات والتعيينات"
    roster_button.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("سجّل الدخول لعرض سجل أعضاء الفصيل.")
            return
        pending_faction_command_panel = true
        var roster_error: Error = ApiClient.fetch_v27_faction_roster()
        if roster_error != OK:
            pending_faction_command_panel = false
            _set_status("تعذر تحميل سجل الأعضاء: " + str(roster_error))
    )
    column.add_child(roster_button)
    var leave_requests := Button.new()
    leave_requests.text = "طلبات الإجازة المعلقة"
    leave_requests.pressed.connect(func():
        var err: Error = ApiClient.fetch_pending_faction_leaves()
        if err != OK: _set_status("تعذر تحميل طلبات الإجازة: " + str(err))
    )
    column.add_child(leave_requests)
    var leave_id := LineEdit.new()
    leave_id.placeholder_text = "رقم طلب الإجازة للمراجعة"
    column.add_child(leave_id)
    var review_leave := Button.new()
    review_leave.text = "اعتماد طلب الإجازة"
    review_leave.pressed.connect(func():
        var err: Error = ApiClient.review_faction_leave(int(leave_id.text), "approve")
        if err != OK: _set_status("تعذرت مراجعة طلب الإجازة: " + str(err))
    )
    column.add_child(review_leave)
    var reject_leave := Button.new()
    reject_leave.text = "رفض طلب الإجازة"
    reject_leave.pressed.connect(func():
        var err: Error = ApiClient.review_faction_leave(int(leave_id.text), "reject")
        if err != OK: _set_status("تعذر رفض طلب الإجازة: " + str(err))
    )
    column.add_child(reject_leave)
    var member_id := LineEdit.new()
    member_id.placeholder_text = "رقم حساب العضو لتغيير وحدته"
    column.add_child(member_id)
    var unit_id := LineEdit.new()
    unit_id.placeholder_text = "معرّف الوحدة (infantry / training / logistics)"
    column.add_child(unit_id)
    var assign_unit := Button.new()
    assign_unit.text = "حفظ تعيين الوحدة"
    assign_unit.pressed.connect(func():
        var err: Error = ApiClient.set_v27_faction_member_unit(int(member_id.text), unit_id.text)
        if err != OK: _set_status("تعذر تعيين الوحدة: " + str(err))
    )
    column.add_child(assign_unit)
    var action_id := LineEdit.new()
    action_id.placeholder_text = "رقم حساب العضو للإجراء القيادي"
    column.add_child(action_id)
    var action_reason := LineEdit.new()
    action_reason.placeholder_text = "سبب القرار (5 أحرف على الأقل)"
    column.add_child(action_reason)
    var promote := Button.new()
    promote.text = "ترقية العضو"
    promote.pressed.connect(func():
        var err: Error = ApiClient.manage_v42_faction_member("promote", int(action_id.text), action_reason.text)
        if err != OK: _set_status("تعذرت الترقية: " + str(err))
    )
    column.add_child(promote)
    ui.window.popup_centered()

func _show_army_elevator() -> void:
    var ui := _army_window("مصعد القاعدة العسكرية | تحقق خادمي", Vector2i(420, 300))
    var column: VBoxContainer = ui.column
    var room_ids := ["gate", "base_hall", "command_hall"]
    for floor in range(3):
        var captured_floor := floor
        var button := Button.new()
        button.text = "الطابق " + str(captured_floor)
        button.pressed.connect(func():
            _request_faction_room_access("army", "army_elevator", room_ids[captured_floor], captured_floor)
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
        "armory", "guard_armory":
            if is_instance_valid(faction_armory_panel):
                faction_armory_panel.call("open_for_faction", "republican_guard")
            else:
                _set_status("مستودع الحرس الجمهوري غير جاهز حالياً.")
        "missions": _show_guard_missions_window()
        "permits": _show_guard_permits_window()
        "records": _show_guard_records_window()
        "command": _show_guard_command_window()
        "civilian_prison": _show_guard_custody_window("civilian")
        "government_prison": _show_guard_custody_window("government")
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
    var discipline_account := LineEdit.new()
    discipline_account.placeholder_text = "رقم حساب اللاعب لعرض سجله التأديبي"
    discipline_account.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(discipline_account)
    var view_record := Button.new()
    view_record.text = "عرض سجل مخالفات وسجن اللاعب"
    view_record.pressed.connect(func():
        _guard_request_status("السجل التأديبي", ApiClient.fetch_guard_discipline_profile(int(discipline_account.text))))
    column.add_child(view_record)
    var dismissal_reason := LineEdit.new()
    dismissal_reason.placeholder_text = "سبب الفصل النهائي (5 أحرف على الأقل)"
    column.add_child(dismissal_reason)
    var dismiss := Button.new()
    dismiss.text = "فصل عضو من الحرس نهائياً"
    dismiss.pressed.connect(func():
        _guard_request_status("الفصل النهائي", ApiClient.dismiss_guard_member(int(discipline_account.text), dismissal_reason.text)))
    column.add_child(dismiss)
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

func _show_guard_discipline_profile(payload: Dictionary) -> void:
    var ui := _guard_window("الملف التأديبي | سجل الحرس الجمهوري", Vector2i(620, 520))
    var column: VBoxContainer = ui.column
    _guard_label(column, "الحساب: #%s" % str(payload.get("account_id", "")))
    _guard_label(column, "الشهر الحالي: %s" % str(payload.get("month", "")))
    _guard_label(column, "مرات دخول سجن الحرس هذا الشهر: %s" % str(payload.get("monthly_guard_jail_count", 0)))
    _guard_label(column, "مخالفات الحرس هذا الشهر: %s" % str(payload.get("monthly_guard_fine_count", 0)))
    _guard_label(column, "دخول السجن خلال آخر 7 أيام: %s / 5" % str(payload.get("weekly_guard_jail_count", 0)))
    _guard_label(column, "مخالفات اليوم: %s / 5" % str(payload.get("daily_guard_fine_count", 0)))
    var events: Array = payload.get("monthly_events", [])
    _guard_label(column, "تفاصيل الأحداث المسجلة لهذا الشهر:")
    for event in events:
        if event is Dictionary:
            var event_name := "دخول سجن" if str(event.get("type", "")) == "guard_jail" else "مخالفة"
            _guard_label(column, "%s | %s" % [event_name, str(event.get("created_at", ""))])
    ui.window.popup_centered()


func _show_guard_wanted(payload: Dictionary) -> void:
    var ui := _guard_window("قائمة المطلوبين | الحرس الجمهوري", Vector2i(620, 560))
    var column: VBoxContainer = ui.column
    var items: Array = payload.get("items", [])
    if items.is_empty():
        _guard_label(column, "لا توجد أسماء مطلوبة حالياً في السجل.")
    for item in items:
        if not item is Dictionary: continue
        _guard_label(column, "الحساب #%d | %s | درجة المطلوبية: %d | الفصيل: %s" % [
            int(item.get("account_id", item.get("target_account_id", 0))),
            str(item.get("display_name", "لا يوجد اسم")),
            int(item.get("wanted_level", item.get("severity", 0))),
            str(item.get("faction", "مدني")),
        ])
    ui.window.popup_centered()


func _show_guard_custody_window(prison_type: String) -> void:
    var title := "سجن المواطنين | الحرس الجمهوري" if prison_type == "civilian" else "السجن الحكومي | الحرس الجمهوري"
    var ui := _guard_window(title, Vector2i(620, 570))
    var column: VBoxContainer = ui.column
    _guard_label(column, "التوقيف يتطلب عضوية حرس نشطة ورتبة مخولة، وتقييد الهدف أولاً. السعة مستقلة ويحددها الخادم.")
    var target := LineEdit.new()
    target.placeholder_text = "رقم حساب اللاعب المستهدف"
    target.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(target)
    var reason := LineEdit.new()
    reason.placeholder_text = "سبب التوقيف الموثق (5 أحرف على الأقل)"
    column.add_child(reason)
    var duration := OptionButton.new()
    duration.add_item("10 دقائق", 10)
    duration.add_item("20 دقيقة", 20)
    duration.add_item("40 دقيقة", 40)
    column.add_child(duration)
    _guard_label(column, "عقوبات الحرس الجمهوري مضاعفة ×2 عن الشرطة: 10 أو 20 أو 40 دقيقة، ويثبت الخادم المدة والغرامة.")
    var fine_amount := SpinBox.new()
    fine_amount.min_value = 100
    fine_amount.max_value = 100000
    fine_amount.step = 100
    fine_amount.value = 1000
    fine_amount.suffix = " WC$"
    column.add_child(fine_amount)
    var fine := Button.new()
    fine.text = "إصدار مخالفة مالية"
    fine.pressed.connect(func():
        var error_code: Error = ApiClient.issue_v23_police_fine(int(target.text), reason.text, int(fine_amount.value))
        _guard_request_status("إصدار مخالفة مالية", error_code))
    column.add_child(fine)
    var cuff := Button.new()
    cuff.text = "تقييد اللاعب بالأصفاد"
    cuff.pressed.connect(func():
        var account_id := int(target.text)
        var error_code: Error = ApiClient.police_set_restraint(account_id, "cuff", reason.text)
        _guard_request_status("تقييد اللاعب", error_code))
    column.add_child(cuff)
    var uncuff := Button.new()
    uncuff.text = "فك الأصفاد"
    uncuff.pressed.connect(func():
        var error_code: Error = ApiClient.police_set_restraint(int(target.text), "uncuff", reason.text)
        _guard_request_status("فك الأصفاد", error_code))
    column.add_child(uncuff)
    var wanted := Button.new()
    wanted.text = "تحديث المطلوبية إلى المستوى 3"
    wanted.pressed.connect(func():
        var error_code: Error = ApiClient.update_police_wanted(int(target.text), 3, reason.text)
        _guard_request_status("تحديث المطلوبية", error_code))
    column.add_child(wanted)
    var arrest := Button.new()
    arrest.text = "نقل إلى هذا السجن"
    arrest.pressed.connect(func():
        var error_code: Error = ApiClient.transfer_player_to_custody(int(target.text), prison_type, reason.text, duration.get_selected_id())
        _guard_request_status("نقل إلى السجن", error_code))
    column.add_child(arrest)
    var roster := Button.new()
    roster.text = "عرض قائمة المطلوبين"
    roster.pressed.connect(func():
        var error_code: Error = ApiClient.fetch_police_wanted()
        _guard_request_status("قائمة المطلوبين", error_code))
    column.add_child(roster)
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
    var leave_reason := LineEdit.new()
    leave_reason.placeholder_text = "سبب الإجازة (5 أحرف على الأقل)"
    column.add_child(leave_reason)
    var leave_duration := OptionButton.new()
    leave_duration.add_item("12 ساعة", 12)
    leave_duration.add_item("24 ساعة", 24)
    leave_duration.add_item("3 أيام", 72)
    leave_duration.select(1)
    column.add_child(leave_duration)
    var leave_request := Button.new()
    leave_request.text = "إرسال طلب إجازة إلى قيادة الحرس"
    leave_request.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("طلب الإجازة يتطلب تسجيل الدخول.")
            return
        if leave_reason.text.strip_edges().length() < 5:
            _set_status("اكتب سبباً واضحاً لا يقل عن 5 أحرف.")
            return
        var leave_error: Error = ApiClient.request_faction_leave(leave_reason.text.strip_edges(), leave_duration.get_selected_id())
        if leave_error != OK:
            _set_status("تعذر إرسال طلب الإجازة: " + str(leave_error))
        else:
            _set_status("أُرسل طلب الإجازة إلى قيادة الحرس للمراجعة.")
    )
    column.add_child(leave_request)
    var leave_status := Button.new()
    leave_status.text = "تحديث حالة الإجازة"
    leave_status.pressed.connect(func(): _guard_request_status("حالة الإجازة", ApiClient.fetch_faction_leave_status()))
    column.add_child(leave_status)
    var pending_leaves := Button.new()
    pending_leaves.text = "طلبات الإجازة المعلقة للقيادة"
    pending_leaves.pressed.connect(func(): _guard_request_status("طلبات الإجازة", ApiClient.fetch_pending_faction_leaves()))
    column.add_child(pending_leaves)
    var roster_button := Button.new()
    roster_button.text = "سجل أعضاء الحرس والتعيينات"
    roster_button.pressed.connect(func():
        if ApiClient.access_token.is_empty():
            _set_status("سجّل الدخول لعرض سجل أعضاء الفصيل.")
            return
        pending_faction_command_panel = true
        var roster_error: Error = ApiClient.fetch_v27_faction_roster()
        if roster_error != OK:
            pending_faction_command_panel = false
            _set_status("تعذر تحميل سجل الأعضاء: " + str(roster_error))
    )
    column.add_child(roster_button)
    var courses := [
        {"id":"guard_security","name":"تأهيل حراسة المنشآت"},
        {"id":"guard_convoy","name":"تأهيل المرافقة والمواكب"},
        {"id":"guard_operations","name":"إدارة عمليات الحرس"}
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
    var ui := _guard_window("مصعد مرافق الحرس | تحقق خادمي", Vector2i(420, 300))
    var column: VBoxContainer = ui.column
    var room_ids := ["reception", "service_hall", "upper_hall"]
    for floor in range(3):
        var captured_floor := floor
        var button := Button.new()
        button.text = "الطابق " + str(captured_floor)
        button.pressed.connect(func():
            _request_faction_room_access("republican_guard", "guard_elevator", room_ids[captured_floor], captured_floor)
            ui.window.queue_free()
        )
        column.add_child(button)
    ui.window.popup_centered()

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
        Vector3(36, 0, 36), Vector3(-36, 0, 36), Vector3(36, 0, -36),
        Vector3(-36, 0, -36), Vector3(84, 0, 12), Vector3(-84, 0, 12),
        Vector3(84, 0, -12), Vector3(-84, 0, -12), Vector3(108, 0, 12),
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
func set_capture_mode(enabled: bool) -> void:
    capture_mode = enabled
    if enabled:
        _hidden_for_capture.clear()
        for node in get_tree().root.find_children("*", "CanvasLayer", true, false):
            var layer := node as CanvasLayer
            if is_instance_valid(layer) and layer.visible:
                _hidden_for_capture.append(layer)
                layer.visible = false
        return
    for layer in _hidden_for_capture:
        if is_instance_valid(layer):
            layer.visible = true
    _hidden_for_capture.clear()


func _open_faction_finance_panel() -> void:
    var finance_script := load("res://scripts/ui/faction_finance_panel.gd")
    if finance_script == null:
        _set_status("تعذر تحميل لوحة الخزينة والمستودعات.")
        return
    var finance_window := Window.new()
    finance_window.set_script(finance_script)
    add_child(finance_window)
    finance_window.popup_centered()


func _on_wise_city_ui_node_added(node: Node) -> void:
    if node is Control:
        call_deferred("_apply_wise_city_ui_theme", node)

func _apply_wise_city_ui_theme(node: Node) -> void:
    if not is_instance_valid(node) or not (node is Control):
        return
    var ancestor := node.get_parent()
    var is_visual_root := node is PanelContainer or node is Panel or node is MarginContainer or node is VBoxContainer or node is ScrollContainer or node is TabContainer
    while ancestor != null:
        if ancestor.has_meta("wise_city_faction_id"):
            return # The branded root already styles its complete subtree.
        if is_visual_root and (ancestor is CanvasLayer or ancestor is Window or ancestor == self):
            UI_THEME.apply(node, "", true)
            return
        ancestor = ancestor.get_parent()

