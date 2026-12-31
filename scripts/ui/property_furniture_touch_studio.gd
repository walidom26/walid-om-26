extends CanvasLayer
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")
## Touch-first furniture placement studio. Drag on the 3D floor to preview,
## release to place/move; all mutations still pass through GameCore validation.

const CATALOG = preload("res://scripts/systems/property_furniture_catalog.gd")

var _root: Node
var _property_id := ""
var _renderer: Node3D
var _camera: Camera3D
var _panel: PanelContainer
var _scroll: ScrollContainer
var _room_picker: OptionButton
var _inventory_picker: OptionButton
var _placed_picker: OptionButton
var _status: Label
var _mode := "place"
var _rotation_y := 0.0
var _dragging := false
var _ghost: Node3D
var _ghost_material: StandardMaterial3D

const ROOM_OPTIONS := [
    ["living_room", "غرفة المعيشة"],
    ["bedroom", "غرفة النوم"],
    ["kitchen", "المطبخ"],
    ["dining_room", "غرفة الطعام"],
    ["office", "المكتب"],
    ["bathroom", "الحمام"],
    ["balcony", "الشرفة"]
]

func configure(game_root: Node, property_id: String, furniture_renderer: Node3D, camera: Camera3D) -> void:
    _root = game_root
    _property_id = property_id
    _renderer = furniture_renderer
    _camera = camera
    layer = 42
    _build_ui()
    UI_THEME.apply(self, "", true)
    _layout_panel()
    if not get_viewport().size_changed.is_connected(_layout_panel):
        get_viewport().size_changed.connect(_layout_panel)
    _refresh_choices()

func _build_ui() -> void:
    _panel = PanelContainer.new()
    _panel.name = "PropertyTouchStudioPanel"
    _panel.position = Vector2(16, 92)
    _panel.size = Vector2(360, 390)
    _panel.add_theme_stylebox_override("panel", _panel_style())
    add_child(_panel)

    var margin := MarginContainer.new()
    margin.name = "MarginContainer"
    margin.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    margin.size_flags_vertical = Control.SIZE_EXPAND_FILL
    margin.add_theme_constant_override("margin_left", 10)
    margin.add_theme_constant_override("margin_right", 10)
    margin.add_theme_constant_override("margin_top", 10)
    margin.add_theme_constant_override("margin_bottom", 10)
    _panel.add_child(margin)
    _scroll = ScrollContainer.new()
    _scroll.name = "FurnitureStudioScroll"
    _scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    _scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    margin.add_child(_scroll)
    var column := VBoxContainer.new()
    column.name = "FurnitureStudioControls"
    column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    column.add_theme_constant_override("separation", 7)
    _scroll.add_child(column)

    var header := HBoxContainer.new()
    column.add_child(header)
    var title := Label.new()
    title.text = "WISE CITY • استوديو التأثيث"
    title.add_theme_color_override("font_color", Color("#D4AF37"))
    title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    header.add_child(title)
    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): _close_editor())
    header.add_child(close)

    _status = Label.new()
    _status.text = "اختر قطعة ثم اسحب على أرضية الغرفة لمعاينتها."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(_status)

    var mode_row := HBoxContainer.new()
    column.add_child(mode_row)
    var place_mode := Button.new()
    place_mode.text = "وضع قطعة"
    place_mode.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    place_mode.pressed.connect(func():
        _mode = "place"
        _refresh_preview()
        _set_status("وضع قطعة: اسحب على الأرض ثم ارفع إصبعك للتثبيت.")
    )
    mode_row.add_child(place_mode)
    var move_mode := Button.new()
    move_mode.text = "تحريك قطعة"
    move_mode.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    move_mode.pressed.connect(func():
        _mode = "move"
        _refresh_preview()
        _set_status("تحريك: اختر قطعة موجودة ثم اسحبها إلى مكانها الجديد.")
    )
    mode_row.add_child(move_mode)

    _room_picker = OptionButton.new()
    _room_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    for room in ROOM_OPTIONS:
        var index := _room_picker.item_count
        _room_picker.add_item(room[1])
        _room_picker.set_item_metadata(index, room[0])
    _room_picker.item_selected.connect(func(_index: int): _refresh_preview())
    column.add_child(_room_picker)

    _inventory_picker = OptionButton.new()
    _inventory_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _inventory_picker.item_selected.connect(func(_index: int): _refresh_preview())
    column.add_child(_inventory_picker)

    _placed_picker = OptionButton.new()
    _placed_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _placed_picker.item_selected.connect(func(_index: int): _refresh_preview())
    column.add_child(_placed_picker)

    var rotation_row := HBoxContainer.new()
    column.add_child(rotation_row)
    var rotate_left := Button.new()
    rotate_left.text = "↶ تدوير 15°"
    rotate_left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    rotate_left.pressed.connect(func():
        _rotation_y -= deg_to_rad(15.0)
        _apply_ghost_rotation()
    )
    rotation_row.add_child(rotate_left)
    var rotate_right := Button.new()
    rotate_right.text = "تدوير 15° ↷"
    rotate_right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    rotate_right.pressed.connect(func():
        _rotation_y += deg_to_rad(15.0)
        _apply_ghost_rotation()
    )
    rotation_row.add_child(rotate_right)

    var refresh := Button.new()
    refresh.text = "تحديث المخزون والقطع الموضوعة"
    refresh.pressed.connect(_refresh_choices)
    column.add_child(refresh)

    var help := Label.new()
    help.text = "التحكم باللمس: المس أرضية الغرفة واسحب المعاينة، ثم ارفع إصبعك للحفظ. تجنّب لمس لوحة التحكم أثناء السحب."
    help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    help.add_theme_color_override("font_color", Color("#B8C3D2"))
    column.add_child(help)

func _layout_panel() -> void:
    if not is_instance_valid(_panel):
        return
    var viewport_size := get_viewport().get_visible_rect().size
    var panel_width := clampf(viewport_size.x - 24.0, 280.0, 360.0)
    var panel_height := clampf(viewport_size.y - 24.0, 220.0, 390.0)
    _panel.position = Vector2(maxf(12.0, (viewport_size.x - panel_width) * 0.5), maxf(12.0, (viewport_size.y - panel_height) * 0.5))
    _panel.size = Vector2(panel_width, panel_height)


func _panel_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#101722")
    style.border_color = Color("#A88735")
    style.set_border_width_all(2)
    style.set_corner_radius_all(12)
    return style

func _set_status(message: String) -> void:
    if is_instance_valid(_status):
        _status.text = message

func _close_editor() -> void:
    _dragging = false
    _clear_ghost()
    visible = false

func _refresh_choices() -> void:
    if not is_instance_valid(_root):
        return
    var property: Dictionary = _get_property()
    _inventory_picker.clear()
    _placed_picker.clear()
    var inventory: Array = property.get("furniture_inventory", [])
    for stock in inventory:
        var item_id := str(stock.get("item_id", ""))
        var quantity := int(stock.get("quantity", 0))
        var entry: Dictionary = CATALOG.get_entry(item_id)
        if not entry.is_empty() and quantity > 0:
            var index := _inventory_picker.item_count
            _inventory_picker.add_item("%s × %d" % [str(entry.get("name", item_id)), quantity])
            _inventory_picker.set_item_metadata(index, item_id)
    var placed: Array = property.get("furniture", [])
    for piece in placed:
        var entry: Dictionary = CATALOG.get_entry(str(piece.get("item_id", "")))
        var index := _placed_picker.item_count
        _placed_picker.add_item("%s • %s" % [str(entry.get("name", piece.get("item_id", "قطعة"))), str(piece.get("room_id", "living_room"))])
        _placed_picker.set_item_metadata(index, str(piece.get("uid", "")))
    _refresh_preview()

func _get_property() -> Dictionary:
    if not is_instance_valid(_root) or not _root.has_method("get_property_record"):
        return {}
    return _root.call("get_property_record", _property_id)

func _selected_room_id() -> String:
    if not is_instance_valid(_room_picker) or _room_picker.item_count == 0:
        return "living_room"
    return str(_room_picker.get_item_metadata(_room_picker.selected))

func _selected_item_id() -> String:
    if _inventory_picker.item_count == 0:
        return ""
    return str(_inventory_picker.get_item_metadata(_inventory_picker.selected))

func _selected_uid() -> String:
    if _placed_picker.item_count == 0:
        return ""
    return str(_placed_picker.get_item_metadata(_placed_picker.selected))

func _refresh_preview() -> void:
    _clear_ghost()
    if not is_instance_valid(_renderer):
        return
    var item_id := _selected_item_id() if _mode == "place" else ""
    if _mode == "move":
        var uid := _selected_uid()
        for piece in _get_property().get("furniture", []):
            if str(piece.get("uid", "")) == uid:
                item_id = str(piece.get("item_id", ""))
                _rotation_y = float(piece.get("rotation_y", 0.0))
                break
    if item_id.is_empty():
        _set_status("لا توجد قطعة متاحة في الاختيار الحالي.")
        return
    var entry: Dictionary = CATALOG.get_entry(item_id)
    var scene_path := str(entry.get("scene", ""))
    if scene_path.is_empty() or not ResourceLoader.exists(scene_path):
        _set_status("ملف نموذج الأثاث غير متاح.")
        return
    var packed := load(scene_path) as PackedScene
    if packed == null:
        _set_status("تعذر تحميل نموذج الأثاث.")
        return
    var instance := packed.instantiate()
    if not instance is Node3D:
        instance.queue_free()
        return
    _ghost = instance as Node3D
    _ghost.name = "FurniturePlacementGhost"
    _ghost_material = StandardMaterial3D.new()
    _ghost_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    _ghost_material.albedo_color = Color(0.35, 0.9, 0.68, 0.42)
    _ghost_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    _ghost_material.no_depth_test = false
    _apply_ghost_material(_ghost)
    var room_root := _renderer.get_node_or_null("Room_" + _selected_room_id()) as Node3D
    if room_root == null:
        room_root = _renderer
    room_root.add_child(_ghost)
    _ghost.scale = Vector3.ONE * clampf(float(entry.get("scale", 1.0)), 0.5, 1.5)
    _apply_ghost_rotation()

func _apply_ghost_material(node: Node) -> void:
    if node is MeshInstance3D:
        (node as MeshInstance3D).material_override = _ghost_material
    for child in node.get_children():
        _apply_ghost_material(child)

func _apply_ghost_rotation() -> void:
    if is_instance_valid(_ghost):
        _ghost.rotation.y = _rotation_y

func _clear_ghost() -> void:
    if is_instance_valid(_ghost):
        _ghost.queue_free()
    _ghost = null

func _try_update_ghost(screen_position: Vector2) -> bool:
    if not is_instance_valid(_camera) or not is_instance_valid(_ghost):
        return false
    var ray_origin := _camera.project_ray_origin(screen_position)
    var ray_direction := _camera.project_ray_normal(screen_position)
    var room_root := _renderer.get_node_or_null("Room_" + _selected_room_id()) as Node3D
    if room_root == null:
        room_root = _renderer
    var floor_plane := Plane(Vector3.UP, room_root.global_position.y + 0.025)
    var hit: Variant = floor_plane.intersects_ray(ray_origin, ray_direction)
    if not hit is Vector3:
        return false
    var local_hit := room_root.to_local(hit as Vector3)
    if absf(local_hit.x) > 9.8 or absf(local_hit.z) > 9.8:
        return false
    _ghost.position = Vector3(local_hit.x, 0.025, local_hit.z)
    return true

func _commit_placement() -> void:
    if not is_instance_valid(_ghost):
        return
    # Resolve the autoload at runtime instead of referencing its global symbol.
    # This keeps the editor script preloadable by isolated headless tests while
    # preserving the same server-validated GameCore mutation path in-game.
    var game_core := get_node_or_null("/root/GameCore")
    if game_core == null:
        _set_status("تعذر الاتصال بنظام العقارات. أعد فتح الاستوديو وحاول مجدداً.")
        return
    var room_id := _selected_room_id()
    var local_position := _ghost.position
    var result: Dictionary
    if _mode == "place":
        var item_id := _selected_item_id()
        result = game_core.call("place_property_furniture", _property_id, item_id, room_id, local_position, _rotation_y)
    else:
        result = game_core.call("move_property_furniture", _property_id, _selected_uid(), room_id, local_position, _rotation_y)
    if bool(result.get("ok", false)):
        var rebuilt: Node3D = _root.call("refresh_property_furniture_scene", _property_id) as Node3D
        _renderer = rebuilt
        _set_status("تم حفظ موضع الأثاث وإعادة بناء المشهد.")
        _refresh_choices()
    else:
        _set_status("لم يتم الحفظ: " + str(result.get("reason", "رفض العملية")))

func _input(event: InputEvent) -> void:
    if not visible or not is_instance_valid(_panel):
        return
    var position := Vector2.ZERO
    var pressed := false
    var released := false
    var moved := false
    if event is InputEventScreenTouch:
        position = (event as InputEventScreenTouch).position
        pressed = (event as InputEventScreenTouch).pressed
        released = not pressed
    elif event is InputEventScreenDrag:
        position = (event as InputEventScreenDrag).position
        moved = true
    elif event is InputEventMouseButton and (event as InputEventMouseButton).button_index == MOUSE_BUTTON_LEFT:
        position = (event as InputEventMouseButton).position
        pressed = (event as InputEventMouseButton).pressed
        released = not pressed
    elif event is InputEventMouseMotion and Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT):
        position = (event as InputEventMouseMotion).position
        moved = true
    else:
        return

    if pressed:
        if _panel.get_global_rect().has_point(position):
            _dragging = false
            return
        _dragging = true
        _try_update_ghost(position)
    elif moved and _dragging:
        _try_update_ghost(position)
    elif released and _dragging:
        _dragging = false
        if _try_update_ghost(position):
            _commit_placement()