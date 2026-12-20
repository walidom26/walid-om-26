extends Node
## UI-side permission hints only. Every gameplay action must still be validated by the API.

signal permission_denied(message: String)
signal profile_changed(profile: Resource)

const PLAYER_DATA_SCRIPT = preload("res://scripts/factions/player_data.gd")
const FACTION_DATA_SCRIPT = preload("res://scripts/factions/faction_data.gd")
var profile: Resource
var debug_override_active := false

func _ready() -> void:
    profile = PLAYER_DATA_SCRIPT.new()

func apply_server_profile(snapshot: Dictionary) -> void:
    if debug_override_active:
        return
    if profile == null:
        profile = PLAYER_DATA_SCRIPT.new()
    profile.call("apply_server_snapshot", snapshot)
    profile_changed.emit(profile)

func can_access_zone(required_faction: String, minimum_rank: int = 0, permission_key: String = "") -> bool:
    if required_faction.is_empty():
        return true
    if profile == null or str(profile.get("faction_id")) != required_faction:
        return false
    var required := maxi(minimum_rank, FACTION_DATA_SCRIPT.minimum_rank(permission_key))
    return int(profile.get("rank")) >= clampi(required, 0, FACTION_DATA_SCRIPT.MAX_RANK)

func explain_denial(required_faction: String, minimum_rank: int, permission_key: String = "") -> String:
    var faction_label := FACTION_DATA_SCRIPT.faction_name(required_faction)
    var needed := maxi(minimum_rank, FACTION_DATA_SCRIPT.minimum_rank(permission_key))
    var current: int = int(profile.get("rank")) if profile != null else 0
    if profile == null or str(profile.get("faction_id")) != required_faction:
        return "هذه المنطقة مخصصة لفصيل %s فقط." % faction_label
    return "رتبتك الحالية %d؛ يلزمك رتبة %d على الأقل في %s." % [current, needed, faction_label]

func notify_denied(required_faction: String, minimum_rank: int, permission_key: String = "") -> void:
    permission_denied.emit(explain_denial(required_faction, minimum_rank, permission_key))

func apply_debug_profile(test_profile: Resource) -> bool:
    if test_profile == null or not bool(test_profile.get("debug_profile_enabled")):
        return false
    if not OS.is_debug_build():
        return false
    profile = test_profile.duplicate(true) as Resource
    debug_override_active = true
    profile_changed.emit(profile)
    return true

func set_debug_faction_rank(faction_id: String, rank: int) -> bool:
    if profile == null or not bool(profile.get("debug_profile_enabled")):
        return false
    profile.call("set_faction_rank", faction_id, rank)
    profile_changed.emit(profile)
    return true
