"""World contract: exactly six gang HQ buildings and six private routing anchors per HQ."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_world_catalog_contains_exactly_six_gang_headquarters():
    catalog = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))
    hqs = [v for v in catalog["venues"] if v.get("category") == "gang_headquarters"]
    assert [v["id"] for v in hqs] == [f"gang_hq_{i:02d}" for i in range(1, 7)]


def test_world_builder_creates_six_room_anchors_per_hq():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "_create_six_gang_headquarters()" in source
    assert "func _create_six_gang_headquarters()" in source
    assert "func _create_gang_room_routing_anchors(hq: Node3D, venue_id: String)" in source
    assert "for room_no in range(1, 7)" in source
    assert 'hq.set_meta("private_room_count", 6)' in source
    assert "_create_ten_gang_headquarters()" not in source
