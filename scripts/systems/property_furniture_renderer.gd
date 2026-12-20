extends Node3D
## Attach this renderer beneath the active property interior root.
## The property record is the persisted source of truth; this node only rebuilds visuals.

const CATALOG = preload("res://scripts/systems/property_furniture_catalog.gd")
var _property: Dictionary = {}
var _visuals: Dictionary = {}

func configure(property_data: Dictionary) -> void:
    _property = property_data
    rebuild()

func rebuild() -> int:
    # Preserve named room roots so rebuilding furniture never destroys the
    # apartment's room layout or the active placement editor's coordinate spaces.
    for visual in _visuals.values():
        if is_instance_valid(visual):
            (visual as Node3D).queue_free()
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
