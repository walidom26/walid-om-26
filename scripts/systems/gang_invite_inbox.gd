extends CanvasLayer
## Global invite inbox: invitees can accept or decline without entering a gang HQ.
var _panel: PanelContainer
var _status: Label
var _invite_id: LineEdit


func _ready() -> void:
    layer = 40
    _build_ui()
    ApiClient.request_finished.connect(_on_api_result)


func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(root)

    var toggle := Button.new()
    toggle.text = "دعوات العصابات"
    toggle.anchor_left = 1.0
    toggle.anchor_right = 1.0
    toggle.offset_left = -174.0
    toggle.offset_right = -12.0
    toggle.offset_top = 12.0
    toggle.offset_bottom = 50.0
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.anchor_left = 1.0
    _panel.anchor_right = 1.0
    _panel.offset_left = -330.0
    _panel.offset_right = -12.0
    _panel.offset_top = 58.0
    _panel.offset_bottom = 300.0
    _panel.visible = false
    root.add_child(_panel)

    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    _panel.add_child(column)

    var heading := Label.new()
    heading.text = "دعوات الانضمام إلى العصابات"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(heading)

    _status = Label.new()
    _status.text = "اضغط تحديث لعرض الدعوات الواردة."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(_status)

    var invite_row := HBoxContainer.new()
    _invite_id = LineEdit.new()
    _invite_id.placeholder_text = "رقم الدعوة"
    _invite_id.custom_minimum_size.x = 100.0
    invite_row.add_child(_invite_id)

    var refresh := Button.new()
    refresh.text = "تحديث"
    refresh.pressed.connect(_refresh_invites)
    invite_row.add_child(refresh)

    var accept := Button.new()
    accept.text = "قبول"
    accept.pressed.connect(_accept_invite)
    invite_row.add_child(accept)

    var decline := Button.new()
    decline.text = "رفض"
    decline.pressed.connect(_decline_invite)
    invite_row.add_child(decline)
    column.add_child(invite_row)

    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func() -> void: _panel.visible = false)
    column.add_child(close)


func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _refresh_invites()


func _refresh_invites() -> void:
    if ApiClient.access_token.strip_edges().is_empty():
        _status.text = "سجّل الدخول أولاً لعرض الدعوات الواردة."
        return
    _status.text = "جارٍ تحميل الدعوات..."
    ApiClient.fetch_v80_gang_invites()


func _read_invite_id() -> int:
    var value := _invite_id.text.strip_edges()
    if not value.is_valid_int() or int(value) <= 0:
        _status.text = "أدخل رقم دعوة صحيحاً."
        return 0
    return int(value)


func _accept_invite() -> void:
    var invite_id := _read_invite_id()
    if invite_id > 0:
        ApiClient.accept_v80_gang_invite(invite_id)


func _decline_invite() -> void:
    var invite_id := _read_invite_id()
    if invite_id > 0:
        ApiClient.decline_v80_gang_invite(invite_id)


func _on_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if not operation.begins_with("v80_invite") and operation != "v80_invites":
        return
    if not success:
        _status.text = "تعذر تنفيذ طلب الدعوة: " + str(payload.get("detail", payload))
        return
    match operation:
        "v80_invites":
            var invites: Array = payload.get("invites", []) if payload.get("invites", []) is Array else []
            var lines: Array[String] = []
            for item in invites.slice(0, 10):
                lines.append("#%s | %s" % [str(item.get("id", "—")), str(item.get("gang_name", "عصابة"))])
            _status.text = "الدعوات الواردة: %s\n%s" % [str(invites.size()), "\n".join(lines)]
        "v80_invite_accept":
            _status.text = "تم قبول الدعوة والانضمام إلى العصابة."
            _refresh_invites()
        "v80_invite_decline":
            _status.text = "تم رفض الدعوة."
            _refresh_invites()
