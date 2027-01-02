from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_v97_routes_are_registered_after_live_world_and_document_wallet():
    main = read("backend/app/main.py")
    assert "from app.v97_training import register_v97" in main
    assert "register_v97(app, engine, current_account, db_dep, Profile, OwnedVehicle, live_world, authorize_vehicle_lease, VEHICLE_CATALOG)" in main
    assert main.index("register_v29(") < main.index("register_v97(")


def test_v97_training_uses_server_observed_pose_and_selected_server_scope():
    training = read("backend/app/v97_training.py")
    assert "live_world.last_pose.get(int(account.id))" in training
    assert "live_world.by_account.get(int(account.id))" in training
    assert 'room_name.startswith(str(account.server_id) + ":")' in training
    assert "time.monotonic() - float(pose[3])" in training
    assert "data.checkpoint_index != int(row[\"step_index\"])" in training
    assert "_distance(pose, DRIVING_CHECKPOINTS[data.checkpoint_index]) > 12.0" in training


def test_v97_driving_training_requires_live_owned_vehicle_lease_and_issues_existing_license():
    training = read("backend/app/v97_training.py")
    assert "OwnedVehicle.stored == False" in training
    assert "OwnedVehicle.lease_token.isnot(None)" in training
    assert "OwnedVehicle.lease_until > now" in training
    assert "OwnedVehicle.last_state_at >= now - 25" in training
    assert "authorize_vehicle_lease(db, vehicle, account.id, str(vehicle.lease_token), now, account.server_id)" in training
    assert 'allowed_categories = {"economy", "family", "sports", "luxury", "suv", "offroad", "pickup", "electric", "legendary"}' in training
    assert 'model.get("faction")' in training
    assert 'model.get("category") not in allowed_categories' in training
    assert 'authority != "owner"' in training
    assert "vehicle_position = (vehicle.world_x, vehicle.world_y, vehicle.world_z)" in training
    assert "_distance(vehicle_position, checkpoint_position) > 16.0" in training
    assert "_distance(pose, vehicle_position) > 8.0" in training
    assert "INSERT INTO v28_license_applications" in training
    assert "365 * 86400" in training


def test_v97_driving_license_is_server_scoped_in_civic_wallet_and_racing():
    civic = read("backend/app/v28_civic.py")
    training = read("backend/app/v97_training.py")
    documents = read("backend/app/documents_v29.py")
    racing = read("backend/app/v52_racing.py")
    assert "server_id VARCHAR(32) NOT NULL DEFAULT 'main'" in civic
    assert "ALTER TABLE v28_license_applications ADD COLUMN server_id" in civic
    assert "WHERE account_id=:a AND server_id=:s AND license_type=:t" in civic
    assert "WHERE id=:i AND server_id=:s" in civic
    assert "server_id=:server" in training
    assert "(account_id,server_id,license_type,status,exam_attempts" in training
    assert "WHERE account_id=:a AND server_id=:s ORDER BY id DESC" in documents
    assert "server_id=:s AND license_type='car'" in racing


def test_v97_dashboard_serializes_user_submissions_until_server_reply():
    dashboard = read("scripts/systems/v97_training_dashboard.gd")
    start = dashboard.split("func _on_primary_action", 1)[1].split(
        "func advance_checkpoint", 1
    )[0]
    checkpoint = dashboard.split("func advance_checkpoint", 1)[1].split(
        "func record_target_hit", 1
    )[0]
    target = dashboard.split("func record_target_hit", 1)[1].split(
        "func has_active_weapon_course", 1
    )[0]
    assert start.count("_action.disabled = true") >= 1
    assert "if err != OK:" in start and "_action.disabled = false" in start
    assert "_action.disabled = true" in checkpoint
    assert "_action.disabled = true" in target
    assert "operation == \"v97_training_start\"" in dashboard
    assert "operation == \"v97_training_checkpoint\"" in dashboard
    assert "operation == \"v97_training_target_hit\"" in dashboard
    assert "var _request_pending := false" in dashboard
    assert "if _request_pending:" in dashboard
    assert "_request_pending = true" in dashboard
    assert "_request_pending = false" in dashboard
    assert "انتظر رد الخادم قبل تغيير الدورة" in dashboard


def test_v97_start_preserves_any_active_course_instead_of_cancelling_progress():
    training = read("backend/app/v97_training.py")
    dashboard = read("scripts/systems/v97_training_dashboard.gd")
    start = training.split('@app.post("/v97/training/start")', 1)[1].split(
        '@app.post("/v97/training/checkpoint")', 1
    )[0]
    assert "SELECT id,course_id,expires_at FROM v97_training_sessions" in start
    assert "لديك جلسة" in start
    assert "SET status='expired'" in start
    assert "SET status='cancelled'" not in start
    assert "other_active_session" in dashboard
    assert "جلسة تدريب أخرى نشطة" in dashboard
    assert "_action.disabled = true" in dashboard


def test_v97_car_license_gate_exempts_motorcycles_and_only_allows_learner_spawns_at_school():
    main = read("backend/app/main.py")
    world = read("scripts/main.gd")
    assert "def _has_current_car_license" in main
    assert 'spec.get("category") == "motorcycle"' in main
    assert "def _has_active_driving_training" in main
    assert "def _is_at_driving_school" in main
    assert "not _has_active_driving_training(db, account, int(row.id), now)" in main
    assert "not (is_owner and _is_at_driving_school(account))" in main
    assert "learner_dispatch" in main
    assert "learner_x" in main
    assert "def _require_vehicle_driving_authority" in main
    assert "_require_vehicle_driving_authority(db, row, account, now)" in main
    assert '"id":"driving_school_students"' in world
    assert '"موقف متدربي مدرسة تعليم السياقة"' in world
    assert "الدراجات النارية مستثناة" in main


def test_vehicle_world_movement_requires_vehicle_or_faction_lease_packets():
    main = read("backend/app/main.py")
    api = read("scripts/systems/api_client.gd")
    game = read("scripts/main.gd")
    assert 'if kind in {"vehicle_pose", "faction_vehicle_pose"}:' in main
    assert "authorize_vehicle_lease(" in main
    assert "_require_vehicle_driving_authority(vehicle_db, owned, vehicle_account, now_wall)" in main
    assert "FactionVehicleLease.lease_token == lease_token" in main
    assert 'current["vehicle_mode_active"] = True' in main
    assert '"vehicle_pose_required"' in main
    assert 'packet["type"] = "vehicle_pose"' in api
    assert 'packet["type"] = "faction_vehicle_pose"' in api
    assert "active_vehicle_lease_token, \"\", vehicle_speed_mps" in game
    assert '0, "", active_faction_lease_token, vehicle_speed_mps' in game


def test_remote_player_vehicle_visuals_follow_server_identity_and_exit_state():
    api = read("scripts/systems/api_client.gd")
    main = read("scripts/main.gd")
    server = read("backend/app/main.py")
    assert "signal live_player_vehicle_update(" in api
    assert 'live_player_vehicle_update.emit(' in api
    assert 'remote_vehicle_nodes: Dictionary = {}' in main
    assert "ApiClient.live_player_vehicle_update.connect(_on_live_player_vehicle_update)" in main
    assert "VEHICLE_VISUAL_FACTORY.apply_model(remote_vehicle, safe_model_id, color)" in main
    assert "remote_vehicle.queue_free()" in main
    assert "character.visible = false" in main
    assert "character.visible = true" in main
    assert '"vehicle_model_id": str(auth_cache.get("model_id", ""))' in server
    assert '"vehicle_color": str(auth_cache.get("color", "#20252b"))' in server
    assert '"vehicle_speed": reported_speed' in server
    assert "VEHICLE_VISUAL_FACTORY.update_wheel_motion(" in main


def test_transport_jobs_validate_the_live_lease_bound_vehicle_pose():
    main = read("backend/app/main.py")
    progress = main.split('@app.post("/v22/jobs/progress")', 1)[1].split(
        '@app.post("/v22/jobs/complete/', 1
    )[0]
    store = main.split('@app.post("/vehicles/{vehicle_id}/store")', 1)[1].split(
        '@app.patch("/vehicles/{vehicle_id}/lock")', 1
    )[0]
    assert 'current["vehicle_pose_kind"] = kind' in main
    assert 'current["vehicle_pose_vehicle_id"] = vehicle_id' in main
    assert 'live_entry.get("vehicle_pose_kind") != "vehicle_pose"' in progress
    assert 'int(live_entry.get("vehicle_pose_vehicle_id", 0)) != int(job_vehicle.id)' in progress
    assert "_v22_current_world_position comes from this exact lease-validated" in progress
    assert 'int(live_entry.get("vehicle_pose_vehicle_id", 0)) != int(row.id)' in store
    assert "row.world_x = float(current_position[\"x\"])" in store
    assert "row.world_z = float(current_position[\"z\"])" in store


def test_v97_range_issues_permit_only_after_five_distinct_range_targets():
    training = read("backend/app/v97_training.py")
    assert "RANGE_TARGETS = [" in training
    assert 'if data.target_index in hit_set:' in training
    assert "len(hit_set) >= len(RANGE_TARGETS)" in training
    assert "INSERT INTO v97_weapon_permits" in training
    assert "last_action_at" in training
    assert "FIRING_LINE" in training
    assert "_distance(target, FIRING_LINE) > 76.0" in training


def test_v97_training_progress_updates_are_compare_and_set_protected():
    training = read("backend/app/v97_training.py")
    assert "AND step_index=:previous" in training
    assert "AND hit_targets=:previous_hits" in training
    assert "if changed.rowcount != 1:" in training
    assert "expected_leg_seconds = max(8, int(_distance(previous_checkpoint, DRIVING_CHECKPOINTS[data.checkpoint_index]) / 24.0))" in training


def test_weapon_permit_is_part_of_official_v29_document_wallet():
    documents = read("backend/app/documents_v29.py")
    client = read("scripts/systems/api_client.gd")
    ui = read("scripts/ui/document_wallet_dashboard.gd")
    assert "v97_weapon_permits" in documents
    assert '"weapon_permit": weapon_payload' in documents
    assert "weapon_permit" in client
    assert '"weapon_permit"' in ui
    assert "عرض رخصة السلاح" in ui


def test_weapon_permit_is_enforced_by_the_real_combat_loadout_route():
    combat = read("backend/app/v24_systems.py")
    documents = read("backend/app/documents_v29.py")
    legacy_test = read("backend/tests/v24_test.py")
    assert "def require_weapon_authority(db, account, weapon_id):" in combat
    assert "FROM v97_weapon_permits" in combat
    assert "faction_id,on_duty FROM faction_memberships" in combat
    assert 'membership["faction_id"] in ("police", "army", "republican_guard")' in combat
    assert 'weapon_id:str=Field(pattern="^(sidearm|smg|nonlethal)$")' in combat
    assert '"sidearm": 20, "smg": 12, "nonlethal": 5' in combat
    assert "ammo>0 RETURNING ammo" in combat
    assert "account_id=:a AND server_id=:s ORDER BY id DESC LIMIT 1" in documents
    assert "_wallet(db, account.id, account.server_id)" in documents
    assert "_requested_document(db, account.id, key, data.vehicle_id, account.server_id)" in documents
    assert "رخصة حمل السلاح السارية مطلوبة" in combat
    assert "nonlethal" in legacy_test and "403" in legacy_test


def test_v97_dashboard_recovers_sessions_and_disables_redundant_licensed_courses():
    dashboard = read("scripts/systems/v97_training_dashboard.gd")
    assert '_action.text = "متابعة مسار القيادة"' in dashboard
    assert '_action.text = "تسجيل إصابة الهدف"' in dashboard
    assert 'weapon_status == "active"' in dashboard
    assert 'car_status == "active"' in dashboard
    assert 'if operation == "v97_training_me":' in dashboard
    assert 'if not success:' in dashboard
    assert '_action.disabled = true' in dashboard
    assert 'تعذر تحميل سجل التدريب من الخادم' in dashboard
    assert 'استعدنا جلستك النشطة من الخادم' in dashboard


def test_v97_world_sites_match_server_course_markers_and_targets():
    training = read("backend/app/v97_training.py")
    world = read("scripts/world_expansion.gd")
    main = read("scripts/main.gd")
    assert "V97DrivingPracticeAsphalt" in world
    assert "V97CivilianRangeTarget_%02d" in world
    assert 'wise_city_civilian_range_targets' in world
    assert "Vector3(-820.0, 0.05, 620.0)" in main
    assert "Vector3(3450.0, 0.05, 2980.0)" in main
    assert 'if category in ["driving_school", "training_range"]:' in main
    assert "V97DrivingCheckpoint_%02d" in main
    assert "fire_v97_training_shot" in main
    assert 'v97_driving_checkpoint' in main
    assert "(-1000.0, 0.0, 500.0)" in training
    assert "(-250.0, 0.0, 0.0)" in training
    assert "(750.0, 0.0, 1000.0)" in training
    assert "(1500.0, 0.0, -750.0)" in training
    assert "(-750.0, 0.0, 750.0)" in training
    assert "Vector3(-750.0, 0.05, 750.0)" in main
    dashboard = read("scripts/systems/v97_training_dashboard.gd")
    assert "signal route_waypoint_requested" in dashboard
    assert "_set_route_waypoint(payload.get(\"next_checkpoint\", {}))" in dashboard
    assert '_set_route_waypoint(active_session.get("next_checkpoint", {}))' in dashboard
    assert 'item["next_checkpoint"]' in training
    assert 'connect("route_waypoint_requested", _on_live_event_waypoint_requested)' in main
