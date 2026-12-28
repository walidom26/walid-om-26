
extends Node
## Premium independent mobile action button; the server remains authoritative.
const GOLD := Color("#D4AF37")
const INK := Color("#0F141E")
const PANEL := Color("#151D2A")
const TEXT := Color("#F3F0E7")
const MUTED := Color("#AAB3C2")

# Each entry has a dedicated pictogram and label. Rank values are stored ranks:
# public ranks 1..13 map to stored ranks 2..14.
const ACTIONS := {
    "civilian": [
        ["✦", "التفاعلات", "interactions", 0]
    ],
    "gang": [
        ["✦", "التفاعلات", "interactions", 0],
        ["👊", "تهديد", "gang_threat", 0],
        ["♟＋", "دعوة للعصابة", "invite_gang", 10]
    ],
    "army": [
        ["▣", "طلب الوثائق", "documents", 2],
        ["✦", "التفاعلات", "interactions", 0],
        ["♟＋", "دعوة للفصيل", "invite_faction", 11]
    ],
    "police": [
        ["▣", "طلب الوثائق", "documents", 2],
        ["🔗", "تقييد", "cuff", 2],
        ["🔓", "فك القيود", "uncuff", 2],
        ["⚖", "المخالفات", "fines", 3],
        ["🚨", "البلاغات", "dispatch", 2],
        ["▥", "السجن", "jail", 3],
        ["✦", "التفاعلات", "interactions", 0],
        ["♟＋", "دعوة للفصيل", "invite_faction", 11]
    ],
    "republican_guard": [
        ["▣", "طلب الوثائق", "documents", 2],
        ["🔗", "تقييد", "cuff", 2],
        ["⛓", "فك القيود", "uncuff", 2],
        ["⚖", "المخالفات", "fines", 3],
        ["▤", "السجن", "jail", 3],
        ["🚨", "بلاغات الحماية", "dispatch", 2],
        ["✦", "التفاعلات", "interactions", 0],
        ["♟＋", "دعوة للفصيل", "invite_faction", 11]
    ],
    "ems": [
        ["✦", "التفاعلات", "interactions", 0],
        ["✚", "العلاج", "medical_treat", 2],
        ["✚", "الإنعاش", "medical_revive", 5],
        ["🚨", "بلاغات الإسعاف", "dispatch", 5],
        ["▰", "بيع الدواء", "medical_sell_medicine", 4],
        ["▥", "بيع الحبوب", "medical_sell_pills", 4],
        ["💊", "بيع المسكنات", "medical_sell_painkiller", 4],
        ["🩸", "عرض كيس دم", "medical_sell_blood", 0],
        ["♟＋", "دعوة للفصيل الطبي", "invite_faction", 11]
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
    _menu_button.custom_minimum_size = Vector2(48, 48)
    _menu_button.add_theme_font_size_override("font_size", 30)
    _menu_button.add_theme_color_override("font_color", GOLD)
    _menu_button.add_theme_stylebox_override("normal", _circle_style(false))
    _menu_button.add_theme_stylebox_override("hover", _circle_style(true))
    _menu_button.add_theme_stylebox_override("pressed", _circle_style(true))
    _menu_button.pressed.connect(_toggle)
    _root.add_child(_menu_button)

    _panel = PanelContainer.new()
    _panel.name = "QuickActionsGlassPanel"
    _panel.layout_direction = Control.LAYOUT_DIRECTION_RTL
    _panel.visible = false
    _panel.custom_minimum_size = Vector2(270, 0)
    _panel.add_theme_stylebox_override("panel", _panel_style())
    _root.add_child(_panel)

    var margin := MarginContainer.new()
    for key in ["margin_left", "margin_right", "margin_top", "margin_bottom"]:
        margin.add_theme_constant_override(key, 12)
    _panel.add_child(margin)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    margin.add_child(scroll)
    _column = VBoxContainer.new()
    _column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    _column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _column.add_theme_constant_override("separation", 8)
    scroll.add_child(_column)
    _layout_controls()

func _process(_delta: float) -> void:
    if not is_instance_valid(_menu_button) or not is_instance_valid(_voice_button) or not is_instance_valid(_root):
        return
    var voice_position := _voice_button.position
    var view_size := _root.get_viewport_rect().size
    if voice_position != _last_voice_position or view_size != _last_view_size:
        _last_voice_position = voice_position
        _last_view_size = view_size
        _layout_controls()

func _layout_controls() -> void:
    if not is_instance_valid(_menu_button) or not is_instance_valid(_voice_button):
        return
    var view := _root.get_viewport_rect().size
    # A separate circular button directly beside the push-to-talk control.
    _menu_button.position = Vector2(maxf(8.0, _voice_button.position.x - 41.0), maxf(8.0, _voice_button.position.y - 60.0))
    _menu_button.size = Vector2(48, 48)
    var panel_width := minf(310.0, maxf(230.0, view.x - 24.0))
    var available_height := maxf(120.0, _menu_button.position.y - 16.0)
    var panel_height := minf(430.0, minf(view.y * 0.62, available_height))
    _panel.position = Vector2(clampf(_menu_button.position.x + 48.0 - panel_width, 12.0, maxf(12.0, view.x - panel_width - 12.0)), maxf(12.0, _menu_button.position.y - panel_height - 10.0))
    _panel.size = Vector2(panel_width, panel_height)

func _input(event: InputEvent) -> void:
    if not is_instance_valid(_panel) or not _panel.visible:
        return
    var point := Vector2.ZERO
    var pressed := false
    if event is InputEventScreenTouch and event.pressed:
        point = event.position
        pressed = true
    elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
        point = event.position
        pressed = true
    if pressed and not _panel.get_global_rect().has_point(point) and not _menu_button.get_global_rect().has_point(point):
        _panel.hide()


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
    var rank := int(_profile.get("rank")) if _profile != null else 0

    var heading := Label.new()
    heading.text = "مركز الإجراءات"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_color_override("font_color", GOLD)
    heading.add_theme_font_size_override("font_size", 18)
    _column.add_child(heading)
    var subtitle := Label.new()
    subtitle.text = "الأوامر المتاحة لصلاحياتك"
    subtitle.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    subtitle.add_theme_color_override("font_color", MUTED)
    subtitle.add_theme_font_size_override("font_size", 11)
    _column.add_child(subtitle)

    var grid := GridContainer.new()
    grid.columns = 2
    grid.layout_direction = Control.LAYOUT_DIRECTION_RTL
    grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    grid.add_theme_constant_override("h_separation", 8)
    grid.add_theme_constant_override("v_separation", 8)
    _column.add_child(grid)
    for item in ACTIONS[faction]:
        var min_rank := int(item[3])
        var action_key := str(item[2])
        if rank < min_rank:
            continue
        # Blood-bag sales are a starter EMS responsibility (public ranks 0–1 only).
        if action_key == "medical_sell_blood" and rank > 1:
            continue
        var button := Button.new()
        button.text = str(item[0]) + "\n" + str(item[1])
        button.alignment = HORIZONTAL_ALIGNMENT_CENTER
        button.custom_minimum_size = Vector2(112, 68)
        button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        button.add_theme_font_size_override("font_size", 14)
        button.add_theme_color_override("font_color", TEXT)
        button.add_theme_stylebox_override("normal", _action_style(false))
        button.add_theme_stylebox_override("hover", _action_style(true))
        button.add_theme_stylebox_override("pressed", _action_style(true))
        button.pressed.connect(_dispatch.bind(action_key))
        grid.add_child(button)

    var close := Button.new()
    close.text = "إغلاق"
    close.custom_minimum_size.y = 40
    close.add_theme_color_override("font_color", MUTED)
    close.add_theme_stylebox_override("normal", _button_style(false))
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
            ApiClient.fetch_rp_pending_gang_invites()

func _circle_style(hovered: bool) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#263246") if hovered else Color("#111A28")
    style.border_color = GOLD
    style.set_border_width_all(2)
    style.set_corner_radius_all(30)
    style.content_margin_left = 4
    style.content_margin_right = 4
    style.content_margin_top = 4
    style.content_margin_bottom = 4
    return style

func _action_style(hovered: bool) -> StyleBoxFlat:
    var style := _button_style(hovered)
    style.set_corner_radius_all(12)
    style.content_margin_top = 8
    style.content_margin_bottom = 8
    return style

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
    style.bg_color = Color(0.059, 0.078, 0.118, 0.97)
    style.border_color = GOLD
    style.set_border_width_all(1)
    style.set_corner_radius_all(16)
    style.shadow_color = Color(0, 0, 0, 0.45)
    style.shadow_size = 12
    return style