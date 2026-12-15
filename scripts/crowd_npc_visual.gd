extends Node3D
## Lightweight visual controller for the licensed Vinish civilian crowd pack.
## These are complete NPC bodies with embedded clips, not modular player clothing.

const MODEL_ROOT := "res://assets/models/user_pack/vinish_casual_people/"
var MODEL_IDS: Array[String] = [
	"man-in-hoodie",
	"woman-in-summer-dress",
	"man-in-shorts-and-cap",
	"woman-in-denim-jacket",
	"man-in-flannel-shirt",
	"woman-in-oversized-sweater",
	"older-man-in-cardigan",
	"woman-in-puffer-jacket",
	"man-with-backpack",
	"woman-in-dungarees",
	"man-in-polo-shirt",
	"woman-in-tracksuit"
]

var _variant := -1
var _model: Node3D
var _animation_player: AnimationPlayer
var _active_clip := ""

func _ready() -> void:
	if _variant < 0:
		_variant = 0
	_load_model()

func set_variant(value: int) -> void:
	if MODEL_IDS.is_empty():
		return
	var next_variant := posmod(value, MODEL_IDS.size())
	if _variant == next_variant and is_instance_valid(_model):
		return
	_variant = next_variant
	if is_inside_tree():
		_load_model()

func set_motion(speed: float, grounded: bool = true) -> void:
	if not is_instance_valid(_animation_player):
		return
	var clip := "Idle"
	if grounded and speed > 2.15:
		clip = "Run"
	elif grounded and speed > 0.08:
		clip = "Walk"
	_play_clip(clip)

func set_animation_state(state: String) -> void:
	var normalized := state.strip_edges().to_lower()
	match normalized:
		"run":
			_play_clip("Run")
		"walk":
			_play_clip("Walk")
		_:
			_play_clip("Idle")

func get_model_id() -> String:
	if _variant < 0 or _variant >= MODEL_IDS.size():
		return ""
	return MODEL_IDS[_variant]

func _load_model() -> void:
	if is_instance_valid(_model):
		_model.queue_free()
	_model = null
	_animation_player = null
	_active_clip = ""
	if _variant < 0 or _variant >= MODEL_IDS.size():
		return
	var model_path: String = MODEL_ROOT + MODEL_IDS[_variant] + ".glb"
	var packed := load(model_path) as PackedScene
	if packed == null:
		push_warning("[CrowdNpcVisual] Could not load civilian model: " + model_path)
		return
	_model = packed.instantiate() as Node3D
	if _model == null:
		push_warning("[CrowdNpcVisual] Civilian GLB did not instantiate as Node3D: " + model_path)
		return
	_model.name = "Civilian_" + MODEL_IDS[_variant]
	# The source pack faces +Z; the pedestrian controller faces Godot's -Z.
	_model.rotation.y = PI
	add_child(_model)
	_animation_player = find_child("AnimationPlayer", true, false) as AnimationPlayer
	if _animation_player == null:
		push_warning("[CrowdNpcVisual] No AnimationPlayer found in: " + model_path)
		return
	_play_clip("Idle")

func _play_clip(requested: String) -> void:
	if not is_instance_valid(_animation_player):
		return
	var resolved := ""
	for clip_name in _animation_player.get_animation_list():
		if str(clip_name).to_lower() == requested.to_lower():
			resolved = str(clip_name)
			break
	if resolved.is_empty() or resolved == _active_clip:
		return
	_active_clip = resolved
	_animation_player.play(resolved)
