extends SceneTree
## Validates separate, collidable civilian and government custody wings.

const GUARD_FACILITIES = preload("res://scripts/republican_guard_facilities.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var root := Node3D.new()
    root.name = "GuardHQTestRoot"
    get_root().add_child(root)
    var points: Array[Dictionary] = GUARD_FACILITIES.build_headquarters(root, Vector3.ZERO)
    await process_frame

    var civilian_marker := _find_action(points, "civilian_prison")
    var government_marker := _find_action(points, "government_prison")
    _check(not civilian_marker.is_empty(), "civilian custody has its own interaction point")
    _check(not government_marker.is_empty(), "government custody has its own interaction point")
    if not civilian_marker.is_empty() and not government_marker.is_empty():
        var civilian_pos: Vector3 = civilian_marker.get("position", Vector3.ZERO)
        var government_pos: Vector3 = government_marker.get("position", Vector3.ZERO)
        _check(absf(civilian_pos.x - government_pos.x) >= 18.0,
            "civilian and government custody entrances are physically separated")
        _check(is_equal_approx(civilian_pos.z, government_pos.z),
            "both custody entrances are aligned along the secure corridor")
        _check(absf(civilian_pos.x - (-12.84)) <= 0.5 and absf(government_pos.x - 5.56) <= 0.5,
            "each interaction marker lines up with its own open barred doorway")

    var civilian_bars := _count_named_colliders(root, "CivilianCustodyFrontBar_")
    var government_bars := _count_named_colliders(root, "GovernmentCustodyFrontBar_")
    _check(civilian_bars == 15, "civilian custody has 15 collidable bars and two gate openings (%d)" % civilian_bars)
    _check(government_bars == 15, "government custody has 15 collidable bars and two gate openings (%d)" % government_bars)
    for part_name in ["CivilianCustodyFloor", "CivilianCustodyRearWall", "CivilianCustodyOuterWall", "CivilianCustodyDivider", "CivilianCustodyFrontLintel"]:
        _check(_has_collidable_named_node(root, part_name), "civilian custody structural collider: " + part_name)
    for part_name in ["GovernmentCustodyFloor", "GovernmentCustodyRearWall", "GovernmentCustodyOuterWall", "GovernmentCustodyDivider", "GovernmentCustodyFrontLintel"]:
        _check(_has_collidable_named_node(root, part_name), "government custody structural collider: " + part_name)
    _check(root.find_child("CivilianCustodyDivider", true, false) != null,
        "civilian holding cells have an internal divider")
    _check(root.find_child("GovernmentCustodyDivider", true, false) != null,
        "government holding cells have an internal divider")

    root.queue_free()
    if _failures.is_empty():
        print("[GuardCustodyTest] PASS")
        quit(0)
    else:
        printerr("[GuardCustodyTest] FAILURES: ", _failures)
        quit(1)

var _failures: Array[String] = []

func _find_action(points: Array[Dictionary], action_name: String) -> Dictionary:
    for point in points:
        if str(point.get("action", "")) == action_name:
            return point
    return {}

func _count_named_colliders(node: Node, prefix: String) -> int:
    var count := 0
    if node is StaticBody3D and str(node.name).begins_with(prefix):
        var has_collision := false
        for child in node.get_children():
            if child is CollisionShape3D and child.shape != null:
                has_collision = true
                break
        if has_collision:
            count += 1
    for child in node.get_children():
        count += _count_named_colliders(child, prefix)
    return count

func _has_collidable_named_node(node: Node, target_name: String) -> bool:
    if node is StaticBody3D and str(node.name) == target_name:
        for child in node.get_children():
            if child is CollisionShape3D and child.shape != null:
                return true
    for child in node.get_children():
        if _has_collidable_named_node(child, target_name):
            return true
    return false

func _check(condition: bool, message: String) -> void:
    if condition:
        print("[GuardCustodyTest] PASS: ", message)
    else:
        _failures.append(message)
        push_error("[GuardCustodyTest] FAIL: " + message)
