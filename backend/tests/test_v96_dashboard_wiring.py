from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_v96_event_circuit_is_registered_and_exposed_to_godot():
    backend = read("backend/app/main.py")
    module = read("backend/app/v96_live_events.py")
    api = read("scripts/systems/api_client.gd")
    dashboard = read("scripts/systems/v26_social_dashboard.gd")
    main_game = read("scripts/main.gd")

    assert "register_v96_live_events(" in backend
    assert "serialized_write_db_dep" in backend[backend.index("register_v96_live_events("):]
    for route in (
        "/v96/events/schedule",
        "/v96/events/{event_key}/register",
        "/v96/events/{event_key}/check-in",
        "/v96/events/{event_key}/advance",
        "/v96/events/{event_key}/claim",
        "/v96/events/{event_key}/roster",
    ):
        assert route in module

    for method in (
        "fetch_v96_live_event_schedule",
        "fetch_v96_live_event_history",
        "register_v96_live_event",
        "checkin_v96_live_event",
        "advance_v96_live_event",
        "claim_v96_live_event_reward",
        "fetch_v96_live_event_roster",
    ):
        assert f"func {method}(" in api

    assert "ApiClient.fetch_v96_live_event_schedule()" in dashboard
    assert "_v96_register_selected()" in dashboard
    assert "_v96_checkin_selected()" in dashboard
    assert "_v96_advance_selected()" in dashboard
    assert "_v96_claim_selected()" in dashboard
    assert 'operation.begins_with("v96_")' in dashboard
    assert "signal event_waypoint_requested" in dashboard
    assert "event_waypoint_requested.emit(true" in dashboard
    assert 'connect("event_waypoint_requested", _on_live_event_waypoint_requested)' in main_game
    assert "LiveEventGoldRing" in main_game
    assert "ActiveLiveEventWaypoint" in main_game


def test_v96_diamond_heist_is_playable_and_server_authoritative():
    module = read("backend/app/v96_live_events.py")
    dashboard = read("scripts/systems/v26_social_dashboard.gd")
    main_game = read("scripts/main.gd")
    world_builder = read("scripts/systems/diamond_facility_world.gd")
    assert '"playable_objectives_enabled": True' in module
    assert "عملية الألماس قابلة للعب بعد التسجيل واكتمال الفريق" in dashboard
    assert '@app.post("/v96/diamond/interact")' in module
    assert "def diamond_live_position(" in module
    assert 'action_text.begins_with("diamond_")' in main_game
    assert 'ApiClient.interact_v96_diamond(interaction_key, "", diamond_event_date)' in main_game
    assert "INTERACTION_ZONE_CATALOG.make_custom_zone" in world_builder
    registration = module[module.index("def v96_register_event"):module.index("def v96_advance_event_objective")]
    assert '"event_date": chosen_date' in registration
    assert '"occurrence_key": event["occurrence_key"]' in registration
    assert '"playable_objectives_enabled": True' in registration
    world_entry = main_game[main_game.index("func _on_player_entered_world"):main_game.index("func _show_map_from_phone")]
    history_restore = main_game[main_game.index('if operation == "v96_event_history"'):main_game.index('if operation == "v96_diamond_state"')]
    assert 'ApiClient.fetch_v96_live_event_history()' in world_entry
    assert 'str(payload.get("game_time", "")).substr(0, 10)' in history_restore
    assert 'saved_event_date != server_game_date' in history_restore
    assert '_start_diamond_state_poll(saved_event_date)' in history_restore
    assert 'var diamond_event_date := ""' in main_game
    assert '_start_diamond_state_poll(str(payload.get("event_date", "")))' in main_game
    assert 'ApiClient.fetch_v96_diamond_state(diamond_event_date)' in main_game
    assert 'diamond_error_text.contains("الفريق غير مكتمل")' in main_game
    assert "سيُعاد التحقق تلقائياً" in main_game
    assert "reward_claimed" in module
    assert "DIAMOND_REQUIRED_ACTIVITIES" in module
    assert '"gang_supply_intercept"' in module
    assert '"joint_faction_operations"' in module
    assert '"city_supply_convoy"' in module
    assert "MISSION_ROUTES" in module
    assert "changed = db.execute(text(\"\"\"UPDATE v96_event_participants" in module
    assert "crew_count" in module and "تتطلب المهمة تسجيل عضوين" in module
    assert "while profile.xp >= profile.level * 1000" in module
    assert '"min_participants": 3' in module
    assert '"max_participants": 40' in module
    assert "team_size" in module and "participant_count" in module
    assert "تبدأ القافلة بمشاركة ثلاثة لاعبين على الأقل" in module
    assert '"x": 14.0, "y": 0.0, "z": -14.0' in module
    assert "SCROLL_MODE_DISABLED" in dashboard
    assert "event_waypoint_requested.emit(true" in dashboard
    assert "LiveEventGoldRing" in main_game
