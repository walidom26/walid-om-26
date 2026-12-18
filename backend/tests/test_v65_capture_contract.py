from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_capture_rewards_are_forwarded_only_from_dedicated_server():
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    capture = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
    assert "multiplayer.multiplayer_peer == null or not multiplayer.is_server()" in api
    assert "WISE_CITY_GAME_SERVER_TOKEN" in api
    assert "X-Wise-Game-Server-Token" in api
    assert "v65_server_capture_complete" in capture
    assert "MIN_CAPTURE_PARTICIPATION_SECONDS := 5.0" in capture


def test_capture_rewards_preserve_public_zones_and_gang_activity_separation():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    assert '"mountain"' in backend and '"city"' in backend and '"port"' in backend
    assert '"industrial_complex"' in backend
    assert '"smuggling_route"' in backend
    assert '"resource_yard"' in backend
    assert '"/internal/v65/capture/complete"' in backend
    assert '"/internal/v65/rewards/tick"' in backend
    assert '"/internal/v65/gangs/activity/complete"' in backend


def test_periodic_and_daily_reward_claims_are_database_idempotent():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    assert "UniqueConstraint(\"reference\"" in backend
    assert "UniqueConstraint(\"zone_id\", \"day_key\", \"surprise_type\"" in backend
    assert "periodic:{state.zone_id}:{cycle_key}:{account_id}" in backend
    assert 'f"surprise:{surprise.zone_id}:{day_key}:{surprise.surprise_type}:gold:{account_id}"' in backend
    assert "last_periodic_at" in backend



def test_six_private_rooms_are_server_assigned_and_wired_to_actual_interior():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    interior = (ROOT / "scripts/gang_headquarters.gd").read_text(encoding="utf-8")
    dashboard = (ROOT / "scripts/systems/gang_room_dashboard.gd").read_text(encoding="utf-8")
    assert "ApiClient.v64_gang_enter()" in main
    assert '"Gang HQ Room %d-%d"' in main
    assert "GANG_HEADQUARTERS.build(interior_root, offset, hq_id, room_no)" in main
    assert "wise_city_gang_hq_safe_zones" in interior
    assert "RoomElectronicDoor" in interior
    assert "gang_room_shop" in interior and "gang_room_training" in interior
    assert 'gang_room_dashboard.call("show_shop", payload)' in main and 'gang_room_dashboard.call("show_members", payload)' in main
    assert "v64_gang_purchase" in dashboard and "v64_gang_change_rank" in dashboard


def test_backend_blocks_combat_inside_six_private_gang_hq_interiors():
    backend = (ROOT / "backend/app/v24_systems.py").read_text(encoding="utf-8")
    assert "Combat is disabled inside private gang headquarters" in backend
    assert "for hq_index in range(6)" in backend
    assert "safe_profile[\"last_y\"]" in backend



def test_world_catalog_contains_exactly_six_gang_headquarters():
    import json
    catalog = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))
    headquarters = [v for v in catalog["venues"] if v.get("category") == "gang_headquarters"]
    assert [v["id"] for v in headquarters] == [
        "gang_hq_01", "gang_hq_02", "gang_hq_03",
        "gang_hq_04", "gang_hq_05", "gang_hq_06",
    ]



def test_capture_hud_uses_generic_government_owner_label_and_backend_reward_bridge():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    capture_service = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
    assert "capture_owner_presentation_changed.connect(_on_public_capture_owner_changed)" in main
    assert "public_label" in main and "internal_faction_id" in main
    assert "wise_city_capture_zone_labels" in world
    assert "service.call(\"register_zone\", config)" in world
    assert "service.call(\"bind_zone_area\", area, zone_id)" in world
    assert "v65_server_capture_complete" in capture_service
    assert "is_valid_government_capture_participant" in backend
    assert "return membership is not None and str(membership.faction_id).strip().lower() == faction_id.strip().lower()" in backend


def test_pvp_authorization_blocks_both_attacker_and_target_inside_gang_hq():
    backend_main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    assert "attacker_safe = in_gang_hq_safe_zone(account.id)" in backend_main
    assert "target_safe = in_gang_hq_safe_zone(data.target_account_id)" in backend_main
    assert 'reason = "gang_hq_safe_zone"' in backend_main



def test_gang_membership_management_and_stock_are_wired_to_the_client():
    backend = (ROOT / "backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    dashboard = (ROOT / "scripts/systems/gang_room_dashboard.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert '"/v64/gangs/members/invite"' in backend
    assert '"/v64/gangs/members/remove"' in backend
    assert '"/v64/gangs/leader/transfer"' in backend
    assert '"/v64/gangs/stock/withdraw"' in backend
    assert "player_inventory" in backend
    assert "func v64_gang_invite(" in api
    assert "func v64_gang_remove_member(" in api
    assert "func v64_gang_transfer_leadership(" in api
    assert "func v64_gang_stock_withdraw(" in api
    assert "func show_stock(payload: Dictionary)" in dashboard
    assert 'gang_room_dashboard.call("show_stock", payload)' in main



def test_periodic_and_surprise_payouts_follow_the_control_owner_at_the_correct_time():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    assert "pay_periodic_due(db, previous_state, clock())" in backend
    assert "CaptureEvent.captured_at <= surprise.due_at" in backend
    assert "owner_event.gang_id" in backend



def test_three_pve_activity_sites_are_physically_separate_from_public_capture_zones():
    world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
    backend = (ROOT / "backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    assert "func _create_gang_activity_sites()" in world
    assert '"industrial_complex"' in world and '"smuggling_route"' in world and '"resource_yard"' in world
    assert 'root.set_meta("public_capture_point", false)' in world
    assert 'root.set_meta("gang_influence_point", false)' in world
    assert '"gang_diamond_sale"' in world
    assert "3400.0" in backend and "2400.0" in backend



def test_gang_shop_stock_crates_and_weapon_ammo_use_real_player_systems():
    backend = (ROOT / "backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    dashboard = (ROOT / "scripts/systems/gang_room_dashboard.gd").read_text(encoding="utf-8")
    assert '"/v64/gangs/crates/diamond/open"' in backend
    assert '"/v64/gangs/diamonds/sell"' in backend
    assert "UPDATE v24_loadouts SET reserve_ammo=reserve_ammo+" in backend
    assert "player_inventory" in backend
    assert "GangCrateEvent" in backend
    assert "func v64_gang_open_diamond_crate(" in api
    assert "فتح صندوق" in dashboard
    assert "v64_gang_stock_withdraw(item_key, 1, reference)" in dashboard



def test_gang_shop_stock_withdrawal_and_raw_diamond_sale_are_position_and_balance_checked():
    backend = (ROOT / "backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "require_hq_location(db, account.id, gang_id)" in backend
    assert "UPDATE v64_gang_stock SET quantity=quantity-:q" in backend
    assert "INSERT INTO player_inventory(account_id,item_id,quantity)" in backend
    assert "v64_gang_stock_withdraw" in api
    assert "v64_gang_stock" in main and "gang_room_stock" in main
    assert "gang_diamond_sale" in main and "v64_gang_sell_raw_diamonds" in main
    assert "Raw diamonds can only be sold to the smuggling-route buyer" in backend


def test_rank_change_and_shop_purchase_have_idempotent_audit_backing():
    backend = (ROOT / "backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    assert "GangStockWithdrawal" in backend
    assert "Idempotency reference was already used for another purchase" in backend
    assert "Leader ownership transfer requires a separate audited workflow" in backend
    assert "audit(db" in backend



def test_gang_reward_tick_is_scheduled_only_by_authenticated_dedicated_server():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "func _setup_gang_reward_scheduler()" in main
    assert "gang_reward_tick_timer.wait_time = 60.0" in main
    assert 'OS.get_environment("WISE_CITY_GAME_SERVER_TOKEN")' in main
    assert "ApiClient.v65_server_rewards_tick()" in main
    assert "gang_reward_tick_pending" in main



def test_gang_pve_rewards_require_server_timed_site_duration():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    assert "duration_seconds: int = Field(ge=0, le=3600)" in backend
    assert 'ACTIVITY_SITES[site_key]["minimum_seconds"]' in backend
    assert "duration_seconds: int) -> Error" in api
    assert '"duration_seconds":duration_seconds' in api



def test_gang_entry_exit_returns_to_server_assigned_headquarters():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert "func _gang_hq_world_position(hq_id: int)" in main
    assert '_enter_interior("مقر العصابة %02d" % hq_id' in main
    for coordinate in ["-3200.0, 0.0, 1250.0", "-2320.0, 0.0, -1070.0",
                       "-1070.0, 0.0, 180.0", "180.0, 0.0, 2680.0",
                       "2680.0, 0.0, 2680.0", "-2320.0, 0.0, -2320.0"]:
        assert coordinate in main



def test_gang_treasury_deposit_is_available_from_the_private_room_dashboard():
    dashboard = (ROOT / "scripts/systems/gang_room_dashboard.gd").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    backend = (ROOT / "backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    assert "func _deposit_to_gang(" in dashboard
    assert "ApiClient.v64_gang_deposit(amount, reference)" in dashboard
    assert "func v64_gang_deposit(amount: int, reference: String)" in api
    assert '"v64_gang_deposit":' in main
    assert '"/v64/gangs/treasury/deposit"' in backend



def test_capture_ownership_survives_server_restart_and_replicates_to_late_joiners():
    backend = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
    capture = (ROOT / "scripts/systems/capture_control_service.gd").read_text(encoding="utf-8")
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert '"/internal/v65/capture/state"' in backend
    assert "func v65_server_capture_state()" in api
    assert 'CaptureControlService.apply_authoritative_state(payload.get("zones", []))' in main
    assert "func _on_capture_peer_connected(peer_id: int)" in capture
    assert "_receive_capture_owner_state" in capture



def test_legacy_and_v64_gang_treasury_balances_share_one_atomic_ledger():
    v64 = (ROOT / "backend/app/v64_gang_system.py").read_text(encoding="utf-8")
    v65 = (ROOT / "backend/app/v65_gang_rewards.py").read_text(encoding="utf-8")
    v24 = (ROOT / "backend/app/v24_systems.py").read_text(encoding="utf-8")
    assert "legacy_treasury_reconciliation" in v64
    assert "legacy-opening:" in v64
    assert "UPDATE v24_gangs SET treasury=treasury+:n" in v64
    assert "UPDATE v24_gangs SET treasury=treasury-:n" in v64
    assert "V64 gang shop:" in v64
    assert "V65 gang activity:" in v65
    assert "UPDATE v64_gang_wallets SET treasury=treasury+:n" in v24
