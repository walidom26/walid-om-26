extends Node3D
## V46: original procedural audio playback for the active vehicle.
## Audio samples are generated specifically for WISE CITY RP and stored under assets/audio.
var _engine: AudioStreamPlayer3D
var _engine_start: AudioStreamPlayer3D
var _brake: AudioStreamPlayer3D
var _skid: AudioStreamPlayer3D
var _was_braking := false
var _was_running := false
var _engine_start_streams: Dictionary = {}

func _ready() -> void:
    _engine = _make_player("EngineAudio", _load_audio("res://assets/audio/vehicles/engine_loop.wav"), -8.0, true)
    _engine_start_streams = {
        "family": _load_audio("res://assets/audio/library/vehicles-emergency-v59/car_engine_start_01.wav"),
        "heavy": _load_audio("res://assets/audio/library/vehicles-emergency-v59/car_engine_start_02.wav"),
        "sport": _load_audio("res://assets/audio/library/vehicles-emergency-v59/car_engine_start_03.wav")
    }
    _engine_start = _make_player("EngineStartAudio", null, -7.0, false)
    _brake = _make_player("BrakeAudio", _load_audio("res://assets/audio/vehicles/brake_squeal.wav"), -13.0, false)
    _skid = _make_player("TireSkidAudio", _load_audio("res://assets/audio/vehicles/tire_skid_loop.wav"), -10.0, true)

func _load_audio(source_path: String) -> AudioStreamWAV:
    var stream := AudioStreamWAV.load_from_file(source_path)
    if stream == null:
        push_warning("Optional vehicle audio could not be loaded: %s" % source_path)
    return stream

func _make_player(player_name: String, stream_value: AudioStream, volume: float, should_loop: bool) -> AudioStreamPlayer3D:
    var player := AudioStreamPlayer3D.new()
    player.name = player_name
    player.volume_db = volume
    player.max_distance = 55.0
    player.unit_size = 8.0
    if stream_value == null:
        add_child(player)
        return player
    var configured_stream := stream_value.duplicate() as AudioStreamWAV
    if should_loop:
        configured_stream.loop_mode = AudioStreamWAV.LOOP_FORWARD
    player.stream = configured_stream
    add_child(player)
    return player

func _process(_delta: float) -> void:
    var vehicle := get_parent()
    if not is_instance_valid(vehicle):
        return
    var speed := absf(float(vehicle.get("speed")))
    var running := bool(vehicle.get("drive_enabled")) and float(vehicle.get("fuel_percent")) > 0.0
    if running and not _was_running:
        var vehicle_class_value: Variant = vehicle.get("vehicle_class")
        var vehicle_class := "family" if vehicle_class_value == null or str(vehicle_class_value).is_empty() else str(vehicle_class_value)
        var start_stream := _engine_start_stream_for_class(vehicle_class)
        if start_stream != null:
            _engine_start.stream = start_stream.duplicate() as AudioStreamWAV
            _engine_start.play()
    elif not running and _engine_start.playing:
        _engine_start.stop()
    _was_running = running
    if running:
        if not _engine.playing:
            _engine.play()
        _engine.pitch_scale = clampf(0.78 + speed / 52.0, 0.78, 1.75)
        var engine_volume := lerpf(-15.0, -5.0, clampf(speed / 38.0, 0.0, 1.0))
        if _engine_start.playing:
            engine_volume = minf(engine_volume, -12.0)
        _engine.volume_db = engine_volume
    elif _engine.playing:
        _engine.stop()

    var braking := (bool(vehicle.get("brake_held")) or bool(vehicle.get("handbrake_held"))) and speed > 7.0
    if braking and not _was_braking and not _brake.playing:
        _brake.play()
    _was_braking = braking

    var skidding := bool(vehicle.get("handbrake_held")) and speed > 9.0
    if skidding:
        if not _skid.playing:
            _skid.play()
        _skid.pitch_scale = clampf(0.82 + speed / 65.0, 0.82, 1.35)
        _skid.volume_db = lerpf(-18.0, -7.0, clampf(speed / 32.0, 0.0, 1.0))
    elif _skid.playing:
        _skid.stop()


func _engine_start_stream_for_class(vehicle_class: String) -> AudioStreamWAV:
    var category := "family"
    if vehicle_class in ["bus", "truck", "delivery", "ambulance", "army", "republican_guard"]:
        category = "heavy"
    elif vehicle_class in ["sports", "sport", "motorcycle", "motorbike", "bike"]:
        category = "sport"
    return _engine_start_streams.get(category) as AudioStreamWAV
