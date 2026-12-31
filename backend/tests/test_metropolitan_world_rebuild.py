from pathlib import Path


def test_legacy_biome_sectors_are_removed_from_world_map():
    source = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    for obsolete in ('"desert": Vector3', '"winter": Vector3', '"mountain_base": Vector3'):
        assert obsolete not in source
    assert "CITY_NEIGHBORHOOD_COUNT := 5" in source
    assert "func _create_city_neighborhood" in source


def test_world_root_no_longer_generates_legacy_box_district_map():
    source = Path("scripts/main.gd").read_text(encoding="utf-8")
    start = source.index("func _build_city() -> void:")
    end = source.index("\nfunc _streetlight", start)
    city_builder = source[start:end]
    assert "build_world" in city_builder
    assert 'Vector3(560, 0.8, 560)' not in city_builder
    assert "_build_outer_districts()" not in city_builder


def test_current_gang_hq_layout_is_six_buildings_for_36_gangs():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    builder = world.split("func _create_six_gang_headquarters() -> void:", 1)[1].split(
        "func _create_gang_room_routing_anchors", 1
    )[0]
    assert builder.count('"id":"gang_hq_') == 6
    assert 'hq.set_meta("gang_capacity", 6)' in builder
    assert 'hq.set_meta("private_room_count", 6)' in builder
    assert "for room_no in range(1, 7)" in world

    membership = Path("backend/app/v80_gang_membership.py").read_text(encoding="utf-8")
    assert '"member_limit": 25' in membership

    layout = Path("docs/V53_76_5KM2_WORLD_LAYOUT_AR.md").read_text(encoding="utf-8")
    assert "ستة" in layout or "six" in layout.lower()
    assert "36" in layout
    assert "25" in layout
    assert "exactly ten unique gang HQs" not in layout
    assert "gang_hq_10" not in layout


def test_gang_private_rooms_are_isolated_and_inactive_until_authorized_entry():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    room_builder = world.split("func _create_gang_room_interior(", 1)[1].split(
        "func _gang_room_asset(", 1
    )[0]
    routing = world.split("func _create_gang_room_routing_anchors(", 1)[1].split(
        "func get_gang_room_spawn(", 1
    )[0]
    spawn_lookup = world.split("func get_gang_room_spawn(", 1)[1].split(
        "func activate_gang_room(", 1
    )[0]
    activation = world.split("func activate_gang_room(", 1)[1].split(
        "func set_gang_training_active(", 1
    )[0]

    # Six HQs × six rooms, with room centers separated beyond the 28 × 20 m shell.
    assert "for room_no in range(1, 7)" in routing
    assert "12000.0 + float(hq_no - 1) * 320.0" in routing
    assert "12000.0 + float(room_no - 1) * 48.0" in routing
    assert "safe_box.size = Vector3(27.0, 8.0, 19.0)" in room_builder
    assert 'room.visible = false' in room_builder
    assert 'room.set_meta("gang_id_server_authoritative", true)' in room_builder
    assert "get_nodes_in_group(\"gang_private_room_interior\")" in spawn_lookup
    assert "_gang_hq_room_spawns.get(\"%d:%d\"" in spawn_lookup
    assert "room.visible = active" in activation
    assert "_set_gang_room_runtime_enabled(room, active)" in activation
    assert "_set_gang_room_runtime_enabled(room, false)" in room_builder
