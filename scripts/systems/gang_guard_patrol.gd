extends Node3D
## Lightweight gang HQ perimeter patrol agent.
## Server-owned route/status is applied from the V76 security overview; this node only animates the visual patrol.

const GUARD_MODEL := "res://assets/models/wise_city_patrol_officer_generated.glb"

var hq_no := 0
var guard_key := "gate"
var route_key := "entrance"
var patrol_status := "active"
var _waypoints: Array[Vector3] = []
var _hq_origin := Vector3.ZERO
var _target_index := 0
var _wait_remaining := 0.0
var _speed := 1.25
var _visual: Node3D


func _ready() -> void:
	add_to_group("gang_security_guard")
	_load_visual()
	_rebuild_route()


func configure(new_hq_no: int, new_guard_key: String, new_route_key: String, new_status: String, hq_origin: Vector3 = Vector3.ZERO) -> void:
	hq_no = new_hq_no
	guard_key = new_guard_key
	route_key = new_route_key
	patrol_status = new_status
	_hq_origin = hq_origin
	_rebuild_route()


func get_patrol_state() -> Dictionary:
	return {
		"hq_no": hq_no,
		"guard_key": guard_key,
		"route_key": route_key,
		"status": patrol_status,
		"waypoint_count": _waypoints.size()
	}


func _process(delta: float) -> void:
	if patrol_status != "active" or _waypoints.size() < 2:
		return
	if _wait_remaining > 0.0:
		_wait_remaining = maxf(0.0, _wait_remaining - delta)
		return
	var target := _waypoints[_target_index]
	var offset := target - global_position
	offset.y = 0.0
	if offset.length() <= 0.65:
		_target_index = (_target_index + 1) % _waypoints.size()
		_wait_remaining = 0.65
		return
	var direction := offset.normalized()
	global_position += direction * minf(_speed * delta, offset.length())
	if direction.length_squared() > 0.001:
		look_at(global_position + direction, Vector3.UP)


func _rebuild_route() -> void:
	var local_points: Array[Vector3] = []
	match route_key:
		"entrance":
			local_points = [
				Vector3(-5.0, 0.0, 14.0), Vector3(5.0, 0.0, 14.0),
				Vector3(5.0, 0.0, 22.0), Vector3(-5.0, 0.0, 22.0)
			]
		"perimeter":
			local_points = [
				Vector3(-26.0, 0.0, 10.0), Vector3(26.0, 0.0, 10.0),
				Vector3(26.0, 0.0, 42.0), Vector3(-26.0, 0.0, 42.0)
			]
		"garage":
			local_points = [
				Vector3(-24.0, 0.0, 32.0), Vector3(24.0, 0.0, 32.0),
				Vector3(42.0, 0.0, 34.0), Vector3(24.0, 0.0, 44.0),
				Vector3(-24.0, 0.0, 44.0)
			]
		_:
			local_points = [Vector3(-2.0, 0.0, 20.0), Vector3(2.0, 0.0, 20.0)]
	_waypoints.clear()
	for local_point in local_points:
		_waypoints.append(_hq_origin + local_point)
	_target_index = 0
	_wait_remaining = 0.0
	if not _waypoints.is_empty():
		global_position = _waypoints[0]


func _load_visual() -> void:
	if not ResourceLoader.exists(GUARD_MODEL):
		push_warning("[GangGuardPatrol] Patrol officer model is missing.")
		return
	var packed := load(GUARD_MODEL) as PackedScene
	if packed == null:
		push_warning("[GangGuardPatrol] Patrol officer model did not import as a PackedScene.")
		return
	_visual = packed.instantiate() as Node3D
	if _visual == null:
		return
	_visual.name = "PatrolOfficerVisual"
	_visual.scale = Vector3.ONE * 0.92
	_visual.rotation.y = PI
	add_child(_visual)
