"""Regression tests for exact private gang HQ room exit routing."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_room_exit_is_bound_to_the_exact_hq_and_room():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "exit_area.body_entered.connect(_on_gang_room_exit_body_entered.bind(hq_no, room_no))" in source
    assert "func _on_gang_room_exit_body_entered(body: Node3D, hq_no: int, room_no: int)" in source
    assert "exit_gang_hq(body, hq_no, room_no)" in source


def test_room_exit_does_not_guess_room_by_proximity():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    start = source.index("func exit_gang_hq(body: Node3D, hq_no: int, room_no: int)")
    end = source.find("\n\nfunc ", start + 1)
    block = source[start:end if end >= 0 else len(source)]
    assert 'int(room.get_meta("hq_no", 0)) != hq_no' in block
    assert 'int(room.get_meta("room_no", 0)) != room_no' in block
    assert "distance_to(room.global_position)" not in block
