extends Node
## Local prototype account/profile service. Production authentication must run on a trusted server.
signal profile_changed(profile: Dictionary)
signal authentication_changed(authenticated: bool)
signal authentication_error(message: String)
const SAVE_PATH := "user://wise_city_account.json"
var profile: Dictionary = {
    "character_id": "", "display_name": "Citizen", "created_at": "",
    "level": 1, "xp": 0, "cash": 2500, "bank": 10000,
    "job": "Unemployed", "faction": "Civilian", "rank": 0,
    "wanted_level": 0, "jail_until": 0, "last_position": [0.0, 0.15, 8.0]
}
func _ready() -> void:
    load_profile()
    if not ApiClient.request_finished.is_connected(_on_api_request_finished):
        ApiClient.request_finished.connect(_on_api_request_finished)

func is_server_authenticated() -> bool:
    return not ApiClient.access_token.strip_edges().is_empty()

func register_remote(email: String, password: String, display_name: String) -> Error:
    var clean_email := email.strip_edges()
    var clean_name := display_name.strip_edges()
    if clean_email.length() < 6 or clean_email.length() > 254 or not clean_email.contains("@"):
        return ERR_INVALID_PARAMETER
    if password.length() < 10 or password.length() > 128 or clean_name.length() < 3 or clean_name.length() > 24:
        return ERR_INVALID_PARAMETER
    return ApiClient.register_account(clean_email, password, clean_name)

func login_remote(email: String, password: String) -> Error:
    var clean_email := email.strip_edges()
    if clean_email.length() < 6 or clean_email.length() > 254 or password.is_empty():
        return ERR_INVALID_PARAMETER
    return ApiClient.login(clean_email, password)

func refresh_remote_profile() -> Error:
    if not is_server_authenticated():
        return ERR_UNAUTHORIZED
    return ApiClient.fetch_profile()

func logout_remote() -> void:
    ApiClient.logout()
    authentication_changed.emit(false)

func _on_api_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation in ["register", "login"]:
        if not success:
            authentication_error.emit(str(payload.get("detail", "تعذر تسجيل الدخول إلى الخادم.")))
            return
        authentication_changed.emit(true)
        return
    if operation == "profile":
        if not success:
            authentication_error.emit(str(payload.get("detail", "تعذر تحميل ملف اللاعب من الخادم.")))
            return
        var server_profile: Variant = payload.get("profile", {})
        if not server_profile is Dictionary:
            authentication_error.emit("استجابة ملف اللاعب غير صالحة.")
            return
        _apply_server_profile(server_profile)

func _apply_server_profile(server_profile: Dictionary) -> void:
    var fields := ["display_name", "level", "xp", "cash", "bank", "faction", "job", "wanted", "jail_until", "last_position"]
    for field in fields:
        if server_profile.has(field):
            var target_key: String = "wanted_level" if field == "wanted" else str(field)
            profile[target_key] = server_profile[field]
    profile_changed.emit(profile.duplicate(true))
    save_profile()
func create_character(display_name: String) -> bool:
    var clean := display_name.strip_edges()
    if clean.length() < 3 or clean.length() > 24:
        return false
    profile.display_name = clean
    profile.character_id = str(Time.get_unix_time_from_system()) + "-" + str(randi())
    profile.created_at = Time.get_datetime_string_from_system()
    profile.level = 1
    profile.xp = 0
    profile.cash = 2500
    profile.bank = 10000
    profile_changed.emit(profile.duplicate(true))
    return save_profile()
func set_last_position(position: Vector3) -> void:
    profile.last_position = [position.x, position.y, position.z]
func save_profile() -> bool:
    var f := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
    if f == null: return false
    f.store_string(JSON.stringify(profile, "\t"))
    return true
func load_profile() -> bool:
    if not FileAccess.file_exists(SAVE_PATH): return false
    var f := FileAccess.open(SAVE_PATH, FileAccess.READ)
    if f == null: return false
    var parsed: Variant = JSON.parse_string(f.get_as_text())
    if not parsed is Dictionary: return false
    for key in profile:
        if parsed.has(key): profile[key] = parsed[key]
    profile_changed.emit(profile.duplicate(true))
    return true
