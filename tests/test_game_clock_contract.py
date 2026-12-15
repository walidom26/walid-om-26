from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_canonical_game_clock_is_registered_and_uses_fixed_algeria_offset():
    project = (ROOT / "project.godot").read_text(encoding="utf-8")
    clock = (ROOT / "scripts/systems/game_clock.gd").read_text(encoding="utf-8")
    assert 'GameClock="*res://scripts/systems/game_clock.gd"' in project
    assert "GAME_UTC_OFFSET_SECONDS := 3600" in clock
    assert "return int(Time.get_unix_time_from_system())" in clock
    assert "return Time.get_datetime_dict_from_unix_time(unix_time() + GAME_UTC_OFFSET_SECONDS)" in clock
    assert "get_datetime_dict_from_unix_time(unix_time() + GAME_UTC_OFFSET_SECONDS, true)" not in clock
    assert 'return "توقيت اللعبة"' in clock


def test_game_clock_exposes_date_and_seconds_precision_time():
    clock = (ROOT / "scripts/systems/game_clock.gd").read_text(encoding="utf-8")
    assert 'func date_text() -> String:' in clock
    assert 'func time_text(include_seconds: bool = true) -> String:' in clock
    assert '%02d:%02d:%02d' in clock


def test_hud_displays_game_clock_and_world_lighting_uses_same_hour():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert 'game_clock_label.text = "%s  |  %s  %s"' in main
    assert "GameClock.label_text()" in main
    assert "GameClock.date_text()" in main
    assert "GameClock.time_text(true)" in main
    assert "var game_clock: Dictionary = GameClock.datetime_dict()" in main


def test_race_schedule_does_not_disclose_location_timezone_to_players():
    schedule = (ROOT / "backend/app/v56_weekly_race_schedule.py").read_text(encoding="utf-8")
    assert '"clock_label": "توقيت اللعبة"' in schedule
    assert '"timezone":' not in schedule
    assert '"timezone_offset":' not in schedule
    assert "بتوقيت اللعبة" in schedule


def test_game_clock_is_bottom_center_compact_and_non_blocking():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert 'game_clock_panel.name = "GameClockPanel"' in main
    assert "game_clock_panel.anchor_left = 0.5" in main
    assert "game_clock_panel.anchor_right = 0.5" in main
    assert "game_clock_panel.anchor_top = 1.0" in main
    assert "game_clock_panel.anchor_bottom = 1.0" in main
    assert "game_clock_panel.offset_top = -48" in main
    assert "game_clock_panel.offset_bottom = -12" in main
    assert "game_clock_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE" in main
    assert 'game_clock_label.add_theme_font_size_override("font_size", 13)' in main
