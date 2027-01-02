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


def test_v96_diamond_roster_is_not_misrepresented_as_a_completed_heist():
    main_game = read("scripts/main.gd")
    module = read("backend/app/v96_live_events.py")
    dashboard = read("scripts/systems/v26_social_dashboard.gd")
    main_game = read("scripts/main.gd")
    main_game = read("scripts/main.gd")
    assert '"playable_objectives_enabled": False' in module
    assert "أهداف الخزنة والاستخراج ليست مفعلة بعد" in dashboard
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
