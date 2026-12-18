extends SceneTree
## Runtime smoke test for the Republican Guard HQ geometry and interaction catalogue.

const GUARD_FACILITIES = preload("res://scripts/republican_guard_facilities.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var root := Node3D.new()
    root.name = "GuardHQVisualTestRoot"
    get_root().add_child(root)
    var points: Array[Dictionary] = GUARD_FACILITIES.build_headquarters(root, Vector3.ZERO)
    await process_frame

    for floor_index in range(3):
        _check(root.find_child("GuardFloor_%d" % floor_index, true, false) != null,
            "physical HQ floor %d exists" % floor_index)
    _check(root.find_child("GuardSignBacking", true, false) != null,
        "formal exterior sign backing exists")
    _check(root.find_child("GuardEntranceCanopy", true, false) != null,
        "main entrance canopy exists")
    _check(root.find_child("GuardFacadePier_0", true, false) != null,
        "front facade has architectural piers")
    _check(root.find_child("GuardCouncilTable", true, false) != null,
        "command floor has a council table")
    _check(root.find_child("CivilianCustodyFloor", true, false) != null,
        "civilian custody wing exists")
    _check(root.find_child("GovernmentCustodyFloor", true, false) != null,
        "government custody wing exists")

    for action in ["exit", "access", "duty_training", "vehicles", "civilian_prison",
        "government_prison", "missions", "permits", "records", "command", "elevator"]:
        _check(_has_action(points, action), "HQ exposes %s interaction" % action)

    root.queue_free()
    if _failures.is_empty():
        print("[GuardHQVisualTest] PASS")
        quit(0)
    else:
        printerr("[GuardHQVisualTest] FAILURES: ", _failures)
        quit(1)

var _failures: Array[String] = []

func _has_action(points: Array[Dictionary], action_name: String) -> bool:
    for point in points:
        if str(point.get("action", "")) == action_name:
            return true
    return false

func _check(condition: bool, message: String) -> void:
    if condition:
        print("[GuardHQVisualTest] PASS: ", message)
    else:
        _failures.append(message)
        push_error("[GuardHQVisualTest] FAIL: " + message)
