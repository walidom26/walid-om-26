extends CanvasLayer
## V1 luxury in-world chat: compact mobile-first channel dock with faction identity styling.

const CHANNELS := [
    {"id":"general","label":"العام","icon":"🌐","color":"#EAF0F6"},
    {"id":"buy_sell","label":"التداول","icon":"🛒","color":"#F2C94C"},
    {"id":"faction","label":"الفصيل","icon":"🎖️","color":"#55A7FF"},
    {"id":"gang","label":"العصابة","icon":"💀","color":"#B22222"},
    {"id":"emergency","label":"الطوارئ","icon":"🚨","color":"#FF963D"},
    {"id":"staff","label":"الإدارة","icon":"⭐","color":"#B58BFF"},
    {"id":"private","label":"الخاص","icon":"✉️","color":"#A9B6C7"}
]
const FACTION_STYLE := {
    "police":{"label":"الشرطة","tag":"🚔","color":"#1E90FF"},
    "army":{"label":"الجيش","tag":"🪖","color":"#228B22"},
    "ems":{"label":"الإسعاف","tag":"⛑️","color":"#FF6F6F"},
    "gang":{"label":"عصابة","tag":"💀","color":"#B22222"},
    "republican_guard":{"label":"الحرس الجمهوري","tag":"🛡️","color":"#FFD700"},
    "civilian":{"label":"مدني","tag":"","color":"#F1F3F5"}
}

var _root: Control
var _panel: PanelContainer
var _messages: VBoxContainer
var _scroll: ScrollContainer
var _composer: LineEdit
var _recipient_input: LineEdit
var _status: Label
var _channel_title: Label
var _channel_buttons: Dictionary = {}
var _selected_channel := "general"
var _private_recipient := 0
var _is_open := false
var _refresh_timer: Timer
var _last_rendered_ids: Dictionary = {}

func _ready() -> void:
    layer = 46
    _build_ui()
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)
    if not ApiClient.world_chat_received.is_connected(_on_world_chat_received):
        ApiClient.world_chat_received.connect(_on_world_chat_received)
    _refresh_timer = Timer.new()
    _refresh_timer.wait_time = 5.0
    _refresh_timer.one_shot = false
    _refresh_timer.timeout.connect(_refresh_current_channel)
    add_child(_refresh_timer)

func open_chat() -> void:
    _set_open(true)

func _build_ui() -> void:
    _root = Control.new()
    _root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(_root)

    var launcher := Button.new()
    launcher.name = "ChatLauncher"
    launcher.text = "💬  الشات"
    launcher.custom_minimum_size = Vector2(142, 46)
    launcher.anchor_left = 1.0
    launcher.anchor_right = 1.0
    launcher.offset_left = -158
    launcher.offset_right = -12
    launcher.offset_top = 72
    launcher.offset_bottom = 118
    launcher.add_theme_color_override("font_color", Color("#F4F6F8"))
    launcher.add_theme_font_size_override("font_size", 15)
    launcher.add_theme_stylebox_override("normal", _button_style("#17232F", "#C8A85A"))
    launcher.add_theme_stylebox_override("hover", _button_style("#243647", "#E6C878"))
    launcher.pressed.connect(func(): _set_open(not _is_open))
    _root.add_child(launcher)

    _panel = PanelContainer.new()
    _panel.name = "LuxuryChatPanel"
    _panel.anchor_left = 0.04
    _panel.anchor_right = 0.96
    _panel.anchor_top = 0.12
    _panel.anchor_bottom = 0.86
    _panel.add_theme_stylebox_override("panel", _panel_style())
    _panel.visible = false
    _panel.mouse_filter = Control.MOUSE_FILTER_STOP
    _root.add_child(_panel)

    var outer := VBoxContainer.new()
    outer.add_theme_constant_override("separation", 7)
    outer.layout_direction = Control.LAYOUT_DIRECTION_RTL
    _panel.add_child(outer)

    var header := HBoxContainer.new()
    outer.add_child(header)
    var heading := Label.new()
    heading.text = "WISE CITY  •  مركز المحادثات"
    heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    heading.add_theme_color_override("font_color", Color("#E9D39A"))
    heading.add_theme_font_size_override("font_size", 17)
    header.add_child(heading)
    var close := Button.new()
    close.text = "✕"
    close.custom_minimum_size = Vector2(42, 34)
    close.pressed.connect(func(): _set_open(false))
    header.add_child(close)

    _channel_title = Label.new()
    _channel_title.add_theme_color_override("font_color", Color("#F4F6F8"))
    _channel_title.add_theme_font_size_override("font_size", 14)
    outer.add_child(_channel_title)

    var channel_grid := GridContainer.new()
    channel_grid.columns = 4
    channel_grid.add_theme_constant_override("h_separation", 5)
    channel_grid.add_theme_constant_override("v_separation", 5)
    outer.add_child(channel_grid)
    for item in CHANNELS:
        var channel_id := str(item.id)
        var tab := Button.new()
        tab.text = str(item.icon) + " " + str(item.label)
        tab.custom_minimum_size = Vector2(0, 34)
        tab.toggle_mode = true
        tab.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        tab.add_theme_font_size_override("font_size", 12)
        tab.pressed.connect(_select_channel.bind(channel_id))
        channel_grid.add_child(tab)
        _channel_buttons[channel_id] = tab

    var separator := HSeparator.new()
    outer.add_child(separator)

    _scroll = ScrollContainer.new()
    _scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    _scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    outer.add_child(_scroll)
    _messages = VBoxContainer.new()
    _messages.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _messages.add_theme_constant_override("separation", 6)
    _scroll.add_child(_messages)

    _status = Label.new()
    _status.text = "اختر قناة لبدء المحادثة."
    _status.add_theme_color_override("font_color", Color("#AAB6C2"))
    _status.add_theme_font_size_override("font_size", 11)
    outer.add_child(_status)

    var compose_row := HBoxContainer.new()
    outer.add_child(compose_row)
    _recipient_input = LineEdit.new()
    _recipient_input.placeholder_text = "رقم المستلم"
    _recipient_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _recipient_input.custom_minimum_size = Vector2(112, 40)
    _recipient_input.visible = false
    _recipient_input.text_changed.connect(_on_private_recipient_changed)
    compose_row.add_child(_recipient_input)
    _composer = LineEdit.new()
    _composer.placeholder_text = "اكتب رسالتك هنا..."
    _composer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _composer.custom_minimum_size = Vector2(0, 40)
    _composer.text_submitted.connect(_send_current_message)
    compose_row.add_child(_composer)
    var send := Button.new()
    send.text = "إرسال"
    send.custom_minimum_size = Vector2(76, 40)
    send.add_theme_stylebox_override("normal", _button_style("#80652E", "#E6C878"))
    send.pressed.connect(func(): _send_current_message(_composer.text))
    compose_row.add_child(send)

    _select_channel("general")

func _panel_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#0D1722", 0.97)
    style.border_color = Color("#B99A55", 0.9)
    style.set_border_width_all(1)
    style.set_corner_radius_all(14)
    style.set_content_margin_all(10)
    style.shadow_color = Color(0, 0, 0, 0.45)
    style.shadow_size = 12
    return style

func _button_style(fill: String, edge: String) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color(fill)
    style.border_color = Color(edge)
    style.set_border_width_all(1)
    style.set_corner_radius_all(8)
    style.set_content_margin_all(5)
    return style

func _set_open(value: bool) -> void:
    _is_open = value
    _panel.visible = value
    if value:
        _refresh_timer.start()
        _refresh_current_channel()
    else:
        _refresh_timer.stop()

func _select_channel(channel_id: String) -> void:
    _selected_channel = channel_id
    _recipient_input.visible = channel_id == "private"
    var meta := _channel_meta(channel_id)
    _channel_title.text = str(meta.label) + "  •  " + channel_id
    for key in _channel_buttons:
        var tab: Button = _channel_buttons[key]
        tab.button_pressed = false
        tab.add_theme_stylebox_override("normal", _button_style("#17232F", "#394B5B"))
    if _channel_buttons.has(channel_id):
        var active: Button = _channel_buttons[channel_id]
        active.button_pressed = true
        active.add_theme_stylebox_override("normal", _button_style("#26384A", str(meta.color)))
    _clear_messages()
    _status.text = "جارٍ تحميل الرسائل..."
    _refresh_current_channel()

func _channel_meta(channel_id: String) -> Dictionary:
    for item in CHANNELS:
        if str(item.id) == channel_id:
            return item
    return CHANNELS[0]

func _refresh_current_channel() -> void:
    if not _is_open and not _panel.visible:
        return
    var err: Error = ApiClient.fetch_chat(_selected_channel)
    if err != OK:
        _status.text = "تعذر الاتصال بخدمة المحادثات."

func _send_current_message(value: String) -> void:
    var clean := value.strip_edges()
    if clean.is_empty():
        return
    if clean.length() > 350:
        _status.text = "الحد الأقصى للرسالة 350 حرفاً."
        return
    if _selected_channel == "private" and _private_recipient <= 0:
        _status.text = "اختر مستلم الرسالة الخاصة من قائمة الأصدقاء أولاً."
        return
    var err: Error = RPChatService.submit_message(_selected_channel, clean, _private_recipient)
    if err != OK:
        _status.text = "تعذر إرسال الرسالة. تحقق من صلاحية القناة."
        return
    _composer.clear()
    _status.text = "جارٍ إرسال الرسالة والتحقق منها..."
    _composer.release_focus()

func set_private_recipient(account_id: int) -> void:
    _private_recipient = maxi(0, account_id)
    if is_instance_valid(_recipient_input):
        _recipient_input.text = str(_private_recipient) if _private_recipient > 0 else ""

func _on_private_recipient_changed(value: String) -> void:
    _private_recipient = int(value) if value.is_valid_int() else 0

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "chat_fetch":
        if not success:
            _status.text = str(payload.get("detail", "لا تملك صلاحية الوصول إلى هذه القناة."))
            return
        var items: Array = payload.get("items", [])
        if items.is_empty() and payload.has("messages") and payload.messages is Array:
            items = payload.messages
        _render_messages(items)
        _status.text = "متصل بالخادم  •  " + str(items.size()) + " رسالة"
    elif operation == "chat_send":
        if success:
            _status.text = "تم إرسال الرسالة."
            _refresh_current_channel()
        else:
            _status.text = str(payload.get("detail", "رفض الخادم الرسالة."))

func _on_world_chat_received(channel: String, account_id: int, message: String) -> void:
    if channel != _selected_channel or not _is_open:
        return
    _append_message({"sender_account_id":account_id,"sender_name":"لاعب " + str(account_id),"message":message,"channel":channel,"created_at":""})

func _render_messages(items: Array) -> void:
    _clear_messages()
    for item in items:
        if item is Dictionary:
            _append_message(item)
    call_deferred("_scroll_to_bottom")

func _clear_messages() -> void:
    for child in _messages.get_children():
        child.queue_free()
    _last_rendered_ids.clear()

func _append_message(item: Dictionary) -> void:
    var message_id := str(item.get("id", ""))
    if not message_id.is_empty() and _last_rendered_ids.has(message_id):
        return
    if not message_id.is_empty():
        _last_rendered_ids[message_id] = true
    var faction_id := str(item.get("faction_id", "civilian")).to_lower()
    var faction: Dictionary = FACTION_STYLE.get(faction_id, FACTION_STYLE.civilian)
    var is_admin := bool(item.get("is_admin", false))
    var gang_name := str(item.get("gang_name", ""))
    var sender_name := str(item.get("sender_name", "لاعب " + str(item.get("sender_account_id", 0))))
    var tag := "⭐ Admin" if is_admin else faction_tag + (" " + faction_name if not faction_tag.is_empty() else "")
    if not is_admin and rank > 0 and faction_id != "civilian":
        tag += "  •  رتبة " + str(rank)
    if not gang_name.is_empty():
        tag = "💀 " + gang_name
    var tint := Color("#B58BFF") if is_admin else Color(str(item.get("faction_color", faction.color)))
    var faction_tag := str(item.get("faction_tag", faction.tag))
    var faction_name := str(item.get("faction_name", faction.label))
    var rank := int(item.get("rank", 0))
    if _selected_channel == "buy_sell":
        tint = Color("#F2C94C")
    elif _selected_channel == "gang":
        tint = Color("#B22222")
    elif _selected_channel == "emergency":
        tint = Color("#FF963D")
    elif _selected_channel == "staff":
        tint = Color("#B58BFF")
    var card := PanelContainer.new()
    var card_style := StyleBoxFlat.new()
    card_style.bg_color = Color("#172431", 0.96)
    card_style.border_color = tint.darkened(0.35)
    card_style.border_width_left = 3
    card_style.set_corner_radius_all(7)
    card_style.set_content_margin_all(7)
    card.add_theme_stylebox_override("panel", card_style)
    _messages.add_child(card)
    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 3)
    card.add_child(body)
    var head := HBoxContainer.new()
    body.add_child(head)
    var identity := Label.new()
    identity.text = (tag + "  " if not tag.is_empty() else "") + sender_name
    identity.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    identity.add_theme_color_override("font_color", tint)
    identity.add_theme_font_size_override("font_size", 12)
    head.add_child(identity)
    var time_label := Label.new()
    time_label.text = str(item.get("time_label", ""))
    time_label.add_theme_color_override("font_color", Color("#8493A2"))
    time_label.add_theme_font_size_override("font_size", 10)
    head.add_child(time_label)
    var content := Label.new()
    content.text = str(item.get("message", ""))
    content.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    content.add_theme_color_override("font_color", Color("#E8EDF2"))
    content.add_theme_font_size_override("font_size", 13)
    body.add_child(content)

func _scroll_to_bottom() -> void:
    _scroll.scroll_vertical = int(_scroll.get_v_scroll_bar().max_value)
