extends Node3D
class_name GangFacilityDoor
## Physical door leaf. The main game opens it only after V84 server authorization.

@export_range(0.5, 6.0, 0.1) var auto_close_seconds: float = 3.0
@export_range(45.0, 120.0, 1.0) var open_angle_degrees: float = 92.0
@export var open_direction: float = 1.0

var _closed_rotation_y: float
var _is_open := false
var _tween: Tween


func _ready() -> void:
	_closed_rotation_y = rotation.y


func open_authorized() -> void:
	if _is_open:
		return
	_is_open = true
	if _tween != null and _tween.is_running():
		_tween.kill()
	_tween = create_tween()
	_tween.set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
	_tween.tween_property(self, "rotation:y",
		_closed_rotation_y + deg_to_rad(open_angle_degrees * open_direction), 0.42)
	_tween.tween_interval(auto_close_seconds)
	_tween.set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_IN)
	_tween.tween_property(self, "rotation:y", _closed_rotation_y, 0.38)
	_tween.finished.connect(func() -> void:
		_is_open = false
	)
