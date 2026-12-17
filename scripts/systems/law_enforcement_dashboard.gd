extends CanvasLayer
## Server-backed custody controls. The server validates rank, duty, jurisdiction and sentence.

var _window: Window
var _target_id: LineEdit
var _reason: LineEdit
var _wanted_level: OptionButton
var _prison_type: OptionButton
var _duration_minutes: LineEdit
var _status: Label
var _custody_remaining_seconds := 0.0

func _ready() -> void:
    _build_window()
    ApiClient.request_finished.connect(_on_request_finished)

func _process(delta: float) -> void:
    if _custody_remaining_seconds <= 0.0:
        return
    _custody_remaining_seconds = maxf(0.0, _custody_remaining_seconds - delta)
    if is_instance_valid(_status):
        _status.text = "المدة المتبقية في السجن: " + _format_custody_time(_custody_remaining_seconds)
    if _custody_remaining_seconds <= 0.0 and is_instance_valid(_status):
        _status.text = "انتهى العدّ المحلي للمدة؛ حدّث الحالة لتأكيد الإفراج من الخادم."

func _format_custody_time(seconds: float) -> String:
    var total := maxi(0, int(ceil(seconds)))
    var hours := int(total / 3600)
    var minutes := int((total % 3600) / 60)
    var remainder := total % 60
    return "%02d:%02d:%02d" % [hours, minutes, remainder]

func toggle_panel() -> void:
    if not is_instance_valid(_window):
        return
    if _window.visible:
        _window.hide()
        return
    _window.popup_centered()
    var actor_faction: String = str(PermissionManager.profile.faction_id) if PermissionManager.profile != null else "civilian"
    _duration_minutes.text = "5" if actor_faction == "police" else "10"
    if ApiClient.access_token.is_empty():
        _status.text = "سجّل الدخول أولاً. كل صلاحيات الشرطة والحرس يتحقق منها الخادم."
        return
    var err := ApiClient.fetch_custody_status()
    if err != OK:
        _status.text = "تعذر طلب حالة السجن: " + error_string(err)

func _build_window() -> void:
    _window = Window.new()
    _window.title = "WISE CITY • إجراءات الشرطة والحرس"
    _window.size = Vector2i(380, 650)
    _window.min_size = Vector2i(320, 500)
    _window.unresizable = false
    _window.visible = false
    add_child(_window)
    var margin := MarginContainer.new()
    margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    margin.add_theme_constant_override("margin_left", 12)
    margin.add_theme_constant_override("margin_right", 12)
    margin.add_theme_constant_override("margin_top", 12)
    margin.add_theme_constant_override("margin_bottom", 12)
    _window.add_child(margin)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    margin.add_child(scroll)
    var column := VBoxContainer.new()
    column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    column.add_theme_constant_override("separation", 7)
    scroll.add_child(column)
    var intro := Label.new()
    intro.text = "أدوات قانونية متصلة بالخادم • لا يمكن تنفيذ إجراء دون الرتبة والدوام والصلاحية المطلوبة."
    intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(intro)
    _target_id = LineEdit.new()
    _target_id.placeholder_text = "رقم حساب اللاعب المستهدف"
    _target_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(_target_id)
    _reason = LineEdit.new()
    _reason.text = "إجراء قانوني موثق"
    _reason.placeholder_text = "سبب الإجراء (5 أحرف على الأقل)"
    column.add_child(_reason)
    var wanted_label := Label.new()
    wanted_label.text = "مستوى المطلوب"
    column.add_child(wanted_label)
    _wanted_level = OptionButton.new()
    for level in range(6):
        _wanted_level.add_item("مستوى %d" % level, level)
    column.add_child(_wanted_level)
    var wanted_button := _make_button("تسجيل مستوى المطلوب على الخادم")
    wanted_button.pressed.connect(_submit_wanted)
    column.add_child(wanted_button)
    var cuff_button := _make_button("وضع الكلبشات")
    cuff_button.pressed.connect(_submit_cuff.bind("cuff"))
    column.add_child(cuff_button)
    var uncuff_button := _make_button("فك الكلبشات")
    uncuff_button.pressed.connect(_submit_cuff.bind("uncuff"))
    column.add_child(uncuff_button)
    var prison_label := Label.new()
    prison_label.text = "جهة السجن"
    column.add_child(prison_label)
    _prison_type = OptionButton.new()
    _prison_type.add_item("السجن المدني", 0)
    _prison_type.set_item_metadata(0, "civilian")
    _prison_type.add_item("السجن الحكومي", 1)
    _prison_type.set_item_metadata(1, "government")
    column.add_child(_prison_type)
    _duration_minutes = LineEdit.new()
    _duration_minutes.text = "120"
    _duration_minutes.placeholder_text = "مدة السجن بالدقائق"
    _duration_minutes.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    column.add_child(_duration_minutes)
    var jail_button := _make_button("تأكيد النقل إلى السجن")
    jail_button.pressed.connect(_submit_custody)
    column.add_child(jail_button)
    var wanted_list_button := _make_button("تحديث قائمة المطلوبين")
    wanted_list_button.pressed.connect(_fetch_wanted)
    column.add_child(wanted_list_button)
    var self_status_button := _make_button("عرض حالة سجني والوقت المتبقي")
    self_status_button.pressed.connect(_fetch_custody_status)
    column.add_child(self_status_button)
    _status = Label.new()
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.text = "بانتظار اختيار إجراء."
    column.add_child(_status)
    var close_button := _make_button("إغلاق")
    close_button.pressed.connect(_window.hide)
    column.add_child(close_button)

func _make_button(caption: String) -> Button:
    var button := Button.new()
    button.text = caption
    button.custom_minimum_size = Vector2(300, 42)
    return button

func _target_account_id() -> int:
    var value := _target_id.text.strip_edges().to_int()
    if value <= 0:
        _status.text = "أدخل رقم حساب صحيحاً للاعب."
    return value

func _valid_reason() -> String:
    var value := _reason.text.strip_edges()
    if value.length() < 5:
        _status.text = "اكتب سبباً واضحاً من 5 أحرف على الأقل."
        return ""
    return value

func _submit_cuff(action: String) -> void:
    var target := _target_account_id()
    var reason := _valid_reason()
    if target <= 0 or reason.is_empty():
        return
    var err := ApiClient.police_set_restraint(target, action, reason)
    _request_started(err, "طلب " + ("تقييد" if action == "cuff" else "فك كلبشات"))

func _submit_wanted() -> void:
    var target := _target_account_id()
    var reason := _valid_reason()
    if target <= 0 or reason.is_empty():
        return
    var err := ApiClient.update_police_wanted(target, _wanted_level.get_selected_id(), reason)
    _request_started(err, "تحديث مستوى المطلوب")

func _submit_custody() -> void:
    var target := _target_account_id()
    var reason := _valid_reason()
    var duration := _duration_minutes.text.strip_edges().to_int()
    if target <= 0 or reason.is_empty():
        return
    var actor_faction: String = str(PermissionManager.profile.faction_id) if PermissionManager.profile != null else "civilian"
    if actor_faction == "police" and not [5, 10, 20].has(duration):
        _status.text = "مدد احتجاز الشرطة هي 5 أو 10 أو 20 دقيقة فقط."
        return
    if actor_faction == "republican_guard" and not [10, 20, 40].has(duration):
        _status.text = "مدد الحرس الجمهوري تساوي ضعف مدد الشرطة: 10 أو 20 أو 40 دقيقة."
        return
    if duration < 1 or duration > 43200:
        _status.text = "مدة السجن يجب أن تكون بين دقيقة و30 يوماً."
        return
    var prison := str(_prison_type.get_item_metadata(_prison_type.selected))
    var err := ApiClient.transfer_player_to_custody(target, prison, reason, duration)
    _request_started(err, "طلب نقل إلى السجن")

func _fetch_wanted() -> void:
    var err := ApiClient.fetch_police_wanted()
    _request_started(err, "تحديث قائمة المطلوبين")

func _fetch_custody_status() -> void:
    var err := ApiClient.fetch_custody_status()
    _request_started(err, "تحميل حالة السجن")

func _request_started(err: Error, label: String) -> void:
    if err != OK:
        _status.text = label + " — تعذر الإرسال: " + error_string(err)
    else:
        _status.text = label + " — الطلب أُرسل، بانتظار تحقق الخادم."

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if not operation in ["police_restraints", "police_wanted_update", "police_custody", "police_wanted", "custody_status"]:
        return
    if not success:
        _status.text = "رفض الخادم الإجراء أو تعذر تنفيذه: " + JSON.stringify(payload)
        return
    if operation == "custody_status":
        if bool(payload.get("in_custody", false)):
            _custody_remaining_seconds = maxf(0.0, float(payload.get("remaining_seconds", 0)))
            _status.text = "أنت في السجن: " + str(payload.get("facility", "غير محدد")) + " • المتبقي " + _format_custody_time(_custody_remaining_seconds)
        else:
            _custody_remaining_seconds = 0.0
            _status.text = "لا توجد عليك مدة سجن نشطة."
    else:
        _status.text = "أكد الخادم العملية: " + JSON.stringify(payload).substr(0, 700)
