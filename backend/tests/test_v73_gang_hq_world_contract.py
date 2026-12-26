"""World contract: exactly six physical gang HQs, each with six private rooms."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_world_catalog_contains_six_gang_headquarters():
    catalog = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))
    hqs = [v for v in catalog["venues"] if v.get("category") == "gang_headquarters"]
    assert [v["id"] for v in hqs] == [f"gang_hq_{i:02d}" for i in range(1, 7)]


def test_world_builder_creates_six_room_anchors_per_primary_hq():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    assert "_create_six_gang_headquarters()" in source
    assert "func _create_six_gang_headquarters()" in source
    assert "func _create_gang_room_routing_anchors(hq: Node3D, venue_id: String)" in source
    assert "for room_no in range(1, 7)" in source
    assert 'hq.set_meta("hq_id", hq_no)' in source
    assert 'hq.set_meta("gang_capacity", 6)' in source
    assert 'hq.set_meta("private_room_count", 6)' in source

def test_private_rooms_have_real_interior_and_entry_exit_runtime():
    source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    for required in (
        "_create_gang_hq_entry_trigger",
        "_create_gang_room_interior",
        "_gang_room_asset",
        "GangHQMetalDetector",
        "GangHQSecurityNPC",
        "gang_private_room_interior",
        "GangRoomExit",
        "GangRoomSafeZone",
        "gang_training_moving_target",
        "TrainingTarget_02",
        "get_gang_room_spawn",
        "exit_gang_hq",
    ):
        assert required in source


def test_mobile_dashboard_and_main_scene_are_connected_to_server_authorized_entry():
    dashboard = (ROOT / "scripts/systems/gang_hq_dashboard.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    assert "func open_hq()" in dashboard
    assert "deposit_v73_gang_vault" in dashboard
    assert "start_v73_gang_training" in dashboard
    assert "claim_v73_gang_daily_reward" in dashboard
    assert "set_v80_gang_member_rank" in dashboard
    assert "change_v73_gang_rank" not in dashboard
    assert '"/v80/gangs/members/rank"' in api
    assert "rank_change" in dashboard
    assert "complete_v73_gang_activity_objective" in dashboard
    assert "fetch_v73_gang_active_activity" in dashboard
    assert "/v73/gangs/activities/active" in api
    assert "set_gang_activity_waypoint" in dashboard
    assert "/objectives/" in api
    assert '"/v73/gangs/hq/enter"' in api
    assert '"v73_gang_hq_enter"' in main
    assert 'GANG_HQ_DASHBOARD' in main
    assert 'GANG_INVITE_INBOX_SCRIPT' in main
    assert 'GangInviteInbox' in main
    assert "fetch_v81_gang_assets" in dashboard
    assert "transfer_v81_storage" in dashboard
    assert '"/v81/gangs/store/purchase"' in api
    backend_main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    assert "register_v81_gang_assets" in backend_main
    v73 = (ROOT / "backend/app/v73_gang_headquarters.py").read_text(encoding="utf-8")
    assert "Use V81 store purchase" in v73
    assert "fetch_v82_fleet_access" in dashboard
    assert "register_v82_gang_fleet_access" in backend_main
    assert "register_v83_gang_vehicle_driving" in backend_main
    main_script = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "get_active_vehicle_lease_token_for" in main_script

def test_gang_hq_and_leaderboards_are_isolated_per_game_server():
    source = (ROOT / "backend/app/v73_gang_headquarters.py").read_text(encoding="utf-8")
    assert "JOIN accounts gang_owner ON gang_owner.id=g.owner_account_id" in source
    assert "member_account.server_id=gang_owner.server_id" in source
    assert "WHERE gang_owner.server_id=:server" in source
    assert "member_account.server_id=:server" in source
    assert 'def require_gang(db, account_id):' in source



def test_gang_training_has_interactive_physics_targets_without_client_reward_authority():
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    dashboard = (ROOT / "scripts/systems/gang_hq_dashboard.gd").read_text(encoding="utf-8")
    backend = (ROOT / "backend/app/v73_gang_headquarters.py").read_text(encoding="utf-8")
    assert "func fire_gang_training_shot() -> Dictionary:" in world
    assert "PhysicsRayQueryParameters3D.create(ray_origin, ray_end, 4)" in world
    assert 'hitbox_body.collision_layer = 4' in world
    assert 'hitbox_body.add_to_group("gang_training_target_hitbox")' in world
    assert 'local_player.get_meta("gang_training_active", false)' in world
    assert 'body.set_meta("gang_safe_zone", false)' in world
    assert "set_gang_training_active(false)" in world
    assert '"إطلاق تدريبي • تصويب مركزي"' in dashboard
    assert 'world.call("fire_gang_training_shot")' in dashboard
    assert "لا تُرسل هذه النقاط للخادم" in dashboard
    assert "Engine-verified target events are a separate pending integration." in backend
    assert '"score_type": "attendance"' in backend
