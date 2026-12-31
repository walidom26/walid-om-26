extends RefCounted
## Shared WISE CITY RP visual identity for every in-game board and touch panel.
## Faction accents are semantic; server permissions and gameplay data are untouched.

const INK := Color("#0B111B")
const SURFACE := Color("#121B29")
const SURFACE_RAISED := Color("#1A2738")
const TEXT := Color("#F2F5F9")
const MUTED := Color("#AAB7C8")
const GOLD := Color("#D4AF37")

static func faction_accent(faction_id: String) -> Color:
    match faction_id.strip_edges().to_lower():
        "police", "شرطة": return Color("#438BFF")
        "army", "جيش": return Color("#59A875")
        "republican_guard", "guard", "الحرس الجمهوري": return Color("#D4AF37")
        "ems", "medical", "الإسعاف", "الطب": return Color("#EF6672")
        "gang", "عصابة", "العصابات": return Color("#E58A3A")
        "admin", "administrator", "إدارة": return Color("#A78BFA")
        "civilian", "citizen", "مواطن": return Color("#E7EDF5")
        _: return GOLD

static func apply(root: Node, faction_id: String = "", add_brand_header: bool = false) -> void:
    if not is_instance_valid(root):
        return
    var resolved := faction_id.strip_edges()
    if resolved.is_empty():
        resolved = _detect_faction(root)
    if not resolved.is_empty():
        root.set_meta("wise_city_faction_id", resolved)
    var accent := faction_accent(resolved)
    var controls: Array[Control] = []
    if root is Control:
        controls.append(root as Control)
    for node in root.find_children("*", "Control", true, false):
        controls.append(node as Control)
    for control in controls:
        if control is PanelContainer or control is Panel:
            control.add_theme_stylebox_override("panel", _panel_style(SURFACE, accent))
        elif control is Button:
            _style_button(control as Button, accent)
        elif control is LineEdit or control is TextEdit or control is SpinBox or control is OptionButton:
            _style_input(control, accent)
        elif control is ProgressBar:
            _style_progress(control as ProgressBar, accent)
        elif control is TabBar:
            _style_tab_bar(control as TabBar, accent)
        elif control is ItemList:
            _style_item_list(control as ItemList, accent)
        elif control is Tree:
            _style_tree(control as Tree, accent)
        elif control is RichTextLabel:
            control.add_theme_color_override("default_color", TEXT)
            control.add_theme_color_override("font_selected_color", Color.WHITE)
            control.add_theme_stylebox_override("normal", _panel_style(Color("#0D1521"), accent.darkened(0.62)))
        elif control is HSlider or control is VSlider:
            _style_slider(control, accent)
        elif control is ScrollBar:
            _style_scrollbar(control as ScrollBar, accent)
        elif control is CheckBox or control is CheckButton:
            control.add_theme_color_override("font_color", TEXT)
            control.add_theme_color_override("font_hover_color", Color.WHITE)
            control.add_theme_color_override("font_pressed_color", accent)
            control.add_theme_color_override("font_disabled_color", MUTED.darkened(0.35))
        elif control is HSeparator:
            control.add_theme_color_override("separator", accent.darkened(0.35))
        elif control is VBoxContainer or control is HBoxContainer:
            control.add_theme_constant_override("separation", maxi(6, control.get_theme_constant("separation")))
        elif control is Label:
            var label := control as Label
            var label_key := label.name.to_lower()
            var is_heading := label.text.to_upper().contains("WISE CITY") or label_key.contains("title") or label_key.contains("heading") or label_key.contains("header")
            if not label.has_theme_color_override("font_color"):
                label.add_theme_color_override("font_color", accent if is_heading else TEXT)
            if is_heading:
                label.add_theme_font_size_override("font_size", maxi(17, label.get_theme_font_size("font_size")))
                label.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.55))
                label.add_theme_constant_override("shadow_offset_x", 1)
                label.add_theme_constant_override("shadow_offset_y", 2)
    if add_brand_header:
        _apply_brand_header(root, accent, resolved)

static func _apply_brand_header(root: Node, accent: Color, faction_id: String) -> void:
    var columns := root.find_children("*", "VBoxContainer", true, false)
    var column: VBoxContainer
    if root is VBoxContainer:
        column = root as VBoxContainer
    elif not columns.is_empty():
        column = columns[0] as VBoxContainer
    else:
        return
    var brand := column.get_node_or_null("WiseCityBrandBar") as PanelContainer
    if brand == null:
        brand = PanelContainer.new()
        brand.name = "WiseCityBrandBar"
        brand.custom_minimum_size.y = 30
        brand.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        column.add_child(brand)
        column.move_child(brand, 0)
    brand.add_theme_stylebox_override("panel", _panel_style(accent.darkened(0.78), accent.darkened(0.18)))
    var label := brand.get_node_or_null("WiseCityBrandLabel") as Label
    if label == null:
        label = Label.new()
        label.name = "WiseCityBrandLabel"
        label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        label.add_theme_font_size_override("font_size", 11)
        brand.add_child(label)
    var faction_title := "مركز المدينة"
    match faction_id.strip_edges().to_lower():
        "police", "شرطة": faction_title = "🚔 الشرطة"
        "army", "جيش": faction_title = "🪖 الجيش"
        "republican_guard", "guard", "الحرس الجمهوري": faction_title = "🛡️ الحرس الجمهوري"
        "ems", "medical", "الإسعاف", "الطب": faction_title = "⛑️ الطب والإسعاف"
        "gang", "عصابة", "العصابات": faction_title = "💀 العصابات"
        "admin", "administrator", "إدارة": faction_title = "👑 الإدارة"
        "civilian", "citizen", "مواطن": faction_title = "👤 المواطنين"
    label.text = "WISE CITY RP   •   مدينة الحكمة   |   " + faction_title
    label.add_theme_color_override("font_color", accent)

static func _detect_faction(root: Node) -> String:
    var haystack := str(root.name).to_lower()
    var labels := root.find_children("*", "Label", true, false)
    for index in range(mini(labels.size(), 4)):
        haystack += " " + str((labels[index] as Label).text).to_lower()
    if haystack.contains("republican_guard") or haystack.contains("الحرس الجمهوري"): return "republican_guard"
    if haystack.contains("police") or haystack.contains("الشرطة"): return "police"
    if haystack.contains("army") or haystack.contains("الجيش"): return "army"
    if haystack.contains("ems") or haystack.contains("الإسعاف") or haystack.contains("الطب"): return "ems"
    if haystack.contains("gang") or haystack.contains("العصابة"): return "gang"
    return ""

static func _panel_style(background: Color, accent: Color) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = background
    style.border_color = accent.darkened(0.48)
    style.set_border_width_all(1)
    style.set_corner_radius_all(14)
    style.shadow_color = Color(0, 0, 0, 0.30)
    style.shadow_size = 7
    style.shadow_offset = Vector2(0, 3)
    style.content_margin_left = 12
    style.content_margin_right = 12
    style.content_margin_top = 10
    style.content_margin_bottom = 10
    return style

static func _style_button(button: Button, accent: Color) -> void:
    var caption := button.text.to_lower()
    var danger := caption.contains("رفض") or caption.contains("حذف") or caption.contains("استقالة") or caption.contains("حظر") or caption.contains("إلغاء")
    var positive := caption.contains("قبول") or caption.contains("أوافق") or caption.contains("موافق") or caption.contains("اعتماد") or caption.contains("تأكيد") or caption.contains("شراء") or caption.contains("إرسال") or caption.contains("صرف") or caption.contains("حفظ")
    var fill := Color("#27364A")
    var border := accent.darkened(0.25)
    var ink := TEXT
    if danger:
        fill = Color("#542D38")
        border = Color("#D95C6B")
    elif positive:
        fill = accent.darkened(0.68)
        border = accent
    var normal := _panel_style(fill, border)
    normal.set_border_width_all(1)
    var hover := _panel_style(fill.lightened(0.12), accent.lightened(0.10))
    hover.set_border_width_all(2)
    var pressed := _panel_style(fill.darkened(0.16), accent)
    var disabled := _panel_style(Color("#202936"), Color("#394657"))
    button.add_theme_stylebox_override("normal", normal)
    button.add_theme_stylebox_override("hover", hover)
    button.add_theme_stylebox_override("pressed", pressed)
    button.add_theme_stylebox_override("disabled", disabled)
    button.add_theme_color_override("font_color", ink)
    button.add_theme_color_override("font_hover_color", Color.WHITE)
    button.add_theme_color_override("font_pressed_color", Color.WHITE)
    button.add_theme_color_override("font_disabled_color", MUTED.darkened(0.35))
    button.add_theme_font_size_override("font_size", 13)
    button.custom_minimum_size.y = maxf(button.custom_minimum_size.y, 40.0)

static func _style_input(control: Control, accent: Color) -> void:
    var normal := _panel_style(Color("#0D1521"), accent.darkened(0.62))
    var hover := _panel_style(Color("#142033"), accent.darkened(0.18))
    var focus := _panel_style(Color("#101C2B"), accent)
    focus.set_border_width_all(2)
    var pressed := _panel_style(Color("#17263A"), accent)
    var disabled := _panel_style(Color("#171F2B"), Color("#394657"))
    control.add_theme_stylebox_override("normal", normal)
    control.add_theme_stylebox_override("hover", hover)
    control.add_theme_stylebox_override("pressed", pressed)
    control.add_theme_stylebox_override("disabled", disabled)
    control.add_theme_stylebox_override("focus", focus)
    control.add_theme_color_override("font_color", TEXT)
    control.add_theme_color_override("font_hover_color", Color.WHITE)
    control.add_theme_color_override("font_disabled_color", MUTED.darkened(0.35))
    control.add_theme_color_override("font_placeholder_color", MUTED.darkened(0.25))
    control.add_theme_color_override("caret_color", accent)

static func _style_progress(progress: ProgressBar, accent: Color) -> void:
    var background := StyleBoxFlat.new()
    background.bg_color = Color("#263244")
    background.set_corner_radius_all(8)
    var fill := StyleBoxFlat.new()
    fill.bg_color = accent
    fill.set_corner_radius_all(8)
    progress.add_theme_stylebox_override("background", background)
    progress.add_theme_stylebox_override("fill", fill)
    progress.add_theme_color_override("font_color", TEXT)
    progress.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.5))


static func _style_tab_bar(tab_bar: TabBar, accent: Color) -> void:
    tab_bar.add_theme_stylebox_override("tab_selected", _panel_style(accent.darkened(0.70), accent))
    tab_bar.add_theme_stylebox_override("tab_unselected", _panel_style(Color("#1A2738"), accent.darkened(0.55)))
    tab_bar.add_theme_stylebox_override("tab_hovered", _panel_style(Color("#27364A"), accent))
    tab_bar.add_theme_stylebox_override("tab_disabled", _panel_style(Color("#18212D"), Color("#394657")))
    tab_bar.add_theme_color_override("font_selected_color", TEXT)
    tab_bar.add_theme_color_override("font_unselected_color", MUTED)
    tab_bar.add_theme_color_override("font_hovered_color", Color.WHITE)


static func _style_item_list(list: ItemList, accent: Color) -> void:
    list.add_theme_stylebox_override("panel", _panel_style(INK, accent.darkened(0.58)))
    list.add_theme_stylebox_override("focus", _panel_style(Color("#17263A"), accent))
    list.add_theme_stylebox_override("hovered", _panel_style(Color("#1D2C40"), accent.darkened(0.18)))
    list.add_theme_stylebox_override("selected", _panel_style(accent.darkened(0.68), accent))
    list.add_theme_stylebox_override("selected_focus", _panel_style(accent.darkened(0.62), accent.lightened(0.12)))
    list.add_theme_color_override("font_color", TEXT)
    list.add_theme_color_override("font_hovered_color", Color.WHITE)
    list.add_theme_color_override("font_selected_color", Color.WHITE)

static func _style_tree(tree: Tree, accent: Color) -> void:
    tree.add_theme_stylebox_override("panel", _panel_style(INK, accent.darkened(0.58)))
    tree.add_theme_stylebox_override("focus", _panel_style(Color("#17263A"), accent))
    tree.add_theme_stylebox_override("selected", _panel_style(accent.darkened(0.68), accent))
    tree.add_theme_stylebox_override("selected_focus", _panel_style(accent.darkened(0.62), accent.lightened(0.12)))
    tree.add_theme_stylebox_override("cursor", _panel_style(Color("#26364A"), accent))
    tree.add_theme_stylebox_override("cursor_unfocused", _panel_style(Color("#202D3D"), accent.darkened(0.25)))
    tree.add_theme_color_override("font_color", TEXT)
    tree.add_theme_color_override("font_selected_color", Color.WHITE)

static func _style_slider(slider: Control, accent: Color) -> void:
    var track := StyleBoxFlat.new()
    track.bg_color = Color("#263244")
    track.set_corner_radius_all(8)
    var active := StyleBoxFlat.new()
    active.bg_color = accent
    active.set_corner_radius_all(8)
    slider.add_theme_stylebox_override("slider", track)
    slider.add_theme_stylebox_override("grabber_area", active)
    slider.add_theme_stylebox_override("grabber_area_highlight", active)
    var knob := StyleBoxFlat.new()
    knob.bg_color = Color("#F2F5F9")
    knob.border_color = accent
    knob.set_border_width_all(2)
    knob.set_corner_radius_all(20)
    slider.add_theme_stylebox_override("grabber", knob)
    slider.add_theme_stylebox_override("grabber_highlight", knob)
    slider.add_theme_stylebox_override("grabber_pressed", _panel_style(accent, Color.WHITE))

static func _style_scrollbar(scrollbar: ScrollBar, accent: Color) -> void:
    var rail := StyleBoxFlat.new()
    rail.bg_color = Color("#0D1521")
    rail.set_corner_radius_all(8)
    var thumb := StyleBoxFlat.new()
    thumb.bg_color = accent.darkened(0.20)
    thumb.set_corner_radius_all(8)
    var thumb_hover := StyleBoxFlat.new()
    thumb_hover.bg_color = accent
    thumb_hover.set_corner_radius_all(8)
    scrollbar.add_theme_stylebox_override("scroll", rail)
    scrollbar.add_theme_stylebox_override("grabber", thumb)
    scrollbar.add_theme_stylebox_override("grabber_highlight", thumb_hover)
    scrollbar.add_theme_stylebox_override("grabber_pressed", thumb_hover)
