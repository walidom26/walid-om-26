extends Node
## Wanted/reputation UI state. Arrests, fines and custody timers are server-authoritative.
signal wanted_changed(level: int, reason: String)
signal reputation_changed(score: int, reason: String)
signal offence_recorded(record: Dictionary)
signal custody_requested(minutes: int, reason: String, target_account_id: int, prison_type: String)
signal custody_state_changed(until_unix: int, remaining_seconds: int)
signal jurisdiction_denied(message: String)
signal server_sync_required(operation: String, payload: Dictionary)

const POLICE_CUSTODY_MINUTES := [5, 10, 20]
const GUARD_CUSTODY_MINUTES := [10, 20, 40]
var wanted_level := 0
var reputation := 0
var offence_history: Array[Dictionary] = []
var custody_until_unix := 0
var _custody_tick := 0.0

func record_offence(code: String, description: String, severity: int = 1) -> void:
    if code.strip_edges().is_empty() or description.strip_edges().is_empty():
        return
    var record := {
        "code":code.strip_edges(),
        "description":description.strip_edges(),
        "severity":clampi(severity, 1, 5),
        "timestamp":int(Time.get_unix_time_from_system())
    }
    # This is an observation signal only. The server creates the durable offence
    # record when an authorized law-enforcement action changes wanted status.
    offence_recorded.emit(record.duplicate(true))
    server_sync_required.emit("offence_observation", record.duplicate(true))

func add_reputation(amount: int, reason: String) -> void:
    if amount == 0 or reason.strip_edges().is_empty():
        return
    # Reputation is never granted or changed by a client-side button/script.
    server_sync_required.emit("reputation_observation", {"amount":amount,"reason":reason})

func apply_server_status(snapshot: Dictionary) -> void:
    wanted_level = clampi(int(snapshot.get("wanted", wanted_level)), 0, 5)
    reputation = clampi(int(snapshot.get("reputation", reputation)), -1000, 1000)
    custody_until_unix = maxi(0, int(snapshot.get("custody_until", custody_until_unix)))
    var server_offences: Variant = snapshot.get("offences", offence_history)
    if server_offences is Array:
        offence_history.clear()
        for row in server_offences:
            if row is Dictionary:
                offence_history.append(row.duplicate(true))
    wanted_changed.emit(wanted_level, "تحديث الخادم")
    reputation_changed.emit(reputation, "تحديث الخادم")
    _emit_custody_remaining()

func request_custody(minutes: int, reason: String, target_account_id: int, prison_type: String = "civilian") -> Error:
    if reason.strip_edges().length() < 5 or target_account_id <= 0 or not ["civilian","government"].has(prison_type):
        return ERR_INVALID_PARAMETER
    var faction := str(PermissionManager.profile.get("faction_id")) if PermissionManager.profile != null else "civilian"
    if not ["police","republican_guard"].has(faction):
        jurisdiction_denied.emit("لا تملك صلاحية تنفيذ الاحتجاز.")
        return ERR_UNAUTHORIZED
    if faction == "police":
        if not POLICE_CUSTODY_MINUTES.has(minutes) or prison_type != "civilian":
            jurisdiction_denied.emit("الشرطة تستخدم مركز الاحتجاز المدني ومدد 5 أو 10 أو 20 دقيقة.")
            return ERR_INVALID_PARAMETER
    elif faction == "republican_guard":
        if not GUARD_CUSTODY_MINUTES.has(minutes):
            jurisdiction_denied.emit("مدد الحرس الجمهوري تساوي ضعف مدد الشرطة: 10 أو 20 أو 40 دقيقة.")
            return ERR_INVALID_PARAMETER
    var err: Error = ApiClient.police_transfer_to_custody(target_account_id, prison_type, reason.strip_edges(), minutes)
    if err != OK:
        return err
    custody_requested.emit(minutes, reason.strip_edges(), target_account_id, prison_type)
    server_sync_required.emit("custody", {"minutes":minutes,"reason":reason.strip_edges(),"target_account_id":target_account_id,"actor_faction":faction,"prison_type":prison_type})
    return OK

func request_wanted_update(target_account_id: int, level: int, reason: String) -> Error:
    if target_account_id <= 0 or level < 0 or level > 5 or reason.strip_edges().length() < 5:
        return ERR_INVALID_PARAMETER
    var err: Error = ApiClient.police_update_wanted(target_account_id, level, reason.strip_edges())
    if err == OK:
        server_sync_required.emit("wanted_update", {"target_account_id":target_account_id,"level":level,"reason":reason.strip_edges()})
    return err

func _process(delta: float) -> void:
    if custody_until_unix <= 0:
        return
    _custody_tick += delta
    if _custody_tick >= 1.0:
        _custody_tick = 0.0
        _emit_custody_remaining()

func _emit_custody_remaining() -> void:
    var remaining := maxi(0, custody_until_unix - int(Time.get_unix_time_from_system()))
    custody_state_changed.emit(custody_until_unix, remaining)
