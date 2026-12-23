extends Node
## V49: adaptive ambient sound bed for time-of-day and server-authoritative weather.
## The city ambience sample is optional; gameplay must continue if audio is unavailable.

const AMBIENCE_PATH := "res://assets/audio/world/city_ambience_loop.wav"
const DAY_VOLUME_DB := -25.0
const NIGHT_VOLUME_DB := -22.0
const RAIN_VOLUME_DB := -28.0
const STORM_VOLUME_DB := -32.0
const THUNDER_PATH := "res://assets/audio/library/instrictlogic/foley-weather-environment/thunder-01-866df3e6.ogg"

var _player: AudioStreamPlayer
var _target_volume_db := DAY_VOLUME_DB
var _current_volume_db := DAY_VOLUME_DB
var _world_hour := 12.0
var _weather := "clear"
var _thunder_player: AudioStreamPlayer
var _thunder_timer := 0.0
var _was_storm := false
var _rng := RandomNumberGenerator.new()

func _ready() -> void:
	_rng.randomize()
	var thunder_stream := load(THUNDER_PATH) as AudioStream
	if thunder_stream != null:
		_thunder_player = AudioStreamPlayer.new()
		_thunder_player.name = "DistantThunder"
		_thunder_player.stream = thunder_stream
		_thunder_player.volume_db = -18.0
		_thunder_player.bus = "Master"
		add_child(_thunder_player)
	else:
		push_warning("Optional thunder ambience could not be loaded: %s" % THUNDER_PATH)
	var city_stream := load(AMBIENCE_PATH) as AudioStreamWAV
	if city_stream == null:
		push_warning("Optional city ambience could not be loaded; continuing without it.")
		return
	_player = AudioStreamPlayer.new()
	_player.name = "CityAmbience"
	var loop_stream := city_stream.duplicate() as AudioStreamWAV
	loop_stream.loop_mode = AudioStreamWAV.LOOP_FORWARD
	_player.stream = loop_stream
	_player.volume_db = DAY_VOLUME_DB
	_player.bus = "Master"
	add_child(_player)
	_player.play()

## Called with the same authoritative clock/weather state used by the world visuals.
func set_world_state(hour: float, weather: String) -> void:
	var previous_storm := _weather == "storm"
	_world_hour = fposmod(hour, 24.0)
	_weather = weather.strip_edges().to_lower()
	if _weather == "storm" and not previous_storm:
		_thunder_timer = _rng.randf_range(7.0, 16.0)
	elif _weather != "storm":
		_thunder_timer = 0.0
		if is_instance_valid(_thunder_player) and _thunder_player.playing:
			_thunder_player.stop()
	var night_factor := 1.0 - clampf(sin((_world_hour - 6.0) * PI / 12.0) * 0.5 + 0.5, 0.0, 1.0)
	_target_volume_db = lerpf(DAY_VOLUME_DB, NIGHT_VOLUME_DB, night_factor)
	match _weather:
		"rain", "snow", "fog":
			_target_volume_db = minf(_target_volume_db, RAIN_VOLUME_DB)
		"storm":
			_target_volume_db = STORM_VOLUME_DB
		_:
			pass

func _process(delta: float) -> void:
	if _weather == "storm" and is_instance_valid(_thunder_player):
		_thunder_timer -= delta
		if _thunder_timer <= 0.0 and not _thunder_player.playing:
			_thunder_player.play()
			_thunder_timer = _rng.randf_range(24.0, 46.0)
	if not is_instance_valid(_player):
		return
	_current_volume_db = lerpf(_current_volume_db, _target_volume_db, 1.0 - exp(-1.8 * delta))
	_player.volume_db = _current_volume_db
	if not _player.playing:
		_player.play()
