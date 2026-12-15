extends CanvasLayer
## V67: authenticated radio selector and press-and-hold transmit control.

var _panel: PanelContainer
var _status: Label
var _channels_box: VBoxContainer
var _talk_button: Button
var _selected_channel := ""
var _channel_labels: Dictionary = {}

func _ready() -> void:
    layer = 34
    _build_ui()
    if not ApiClient.request_finished.is_connected(_on_api_request_finished):
        ApiClient.request_finished.connect(_on_api_request_finished)
    if not VoiceInterviewSystem.radio_state_changed.is_connected(_on_radio_state_changed):
        VoiceInterviewSystem.radio_state_changed.connect(_on_radio_state_changed)

func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(root)

    var open_button := Button.new()
    open_button.text = "📻 اللاسلكي"
    open_button.custom_minimum_size = Vector2(142, 48)
    open_button.anchor_left = 1.0
    open_button.anchor_right = 1.0
    open_button.offset_left = -158
    open_button.offset_right = -12
    open_button.offset_top = 18
    open_button.offset_bottom = 66
    open_button.pressed.connect(_toggle_panel)
    root.add_child(open_button)

    _panel = PanelContainer.new()
    _panel.anchor_left = 1.0
    _panel.anchor_right = 1.0
    _panel.offset_left = -292
    _panel.offset_right = -12
    _panel.offset_top = 74
    _panel.offset_bottom = 390
    _panel.visible = false
    root.add_child(_panel)

    var content := VBoxContainer.new()
    content.add_theme_constant_override("separation", 8)
    _panel.add_child(content)

    var heading := Label.new()
    heading.text = "قنوات الاتصال اللاسلكي"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    content.add_child(heading)

    _status = Label.new()
    _status.text = "تظهر هنا قناة فصيلك أو عصابتك فقط حسب عضويتك."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    content.add_child(_status)

    var refresh_button := Button.new()
    refresh_button.text = "تحديث القنوات"
    refresh_button.pressed.connect(func(): ApiClient.fetch_radio_channels())
    content.add_child(refresh_button)

    var scroll := ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(250, 116)
    content.add_child(scroll)
    _channels_box = VBoxContainer.new()
    _channels_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(_channels_box)

    _talk_button = Button.new()
    _talk_button.text = "اضغط مطولاً للإرسال"
    _talk_button.custom_minimum_size = Vector2(0, 58)
    _talk_button.button_down.connect(_on_talk_pressed)
    _talk_button.button_up.connect(_on_talk_released)
    content.add_child(_talk_button)

    var leave_button := Button.new()
    leave_button.text = "قطع اتصال اللاسلكي"
    leave_button.pressed.connect(func():
        VoiceInterviewSystem.leave_radio()
        _selected_channel = ""
    )
    content.add_child(leave_button)

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _status.text = "جارٍ جلب القنوات المسموح بها..."
        ApiClient.fetch_radio_channels()

func _on_api_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "radio_channels":
        if not success:
            _status.text = str(payload.get("detail", "تعذر تحميل قنوات اللاسلكي."))
            return
        _render_channels(payload.get("channels", []))
        if not bool(payload.get("voice_ready", false)):
            _status.text = "القنوات معرفة، لكن خادم LiveKit غير مهيأ بعد."
    elif operation == "radio_token" and not success:
        _status.text = str(payload.get("detail", "تعذر الاتصال بالتردد."))

func _render_channels(channels: Array) -> void:
    for child in _channels_box.get_children():
        child.queue_free()
    _channel_labels.clear()
    if channels.is_empty():
        _status.text = "لا توجد قناة متاحة. يجب أن تكون عضواً مقبولاً في فصيل أو عضواً نشطاً في عصابة."
        return
    for item in channels:
        if not item is Dictionary or not bool(item.get("available", false)):
            continue
        var channel_id := str(item.get("id", ""))
        if channel_id.is_empty():
            continue
        var channel_button := Button.new()
        channel_button.text = str(item.get("label", channel_id))
        channel_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        channel_button.pressed.connect(_select_channel.bind(channel_id, channel_button.text))
        _channels_box.add_child(channel_button)
        _channel_labels[channel_id] = channel_button
    if _channels_box.get_child_count() == 0:
        _status.text = "لا توجد قنوات لاسلكية مفعّلة لحسابك."

func _select_channel(channel_id: String, label_text: String) -> void:
    _selected_channel = channel_id
    _status.text = "جارٍ الاتصال: " + label_text
    VoiceInterviewSystem.connect_radio_channel(channel_id)

func _on_talk_pressed() -> void:
    if _selected_channel.is_empty():
        _status.text = "اختر قناة لاسلكية أولاً."
        return
    _talk_button.modulate = Color(1.0, 0.82, 0.1)
    VoiceInterviewSystem.set_radio_push_to_talk(true)

func _on_talk_released() -> void:
    _talk_button.modulate = Color.WHITE
    VoiceInterviewSystem.set_radio_push_to_talk(false)

func _on_radio_state_changed(state: String, message: String) -> void:
    _status.text = message
    match state:
        "connecting":
            _talk_button.disabled = true
            _talk_button.modulate = Color.WHITE
        "connected":
            _talk_button.disabled = false
            _talk_button.modulate = Color.WHITE
        "talking":
            _talk_button.disabled = false
            _talk_button.modulate = Color(1.0, 0.82, 0.1)
        "permission", "error", "unavailable", "disconnected":
            _talk_button.disabled = false
            _talk_button.modulate = Color.WHITE
