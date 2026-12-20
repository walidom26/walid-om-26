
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
var _feed_hide_timer: Timer
var _notice_panel: PanelContainer
var _notice_label: Label
var _notice_timer: Timer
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
    _select_channel("general")
    _refresh_timer.start()

func open_chat() -> void:
    _set_open(true)

func _build_ui() -> void:
    _root = Control.new()
    _root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(_root)

    # Persistent, tiny launcher keeps the feed reachable after its messages fade.
    var launcher := Button.new()
    launcher.name = "ChatHudLauncher"
    launcher.text = "💬"
    launcher.tooltip_text = "فتح المحادثة"
    launcher.anchor_left = 0.405
    launcher.anchor_right = 0.49
    launcher.custom_minimum_size = Vector2(32, 28)
    launcher.anchor_top = 0.065
    launcher.anchor_bottom = 0.105
    launcher.add_theme_font_size_override("font_size", 14)
    launcher.add_theme_stylebox_override("normal", _launcher_style())
    launcher.pressed.connect(func(): _set_open(not _is_open))
    _root.add_child(launcher)

    # Compact top HUD feed, not a full-screen chat dashboard.
    _panel = PanelContainer.new()
    _panel.name = "TopChatFeed"
    _panel.anchor_left = 0.015
    _panel.anchor_right = 0.49
    _panel.anchor_top = 0.105
    _panel.anchor_bottom = 0.44
    _panel.add_theme_stylebox_override("panel", _feed_style())
    _panel.visible = false
    _panel.mouse_filter = Control.MOUSE_FILTER_STOP
    _root.add_child(_panel)

    var outer := VBoxContainer.new()
    outer.add_theme_constant_override("separation", 3)
    outer.layout_direction = Control.LAYOUT_DIRECTION_RTL
    _panel.add_child(outer)

    var header := HBoxContainer.new()
    outer.add_child(header)
    var heading := Label.new()
    heading.text = "المحادثة"
    heading.add_theme_color_override("font_color", Color("#E8D7A8"))
    heading.add_theme_font_size_override("font_size", 12)
    heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    header.add_child(heading)
    var expand := Button.new()
    expand.text = "⌄"
    expand.tooltip_text = "القنوات والكتابة"
    expand.custom_minimum_size = Vector2(30, 24)
    expand.pressed.connect(func(): _set_open(not _is_open))
    header.add_child(expand)

    var channel_row := HBoxContainer.new()
    channel_row.name = "CompactChannelTabs"
    channel_row.visible = false
    channel_row.add_theme_constant_override("separation", 3)
    outer.add_child(channel_row)
    for item in CHANNELS:
        var channel_id := str(item.id)
        var tab := Button.new()
        tab.text = str(item.icon)
        tab.tooltip_text = str(item.label)
        tab.custom_minimum_size = Vector2(27, 24)
        tab.toggle_mode = true
        tab.add_theme_font_size_override("font_size", 12)
        tab.pressed.connect(_select_channel.bind(channel_id))
        channel_row.add_child(tab)
        _channel_buttons[channel_id] = tab

    _channel_title = Label.new()
    _channel_title.add_theme_color_override("font_color", Color("#AEBBC8"))
    _channel_title.add_theme_font_size_override("font_size", 10)
    outer.add_child(_channel_title)

    _scroll = ScrollContainer.new()
    _scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    _scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    outer.add_child(_scroll)
    _messages = VBoxContainer.new()
    _messages.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _messages.add_theme_constant_override("separation", 2)
    _scroll.add_child(_messages)

    _status = Label.new()
    _status.text = ""
    _status.visible = false
    _status.add_theme_color_override("font_color", Color("#9BA9B6"))
    _status.add_theme_font_size_override("font_size", 9)
    outer.add_child(_status)

    var compose_row := HBoxContainer.new()
    compose_row.name = "CompactComposer"
    compose_row.visible = false
    outer.add_child(compose_row)
    _recipient_input = LineEdit.new()
    _recipient_input.placeholder_text = "ID"
    _recipient_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _recipient_input.custom_minimum_size = Vector2(52, 30)
    _recipient_input.visible = false
    _recipient_input.text_changed.connect(_on_private_recipient_changed)
    compose_row.add_child(_recipient_input)
    _composer = LineEdit.new()
    _composer.placeholder_text = "اكتب رسالة..."
    _composer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _composer.custom_minimum_size = Vector2(0, 30)
    _composer.add_theme_font_size_override("font_size", 12)
    _composer.text_submitted.connect(_send_current_message)
    compose_row.add_child(_composer)
    var send := Button.new()
    send.text = "➤"
    send.custom_minimum_size = Vector2(34, 30)
    send.pressed.connect(func(): _send_current_message(_composer.text))
    compose_row.add_child(send)

    _notice_panel = PanelContainer.new()
    _notice_panel.name = "TopActionNotice"
    _notice_panel.anchor_left = 0.22
    _notice_panel.anchor_right = 0.78
    _notice_panel.anchor_top = 0.025
    _notice_panel.anchor_bottom = 0.105
    _notice_panel.add_theme_stylebox_override("panel", _notice_style())
    _notice_panel.visible = false
    _root.add_child(_notice_panel)
    _notice_label = Label.new()
    _notice_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _notice_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    _notice_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _notice_label.add_theme_color_override("font_color", Color("#F5F1E8"))
    _notice_label.add_theme_font_size_override("font_size", 12)
    _notice_panel.add_child(_notice_label)

    _notice_timer = Timer.new()
    _notice_timer.one_shot = true
    _notice_timer.wait_time = 5.0
    _notice_timer.timeout.connect(func():
        if is_instance_valid(_notice_panel):
            _notice_panel.visible = false
    )
    add_child(_notice_timer)

    _feed_hide_timer = Timer.new()
    _feed_hide_timer.one_shot = true
    _feed_hide_timer.wait_time = 11.0
    _feed_hide_timer.timeout.connect(func():
        if not _is_open:
            _panel.visible = false
    )
    add_child(_feed_hide_timer)

func _launcher_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#0D1722", 0.72)
    style.border_color = Color("#B99A55", 0.55)
    style.set_border_width_all(1)
    style.set_corner_radius_all(6)
    style.set_content_margin_all(2)
    return style

func _feed_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#07111D", 0.56)
    style.border_color = Color("#B99A55", 0.32)
    style.set_border_width_all(1)
    style.set_corner_radius_all(7)
    style.set_content_margin_all(5)
    return style

func _notice_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#101B28", 0.92)
    style.border_color = Color("#C8A85A", 0.85)
    style.set_border_width_all(1)
    style.set_corner_radius_all(8)
    style.set_content_margin_all(7)
    return style

func show_system_notice(source: String, title: String, reason: String, duration_seconds: int = 0) -> void:
    if not is_instance_valid(_notice_panel):
        return
    var detail := title
    if not reason.strip_edges().is_empty():
        detail += "  •  " + reason.strip_edges()
    if duration_seconds > 0:
        detail += "  •  المدة: " + str(duration_seconds) + " ثانية"
    _notice_label.text = source + "  |  " + detail
    _notice_panel.visible = true
    _notice_timer.start()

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
    _panel.visible = value or not _messages.get_children().is_empty()
    var compose := _panel.find_child("CompactComposer", true, false) as Control
    if is_instance_valid(compose):
        compose.visible = value
    var tabs := _panel.find_child("CompactChannelTabs", true, false) as Control
    if is_instance_valid(tabs):
        tabs.visible = value
    _status.visible = value
    if value:
        _feed_hide_timer.stop()
        _refresh_timer.start()
        _refresh_current_channel()
        _composer.grab_focus()
    else:
        _refresh_timer.stop()
        _feed_hide_timer.start()

func _select_channel(channel_id: String) -> void:
    _selected_channel = channel_id
    _recipient_input.visible = channel_id == "private"
    var meta := _channel_meta(channel_id)
    _channel_title.text = str(meta.label)
    for key in _channel_buttons:
        var tab: Button = _channel_buttons[key]
        tab.button_pressed = false
        tab.add_theme_stylebox_override("normal", _button_style("#17232F", "#394B5B"))
    if _channel_buttons.has(channel_id):
        var active: Button = _channel_buttons[channel_id]
        active.button_pressed = true
        active.add_theme_stylebox_override("normal", _button_style("#26384A", str(meta.color)))
    _clear_messages()
    _status.text = ""
    _panel.visible = true
    _feed_hide_timer.stop()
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

func _on_world_chat_received(channel: String, account_id: int, message: String, sender_name: String) -> void:
    if channel != _selected_channel:
        return
    _append_message({"sender_account_id":account_id,"sender_name":sender_name if not sender_name.is_empty() else "لاعب " + str(account_id),"message":message,"channel":channel,"created_at":""})

func _render_messages(items: Array) -> void:
    _clear_messages()
    for item in items:
        if item is Dictionary:
            _append_message(item)
    if items.is_empty() and not _is_open:
        _panel.visible = false
        _feed_hide_timer.stop()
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
    var faction_tag := str(item.get("faction_tag", faction.tag))
    var faction_name := str(item.get("faction_name", faction.label))
    var rank := int(item.get("rank", 0))
    var tag := "⭐ Admin" if is_admin else faction_tag + (" " + faction_name if not faction_tag.is_empty() else "")
    if not is_admin and rank > 0 and faction_id != "civilian":
        tag += "  •  رتبة " + str(rank)
    if not gang_name.is_empty():
        tag = "💀 " + gang_name
    var tint := Color("#B58BFF") if is_admin else Color(str(item.get("faction_color", faction.color)))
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
    card_style.bg_color = Color("#0B1520", 0.28)
    card_style.border_color = tint.darkened(0.35)
    card_style.border_width_left = 3
    card_style.set_corner_radius_all(3)
    card_style.set_content_margin_all(3)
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
    identity.add_theme_font_size_override("font_size", 10)
    head.add_child(identity)
    var time_label := Label.new()
    time_label.text = str(item.get("time_label", ""))
    time_label.add_theme_color_override("font_color", Color("#8493A2"))
    time_label.add_theme_font_size_override("font_size", 9)
    head.add_child(time_label)
    var content := Label.new()
    content.text = str(item.get("message", ""))
    content.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    content.add_theme_color_override("font_color", Color("#E8EDF2"))
    content.add_theme_font_size_override("font_size", 10)
    body.add_child(content)
    while _messages.get_child_count() > 3:
        _messages.get_child(0).queue_free()
    _panel.visible = true
    if not _is_open:
        _feed_hide_timer.start()

func _scroll_to_bottom() -> void:
    _scroll.scroll_vertical = int(_scroll.get_v_scroll_bar().max_value)