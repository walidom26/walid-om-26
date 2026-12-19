extends SceneTree

const RENDERER = preload("res://scripts/systems/property_furniture_renderer.gd")
const CATALOG = preload("res://scripts/systems/property_furniture_catalog.gd")
const TOUCH_STUDIO = preload("res://scripts/ui/property_furniture_touch_studio.gd")

var failures := 0

func _initialize() -> void:
    call_deferred("_run")

func _check(condition: bool, message: String) -> void:
    if not condition:
        failures += 1
        push_error("[PropertyTouchStudioTest] FAIL: " + message)

func _run() -> void:
    var entry: Dictionary = CATALOG.get_entry("SOFA_TUFTED_LEATHER")
    _check(not entry.is_empty(), "furniture catalog entry exists")
    var renderer := RENDERER.new() as Node3D
    renderer.name = "PropertyFurnitureRenderer"
    root.add_child(renderer)
    var bedroom := Node3D.new()
    bedroom.name = "Room_bedroom"
    bedroom.position = Vector3(-3.0, 0.0, -3.0)
    renderer.add_child(bedroom)
    var property := {
        "id": "APT_TOUCH_TEST",
        "owned": true,
        "owner_id": "TouchTester",
        "keys": ["TouchTester"],
        "furniture": [{
            "uid": "touch-studio-sofa",
            "item_id": "SOFA_TUFTED_LEATHER",
            "scene": str(entry.get("scene", "")),
            "room_id": "bedroom",
            "position": [1.25, 0.0, -2.0],
            "rotation_y": 0.5,
            "scale": 1.0
        }]
    }
    renderer.call("configure", property)
    _check(is_instance_valid(renderer.get_node_or_null("Room_bedroom")), "room root survives initial furniture build")
    _check(int(renderer.call("get_visual_count")) == 1, "one furniture visual is built")
    var visual: Node3D = renderer.call("get_visual", "touch-studio-sofa")
    _check(is_instance_valid(visual), "visual is indexed by persistent uid")
    if is_instance_valid(visual):
        _check(visual.get_parent() == bedroom, "furniture is parented to its selected room")
        _check(visual.position.is_equal_approx(Vector3(1.25, 0.0, -2.0)), "room-local position is restored")
    renderer.call("rebuild")
    _check(is_instance_valid(renderer.get_node_or_null("Room_bedroom")), "room root survives a rebuild")
    _check(int(renderer.call("get_visual_count")) == 1, "rebuild restores furniture without deleting room roots")
    var editor := TOUCH_STUDIO.new() as CanvasLayer
    _check(is_instance_valid(editor), "touch placement editor script instantiates")
    editor.free()
    renderer.free()
    if failures == 0:
        print("[PropertyTouchStudioTest] PASS")
    else:
        printerr("[PropertyTouchStudioTest] FAIL: %d assertion(s)" % failures)
    quit(0 if failures == 0 else 1)
