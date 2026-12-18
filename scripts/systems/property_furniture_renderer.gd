extends Node3D
## Attach this renderer beneath the active property interior root.
## The property record is the persisted source of truth; this node only rebuilds visuals.

const CATALOG = preload("res://scripts/systems/property_furniture_catalog.gd")
const PROPERTY_SYSTEM = preload("res://scripts/systems/property_system.gd")
signal property_changed
signal preview_state_changed(active: bool)
signal preview_committed(result: Dictionary)
var _property: Dictionary = {}
var _visuals: Dictionary = {}
var _actor_id := ""
var _preview: Node3D
var _preview_item_id := ""
var _preview_room_id := "living_room"
var _preview_rotation := 0.0
var _preview_scale := 1.0
var _dragging := false

func configure(property_data: Dictionary, actor_id: String = "") -> void:
    _property = property_data
    _actor_id = actor_id
    rebuild()

func rebuild() -> int:
    # Room roots are permanent interior anchors. Only replace spawned furniture
    # visuals; clearing every child here used to delete Room_* nodes on rebuild.
    for visual in _visuals.values():
        if is_instance_valid(visual):
            var old_parent: Node = visual.get_parent()
            if old_parent != null:
                old_parent.remove_child(visual)
            visual.queue_free()
    _visuals.clear()
    var placed: Array = _property.get("furniture", [])
    var count := 0
    for item in placed:
        var item_id := str(item.get("item_id", ""))
        var entry: Dictionary = CATALOG.get_entry(item_id)
        var scene_path := str(item.get("scene", entry.get("scene", "")))
        if scene_path.is_empty() or not ResourceLoader.exists(scene_path):
            push_warning("[PropertyFurnitureRenderer] Missing model: " + scene_path)
            continue
        var packed := load(scene_path) as PackedScene
        if packed == null:
            push_warning("[PropertyFurnitureRenderer] Model is not a PackedScene: " + scene_path)
            continue
        var instance := packed.instantiate()
        if not instance is Node3D:
            instance.queue_free()
            push_warning("[PropertyFurnitureRenderer] Furniture root is not Node3D: " + scene_path)
            continue
        var visual := instance as Node3D
        visual.name = "PropertyFurniture_" + str(item.get("uid", item_id)).replace("-", "_")
        var position_value: Variant = item.get("position", Vector3.ZERO)
        if position_value is Vector3:
            visual.position = position_value
        elif position_value is Array and position_value.size() >= 3:
            visual.position = Vector3(float(position_value[0]), float(position_value[1]), float(position_value[2]))
        visual.rotation.y = float(item.get("rotation_y", 0.0))
        visual.scale = Vector3.ONE * clampf(float(item.get("scale", entry.get("scale", 1.0))), 0.5, 1.5)
        visual.set_meta("property_furniture_uid", str(item.get("uid", "")))
        visual.set_meta("property_furniture_item_id", item_id)
        var room_id := str(item.get("room_id", "living_room"))
        visual.set_meta("property_room_id", room_id)
        var room_root := get_node_or_null("Room_" + room_id) as Node3D
        if room_root == null:
            room_root = self
        room_root.add_child(visual)
        _visuals[str(item.get("uid", ""))] = visual
        count += 1
    return count

func get_visual_count() -> int:
    return _visuals.size()

func get_visual(uid: String) -> Node3D:
    return _visuals.get(uid) as Node3D

## Touch editor: preview is visual-only and never mutates inventory until confirmed.
func begin_preview(item_id: String, room_id: String = "living_room") -> Dictionary:
    cancel_preview()
    if _actor_id.is_empty():
        return {"ok": false, "reason": "editor_actor_missing"}
    if room_id not in PROPERTY_SYSTEM.FURNITURE_ROOM_IDS:
        return {"ok": false, "reason": "invalid_room"}
    var entry: Dictionary = CATALOG.get_entry(item_id)
    var scene_path := str(entry.get("scene", ""))
    if entry.is_empty() or scene_path.is_empty() or not ResourceLoader.exists(scene_path):
        return {"ok": false, "reason": "furniture_model_missing"}
    var packed := load(scene_path) as PackedScene
    if packed == null:
        return {"ok": false, "reason": "furniture_model_invalid"}
    var instance := packed.instantiate()
    if not instance is Node3D:
        instance.queue_free()
        return {"ok": false, "reason": "furniture_root_invalid"}
    _preview = instance as Node3D
    _preview.name = "FurniturePlacementPreview"
    _preview_item_id = item_id
    _preview_room_id = room_id
    _preview_rotation = 0.0
    _preview_scale = clampf(float(entry.get("scale", 1.0)), 0.5, 1.5)
    _apply_preview_material(_preview)
    _room_root(room_id).add_child(_preview)
    _preview.position = Vector3.ZERO
    preview_state_changed.emit(true)
    return {"ok": true, "item_id": item_id, "room_id": room_id}

func set_preview_transform(room_id: String, local_position: Vector3, rotation_y: float, scale_value: float = 1.0) -> Dictionary:
    if not is_instance_valid(_preview):
        return {"ok": false, "reason": "preview_not_active"}
    var placement_check: Dictionary = PROPERTY_SYSTEM.validate_furniture_placement(_property, _preview_item_id, room_id, local_position, rotation_y, scale_value)
    if not bool(placement_check.get("ok", false)):
        return placement_check
    if room_id != _preview_room_id:
        var old_parent := _preview.get_parent()
        if old_parent != null:
            old_parent.remove_child(_preview)
        _preview_room_id = room_id
        _room_root(room_id).add_child(_preview)
    _preview.position = local_position
    _preview_rotation = rotation_y
    _preview_scale = scale_value
    _preview.rotation.y = rotation_y
    _preview.scale = Vector3.ONE * scale_value
    return {"ok": true, "position": local_position, "rotation_y": rotation_y, "scale": scale_value}

func change_preview_room(room_id: String) -> Dictionary:
    if not is_instance_valid(_preview):
        return {"ok": false, "reason": "preview_not_active"}
    return set_preview_transform(room_id, _preview.position, _preview_rotation, _preview_scale)

func adjust_preview_scale(delta: float = 0.1) -> Dictionary:
    if not is_instance_valid(_preview) or not is_finite(delta):
        return {"ok": false, "reason": "preview_not_active"}
    var next_scale := clampf(_preview_scale + delta, 0.5, 1.5)
    return set_preview_transform(_preview_room_id, _preview.position, _preview_rotation, next_scale)
func rotate_preview(step_degrees: float = 15.0) -> Dictionary:
    if not is_instance_valid(_preview):
        return {"ok": false, "reason": "preview_not_active"}
    if not is_finite(step_degrees):
        return {"ok": false, "reason": "invalid_rotation"}
    var next_rotation := fposmod(_preview_rotation + deg_to_rad(step_degrees), TAU)
    # Rotation changes the world-space footprint; validate it before moving the
    # ghost so the preview never displays a transform that cannot be committed.
    return set_preview_transform(_preview_room_id, _preview.position, next_rotation, _preview_scale)

func confirm_preview() -> Dictionary:
    if not is_instance_valid(_preview):
        return {"ok": false, "reason": "preview_not_active"}
    var result: Dictionary = PROPERTY_SYSTEM.place_purchased_furniture(_property, _actor_id, _preview_item_id, _preview_room_id, _preview.position, _preview_rotation, _preview_scale)
    if bool(result.get("ok", false)):
        _clear_preview()
        rebuild()
        property_changed.emit()
    preview_committed.emit(result)
    return result

func cancel_preview() -> void:
    if is_instance_valid(_preview):
        _clear_preview()

func is_preview_active() -> bool:
    return is_instance_valid(_preview)

func _clear_preview() -> void:
    if is_instance_valid(_preview):
        var parent := _preview.get_parent()
        if parent != null:
            parent.remove_child(_preview)
        _preview.queue_free()
    _preview = null
    _preview_item_id = ""
    _dragging = false
    preview_state_changed.emit(false)

func _room_root(room_id: String) -> Node3D:
    var room := get_node_or_null("Room_" + room_id) as Node3D
    return room if room != null else self

func _apply_preview_material(node: Node) -> void:
    if node is MeshInstance3D:
        var ghost := StandardMaterial3D.new()
        ghost.albedo_color = Color(0.86, 0.72, 0.30, 0.38)
        ghost.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
        ghost.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
        (node as MeshInstance3D).material_override = ghost
        (node as MeshInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    for child in node.get_children():
        _apply_preview_material(child)

func _unhandled_input(event: InputEvent) -> void:
    if not is_instance_valid(_preview):
        return
    if event is InputEventScreenTouch:
        if event.pressed:
            _dragging = true
            _move_preview_from_screen(event.position)
        else:
            _dragging = false
    elif event is InputEventScreenDrag and _dragging:
        _move_preview_from_screen(event.position)
    elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
        _dragging = event.pressed
        if event.pressed:
            _move_preview_from_screen(event.position)
    elif event is InputEventMouseMotion and _dragging:
        _move_preview_from_screen(event.position)

func _move_preview_from_screen(screen_position: Vector2) -> void:
    var camera := get_viewport().get_camera_3d()
    if camera == null or not is_instance_valid(_preview):
        return
    var room := _room_root(_preview_room_id)
    var ray_origin := camera.project_ray_origin(screen_position)
    var ray_direction := camera.project_ray_normal(screen_position)
    if absf(ray_direction.y) < 0.0001:
        return
    var distance := (room.global_position.y - ray_origin.y) / ray_direction.y
    if distance < 0.0:
        return
    var world_hit := ray_origin + ray_direction * distance
    var local_hit := room.to_local(world_hit)
    set_preview_transform(_preview_room_id, Vector3(local_hit.x, 0.0, local_hit.z), _preview_rotation, _preview_scale)