extends CanvasLayer

var panel: PanelContainer
var status_label: Label
var application_label: Label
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
var _armory_clock_timer: Timer
var armory_button: Button
var armory_container: VBoxContainer
var armory_status: Label
var armory_rows: VBoxContainer
var _armory_snapshot: Dictionary = {}
var _armory_collect_all_pending := false
var _armory_collect_pending: Dictionary = {}
var armory_collect_all_button: Button
var _armory_membership: Dictionary = {}
var _pending_world_armory_faction := ""
var medical_stockroom_window: Window
var medical_stockroom_rows: VBoxContainer
var medical_stockroom_snapshot: Dictionary = {}
var medical_stockroom_pending: Dictionary = {}

func _ready() -> void:
    add_to_group("faction_recruitment_panel")
    layer = 44
    FactionRecruitmentSystem.recruitment_updated.connect(_on_recruitment_updated)
    FactionRecruitmentSystem.board_updated.connect(_on_board_updated)
    FactionRecruitmentSystem.status_changed.connect(_on_status_changed)
    FactionRecruitmentSystem.outfit_changed.connect(_on_outfit_changed)
    VoiceInterviewSystem.voice_state_changed.connect(_on_voice_state_changed)
    VoiceInterviewSystem.world_voice_state_changed.connect(_on_voice_state_changed)
    ApiClient.request_finished.connect(_on_armory_api_result)
    _build_ui()
    _refresh_leadership_visibility()
    _refresh_timer = Timer.new()
    _refresh_timer.wait_time = 5.0
    _refresh_timer.timeout.connect(_refresh_while_open)
    add_child(_refresh_timer)
    _refresh_timer.start()
    _armory_clock_timer = Timer.new()
    _armory_clock_timer.wait_time = 1.0
    _armory_clock_timer.timeout.connect(_tick_all_stockroom_countdowns)
    add_child(_armory_clock_timer)
    _armory_clock_timer.start()
    if not ApiClient.access_token.is_empty():
        FactionRecruitmentSystem.refresh()
        ApiClient.fetch_faction_membership()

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

    training_intro_button = _add_button(column, "مهمة 1: التعرّف على المقر — الاستقبال/البوابة", func(): FactionRecruitmentSystem.complete_training_task("hq_orientation"))
    training_basic_button = _add_button(column, "مهمة 2: التدريب الأساسي — قاعة المقابلة/العمليات", func(): FactionRecruitmentSystem.complete_training_task("basic_training"))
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

    armory_button = _add_button(column, "فتح مستودع عتاد الفصيل", _toggle_armory)
    armory_button.visible = false
    armory_container = VBoxContainer.new()
    armory_container.add_theme_constant_override("separation", 6)
    armory_container.visible = false
    column.add_child(armory_container)
    var armory_title := Label.new()
    armory_title.text = "مستودع الفصيل — الاستحقاقات حسب رتبتك"
    armory_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    armory_container.add_child(armory_title)
    armory_status = Label.new()
    armory_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    armory_container.add_child(armory_status)
    armory_collect_all_button = _add_button(armory_container, "جمع كل العتاد الجاهز", _collect_all_armory)
    armory_rows = VBoxContainer.new()
    armory_rows.add_theme_constant_override("separation", 4)
    armory_container.add_child(armory_rows)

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
    if player_level < 10:
        _on_status_changed("الانضمام متاح ابتداءً من المستوى 10. مستواك الحالي: %d." % player_level, true)
        return
    _show_contract(faction_id)

func open_leadership_board() -> void:
    panel.visible = true
    _refresh_leadership_visibility()
    if not _can_interview_locally():
        _on_status_changed("لوحة المقابلات مخصصة لقيادة الفصيل من الرتب 10 إلى 13.", true)
        return
    FactionRecruitmentSystem.refresh()
    FactionRecruitmentSystem.refresh_board()

func _toggle_panel() -> void:
    panel.visible = not panel.visible
    if panel.visible:
        FactionRecruitmentSystem.refresh()
        ApiClient.fetch_faction_membership()
        _refresh_leadership_visibility()
        if _can_interview_locally():
            FactionRecruitmentSystem.refresh_board()

func _refresh_while_open() -> void:
    _refresh_leadership_visibility()
    if ApiClient.access_token.is_empty():
        return
    var application_status := str(FactionRecruitmentSystem.application.get("status", ""))
    if application_status in ["trainee", "trainee_ready", "waiting_interview", "interviewing", "invite_pending"]:
        # Only active applicants are polled in the background; civilians without applications create no polling load.
        ApiClient.fetch_my_faction_recruitment()
    if is_instance_valid(panel) and panel.visible and _can_interview_locally():
        FactionRecruitmentSystem.refresh_board()

func _refresh_leadership_visibility() -> void:
    if is_instance_valid(leadership_container):
        leadership_container.visible = _can_interview_locally()

func _show_contract(faction_id: String) -> void:
    _pending_faction_id = faction_id
    var profile: Dictionary = GameCore.profile
    var display_name := str(profile.get("display_name", profile.get("name", "اللاعب")))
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


func open_world_armory(expected_faction: String) -> void:
    # Called only by the physical armory interaction point inside the matching HQ.
    # Membership is revalidated by the server before any stock is shown or issued.
    _pending_world_armory_faction = expected_faction
    panel.visible = true
    armory_container.visible = false
    armory_status.text = "جارٍ التحقق من عضويتك وصلاحية المستودع..."
    if ApiClient.access_token.is_empty():
        armory_status.text = "يجب تسجيل الدخول والتحقق من عضوية الفصيل لاستخدام هذا المستودع."
        _show_armory_access_notice(armory_status.text)
        return
    ApiClient.fetch_faction_membership()

func _show_armory_access_notice(message: String) -> void:
    var notice := AcceptDialog.new()
    notice.title = "صلاحية مستودع الفصيل"
    notice.dialog_text = message
    add_child(notice)
    notice.confirmed.connect(notice.queue_free)
    notice.popup_centered(Vector2i(440, 180))

func open_world_medical_stockroom() -> void:
    if ApiClient.access_token.is_empty():
        _show_armory_access_notice("مخزن الأدوية والدم ومحافظ العلاج مخصص لأعضاء هيئة الإسعاف المناوبين فقط. سجّل الدخول أولاً.")
        return
    if is_instance_valid(medical_stockroom_window):
        medical_stockroom_window.queue_free()
    medical_stockroom_window = Window.new()
    medical_stockroom_window.title = "مستودع المستشفى | الأدوية والدم والعلاج"
    medical_stockroom_window.size = Vector2i(620, 620)
    medical_stockroom_window.unresizable = false
    add_child(medical_stockroom_window)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    medical_stockroom_window.add_child(scroll)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    scroll.add_child(column)
    var heading := Label.new()
    heading.text = "مستودع هيئة الإسعاف — الصرف اليدوي حسب الرتبة"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(heading)
    var info := Label.new()
    info.name = "MedicalStockroomStatus"
    info.text = "جارٍ التحقق من عضوية هيئة الإسعاف وحالة المناوبة..."
    info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(info)
    var rows := VBoxContainer.new()
    rows.name = "MedicalStockroomRows"
    rows.add_theme_constant_override("separation", 6)
    column.add_child(rows)
    medical_stockroom_rows = rows
    medical_stockroom_window.close_requested.connect(func(): medical_stockroom_window.queue_free())
    medical_stockroom_window.popup_centered()
    var stockroom_error := ApiClient.fetch_medical_stockroom()
    if stockroom_error != OK:
        _show_armory_access_notice("تعذر تحميل مخزون الصيدلية الطبية: " + error_string(stockroom_error))

func _render_medical_stockroom() -> void:
    if not is_instance_valid(medical_stockroom_rows): return
    for child in medical_stockroom_rows.get_children(): child.queue_free()
    var now := int(Time.get_unix_time_from_system())
    for entry_value in medical_stockroom_snapshot.get("items", []):
        if not entry_value is Dictionary: continue
        var entry: Dictionary = entry_value
        if not bool(entry.get("unlocked", false)): continue
        var item_id := str(entry.get("item_id", ""))
        var remaining := max(0, int(entry.get("ready_at", 0)) - now)
        var row := HBoxContainer.new()
        var label := Label.new()
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        label.text = "%s | في حقيبتك: %d | %s" % [str(entry.get("label", item_id)), int(entry.get("inventory_quantity", 0)), "جاهز للصرف" if remaining == 0 else "متبقي " + _format_armory_time(remaining)]
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        row.add_child(label)
        var claim := Button.new()
        claim.text = "صرف"
        claim.disabled = remaining > 0
        claim.custom_minimum_size = Vector2(90, 42)
        claim.pressed.connect(func():
            if bool(medical_stockroom_pending.get(item_id, false)):
                return
            medical_stockroom_pending[item_id] = true
            claim.disabled = true
            claim.text = "جارٍ الصرف..."
            var err := ApiClient.collect_medical_stockroom_item(item_id)
            if err != OK:
                medical_stockroom_pending.erase(item_id)
                _show_armory_access_notice("تعذر إرسال طلب الصرف: " + error_string(err))
                _render_medical_stockroom_countdowns()
        )
        row.add_child(claim)
        _style_armory_claim(claim, remaining == 0)
        row.set_meta("entry", entry.duplicate(true))
        row.set_meta("label", label)
        row.set_meta("claim", claim)
        medical_stockroom_rows.add_child(row)

func _toggle_armory() -> void:
    if not is_instance_valid(armory_container):
        return
    armory_container.visible = not armory_container.visible
    if armory_container.visible:
        if not bool(_armory_membership.get("on_duty", false)):
            armory_status.text = "يجب تفعيل حالة الخدمة أولاً لاستخدام مستودع الفصيل."
            return
        armory_status.text = "جارٍ تحميل مخزون الفصيل..."
        ApiClient.fetch_faction_armory()

func _collect_all_armory() -> void:
    if _armory_collect_all_pending or _armory_collect_pending.size() > 0 or not bool(_armory_membership.get("on_duty", false)):
        return
    _armory_collect_all_pending = true
    _render_armory_countdowns()
    armory_status.text = "جارٍ جمع جميع الأنواع الجاهزة..."
    var request_error := ApiClient.collect_all_faction_armory()
    if request_error != OK:
        _armory_collect_all_pending = false
        _render_armory_countdowns()
        armory_status.text = "تعذر إرسال طلب الجمع: " + error_string(request_error)

func _collect_one_armory_item(item_id: String) -> void:
    if item_id.is_empty() or bool(_armory_collect_pending.get(item_id, false)) or _armory_collect_all_pending:
        return
    if not bool(_armory_membership.get("on_duty", false)):
        armory_status.text = "يجب أن تكون على رأس الخدمة لجمع العتاد."
        return
    _armory_collect_pending[item_id] = true
    _render_armory_countdowns()
    armory_status.text = "جارٍ جمع " + _armory_item_name(item_id) + "..."
    var request_error := ApiClient.collect_one_faction_armory_item(item_id)
    if request_error != OK:
        _armory_collect_pending.erase(item_id)
        _render_armory_countdowns()
        armory_status.text = "تعذر إرسال طلب الجمع: " + error_string(request_error)

func _on_armory_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "faction_membership":
        _armory_membership = payload
        var faction := str(payload.get("faction", "")).to_lower()
        armory_button.visible = bool(payload.get("member", false)) and faction in ["police", "army", "republican_guard"]
        if armory_button.visible and bool(payload.get("on_duty", false)) == false:
            armory_button.text = "مستودع الفصيل — يجب أن تكون في الخدمة"
        else:
            armory_button.text = "فتح مستودع عتاد الفصيل"
        if not _pending_world_armory_faction.is_empty():
            var expected := _pending_world_armory_faction
            _pending_world_armory_faction = ""
            if not bool(payload.get("member", false)) or faction != expected:
                var denied := "هذا المستودع مخصص لأعضاء %s فقط. أنت لست عضواً في هذا الفصيل." % _faction_name(expected)
                armory_status.text = denied
                _show_armory_access_notice(denied)
            elif not bool(payload.get("on_duty", false)):
                var off_duty := "أنت عضو في %s، لكن يجب أن تكون على رأس الخدمة قبل استخدام المستودع." % _faction_name(expected)
                armory_status.text = off_duty
                _show_armory_access_notice(off_duty)
            else:
                armory_container.visible = true
                armory_status.text = "تم التحقق من عضويتك. جارٍ تحميل مستودع %s..." % _faction_name(expected)
                ApiClient.fetch_faction_armory()
        return
    if operation in ["medical_stockroom", "medical_stockroom_collect"]:
        if operation == "medical_stockroom_collect":
            var collected_id := str(payload.get("item_id", ""))
            if not collected_id.is_empty():
                medical_stockroom_pending.erase(collected_id)
            elif not success:
                # Error payloads may contain only a detail message; release pending UI locks.
                medical_stockroom_pending.clear()
        if not success:
            var detail := str(payload.get("detail", "هذا المستودع مخصص لأعضاء هيئة الإسعاف المناوبين فقط."))
            _show_armory_access_notice(detail)
            if is_instance_valid(medical_stockroom_rows):
                _render_medical_stockroom_countdowns()
            return
        medical_stockroom_snapshot = payload.get("inventory", payload) if payload.get("inventory", payload) is Dictionary else payload
        var status_label := medical_stockroom_window.find_child("MedicalStockroomStatus", true, false) if is_instance_valid(medical_stockroom_window) else null
        if is_instance_valid(status_label): status_label.text = "تم التحقق من صلاحياتك. لا يبدأ مؤقت الصنف إلا بعد صرفه بنجاح."
        _render_medical_stockroom()
        return
    if operation not in ["faction_armory", "faction_armory_collect_all", "faction_armory_collect_one"]:
        return
    if operation == "faction_armory_collect_all":
        _armory_collect_all_pending = false
    elif operation == "faction_armory_collect_one":
        var completed_item := str(payload.get("item_id", ""))
        if not completed_item.is_empty():
            _armory_collect_pending.erase(completed_item)
        elif not success:
            _armory_collect_pending.clear()
    if not success:
        armory_status.text = str(payload.get("detail", "تعذر تنفيذ طلب المستودع."))
        if operation == "faction_armory_collect_all" or operation == "faction_armory_collect_one":
            ApiClient.fetch_faction_armory()
        _render_armory_countdowns()
        return
    if payload.has("inventory") and payload.inventory is Dictionary:
        _armory_snapshot = payload.inventory
    elif operation == "faction_armory":
        _armory_snapshot = payload
    armory_status.text = "تم تحديث مخزون عهدة الفصيل. لا يبدأ وقت الانتظار إلا بعد الجمع الناجح."
    _rebuild_armory_rows()

func _rebuild_armory_rows() -> void:
    for child in armory_rows.get_children():
        child.queue_free()
    var supplies: Array = _armory_snapshot.get("supplies", [])
    for supply in supplies:
        if not supply is Dictionary or not bool(supply.get("unlocked", false)):
            continue
        var item_id := str(supply.get("item_id", ""))
        var row := HBoxContainer.new()
        var label := Label.new()
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        row.add_child(label)
        var claim := Button.new()
        claim.custom_minimum_size = Vector2(84, 40)
        claim.pressed.connect(_collect_one_armory_item.bind(item_id))
        row.add_child(claim)
        armory_rows.add_child(row)
        row.set_meta("item_id", item_id)
        row.set_meta("label", label)
        row.set_meta("button", claim)
    var weapons: Array = _armory_snapshot.get("weapon_unlocks", [])
    for weapon in weapons:
        if not weapon is Dictionary or not bool(weapon.get("unlocked", false)):
            continue
        var item_id := str(weapon.get("item_id", ""))
        var row := HBoxContainer.new()
        var label := Label.new()
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(label)
        var claim := Button.new()
        claim.custom_minimum_size = Vector2(84, 40)
        claim.pressed.connect(_collect_one_armory_item.bind(item_id))
        row.add_child(claim)
        armory_rows.add_child(row)
        row.set_meta("item_id", item_id)
        row.set_meta("label", label)
        row.set_meta("button", claim)
    _render_armory_countdowns()

func _tick_all_stockroom_countdowns() -> void:
    _render_armory_countdowns()
    _render_medical_stockroom_countdowns()

func _render_medical_stockroom_countdowns() -> void:
    if not is_instance_valid(medical_stockroom_rows): return
    var now := int(Time.get_unix_time_from_system())
    for row in medical_stockroom_rows.get_children():
        var entry: Dictionary = row.get_meta("entry", {})
        var label: Label = row.get_meta("label")
        var claim: Button = row.get_meta("claim")
        var remaining := max(0, int(entry.get("ready_at", 0)) - now)
        label.text = "%s | في حقيبتك: %d | %s" % [str(entry.get("label", entry.get("item_id", ""))), int(entry.get("inventory_quantity", 0)), "جاهز للصرف" if remaining == 0 else "متبقي " + _format_armory_time(remaining)]
        var pending := bool(medical_stockroom_pending.get(str(entry.get("item_id", "")), false))
        claim.disabled = remaining > 0 or pending
        claim.text = "جارٍ الصرف..." if pending else ("صرف" if remaining == 0 else _format_armory_time(remaining))
        _style_armory_claim(claim, remaining == 0 and not pending)

func _render_armory_countdowns() -> void:
    if not is_instance_valid(armory_rows):
        return
    var now := int(Time.get_unix_time_from_system())
    var supplies: Dictionary = {}
    for item in _armory_snapshot.get("supplies", []):
        if item is Dictionary:
            supplies[str(item.get("item_id", ""))] = item
    var assets: Dictionary = {}
    for asset in _armory_snapshot.get("assets", []):
        if asset is Dictionary:
            assets[str(asset.get("item_id", ""))] = asset
    var weapons: Dictionary = {}
    for item in _armory_snapshot.get("weapon_unlocks", []):
        if item is Dictionary:
            weapons[str(item.get("item_id", ""))] = item
    for row in armory_rows.get_children():
        var item_id := str(row.get_meta("item_id", ""))
        var label: Label = row.get_meta("label")
        var claim: Button = row.get_meta("button")
        var pending := _armory_collect_all_pending or bool(_armory_collect_pending.get(item_id, false))
        if supplies.has(item_id):
            var item: Dictionary = supplies[item_id]
            var remaining := max(0, int(item.get("ready_at", 0)) - now)
            var asset: Dictionary = assets.get(item_id, {})
            var held := int(asset.get("quantity", 0))
            var status := "جاهز للجمع" if remaining == 0 else "متبقي " + _format_armory_time(remaining)
            var held_text := "في عهدتك: %d" % held
            if int(asset.get("armor_percent", 0)) > 0:
                held_text += " | الدرع: %d%%" % int(asset.get("armor_percent", 0))
            label.text = "%s  |  %s  |  %s" % [_armory_item_name(item_id), held_text, status]
            claim.text = "جارٍ الجمع..." if pending else ("جمع" if remaining == 0 else _format_armory_time(remaining))
            claim.disabled = remaining > 0 or pending or not bool(_armory_membership.get("on_duty", false))
            _style_armory_claim(claim, remaining == 0 and not pending and bool(_armory_membership.get("on_duty", false)))
        elif weapons.has(item_id):
            var item: Dictionary = weapons[item_id]
            var owned := bool(item.get("owned", false))
            var asset: Dictionary = assets.get(item_id, {})
            var weapon_quantity := int(asset.get("quantity", 1 if owned else 0))
            label.text = _armory_item_name(item_id) + ("  |  في عهدتك: %d | تم الاستلام" % weapon_quantity if owned else "  |  سلاح متاح مرة واحدة")
            claim.text = "تم" if owned else ("جارٍ الجمع..." if pending else "جمع")
            claim.disabled = owned or pending or not bool(_armory_membership.get("on_duty", false))
            _style_armory_claim(claim, not owned and bool(_armory_membership.get("on_duty", false)))

func _style_armory_claim(button: Button, ready: bool) -> void:
    if is_instance_valid(armory_collect_all_button):
        armory_collect_all_button.disabled = _armory_collect_all_pending or _armory_collect_pending.size() > 0 or not bool(_armory_membership.get("on_duty", false))
        armory_collect_all_button.text = "جارٍ جمع العتاد..." if _armory_collect_all_pending else "جمع كل العتاد الجاهز"
    var green := Color("#159447") if ready else Color("#4A5360")
    button.add_theme_color_override("font_color", Color.WHITE)
    button.add_theme_color_override("font_hover_color", Color.WHITE)
    button.add_theme_stylebox_override("normal", _armory_button_style(green))
    button.add_theme_stylebox_override("hover", _armory_button_style(green.lightened(0.12)))
    button.add_theme_stylebox_override("disabled", _armory_button_style(Color("#333B46")))

func _armory_button_style(color: Color) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = color
    style.corner_radius_top_left = 7
    style.corner_radius_top_right = 7
    style.corner_radius_bottom_left = 7
    style.corner_radius_bottom_right = 7
    style.content_margin_left = 10
    style.content_margin_right = 10
    return style

func _format_armory_time(seconds: int) -> String:
    var minutes := int(seconds / 60)
    var secs := seconds % 60
    return "%02d:%02d" % [minutes, secs]

func _armory_item_name(item_id: String) -> String:
    return {
        "taser_cartridges": "طلقات الصاعق ×6",
        "pistol_ammo": "ذخيرة المسدس ×45",
        "armor_light_20": "درع خفيف 20%",
        "smg_ammo": "ذخيرة SMG ×90",
        "m4_ammo": "ذخيرة M4 ×90",
        "armor_medium_50": "درع متوسط 50%",
        "armor_heavy_100": "درع ثقيل 100%",
        "akm_ammo": "ذخيرة AKM ×90",
        "taser": "سلاح Taser",
        "pistol_standard": "مسدس",
        "smg_advanced": "سلاح SMG",
        "m4": "بندقية M4",
        "akm": "بندقية AKM"
    }.get(item_id, item_id)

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
