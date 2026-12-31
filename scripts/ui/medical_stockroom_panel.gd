extends CanvasLayer
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")

var window: Window
var status_label: Label
var rows: VBoxContainer
var snapshot: Dictionary = {}
var pending: Dictionary = {}
var clock: Timer

func _ready() -> void:
    layer = 47
    clock = Timer.new()
    clock.wait_time = 1.0
    clock.timeout.connect(_render_countdowns)
    add_child(clock)
    clock.start()

func open_stockroom() -> void:
    if ApiClient.access_token.is_empty():
        _notice("يجب تسجيل الدخول لاستخدام مستودع هيئة الإسعاف.")
        return
    _ensure_window()
    status_label.text = "جارٍ التحقق من عضوية الإسعاف وحالة المناوبة..."
    var err: Error = ApiClient.fetch_medical_stockroom()
    if err != OK:
        status_label.text = "تعذر إرسال طلب المستودع: " + error_string(err)

func _ensure_window() -> void:
    if is_instance_valid(window):
        window.popup_centered()
        return
    window = Window.new()
    window.title = "WISE CITY RP | صيدلية ومستودع هيئة الإسعاف"
    window.size = Vector2i(600, 620)
    window.min_size = Vector2i(360, 420)
    window.unresizable = false
    add_child(window)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    window.add_child(scroll)
    var column := VBoxContainer.new()
    column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    column.add_theme_constant_override("separation", 9)
    scroll.add_child(column)
    var title := Label.new()
    title.text = "مستودع هيئة الإسعاف • صرف يدوي حسب الرتبة"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(title)
    status_label = Label.new()
    status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(status_label)
    var refresh := Button.new()
    refresh.text = "تحديث المخزون"
    refresh.pressed.connect(func(): ApiClient.fetch_medical_stockroom())
    column.add_child(refresh)
    rows = VBoxContainer.new()
    rows.add_theme_constant_override("separation", 6)
    column.add_child(rows)
    var note := Label.new()
    note.text = "كل صنف له مؤقت مستقل. يبدأ التبريد بعد نجاح الصرف فقط. الكميات تتراكم في حقيبة اللاعب ولا تُمنح تلقائياً."
    note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(note)
    window.close_requested.connect(func(): window.hide())
    UI_THEME.apply(column, "ems", true)
    window.popup_centered()

func _notice(message: String) -> void:
    _ensure_window()
    status_label.text = message

func handle_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation not in ["medical_stockroom", "medical_stockroom_collect"]:
        return
    if operation == "medical_stockroom_collect":
        var item_id := str(payload.get("item_id", ""))
        if item_id.is_empty():
            if not success:
                pending.clear()
        else:
            pending.erase(item_id)
    if not success:
        status_label.text = str(payload.get("detail", "هذا المستودع مخصص لأعضاء هيئة الإسعاف المناوبين."))
        if operation == "medical_stockroom_collect":
            ApiClient.fetch_medical_stockroom()
        _render_countdowns()
        return
    snapshot = payload.get("inventory", payload) if payload.get("inventory", payload) is Dictionary else payload
    status_label.text = "تم التحقق من صلاحياتك. الرصيد المعروض من المخزون الخادمي."
    _render_rows()

func _render_rows() -> void:
    if not is_instance_valid(rows):
        return
    for child in rows.get_children():
        child.queue_free()
    for value in snapshot.get("items", []):
        if not value is Dictionary:
            continue
        var item: Dictionary = value
        var item_id := str(item.get("item_id", ""))
        var unlocked := bool(item.get("unlocked", false))
        var card := PanelContainer.new()
        var line := HBoxContainer.new()
        card.add_child(line)
        var label := Label.new()
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        label.name = "ItemLabel"
        line.add_child(label)
        var claim := Button.new()
        claim.custom_minimum_size = Vector2(92, 42)
        claim.text = "صرف"
        claim.disabled = not unlocked or int(item.get("cooldown_remaining", 0)) > 0 or bool(pending.get(item_id, false))
        claim.pressed.connect(_collect.bind(item_id))
        line.add_child(claim)
        claim.name = "ClaimButton"
        card.set_meta("item_id", item_id)
        card.set_meta("item_data", item.duplicate(true))
        card.add_child(_make_item_note(item))
        rows.add_child(card)
    _render_countdowns()

func _make_item_note(item: Dictionary) -> Label:
    var note := Label.new()
    note.text = "الرتبة المطلوبة: %d • الكمية لكل صرف: %d • إجمالي المخزون: %d" % [
        maxi(0, int(item.get("required_rank", 1)) - 1), int(item.get("quantity_per_claim", 0)),
        int(item.get("inventory_quantity", 0))
    ]
    note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    return note

func _collect(item_id: String) -> void:
    if bool(pending.get(item_id, false)):
        return
    pending[item_id] = true
    _render_countdowns()
    var err: Error = ApiClient.collect_medical_stockroom_item(item_id)
    if err != OK:
        pending.erase(item_id)
        status_label.text = "تعذر إرسال طلب الصرف: " + error_string(err)
        _render_countdowns()

func _render_countdowns() -> void:
    if not is_instance_valid(rows):
        return
    var now := int(Time.get_unix_time_from_system())
    for card in rows.get_children():
        var item_id := str(card.get_meta("item_id", ""))
        var item: Dictionary = card.get_meta("item_data", {})
        var line := card.get_child(0) as HBoxContainer
        var label := line.get_node_or_null("ItemLabel") as Label
        var claim := line.get_node_or_null("ClaimButton") as Button
        if not is_instance_valid(label) or not is_instance_valid(claim):
            continue
        var remaining := maxi(0, int(item.get("ready_at", 0)) - now)
        var pending_now := bool(pending.get(item_id, false))
        var unlocked := bool(item.get("unlocked", false))
        label.text = "%s • في حقيبتك: %d • %s" % [
            str(item.get("label", item_id)), int(item.get("inventory_quantity", 0)),
            "متاح" if unlocked and remaining == 0 else ("مقفل حسب الرتبة" if not unlocked else "الانتظار " + _format_time(remaining))
        ]
        claim.disabled = not unlocked or remaining > 0 or pending_now
        claim.text = "جارٍ الصرف..." if pending_now else ("صرف" if remaining == 0 else _format_time(remaining))

func _format_time(seconds: int) -> String:
    return "%02d:%02d" % [int(seconds / 60), seconds % 60]
