extends Node
## Canonical WISE CITY game clock. Internally synchronized to Algeria's current UTC+01:00 civil time.
## UI must label this simply as "توقيت اللعبة".
const GAME_UTC_OFFSET_SECONDS := 3600
var _server_clock_enabled := false
var _server_day_seconds := 0.0
var _server_sync_ticks := 0

func unix_time() -> int:
    return int(Time.get_unix_time_from_system())

func set_server_day_seconds(value: int) -> void:
    _server_day_seconds = float(posmod(value, 86400))
    _server_sync_ticks = Time.get_ticks_msec()
    _server_clock_enabled = true

func use_local_time() -> void:
    _server_clock_enabled = false

func datetime_dict() -> Dictionary:
    # Godot 4.7 accepts a single Unix timestamp; shift it before conversion.
    var result: Dictionary = Time.get_datetime_dict_from_unix_time(unix_time() + GAME_UTC_OFFSET_SECONDS)
    if _server_clock_enabled:
        var elapsed: float = maxf(0.0, float(Time.get_ticks_msec() - _server_sync_ticks) / 1000.0)
        var day_seconds := posmod(int(floor(_server_day_seconds + elapsed)), 86400)
        result["hour"] = int(day_seconds / 3600)
        result["minute"] = int((day_seconds % 3600) / 60)
        result["second"] = day_seconds % 60
    return result

func date_text() -> String:
    var value := datetime_dict()
    return "%02d/%02d/%04d" % [int(value.day), int(value.month), int(value.year)]

func time_text(include_seconds: bool = true) -> String:
    var value := datetime_dict()
    if include_seconds:
        return "%02d:%02d:%02d" % [int(value.hour), int(value.minute), int(value.second)]
    return "%02d:%02d" % [int(value.hour), int(value.minute)]

func label_text() -> String:
    return "توقيت اللعبة"
