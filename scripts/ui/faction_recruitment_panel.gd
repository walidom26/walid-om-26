extends CanvasLayer

var panel: PanelContainer
var status_label: Label
var application_label: Label
var faction_select: OptionButton
var candidate_select: OptionButton
var toggle_button: Button
var mic_button: Button
var voice_indicator: Label
var training_intro_button: Button
var training_basic_button: Button
var invite_accept_button: Button
var invite_decline_button: Button
var leadership_container: VBoxContainer
var contract_dialog: ConfirmationDialog
var _pending_faction_id := ""
var _mic_enabled := false
var _refresh_timer: Timer

func _ready() -> void:
    layer = 44
    FactionRecruitmentSystem.recruitment_updated.connect(_on_recruitment_updated)
    FactionRecruitmentSystem.board_updated.connect(_on_board_updated)
    FactionRecruitmentSystem.status_changed.connect(_on_status_changed)
    FactionRecruitmentSystem.outfit_changed.connect(_on_outfit_changed)
    VoiceInterviewSystem.voice_state_changed.connect(_on_voice_state_changed)
    VoiceInterviewSystem.world_voice_state_changed.connect(_on_voice_state_changed)
    _build_ui()
    _refresh_leadership_visibility()
    _refresh_timer = Timer.new()
    _refresh_timer.wait_time = 3.0
    _refresh_timer.timeout.connect(_refresh_while_open)
    add_child(_refresh_timer)
    _refresh_timer.start()
    if not ApiClient.access_token.is_empty():
        FactionRecruitmentSystem.refresh()

func configure(_root: Node3D) -> void:
    pass

func _build_ui() -> void:
    toggle_button = Button.new()
    toggle_button.text = "الفصائل"
    toggle_button.position = Vector2(18, 250)
    toggle_button.custom_minimum_size = Vector2(150, 46)
    toggle_button.pressed.connect(_toggle_panel)
    add_child(toggle_button)

    panel = PanelContainer.new()
    panel.name = "FactionRecruitmentPanel"
    panel.position = Vector2(18, 304)
    panel.size = Vector2(390, 520)
    panel.visible = false
    add_child(panel)

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    panel.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(column)

    var title := Label.new()
    title.text = "الانضمام إلى الفصائل"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(title)

    application_label = Label.new()
    application_label.text = "توجه إلى علامة الانضمام عند باب مقر الفصيل."
    application_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(application_label)

    faction_select = OptionButton.new()
    for item in [["الشرطة", "police"], ["الإسعاف", "ems"], ["الجيش", "army"], ["الحرس الجمهوري", "republican_guard"]]:
        faction_select.add_item(item[0])
        faction_select.set_item_metadata(faction_select.get_item_count() - 1, item[1])
    column.add_child(faction_select)
    _add_button(column, "عرض عقد الانضمام", _sign_selected_faction)

    training_intro_button = _add_button(column, "مهمة 1: التعرّف على مقر الفصيل", func(): FactionRecruitmentSystem.complete_training_task("hq_orientation"))
    training_basic_button = _add_button(column, "مهمة 2: التدريب الأساسي", func(): FactionRecruitmentSystem.complete_training_task("basic_training"))
    training_intro_button.visible = false
    training_basic_button.visible = false

    invite_accept_button = _add_button(column, "قبول دعوة الانضمام", func(): FactionRecruitmentSystem.respond_to_invite(true))
    invite_decline_button = _add_button(column, "رفض الدعوة", func(): FactionRecruitmentSystem.respond_to_invite(false))
    invite_accept_button.visible = false
    invite_decline_button.visible = false

    leadership_container = VBoxContainer.new()
    leadership_container.add_theme_constant_override("separation", 6)
    column.add_child(leadership_container)
    candidate_select = OptionButton.new()
    candidate_select.add_item("المتدربون الجاهزون للمقابلة")
    candidate_select.set_item_metadata(0, 0)
    candidate_select.item_selected.connect(_on_candidate_selected)
    leadership_container.add_child(candidate_select)
    _add_button(leadership_container, "تحديث قائمة المتدربين", FactionRecruitmentSystem.refresh_board)
    _add_button(leadership_container, "بدء المقابلة الصوتية", _start_interview)
    _add_button(leadership_container, "نجاح المقابلة وإرسال دعوة الانضمام", func(): _submit_result(true))
    _add_button(leadership_container, "رفض المتقدم", func(): _submit_result(false))

    mic_button = Button.new()
    mic_button.text = "فتح الميكروفون"
    mic_button.disabled = true
    mic_button.pressed.connect(_toggle_microphone)
    column.add_child(mic_button)

    voice_indicator = Label.new()
    voice_indicator.text = "الصوت: غير متصل"
    column.add_child(voice_indicator)

    _add_button(column, "إنهاء المقابلة", VoiceInterviewSystem.leave_interview)

    status_label = Label.new()
    status_label.text = "المقابلة محادثة صوتية مباشرة بين المتقدم ومسؤول الفصيل."
    status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(status_label)

    contract_dialog = ConfirmationDialog.new()
    contract_dialog.title = "عقد الانضمام إلى الفصيل"
    contract_dialog.confirmed.connect(_confirm_contract)
    add_child(contract_dialog)

func _add_button(parent: VBoxContainer, caption: String, callback: Callable) -> Button:
    var button := Button.new()
    button.text = caption
    button.custom_minimum_size.y = 42
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.pressed.connect(callback)
    parent.add_child(button)
    return button

func open_faction_application(faction_id: String) -> void:
    if not faction_id in FactionRecruitmentSystem.FACTIONS:
        return
    panel.visible = true
    FactionRecruitmentSystem.refresh()
    var player_level := int(GameCore.profile.get("level", 1))
    if player_level <= 10:
        _on_status_changed("الانضمام متاح ابتداءً من المستوى 11. مستواك الحالي: %d." % player_level, true)
        return
    for index in range(faction_select.get_item_count()):
        if str(faction_select.get_item_metadata(index)) == faction_id:
            faction_select.select(index)
            break
    _show_contract(faction_id)

func _toggle_panel() -> void:
    panel.visible = not panel.visible
    if panel.visible:
        FactionRecruitmentSystem.refresh()
        _refresh_leadership_visibility()
        if _can_interview_locally():
            FactionRecruitmentSystem.refresh_board()

func _refresh_while_open() -> void:
    _refresh_leadership_visibility()
    if ApiClient.access_token.is_empty():
        return
    # Keep the applicant's interview/invitation state current even while this panel is closed.
    ApiClient.fetch_my_faction_recruitment()
    if is_instance_valid(panel) and panel.visible and _can_interview_locally():
        FactionRecruitmentSystem.refresh_board()

func _refresh_leadership_visibility() -> void:
    if is_instance_valid(leadership_container):
        leadership_container.visible = _can_interview_locally()

func _sign_selected_faction() -> void:
    var player_level := int(GameCore.profile.get("level", 1))
    if player_level <= 10:
        _on_status_changed("الانضمام متاح ابتداءً من المستوى 11.", true)
        return
    if not FactionRecruitmentSystem.can_sign_here:
        _on_status_changed("توجه إلى علامة الانضمام عند باب مقر الفصيل أولاً.", true)
        return
    var faction_id := FactionRecruitmentSystem.available_faction
    if faction_id.is_empty():
        faction_id = str(faction_select.get_item_metadata(faction_select.selected))
    _show_contract(faction_id)

func _show_contract(faction_id: String) -> void:
    _pending_faction_id = faction_id
    var profile: Dictionary = GameCore.profile
    var display_name := str(profile.get("display_name", "اللاعب"))
    var faction_name := _faction_name(faction_id)
    contract_dialog.dialog_text = "الاسم: %s\nالفصيل: %s\n\nأوافق على الالتزام بتعليمات الفصيل، وإكمال مهام التدريب، واحترام القوانين، وانتظار المقابلة. الموافقة تسجلك كمتدرب فقط ولا تمنحك عضوية الفصيل أو صلاحياته.\n\nهل تقبل العقد؟" % [display_name, faction_name]
    contract_dialog.get_ok_button().text = "أوافق على العقد"
    contract_dialog.get_cancel_button().text = "إلغاء"
    contract_dialog.popup_centered(Vector2i(560, 420))

func _confirm_contract() -> void:
    if not _pending_faction_id.is_empty():
        FactionRecruitmentSystem.sign_up(_pending_faction_id)
    _pending_faction_id = ""

func _faction_name(faction_id: String) -> String:
    return {
        "police": "الشرطة",
        "ems": "الإسعاف",
        "army": "الجيش",
        "republican_guard": "الحرس الجمهوري"
    }.get(faction_id, faction_id)

func _can_interview_locally() -> bool:
    var public_rank := int(GameCore.profile.get("rank", GameCore.profile.get("faction_rank", 0)))
    return public_rank >= 10 and public_rank <= 13

func _selected_id() -> int:
    if not is_instance_valid(candidate_select) or candidate_select.selected < 0:
        return 0
    return int(candidate_select.get_item_metadata(candidate_select.selected))

func _on_candidate_selected(index: int) -> void:
    FactionRecruitmentSystem.selected_recruitment_id = int(candidate_select.get_item_metadata(index))

func _start_interview() -> void:
    var recruitment_id := _selected_id()
    if recruitment_id > 0:
        FactionRecruitmentSystem.start_interview(recruitment_id)

func _toggle_microphone() -> void:
    _mic_enabled = not _mic_enabled
    VoiceInterviewSystem.set_microphone_enabled(_mic_enabled)
    mic_button.text = "كتم الميكروفون" if _mic_enabled else "فتح الميكروفون"

func _submit_result(passed: bool) -> void:
    if not VoiceInterviewSystem.voice_connected or not VoiceInterviewSystem.microphone_enabled:
        _on_status_changed("يجب أن تكون متصلاً بالصوت وميكروفونك مفتوحاً أثناء المقابلة.", true)
        return
    FactionRecruitmentSystem.submit_interview_result(passed)

func _on_recruitment_updated(snapshot: Dictionary) -> void:
    if snapshot.is_empty():
        application_label.text = "لا يوجد طلب انضمام نشط."
        training_intro_button.visible = false
        training_basic_button.visible = false
        invite_accept_button.visible = false
        invite_decline_button.visible = false
        return
    var status := str(snapshot.get("status", ""))
    var faction_name := str(snapshot.get("faction_name", snapshot.get("faction_id", "")))
    var points := int(snapshot.get("training_points", 0))
    var required := int(snapshot.get("training_required_points", 100))
    application_label.text = "الفصيل: %s | الحالة: %s" % [faction_name, _status_ar(status)]
    if status in ["trainee", "trainee_ready", "waiting_interview"]:
        application_label.text += "\nنقاط التدريب: %d/%d" % [points, required]
    var completed: Array = snapshot.get("completed_tasks", [])
    training_intro_button.visible = status == "trainee"
    training_basic_button.visible = status == "trainee"
    training_intro_button.disabled = "hq_orientation" in completed
    training_basic_button.disabled = "basic_training" in completed
    var invite: Dictionary = snapshot.get("invite", {})
    var invite_pending := status == "invite_pending" and str(invite.get("status", "")) == "pending"
    invite_accept_button.visible = invite_pending
    invite_decline_button.visible = invite_pending
    if status == "interviewing":
        var recruitment_id := int(snapshot.get("id", 0))
        if recruitment_id > 0 and VoiceInterviewSystem.active_recruitment_id != recruitment_id:
            VoiceInterviewSystem.join_interview(recruitment_id)

func _on_board_updated(items: Array) -> void:
    if not is_instance_valid(candidate_select):
        return
    candidate_select.clear()
    candidate_select.add_item("المتدربون الجاهزون للمقابلة")
    candidate_select.set_item_metadata(0, 0)
    for item in items:
        candidate_select.add_item(str(item.get("display_name", "متدرب")))
        candidate_select.set_item_metadata(candidate_select.get_item_count() - 1, int(item.get("id", 0)))

func _on_status_changed(message: String, _is_error: bool) -> void:
    if is_instance_valid(status_label):
        status_label.text = message

func _on_outfit_changed(_uniform: Dictionary) -> void:
    if is_instance_valid(status_label):
        status_label.text = "تم تحديث زي المتدرب أو العضو."

func _on_voice_state_changed(state: String, message: String) -> void:
    if is_instance_valid(mic_button):
        mic_button.disabled = state not in ["connected", "muted"]
        _mic_enabled = VoiceInterviewSystem.microphone_enabled
        if state in ["disconnected", "error", "unavailable"]:
            _mic_enabled = false
        mic_button.text = "كتم الميكروفون" if _mic_enabled else "فتح الميكروفون"
    if is_instance_valid(voice_indicator):
        voice_indicator.text = "الصوت: " + state
    if is_instance_valid(status_label) and not message.is_empty():
        status_label.text = message

func _status_ar(status: String) -> String:
    return {
        "trainee": "متدرب — أكمل مهام التدريب",
        "trainee_ready": "متدرب جاهز — ينتظر دوره للمقابلة",
        "waiting_interview": "ينتظر موعد المقابلة",
        "interviewing": "المقابلة جارية",
        "invite_pending": "نجح في المقابلة — تنتظر قبول الدعوة",
        "joined": "عضو في الفصيل — الرتبة 0",
        "rejected": "لم يتم قبوله"
    }.get(status, status)
