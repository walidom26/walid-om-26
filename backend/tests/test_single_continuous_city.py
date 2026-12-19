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


def test_exactly_three_capture_territories_and_six_main_gang_headquarters():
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
    assert 'hq.set_meta("hq_id", venue_number)' in hq_builder
    assert 'hq.set_meta("gang_capacity", 6)' in hq_builder
    assert "gang_safehouses" not in world
    gang_system = Path("backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    assert "HQ_COUNT = 6" in gang_system and "ROOMS_PER_HQ = 6" in gang_system
    assert 'func _build_gang_activity_sites()' in main
    assert '"industrial_complex"' in main and '"smuggling_route"' in main and '"resource_yard"' in main
    assert '"gang_influence_site"' in world

def test_three_capture_squares_match_city_mountain_and_port_authority():
    world = Path("scripts/world_expansion.gd").read_text(encoding="utf-8")
    main = Path("scripts/main.gd").read_text(encoding="utf-8")
    legacy_gang_nodes = Path("backend/app/main.py").read_text(encoding="utf-8")
    backend = Path("backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    # Public capture circles are fixed, separately named and never re-used as gang activity sites.
    capture_builder = world.split("func _create_onestate_capture_points() -> void:", 1)[1].split("func _create_gang_influence_points", 1)[0]
    assert '"center":Vector3(-3500.0, 0.0, -2700.0)' in capture_builder, "mountain capture center matches the built mountain circle"
    assert '"center":Vector3(0.0, 0.0, 0.0)' in capture_builder, "city capture center matches the built city circle"
    assert '"center":Vector3(-4200.0, 0.0, 0.0)' in capture_builder, "port capture center matches the port island circle"
    assert 'world_expansion.call("build_world")' in main
    assert '"mountain": (-3500.0, -2700.0, 45.0)' in backend
    assert '"city": (0.0, 0.0, 37.5)' in backend
    assert '"port": (-4200.0, 0.0, 50.0)' in backend
    assert '"industrial_complex"' in backend and '"smuggling_route"' in backend and '"resource_yard"' in backend
    # Legacy labels remain only for one-time migration of old saves, never as active zones.
    migration = legacy_gang_nodes.split("legacy_keys = {", 1)[1].split("}", 1)[0]
    active_source = legacy_gang_nodes.split("legacy_keys = {", 1)[0]
    assert '"harbor_yard":' in migration and '"desert_relay":' in migration
    assert '"harbor_yard":' not in active_source
    assert '"desert_relay":' not in active_source
