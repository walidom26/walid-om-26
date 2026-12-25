
extends CanvasLayer
## V89: compact presentation for server-authoritative survival values.
## VitalsAndVehicleSystem owns polling and applies only backend-confirmed values.

var _hunger_bar: ProgressBar
var _thirst_bar: ProgressBar
var _hunger_value: Label
var _thirst_value: Label
var _status: Label
var _last_created_bar: ProgressBar

func configure(_main_node: Node3D) -> void:
    if not VitalsVehicleSystem.vitals_changed.is_connected(_on_vitals_changed):
        VitalsVehicleSystem.vitals_changed.connect(_on_vitals_changed)
    _build_ui()

func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(root)

    var panel := PanelContainer.new()
    panel.name = "NeedsPanel"
    # Anchor to the safe top-right layout instead of caching the viewport width.
    # This keeps the HUD in place when Android rotates or resizes the game view.
    panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_RIGHT)
    panel.offset_left = -184.0
    panel.offset_top = 76.0
    panel.offset_right = -12.0
    panel.offset_bottom = 172.0
    panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
    var style := StyleBoxFlat.new()
    style.bg_color = Color(0.025, 0.04, 0.055, 0.78)
    style.border_color = Color(0.72, 0.62, 0.39, 0.72)
    style.set_border_width_all(1)
    style.set_corner_radius_all(8)
    style.content_margin_left = 8
    style.content_margin_right = 8
    style.content_margin_top = 5
    style.content_margin_bottom = 5
    panel.add_theme_stylebox_override("panel", style)
    root.add_child(panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 3)
    panel.add_child(body)

    var title := Label.new()
    title.text = "احتياجات الشخصية"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    title.add_theme_font_size_override("font_size", 12)
    title.add_theme_color_override("font_color", Color("#e8d5a5"))
    body.add_child(title)

    _hunger_value = _create_need_row(body, "الجوع", Color("#e6a04b"))
    _hunger_bar = _last_created_bar
    _thirst_value = _create_need_row(body, "العطش", Color("#65bde8"))
    _thirst_bar = _last_created_bar

    _status = Label.new()
    _status.text = "بانتظار بيانات الخادم"
    _status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _status.add_theme_font_size_override("font_size", 9)
    _status.add_theme_color_override("font_color", Color("#b9c5ce"))
    body.add_child(_status)

func _create_need_row(parent: VBoxContainer, title: String, fill_color: Color) -> Label:
    var row := HBoxContainer.new()
    row.add_theme_constant_override("separation", 4)
    parent.add_child(row)

    var name_label := Label.new()
    name_label.text = title
    name_label.custom_minimum_size = Vector2(38, 0)
    name_label.add_theme_font_size_override("font_size", 10)
    name_label.add_theme_color_override("font_color", Color.WHITE)
    row.add_child(name_label)

    var bar := ProgressBar.new()
    bar.min_value = 0
    bar.max_value = 100
    bar.value = 100
    bar.show_percentage = false
    bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    bar.custom_minimum_size = Vector2(0, 10)
    bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
    var background := StyleBoxFlat.new()
    background.bg_color = Color("#25313b")
    background.set_corner_radius_all(4)
    bar.add_theme_stylebox_override("background", background)
    var fill := StyleBoxFlat.new()
    fill.bg_color = fill_color
    fill.set_corner_radius_all(4)
    bar.add_theme_stylebox_override("fill", fill)
    row.add_child(bar)

    var value_label := Label.new()
    value_label.text = "--%"
    value_label.custom_minimum_size = Vector2(32, 0)
    value_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    value_label.add_theme_font_size_override("font_size", 10)
    value_label.add_theme_color_override("font_color", Color.WHITE)
    row.add_child(value_label)
    _last_created_bar = bar
    return value_label

func _on_vitals_changed(snapshot: Dictionary) -> void:
    if not is_instance_valid(_hunger_bar) or not is_instance_valid(_thirst_bar):
        return
    var safe_hunger := clampi(int(snapshot.get("hunger", 100)), 0, 100)
    var safe_thirst := clampi(int(snapshot.get("thirst", 100)), 0, 100)
    _hunger_bar.value = safe_hunger
    _thirst_bar.value = safe_thirst
    _hunger_value.text = "%d%%" % safe_hunger
    _thirst_value.text = "%d%%" % safe_thirst
    if safe_hunger <= 20 or safe_thirst <= 20:
        _status.text = "تنبيه: احتياجات الشخصية منخفضة"
        _status.add_theme_color_override("font_color", Color("#ff9b82"))
    else:
        _status.text = "الحالة مستقرة"
        _status.add_theme_color_override("font_color", Color("#b9c5ce"))