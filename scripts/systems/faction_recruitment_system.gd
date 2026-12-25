extends Node

signal recruitment_updated(snapshot: Dictionary)
signal board_updated(items: Array)
signal outfit_changed(uniform: Dictionary)
signal status_changed(message: String, is_error: bool)

const FACTIONS := ["police", "ems", "army", "republican_guard"]
const ROLE_TO_FACTION := {
    "Police": "police",
    "Hospital": "ems",
    "Mountain Military": "army",
    "Republican Guard": "republican_guard"
}
const COLORS := {
    "police": Color("#0088FF"),
    "ems": Color("#FF1744"),
    "army": Color("#00C853"),
    "republican_guard": Color("#2B303A")
}

var faction_config: Dictionary = {}
var application: Dictionary = {}
var board_items: Array = []
var selected_recruitment_id := 0
var available_faction := ""
var can_sign_here := false

func _ready() -> void:
    if not ApiClient.request_finished.is_connected(_on_api_request_finished):
        ApiClient.request_finished.connect(_on_api_request_finished)

func refresh() -> void:
    if ApiClient.access_token.is_empty():
        status_changed.emit("سجّل الدخول أولاً.", true)
        return
    ApiClient.fetch_faction_recruitment_config()
    ApiClient.fetch_my_faction_recruitment()

func sign_up(faction_id: String) -> void:
    if faction_id not in FACTIONS:
        status_changed.emit("الفصيل غير معروف.", true)
        return
    if not can_sign_here or available_faction != faction_id:
        status_changed.emit("اقترب من استقبال مقر الفصيل قبل التوقيع.", true)
        return
    ApiClient.sign_faction_recruitment(faction_id, true)

func refresh_board() -> void:
    ApiClient.fetch_faction_recruitment_board()

func start_interview(recruitment_id: int) -> void:
    selected_recruitment_id = recruitment_id
    ApiClient.start_faction_voice_interview(recruitment_id)

func submit_interview_result(passed: bool) -> void:
    if selected_recruitment_id <= 0:
        status_changed.emit("اختر متقدماً من لوحة الفصيل.", true)
        return
    ApiClient.submit_faction_voice_interview_result(selected_recruitment_id, passed)

func complete_training_task(task_id: String) -> void:
    if application.is_empty() or str(application.get("status", "")) != "trainee":
        status_changed.emit("أنت لست في مرحلة تدريب المتدربين.", true)
        return
    ApiClient.complete_faction_training_task(task_id)

func respond_to_invite(accepted: bool) -> void:
    var invite: Dictionary = application.get("invite", {})
    var invite_id := int(invite.get("id", 0))
    if invite_id <= 0 or str(invite.get("status", "")) != "pending":
        status_changed.emit("لا توجد دعوة انضمام معلّقة.", true)
        return
    ApiClient.respond_faction_recruitment_invite(invite_id, accepted)

func update_local_position(world_position: Vector3, interior_role: String, _delta: float) -> void:
    var faction_id := str(ROLE_TO_FACTION.get(interior_role, ""))
    available_faction = ""
    can_sign_here = false
    if faction_id.is_empty() or faction_id not in FACTIONS or (not application.is_empty() and str(application.get("status", "")) != "rejected"):
        return
    var points: Array = faction_config.get("factions", {}).get(faction_id, {}).get("checkpoints", [])
    for point in points:
        var checkpoint_id := "reception" if faction_id in ["police", "ems"] else "gate"
        if str(point.get("id", "")) != checkpoint_id:
            continue
        var target := Vector3(float(point.get("x", 0.0)), float(point.get("y", 0.0)), float(point.get("z", 0.0)))
        if world_position.distance_to(target) <= float(point.get("radius", 7.0)):
            available_faction = faction_id
            can_sign_here = true
            return

func _on_api_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation in ["login", "register"] and success:
        ApiClient.fetch_faction_recruitment_config()
        ApiClient.fetch_my_faction_recruitment()
        return
    if operation not in [
        "faction_recruitment_config", "faction_recruitment_sign", "faction_recruitment_me",
        "faction_recruitment_board", "faction_interview_start", "faction_interview_result",
        "faction_training_complete", "faction_invite_respond"
    ]:
        return
    if not success:
        status_changed.emit(str(payload.get("detail", "تعذر تنفيذ إجراء التوظيف.")), true)
        return
    match operation:
        "faction_recruitment_config":
            faction_config = payload
        "faction_recruitment_board":
            board_items = payload.get("items", [])
            board_updated.emit(board_items)
        "faction_recruitment_me":
            var current_application: Variant = payload.get("application", {})
            application = current_application if current_application is Dictionary else {}
            var current_status := str(application.get("status", ""))
            if current_status == "joined":
                _apply_local_faction_state(application)
                if application.has("uniform") and application.uniform is Dictionary:
                    outfit_changed.emit(application.uniform)
            elif current_status in ["trainee", "trainee_ready", "waiting_interview", "invite_pending"]:
                if application.has("uniform") and application.uniform is Dictionary:
                    outfit_changed.emit(application.uniform)
            elif current_status == "rejected" or application.is_empty():
                outfit_changed.emit({})
            recruitment_updated.emit(application)
        "faction_recruitment_sign":
            application = payload
            if payload.has("uniform"):
                outfit_changed.emit(payload.uniform)
            recruitment_updated.emit(application)
            status_changed.emit("تم قبول العقد. أنت الآن متدرب في " + str(payload.get("faction_name", "")) + ".", false)
        "faction_training_complete":
            application = payload
            if payload.has("uniform"):
                outfit_changed.emit(payload.uniform)
            recruitment_updated.emit(application)
            if str(payload.get("status", "")) == "trainee_ready":
                status_changed.emit("اكتملت نقاط التدريب. أصبحت متدرباً جاهزاً وتنتظر دور المقابلة.", false)
            else:
                status_changed.emit("تم تسجيل المهمة. نقاط التدريب: %s/%s" % [
                    str(payload.get("training_points", 0)), str(payload.get("training_required_points", 100))
                ], false)
        "faction_invite_respond":
            application = payload
            if str(payload.get("status", "")) == "joined":
                _apply_local_faction_state(payload)
                if payload.has("uniform"):
                    outfit_changed.emit(payload.uniform)
                status_changed.emit("تم قبول الدعوة. انضممت إلى الفصيل برتبة 0.", false)
            else:
                outfit_changed.emit({})
                status_changed.emit("تم رفض دعوة الانضمام.", false)
            recruitment_updated.emit(application)
        "faction_interview_start":
            selected_recruitment_id = int(payload.get("id", selected_recruitment_id))
            refresh_board()
            VoiceInterviewSystem.join_interview(selected_recruitment_id)
        "faction_interview_result":
            VoiceInterviewSystem.leave_interview()
            application = payload
            recruitment_updated.emit(application)
            if str(payload.get("status", "")) == "invite_pending":
                status_changed.emit("نجح المتقدم. أُرسلت له دعوة الانضمام ليقبلها بنفسه.", false)
            else:
                outfit_changed.emit({})
                status_changed.emit("لم ينجح المتقدم في المقابلة.", false)
            refresh_board()

func _apply_local_faction_state(payload: Dictionary) -> void:
    var faction_id := str(payload.get("faction_id", ""))
    var rank := int(payload.get("rank", 0))
    var unit := str(payload.get("unit_id", "training" if rank == 0 else "general"))
    if payload.has("uniform") and payload.uniform is Dictionary:
        unit = str(payload.uniform.get("unit_id", unit))
    GameCore.profile["faction"] = faction_id
    GameCore.profile["faction_id"] = faction_id
    GameCore.profile["rank"] = rank
    GameCore.profile["faction_rank"] = rank
    GameCore.profile["faction_unit"] = unit
    GameCore.profile["faction_on_duty"] = true
    GameCore.profile["faction_on_leave"] = false
    if faction_id == "police":
        GameCore.profile["police_rank"] = rank
        GameCore.profile["police_unit"] = unit
        GameCore.profile["police_on_duty"] = true
    GameCore.save_local()
