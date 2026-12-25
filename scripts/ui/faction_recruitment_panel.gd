extends CanvasLayer

var panel: PanelContainer
var status_label: Label
var application_label: Label
var faction_select: OptionButton
var candidate_select: OptionButton
var toggle_button: Button
var mic_button: Button
var voice_indicator: Label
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
    panel.size = Vector2(390, 480)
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
    application_label.text = "اختر الفصيل وتوجه إلى مقرّه."
    application_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(application_label)

    faction_select = OptionButton.new()
    for item in [["الشرطة", "police"], ["الإسعاف", "ems"], ["الجيش", "army"], ["الحرس الجمهوري", "republican_guard"]]:
        faction_select.add_item(item[0])
        faction_select.set_item_metadata(faction_select.get_item_count() - 1, item[1])
    column.add_child(faction_select)
    _add_button(column, "التقدم للفصيل من مقرّه", _sign_selected_faction)

    if _can_interview_locally():
        candidate_select = OptionButton.new()
        candidate_select.add_item("المتقدمون للمقابلة")
        candidate_select.set_item_metadata(0, 0)
        candidate_select.item_selected.connect(_on_candidate_selected)
        column.add_child(candidate_select)
        _add_button(column, "تحديث المتقدمين", FactionRecruitmentSystem.refresh_board)
        _add_button(column, "بدء المقابلة", _start_interview)

    mic_button = Button.new()
    mic_button.text = "فتح الميكروفون"
    mic_button.disabled = true
    mic_button.pressed.connect(_toggle_microphone)
    column.add_child(mic_button)

    voice_indicator = Label.new()
    voice_indicator.text = "الصوت: غير متصل"
    column.add_child(voice_indicator)

    if _can_interview_locally():
        _add_button(column, "قبول المتقدم", func(): _submit_result(true))
        _add_button(column, "رفض المتقدم", func(): _submit_result(false))
    _add_button(column, "إنهاء المقابلة", VoiceInterviewSystem.leave_interview)

    status_label = Label.new()
    status_label.text = "المقابلة كلام مباشر بين المسؤول والمتقدم."
    status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(status_label)

func _add_button(parent: VBoxContainer, caption: String, callback: Callable) -> void:
    var button := Button.new()
    button.text = caption
    button.custom_minimum_size.y = 42
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.pressed.connect(callback)
    parent.add_child(button)

func _toggle_panel() -> void:
    panel.visible = not panel.visible
    if panel.visible:
        FactionRecruitmentSystem.refresh()
        if _can_interview_locally():
            FactionRecruitmentSystem.refresh_board()

func _refresh_while_open() -> void:
    if is_instance_valid(panel) and panel.visible and not ApiClient.access_token.is_empty():
        FactionRecruitmentSystem.refresh()

func _sign_selected_faction() -> void:
    var faction_id := str(faction_select.get_item_metadata(faction_select.selected))
    FactionRecruitmentSystem.sign_up(faction_id)

func _can_interview_locally() -> bool:
    var rank := int(GameCore.profile.get("rank", GameCore.profile.get("faction_rank", 0)))
    return rank >= 10 and rank <= 13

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
        _on_status_changed("اتصل بالمقابلة وافتح الميكروفون أولاً.", true)
        return
    FactionRecruitmentSystem.submit_interview_result(passed)

func _on_recruitment_updated(snapshot: Dictionary) -> void:
    if snapshot.is_empty():
        application_label.text = "لا يوجد طلب انضمام."
        return
    var status := str(snapshot.get("status", ""))
    application_label.text = "الفصيل: %s | الحالة: %s" % [
        str(snapshot.get("faction_name", snapshot.get("faction_id", ""))),
        _status_ar(status)
    ]
    if status == "interviewing":
        var recruitment_id := int(snapshot.get("id", 0))
        if recruitment_id > 0 and VoiceInterviewSystem.active_recruitment_id != recruitment_id:
            VoiceInterviewSystem.join_interview(recruitment_id)

func _on_board_updated(items: Array) -> void:
    candidate_select.clear()
    candidate_select.add_item("المتقدمون للمقابلة")
    candidate_select.set_item_metadata(0, 0)
    for item in items:
        candidate_select.add_item(str(item.get("display_name", "متقدم")))
        candidate_select.set_item_metadata(candidate_select.get_item_count() - 1, int(item.get("id", 0)))

func _on_status_changed(message: String, is_error: bool) -> void:
    if is_instance_valid(status_label):
        status_label.text = message

func _on_outfit_changed(uniform: Dictionary) -> void:
    if is_instance_valid(status_label):
        status_label.text = "تم اعتماد الزي الرسمي."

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
        "ready_for_interview": "ينتظر المقابلة",
        "interviewing": "مقابلة جارية",
        "joined": "تم قبوله في الفصيل",
        "rejected": "لم يتم قبوله"
    }.get(status, status)
