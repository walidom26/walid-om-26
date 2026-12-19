from pathlib import Path


def test_world_is_one_continuous_city_without_sectors_or_island_biomes():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    main = Path("scripts/main.gd").read_text(encoding="utf-8")
    forbidden = (
        "SECTOR_CENTERS", "_sector_roots", "_build_sector", "_unload_sector",
        "_update_loaded_sectors", "get_streaming_summary", "set_stream_focus",
        "_create_winter_city", "_create_desert_race_hub", "_create_mountain_base",
        "NorthWinterLand", "SouthDesertLand", "WinterPlaza",
    )
    for token in forbidden:
        assert token not in world, f"Legacy map architecture remains: {token}"
        assert token not in main, f"Legacy world call remains: {token}"
    assert '"single_continuous_city"' in world
    assert "ContinuousMetroMainland" in world
    assert "func _create_complete_city" in world


def test_airport_is_an_offshore_island_connected_by_long_sea_bridge():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "EasternAirportIsland" in world
    assert "OpenOcean" in world
    assert "جسر المطار البحري الطويل" in world
    assert '"airport_bridge_approx_length_m": 990.0' in world
    assert '"مدرج مطار وايز الدولي"' in world
    assert "airport_terminal_building.glb" in world
    assert "airport_control_tower.glb" in world
    assert "func _water_surface" in world
    assert "func _airport_bridge_height" in world
    assert "_airport_bridge_guardrail_segments" in world
    assert "_airport_bridge_guardrail_posts" in world


def test_port_is_on_the_opposite_western_coast_and_connected_to_city():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "WesternPortReclaimedCoast" in world
    assert "WesternHarborBasin" in world
    assert '"port_side": "west_opposite_airport"' in world


def test_city_scale_and_neighborhood_grid_are_expanded():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "WORLD_SIZE := Vector2(9000.0, 8500.0)" in world
    assert "MAINLAND_SIZE := Vector2(6800.0, 7000.0)" in world
    assert "CITY_NEIGHBORHOOD_SPACING := 1250.0" in world
    assert "CITY_NEIGHBORHOOD_COUNT := 5" in world
    assert "WORLD_SIZE" in world
    assert '"world_east_west_span_m": WORLD_SIZE.x' in world
    assert '"world_bounds_area_km2": 76.5' in world
    assert "func get_world_summary" in world


def test_airport_port_and_amusement_islands_have_open_water_gaps_and_bridges():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "AIRPORT_ISLAND_CENTER := Vector3(4100.0, 0.0, 0.0)" in world
    assert "AMUSEMENT_ISLAND_CENTER := Vector3(1750.0, 0.0, 3850.0)" in world
    assert '"airport_water_gap_m": AIRPORT_ISLAND_CENTER.x - AIRPORT_ISLAND_SIZE.x * 0.5 - MAINLAND_SIZE.x * 0.5' in world
    assert '"port_water_gap_m": -MAINLAND_SIZE.x * 0.5 - (PORT_COMPLEX_CENTER.x + PORT_COMPLEX_SIZE.x * 0.5)' in world
    assert '"amusement_water_gap_m": AMUSEMENT_ISLAND_CENTER.z - AMUSEMENT_ISLAND_SIZE.y * 0.5 - MAINLAND_SIZE.y * 0.5' in world
    assert '"جسر جزيرة الملاهي"' in world
    assert '"AmusementIsland"' in world


def test_exactly_three_capture_territories_and_six_gang_headquarters_with_six_rooms_each():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    main = Path("scripts/main.gd").read_text(encoding="utf-8")
    region_builder = world.split("func _register_region_catalog() -> void:", 1)[1].split("func _ensure_region_area", 1)[0]
    assert region_builder.count('"gang", Vector3(') == 3
    assert '"harbor_yard"' in region_builder
    assert '"desert_relay"' in region_builder
    assert '"north_market"' in region_builder
    hq_builder = world.split("func _create_six_gang_headquarters() -> void:", 1)[1].split("func _create_gang_hq_parking", 1)[0]
    assert hq_builder.count('"id":"gang_hq_') == 6
    assert 'hq.add_to_group("gang_headquarters")' in hq_builder
    assert 'hq.set_meta("gang_capacity", 6)' in hq_builder
    assert '_create_gang_hq_parking(venue_id' in hq_builder
    gang_system = Path("backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    assert "HQ_COUNT = 6" in gang_system
    assert "ROOMS_PER_HQ = 6" in gang_system
    assert "range(1, HQ_COUNT + 1)" in gang_system
    assert "range(1, ROOMS_PER_HQ + 1)" in gang_system
    assert 'func _build_gang_territory_zones()' in main

def test_three_capture_squares_match_city_mountain_and_port_authority():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    main = Path("scripts/main.gd").read_text(encoding="utf-8")
    backend = Path("backend/app/main.py").read_text(encoding="utf-8")
    # The world builder, client interaction markers and backend authority
    # must agree on all three capture centers.
    for source in (world, main):
        assert "Vector3(-4200" in source, "port capture square must be on the port island"
        assert "Vector3(0,0,-3200)" in source or "Vector3(0.0, 0.04, -3200.0)" in source, "mountain capture square must be north"
        assert "Vector3(0,0,0)" in source or "Vector3(0.0, 0.04, 0.0)" in source, "city capture square must be in the city"
    assert 'world_expansion.call("build_world")' in main
    assert '"harbor_yard": (-4200.0, 0.0, 120.0)' in backend
    assert '"desert_relay": (0.0, -3200.0, 120.0)' in backend
    assert '"north_market": (0.0, 0.0, 120.0)' in backend
