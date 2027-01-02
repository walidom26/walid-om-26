extends Node
## REST bridge to the WISE CITY backend. Configure the public HTTPS API URL before deployment.
signal request_finished(operation: String, success: bool, payload: Dictionary)
signal request_started(operation: String)
signal live_player_update(account_id: int, position: Vector3, heading: float, animation_state: String)
signal live_player_avatar(account_id: int, avatar: Dictionary)
signal world_connection_changed(connected: bool)
signal admin_notification(action: String, reason: String, duration_seconds: int)
signal custody_notice(source_faction: String, reason: String, duration_seconds: int, facility: String)
signal admin_teleport_received(position: Vector3)
signal world_chat_received(channel: String, account_id: int, message: String, sender_name: String)
signal world_player_left(account_id: int)
signal world_protocol_notice(kind: String, payload: Dictionary)
signal phone_call_invite_received(call_id: int, caller_account_id: int, expires_at: int)
signal phone_call_status_received(call_id: int, status: String, actor_account_id: int)
signal multiplayer_servers_received(servers: Array)
signal faction_payroll_received(amount: int, xp_amount: int)
const CONFIG_PATH := "user://wise_city_connection.cfg"
var api_base_url := ""
var access_token := ""
var global_access_token := ""
var current_account_id := 0
var _http: HTTPRequest
var _pending_operation := ""
var _request_queue: Array[Dictionary] = []
var _world_socket := WebSocketPeer.new()
var _world_room := "main"
var _world_was_connected := false
var _last_world_send := 0.0
var _world_wanted := false
var _world_retry_at := 0.0
var _world_retry_seconds := 1.0
var _world_seq := 0
var _world_ping_at := 0.0
var _world_rtt_ms := -1.0
var _world_last_ping_nonce := ""
var _world_last_ping_msec := 0
var selected_server_id := "main"
var selected_server_ws_url := ""
var connected_server_id := ""
var active_job_run_id := 0
var _last_progression_distance_km := -1
var active_v22_job_run_id := 0
var active_v22_job_stage := 0
var active_v22_job_waypoint: Dictionary = {}
var active_v27_faction_lease_token := ""
var active_gang_hq_session_token := ""
var _pending_gang_fleet_requests: Dictionary = {}
var _pending_v79_treasury_request_key := ""
var _pending_v79_treasury_amount := 0
var _pending_v79_treasury_reason := ""
var _faction_payroll_active := false
var _faction_payroll_poll_at := 0.0
var _faction_payroll_request_pending := false

func has_authenticated_session() -> bool:
    return not access_token.strip_edges().is_empty()

func _ready() -> void:
    api_base_url = str(ProjectSettings.get_setting("wise_city/api_base_url", "")).strip_edges().trim_suffix("/")
    set_process(true)
    _http = HTTPRequest.new()
    _http.timeout = 60.0
    add_child(_http)
    _http.request_completed.connect(_on_request_completed)
    _load_config()
    if has_authenticated_session():
        fetch_faction_membership()

func _is_valid_server_url(url: String) -> bool:
    var clean := url.strip_edges().trim_suffix("/")
    if clean.is_empty() or clean.contains(" ") or clean.contains("?") or clean.contains("#"):
        return false
    var scheme := ""
    if clean.begins_with("https://"):
        scheme = "https://"
    elif clean.begins_with("http://"):
        scheme = "http://"
    else:
        return false
    var remainder := clean.substr(scheme.length())
    var authority := remainder.split("/", false, 1)[0]
    if authority.is_empty() or authority.contains("@") or authority.contains("\\"):
        return false
    var host := authority
    if authority.contains(":"):
        var authority_parts := authority.split(":")
        if authority_parts.size() != 2 or not authority_parts[1].is_valid_int():
            return false
        var port := int(authority_parts[1])
        if port < 1 or port > 65535:
            return false
        host = authority_parts[0]
    host = host.to_lower()
    if host.is_empty() or host.begins_with(".") or host.ends_with(".") or host.contains(".."):
        return false
    for character in host:
        if not (character >= "a" and character <= "z") and not (character >= "0" and character <= "9") and character != "." and character != "-":
            return false
    if scheme == "http://" and host not in ["localhost", "127.0.0.1"]:
        return false
    return true

func configure_server(url: String) -> bool:
    var clean := url.strip_edges().trim_suffix("/")
    if not clean.begins_with("https://") and not clean.begins_with("http://"):
        return false
    if not _is_valid_server_url(clean):
        return false
    if clean != api_base_url and _http != null and _http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
        # Do not let an in-flight response from the old host populate the new host's session.
        return false
    if clean != api_base_url:
        # Never send credentials or a faction lease from the old host to a new server.
        stop_world_session()
        selected_server_id = "main"
        selected_server_ws_url = ""
        connected_server_id = ""
        access_token = ""
        global_access_token = ""
        active_job_run_id = 0
        active_v22_job_run_id = 0
        active_v22_job_stage = 0
        active_v27_faction_lease_token = ""
        active_gang_hq_session_token = ""
    api_base_url = clean
    _save_config()
    return true
func register_account(email: String, password: String, _display_name: String = "") -> Error:
    return _send("register", "/auth/register", HTTPClient.METHOD_POST, {"email":email,"password":password}, false)

func login(email: String, password: String) -> Error:
    return _send("login", "/auth/login", HTTPClient.METHOD_POST, {"email":email,"password":password}, false)

func fetch_characters() -> Error:
    return _send_user("characters", "/account/characters", HTTPClient.METHOD_GET, {})

func create_character(display_name: String) -> Error:
    if selected_server_id.is_empty() or display_name.strip_edges().length() < 3:
        return ERR_INVALID_PARAMETER
    return _send_user("character_create", "/account/characters", HTTPClient.METHOD_POST, {"server_id":selected_server_id,"display_name":display_name.strip_edges()})

func select_character(server_id: String) -> Error:
    if server_id.is_empty(): return ERR_INVALID_PARAMETER
    return _send_user("character_select", "/account/characters/select", HTTPClient.METHOD_POST, {"server_id":server_id})

func check_server_health() -> Error:
    if api_base_url.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    return _send("health_check", "/ready", HTTPClient.METHOD_GET, {}, false)

func fetch_profile() -> Error:
    return _send("profile", "/me", HTTPClient.METHOD_GET, {}, true)

func transfer_bank(recipient_email: String, amount: int, reason: String = "Player transfer") -> Error:
    if amount <= 0:
        return ERR_INVALID_PARAMETER
    return _send("transfer", "/wallet/transfer", HTTPClient.METHOD_POST, {"recipient_email":recipient_email,"amount":amount,"reason":reason}, true)

func save_player_position(position: Vector3, heading: float) -> Error:
    return _send("save_position", "/player/position", HTTPClient.METHOD_PUT, {"x":position.x,"y":position.y,"z":position.z,"heading":heading}, true)

func fetch_jobs() -> Error:
    return _send("jobs", "/jobs", HTTPClient.METHOD_GET, {}, false)

func accept_job(job_id: String) -> Error:
    return _send("accept_job", "/jobs/accept", HTTPClient.METHOD_POST, {"job_id":job_id}, true)

func start_job(job_id: String = "") -> Error:
    var payload := {"job_id":job_id} if not job_id.is_empty() else {}
    return _send("start_job", "/jobs/start", HTTPClient.METHOD_POST, payload, true)

func complete_job() -> Error:
    if active_job_run_id <= 0: return ERR_DOES_NOT_EXIST
    return _send("complete_job", "/jobs/complete", HTTPClient.METHOD_POST, {"run_id":active_job_run_id}, true)

func abandon_job() -> Error:
    if active_job_run_id <= 0: return ERR_DOES_NOT_EXIST
    return _send("abandon_job", "/jobs/abandon", HTTPClient.METHOD_POST, {"run_id":active_job_run_id}, true)

func fetch_needs() -> Error:
    return _send("needs", "/needs", HTTPClient.METHOD_GET, {}, true)

func fetch_progression() -> Error:
    return _send("progression", "/me/progression", HTTPClient.METHOD_GET, {}, true)

func set_progression_title(achievement_id: String) -> Error:
    if achievement_id.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    return _send("progression_title", "/me/progression/title", HTTPClient.METHOD_PATCH, {"achievement_id":achievement_id}, true)

func use_inventory_item(item_id: String) -> Error:
    if item_id.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    return _send("use_item", "/inventory/use", HTTPClient.METHOD_POST, {"item_id":item_id.strip_edges()}, true)

func set_owned_vehicle_lock(vehicle_id: int, locked: bool, lease_token: String = "") -> Error:
    if vehicle_id <= 0: return ERR_INVALID_PARAMETER
    var body := {"locked":locked}
    if lease_token.length() >= 32: body["lease_token"] = lease_token
    return _send("vehicle_lock", "/vehicles/" + str(vehicle_id) + "/lock", HTTPClient.METHOD_PATCH, body, true)

func service_owned_vehicle(vehicle_id: int, action: String) -> Error:
    if vehicle_id <= 0 or not action in ["repair","refuel"]: return ERR_INVALID_PARAMETER
    return _send("vehicle_service", "/vehicles/" + str(vehicle_id) + "/service", HTTPClient.METHOD_POST, {"action":action}, true)

func police_update_wanted(target_account_id: int, level: int, reason: String) -> Error:
    if target_account_id <= 0 or level < 0 or level > 5 or reason.strip_edges().length() < 5: return ERR_INVALID_PARAMETER
    return _send("police_wanted", "/police/wanted", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"level":level,"reason":reason.strip_edges()}, true)

func police_transfer_to_custody(target_account_id: int, prison_type: String, reason: String, duration_minutes: int) -> Error:
    if target_account_id <= 0 or not prison_type in ["civilian","government"] or reason.strip_edges().length() < 5 or duration_minutes < 1: return ERR_INVALID_PARAMETER
    return _send("police_custody", "/police/custody", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"prison_type":prison_type,"reason":reason.strip_edges(),"duration_minutes":duration_minutes}, true)

func apply_to_faction(faction_id: String, contract_accepted: bool = false) -> Error:
    # Compatibility wrapper; never auto-accept the trainee contract.
    return sign_faction_recruitment(faction_id, contract_accepted)

func fetch_admin_faction_applications() -> Error:
    return _send("admin_faction_applications", "/admin/faction-applications", HTTPClient.METHOD_GET, {}, true)

func review_admin_faction_application(application_id: int, status: String) -> Error:
    if application_id <= 0 or not status in ["approved", "rejected"]: return ERR_INVALID_PARAMETER
    return _send("admin_faction_application_review", "/admin/faction-applications/" + str(application_id), HTTPClient.METHOD_PATCH, {"status":status}, true)

func fetch_v41_faction_members(search_text: String = "", status: String = "all", sort: String = "rank_desc", page: int = 1, per_page: int = 25) -> Error:
    if not status in ["all", "online", "offline"] or not sort in ["rank_desc", "rank_asc", "name_asc", "name_desc"] or page < 1:
        return ERR_INVALID_PARAMETER
    var query := "?search=" + search_text.strip_edges().uri_encode() + "&status=" + status + "&sort=" + sort + "&page=" + str(page) + "&per_page=" + str(clampi(per_page, 1, 50))
    return _send("v41_faction_members", "/v41/factions/members" + query, HTTPClient.METHOD_GET, {}, true)

func fetch_v41_faction_progression() -> Error:
    return _send("v41_faction_progression", "/v41/factions/progression", HTTPClient.METHOD_GET, {}, true)

func fetch_v41_faction_units() -> Error:
    return _send("v41_faction_units", "/v41/factions/units", HTTPClient.METHOD_GET, {}, true)

func fetch_v41_faction_leadership_report(limit: int = 50) -> Error:
    return _send("v41_faction_leadership_report", "/v41/factions/leadership-report?limit=" + str(clampi(limit, 1, 100)), HTTPClient.METHOD_GET, {}, true)

func fetch_v41_faction_career(limit: int = 12) -> Error:
    return _send("v41_faction_career", "/v41/factions/career?limit=" + str(clampi(limit, 1, 30)), HTTPClient.METHOD_GET, {}, true)

func fetch_v41_faction_service_points_ledger(limit: int = 10) -> Error:
    return _send("v41_faction_service_points_ledger", "/v41/factions/service-points/ledger?limit=" + str(clampi(limit, 1, 50)), HTTPClient.METHOD_GET, {}, true)

func manage_v42_faction_member(action: String, target_account_id: int, reason: String) -> Error:
    var routes := {
        "add": "/v42/factions/members/add",
        "promote": "/v42/factions/members/promote",
        "demote": "/v42/factions/members/demote",
        "reprimand": "/v42/factions/members/reprimand",
        "resign": "/v42/factions/members/resign",
        "expel": "/v42/factions/members/expel",
        "expel_permanent": "/v42/factions/members/expel-permanent"
    }
    if not routes.has(action) or target_account_id <= 0 or reason.strip_edges().length() < 5:
        return ERR_INVALID_PARAMETER
    return _send("v42_faction_member_" + action, routes[action], HTTPClient.METHOD_POST,
        {"target_account_id": target_account_id, "reason": reason.strip_edges()}, true)



func fetch_v42_faction_audit(limit: int = 50) -> Error:
    return _send("v42_faction_audit", "/v42/factions/audit?limit=" + str(clampi(limit, 1, 100)), HTTPClient.METHOD_GET, {}, true)

func start_v42_self_resignation(reason: String = "") -> Error:
    var clean_reason := reason.strip_edges()
    if clean_reason.is_empty():
        clean_reason = "استقالة ذاتية بطلب اللاعب"
    if clean_reason.length() < 5 or clean_reason.length() > 300:
        return ERR_INVALID_PARAMETER
    return _send("v42_self_resignation_start", "/v42/factions/self/resignation/start", HTTPClient.METHOD_POST, {"reason":clean_reason}, true)

func confirm_v42_self_resignation(intent_id: int) -> Error:
    if intent_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v42_self_resignation_confirm", "/v42/factions/self/resignation/confirm", HTTPClient.METHOD_POST, {"intent_id": intent_id}, true)

func start_v42_faction_leave() -> Error:
    return _send("v42_faction_leave_start", "/v42/factions/leave-requests/start", HTTPClient.METHOD_POST, {}, true)

func confirm_v42_faction_leave(intent_id: int) -> Error:
    if intent_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v42_faction_leave_confirm", "/v42/factions/leave-requests/confirm", HTTPClient.METHOD_POST, {"intent_id": intent_id}, true)

func fetch_v42_faction_leave_requests() -> Error:
    return _send("v42_faction_leave_requests", "/v42/factions/leave-requests", HTTPClient.METHOD_GET, {}, true)

func fetch_v42_faction_leave_status() -> Error:
    return _send("v42_faction_leave_me", "/v42/factions/leave/me", HTTPClient.METHOD_GET, {}, true)

func decide_v42_faction_leave_request(request_id: int, decision: String, duration_seconds: int = 0) -> Error:
    if request_id <= 0 or not decision in ["approve", "reject"]:
        return ERR_INVALID_PARAMETER
    if decision == "approve" and not duration_seconds in [43200, 86400, 259200]:
        return ERR_INVALID_PARAMETER
    return _send("v42_faction_leave_decision", "/v42/factions/leave-requests/" + str(request_id) + "/decision",
        HTTPClient.METHOD_POST, {"decision": decision, "duration_seconds": duration_seconds}, true)


func fetch_v23_faction_catalog() -> Error:
    return _send("v23_faction_catalog", "/v23/factions/catalog", HTTPClient.METHOD_GET, {}, false)

func fetch_v27_faction_tasks() -> Error:
    return _send("v27_faction_tasks", "/v27/factions/tasks", HTTPClient.METHOD_GET, {}, true)

func claim_v27_faction_task(task_id: int) -> Error:
    if task_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v27_faction_task_claim", "/v27/factions/tasks/claim", HTTPClient.METHOD_POST, {"task_id":task_id}, true)

func complete_v27_faction_task(task_id: int, report: String) -> Error:
    if task_id <= 0 or report.strip_edges().length() < 5: return ERR_INVALID_PARAMETER
    return _send("v27_faction_task_complete", "/v27/factions/tasks/complete", HTTPClient.METHOD_POST, {"task_id":task_id,"report":report.strip_edges()}, true)

func review_v27_faction_task(task_id: int, decision: String, reason: String) -> Error:
    var clean_reason := reason.strip_edges()
    if task_id <= 0 or not decision in ["approve", "reject"] or clean_reason.length() < 5:
        return ERR_INVALID_PARAMETER
    return _send("v27_faction_task_review", "/v27/factions/tasks/review", HTTPClient.METHOD_POST,
        {"task_id":task_id,"decision":decision,"reason":clean_reason}, true)

func start_v27_faction_duty() -> Error:
    return _send("v27_faction_duty_start", "/v27/factions/duty/start", HTTPClient.METHOD_POST, {}, true)

func end_v27_faction_duty() -> Error:
    return _send("v27_faction_duty_end", "/v27/factions/duty/end", HTTPClient.METHOD_POST, {}, true)

func fetch_v27_faction_duty_status() -> Error:
    return _send("v27_faction_duty_status", "/v27/factions/duty/status", HTTPClient.METHOD_GET, {}, true)

func fetch_v27_faction_roster() -> Error:
    return _send("v27_faction_roster", "/v27/factions/roster", HTTPClient.METHOD_GET, {}, true)

func set_v27_faction_member_rank(account_id: int, rank: int) -> Error:
    # Public/gameplay ranks are zero-based (0..13); legacy backend storage is one-based.
    if account_id <= 0 or rank < 0 or rank > 13: return ERR_INVALID_PARAMETER
    return _send("v27_faction_rank_update", "/v27/factions/members/rank", HTTPClient.METHOD_PATCH, {"account_id":account_id,"rank":rank + 1}, true)

func set_v27_faction_member_unit(account_id: int, unit_id: String) -> Error:
    if account_id <= 0 or unit_id.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    return _send("v27_faction_unit_update", "/v27/factions/members/unit", HTTPClient.METHOD_PATCH, {"account_id":account_id,"unit_id":unit_id.strip_edges()}, true)

func dismiss_v27_faction_member(account_id: int, reason: String) -> Error:
    var clean_reason := reason.strip_edges()
    if account_id <= 0 or clean_reason.length() < 5 or clean_reason.length() > 300: return ERR_INVALID_PARAMETER
    return _send("v28_faction_member_dismiss", "/v27/factions/members/dismiss", HTTPClient.METHOD_POST, {"account_id":account_id,"reason":clean_reason}, true)

func fetch_v27_faction_catalog() -> Error:
    return _send("v27_faction_catalog", "/v27/factions/catalog", HTTPClient.METHOD_GET, {}, false)

func fetch_v40_faction_catalog() -> Error:
    return _send("v40_faction_catalog", "/v40/factions/catalog", HTTPClient.METHOD_GET, {}, false)

func fetch_v40_faction_profile() -> Error:
    return _send("v40_faction_profile", "/v40/factions/profile", HTTPClient.METHOD_GET, {}, true)

func appoint_v40_faction_member(account_id: int, rank: int, unit_id: String, reason: String, assignment: String = "", mission_profile: String = "standard") -> Error:
    var clean_unit := unit_id.strip_edges()
    var clean_reason := reason.strip_edges()
    # Translate public rank 0..13 to the legacy one-based membership value.
    if account_id <= 0 or rank < 0 or rank > 13 or clean_unit.is_empty() or clean_reason.length() < 5 or clean_reason.length() > 300:
        return ERR_INVALID_PARAMETER
    return _send("v40_faction_appoint", "/v40/factions/members/appoint", HTTPClient.METHOD_POST, {"account_id":account_id,"rank":rank + 1,"unit_id":clean_unit,"assignment":assignment.strip_edges(),"mission_profile":mission_profile.strip_edges(),"reason":clean_reason}, true)

func refresh_v40_official_uniform(force: bool = false) -> Error:
    return _send("v40_uniform_refresh", "/v40/factions/uniform/refresh", HTTPClient.METHOD_POST, {"force":force}, true)

func fetch_v40_faction_records(limit: int = 100) -> Error:
    return _send("v40_faction_records", "/v40/factions/records?limit=" + str(clampi(limit,1,200)), HTTPClient.METHOD_GET, {}, true)

func fetch_v27_faction_facilities() -> Error:
    return _send("v27_faction_facilities", "/v27/factions/facilities", HTTPClient.METHOD_GET, {}, false)

func check_v27_faction_room_access(faction_id: String, room_id: String) -> Error:
    var allowed_factions := ["police", "army", "republican_guard", "ems", "government", "mechanic", "taxi", "media", "gang"]
    var clean_room := room_id.strip_edges()
    if not faction_id in allowed_factions or clean_room.is_empty() or clean_room.length() > 48: return ERR_INVALID_PARAMETER
    return _send("v27_faction_room_access", "/v27/factions/rooms/access", HTTPClient.METHOD_POST, {"faction_id":faction_id,"room_id":clean_room}, true)

func fetch_v27_faction_facility(faction_id: String) -> Error:
    if not faction_id in ["police", "army", "republican_guard", "ems", "government", "mechanic", "taxi", "media", "gang"]: return ERR_INVALID_PARAMETER
    return _send("v27_faction_facility", "/v27/factions/facility/" + faction_id, HTTPClient.METHOD_GET, {}, true)

func fetch_v27_faction_fleet() -> Error:
    return _send("v27_faction_fleet", "/v27/factions/fleet", HTTPClient.METHOD_GET, {}, true)

func checkout_v27_faction_vehicle(model_id: String) -> Error:
    if model_id.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    return _send("v27_faction_vehicle_checkout", "/v27/factions/vehicles/checkout", HTTPClient.METHOD_POST, {"model_id":model_id.strip_edges()}, true)

func return_v27_faction_vehicle() -> Error:
    if active_v27_faction_lease_token.length() < 32: return ERR_DOES_NOT_EXIST
    return _send("v27_faction_vehicle_return", "/v27/factions/vehicles/return", HTTPClient.METHOD_POST, {"lease_token":active_v27_faction_lease_token}, true)

func fetch_v27_faction_animation_catalog() -> Error:
    return _send("v27_faction_animation_catalog", "/v27/factions/animation-catalog", HTTPClient.METHOD_GET, {}, false)

func fetch_v23_faction_overview() -> Error:
    return _send("v23_faction_overview", "/v23/factions/overview", HTTPClient.METHOD_GET, {}, true)

func fetch_v23_training_exam(course_id: String) -> Error:
    return _send("v23_training_exam", "/v23/factions/training/" + course_id.uri_encode(), HTTPClient.METHOD_GET, {}, true)

func submit_v23_training_exam(course_id: String, answers: Dictionary) -> Error:
    return _send("v23_training_submit", "/v23/factions/training/" + course_id.uri_encode() + "/submit", HTTPClient.METHOD_POST, {"answers":answers}, true)

func fetch_v23_police_equipment_catalog() -> Error:
    return _send("v23_police_equipment_catalog", "/v23/police/equipment/catalog", HTTPClient.METHOD_GET, {}, true)

func purchase_v23_police_equipment(item_id: String) -> Error:
    if not item_id in ["radio", "body_armor", "service_pistol", "taser", "swat_carbine"]: return ERR_INVALID_PARAMETER
    return _send("v23_police_equipment_purchase", "/v23/police/equipment/purchase", HTTPClient.METHOD_POST, {"item_id":item_id,"quantity":1}, true)

func issue_v23_police_equipment(item_id: String, quantity: int = 1) -> Error:
    if not item_id in ["radio", "body_armor", "service_pistol", "taser", "swat_carbine"] or quantity < 1 or quantity > 5: return ERR_INVALID_PARAMETER
    return _send("v23_police_equipment_issue", "/v23/police/equipment/issue", HTTPClient.METHOD_POST, {"item_id":item_id,"quantity":quantity}, true)

func return_v23_police_equipment(item_id: String) -> Error:
    if not item_id in ["radio", "body_armor", "service_pistol", "taser", "swat_carbine"]: return ERR_INVALID_PARAMETER
    return _send("v23_police_equipment_return", "/v23/police/equipment/return", HTTPClient.METHOD_POST, {"item_id":item_id,"quantity":1}, true)

func fetch_v23_police_points() -> Error:
    return _send("v23_police_points", "/v23/police/points", HTTPClient.METHOD_GET, {}, true)

func fetch_v23_police_warrants() -> Error:
    return _send("v23_police_warrants", "/v23/police/warrants", HTTPClient.METHOD_GET, {}, true)

func manage_v23_police_warrant(target_account_id: int, reason: String, severity: int = 1, action: String = "issue") -> Error:
    var clean := reason.strip_edges()
    if target_account_id <= 0 or clean.length() < 5 or clean.length() > 500 or severity < 1 or severity > 5 or not action in ["issue", "close"]: return ERR_INVALID_PARAMETER
    return _send("v23_police_warrant", "/v23/police/warrants", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"reason":clean,"severity":severity,"action":action}, true)

func fetch_v23_police_custody_self() -> Error:
    return _send("v23_police_custody_self", "/v23/police/custody/me", HTTPClient.METHOD_GET, {}, true)

func fetch_v23_police_custody_roster() -> Error:
    return _send("v23_police_custody_roster", "/v23/police/custody", HTTPClient.METHOD_GET, {}, true)

func book_v23_police_custody(target_account_id: int, reason: String, duration_seconds: int) -> Error:
    var clean := reason.strip_edges()
    if target_account_id <= 0 or clean.length() < 5 or clean.length() > 500 or duration_seconds < 60 or duration_seconds > 86400: return ERR_INVALID_PARAMETER
    return _send("v23_police_custody_book", "/v23/police/custody", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"reason":clean,"duration_seconds":duration_seconds}, true)

func surrender_v23_police_custody() -> Error:
    return _send("v23_police_custody_surrender", "/v23/police/custody/surrender", HTTPClient.METHOD_POST, {}, true)

func release_v23_police_custody(target_account_id: int) -> Error:
    if target_account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v23_police_custody_release", "/v23/police/custody/%d/release" % target_account_id, HTTPClient.METHOD_POST, {}, true)

func perform_v23_police_action(action: String, target_account_id: int = 0, details: String = "") -> Error:
    var payload := {"action":action,"details":details}
    if target_account_id > 0: payload["target_account_id"] = target_account_id
    return _send("v23_police_action", "/v23/police/actions", HTTPClient.METHOD_POST, payload, true)

func issue_v23_police_fine(target_account_id: int, reason: String, amount: int) -> Error:
    if target_account_id <= 0 or reason.strip_edges().length() < 5 or amount <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v23_police_fine", "/police/fines", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"reason":reason,"amount":amount}, true)

func fetch_v23_faction_records(limit: int = 50) -> Error:
    return _send("v23_faction_records", "/v23/factions/records?limit=" + str(clampi(limit,1,100)), HTTPClient.METHOD_GET, {}, true)

func fetch_v23_army_base_access() -> Error:
    return _send("v23_army_base", "/v23/army/base/access", HTTPClient.METHOD_GET, {}, true)

func create_v23_army_mission(mission_id: String, summary: String) -> Error:
    return _send("v23_army_mission", "/v23/army/missions", HTTPClient.METHOD_POST, {"mission_id":mission_id,"summary":summary}, true)

func fetch_v95_army_operations_catalog() -> Error:
    return _send("v95_army_operations_catalog", "/v95/army/operations/catalog", HTTPClient.METHOD_GET, {}, true)

func start_v95_army_operation(mission_id: String, briefing: String) -> Error:
    if not mission_id in ["base_security","training_exercise","logistics","search_and_rescue","joint_ceremony"] or briefing.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v95_army_operation_start", "/v95/army/operations", HTTPClient.METHOD_POST, {"mission_id":mission_id,"briefing":briefing.strip_edges()}, true)

func join_v95_army_operation(operation_id: int) -> Error:
    if operation_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v95_army_operation_join", "/v95/army/operations/%d/join" % operation_id, HTTPClient.METHOD_POST, {}, true)

func advance_v95_army_operation(operation_id: int, stage_id: String, note: String) -> Error:
    if operation_id <= 0 or stage_id.strip_edges().length() < 3 or note.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v95_army_operation_stage", "/v95/army/operations/%d/stage" % operation_id, HTTPClient.METHOD_POST, {"stage_id":stage_id,"note":note.strip_edges()}, true)

func report_v95_army_operation(operation_id: int, report: String) -> Error:
    if operation_id <= 0 or report.strip_edges().length() < 30:
        return ERR_INVALID_PARAMETER
    return _send("v95_army_operation_report", "/v95/army/operations/%d/report" % operation_id, HTTPClient.METHOD_POST, {"report":report.strip_edges()}, true)

func cancel_v95_army_operation(operation_id: int) -> Error:
    if operation_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v95_army_operation_cancel", "/v95/army/operations/%d/cancel" % operation_id, HTTPClient.METHOD_POST, {}, true)

func fetch_v95_army_operations_me() -> Error:
    return _send("v95_army_operations_me", "/v95/army/operations/me", HTTPClient.METHOD_GET, {}, true)

func fetch_v95_army_operations_pending() -> Error:
    return _send("v95_army_operations_pending", "/v95/army/operations/pending", HTTPClient.METHOD_GET, {}, true)

func review_v95_army_operation(operation_id: int, decision: String, note: String) -> Error:
    if operation_id <= 0 or not decision in ["approve","reject"] or note.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v95_army_operation_review", "/v95/army/operations/%d/review" % operation_id, HTTPClient.METHOD_POST, {"decision":decision,"note":note.strip_edges()}, true)

func fetch_v23_armory() -> Error:
    return _send("v23_armory", "/v23/army/armory", HTTPClient.METHOD_GET, {}, true)

func change_v23_armory(item_id: String, quantity: int, action: String) -> Error:
    return _send("v23_armory_change", "/v23/army/armory", HTTPClient.METHOD_POST, {"item_id":item_id,"quantity":quantity,"action":action}, true)

func fetch_v23_guard_headquarters() -> Error:
    return _send("v23_guard_hq", "/v23/guard/headquarters", HTTPClient.METHOD_GET, {}, true)

func create_v23_guard_permit(floor: int, room_id: String, visitor_account_id: int, reason: String) -> Error:
    var payload := {"floor":floor,"room_id":room_id,"reason":reason}
    if visitor_account_id > 0: payload["visitor_account_id"] = visitor_account_id
    return _send("v23_guard_permit", "/v23/guard/entry-permits", HTTPClient.METHOD_POST, payload, true)

func create_v23_guard_mission(action: String, target_account_id: int = 0, details: String = "") -> Error:
    var payload := {"action":action,"details":details}
    if target_account_id > 0: payload["target_account_id"] = target_account_id
    return _send("v23_guard_mission", "/v23/guard/missions", HTTPClient.METHOD_POST, payload, true)

func fetch_v23_hospital_facilities() -> Error:
    return _send("v23_hospital_facilities", "/v23/hospital/facilities", HTTPClient.METHOD_GET, {}, false)

func create_v23_ems_intake(target_account_id: int, symptoms: String, triage: String = "routine") -> Error:
    return _send("v23_ems_intake", "/v23/ems/intake", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"symptoms":symptoms,"triage":triage}, true)

func treat_v23_ems_patient(target_account_id: int, details: String = "") -> Error:
    return _send("v23_ems_treat", "/v23/ems/treat", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"details":details}, true)

func revive_v23_ems_patient(target_account_id: int, details: String = "") -> Error:
    return _send("v23_ems_revive", "/v23/ems/revive", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"details":details}, true)

func transport_v23_ems_patient(target_account_id: int, details: String = "") -> Error:
    return _send("v23_ems_transport", "/v23/ems/transport", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"details":details}, true)

func buy_shop_item(item_id: String, shop_id: String = "general") -> Error:
    return _send("shop_buy", "/shop/buy", HTTPClient.METHOD_POST, {"item_id":item_id, "shop_id":shop_id}, true)

func buy_vehicle(model_id: String) -> Error:
    return _send("vehicle_buy", "/vehicles/buy", HTTPClient.METHOD_POST, {"item_id":model_id}, true)

func buy_property(property_id: String) -> Error:
    return _send("property_buy", "/properties/buy", HTTPClient.METHOD_POST, {"item_id":property_id}, true)

func send_chat(channel: String, message: String, recipient_account_id: int = 0) -> Error:
    var payload := {"channel":channel,"message":message}
    if recipient_account_id > 0: payload["recipient_account_id"] = recipient_account_id
    return _send("chat_send", "/chat/messages", HTTPClient.METHOD_POST, payload, true)

func fetch_chat(channel: String = "general") -> Error:
    return _send("chat_fetch", "/chat/messages?channel=" + channel.uri_encode(), HTTPClient.METHOD_GET, {}, true)

func create_support_ticket(subject: String, message: String) -> Error:
    return _send("support_ticket", "/support/tickets", HTTPClient.METHOD_POST, {"subject":subject,"message":message}, true)

func fetch_admin_tickets() -> Error:
    return _send("admin_tickets", "/admin/tickets", HTTPClient.METHOD_GET, {}, true)

func update_support_ticket(ticket_id: int, status: String) -> Error:
    return _send("update_ticket", "/admin/tickets/" + str(ticket_id), HTTPClient.METHOD_PATCH, {"status":status}, true)

func request_friend(account_id: int) -> Error:
    return _send("friend_request", "/friends/request", HTTPClient.METHOD_POST, {"account_id":account_id}, true)

func fetch_friends() -> Error:
    return _send("friends", "/friends", HTTPClient.METHOD_GET, {}, true)

func review_friend_request(request_id: int, accept: bool) -> Error:
    if request_id <= 0: return ERR_INVALID_PARAMETER
    return _send("friend_review", "/friends/" + str(request_id), HTTPClient.METHOD_PATCH, {"decision":"accept" if accept else "reject"}, true)

func remove_friend(request_id: int) -> Error:
    if request_id <= 0: return ERR_INVALID_PARAMETER
    return _send("friend_remove", "/friends/" + str(request_id), HTTPClient.METHOD_DELETE, {}, true)

func fetch_blocked_friends() -> Error:
    return _send("blocked_friends", "/friends/blocked", HTTPClient.METHOD_GET, {}, true)

func block_friend(account_id: int) -> Error:
    if account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("friend_block", "/friends/" + str(account_id) + "/block", HTTPClient.METHOD_POST, {}, true)

func unblock_friend(account_id: int) -> Error:
    if account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("friend_unblock", "/friends/" + str(account_id) + "/block", HTTPClient.METHOD_DELETE, {}, true)

func create_dispatch_call(service: String, description: String, position: Vector3) -> Error:
    return _send("dispatch_create", "/dispatch/calls", HTTPClient.METHOD_POST, {"service":service,"description":description,"x":position.x,"y":position.y,"z":position.z}, true)

func fetch_dispatch_calls(service: String) -> Error:
    return _send("dispatch_list", "/dispatch/calls?service=" + service.uri_encode(), HTTPClient.METHOD_GET, {}, true)

func update_dispatch_call(call_id: int, status: String) -> Error:
    return _send("dispatch_update", "/dispatch/calls/" + str(call_id), HTTPClient.METHOD_PATCH, {"status":status}, true)

func file_court_case(defendant_id: int, charge: String, details: String) -> Error:
    return _send("court_file", "/court/cases", HTTPClient.METHOD_POST, {"defendant_id":defendant_id,"charge":charge,"details":details}, true)

func submit_case_evidence(case_id: int, evidence_type: String, description: String) -> Error:
    return _send("court_evidence", "/court/cases/" + str(case_id) + "/evidence", HTTPClient.METHOD_POST, {"evidence_type":evidence_type,"description":description}, true)

func fetch_court_cases() -> Error:
    return _send("court_cases", "/court/cases", HTTPClient.METHOD_GET, {}, true)

func create_auction(item_type: String, item_id: int, title: String, start_price: int, buy_now_price: int = 0, duration_hours: int = 24) -> Error:
    return _send("auction_create", "/auction/listings", HTTPClient.METHOD_POST, {"item_type":item_type,"item_id":item_id,"title":title,"start_price":start_price,"buy_now_price":buy_now_price,"duration_hours":duration_hours}, true)

func fetch_auctions() -> Error:
    return _send("auction_list", "/auction/listings", HTTPClient.METHOD_GET, {}, false)

func bid_auction(listing_id: int, amount: int) -> Error:
    return _send("auction_bid", "/auction/listings/" + str(listing_id) + "/bid", HTTPClient.METHOD_POST, {"amount":amount}, true)

func buy_auction_now(listing_id: int) -> Error:
    return _send("auction_buy_now", "/auction/listings/" + str(listing_id) + "/buy-now", HTTPClient.METHOD_POST, {}, true)

func buy_business(business_id: String) -> Error:
    return _send("business_buy", "/business/buy", HTTPClient.METHOD_POST, {"business_id":business_id}, true)

func fetch_my_businesses() -> Error:
    return _send("business_mine", "/business/mine", HTTPClient.METHOD_GET, {}, true)

func update_needs(hunger_delta: int, thirst_delta: int) -> Error:
    return _send("needs_update", "/needs/update", HTTPClient.METHOD_POST, {"hunger_delta":hunger_delta,"thirst_delta":thirst_delta}, true)

func place_property_furniture(property_id: int, item_id: String, position: Vector3, rotation: float = 0.0) -> Error:
    return _send("furniture_place", "/properties/" + str(property_id) + "/furniture", HTTPClient.METHOD_POST, {"item_id":item_id,"x":position.x,"y":position.y,"z":position.z,"rotation":rotation}, true)

func fetch_property_furniture(property_id: int) -> Error:
    return _send("furniture_list", "/properties/" + str(property_id) + "/furniture", HTTPClient.METHOD_GET, {}, true)

func toggle_faction_duty() -> Error:
    return _send("faction_duty", "/factions/duty", HTTPClient.METHOD_POST, {}, true)

func fetch_faction_membership() -> Error:
    return _send("faction_membership", "/factions/membership", HTTPClient.METHOD_GET, {}, true)

func request_faction_leave(reason: String, duration_hours: int = 24) -> Error:
    if reason.strip_edges().length() < 5 or duration_hours not in [12, 24, 72]:
        return ERR_INVALID_PARAMETER
    return _send("faction_leave_request", "/factions/leave/request", HTTPClient.METHOD_POST, {"reason":reason.strip_edges(),"duration_hours":duration_hours}, true)

func fetch_faction_leave_status() -> Error:
    return _send("faction_leave_status", "/factions/leave", HTTPClient.METHOD_GET, {}, true)

func fetch_pending_faction_leaves() -> Error:
    return _send("faction_leave_pending", "/factions/leave/pending", HTTPClient.METHOD_GET, {}, true)

func review_faction_leave(leave_id: int, decision: String) -> Error:
    if leave_id <= 0 or decision not in ["approve", "reject"]:
        return ERR_INVALID_PARAMETER
    return _send("faction_leave_review", "/factions/leave/" + str(leave_id) + "/review", HTTPClient.METHOD_POST, {"decision":decision}, true)

func fetch_faction_capabilities() -> Error:
    return _send("faction_capabilities", "/factions/capabilities", HTTPClient.METHOD_GET, {}, true)

func authorize_faction_action(action_key: String, target_account_id: int = 0, details: String = "") -> Error:
    var payload := {"action_key":action_key,"details":details}
    if target_account_id > 0: payload["target_account_id"] = target_account_id
    return _send("faction_authorize", "/factions/authorize", HTTPClient.METHOD_POST, payload, true)

func fetch_guard_headquarters_access() -> Error:
    return _send("guard_hq_access", "/republican-guard/headquarters/access", HTTPClient.METHOD_GET, {}, true)

func grant_guard_vehicle_permit(account_id: int, vehicle_class: String, duration_hours: int = 24) -> Error:
    return _send("guard_vehicle_permit", "/republican-guard/vehicle-permits", HTTPClient.METHOD_POST, {"account_id":account_id,"vehicle_class":vehicle_class,"duration_hours":duration_hours}, true)

func fetch_guard_vehicle_permits() -> Error:
    return _send("guard_vehicle_permits", "/republican-guard/vehicle-permits", HTTPClient.METHOD_GET, {}, true)

func set_admin_faction_rank(account_id: int, rank: int) -> Error:
    return _send("admin_faction_rank", "/admin/factions/rank", HTTPClient.METHOD_PATCH, {"account_id":account_id,"rank":rank}, true)

func fetch_admin_faction_members(faction_id: String) -> Error:
    return _send("admin_faction_members", "/admin/factions/members?faction_id=" + faction_id.uri_encode(), HTTPClient.METHOD_GET, {}, true)

func assign_admin_faction_unit(account_id: int, unit_id: String) -> Error:
    return _send("admin_faction_unit", "/admin/factions/unit", HTTPClient.METHOD_POST, {"account_id":account_id,"unit_id":unit_id}, true)

func fetch_faction_action_log(limit: int = 50) -> Error:
    return _send("faction_action_log", "/factions/actions/log?limit=" + str(clampi(limit,1,100)), HTTPClient.METHOD_GET, {}, true)

func poll_faction_payroll() -> Error:
    if _faction_payroll_request_pending or not has_authenticated_session(): return ERR_BUSY
    _faction_payroll_request_pending = true
    var result := _send("faction_payroll", "/factions/salary", HTTPClient.METHOD_POST, {}, true)
    if result != OK: _faction_payroll_request_pending = false
    return result

func claim_faction_salary() -> Error:
    # Backward-compatible wrapper; the backend only pays when a 30-minute duty block is due.
    return poll_faction_payroll()

func grant_property_access(property_id: int, account_id: int, access_level: String = "guest") -> Error:
    return _send("property_access_grant", "/properties/" + str(property_id) + "/access", HTTPClient.METHOD_POST, {"account_id":account_id,"access_level":access_level}, true)

func revoke_property_access(property_id: int, account_id: int) -> Error:
    return _send("property_access_revoke", "/properties/" + str(property_id) + "/access/" + str(account_id), HTTPClient.METHOD_DELETE, {}, true)

func collect_business_income() -> Error:
    return _send("business_collect", "/business/collect", HTTPClient.METHOD_POST, {}, true)

func withdraw_business_income() -> Error:
    return _send("business_withdraw", "/business/withdraw", HTTPClient.METHOD_POST, {}, true)

func cancel_auction(listing_id: int) -> Error:
    return _send("auction_cancel", "/auction/listings/" + str(listing_id) + "/cancel", HTTPClient.METHOD_POST, {}, true)

func fetch_character_appearance() -> Error:
    return _send("appearance_fetch", "/character/appearance", HTTPClient.METHOD_GET, {}, true)


func fetch_character_wardrobe_catalog() -> Error:
    return _send("wardrobe_catalog", "/character/wardrobe/catalog", HTTPClient.METHOD_GET, {}, true)

func fetch_character_wardrobe() -> Error:
    return _send("wardrobe_owned", "/character/wardrobe", HTTPClient.METHOD_GET, {}, true)

func buy_character_wardrobe_item(item_id: String) -> Error:
    if item_id.strip_edges().is_empty() or item_id.length() > 48:
        return ERR_INVALID_PARAMETER
    return _send("wardrobe_buy", "/character/wardrobe/buy", HTTPClient.METHOD_POST, {"item_id":item_id}, true)

func purchase_appearance_service(service_type: String, selection: String) -> Error:
    if service_type not in ["hair_style", "hair_color", "skin_tone"] or selection.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    return _send("appearance_service", "/character/appearance/service", HTTPClient.METHOD_POST,
        {"service_type":service_type,"selection":selection}, true)


func save_character_appearance(gender: String, skin_tone: String, hair_style: String, hair_color: String, outfit: Dictionary) -> Error:
    return _send("appearance_save", "/character/appearance", HTTPClient.METHOD_PUT, {"gender":gender,"skin_tone":skin_tone,"hair_style":hair_style,"hair_color":hair_color,"outfit":outfit}, true)

func save_wardrobe_appearance(gender: String, skin_tone: String, hair_style: String, hair_color: String, outfit: Dictionary) -> Error:
    return _send("wardrobe_appearance_save", "/character/appearance", HTTPClient.METHOD_PUT, {"gender":gender,"skin_tone":skin_tone,"hair_style":hair_style,"hair_color":hair_color,"outfit":outfit}, true)

func fetch_onboarding_progress() -> Error:
    return _send("onboarding_progress", "/onboarding/progress", HTTPClient.METHOD_GET, {}, true)

func save_onboarding_progress(step: int, completed: bool = false) -> Error:
    if step < 0 or step > 7 or (completed and step != 7):
        return ERR_INVALID_PARAMETER
    return _send("onboarding_save", "/onboarding/progress", HTTPClient.METHOD_PUT, {"step":step,"completed":completed}, true)

func service_vehicle(vehicle_id: int, action: String) -> Error:
    if vehicle_id <= 0 or not ["repair","refuel"].has(action): return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("vehicle_service", {"action":action})
    if body.is_empty(): return ERR_BUSY
    return _send("vehicle_service", "/vehicles/" + str(vehicle_id) + "/service", HTTPClient.METHOD_POST, body, true)
func fetch_vehicle_catalog() -> Error:
    return _send("vehicle_catalog", "/vehicles/catalog", HTTPClient.METHOD_GET, {}, false)
func fetch_my_vehicles() -> Error:
    return _send("vehicle_mine", "/vehicles/mine", HTTPClient.METHOD_GET, {}, true)
func spawn_owned_vehicle(vehicle_id: int, spawn_position: Vector3 = Vector3.ZERO) -> Error:
    if vehicle_id <= 0: return ERR_INVALID_PARAMETER
    var payload: Dictionary = {}
    if spawn_position != Vector3.ZERO:
        payload = {"x":spawn_position.x,"y":spawn_position.y,"z":spawn_position.z}
    var body := _gang_fleet_request_body("vehicle_spawn", payload)
    if body.is_empty(): return ERR_BUSY
    return _send("vehicle_spawn", "/vehicles/%d/spawn" % vehicle_id, HTTPClient.METHOD_POST, body, true)
func save_owned_vehicle_state(vehicle_id: int, lease_token: String, position: Vector3, heading: float, speed_mps: float) -> Error:
    if vehicle_id <= 0 or lease_token.length() < 32: return ERR_INVALID_PARAMETER
    return _send("vehicle_state", "/vehicles/%d/state" % vehicle_id, HTTPClient.METHOD_POST, {"lease_token":lease_token,"x":position.x,"y":position.y,"z":position.z,"heading":heading,"speed":speed_mps}, true)
func report_vehicle_damage(vehicle_id: int, lease_token: String, damage: int, impact_speed: float) -> Error:
    if vehicle_id <= 0 or lease_token.length() < 32 or damage <= 0 or impact_speed < 0.0: return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("vehicle_damage",
        {"lease_token":lease_token,"damage":damage,"impact_speed":impact_speed})
    if body.is_empty(): return ERR_BUSY
    return _send("vehicle_damage", "/vehicles/%d/damage" % vehicle_id, HTTPClient.METHOD_POST, body, true)
func store_owned_vehicle(vehicle_id: int, lease_token: String) -> Error:
    if vehicle_id <= 0 or lease_token.length() < 32: return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("vehicle_store", {"lease_token":lease_token})
    if body.is_empty(): return ERR_BUSY
    return _send("vehicle_store", "/vehicles/%d/store" % vehicle_id, HTTPClient.METHOD_POST, body, true)
func customize_owned_vehicle(vehicle_id: int, options: Dictionary) -> Error:
    if vehicle_id <= 0 or options.is_empty(): return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("vehicle_custom", options)
    if body.is_empty(): return ERR_BUSY
    return _send("vehicle_custom", "/vehicles/%d/customize" % vehicle_id, HTTPClient.METHOD_PATCH, body, true)
func upgrade_owned_vehicle(vehicle_id: int, upgrade: String) -> Error:
    if vehicle_id <= 0 or not ["engine","brakes","suspension","performance"].has(upgrade): return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("vehicle_upgrade", {"upgrade":upgrade})
    if body.is_empty(): return ERR_BUSY
    return _send("vehicle_upgrade", "/vehicles/%d/upgrade" % vehicle_id, HTTPClient.METHOD_POST, body, true)
func insure_owned_vehicle(vehicle_id: int, action: String) -> Error:
    if vehicle_id <= 0 or not ["renew","claim"].has(action): return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("vehicle_insurance", {"action":action})
    if body.is_empty(): return ERR_BUSY
    return _send("vehicle_insurance", "/vehicles/%d/insurance" % vehicle_id, HTTPClient.METHOD_POST, body, true)
func create_vehicle_sale_offer(vehicle_id: int, buyer_account_id: int, price: int) -> Error:
    if vehicle_id <= 0 or buyer_account_id <= 0 or price <= 0: return ERR_INVALID_PARAMETER
    return _send("vehicle_sale_offer", "/vehicles/%d/sale-offers" % vehicle_id, HTTPClient.METHOD_POST, {"buyer_account_id":buyer_account_id,"price":price}, true)
func fetch_vehicle_sale_offers() -> Error:
    return _send("vehicle_sale_offers", "/vehicles/sale-offers", HTTPClient.METHOD_GET, {}, true)
func confirm_vehicle_sale_offer(offer_id: int) -> Error:
    if offer_id <= 0: return ERR_INVALID_PARAMETER
    return _send("vehicle_sale_confirm", "/vehicles/sale-offers/%d/confirm" % offer_id, HTTPClient.METHOD_POST, {}, true)
func cancel_vehicle_sale_offer(offer_id: int) -> Error:
    if offer_id <= 0: return ERR_INVALID_PARAMETER
    return _send("vehicle_sale_cancel", "/vehicles/sale-offers/%d/cancel" % offer_id, HTTPClient.METHOD_POST, {}, true)

func create_used_vehicle_listing(vehicle_id: int, price: int, duration_hours: int = 72) -> Error:
    if vehicle_id <= 0 or price <= 1 or price > 10000000 or duration_hours < 1 or duration_hours > 168:
        return ERR_INVALID_PARAMETER
    return _send("used_market_create", "/vehicles/market-listings", HTTPClient.METHOD_POST, {"vehicle_id":vehicle_id,"price":price,"duration_hours":duration_hours}, true)

func fetch_used_vehicle_market(model_id: String = "", min_price: int = 0, max_price: int = 0, limit: int = 50, offset: int = 0) -> Error:
    if min_price < 0 or max_price < 0 or (max_price > 0 and min_price > max_price):
        return ERR_INVALID_PARAMETER
    var query := "?limit=" + str(clampi(limit, 1, 100)) + "&offset=" + str(clampi(offset, 0, 10000))
    if not model_id.strip_edges().is_empty():
        query += "&model_id=" + model_id.uri_encode()
    if min_price > 0:
        query += "&min_price=" + str(min_price)
    if max_price > 0:
        query += "&max_price=" + str(max_price)
    return _send("used_market_list", "/vehicles/market-listings" + query, HTTPClient.METHOD_GET, {}, true)

func buy_used_vehicle_listing(listing_id: int) -> Error:
    if listing_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("used_market_buy", "/vehicles/market-listings/%d/buy" % listing_id, HTTPClient.METHOD_POST, {}, true)

func cancel_used_vehicle_listing(listing_id: int) -> Error:
    if listing_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("used_market_cancel", "/vehicles/market-listings/%d/cancel" % listing_id, HTTPClient.METHOD_POST, {}, true)
func fetch_faction_vehicle_garage() -> Error:
    return _send("faction_vehicle_garage", "/factions/garage", HTTPClient.METHOD_GET, {}, true)
func dispatch_faction_vehicle(model_id: String) -> Error:
    return _send("faction_vehicle_dispatch", "/factions/garage/dispatch", HTTPClient.METHOD_POST, {"model_id":model_id}, true)
func return_faction_vehicle(lease_token: String) -> Error:
    if lease_token.length() < 32: return ERR_INVALID_PARAMETER
    return _send("faction_vehicle_return", "/v57/fleet/return-live", HTTPClient.METHOD_POST, {"lease_token":lease_token}, true)

func issue_medical_supply() -> Error:
    return _send("medical_supply_issue", "/medical/supplies/issue", HTTPClient.METHOD_POST, {}, true)

func request_driving_license(license_type: String) -> Error:
    return _send("license_request", "/licenses/request", HTTPClient.METHOD_POST, {"license_type":license_type}, true)

func fetch_my_licenses() -> Error:
    return _send("licenses", "/licenses", HTTPClient.METHOD_GET, {}, true)

func submit_player_report(target_account_id: int, category: String, description: String) -> Error:
    return _send("player_report", "/player-reports", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"category":category,"description":description}, true)

func fetch_gang_territories() -> Error:
    return _send("gang_territories", "/gangs/territories", HTTPClient.METHOD_GET, {}, false)

func capture_gang_territory(territory_key: String) -> Error:
    var safe_key := territory_key.strip_edges().to_lower()
    if safe_key not in ["harbor_yard","desert_relay","north_market"]: return ERR_INVALID_PARAMETER
    return _send("gang_territory_capture", "/gangs/territories/" + safe_key + "/capture", HTTPClient.METHOD_POST, {}, true)

func claim_daily_reward() -> Error:
    return _send("daily_reward", "/rewards/daily", HTTPClient.METHOD_POST, {}, true)

func fetch_admin_player_reports() -> Error:
    return _send("admin_player_reports", "/admin/player-reports", HTTPClient.METHOD_GET, {}, true)

func review_admin_player_report(report_id: int, status: String) -> Error:
    return _send("admin_report_review", "/admin/player-reports/" + str(report_id), HTTPClient.METHOD_PATCH, {"status":status}, true)

func fetch_admin_license_requests() -> Error:
    return _send("admin_licenses", "/admin/licenses", HTTPClient.METHOD_GET, {}, true)

func review_license_request(license_id: int, status: String) -> Error:
    return _send("admin_license_review", "/admin/licenses/" + str(license_id), HTTPClient.METHOD_PATCH, {"status":status}, true)

func start_world_session(room: String = "") -> Error:
    if access_token.is_empty(): return ERR_UNAUTHORIZED
    # An empty argument preserves the world_id set by select_multiplayer_server().
    # Explicit room arguments remain supported for administrative/manual sessions.
    if not room.strip_edges().is_empty():
        _world_room = room.strip_edges().substr(0, 40)
    if _world_room.is_empty():
        _world_room = "main"
    _world_wanted = true
    _world_retry_seconds = 1.0
    return _connect_world()

func fetch_multiplayer_servers() -> Error:
    return _send_user("multiplayer_servers", "/multiplayer/servers", HTTPClient.METHOD_GET, {})

func select_multiplayer_server(server_id: String, ws_url: String = "", world_id: String = "main") -> bool:
    var clean_id := server_id.strip_edges().substr(0, 40)
    var clean_ws := ws_url.strip_edges().trim_suffix("/")
    var clean_world := world_id.strip_edges().substr(0, 48)
    if clean_id.is_empty() or clean_world.is_empty(): return false
    if not clean_ws.is_empty() and not (clean_ws.begins_with("wss://") or clean_ws.begins_with("ws://")):
        return false
    if selected_server_id != clean_id:
        stop_world_session()
        access_token = ""
    selected_server_id = clean_id
    selected_server_ws_url = clean_ws
    _world_room = clean_world
    _save_config()
    return true

func _connect_world() -> Error:
    if not _world_wanted or access_token.is_empty(): return ERR_UNAUTHORIZED
    _world_socket = WebSocketPeer.new()
    _world_seq = 0
    var ws_url := selected_server_ws_url
    if ws_url.is_empty():
        ws_url = api_base_url.replace("https://", "wss://").replace("http://", "ws://")
    _world_socket.handshake_headers = PackedStringArray(["Authorization: Bearer " + access_token])
    var err := _world_socket.connect_to_url(ws_url + "/ws/world/" + _world_room.uri_encode())
    if err != OK:
        _world_retry_at = Time.get_ticks_msec()/1000.0 + _world_retry_seconds
        _world_retry_seconds = minf(_world_retry_seconds*2.0, 30.0)
    return err

func stop_world_session() -> void:
    _world_wanted = false
    _world_retry_at = 0.0
    if _world_socket.get_ready_state() != WebSocketPeer.STATE_CLOSED:
        _world_socket.close(1000, "client leaving")
    _set_status_world(false)

func send_world_position(position: Vector3, heading: float) -> void:
    if _world_socket.get_ready_state() != WebSocketPeer.STATE_OPEN: return
    var now := Time.get_ticks_msec() / 1000.0
    if now - _last_world_send < 0.05: return
    _last_world_send = now
    _world_seq += 1
    _world_socket.send_text(JSON.stringify({"type":"pose","seq":_world_seq,"x":position.x,"y":position.y,"z":position.z,"heading":heading,"rtt_ms":_world_rtt_ms}))

func send_world_input(axis: Vector2, running: bool, animation_state: String = "") -> void:
    if _world_socket.get_ready_state() != WebSocketPeer.STATE_OPEN: return
    var now := Time.get_ticks_msec() / 1000.0
    if now - _last_world_send < 0.05: return
    _last_world_send = now
    _world_seq += 1
    var bounded := axis.limit_length(1.0)
    var state := animation_state.strip_edges().to_lower()
    if state not in ["idle", "walk", "run", "sit", "stand", "interact", "work", "combat", "fall", "down", "greet", "wave", "salute", "dance", "clap", "hands_up", "point", "phone", "laugh", "kneel", "cuffed"]:
        state = "run" if running and bounded.length() > 0.01 else ("walk" if bounded.length() > 0.01 else "idle")
    _world_socket.send_text(JSON.stringify({"type":"input","seq":_world_seq,"x":bounded.x,"z":bounded.y,"run":running,"animation_state":state}))

func send_world_chat(channel: String, message: String, target_account_id: int = 0) -> Error:
    if _world_socket.get_ready_state() != WebSocketPeer.STATE_OPEN: return ERR_UNAVAILABLE
    var allowed := ["general", "nearby", "private", "faction", "gang", "admin"]
    if not channel in allowed or message.strip_edges().is_empty() or message.length() > 300: return ERR_INVALID_PARAMETER
    var payload := {"type":"chat","channel":channel,"message":message.strip_edges()}
    if channel == "private":
        if target_account_id <= 0: return ERR_INVALID_PARAMETER
        payload["target_account_id"] = target_account_id
    return _world_socket.send_text(JSON.stringify(payload))

func get_world_rtt_ms() -> float:
    return _world_rtt_ms

func _set_status_world(value: bool) -> void:
    if _world_was_connected != value:
        _world_was_connected = value
        world_connection_changed.emit(value)

func _process(_delta: float) -> void:
    var payroll_now := Time.get_ticks_msec()/1000.0
    if _faction_payroll_active and has_authenticated_session() and not _faction_payroll_request_pending and payroll_now >= _faction_payroll_poll_at:
        _faction_payroll_poll_at = payroll_now + 30.0
        poll_faction_payroll()
    if _world_socket == null: return
    _world_socket.poll()
    var state := _world_socket.get_ready_state()
    _set_status_world(state == WebSocketPeer.STATE_OPEN)
    var now := Time.get_ticks_msec()/1000.0
    if state == WebSocketPeer.STATE_OPEN:
        _world_retry_at = 0.0
        _world_retry_seconds = 1.0
    if state == WebSocketPeer.STATE_OPEN and now - _world_ping_at >= 2.0:
        _world_ping_at = now
        _world_last_ping_nonce = str(Time.get_ticks_msec())
        _world_last_ping_msec = Time.get_ticks_msec()
        _world_socket.send_text(JSON.stringify({"type":"ping","nonce":_world_last_ping_nonce,"sent_ms":Time.get_unix_time_from_system()*1000.0}))
    elif state == WebSocketPeer.STATE_CLOSED and _world_wanted:
        var close_code := _world_socket.get_close_code()
        if close_code in [4001, 4401, 4403, 4429]:
            _world_wanted = false
            _world_retry_at = 0.0
            world_protocol_notice.emit("terminal_close", {"close_code":close_code})
        elif _world_retry_at <= 0.0:
            _world_retry_at = now + _world_retry_seconds
            _world_retry_seconds = minf(_world_retry_seconds*2.0, 30.0)
        elif now >= _world_retry_at:
            _connect_world()
    while _world_socket.get_available_packet_count() > 0:
        var parsed: Variant = JSON.parse_string(_world_socket.get_packet().get_string_from_utf8())
        if not parsed is Dictionary: continue
        var kind := str(parsed.get("type", ""))
        if kind == "player_position":
            var account_id := int(parsed.get("account_id", 0))
            live_player_update.emit(account_id, Vector3(float(parsed.get("x",0)),float(parsed.get("y",0)),float(parsed.get("z",0))), float(parsed.get("heading",0)), str(parsed.get("animation_state", "")))
            if parsed.get("avatar", {}) is Dictionary:
                live_player_avatar.emit(account_id, parsed.get("avatar", {}))
        elif kind == "player_left":
            world_player_left.emit(int(parsed.get("account_id", 0)))
        elif kind == "chat_message":
            world_chat_received.emit(str(parsed.get("channel","general")), int(parsed.get("account_id",0)), str(parsed.get("message","")), str(parsed.get("sender_name","لاعب")))
        elif kind == "phone_call_invite":
            phone_call_invite_received.emit(int(parsed.get("call_id", 0)),
                int(parsed.get("caller_account_id", 0)), int(parsed.get("expires_at", 0)))
        elif kind == "phone_call_status":
            phone_call_status_received.emit(int(parsed.get("call_id", 0)),
                str(parsed.get("status", "")), int(parsed.get("actor_account_id", 0)))
        elif kind in ["restraint_update", "input_rejected"]:
            world_protocol_notice.emit(kind, parsed)
        elif kind == "pong":
            if str(parsed.get("nonce", "")) == _world_last_ping_nonce and _world_last_ping_msec > 0:
                _world_rtt_ms = float(Time.get_ticks_msec() - _world_last_ping_msec)
                _world_last_ping_msec = 0
        elif kind in ["welcome", "player_joined", "player_left", "pose_rejected", "error", "world_state_update", "world_incident", "gang_security_notice", "gang_security_alert", "gang_threat", "rp_fine_notice", "rp_document_request_notice", "rp_document_accepted", "rp_document_declined", "rp_faction_invite_notice", "rp_medical_sale_notice", "rp_gang_invite_notice", "rp_gang_invite_response", "rp_faction_invite_response", "rp_medical_sale_response"]:
            if kind == "welcome":
                connected_server_id = str(parsed.get("server_id", selected_server_id))
            if kind == "player_joined" and parsed.get("avatar", {}) is Dictionary:
                live_player_avatar.emit(int(parsed.get("account_id", 0)), parsed.get("avatar", {}))
            world_protocol_notice.emit(kind, parsed)
        elif kind == "fatal":
            _world_wanted = false
            world_protocol_notice.emit(kind, parsed)
        elif kind == "admin_notice":
            admin_notification.emit(str(parsed.get("action", "")), str(parsed.get("reason", "")), int(parsed.get("duration_seconds", 0)))
        elif kind == "custody_notice":
            custody_notice.emit(str(parsed.get("source_faction", "")), str(parsed.get("reason", "")), int(parsed.get("duration_seconds", 0)), str(parsed.get("facility", "")))
        elif kind == "admin_teleport":
            admin_teleport_received.emit(Vector3(float(parsed.get("x",0)),float(parsed.get("y",0)),float(parsed.get("z",0))))

func submit_admin_action(target_account_id: int, action: String, reason: String, duration_seconds: int = 0) -> Error:
    return _send("admin_action", "/admin/actions", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"action":action,"reason":reason,"duration_seconds":duration_seconds}, true)

func logout() -> void:
    access_token = ""
    global_access_token = ""
    current_account_id = 0
    stop_world_session()
    _save_config()

func _send_user(operation: String, path: String, method: int, data: Dictionary) -> Error:
    if api_base_url.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    if global_access_token.is_empty(): return ERR_UNAUTHORIZED
    var request_data := {"operation":operation, "path":path, "method":method, "data":data.duplicate(true), "authenticated":true, "auth_kind":"user"}
    if _http == null: return ERR_UNAVAILABLE
    if _http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
        if _request_queue.size() >= 64: return ERR_BUSY
        _request_queue.append(request_data)
        return OK
    return _start_request(request_data)

func _send(operation: String, path: String, method: int, data: Dictionary, authenticated: bool) -> Error:
    if api_base_url.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    if authenticated and access_token.is_empty():
        return ERR_UNAUTHORIZED
    var request_data := {
        "operation":operation, "path":path, "method":method,
        "data":data.duplicate(true), "authenticated":authenticated
    }
    if _http == null:
        return ERR_UNAVAILABLE
    if _http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
        if _request_queue.size() >= 64:
            return ERR_BUSY
        _request_queue.append(request_data)
        return OK
    return _start_request(request_data)

func _start_request(request_data: Dictionary) -> Error:
    if _http == null or _http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
        return ERR_BUSY
    var operation := str(request_data.get("operation", ""))
    var path := str(request_data.get("path", ""))
    var method := int(request_data.get("method", HTTPClient.METHOD_GET))
    var data: Dictionary = request_data.get("data", {})
    var headers := PackedStringArray(["Content-Type: application/json"])
    if bool(request_data.get("authenticated", false)):
        var auth_kind := str(request_data.get("auth_kind", "character"))
        var request_token := global_access_token if auth_kind == "user" else access_token
        if request_token.is_empty():
            request_finished.emit(operation, false, {"detail":"يلزم تسجيل الدخول المناسب لإرسال هذا الطلب."})
            return ERR_UNAUTHORIZED
        headers.append("Authorization: Bearer " + request_token)
    var body := "" if method == HTTPClient.METHOD_GET else JSON.stringify(data)
    _pending_operation = operation
    request_started.emit(operation)
    var result := _http.request(api_base_url + path, headers, method, body)
    if result != OK:
        _pending_operation = ""
        request_finished.emit(operation, false, {"detail":"تعذر بدء طلب الشبكة: " + str(result)})
    return result

func _start_next_queued_request() -> void:
    if _http == null or _http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
        return
    if _request_queue.is_empty():
        return
    var next_request: Dictionary = _request_queue.pop_front()
    _start_request(next_request)

func _on_request_completed(result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
    var response_text := body.get_string_from_utf8()
    var parsed: Variant = {}
    if not response_text.strip_edges().is_empty():
        var response_json := JSON.new()
        if response_json.parse(response_text) == OK:
            parsed = response_json.data
    var payload: Dictionary = parsed if parsed is Dictionary else ({"items":parsed} if parsed is Array else {"detail":"Invalid server response"})
    var success := result == HTTPRequest.RESULT_SUCCESS and response_code >= 200 and response_code < 300
    if success and _pending_gang_fleet_requests.has(_pending_operation):
        _pending_gang_fleet_requests.erase(_pending_operation)
    elif not success and response_code in [400,401,403,404,422] and _pending_gang_fleet_requests.has(_pending_operation):
        _pending_gang_fleet_requests.erase(_pending_operation)
    if success and _pending_operation == "v79_treasury_create":
        _pending_v79_treasury_request_key = ""
        _pending_v79_treasury_amount = 0
        _pending_v79_treasury_reason = ""
    if success and _pending_operation == "profile":
        current_account_id = int(payload.get("account_id", 0))
    if success and _pending_operation in ["faction_membership", "faction_duty"]:
        _faction_payroll_active = bool(payload.get("on_duty", false))
        if not _faction_payroll_active:
            _faction_payroll_request_pending = false
    if _pending_operation == "faction_payroll":
        _faction_payroll_request_pending = false
        if success:
            if bool(payload.get("paid", false)):
                faction_payroll_received.emit(int(payload.get("amount", 0)), int(payload.get("xp_awarded", 0)))
        elif int(payload.get("http_status", 0)) == 403:
            _faction_payroll_active = false
    if success and _pending_operation in ["login", "register"] and payload.has("access_token"):
        stop_world_session()
        global_access_token = str(payload.access_token)
        access_token = ""
        selected_server_id = "main"
        selected_server_ws_url = ""
        _save_config()
    if success and _pending_operation in ["character_create", "character_select"] and payload.has("access_token"):
        access_token = str(payload.access_token)
        global_access_token = global_access_token
        selected_server_id = str(payload.get("server_id", selected_server_id))
        _save_config()
        _faction_payroll_active = false
        _faction_payroll_request_pending = false
        fetch_faction_membership()
    if success and _pending_operation == "progression":
        var progression_stats: Dictionary = payload.get("statistics", {})
        _last_progression_distance_km = int(progression_stats.get("distance_km", 0))
    if success and _pending_operation == "start_job":
        active_job_run_id = int(payload.get("run_id", 0))
    if success and _pending_operation in ["complete_job", "abandon_job"]:
        active_job_run_id = 0
    if success and _pending_operation == "v22_start_job":
        active_v22_job_run_id = int(payload.get("run_id", 0))
        active_v22_job_stage = 0
        active_v22_job_waypoint = payload.get("first_waypoint", {}) if payload.get("first_waypoint", {}) is Dictionary else {}
    if success and _pending_operation == "v22_job_state":
        var saved_run_id: Variant = payload.get("active_run", null)
        active_v22_job_run_id = int(saved_run_id) if saved_run_id != null else 0
        active_v22_job_stage = int(payload.get("active_stages", 0))
        active_v22_job_waypoint = payload.get("next_waypoint", {}) if payload.get("next_waypoint", {}) is Dictionary else {}
    if success and _pending_operation == "v22_job_progress":
        active_v22_job_stage = int(payload.get("completed_stages", active_v22_job_stage))
        active_v22_job_waypoint = payload.get("next_waypoint", {}) if payload.get("next_waypoint", {}) is Dictionary else {}
    if success and _pending_operation == "v22_job_complete":
        active_v22_job_run_id = 0
        active_v22_job_stage = 0
        active_v22_job_waypoint = {}
    if success and _pending_operation == "v22_job_abandon":
        active_v22_job_run_id = 0
        active_v22_job_stage = 0
        active_v22_job_waypoint = {}
    if success and _pending_operation == "challenge_start":
        active_challenge_run_id = int(payload.get("run_id", 0))
    if success and _pending_operation == "challenge_checkpoint" and str(payload.get("status", "")) == "completed":
        active_challenge_run_id = 0
    if success and _pending_operation == "v27_faction_vehicle_checkout":
        active_v27_faction_lease_token = str(payload.get("lease_token", ""))
    if success and _pending_operation == "v27_faction_vehicle_return":
        active_v27_faction_lease_token = ""
    if success and _pending_operation == "v73_gang_hq_enter":
        active_gang_hq_session_token = str(payload.get("session_token", ""))
    if success and _pending_operation == "v85_gang_hq_exit":
        active_gang_hq_session_token = ""
    if not success and _pending_operation == "v85_gang_hq_heartbeat":
        active_gang_hq_session_token = ""
    if success and _pending_operation == "multiplayer_servers":
        var servers: Array = payload.get("servers", []) if payload.get("servers", []) is Array else []
        multiplayer_servers_received.emit(servers)
    if not success:
        payload["http_status"] = response_code
        payload["transport_result"] = result
    var completed_operation := _pending_operation
    _pending_operation = ""
    request_finished.emit(completed_operation, success, payload)
    if success and completed_operation == "complete_job":
        # Contract payouts are committed by the backend; refresh the authoritative
        # wallet snapshot instead of trusting the client's pre-payout balance.
        fetch_v22_economy_account()
        fetch_progression()
    elif success and completed_operation == "vehicle_state":
        var reported_km := int(float(payload.get("odometer", 0.0)) / 1000.0)
        if reported_km > _last_progression_distance_km:
            fetch_progression()
    _start_next_queued_request()


# V50: authenticated city challenge league and server-timed checkpoint runs.
const CHALLENGE_EVENT_IDS := ["city_sprint", "desert_drift", "precision_park", "stunt_arena"]
var active_challenge_run_id := 0

func fetch_challenge_catalog() -> Error:
    return _send("challenge_catalog", "/v50/challenges", HTTPClient.METHOD_GET, {}, false)

func join_car_challenge(event_id: String) -> Error:
    if not event_id in CHALLENGE_EVENT_IDS: return ERR_INVALID_PARAMETER
    return _send("challenge_join", "/v50/challenges/" + event_id + "/join", HTTPClient.METHOD_POST, {}, true)

func start_car_challenge(event_id: String) -> Error:
    if not event_id in CHALLENGE_EVENT_IDS: return ERR_INVALID_PARAMETER
    if active_challenge_run_id > 0: return ERR_BUSY
    return _send("challenge_start", "/v50/challenges/" + event_id + "/start", HTTPClient.METHOD_POST, {}, true)

func submit_car_challenge_checkpoint(checkpoint_index: int) -> Error:
    if active_challenge_run_id <= 0 or checkpoint_index < 1 or checkpoint_index > 5:
        return ERR_INVALID_PARAMETER
    return _send("challenge_checkpoint", "/v50/challenges/runs/%d/checkpoint" % active_challenge_run_id, HTTPClient.METHOD_POST, {"checkpoint_index":checkpoint_index}, true)

func fetch_car_challenge_leaderboard(event_id: String) -> Error:
    if not event_id in CHALLENGE_EVENT_IDS: return ERR_INVALID_PARAMETER
    return _send("challenge_leaderboard", "/v50/challenges/" + event_id + "/leaderboard", HTTPClient.METHOD_GET, {}, false)

func _load_config() -> void:
    var cfg := ConfigFile.new()
    if cfg.load(CONFIG_PATH) == OK:
        var saved_url := str(cfg.get_value("server", "url", api_base_url))
        if _is_valid_server_url(saved_url):
            api_base_url = saved_url.trim_suffix("/")
            access_token = str(cfg.get_value("session", "character_token", cfg.get_value("session", "token", "")))
            global_access_token = str(cfg.get_value("session", "global_token", ""))
            selected_server_id = str(cfg.get_value("server", "server_id", selected_server_id))
            _world_room = str(cfg.get_value("server", "world", _world_room))
        else:
            # Unsafe or malformed saved endpoints must never restore credentials.
            access_token = ""
            global_access_token = ""
            selected_server_id = "main"
        # WebSocket endpoints are fetched from the authenticated server directory each session.
func _save_config() -> void:
    var cfg := ConfigFile.new()
    cfg.set_value("server", "url", api_base_url)
    cfg.set_value("server", "server_id", selected_server_id)
    cfg.set_value("server", "world", _world_room)
    cfg.set_value("session", "character_token", access_token)
    cfg.set_value("session", "global_token", global_access_token)
    cfg.save(CONFIG_PATH)
func fetch_medical_status() -> Error:
    return _send("medical_status", "/medical/status", HTTPClient.METHOD_GET, {}, true)

func request_hospital_treatment() -> Error:
    return _send("hospital_treatment", "/medical/hospital", HTTPClient.METHOD_POST, {}, true)

func revive_player(target_account_id: int) -> Error:
    if target_account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("medical_revive", "/medical/revive", HTTPClient.METHOD_POST, {"target_account_id":target_account_id}, true)

func police_set_restraint(target_account_id: int, action: String, reason: String) -> Error:
    if target_account_id <= 0 or not action in ["cuff", "uncuff"] or reason.strip_edges().length() < 5: return ERR_INVALID_PARAMETER
    return _send("police_restraints", "/police/restraints", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"action":action,"reason":reason.strip_edges()}, true)

func fetch_police_wanted() -> Error:
    return _send("police_wanted", "/police/wanted", HTTPClient.METHOD_GET, {}, true)

func update_police_wanted(target_account_id: int, level: int, reason: String) -> Error:
    if target_account_id <= 0 or level < 0 or level > 5 or reason.strip_edges().length() < 5: return ERR_INVALID_PARAMETER
    return _send("police_wanted_update", "/police/wanted", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"level":level,"reason":reason.strip_edges()}, true)

func transfer_player_to_custody(target_account_id: int, prison_type: String, reason: String, duration_minutes: int) -> Error:
    if target_account_id <= 0 or not prison_type in ["civilian", "government"] or reason.strip_edges().length() < 5 or duration_minutes < 1 or duration_minutes > 43200: return ERR_INVALID_PARAMETER
    return _send("police_custody", "/police/custody", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"prison_type":prison_type,"reason":reason.strip_edges(),"duration_minutes":duration_minutes}, true)

func fetch_custody_status() -> Error:
    return _send("custody_status", "/police/custody/status", HTTPClient.METHOD_GET, {}, true)

func resign_from_army_or_police() -> Error:
    return _send("faction_resign", "/factions/resign", HTTPClient.METHOD_POST, {}, true)

func fetch_guard_discipline_profile(account_id: int) -> Error:
    if account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("guard_discipline_profile", "/republican-guard/discipline/%d" % account_id, HTTPClient.METHOD_GET, {}, true)

func dismiss_guard_member(account_id: int, reason: String) -> Error:
    if account_id <= 0 or reason.strip_edges().length() < 5: return ERR_INVALID_PARAMETER
    return _send("guard_member_dismiss", "/republican-guard/members/%d/dismiss?reason=%s" % [account_id, reason.uri_encode()], HTTPClient.METHOD_POST, {}, true)

func fetch_my_fines() -> Error:
    return _send("my_fines", "/police/fines", HTTPClient.METHOD_GET, {}, true)

func pay_traffic_fine(fine_id: int) -> Error:
    if fine_id <= 0: return ERR_INVALID_PARAMETER
    return _send("pay_fine", "/police/fines/%d/pay" % fine_id, HTTPClient.METHOD_POST, {}, true)

func fetch_impounded_vehicles() -> Error:
    return _send("impounded_vehicles", "/vehicles/impounded", HTTPClient.METHOD_GET, {}, true)

func release_impounded_vehicle(impound_id: int) -> Error:
    if impound_id <= 0: return ERR_INVALID_PARAMETER
    return _send("release_impound", "/vehicles/impounded/%d/release" % impound_id, HTTPClient.METHOD_POST, {}, true)


# V15: player phone inbox, crafting, achievements and secure player market.
func send_phone_message(recipient_account_id: int, message: String) -> Error:
    if recipient_account_id <= 0 or message.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    return _send("phone_send", "/phone/messages", HTTPClient.METHOD_POST, {"recipient_account_id":recipient_account_id,"message":message}, true)

func fetch_phone_messages(unread_only: bool = false) -> Error:
    return _send("phone_inbox", "/phone/messages?unread_only=" + str(unread_only).to_lower(), HTTPClient.METHOD_GET, {}, true)

func mark_phone_message_read(message_id: int) -> Error:
    if message_id <= 0: return ERR_INVALID_PARAMETER
    return _send("phone_read", "/phone/messages/%d/read" % message_id, HTTPClient.METHOD_POST, {}, true)

func fetch_crafting_recipes() -> Error:
    return _send("crafting_recipes", "/crafting/recipes", HTTPClient.METHOD_GET, {}, true)

func craft_item(recipe_id: String, quantity: int = 1) -> Error:
    if recipe_id.is_empty() or quantity < 1 or quantity > 20: return ERR_INVALID_PARAMETER
    return _send("craft_item", "/crafting/craft", HTTPClient.METHOD_POST, {"recipe_id":recipe_id,"quantity":quantity}, true)

func fetch_achievements() -> Error:
    return _send("achievements", "/progression/achievements", HTTPClient.METHOD_GET, {}, true)

func claim_achievement(achievement_key: String) -> Error:
    if achievement_key.is_empty(): return ERR_INVALID_PARAMETER
    return _send("achievement_claim", "/progression/achievements/" + achievement_key.uri_encode() + "/claim", HTTPClient.METHOD_POST, {}, true)

func create_player_trade(item_id: String, quantity: int, price: int) -> Error:
    if item_id.is_empty() or quantity < 1 or price < 1: return ERR_INVALID_PARAMETER
    return _send("trade_create", "/market/trades", HTTPClient.METHOD_POST, {"item_id":item_id,"quantity":quantity,"price":price}, true)

func fetch_player_trades() -> Error:
    return _send("trade_list", "/market/trades", HTTPClient.METHOD_GET, {}, true)

func buy_player_trade(listing_id: int) -> Error:
    if listing_id <= 0: return ERR_INVALID_PARAMETER
    return _send("trade_buy", "/market/trades/%d/buy" % listing_id, HTTPClient.METHOD_POST, {}, true)

func cancel_player_trade(listing_id: int) -> Error:
    if listing_id <= 0: return ERR_INVALID_PARAMETER
    return _send("trade_cancel", "/market/trades/%d/cancel" % listing_id, HTTPClient.METHOD_POST, {}, true)


func fetch_admin_players(search: String = "", limit: int = 50) -> Error:
    var query := "?limit=" + str(clampi(limit, 1, 100))
    if not search.is_empty(): query += "&search=" + search.uri_encode()
    return _send("admin_players", "/admin/players" + query, HTTPClient.METHOD_GET, {}, true)

func fetch_admin_player_detail(target_account_id: int) -> Error:
    if target_account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("admin_player_detail", "/admin/players/%d" % target_account_id, HTTPClient.METHOD_GET, {}, true)

func admin_teleport_player(target_account_id: int, position: Vector3) -> Error:
    if target_account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("admin_teleport", "/admin/players/teleport", HTTPClient.METHOD_POST, {"target_account_id":target_account_id,"x":position.x,"y":position.y,"z":position.z}, true)

# V16: support-ticket conversation and faction reference/access data.
func fetch_ticket_messages(ticket_id: int) -> Error:
    if ticket_id <= 0: return ERR_INVALID_PARAMETER
    return _send("ticket_messages", "/support/tickets/%d/messages" % ticket_id, HTTPClient.METHOD_GET, {}, true)

func reply_support_ticket(ticket_id: int, message: String) -> Error:
    if ticket_id <= 0 or message.strip_edges().length() < 2: return ERR_INVALID_PARAMETER
    return _send("ticket_reply", "/support/tickets/%d/messages" % ticket_id, HTTPClient.METHOD_POST, {"message":message}, true)

func fetch_faction_catalog() -> Error:
    return _send("faction_catalog", "/factions/catalog", HTTPClient.METHOD_GET, {}, false)

func fetch_my_faction_access() -> Error:
    return _send("faction_access", "/factions/my-access", HTTPClient.METHOD_GET, {}, true)


# V18 world-zone and combat-policy endpoints. PvP requests are authorized by the server.
func fetch_world_zones() -> Error:
    return _send("world_zones", "/world-zones", HTTPClient.METHOD_GET, {}, false)

func fetch_my_world_zone() -> Error:
    return _send("my_world_zone", "/world-zones/me", HTTPClient.METHOD_GET, {}, true)

func request_combat_authorization(target_account_id: int) -> Error:
    if target_account_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("combat_authorize", "/combat/authorize", HTTPClient.METHOD_POST, {"target_account_id": target_account_id}, true)

# V22 civic economy and careers. All money-changing requests go through the authoritative API.
func fetch_v22_economy_account() -> Error:
    return _send("v22_economy_account", "/v22/economy/account", HTTPClient.METHOD_GET, {}, true)
func fetch_v22_financial_ledger(limit: int = 100) -> Error:
    return _send("v22_ledger", "/v22/economy/ledger?limit=%d" % clampi(limit, 1, 200), HTTPClient.METHOD_GET, {}, true)
func transfer_v22_money(recipient_account_id: int, amount: int, idempotency_key: String, from_pocket: String = "bank", to_pocket: String = "bank", memo: String = "تحويل لاعب") -> Error:
    if idempotency_key.length() < 12 or amount <= 0: return ERR_INVALID_PARAMETER
    return _send("v22_transfer", "/v22/economy/transfer", HTTPClient.METHOD_POST, {"recipient_account_id":recipient_account_id,"amount":amount,"idempotency_key":idempotency_key,"from_pocket":from_pocket,"to_pocket":to_pocket,"memo":memo}, true)
func fetch_v22_jobs() -> Error:
    return _send("v22_jobs", "/v22/jobs", HTTPClient.METHOD_GET, {}, true)
func fetch_v22_job_state() -> Error:
    return _send("v22_job_state", "/v22/jobs/me", HTTPClient.METHOD_GET, {}, true)
func accept_v22_job(job_id: String) -> Error:
    return _send("v22_accept_job", "/v22/jobs/accept", HTTPClient.METHOD_POST, {"job_id":job_id}, true)
func start_v22_job() -> Error:
    if active_v22_job_run_id > 0: return ERR_BUSY
    return _send("v22_start_job", "/v22/jobs/start", HTTPClient.METHOD_POST, {}, true)
func progress_v22_job(run_id: int, stage_number: int, idempotency_key: String) -> Error:
    if run_id <= 0 or run_id != active_v22_job_run_id or stage_number != active_v22_job_stage + 1 or idempotency_key.length() < 12:
        return ERR_INVALID_PARAMETER
    return _send("v22_job_progress", "/v22/jobs/progress", HTTPClient.METHOD_POST, {"run_id":run_id,"stage":str(stage_number),"idempotency_key":idempotency_key}, true)
func complete_v22_job(run_id: int) -> Error:
    if run_id <= 0 or run_id != active_v22_job_run_id: return ERR_DOES_NOT_EXIST
    return _send("v22_job_complete", "/v22/jobs/complete/%d" % run_id, HTTPClient.METHOD_POST, {}, true)
func abandon_v22_job(run_id: int) -> Error:
    if run_id <= 0 or run_id != active_v22_job_run_id: return ERR_DOES_NOT_EXIST
    return _send("v22_job_abandon", "/v22/jobs/abandon/%d" % run_id, HTTPClient.METHOD_POST, {}, true)
func fetch_v22_businesses() -> Error:
    return _send("v22_businesses", "/v22/businesses/me", HTTPClient.METHOD_GET, {}, true)
func fetch_v22_invoices() -> Error:
    return _send("v22_invoices", "/v22/invoices", HTTPClient.METHOD_GET, {}, true)
func pay_v22_invoice(invoice_id: int) -> Error:
    return _send("v22_pay_invoice", "/v22/invoices/%d/pay" % invoice_id, HTTPClient.METHOD_POST, {}, true)
func found_v22_business(business_key: String, business_name: String) -> Error:
    return _send("v22_found_business", "/v22/businesses/found", HTTPClient.METHOD_POST, {"business_key":business_key,"name":business_name}, true)
func hire_v22_employee(business_id: int, account_id: int, salary: int, role: String = "staff") -> Error:
    return _send("v22_hire", "/v22/businesses/%d/hire" % business_id, HTTPClient.METHOD_POST, {"account_id":account_id,"salary":salary,"role":role}, true)
func run_v22_payroll(business_id: int) -> Error:
    return _send("v22_payroll", "/v22/businesses/%d/payroll" % business_id, HTTPClient.METHOD_POST, {}, true)
func set_v22_property_door(property_id: int, door_key: String, locked: bool) -> Error:
    return _send("v22_door", "/v22/properties/%d/doors" % property_id, HTTPClient.METHOD_POST, {"door_key":door_key,"locked":locked}, true)
func accept_v22_rental(property_id: int, rental_id: int) -> Error:
    return _send("v22_rent_accept", "/v22/properties/%d/rent/%d/accept" % [property_id,rental_id], HTTPClient.METHOD_POST, {}, true)
func deposit_v22_business(business_id: int, amount: int, idempotency_key: String) -> Error:
    if business_id <= 0 or amount <= 0 or idempotency_key.length() < 12: return ERR_INVALID_PARAMETER
    return _send("v22_business_deposit", "/v22/businesses/%d/deposit?amount=%d" % [business_id, amount], HTTPClient.METHOD_POST, {"idempotency_key":idempotency_key}, true)
func fetch_v22_commercial_sites() -> Error:
    return _send("v22_commercial_catalog", "/v22/properties/commercial/catalog", HTTPClient.METHOD_GET, {}, true)
func buy_v22_commercial_site(site_key: String, idempotency_key: String) -> Error:
    return _send("v22_commercial_buy", "/v22/properties/commercial/buy", HTTPClient.METHOD_POST, {"site_key":site_key,"idempotency_key":idempotency_key}, true)


# V28.4: authoritative emergency calls and EMS field-care workflow.
func create_rp_emergency_incident(service: String, category: String, description: String) -> Error:
    if not ["police", "ems", "mechanic", "security"].has(service): return ERR_INVALID_PARAMETER
    if description.strip_edges().length() < 5: return ERR_INVALID_PARAMETER
    return _send("rp_emergency_create", "/rp/emergency/incidents", HTTPClient.METHOD_POST, {"service":service,"category":category,"description":description.strip_edges()}, true)

func fetch_rp_emergency_incidents(service: String) -> Error:
    if not ["police", "ems", "mechanic", "security"].has(service): return ERR_INVALID_PARAMETER
    return _send("rp_emergency_list", "/rp/emergency/incidents?service=" + service.uri_encode(), HTTPClient.METHOD_GET, {}, true)

func claim_rp_emergency_incident(incident_id: int) -> Error:
    if incident_id <= 0: return ERR_INVALID_PARAMETER
    return _send("rp_emergency_claim", "/rp/emergency/incidents/%d/claim" % incident_id, HTTPClient.METHOD_POST, {}, true)

func update_rp_emergency_incident(incident_id: int, status: String, outcome: String = "") -> Error:
    if incident_id <= 0 or not ["enroute", "on_scene", "transporting", "resolved", "cancelled"].has(status): return ERR_INVALID_PARAMETER
    return _send("rp_emergency_status", "/rp/emergency/incidents/%d/status" % incident_id, HTTPClient.METHOD_PATCH, {"status":status,"outcome":outcome}, true)

func treat_rp_emergency_patient(incident_id: int, treatment: String) -> Error:
    if incident_id <= 0 or not ["first_aid", "stabilize", "revive", "medical_kit"].has(treatment): return ERR_INVALID_PARAMETER
    return _send("rp_emergency_treat", "/rp/emergency/incidents/%d/treat" % incident_id, HTTPClient.METHOD_POST, {"treatment":treatment}, true)

func fetch_rp_emergency_history(incident_id: int) -> Error:
    if incident_id <= 0: return ERR_INVALID_PARAMETER
    return _send("rp_emergency_history", "/rp/emergency/incidents/%d/history" % incident_id, HTTPClient.METHOD_GET, {}, true)

# V28.5: civic identity, written driver exams, licensing decisions and road checks.
func fetch_v28_civic_identity() -> Error:
    return _send("v28_civic_identity", "/rp/civic/identity", HTTPClient.METHOD_GET, {}, true)

func apply_v28_driver_license(license_type: String) -> Error:
    if not ["car", "commercial"].has(license_type): return ERR_INVALID_PARAMETER
    return _send("v28_license_apply", "/rp/civic/licenses/apply", HTTPClient.METHOD_POST, {"license_type":license_type}, true)

func submit_v28_license_exam(application_id: int, answers: Array[int]) -> Error:
    if application_id <= 0 or answers.size() != 5: return ERR_INVALID_PARAMETER
    return _send("v28_license_exam", "/rp/civic/licenses/%d/written-exam" % application_id, HTTPClient.METHOD_POST, {"answers":answers}, true)

func decide_v28_driver_license(application_id: int, decision: String, reason: String) -> Error:
    if application_id <= 0 or not ["approve", "reject"].has(decision) or reason.strip_edges().length() < 5: return ERR_INVALID_PARAMETER
    return _send("v28_license_decision", "/rp/civic/licenses/%d/decision" % application_id, HTTPClient.METHOD_POST, {"decision":decision,"reason":reason.strip_edges()}, true)

func register_v28_owned_vehicle(vehicle_id: int) -> Error:
    if vehicle_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v28_vehicle_register", "/rp/civic/vehicles/%d/register" % vehicle_id, HTTPClient.METHOD_POST, {}, true)

func fetch_v28_road_check(vehicle_id: int) -> Error:
    if vehicle_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v28_road_check", "/rp/civic/vehicles/%d/road-check" % vehicle_id, HTTPClient.METHOD_GET, {}, true)

func fetch_v28_license_questions() -> Error:
    return _send("v28_license_questions", "/rp/civic/licenses/exam/questions", HTTPClient.METHOD_GET, {}, true)

# V39 mechanic and taxi service APIs.
func v39_mechanic_create_order(x: float, z: float, vehicle_id: int = 0, kind: String = "repair", repair_type: String = "body") -> Error:
    var body := {"x":x,"z":z,"kind":kind,"repair_type":repair_type}
    if vehicle_id > 0: body["vehicle_id"] = vehicle_id
    return _send("v39_mechanic_create", "/v39/mechanic/orders", HTTPClient.METHOD_POST, body, true)
func v39_mechanic_orders() -> Error:
    return _send("v39_mechanic_list", "/v39/mechanic/orders", HTTPClient.METHOD_GET, {}, true)
func v39_mechanic_history() -> Error:
    return _send("v39_mechanic_history", "/v39/mechanic/history", HTTPClient.METHOD_GET, {}, true)
func v39_mechanic_accept(order_id: int) -> Error:
    return _send("v39_mechanic_accept", "/v39/mechanic/orders/%d/accept" % order_id, HTTPClient.METHOD_POST, {}, true)
func v39_mechanic_complete(order_id: int, x: float, z: float) -> Error:
    return _send("v39_mechanic_complete", "/v39/mechanic/orders/%d/complete" % order_id, HTTPClient.METHOD_POST, {"x":x,"z":z}, true)
func v39_taxi_register() -> Error:
    return _send("v39_taxi_register", "/v39/taxi/driver/register", HTTPClient.METHOD_POST, {}, true)
func v39_taxi_offline() -> Error:
    return _send("v39_taxi_offline", "/v39/taxi/driver/offline", HTTPClient.METHOD_POST, {}, true)
func v39_taxi_create_ride(x: float, z: float, dest_x: float, dest_z: float) -> Error:
    return _send("v39_taxi_create", "/v39/taxi/rides", HTTPClient.METHOD_POST, {"x":x,"z":z,"dest_x":dest_x,"dest_z":dest_z}, true)
func v39_taxi_rides() -> Error:
    return _send("v39_taxi_list", "/v39/taxi/rides", HTTPClient.METHOD_GET, {}, true)
func v39_taxi_history() -> Error:
    return _send("v39_taxi_history", "/v39/taxi/history", HTTPClient.METHOD_GET, {}, true)
func v39_taxi_driver_profile() -> Error:
    return _send("v39_taxi_driver_profile", "/v39/taxi/driver/profile", HTTPClient.METHOD_GET, {}, true)
func v39_taxi_accept(ride_id: int) -> Error:
    return _send("v39_taxi_accept", "/v39/taxi/rides/%d/accept" % ride_id, HTTPClient.METHOD_POST, {}, true)
func v39_taxi_start(ride_id: int, x: float, z: float) -> Error:
    return _send("v39_taxi_start", "/v39/taxi/rides/%d/start" % ride_id, HTTPClient.METHOD_POST, {"x":x,"z":z}, true)
func v39_taxi_meter(ride_id: int, x: float, z: float) -> Error:
    return _send("v39_taxi_meter", "/v39/taxi/rides/%d/meter" % ride_id, HTTPClient.METHOD_POST, {"x":x,"z":z}, true)
func v39_taxi_complete(ride_id: int, x: float, z: float) -> Error:
    return _send("v39_taxi_complete", "/v39/taxi/rides/%d/complete" % ride_id, HTTPClient.METHOD_POST, {"x":x,"z":z}, true)
func v39_taxi_rate(ride_id: int, rating: int) -> Error:
    return _send("v39_taxi_rate", "/v39/taxi/rides/%d/rate" % ride_id, HTTPClient.METHOD_POST, {"rating":rating}, true)


# V52: server-authoritative street racing and premium Gold wallet.
func fetch_v52_gold_balance() -> Error:
    return _send("v52_gold_balance", "/v52/wallet/gold", HTTPClient.METHOD_GET, {}, true)

func fetch_v52_gold_ledger(limit: int = 100) -> Error:
    return _send("v52_gold_ledger", "/v52/wallet/gold/ledger?limit=" + str(clampi(limit, 1, 200)), HTTPClient.METHOD_GET, {}, true)

func fetch_v52_races() -> Error:
    return _send("v52_races", "/v52/races", HTTPClient.METHOD_GET, {}, true)

func fetch_v52_race_schedule() -> Error:
    return _send("v52_race_schedule", "/v52/races/schedule", HTTPClient.METHOD_GET, {}, true)

func create_v52_race(title: String, checkpoints: Array[Dictionary], max_players: int = 100) -> Error:
    var clean_title := title.strip_edges()
    if clean_title.length() < 3 or clean_title.length() > 80 or checkpoints.size() < 2 or checkpoints.size() > 50:
        return ERR_INVALID_PARAMETER
    for point in checkpoints:
        if not point.has_all(["key", "x", "y", "z"]):
            return ERR_INVALID_DATA
    return _send("v52_race_create", "/v52/races", HTTPClient.METHOD_POST, {"title":clean_title,"checkpoints":checkpoints,"max_players":clampi(max_players, 2, 100)}, true)

func join_v52_race(race_id: int, vehicle_id: int) -> Error:
    if race_id <= 0 or vehicle_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v52_race_join", "/v52/races/" + str(race_id) + "/join", HTTPClient.METHOD_POST, {"vehicle_id":vehicle_id}, true)

func start_v52_race(race_id: int) -> Error:
    if race_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v52_race_start", "/v52/races/" + str(race_id) + "/start", HTTPClient.METHOD_POST, {}, true)

func submit_v52_race_checkpoint(race_id: int, checkpoint_key: String) -> Error:
    var key := checkpoint_key.strip_edges()
    if race_id <= 0 or key.is_empty() or key.length() > 64: return ERR_INVALID_PARAMETER
    return _send("v52_race_checkpoint", "/v52/races/" + str(race_id) + "/checkpoint", HTTPClient.METHOD_POST, {"checkpoint_key":key}, true)

func fetch_v52_race_leaderboard(race_id: int) -> Error:
    if race_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v52_race_leaderboard", "/v52/races/" + str(race_id) + "/leaderboard", HTTPClient.METHOD_GET, {}, true)

func settle_v52_race(race_id: int) -> Error:
    if race_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v52_race_settle", "/v52/races/" + str(race_id) + "/settle", HTTPClient.METHOD_POST, {}, true)


func fetch_faction_recruitment_config() -> Error:
    return _send("faction_recruitment_config", "/factions/recruitment/config", HTTPClient.METHOD_GET, {}, false)

func sign_faction_recruitment(faction_id: String, contract_accepted: bool = false) -> Error:
    if faction_id not in ["police", "ems", "army", "republican_guard"] or not contract_accepted:
        return ERR_INVALID_PARAMETER
    return _send("faction_recruitment_sign", "/factions/recruitment/sign", HTTPClient.METHOD_POST,
        {"faction_id": faction_id, "contract_accepted": true}, true)

func fetch_my_faction_recruitment() -> Error:
    return _send("faction_recruitment_me", "/factions/recruitment/me", HTTPClient.METHOD_GET, {}, true)

func fetch_faction_recruitment_board() -> Error:
    return _send("faction_recruitment_board", "/factions/recruitment/board", HTTPClient.METHOD_GET, {}, true)

func start_faction_voice_interview(recruitment_id: int) -> Error:
    if recruitment_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("faction_interview_start", "/factions/recruitment/interview/start", HTTPClient.METHOD_POST, {"recruitment_id": recruitment_id}, true)

func complete_faction_training_task(task_id: String) -> Error:
    if task_id not in ["hq_orientation", "basic_training"]:
        return ERR_INVALID_PARAMETER
    return _send("faction_training_complete", "/factions/recruitment/training/complete",
        HTTPClient.METHOD_POST, {"task_id": task_id}, true)

func respond_faction_recruitment_invite(invite_id: int, accepted: bool) -> Error:
    if invite_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("faction_invite_respond", "/factions/recruitment/invite/respond",
        HTTPClient.METHOD_POST, {"invite_id": invite_id, "accepted": accepted}, true)


func fetch_radio_channels() -> Error:
    return _send("radio_channels", "/v67/radio/channels", HTTPClient.METHOD_GET, {}, true)

func fetch_radio_token(channel_id: String) -> Error:
    var clean := channel_id.strip_edges()
    if clean.is_empty() or clean.length() > 64:
        return ERR_INVALID_PARAMETER
    return _send("radio_token", "/v67/radio/token", HTTPClient.METHOD_POST, {"channel_id":clean}, true)

func fetch_world_voice_token() -> Error:
    return _send("world_voice_token", "/v66/voice/world-token", HTTPClient.METHOD_POST, {}, true)


# V86 private phone calls: signaling is server-authoritative and restricted to accepted friends.
func create_v86_phone_call(recipient_account_id: int) -> Error:
    if recipient_account_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v86_phone_call_create", "/v86/phone-calls", HTTPClient.METHOD_POST,
        {"recipient_account_id": recipient_account_id}, true)

func fetch_v86_phone_calls() -> Error:
    return _send("v86_phone_calls", "/v86/phone-calls", HTTPClient.METHOD_GET, {}, true)

func decide_v86_phone_call(call_id: int, decision: String) -> Error:
    if call_id <= 0 or not ["accept", "decline"].has(decision):
        return ERR_INVALID_PARAMETER
    return _send("v86_phone_call_decision", "/v86/phone-calls/%d/decision" % call_id,
        HTTPClient.METHOD_POST, {"decision": decision}, true)

func end_v86_phone_call(call_id: int) -> Error:
    if call_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v86_phone_call_end", "/v86/phone-calls/%d/end" % call_id,
        HTTPClient.METHOD_POST, {}, true)

func fetch_v86_phone_call_audio_token(call_id: int) -> Error:
    if call_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v86_phone_call_audio_token", "/v86/phone-calls/%d/audio-token" % call_id,
        HTTPClient.METHOD_POST, {}, true)


func submit_faction_voice_interview_result(recruitment_id: int, passed: bool) -> Error:
    if recruitment_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("faction_interview_result", "/factions/recruitment/interview/result", HTTPClient.METHOD_POST, {"recruitment_id": recruitment_id, "passed": passed}, true)

# V51-V57 gameplay API methods for the server-authoritative systems.

func v51_activity_board() -> Error:
    return _send("v51_activity_board", "/v51/activity-board", HTTPClient.METHOD_GET, {}, true)


# V52: server-verified daily missions; rewards are never calculated by the client.


func fetch_v55_gang_mentorships() -> Error:
    return _send("v55_mentorships", "/v55/mentorship", HTTPClient.METHOD_GET, {}, true)


func assign_v55_gang_mentor(mentor_account_id: int, mentee_account_id: int) -> Error:
    if mentor_account_id <= 0 or mentee_account_id <= 0 or mentor_account_id == mentee_account_id:
        return ERR_INVALID_PARAMETER
    return _send("v55_mentorship_assign", "/v55/mentorship", HTTPClient.METHOD_POST, {"mentor_account_id":mentor_account_id,"mentee_account_id":mentee_account_id}, true)


func claim_v55_gang_mentorship_reward(mentorship_id: int, milestone: int) -> Error:
    if mentorship_id <= 0 or not milestone in [1, 3, 5]:
        return ERR_INVALID_PARAMETER
    return _send("v55_mentorship_claim", "/v55/mentorship/" + str(mentorship_id) + "/claim/" + str(milestone), HTTPClient.METHOD_POST, {}, true)


func fetch_v52_daily_missions() -> Error:
    return _send("v52_daily_missions", "/v52/daily-missions", HTTPClient.METHOD_GET, {}, true)


func claim_v52_daily_mission(mission_key: String) -> Error:
    if not mission_key in ["two_civilian_jobs"]:
        return ERR_INVALID_PARAMETER
    return _send("v52_daily_mission_claim", "/v52/daily-missions/" + mission_key + "/claim", HTTPClient.METHOD_POST, {}, true)


# V96 rotating events: schedule, server-verified sign-up, attendance and rewards.
func fetch_v96_live_event_schedule() -> Error:
    return _send("v96_event_schedule", "/v96/events/schedule", HTTPClient.METHOD_GET, {}, true)

func fetch_v96_live_event_history() -> Error:
    return _send("v96_event_history", "/v96/events/me", HTTPClient.METHOD_GET, {}, true)

func register_v96_live_event(event_key: String, event_date: String = "", role: String = "support") -> Error:
    if event_key.strip_edges().is_empty() or role.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    var path := "/v96/events/" + event_key.uri_encode() + "/register"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_event_register", path, HTTPClient.METHOD_POST, {"role":role.strip_edges()}, true)

func checkin_v96_live_event(event_key: String, event_date: String = "") -> Error:
    if event_key.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    var path := "/v96/events/" + event_key.uri_encode() + "/check-in"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_event_checkin", path, HTTPClient.METHOD_POST, {}, true)

func advance_v96_live_event(event_key: String, event_date: String = "") -> Error:
    if event_key.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    var path := "/v96/events/" + event_key.uri_encode() + "/advance"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_event_advance", path, HTTPClient.METHOD_POST, {}, true)


func claim_v96_live_event_reward(event_key: String, event_date: String = "") -> Error:
    if event_key.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    var path := "/v96/events/" + event_key.uri_encode() + "/claim"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_event_claim", path, HTTPClient.METHOD_POST, {}, true)

func fetch_v96_live_event_roster(event_key: String, event_date: String = "") -> Error:
    if event_key.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    var path := "/v96/events/" + event_key.uri_encode() + "/roster"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_event_roster", path, HTTPClient.METHOD_GET, {}, true)

func fetch_v96_diamond_state(event_date: String = "") -> Error:
    var path := "/v96/diamond/state"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_diamond_state", path, HTTPClient.METHOD_GET, {}, true)

func raise_v96_diamond_alert(reason_key: String, event_date: String = "") -> Error:
    var reason := reason_key.strip_edges().to_lower()
    if not ["guard_spotted", "camera_spotted", "gunfire"].has(reason):
        return ERR_INVALID_PARAMETER
    var path := "/v96/diamond/alert"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_diamond_alert", path, HTTPClient.METHOD_POST, {"reason_key":reason}, true)

func update_v96_diamond_role(role: String, event_date: String = "") -> Error:
    var key := role.strip_edges().to_lower()
    if not ["support", "scout", "technician", "assault", "driver", "cargo_guard"].has(key):
        return ERR_INVALID_PARAMETER
    var path := "/v96/diamond/role"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_diamond_role", path, HTTPClient.METHOD_POST, {"role":key}, true)

func interact_v96_diamond(interaction_key: String, vault_code: String = "", event_date: String = "") -> Error:
    var allowed := [
        "front_gate", "security_terminal", "admin_console", "laser_panel",
        "vault_keypad", "diamond_case", "pickup_bag",
        "extraction_primary", "extraction_secondary"
    ]
    var key := interaction_key.strip_edges().to_lower()
    if not allowed.has(key):
        return ERR_INVALID_PARAMETER
    if key == "vault_keypad" and (vault_code.length() != 4 or not vault_code.is_valid_int()):
        return ERR_INVALID_PARAMETER
    var path := "/v96/diamond/interact"
    if not event_date.strip_edges().is_empty():
        path += "?event_date=" + event_date.strip_edges().uri_encode()
    return _send("v96_diamond_interact", path, HTTPClient.METHOD_POST,
        {"interaction_key":key,"vault_code":vault_code}, true)



# V73: luxury gang HQ routing, treasury, store, training and gang-only activities.
func fetch_v73_gang_catalog() -> Error:
    return _send("v73_gang_catalog", "/v73/gangs/catalog", HTTPClient.METHOD_GET, {}, false)

func enter_v73_gang_hq() -> Error:
    return _send("v73_gang_hq_enter", "/v73/gangs/hq/enter", HTTPClient.METHOD_POST, {}, true)

func fetch_v73_gang_hq() -> Error:
    return _send("v73_gang_hq_state", "/v73/gangs/hq", HTTPClient.METHOD_GET, {}, true)

func deposit_v73_gang_vault(amount: int) -> Error:
    if amount <= 0: return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v73_gang_vault_deposit", {"amount":amount})
    if body.is_empty(): return ERR_BUSY
    return _send("v73_gang_vault_deposit", "/v73/gangs/vault/deposit", HTTPClient.METHOD_POST, body, true)

func withdraw_v73_gang_vault(amount: int) -> Error:
    if amount <= 0: return ERR_INVALID_PARAMETER
    return _send("v73_gang_vault_withdraw", "/v73/gangs/vault/withdraw", HTTPClient.METHOD_POST, {"amount":amount}, true)

func purchase_v73_gang_item(item_key: String, quantity: int = 1) -> Error:
    var clean_item := item_key.strip_edges()
    if clean_item.is_empty() or quantity < 1 or quantity > 10: return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_store_purchase", {"item_key":clean_item,"quantity":quantity})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_store_purchase", "/v81/gangs/store/purchase", HTTPClient.METHOD_POST, body, true)

func start_v73_gang_training() -> Error:
    return _send("v73_gang_training_start", "/v73/gangs/training/start", HTTPClient.METHOD_POST, {}, true)

func complete_v73_gang_training(training_id: int) -> Error:
    if training_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v73_gang_training_complete", "/v73/gangs/training/" + str(training_id) + "/complete", HTTPClient.METHOD_POST, {}, true)

func start_v73_gang_activity(activity_key: String) -> Error:
    if not activity_key in ["industrial", "smuggling", "resources"]: return ERR_INVALID_PARAMETER
    return _send("v73_gang_activity_start", "/v73/gangs/activities/start", HTTPClient.METHOD_POST, {"activity_key":activity_key}, true)

func complete_v73_gang_activity(activity_id: int) -> Error:
    if activity_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v73_gang_activity_complete", "/v73/gangs/activities/" + str(activity_id) + "/complete", HTTPClient.METHOD_POST, {}, true)

func complete_v73_gang_activity_objective(activity_id: int, objective_key: String) -> Error:
    if activity_id <= 0 or objective_key.strip_edges().is_empty(): return ERR_INVALID_PARAMETER
    return _send("v73_gang_activity_objective", "/v73/gangs/activities/" + str(activity_id) + "/objectives/" + objective_key.uri_encode() + "/complete", HTTPClient.METHOD_POST, {}, true)

func claim_v73_gang_daily_reward() -> Error:
    return _send("v73_gang_daily_claim", "/v73/gangs/daily/claim", HTTPClient.METHOD_POST, {}, true)

func fetch_v73_gang_leaderboards() -> Error:
    return _send("v73_gang_leaderboards", "/v73/gangs/leaderboards", HTTPClient.METHOD_GET, {}, true)

func fetch_v73_gang_individual_leaderboards() -> Error:
    return _send("v73_gang_individual_leaderboards", "/v73/gangs/leaderboards/individuals", HTTPClient.METHOD_GET, {}, true)

# V76: server-authorized gang CCTV, patrol assignment and HQ lockdown.
func fetch_v76_gang_security() -> Error:
    return _send("v76_gang_security_state", "/v76/gangs/security", HTTPClient.METHOD_GET, {}, true)

func view_v76_gang_camera(camera_key: String) -> Error:
    if not camera_key in ["gate_west", "gate_east", "perimeter_north", "garage"]:
        return ERR_INVALID_PARAMETER
    return _send("v76_gang_camera_view", "/v76/gangs/security/cameras/" + camera_key + "/view", HTTPClient.METHOD_POST, {}, true)

func configure_v76_gang_camera(camera_key: String, enabled: bool, pan: float, tilt: float, fov: float) -> Error:
    if not camera_key in ["gate_west", "gate_east", "perimeter_north", "garage"]:
        return ERR_INVALID_PARAMETER
    if pan < -180.0 or pan > 180.0 or tilt < -35.0 or tilt > 35.0 or fov < 35.0 or fov > 90.0:
        return ERR_INVALID_PARAMETER
    return _send("v76_gang_camera_config", "/v76/gangs/security/cameras/" + camera_key,
        HTTPClient.METHOD_PATCH, {"enabled":enabled,"pan":pan,"tilt":tilt,"fov":fov}, true)

func assign_v76_gang_patrol(guard_key: String, route_key: String, status: String = "active") -> Error:
    if not guard_key in ["gate", "perimeter"] or not route_key in ["entrance", "perimeter", "garage", "stationary"] or not status in ["active", "paused"]:
        return ERR_INVALID_PARAMETER
    return _send("v76_gang_patrol_assignment", "/v76/gangs/security/guards/" + guard_key + "/patrol",
        HTTPClient.METHOD_PATCH, {"route_key":route_key,"status":status}, true)

func set_v76_gang_lockdown(enabled: bool) -> Error:
    return _send("v76_gang_lockdown", "/v76/gangs/security/lockdown",
        HTTPClient.METHOD_POST, {"enabled":enabled}, true)

func fetch_v76_gang_security_events() -> Error:
    return _send("v76_gang_security_events", "/v76/gangs/security/events?limit=50", HTTPClient.METHOD_GET, {}, true)

# V77: weekly gang season standings and server-side prize claims.
func fetch_v77_gang_season() -> Error:
    return _send("v77_gang_season_state", "/v77/gangs/season", HTTPClient.METHOD_GET, {}, true)

func claim_v77_gang_season_prize() -> Error:
    return _send("v77_gang_season_claim", "/v77/gangs/season/claim", HTTPClient.METHOD_POST, {}, true)

# V77: bilateral gang diplomacy controls.
func fetch_v77_gang_diplomacy() -> Error:
    return _send("v77_gang_diplomacy", "/v77/gangs/diplomacy", HTTPClient.METHOD_GET, {}, true)

func propose_v77_gang_alliance(target_gang_id: int) -> Error:
    if target_gang_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v77_gang_alliance_propose", "/v77/gangs/alliances/propose", HTTPClient.METHOD_POST, {"target_gang_id":target_gang_id}, true)

func accept_v77_gang_alliance(alliance_id: int) -> Error:
    if alliance_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v77_gang_alliance_accept", "/v77/gangs/alliances/" + str(alliance_id) + "/accept", HTTPClient.METHOD_POST, {}, true)

func end_v77_gang_alliance(alliance_id: int) -> Error:
    if alliance_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v77_gang_alliance_end", "/v77/gangs/alliances/" + str(alliance_id) + "/end", HTTPClient.METHOD_POST, {}, true)

func propose_v77_gang_war(target_gang_id: int) -> Error:
    if target_gang_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v77_gang_war_propose", "/v77/gangs/wars/propose", HTTPClient.METHOD_POST, {"target_gang_id":target_gang_id}, true)

func accept_v77_gang_war(war_id: int) -> Error:
    if war_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v77_gang_war_accept", "/v77/gangs/wars/" + str(war_id) + "/accept", HTTPClient.METHOD_POST, {}, true)

func reject_v77_gang_war(war_id: int) -> Error:
    if war_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v77_gang_war_reject", "/v77/gangs/wars/" + str(war_id) + "/reject", HTTPClient.METHOD_POST, {}, true)

# V78: war score is read-only to clients; only the server's verified activity pipeline writes points.
func fetch_v78_gang_war_score(war_id: int) -> Error:
    if war_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v78_gang_war_score", "/v78/gangs/wars/" + str(war_id) + "/score", HTTPClient.METHOD_GET, {}, true)

func finalize_v78_gang_war(war_id: int) -> Error:
    if war_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v78_gang_war_finalize", "/v78/gangs/wars/" + str(war_id) + "/finalize", HTTPClient.METHOD_POST, {}, true)

func fetch_v79_treasury_requests() -> Error:
    return _send("v79_treasury_list", "/v79/gangs/treasury/requests", HTTPClient.METHOD_GET, {}, true)

func create_v79_treasury_request(amount: int, reason: String) -> Error:
    var clean_reason := reason.strip_edges()
    if amount <= 0 or amount > 1000000 or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    # Keep one stable idempotency key until the server confirms creation.
    if not _pending_v79_treasury_request_key.is_empty():
        if _pending_v79_treasury_amount != amount or _pending_v79_treasury_reason != clean_reason:
            return ERR_BUSY
    else:
        _pending_v79_treasury_request_key = Crypto.new().generate_random_bytes(16).hex_encode()
        _pending_v79_treasury_amount = amount
        _pending_v79_treasury_reason = clean_reason
    return _send("v79_treasury_create", "/v79/gangs/treasury/requests", HTTPClient.METHOD_POST,
        {"amount":amount,"reason":clean_reason,"request_key":_pending_v79_treasury_request_key}, true)

func approve_v79_treasury_request(request_id: int) -> Error:
    if request_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v79_treasury_approve", "/v79/gangs/treasury/approve", HTTPClient.METHOD_POST,
        {"request_id":request_id}, true)

func cancel_v79_treasury_request(request_id: int) -> Error:
    if request_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v79_treasury_cancel", "/v79/gangs/treasury/cancel", HTTPClient.METHOD_POST,
        {"request_id":request_id}, true)

func reject_v79_treasury_request(request_id: int) -> Error:
    if request_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v79_treasury_reject", "/v79/gangs/treasury/reject", HTTPClient.METHOD_POST,
        {"request_id":request_id}, true)

# V80: audited membership, invitations, ranks, discipline and audit history.
func fetch_v80_gang_warning_history(limit: int = 50, offset: int = 0) -> Error:
    var safe_limit := clampi(limit, 1, 100)
    var safe_offset := clampi(offset, 0, 100000)
    return _send("v80_warning_history",
        "/v80/gangs/warnings?limit=" + str(safe_limit) + "&offset=" + str(safe_offset),
        HTTPClient.METHOD_GET, {}, true)


func fetch_v80_gang_members() -> Error:
    return _send("v80_members", "/v80/gangs/members", HTTPClient.METHOD_GET, {}, true)

func fetch_v80_gang_invites() -> Error:
    return _send("v80_invites", "/v80/gangs/invites", HTTPClient.METHOD_GET, {}, true)

func accept_v80_gang_invite(invite_id: int) -> Error:
    if invite_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v80_invite_accept", "/v80/gangs/invites/accept", HTTPClient.METHOD_POST, {"invite_id":invite_id}, true)

func decline_v80_gang_invite(invite_id: int) -> Error:
    if invite_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v80_invite_decline", "/v80/gangs/invites/decline", HTTPClient.METHOD_POST, {"invite_id":invite_id}, true)

func create_v80_gang_invite(account_id: int) -> Error:
    if account_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v80_invite", "/v80/gangs/invites", HTTPClient.METHOD_POST, {"account_id":account_id}, true)

func set_v80_gang_member_rank(account_id: int, rank: String) -> Error:
    if account_id <= 0 or not rank in ["deputy", "captain", "coordinator", "warrior", "recruit"]: return ERR_INVALID_PARAMETER
    return _send("v80_rank", "/v80/gangs/members/rank", HTTPClient.METHOD_POST,
        {"account_id":account_id,"rank":rank}, true)

func remove_v80_gang_member(account_id: int, reason: String) -> Error:
    if account_id <= 0 or reason.strip_edges().length() < 8 or reason.strip_edges().length() > 180: return ERR_INVALID_PARAMETER
    return _send("v80_remove", "/v80/gangs/members/remove", HTTPClient.METHOD_POST,
        {"account_id":account_id,"reason":reason.strip_edges()}, true)

func warn_v80_gang_member(account_id: int, reason: String) -> Error:
    if account_id <= 0 or reason.strip_edges().length() < 8 or reason.strip_edges().length() > 180: return ERR_INVALID_PARAMETER
    return _send("v80_warning", "/v80/gangs/members/warnings", HTTPClient.METHOD_POST,
        {"account_id":account_id,"reason":reason.strip_edges()}, true)

func clear_v80_gang_warning(warning_id: int, reason: String) -> Error:
    if warning_id <= 0 or reason.strip_edges().length() < 8 or reason.strip_edges().length() > 180: return ERR_INVALID_PARAMETER
    return _send("v80_warning_clear", "/v80/gangs/members/warnings/clear", HTTPClient.METHOD_POST,
        {"warning_id":warning_id,"reason":reason.strip_edges()}, true)

func leave_v80_gang(reason: String) -> Error:
    if reason.strip_edges().length() < 8 or reason.strip_edges().length() > 180: return ERR_INVALID_PARAMETER
    return _send("v80_leave", "/v80/gangs/leave", HTTPClient.METHOD_POST, {"reason":reason.strip_edges()}, true)

func fetch_v80_gang_audit(limit: int = 50) -> Error:
    return _send("v80_audit", "/v80/gangs/audit?limit=" + str(clampi(limit, 1, 100)), HTTPClient.METHOD_GET, {}, true)


func fetch_v73_gang_active_activity() -> Error:
    return _send("v73_gang_active_activity", "/v73/gangs/activities/active", HTTPClient.METHOD_GET, {}, true)

# Backward-compatible method name; all rank changes now use audited V80 authority.
func change_v73_gang_rank(account_id: int, rank: String) -> Error:
    return set_v80_gang_member_rank(account_id, rank)


# V53 player-owned businesses and staff management.


func fetch_v53_business_catalog() -> Error:
    return _send("v53_business_catalog", "/v53/businesses/catalog", HTTPClient.METHOD_GET, {}, false)


func fetch_v53_my_businesses() -> Error:
    return _send("v53_my_businesses", "/v53/businesses/mine", HTTPClient.METHOD_GET, {}, true)


func buy_v53_business(business_key: String, location_key: String = "") -> Error:
    if not business_key in ["corner_cafe", "auto_detail", "market_store"]:
        return ERR_INVALID_PARAMETER
    var body := {"business_key":business_key}
    if not location_key.strip_edges().is_empty():
        if location_key.length() > 48:
            return ERR_INVALID_PARAMETER
        body["location_key"] = location_key
    return _send("v53_business_buy", "/v53/businesses/buy", HTTPClient.METHOD_POST, body, true)


func invite_v53_employee(business_id: int, employee_account_id: int) -> Error:
    if business_id <= 0 or employee_account_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v53_invite_employee", "/v53/businesses/" + str(business_id) + "/employees/invite", HTTPClient.METHOD_POST, {"employee_account_id":employee_account_id}, true)


func accept_v53_business_invite(invitation_id: int) -> Error:
    if invitation_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v53_accept_business_invite", "/v53/businesses/invitations/" + str(invitation_id) + "/accept", HTTPClient.METHOD_POST, {}, true)


func deposit_v53_business_funds(business_id: int, amount: int) -> Error:
    if business_id <= 0 or amount <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v53_business_deposit", "/v53/businesses/" + str(business_id) + "/deposit", HTTPClient.METHOD_POST, {"amount":amount}, true)


func run_v53_business_payroll(business_id: int) -> Error:
    if business_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v53_business_payroll", "/v53/businesses/" + str(business_id) + "/payroll", HTTPClient.METHOD_POST, {}, true)


# V54 service contracts: client funds stay escrowed until buyer approval or admin dispute resolution.


func v54_service_catalog() -> Error:
    return _send("v54_service_catalog", "/v54/contracts/catalog", HTTPClient.METHOD_GET, {}, false)


func v54_my_contracts() -> Error:
    return _send("v54_my_contracts", "/v54/contracts/mine", HTTPClient.METHOD_GET, {}, true)


func v54_contract_detail(contract_id: int) -> Error:
    if contract_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v54_contract_detail", "/v54/contracts/" + str(contract_id), HTTPClient.METHOD_GET, {}, true)


func v54_create_contract(provider_account_id: int, service_key: String, description: String, amount: int) -> Error:
    if provider_account_id <= 0 or amount < 100 or amount > 250000 or description.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    if not ["mechanic", "transport", "security", "medical", "construction", "design"].has(service_key):
        return ERR_INVALID_PARAMETER
    return _send("v54_create_contract", "/v54/contracts", HTTPClient.METHOD_POST, {"provider_account_id":provider_account_id,"service_key":service_key,"description":description,"amount":amount}, true)


func v54_contract_action(contract_id: int, action: String) -> Error:
    if contract_id <= 0 or not ["accept", "decline", "cancel", "complete", "release"].has(action):
        return ERR_INVALID_PARAMETER
    return _send("v54_contract_" + action, "/v54/contracts/" + str(contract_id) + "/" + action, HTTPClient.METHOD_POST, {}, true)


func v54_dispute_contract(contract_id: int, reason: String) -> Error:
    if contract_id <= 0 or reason.strip_edges().length() < 8 or reason.length() > 300:
        return ERR_INVALID_PARAMETER
    return _send("v54_contract_dispute", "/v54/contracts/" + str(contract_id) + "/dispute", HTTPClient.METHOD_POST, {"reason":reason}, true)


# V56 faction facilities and professional training.


func v56_faction_facilities() -> Error:
    return _send("v56_faction_facilities", "/v56/facilities", HTTPClient.METHOD_GET, {}, true)


func v56_enter_facility_room(facility_key: String, room_key: String) -> Error:
    if facility_key.strip_edges().is_empty() or room_key.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    return _send("v56_enter_facility_room", "/v56/facilities/" + facility_key.uri_encode() + "/rooms/" + room_key.uri_encode() + "/enter", HTTPClient.METHOD_POST, {}, true)


func v56_training_catalog() -> Error:
    return _send("v56_training_catalog", "/v56/training/catalog", HTTPClient.METHOD_GET, {}, true)


func v56_my_training() -> Error:
    return _send("v56_my_training", "/v56/training/me", HTTPClient.METHOD_GET, {}, true)


func v56_enroll_training(course_key: String) -> Error:
    if course_key.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    return _send("v56_enroll_training", "/v56/training/enroll", HTTPClient.METHOD_POST, {"course_key":course_key}, true)


func v56_pending_training() -> Error:
    return _send("v56_pending_training", "/v56/training/pending", HTTPClient.METHOD_GET, {}, true)


func v56_review_training(enrollment_id: int, decision: String, note: String) -> Error:
    if enrollment_id <= 0 or not ["approve", "reject"].has(decision) or note.strip_edges().length() < 5:
        return ERR_INVALID_PARAMETER
    return _send("v56_review_training", "/v56/training/" + str(enrollment_id) + "/review", HTTPClient.METHOD_POST, {"decision":decision,"note":note}, true)


func v56_assess_training(enrollment_id: int, result: String, note: String) -> Error:
    if enrollment_id <= 0 or not ["passed", "failed"].has(result) or note.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v56_assess_training", "/v56/training/" + str(enrollment_id) + "/assess", HTTPClient.METHOD_POST, {"result":result,"note":note}, true)


# V57 faction fleet condition and fuel reporting.


func v57_active_faction_vehicle() -> Error:
    return _send("v57_fleet_active", "/v57/fleet/active", HTTPClient.METHOD_GET, {}, true)


func v57_inspect_faction_vehicle(lease_token: String, fuel_percent: int, condition: String, damage_note: String = "") -> Error:
    if lease_token.strip_edges().length() < 24 or fuel_percent < 0 or fuel_percent > 100:
        return ERR_INVALID_PARAMETER
    if not ["excellent", "good", "minor_damage", "major_damage", "out_of_service"].has(condition):
        return ERR_INVALID_PARAMETER
    if condition in ["minor_damage", "major_damage", "out_of_service"] and damage_note.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v57_fleet_inspection", "/v57/fleet/inspection", HTTPClient.METHOD_POST, {"lease_token":lease_token,"fuel_percent":fuel_percent,"condition":condition,"damage_note":damage_note}, true)


# V57 atomic faction vehicle return: inspection is recorded before the lease closes.


func v57_return_faction_vehicle(lease_token: String, fuel_percent: int, condition: String, damage_note: String = "") -> Error:
    if lease_token.strip_edges().length() < 24 or fuel_percent < 0 or fuel_percent > 100:
        return ERR_INVALID_PARAMETER
    if not ["excellent", "good", "minor_damage", "major_damage", "out_of_service"].has(condition):
        return ERR_INVALID_PARAMETER
    if condition in ["minor_damage", "major_damage", "out_of_service"] and damage_note.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v57_fleet_return", "/v57/fleet/return", HTTPClient.METHOD_POST, {"lease_token":lease_token,"fuel_percent":fuel_percent,"condition":condition,"damage_note":damage_note}, true)


func v57_inspect_faction_vehicle_live(lease_token: String) -> Error:
    if lease_token.strip_edges().length() < 24: return ERR_INVALID_PARAMETER
    return _send("v57_fleet_inspection_live", "/v57/fleet/inspection-live", HTTPClient.METHOD_POST, {"lease_token":lease_token}, true)


func v57_faction_fleet_history(limit: int = 50) -> Error:
    return _send("v57_fleet_history", "/v57/fleet/history?limit=" + str(clampi(limit, 1, 100)), HTTPClient.METHOD_GET, {}, true)


# V100 server-authoritative faction vehicle telemetry.
func v100_faction_fleet_state() -> Error:
    return _send("v100_fleet_state", "/v100/fleet/state", HTTPClient.METHOD_GET, {}, true)


func v100_faction_fleet_telemetry(lease_token: String, position: Vector3, heading: float, speed_mps: float) -> Error:
    if lease_token.strip_edges().length() < 24 or speed_mps < 0.0 or speed_mps > 100.0:
        return ERR_INVALID_PARAMETER
    return _send("v100_fleet_telemetry", "/v100/fleet/telemetry", HTTPClient.METHOD_POST, {
        "lease_token":lease_token, "x":position.x, "y":position.y, "z":position.z,
        "heading":heading, "speed":speed_mps
    }, true)


func v100_faction_fleet_collision(lease_token: String, damage: int, impact_speed: float) -> Error:
    if lease_token.strip_edges().length() < 24 or damage <= 0 or damage > 100 or impact_speed < 8.0 or impact_speed > 100.0:
        return ERR_INVALID_PARAMETER
    return _send("v100_fleet_collision", "/v100/fleet/collision", HTTPClient.METHOD_POST, {
        "lease_token":lease_token, "damage":damage, "impact_speed":impact_speed
    }, true)




# V53 business storefront: stock, customer purchases, and owner sales reports.


func v53_business_inventory(business_id: int) -> Error:
    if business_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v53_business_inventory", "/v53/businesses/" + str(business_id) + "/inventory", HTTPClient.METHOD_GET, {}, true)


func v53_business_restock(business_id: int, product_key: String, quantity: int) -> Error:
    if business_id <= 0 or quantity < 1 or quantity > 100:
        return ERR_INVALID_PARAMETER
    return _send("v53_business_restock", "/v53/businesses/" + str(business_id) + "/restock", HTTPClient.METHOD_POST, {"product_key":product_key,"quantity":quantity}, true)


func v53_business_purchase(business_id: int, product_key: String, quantity: int = 1) -> Error:
    if business_id <= 0 or quantity < 1 or quantity > 10:
        return ERR_INVALID_PARAMETER
    return _send("v53_business_purchase", "/v53/businesses/" + str(business_id) + "/purchase", HTTPClient.METHOD_POST, {"product_key":product_key,"quantity":quantity}, true)


func v53_business_sales(business_id: int, limit: int = 50) -> Error:
    if business_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("v53_business_sales", "/v53/businesses/" + str(business_id) + "/sales?limit=" + str(clampi(limit, 1, 100)), HTTPClient.METHOD_GET, {}, true)


func fetch_v53_public_businesses() -> Error:
    return _send("v53_public_businesses", "/v53/businesses/public", HTTPClient.METHOD_GET, {}, true)


func fetch_v53_business_locations() -> Error:
    return _send("v53_business_locations", "/v53/businesses/locations", HTTPClient.METHOD_GET, {}, true)


# V29 luxury identity, vehicle, faction career and property ownership documents.
func fetch_v29_document_wallet() -> Error:
    return _send("v29_document_wallet", "/v29/documents/me", HTTPClient.METHOD_GET, {}, true)

func present_v29_document(document_type: String, vehicle_id: int = 0) -> Error:
    if not ["identity", "driving_license", "vehicle_specs", "work_record", "property_ownership"].has(document_type):
        return ERR_INVALID_PARAMETER
    if document_type == "vehicle_specs" and vehicle_id <= 0:
        return ERR_INVALID_PARAMETER
    var body := {"document_type":document_type}
    if vehicle_id > 0:
        body["vehicle_id"] = vehicle_id
    return _send("v29_document_present", "/v29/documents/present", HTTPClient.METHOD_POST, body, true)

func request_v29_document(target_account_id: int, document_type: String, vehicle_id: int = 0) -> Error:
    if target_account_id <= 0 or not ["identity", "driving_license", "vehicle_specs", "work_record", "property_ownership"].has(document_type):
        return ERR_INVALID_PARAMETER
    if document_type == "vehicle_specs" and vehicle_id <= 0:
        return ERR_INVALID_PARAMETER
    var body := {"target_account_id":target_account_id,"document_type":document_type}
    if vehicle_id > 0:
        body["vehicle_id"] = vehicle_id
    return _send("v29_document_request", "/v29/documents/request", HTTPClient.METHOD_POST, body, true)

func fetch_v29_document_requests() -> Error:
    return _send("v29_document_requests", "/v29/documents/requests", HTTPClient.METHOD_GET, {}, true)

func fetch_v29_outgoing_document_requests() -> Error:
    return _send("v29_document_outgoing", "/v29/documents/outgoing", HTTPClient.METHOD_GET, {}, true)

func decide_v29_document_request(request_id: int, decision: String) -> Error:
    if request_id <= 0 or not ["approve", "reject"].has(decision):
        return ERR_INVALID_PARAMETER
    return _send("v29_document_decision", "/v29/documents/requests/%d/decision" % request_id, HTTPClient.METHOD_POST, {"decision":decision}, true)


func resign_from_faction(reason: String) -> Error:
    return _send("v29_faction_resign", "/v29/factions/resign", HTTPClient.METHOD_POST, {"reason": reason}, true)


func fetch_auction_list() -> Error:
    return _send("auction_list", "/auction/listings", HTTPClient.METHOD_GET, {}, true)

# V81 gang assets, location-aware storage custody and contributed fleet.
func fetch_v81_gang_assets() -> Error:
    return _send("v81_assets", "/v81/gangs/assets", HTTPClient.METHOD_GET, {}, true)

func fetch_v81_asset_movements(limit: int = 50) -> Error:
    return _send("v81_movements", "/v81/gangs/assets/movements?limit=" + str(clampi(limit, 1, 100)), HTTPClient.METHOD_GET, {}, true)

func transfer_v81_storage(item_key: String, quantity: int, source: String, destination: String, reason: String) -> Error:
    var clean_item := item_key.strip_edges()
    var clean_reason := reason.strip_edges()
    if clean_item.is_empty() or quantity < 1 or quantity > 500 or source == destination or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    if not ["vault","armory","garage","field_depot"].has(source) or not ["vault","armory","garage","field_depot"].has(destination):
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_storage_transfer",
        {"item_key":clean_item,"quantity":quantity,"source":source,"destination":destination,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_storage_transfer", "/v81/gangs/storage/transfer", HTTPClient.METHOD_POST, body, true)

func issue_v81_storage(item_key: String, quantity: int, account_id: int, location: String, reason: String) -> Error:
    var clean_item := item_key.strip_edges()
    var clean_reason := reason.strip_edges()
    if clean_item.is_empty() or quantity < 1 or quantity > 100 or account_id <= 0 or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    if not ["vault","armory","garage","field_depot"].has(location):
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_storage_issue",
        {"item_key":clean_item,"quantity":quantity,"account_id":account_id,"location":location,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_storage_issue", "/v81/gangs/storage/issue", HTTPClient.METHOD_POST, body, true)

func return_v81_storage(item_key: String, quantity: int, reason: String) -> Error:
    var clean_item := item_key.strip_edges()
    var clean_reason := reason.strip_edges()
    if clean_item.is_empty() or quantity < 1 or quantity > 100 or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_storage_return",
        {"item_key":clean_item,"quantity":quantity,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_storage_return", "/v81/gangs/storage/return", HTTPClient.METHOD_POST, body, true)

func register_v81_fleet_vehicle(vehicle_id: int, note: String = "") -> Error:
    var clean_note := note.strip_edges()
    if vehicle_id <= 0 or clean_note.length() > 180: return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_fleet_register", {"vehicle_id":vehicle_id,"note":clean_note})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_fleet_register", "/v81/gangs/fleet/register", HTTPClient.METHOD_POST, body, true)

func set_v81_fleet_status(vehicle_id: int, status: String, reason: String) -> Error:
    var clean_reason := reason.strip_edges()
    if vehicle_id <= 0 or not ["available","maintenance"].has(status) or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_fleet_status",
        {"vehicle_id":vehicle_id,"status":status,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_fleet_status", "/v81/gangs/fleet/status", HTTPClient.METHOD_POST, body, true)

func withdraw_v81_fleet_vehicle(vehicle_id: int, reason: String) -> Error:
    var clean_reason := reason.strip_edges()
    if vehicle_id <= 0 or clean_reason.length() < 8 or clean_reason.length() > 180: return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_fleet_withdraw", {"vehicle_id":vehicle_id,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_fleet_withdraw", "/v81/gangs/fleet/withdraw", HTTPClient.METHOD_POST, body, true)

func reclaim_v81_storage(item_key: String, quantity: int, account_id: int, reason: String) -> Error:
    var clean_item := item_key.strip_edges()
    var clean_reason := reason.strip_edges()
    if clean_item.is_empty() or quantity < 1 or quantity > 100 or account_id <= 0 or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v81_storage_reclaim",
        {"item_key":clean_item,"quantity":quantity,"account_id":account_id,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v81_storage_reclaim", "/v81/gangs/storage/reclaim", HTTPClient.METHOD_POST, body, true)


func _gang_fleet_request_body(operation: String, payload: Dictionary) -> Dictionary:
    var pending_value: Variant = _pending_gang_fleet_requests.get(operation, {})
    if pending_value is Dictionary and not pending_value.is_empty():
        var pending: Dictionary = pending_value
        var saved_payload: Dictionary = pending.get("payload", {})
        if saved_payload != payload:
            return {}
        var retry_body := payload.duplicate(true)
        retry_body["request_id"] = str(pending.get("request_id", ""))
        return retry_body
    var request_id := Crypto.new().generate_random_bytes(16).hex_encode()
    _pending_gang_fleet_requests[operation] = {
        "request_id": request_id,
        "payload": payload.duplicate(true)
    }
    var request_body := payload.duplicate(true)
    request_body["request_id"] = request_id
    return request_body


# V82 gang fleet access grants and dispatch reservations.
func fetch_v82_fleet_access() -> Error:
    return _send("v82_fleet_access", "/v82/gangs/fleet/access", HTTPClient.METHOD_GET, {}, true)

func grant_v82_fleet_access(vehicle_id: int, account_id: int, note: String = "") -> Error:
    if vehicle_id <= 0 or account_id <= 0:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v82_fleet_access_grant",
        {"vehicle_id":vehicle_id,"account_id":account_id,"note":note.strip_edges()})
    if body.is_empty(): return ERR_BUSY
    return _send("v82_fleet_access_grant", "/v82/gangs/fleet/access/grant", HTTPClient.METHOD_POST, body, true)

func revoke_v82_fleet_access(key_id: int, reason: String) -> Error:
    var clean_reason := reason.strip_edges()
    if key_id <= 0 or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v82_fleet_access_revoke",
        {"key_id":key_id,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v82_fleet_access_revoke", "/v82/gangs/fleet/access/revoke", HTTPClient.METHOD_POST, body, true)

func book_v82_fleet_vehicle(vehicle_id: int) -> Error:
    if vehicle_id <= 0:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v82_fleet_book", {"vehicle_id":vehicle_id})
    if body.is_empty(): return ERR_BUSY
    return _send("v82_fleet_book", "/v82/gangs/fleet/book", HTTPClient.METHOD_POST, body, true)

func confirm_v82_fleet_handover(booking_id: int, reason: String = "") -> Error:
    var clean_reason := reason.strip_edges()
    if booking_id <= 0 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v82_fleet_handover",
        {"booking_id":booking_id,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v82_fleet_handover", "/v82/gangs/fleet/handover-confirm", HTTPClient.METHOD_POST, body, true)

func release_v82_fleet_booking(booking_id: int, reason: String = "") -> Error:
    var clean_reason := reason.strip_edges()
    if booking_id <= 0 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v82_fleet_release",
        {"booking_id":booking_id,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v82_fleet_release", "/v82/gangs/fleet/release", HTTPClient.METHOD_POST, body, true)


# V83 shared gang vehicle driving lease; owner-only financial/title routes remain unchanged.
func revoke_v83_shared_driver(vehicle_id: int, reason: String) -> Error:
    var clean_reason := reason.strip_edges()
    if vehicle_id <= 0 or clean_reason.length() < 8 or clean_reason.length() > 180:
        return ERR_INVALID_PARAMETER
    var body := _gang_fleet_request_body("v83_driver_revoke",
        {"vehicle_id":vehicle_id,"reason":clean_reason})
    if body.is_empty(): return ERR_BUSY
    return _send("v83_driver_revoke", "/v83/gangs/fleet/driver/revoke", HTTPClient.METHOD_POST, body, true)

func fetch_v83_active_driver(vehicle_id: int) -> Error:
    if vehicle_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v83_driver_active", "/v83/gangs/fleet/driver/active?vehicle_id=%d" % vehicle_id,
        HTTPClient.METHOD_GET, {}, true)


# V84 gang facilities: owner consent, leadership approval, door permissions and access audit.
func fetch_v84_gang_facilities() -> Error:
    return _send("v84_facilities", "/v84/gangs/property-facilities", HTTPClient.METHOD_GET, {}, true)

# V85: short-lived server-issued gang HQ session lifecycle.
func heartbeat_v85_gang_hq() -> Error:
    if active_gang_hq_session_token.length() < 32: return ERR_UNAUTHORIZED
    return _send("v85_gang_hq_heartbeat", "/v85/gangs/hq/heartbeat", HTTPClient.METHOD_POST,
        {"session_token":active_gang_hq_session_token}, true)

func exit_v85_gang_hq() -> Error:
    if active_gang_hq_session_token.length() < 32: return ERR_UNAUTHORIZED
    # Snapshot the lease for the request, then clear the local credential as
    # soon as the exit request is queued so no heartbeat/retry reuses it.
    var session_token := active_gang_hq_session_token
    var request_error: Error = _send("v85_gang_hq_exit", "/v85/gangs/hq/exit", HTTPClient.METHOD_POST,
        {"session_token":session_token}, true)
    if request_error == OK:
        active_gang_hq_session_token = ""
    return request_error

func fetch_v85_gang_hq_audit() -> Error:
    return _send("v85_gang_hq_audit", "/v85/gangs/hq/audit", HTTPClient.METHOD_GET, {}, true)


func fetch_inventory() -> Error:
    return _send("inventory_list", "/inventory", HTTPClient.METHOD_GET, {}, true)

func fetch_shop_catalog() -> Error:
    return _send("shop_catalog", "/shop/catalog", HTTPClient.METHOD_GET, {}, false)

func register_v84_gang_facility(property_id: int) -> Error:
    if property_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v84_facility_register", "/v84/gangs/property-facilities/register", HTTPClient.METHOD_POST,
        {"property_id":property_id}, true)

func approve_v84_gang_facility(property_id: int, reason: String) -> Error:
    if property_id <= 0 or reason.strip_edges().length() < 8: return ERR_INVALID_PARAMETER
    return _send("v84_facility_approve", "/v84/gangs/property-facilities/approve", HTTPClient.METHOD_POST,
        {"property_id":property_id,"reason":reason.strip_edges()}, true)

func retire_v84_gang_facility(property_id: int, reason: String) -> Error:
    if property_id <= 0 or reason.strip_edges().length() < 8: return ERR_INVALID_PARAMETER
    return _send("v84_facility_retire", "/v84/gangs/property-facilities/retire", HTTPClient.METHOD_POST,
        {"property_id":property_id,"reason":reason.strip_edges()}, true)

func check_v84_facility_access(property_id: int, door_key: String, action: String = "enter") -> Error:
    if property_id <= 0 or door_key.strip_edges().length() < 2 or not ["enter","exit","interact"].has(action):
        return ERR_INVALID_PARAMETER
    return _send("v84_facility_access", "/v84/gangs/property-facilities/access", HTTPClient.METHOD_POST,
        {"property_id":property_id,"door_key":door_key.strip_edges(),"action":action}, true)

func set_v84_facility_door(property_id: int, door_key: String, locked: bool, reason: String) -> Error:
    if property_id <= 0 or door_key.strip_edges().length() < 2 or reason.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v84_facility_door", "/v84/gangs/property-facilities/door", HTTPClient.METHOD_POST,
        {"property_id":property_id,"door_key":door_key.strip_edges(),"locked":locked,"reason":reason.strip_edges()}, true)

func fetch_v84_facility_logs(property_id: int) -> Error:
    if property_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v84_facility_logs", "/v84/gangs/property-facilities/logs?property_id=%d" % property_id,
        HTTPClient.METHOD_GET, {}, true)


# V71 mobile RP quick actions: server-authoritative gang, document and EMS requests.
func invite_rp_gang(target_account_id: int) -> Error:
    if target_account_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("rp_gang_invite", "/rp/gang-invites", HTTPClient.METHOD_POST,
        {"target_account_id":target_account_id}, true)

func respond_rp_gang_invite(invite_id: int, accepted: bool) -> Error:
    if invite_id <= 0:
        return ERR_INVALID_PARAMETER
    return _send("rp_gang_invite_respond", "/rp/gang-invites/%d/respond" % invite_id,
        HTTPClient.METHOD_POST, {"accepted":accepted}, true)

func threaten_rp_player(target_account_id: int, reason: String = "تهديد عصابة") -> Error:
    if target_account_id <= 0 or reason.strip_edges().length() < 3:
        return ERR_INVALID_PARAMETER
    return _send("rp_gang_threat", "/rp/gang-threat", HTTPClient.METHOD_POST,
        {"target_account_id":target_account_id,"reason":reason.strip_edges()}, true)

func request_rp_documents(target_account_id: int, document_type: String) -> Error:
    if target_account_id <= 0 or not ["identity","driving_license","weapon_permit"].has(document_type):
        return ERR_INVALID_PARAMETER
    return _send("rp_documents_request", "/rp/documents/request", HTTPClient.METHOD_POST,
        {"target_account_id":target_account_id,"document_type":document_type}, true)

func create_rp_medical_sale(target_account_id: int, item_id: String, quantity: int = 1) -> Error:
    if target_account_id <= 0 or not ["blood_bag","bandage","medical_kit","painkiller","medicine","pills","treatment_bag"].has(item_id) or quantity < 1 or quantity > 5:
        return ERR_INVALID_PARAMETER
    return _send("rp_medical_sale_create", "/rp/medical-sales", HTTPClient.METHOD_POST,
        {"target_account_id":target_account_id,"item_id":item_id,"quantity":quantity}, true)


# V99 faction finance: treasury, auditable procurement and rank-gated stock custody.
func fetch_v99_faction_finance() -> Error:
    return _send("v99_finance_overview", "/v99/factions/finance/overview", HTTPClient.METHOD_GET, {}, true)

func charge_v99_faction_fleet_expense(action: String, lease_id: int, reason: String, idempotency_key: String = "") -> Error:
    var clean_reason := reason.strip_edges()
    if not ["refuel", "repair"].has(action) or lease_id <= 0 or clean_reason.length() < 8 or clean_reason.length() > 200:
        return ERR_INVALID_PARAMETER
    var key := idempotency_key.strip_edges()
    if key.is_empty():
        key = Crypto.new().generate_random_bytes(24).hex_encode()
    if key.length() < 16 or key.length() > 96:
        return ERR_INVALID_PARAMETER
    return _send("v99_fleet_expense", "/v99/factions/fleet/expense", HTTPClient.METHOD_POST, {
        "action":action,
        "lease_id":lease_id,
        "reason":clean_reason,
        "idempotency_key":key
    }, true)


func fetch_v99_faction_fleet_history(limit: int = 50) -> Error:
    if limit < 1 or limit > 100: return ERR_INVALID_PARAMETER
    return _send("v99_fleet_history", "/v99/factions/fleet/history?limit=%d" % limit, HTTPClient.METHOD_GET, {}, true)


func fetch_v99_faction_finance_summary(days: int = 30) -> Error:
    if days < 7 or days > 90:
        return ERR_INVALID_PARAMETER
    return _send("v99_finance_summary", "/v99/factions/finance/summary?days=%d" % days, HTTPClient.METHOD_GET, {}, true)

func fetch_v99_faction_finance_ledger(limit: int = 30, before_id: int = 0) -> Error:
    if limit < 1 or limit > 100 or before_id < 0: return ERR_INVALID_PARAMETER
    return _send("v99_finance_ledger", "/v99/factions/finance/ledger?limit=%d&before_id=%d" % [limit, before_id], HTTPClient.METHOD_GET, {}, true)

func fetch_v99_procurement_requests() -> Error:
    return _send("v99_procurement_list", "/v99/factions/procurement", HTTPClient.METHOD_GET, {}, true)

func create_v99_procurement(item_key: String, quantity: int, unit_price: int, reason: String, idempotency_key: String = "") -> Error:
    var clean_reason := reason.strip_edges()
    if item_key.strip_edges().length() < 3 or quantity < 1 or quantity > 100 or unit_price < 1 or unit_price > 5000000 or clean_reason.length() < 8:
        return ERR_INVALID_PARAMETER
    var request_key := idempotency_key.strip_edges()
    if request_key.is_empty():
        var crypto := Crypto.new()
        request_key = crypto.generate_random_bytes(24).hex_encode()
    if request_key.length() < 16 or request_key.length() > 96:
        return ERR_INVALID_PARAMETER
    return _send("v99_procurement_create", "/v99/factions/procurement", HTTPClient.METHOD_POST,
        {"item_key":item_key.strip_edges(),"quantity":quantity,"unit_price":unit_price,"reason":clean_reason,"idempotency_key":request_key}, true)

func decide_v99_procurement(request_id: int, decision: String, reason: String) -> Error:
    if request_id <= 0 or not ["approve","reject"].has(decision) or reason.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v99_procurement_decide", "/v99/factions/procurement/%d/decision" % request_id, HTTPClient.METHOD_POST,
        {"decision":decision,"reason":reason.strip_edges()}, true)

func issue_v99_faction_stock(item_key: String, quantity: int, reason: String, idempotency_key: String = "") -> Error:
    if item_key.strip_edges().length() < 3 or quantity < 1 or quantity > 10 or reason.strip_edges().length() < 5:
        return ERR_INVALID_PARAMETER
    var request_key := idempotency_key.strip_edges()
    if request_key.is_empty():
        var crypto := Crypto.new()
        request_key = crypto.generate_random_bytes(24).hex_encode()
    if request_key.length() < 16 or request_key.length() > 96:
        return ERR_INVALID_PARAMETER
    return _send("v99_stock_issue", "/v99/factions/stock/issue", HTTPClient.METHOD_POST,
        {"item_key":item_key.strip_edges(),"quantity":quantity,"reason":reason.strip_edges(),"idempotency_key":request_key}, true)


# V99 business-to-faction contracts: escrow, delivery and independent receipt confirmation.
func fetch_v99_business_contracts() -> Error:
    return _send("v99_business_contract_list", "/v99/factions/business-contracts", HTTPClient.METHOD_GET, {}, true)

func fetch_v99_my_business_contracts() -> Error:
    return _send("v99_business_contract_mine", "/v99/business-contracts/mine", HTTPClient.METHOD_GET, {}, true)

func offer_v99_business_contract(business_id: int, faction_id: String, amount: int,
        title: String, details: String, idempotency_key: String = "") -> Error:
    var clean_title := title.strip_edges()
    var clean_details := details.strip_edges()
    if business_id <= 0 or not ["police","army","republican_guard","ems"].has(faction_id):
        return ERR_INVALID_PARAMETER
    if amount <= 0 or amount > 20000000 or clean_title.length() < 5 or clean_details.length() < 12:
        return ERR_INVALID_PARAMETER
    var request_key := idempotency_key.strip_edges()
    if request_key.is_empty():
        var crypto := Crypto.new()
        request_key = crypto.generate_random_bytes(24).hex_encode()
    if request_key.length() < 16 or request_key.length() > 96:
        return ERR_INVALID_PARAMETER
    return _send("v99_business_contract_offer", "/v99/business-contracts", HTTPClient.METHOD_POST,
        {"business_id":business_id,"faction_id":faction_id,"amount":amount,
         "title":clean_title,"details":clean_details,"idempotency_key":request_key}, true)

func decide_v99_business_contract(contract_id: int, decision: String, reason: String) -> Error:
    if contract_id <= 0 or not ["approve","reject"].has(decision) or reason.strip_edges().length() < 8:
        return ERR_INVALID_PARAMETER
    return _send("v99_business_contract_decide", "/v99/factions/business-contracts/%d/decide" % contract_id,
        HTTPClient.METHOD_POST, {"decision":decision,"reason":reason.strip_edges()}, true)

func mark_v99_business_contract_delivered(contract_id: int) -> Error:
    if contract_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v99_business_contract_deliver", "/v99/business-contracts/%d/deliver" % contract_id,
        HTTPClient.METHOD_POST, {}, true)

func confirm_v99_business_contract_delivery(contract_id: int) -> Error:
    if contract_id <= 0: return ERR_INVALID_PARAMETER
    return _send("v99_business_contract_confirm", "/v99/factions/business-contracts/%d/confirm" % contract_id,
        HTTPClient.METHOD_POST, {}, true)

func fetch_faction_armory() -> Error:
    return _send("faction_armory", "/factions/armory", HTTPClient.METHOD_GET, {}, true)

func collect_all_faction_armory() -> Error:
    return _send("faction_armory_collect_all", "/factions/armory/collect-all", HTTPClient.METHOD_POST, {}, true)

func fetch_medical_stockroom() -> Error:
    return _send("medical_stockroom", "/medical/stockroom", HTTPClient.METHOD_GET, {}, true)

func collect_medical_stockroom_item(item_id: String) -> Error:
    if item_id.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    return _send("medical_stockroom_collect", "/medical/stockroom/collect/" + item_id.strip_edges().uri_encode(), HTTPClient.METHOD_POST, {}, true)

func sell_ems_medical_item(target_account_id: int, item_id: String, quantity: int = 1) -> Error:
    if target_account_id <= 0 or item_id.strip_edges().is_empty() or quantity < 1 or quantity > 5:
        return ERR_INVALID_PARAMETER
    return _send("ems_medical_sale", "/rp/medical-sales", HTTPClient.METHOD_POST,
        {"target_account_id": target_account_id, "item_id": item_id.strip_edges(), "quantity": quantity}, true)

func fetch_nearby_ems_medical_buyers() -> Error:
    return _send("ems_medical_sales_nearby", "/rp/medical-sales/nearby", HTTPClient.METHOD_GET, {}, true)
