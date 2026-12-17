extends Node
## Mobile quick-action dock. Visibility is a client hint; the server remains authoritative.
const GOLD := Color("#D4AF37")
const INK := Color("#0F141E")
const PANEL := Color("#151D2A")
const TEXT := Color("#F3F0E7")
const MUTED := Color("#AAB3C2")

const ACTIONS := {
    "civilian": [
        ["الإيموجي والرقصات والتحيات", "interactions"]
    ],
    "gang": [
        ["التفاعلات", "interactions"],
        ["دعوة للعصابة", "invite_gang"]
    ],
    "army": [
        ["طلب الوثائق", "documents"],
        ["التفاعلات", "interactions"],
        ["دعوة للفصيل", "invite_faction"]
    ],
    "police": [
        ["طلب الوثائق", "documents"],
        ["كلبشة", "cuff"],
        ["فك الكلبشة", "uncuff"],
        ["مخالفات", "fines"],
        ["سجن", "jail"],
        ["التفاعلات", "interactions"],
        ["دعوة للفصيل", "invite_faction"]
    ],
    "republican_guard": [
        ["طلب الوثائق", "documents"],
        ["كلبشة", "cuff"],
        ["فك الكلبشة", "uncuff"],
        ["مخالفات", "fines"],
        ["سجن", "jail"],
        ["التفاعلات", "interactions"],
        ["دعوة للفصيل", "invite_faction"]
    ],
    "ems": [
        ["التفاعلات", "interactions"],
        ["علاج", "medical_treat"],
        ["بيع دواء", "medical_sell_medicine"],
        ["بيع حبوب", "medical_sell_pills"],
        ["تفعيل الطوارئ", "medical_emergency"],
        ["إنعاش / إسعاف مصاب", "medical_revive"],
        ["دعوة للفصيل", "invite_faction"]
    ]
}

var _host: Node
var _root: Control
var _voice_button: Button
var _menu_button: Button
var _panel: PanelContainer
var _column: VBoxContainer
var _profile: Resource
var _last_voice_position := Vector2(-999.0, -999.0)
var _last_view_size := Vector2.ZERO

func configure(host: Node, root: Control, voice_button: Button) -> void:
    _host = host
    _root = root
    _voice_button = voice_button
    _build()
    if not PermissionManager.profile_changed.is_connected(_on_profile_changed):
        PermissionManager.profile_changed.connect(_on_profile_changed)
    _on_profile_changed(PermissionManager.profile)

func _build() -> void:
    _menu_button = Button.new()
    _menu_button.name = "QuickActionsButton"
    _menu_button.text = "⋮"
    _menu_button.tooltip_text = "الإجراءات المتاحة حسب الفصيل والرتبة"
    _menu_button.custom_minimum_size = Vector2(154, 48)
    _menu_button.add_theme_font_size_override("font_size", 25)
    _menu_button.add_theme_color_override("font_color", GOLD)
    _menu_button.add_theme_stylebox_override("normal", _button_style(false))
    _menu_button.add_theme_stylebox_override("hover", _button_style(true))
    _menu_button.add_theme_stylebox_override("pressed", _button_style(true))
    _menu_button.pressed.connect(_toggle)
    _root.add_child(_menu_button)

    _panel = PanelContainer.new()
    _panel.name = "QuickActionsGlassPanel"
    _panel.visible = false
    _panel.custom_minimum_size = Vector2(260, 0)
    _panel.add_theme_stylebox_override("panel", _panel_style())
    _root.add_child(_panel)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 10)
    margin.add_theme_constant_override("margin_right", 10)
    margin.add_theme_constant_override("margin_top", 10)
    margin.add_theme_constant_override("margin_bottom", 10)
    _panel.add_child(margin)
    var scroll := ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(260, 0)
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    margin.add_child(scroll)
    _column = VBoxContainer.new()
    _column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _column.add_theme_constant_override("separation", 7)
    scroll.add_child(_column)
    _layout_controls()

func _process(_delta: float) -> void:
    if not is_instance_valid(_menu_button) or not is_instance_valid(_voice_button) or not is_instance_valid(_root):
        return
    var current_voice_position := _voice_button.position
    var current_view_size := _root.get_viewport_rect().size
    if current_voice_position != _last_voice_position or current_view_size != _last_view_size:
        _last_voice_position = current_voice_position
        _last_view_size = current_view_size
        _layout_controls()

func _layout_controls() -> void:
    if not is_instance_valid(_menu_button) or not is_instance_valid(_voice_button):
        return
    var gap := 7.0
    _menu_button.position = Vector2(_voice_button.position.x, _voice_button.position.y - _menu_button.custom_minimum_size.y - gap)
    _menu_button.size = _menu_button.custom_minimum_size
    var view := _root.get_viewport_rect().size
    var panel_width := minf(300.0, maxf(220.0, view.x - 24.0))
    var available_height := maxf(120.0, _menu_button.position.y - 20.0)
    var panel_height := minf(420.0, minf(view.y * 0.58, available_height))
    _panel.position = Vector2(clampf(_menu_button.position.x + _menu_button.size.x - panel_width, 12.0, maxf(12.0, view.x - panel_width - 12.0)), maxf(12.0, _menu_button.position.y - panel_height - 8.0))
    _panel.size = Vector2(panel_width, panel_height)

func _on_profile_changed(profile: Resource) -> void:
    _profile = profile
    _rebuild_actions()

func _rebuild_actions() -> void:
    if not is_instance_valid(_column):
        return
    for child in _column.get_children():
        child.queue_free()
    var faction := str(_profile.get("faction_id")).to_lower() if _profile != null else "civilian"
    if faction in ["medics", "medical", "ems", "medic"]:
        faction = "ems"
    elif faction in ["military", "army"]:
        faction = "army"
    elif faction in ["gangs"]:
        faction = "gang"
    elif not ACTIONS.has(faction):
        faction = "civilian"
    ## Stored rank 11..14 maps to the public ranks 10..13.
    var rank := int(_profile.get("rank")) if _profile != null else 0
    var heading := Label.new()
    heading.text = "الإجراءات السريعة"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_color_override("font_color", GOLD)
    heading.add_theme_font_size_override("font_size", 17)
    _column.add_child(heading)
    for item in ACTIONS[faction]:
        var action_key := str(item[1])
        if action_key in ["invite_faction", "invite_gang"] and rank < 11:
            continue
        if action_key == "documents" and rank < 2:
            continue
        if action_key in ["cuff", "uncuff"] and rank < 2:
            continue
        if action_key in ["fines", "jail"] and rank < 3:
            continue
        var button := Button.new()
        button.text = str(item[0])
        button.custom_minimum_size = Vector2(0, 44)
        button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        button.add_theme_color_override("font_color", TEXT)
        button.add_theme_stylebox_override("normal", _button_style(false))
        button.add_theme_stylebox_override("hover", _button_style(true))
        button.add_theme_stylebox_override("pressed", _button_style(true))
        button.pressed.connect(_dispatch.bind(action_key))
        _column.add_child(button)
    var close := Button.new()
    close.text = "إغلاق"
    close.custom_minimum_size.y = 40
    close.add_theme_color_override("font_color", MUTED)
    close.pressed.connect(func(): _panel.hide())
    _column.add_child(close)

func _dispatch(action_key: String) -> void:
    _panel.hide()
    if is_instance_valid(_host) and _host.has_method("_on_quick_action_requested"):
        _host.call("_on_quick_action_requested", action_key)

func _toggle() -> void:
    if not is_instance_valid(_panel):
        return
    _panel.visible = not _panel.visible
    if _panel.visible:
        _layout_controls()
        if not ApiClient.access_token.is_empty():
            ApiClient.fetch_rp_pending_documents()
            ApiClient.fetch_rp_pending_faction_invites()
            ApiClient.fetch_rp_pending_medical_sales()

func _button_style(hovered: bool) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#202B3A") if hovered else PANEL
    style.border_color = GOLD if hovered else Color(0.48, 0.39, 0.20, 0.9)
    style.set_border_width_all(1)
    style.set_corner_radius_all(10)
    style.content_margin_left = 10
    style.content_margin_right = 10
    style.content_margin_top = 7
    style.content_margin_bottom = 7
    return style

func _panel_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color(0.059, 0.078, 0.118, 0.96)
    style.border_color = GOLD
    style.set_border_width_all(1)
    style.set_corner_radius_all(14)
    style.shadow_color = Color(0, 0, 0, 0.35)
    style.shadow_size = 8
    return style
