extends Node
## Client presentation cache only. Health, inventory, fuel and ownership require server validation.
signal vitals_changed(snapshot: Dictionary)
signal vitals_warning(kind: String, value: float)
signal vehicle_state_changed(vehicle_id: String, snapshot: Dictionary)
signal vehicle_action_requested(vehicle_id: String, action: String, value: Variant)
signal vehicle_action_rejected(vehicle_id: String, reason: String)
signal server_sync_required(domain: String, payload: Dictionary)

const VITAL_LIMIT := 100.0
const SAVE_PATH := "user://wise_city_vitals_vehicle.json"
var vitals := {"hunger":100.0,"thirst":100.0,"health":100.0,"condition":"healthy"}
var vehicle_states: Dictionary = {}
var _elapsed := 0.0
var _pending_vehicle_id := ""
var _pending_vehicle_action := ""

func _ready() -> void:
    _load_local()
    if not ApiClient.request_finished.is_connected(_on_api_request_finished):
        ApiClient.request_finished.connect(_on_api_request_finished)
    if not ApiClient.access_token.is_empty():
        ApiClient.fetch_needs()

func _process(delta: float) -> void:
    _elapsed += delta
    if _elapsed < 60.0:
        return
    _elapsed = fmod(_elapsed, 60.0)
    # Needs belong to a selected character, not the global account session.
    if not ApiClient.access_token.is_empty():
        # The backend owns needs decay; fetch its computed state instead of trusting client time.
        ApiClient.fetch_needs()

func apply_server_vitals(snapshot: Dictionary) -> void:
    for key in ["hunger","thirst","health"]:
        if not snapshot.has(key) or snapshot[key] == null:
            continue
        var raw_value: Variant = snapshot[key]
        if typeof(raw_value) not in [TYPE_INT, TYPE_FLOAT]:
            continue
        vitals[key] = clampf(float(raw_value), 0.0, VITAL_LIMIT)
    _refresh_condition()
    vitals_changed.emit(vitals.duplicate(true))
    _save_local()

func use_consumable(item_id: String, hunger_gain: float, thirst_gain: float) -> void:
    if item_id.strip_edges().is_empty():
        return
    var payload := {"item_id":item_id,"hunger_gain":clampf(hunger_gain,0,100),"thirst_gain":clampf(thirst_gain,0,100)}
    # Inventory is consumed and needs restored atomically by the backend.
    var err: Error = ApiClient.use_inventory_item(item_id)
    if err != OK:
        vehicle_action_rejected.emit("", "تعذر إرسال طلب استخدام العنصر.")
    else:
        vehicle_action_requested.emit("", "consume_item", payload)

func set_vehicle_snapshot(vehicle_id: String, snapshot: Dictionary) -> void:
    if vehicle_id.is_empty():
        return
    var clean := {"fuel":clampf(float(snapshot.get("fuel",100)),0,100),"health":clampf(float(snapshot.get("health",100)),0,100),"locked":bool(snapshot.get("locked",true)),"engine_on":bool(snapshot.get("engine_on",false)),"damaged":bool(snapshot.get("damaged",false))}
    vehicle_states[vehicle_id] = clean
    vehicle_state_changed.emit(vehicle_id, clean.duplicate(true))

func request_vehicle_action(vehicle_id: String, action: String, value: Variant = null) -> Error:
    if vehicle_id.is_empty() or not vehicle_states.has(vehicle_id):
        return ERR_DOES_NOT_EXIST
    if not ["lock","unlock","engine_start","engine_stop","refuel","repair"].has(action):
        return ERR_INVALID_PARAMETER
    var current: Dictionary = vehicle_states[vehicle_id]
    # The API client serializes HTTP requests, but this service keeps only one
    # pending vehicle correlation. Reject a second mutation instead of applying
    # the first response to the wrong vehicle.
    if not _pending_vehicle_id.is_empty() and action in ["lock","unlock","refuel","repair"]:
        return ERR_BUSY
    if action == "engine_start" and float(current.fuel) <= 0.0:
        vehicle_action_rejected.emit(vehicle_id, "نفد الوقود.")
        return ERR_UNAVAILABLE
    if action == "engine_start" and bool(current.damaged):
        vehicle_action_rejected.emit(vehicle_id, "المركبة متضررة وتحتاج إلى إصلاح.")
        return ERR_UNAVAILABLE
    if action == "refuel" and (float(value) <= 0.0 or float(value) > 100.0):
        return ERR_INVALID_PARAMETER
    var numeric_id := vehicle_id.to_int()
    var request_error: Error = OK
    match action:
        "lock":
            request_error = ApiClient.set_owned_vehicle_lock(numeric_id, true)
        "unlock":
            request_error = ApiClient.set_owned_vehicle_lock(numeric_id, false)
        "repair", "refuel":
            # The main world controller resolves the physical station and active
            # vehicle lease before it sends this action to the server.
            _pending_vehicle_id = vehicle_id
            _pending_vehicle_action = action
            vehicle_action_requested.emit(vehicle_id, action, value)
            return OK
        _:
            # Engine start/stop is emitted for the driving controller, which must
            # validate the active server-issued vehicle lease before changing motion.
            vehicle_action_requested.emit(vehicle_id, action, value)
            server_sync_required.emit("vehicle_action", {"vehicle_id":vehicle_id,"action":action,"value":value})
            return OK
    if request_error != OK:
        vehicle_action_rejected.emit(vehicle_id, "تعذر إرسال الإجراء إلى الخادم.")
        return request_error
    _pending_vehicle_id = vehicle_id
    _pending_vehicle_action = action
    vehicle_action_requested.emit(vehicle_id, action, value)
    return OK

func apply_server_vehicle_state(vehicle_id: String, snapshot: Dictionary) -> void:
    set_vehicle_snapshot(vehicle_id, snapshot)

func reject_pending_vehicle_action(vehicle_id: String, reason: String) -> void:
    if _pending_vehicle_id == vehicle_id:
        _pending_vehicle_id = ""
        _pending_vehicle_action = ""
    vehicle_action_rejected.emit(vehicle_id, reason)

func _on_api_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if success and operation in ["character_create", "character_select"]:
        # A global login token cannot read character needs; wait for the server-issued character token.
        ApiClient.fetch_needs()
        return
    if not success:
        if operation in ["vehicle_lock", "vehicle_service"]:
            vehicle_action_rejected.emit(_pending_vehicle_id, str(payload.get("detail", "رفض الخادم الإجراء.")))
            _pending_vehicle_id = ""
            _pending_vehicle_action = ""
        elif operation == "use_item":
            # Inventory failures are unrelated to any queued vehicle mutation.
            vehicle_action_rejected.emit("", str(payload.get("detail", "تعذر استخدام العنصر.")))
        return
    if operation in ["needs", "use_item"]:
        apply_server_vitals(payload)
    elif operation == "vehicle_lock" and not _pending_vehicle_id.is_empty():
        var lock_state: Dictionary = vehicle_states.get(_pending_vehicle_id, {}).duplicate(true)
        lock_state["locked"] = bool(payload.get("locked", _pending_vehicle_action == "lock"))
        set_vehicle_snapshot(_pending_vehicle_id, lock_state)
        _pending_vehicle_id = ""
        _pending_vehicle_action = ""
    elif operation == "vehicle_service" and not _pending_vehicle_id.is_empty():
        var service_state: Dictionary = vehicle_states.get(_pending_vehicle_id, {}).duplicate(true)
        service_state["fuel"] = float(payload.get("fuel", service_state.get("fuel", 100.0)))
        service_state["health"] = clampf(float(payload.get("health", service_state.get("health", 100.0))) / 10.0, 0.0, 100.0)
        service_state["damaged"] = float(service_state["health"]) < 35.0
        set_vehicle_snapshot(_pending_vehicle_id, service_state)
        _pending_vehicle_id = ""
        _pending_vehicle_action = ""

func _refresh_condition() -> void:
    var h := float(vitals.health)
    var hunger := float(vitals.hunger)
    var thirst := float(vitals.thirst)
    vitals.condition = "critical" if h < 25.0 or hunger <= 0.0 or thirst <= 0.0 else ("weak" if h < 60.0 or hunger < 20.0 or thirst < 20.0 else "healthy")

func _save_local() -> void:
    var file := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
    if file != null:
        file.store_string(JSON.stringify({"vitals":vitals,"vehicles":vehicle_states}))

func _load_local() -> void:
    if not FileAccess.file_exists(SAVE_PATH):
        return
    var file := FileAccess.open(SAVE_PATH, FileAccess.READ)
    if file == null:
        return
    var parsed: Variant = JSON.parse_string(file.get_as_text())
    if parsed is Dictionary:
        if parsed.get("vitals", {}) is Dictionary:
            apply_server_vitals(parsed.vitals)
        if parsed.get("vehicles", {}) is Dictionary:
            vehicle_states = parsed.vehicles.duplicate(true)
