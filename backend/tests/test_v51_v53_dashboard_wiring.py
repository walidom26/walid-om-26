from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_v51_activity_board_and_v53_storefront_dashboard_are_wired():
    main = read("scripts/main.gd")
    api = read("scripts/systems/api_client.gd")
    dashboard = read("scripts/systems/business_dashboard.gd")
    assert "BUSINESS_DASHBOARD" in main
    assert "business_dashboard.configure(player)" in main
    assert "_build_activity_board_panel(root)" in main
    assert "func _render_activity_board(payload: Dictionary)" in main
    assert 'ApiClient.v51_activity_board()' in main
    assert "func fetch_v53_business_catalog()" in api
    assert "func fetch_v53_public_businesses()" in api
    assert "func v53_business_restock(" in api
    assert "func v53_business_purchase(" in api
    assert "func v53_business_sales(" in api
    assert "تفاعل مع المحل" in dashboard


def test_v52_daily_missions_are_exposed_in_social_dashboard():
    social = read("scripts/systems/v26_social_dashboard.gd")
    api = read("scripts/systems/api_client.gd")
    assert 'ApiClient.fetch_v52_daily_missions()' in social
    assert 'ApiClient.claim_v52_daily_mission("two_civilian_jobs")' in social
    assert 'operation.begins_with("v52_")' in social
    assert "func _render_daily_missions(payload: Dictionary)" in social
    assert "mission_claim_button.disabled = claimed or not completed" in social
    assert 'if operation == "v52_daily_missions":' in social
    assert 'elif operation == "v52_daily_mission_claim":' in social
    assert "func fetch_v52_daily_missions()" in api
    assert "func claim_v52_daily_mission(" in api


def test_faction_api_client_methods_are_available():
    api = read("scripts/systems/api_client.gd")
    for method in (
        "fetch_v55_gang_mentorships",
        "v54_service_catalog",
        "v56_faction_facilities",
        "v56_training_catalog",
        "v57_active_faction_vehicle",
        "v57_faction_fleet_history",
    ):
        assert f"func {method}(" in api



def test_business_plots_have_physical_storefronts_and_transit_shelters():
    district = read("scripts/district_builder.gd")
    main = read("scripts/main.gd")
    for method in (
        "func _build_business_storefronts()",
        "func _build_transit_shelters()",
        "func _build_business_interior(",
    ):
        assert method in district
    assert "SHELTER_PATH" in district
    assert "Vector3(36, 0, 36)" in main
    assert "Vector3(-84, 0, -12)" in main
    assert "Vector3(108, 0, 12)" in main


def test_backend_storefront_locations_match_physical_plot_coordinates():
    import re

    backend = read("backend/app/v53_player_businesses.py")
    district = read("scripts/district_builder.gd")
    locations = {}
    for line in backend.splitlines():
        match = re.search(r'"([^"]+)": \{.*"x": (-?[0-9.]+), "z": (-?[0-9.]+)\}', line)
        if match:
            locations[match.group(1)] = (float(match.group(2)), float(match.group(3)))
    plots = {}
    for line in district.splitlines():
        match = re.search(r'\{"key":"([^"]+)".*"position":Vector3\((-?[0-9.]+), 0, (-?[0-9.]+)\)\}', line)
        if match:
            plots[match.group(1)] = (float(match.group(2)), float(match.group(3)))
    assert len(locations) == 9
    assert plots == locations
