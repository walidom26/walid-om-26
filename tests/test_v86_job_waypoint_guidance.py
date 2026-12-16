"""V86 source contract for actor-relative civilian job GPS guidance."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "scripts" / "main.gd"


def test_job_waypoint_hud_is_created_and_updated_during_gameplay():
    source = MAIN.read_text(encoding="utf-8")
    assert 'job_waypoint_label.name = "CivilianJobWaypointHUD"' in source
    assert "func _update_job_waypoint_hud() -> void:" in source
    assert "_update_job_waypoint_hud()" in source
    assert "ApiClient.active_v22_job_waypoint" in source


def test_waypoint_bearing_is_relative_to_actor_rotation_and_godot_forward_axis():
    source = MAIN.read_text(encoding="utf-8")
    assert "func _job_waypoint_direction(actor: Node3D" in source
    assert "atan2(offset.x, -offset.y)" in source
    assert "wrapf(world_bearing + actor.global_rotation.y, -PI, PI)" in source


def test_guidance_covers_arrival_and_all_relative_directions():
    source = MAIN.read_text(encoding="utf-8")
    assert "if distance <= 3.0:" in source
    for glyph in ["✓", "↑", "↓", "↗", "→", "↖", "←"]:
        assert glyph in source
    assert "ApiClient.active_v22_job_stage + 1" in source


def test_guidance_follows_the_vehicle_when_the_player_is_driving():
    source = MAIN.read_text(encoding="utf-8")
    assert "vehicle if in_vehicle and is_instance_valid(vehicle) else player" in source
