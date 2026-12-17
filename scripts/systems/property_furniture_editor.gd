extends CanvasLayer
## V97: server-persisted apartment furniture placement and live interior rendering.
## The server remains authoritative for ownership, placement count and saved transforms.

var _main_node: Node3D
var _panel: PanelContainer
var _status: Label
var _property_label: Label
var _item_select: OptionButton
var _x_input: LineEdit
var _z_input: LineEdit
var _rotation: HSlider
var _layout_list: VBoxContainer
var _selected_property_id := 0
var _pending_operation := ""
var _interior_root: Node3D
var _interior_offset := Vector3.ZERO
var _saved_layout: Array = []

const FURNITURE_MODELS := {
    "chair": {"path":"res://assets/models/user_pack/vinish_interior_furniture/chairs/wingback-chair.glb","scale":Vector3.ONE,"collision":Vector3(0.9,1.0,0.9)},
    "sofa": {"path":"res://assets/models/user_pack/vinish_interior_furniture/sofas/corner-sofa.glb","scale":Vector3.ONE,"collision":Vector3(2.2,1.0,1.1)},
    "bed": {"path":"res://assets/models/user_pack/vinish_interior_furniture/sofas/sofa-bed.glb","scale":Vector3.ONE,"collision":Vector3(1.2,0.9,2.1)}
}

func configure(main_node: Node3D) -> void:
    _main_node = main_node
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)
    _build_ui()

func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.layout_direction = Control.LAYOUT_DIRECTION_RTL
    add_child(root)

    var toggle := Button.new()
    toggle.text = "تأثيث المنزل"
    toggle.position = Vector2(18, 420)
    toggle.custom_minimum_size = Vector2(150, 44)
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.position = Vector2(12, 70)
    var viewport := get_viewport().get_visible_rect().size
    _panel.size = Vector2(minf(430.0, maxf(300.0, viewport.x - 24.0)), minf(540.0, viewport.y - 90.0))
    _panel.visible = false
    root.add_child(_panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 7)
    _panel.add_child(body)

    var title := Label.new()
    title.text = "استوديو تأثيث واحة ريزيدنس"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    title.add_theme_font_size_override("font_size", 19)
    body.add_child(title)

    _property_label = Label.new()
    _property_label.text = "اختر عقارك من لوحة «عقاراتي» أولاً."
    _property_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_property_label)

    _status = Label.new()
    _status.text = "الأثاث المحفوظ يُحمّل من الخادم عند دخول الشقة."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_status)

    var item_row := HBoxContainer.new()
    body.add_child(item_row)
    var item_label := Label.new()
    item_label.text = "قطعة الأثاث"
    item_row.add_child(item_label)
    _item_select = OptionButton.new()
    _item_select.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _item_select.add_item("كرسي مكتب فاخر")
    _item_select.set_item_metadata(0, "chair")
    _item_select.add_item("أريكة زاوية")
    _item_select.set_item_metadata(1, "sofa")
    _item_select.add_item("أريكة تتحول إلى سرير")
    _item_select.set_item_metadata(2, "bed")
    item_row.add_child(_item_select)

    var coordinate_row := HBoxContainer.new()
    body.add_child(coordinate_row)
    _x_input = LineEdit.new()
    _x_input.placeholder_text = "الموضع X من -5 إلى 5"
    _x_input.text = "0"
    _x_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _x_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    coordinate_row.add_child(_x_input)
    _z_input = LineEdit.new()
    _z_input.placeholder_text = "الموضع Z من -4 إلى 4"
    _z_input.text = "0"
    _z_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _z_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    coordinate_row.add_child(_z_input)

    var rotation_label := Label.new()
    rotation_label.text = "دوران القطعة"
    body.add_child(rotation_label)
    _rotation = HSlider.new()
    _rotation.min_value = 0.0
    _rotation.max_value = 360.0
    _rotation.step = 15.0
    _rotation.value = 0.0
    body.add_child(_rotation)

    var actions := HBoxContainer.new()
    body.add_child(actions)
    var place := Button.new()
    place.text = "حفظ ووضع الأثاث"
    place.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    place.pressed.connect(_place_selected)
    actions.add_child(place)
    var refresh := Button.new()
    refresh.text = "تحديث"
    refresh.pressed.connect(_refresh_layout)
    actions.add_child(refresh)

    var list_title := Label.new()
    list_title.text = "الأثاث المحفوظ في هذا العقار"
    body.add_child(list_title)
    var scroll := ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(0, 125)
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    body.add_child(scroll)
    _layout_list = VBoxContainer.new()
    _layout_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(_layout_list)

    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): _panel.visible = false)
    body.add_child(close)

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _refresh_layout()

func select_property(property_id: int) -> void:
    if property_id <= 0:
        return
    _selected_property_id = property_id
    _property_label.text = "العقار المحدد: #%d" % property_id
    _status.text = "تم اختيار العقار. ادخل الشقة لتحميل أثاثها أو افتحها من هنا."
    if is_instance_valid(_interior_root):
        _refresh_layout()

func set_interior_root(root: Node3D, offset: Vector3) -> void:
    _interior_root = root
    _interior_offset = offset
    if _selected_property_id > 0:
        _refresh_layout()
    else:
        _status.text = "اختر عقارك من لوحة «عقاراتي» لعرض الأثاث المحفوظ."

func clear_interior() -> void:
    _interior_root = null
    _interior_offset = Vector3.ZERO
    _saved_layout.clear()

func _begin(operation: String, message: String) -> bool:
    if not _pending_operation.is_empty():
        _status.text = "انتظر انتهاء العملية الحالية."
        return false
    _pending_operation = operation
    _status.text = message
    return true

func _finish(message: String) -> void:
    _pending_operation = ""
    _status.text = message

func _refresh_layout() -> void:
    if _selected_property_id <= 0:
        _status.text = "اختر عقاراً مملوكاً لك من لوحة «عقاراتي» أولاً."
        return
    if not _begin("furniture_list", "جارٍ تحميل الأثاث المحفوظ من الخادم..."):
        return
    var err := ApiClient.fetch_property_furniture(_selected_property_id)
    if err != OK:
        _finish("تعذر إرسال طلب تحديث الأثاث.")

func _place_selected() -> void:
    if _selected_property_id <= 0:
        _status.text = "اختر عقارك أولاً من لوحة «عقاراتي»."
        return
    if not is_instance_valid(_interior_root):
        _status.text = "ادخل شقتك أولاً حتى يتم وضع الأثاث داخلها."
        return
    var x := float(_x_input.text.strip_edges())
    var z := float(_z_input.text.strip_edges())
    if x < -5.0 or x > 5.0 or z < -4.0 or z > 4.0:
        _status.text = "الموضع خارج مساحة الشقة. استخدم X بين -5 و5 وZ بين -4 و4."
        return
    var item_id := str(_item_select.get_item_metadata(_item_select.selected))
    if not FURNITURE_MODELS.has(item_id):
        _status.text = "قطعة الأثاث غير مدعومة."
        return
    var position := Vector3(x, 0.0, z)
    if not _begin("furniture_place", "جارٍ حفظ موضع الأثاث والتحقق من الملكية على الخادم..."):
        return
    var err := ApiClient.place_property_furniture(_selected_property_id, item_id, position, deg_to_rad(_rotation.value))
    if err != OK:
        _finish("تعذر إرسال طلب وضع الأثاث.")

func _render_layout(rows: Array) -> void:
    _saved_layout = rows.duplicate(true)
    for child in _layout_list.get_children():
        child.queue_free()
    if is_instance_valid(_interior_root):
        for child in _interior_root.get_children():
            if child.is_in_group("wise_city_property_furniture"):
                child.queue_free()
        for entry in _saved_layout:
            if entry is Dictionary:
                _spawn_saved_item(entry)
    for entry in _saved_layout:
        if not entry is Dictionary:
            continue
        var item_id := str(entry.get("item_id", ""))
        var label := Label.new()
        label.text = "#%s • %s • X %.1f / Z %.1f" % [str(entry.get("id", "")), _item_name(item_id), float(entry.get("x", 0.0)), float(entry.get("z", 0.0))]
        _layout_list.add_child(label)
    if _saved_layout.is_empty():
        var empty := Label.new()
        empty.text = "لا يوجد أثاث محفوظ بعد. أضف أول قطعة من الأعلى."
        _layout_list.add_child(empty)

func _spawn_saved_item(entry: Dictionary) -> void:
    var item_id := str(entry.get("item_id", ""))
    if not FURNITURE_MODELS.has(item_id):
        return
    var config: Dictionary = FURNITURE_MODELS[item_id]
    var packed := load(str(config.path)) as PackedScene
    if packed == null:
        push_warning("[PropertyFurniture] Missing imported model: " + str(config.path))
        return
    var visual := packed.instantiate() as Node3D
    if visual == null:
        return
    var body := StaticBody3D.new()
    body.name = "PropertyFurniture_" + str(entry.get("id", item_id))
    body.position = _interior_offset + Vector3(float(entry.get("x", 0.0)), float(entry.get("y", 0.0)), float(entry.get("z", 0.0)))
    body.rotation.y = float(entry.get("rotation", 0.0))
    visual.scale = config.scale
    body.add_child(visual)
    var collision := CollisionShape3D.new()
    var shape := BoxShape3D.new()
    shape.size = config.collision
    collision.shape = shape
    collision.position.y = config.collision.y * 0.5
    body.add_child(collision)
    body.set_meta("property_furniture_id", int(entry.get("id", 0)))
    body.set_meta("asset_license", "CC BY 4.0")
    body.set_meta("asset_creator", "vinish.dev")
    body.set_meta("asset_source", str(config.path))
    body.add_to_group("wise_city_property_furniture")
    _interior_root.add_child(body)

func _item_name(item_id: String) -> String:
    match item_id:
        "chair": return "كرسي"
        "sofa": return "أريكة"
        "bed": return "أريكة سرير"
        _: return item_id

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation != _pending_operation:
        return
    if not success:
        _finish("لم تكتمل العملية: " + str(payload.get("detail", "تحقق من الاتصال والملكية.")))
        return
    match operation:
        "furniture_list":
            var rows: Variant = payload
            var items: Array = rows if rows is Array else payload.get("items", [])
            _render_layout(items)
            _finish("تم تحميل %d قطعة أثاث من الخادم." % items.size())
        "furniture_place":
            _pending_operation = "furniture_list"
            _status.text = "تم حفظ القطعة؛ جارٍ تحديث المشهد..."
            var err := ApiClient.fetch_property_furniture(_selected_property_id)
            if err != OK:
                _finish("تم إرسال الحفظ لكن تعذر تحديث الأثاث.")
