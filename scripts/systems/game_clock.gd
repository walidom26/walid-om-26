extends Node
## Canonical WISE CITY game clock. Internally synchronized to Algeria's current UTC+01:00 civil time.
## UI must label this simply as "توقيت اللعبة".
const GAME_UTC_OFFSET_SECONDS := 3600

func unix_time() -> int:
    return int(Time.get_unix_time_from_system())

func datetime_dict() -> Dictionary:
    # Godot 4.7 accepts a single Unix timestamp; shift it before conversion.
    return Time.get_datetime_dict_from_unix_time(unix_time() + GAME_UTC_OFFSET_SECONDS)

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
