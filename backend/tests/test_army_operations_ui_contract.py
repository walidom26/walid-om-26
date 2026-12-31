from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
ARMY = (ROOT / "scripts/systems/army_faction_system.gd").read_text(encoding="utf-8")
V23 = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
V27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
GUARD = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")


def test_army_training_uses_server_scored_courses():
    window = MAIN.split("func _show_army_training_window() -> void:", 1)[1].split("func _show_army_vehicle_window()", 1)[0]
    for course in ("army_basic", "army_logistics", "army_security", "army_field_first_aid", "army_operations"):
        assert f'"{course}"' in window
    assert "ApiClient.fetch_v23_training_exam" in window
    assert "ArmyFactionSystem.complete_training(" not in window


def test_army_daily_tasks_use_a_simple_server_backed_player_flow():
    window = MAIN.split("func _show_army_missions_window() -> void:", 1)[1].split("func _show_army_armory_window()", 1)[0]
    assert "مهام الجيش اليومية" in window
    assert "ApiClient.fetch_v27_faction_tasks()" in window
    assert "عرض المهام المتاحة" in window
    assert "نفّذها داخل المدينة أو القاعدة" in window
    assert "mission_id := LineEdit.new()" not in window
    assert "stage_id := LineEdit.new()" not in window
    assert "report_input := TextEdit.new()" not in window
    assert "ApiClient.start_v95_army_operation(" not in window
    assert "ArmyFactionSystem.claim_mission(" not in window
    assert "ArmyFactionSystem.complete_mission(" not in window


def test_army_operation_api_client_covers_full_lifecycle():
    for method in (
        "fetch_v95_army_operations_catalog", "start_v95_army_operation",
        "join_v95_army_operation", "advance_v95_army_operation",
        "report_v95_army_operation", "cancel_v95_army_operation",
        "fetch_v95_army_operations_me", "fetch_v95_army_operations_pending",
        "review_v95_army_operation",
    ):
        assert f"func {method}(" in API


def test_server_checks_duty_training_unit_and_independent_command_review():
    assert 'require_v23_capability(account, db, "army.mission", "army")' in V23
    assert "if require_duty and not member.on_duty:" in V23
    assert "unit_id != operation.unit_id" in V23
    assert "V23ArmyOperationMember.account_id == account.id" in V23
    assert 'if not operation or operation.status != "pending_review"' in V23
    assert "if operation.leader_account_id == account.id:" in V23
    assert "points_per_member = rewards.get(operation.mission_id, 0)" in V23
    assert 'award_task_points(' in V23
    assert '"army_operation:" + operation.mission_id' in V23


def test_guard_custody_geometry_creates_distinct_collidable_front_bars():
    assert 'var bar_name := wing_name + "CustodyFrontBar_%02d" % bar_index' in GUARD
    assert "if bar_index != 3 and bar_index != 12:" in GUARD
    assert "if front_bar_count != 15:" in GUARD
    assert "front_bar_count += 1" in GUARD
    assert "var collision_shape := CollisionShape3D.new()" in GUARD
    assert "body.add_child(collision_shape)" in GUARD


def test_army_duty_fleet_armory_records_and_leadership_use_server_apis():
    duty = MAIN.split("func _show_army_duty_window() -> void:", 1)[1].split("func _show_army_training_window()", 1)[0]
    vehicles = MAIN.split("func _show_army_vehicle_window() -> void:", 1)[1].split("func _show_army_missions_window()", 1)[0]
    armory = MAIN.split("func _show_army_armory_window() -> void:", 1)[1].split("func _show_army_records_window()", 1)[0]
    records = MAIN.split("func _show_army_records_window() -> void:", 1)[1].split("func _show_army_records(payload", 1)[0]
    leadership = MAIN.split("func _show_army_leadership_window() -> void:", 1)[1].split("func _show_army_elevator()", 1)[0]
    assert "ApiClient.fetch_v27_faction_duty_status()" in duty
    assert "ApiClient.start_v27_faction_duty()" in duty
    assert "ApiClient.end_v27_faction_duty()" in duty
    assert "_refresh_player_uniform()" in MAIN
    assert "ApiClient.fetch_v27_faction_fleet()" in vehicles
    assert "ApiClient.fetch_v23_armory()" in armory
    assert "ApiClient.change_v23_armory(" in armory
    assert "ApiClient.fetch_v23_faction_records(" in records
    assert "ApiClient.fetch_v41_faction_service_points_ledger(" in records
    assert "ApiClient.fetch_v27_faction_roster()" in leadership
    assert "ApiClient.set_v27_faction_member_rank(" not in leadership
    assert "ApiClient.set_v27_faction_member_unit(" in leadership
    assert "ApiClient.manage_v42_faction_member(" in leadership
    assert "ArmyFactionSystem." not in duty + vehicles + armory + records + leadership


def test_army_recruitment_is_not_saved_as_local_fake_membership():
    command = MAIN.split("func _show_army_command_window() -> void:", 1)[1].split("func _show_army_duty_window()", 1)[0]
    assert 'ApiClient.sign_faction_recruitment("army")' in command
    assert "ArmyFactionSystem.apply(" not in command


def test_shared_fleet_and_task_windows_are_faction_aware_and_null_safe():
    assert 'payload.get("faction_id", "الفصيل")' in MAIN
    assert 'var active_value: Variant = payload.get("active_checkout", null)' in MAIN
    assert 'active_value if active_value is Dictionary else {}' in MAIN
    # The shared fleet window uses the server-returned faction identity for every faction.
    assert 'window.title = "مرآب أسطول " + str(payload.get("faction_id", "الفصيل"))' in MAIN
    assert "func _show_police_fleet(payload: Dictionary) -> void:" in MAIN
    assert "ApiClient.return_v27_faction_vehicle()" in MAIN


def test_army_armory_and_service_points_render_actual_server_payloads():
    assert "func _show_army_armory(payload: Dictionary) -> void:" in MAIN
    assert 'payload.get("items", [])' in MAIN
    assert 'payload.get("entries", [])' in MAIN
    assert "آخر القيود المسترجعة" in MAIN
    assert '"v23_armory": _show_army_armory(payload)' in MAIN
    assert '"v41_faction_service_points_ledger": _show_army_service_points(payload)' in MAIN


def test_army_armory_tracks_member_leases_and_blocks_stock_inflation():
    assert "class V23ArmyEquipmentLease(Base):" in V23
    assert "uq_v23_army_equipment_lease" in V23
    assert "lease is None or not lease.active or lease.quantity < data.quantity" in V23
    assert "لديك عهدة نشطة من هذا العنصر" in V23
    assert "لا توجد عهدة نشطة بهذه الكمية لإرجاعها" in V23
    assert "lease_remaining=" in V23


def test_army_roster_displays_canonical_zero_based_public_ranks():
    assert "الرتبة العامة %d/13" in MAIN
    assert 'int(member.get("rank", 1)) - 1' in MAIN


def test_army_leave_requests_and_command_reviews_use_server_workflow():
    duty = MAIN.split("func _show_army_duty_window() -> void:", 1)[1].split("func _show_army_training_window()", 1)[0]
    leadership = MAIN.split("func _show_army_leadership_window() -> void:", 1)[1].split("func _show_army_elevator()", 1)[0]
    assert "ApiClient.request_faction_leave(" in duty
    assert "ApiClient.fetch_faction_leave_status()" in duty
    assert "ApiClient.fetch_pending_faction_leaves()" in leadership
    assert "ApiClient.review_faction_leave(" in leadership
    assert "func _show_faction_leave_pending(payload: Dictionary) -> void:" in MAIN
    assert '"/factions/leave/request"' in API
    assert '"/factions/leave/pending"' in API


def test_ending_army_duty_returns_equipment_and_vehicle_leases_server_side():
    assert 'globals().get("revoke_army_equipment"' in V27
    assert "returned_vehicle_models=[]" in V27
    assert "FactionVehicleLease.active==True" in V27
    assert '"vehicle_returned":bool(returned_vehicle_models)' in V27
    assert "_clear_faction_vehicle_after_server_return()" in MAIN
    assert 'if bool(payload.get("vehicle_returned", false))' in MAIN


def test_duty_end_response_identifies_faction_for_correct_client_state():
    assert '"faction_id":member.faction_id,"on_duty":False' in V27
    assert 'GameCore.profile.faction_on_duty = false' in MAIN
    assert 'if bool(payload.get("vehicle_returned", false))' in MAIN

def test_shared_faction_task_board_uses_clear_mobile_cards_and_real_server_actions():
    board = MAIN.split("func _show_police_task_board(payload: Dictionary) -> void:", 1)[1].split("func _show_police_fines(payload: Dictionary)", 1)[0]
    for label in ("مهام الخدمة", "تحديث المهام", "حجز المهمة", "إرسال تقرير الإنجاز", "مكتملة"):
        assert label in board
    assert "PanelContainer.new()" in board
    assert "payload.get(\"tasks\", [])" in board
    assert "ApiClient.claim_v27_faction_task(" in board
    assert "_show_task_report_form(" in board
    assert "_show_task_evidence_action_form(" in board
    assert "_show_task_review_form(" in board
    assert "var captured_action_key := action_key" in board
    assert "sequence_number" not in board
    assert "مسار الرتبة:" not in board

def test_shared_faction_task_board_exposes_integrated_rank_duty_and_service_progress():
    board = MAIN.split("func _show_police_task_board(payload: Dictionary) -> void:", 1)[1].split("func _show_task_report_form(", 1)[0]
    assert "GameCore.profile.faction_rank" in board
    assert "GameCore.profile.faction_on_duty" in board
    assert "ApiClient.start_v27_faction_duty()" in board
    assert "ApiClient.end_v27_faction_duty()" in board
    assert "ApiClient.fetch_v27_faction_duty_status()" in board
    assert "ApiClient.fetch_v41_faction_progression()" in board
    assert "ApiClient.fetch_v41_faction_service_points_ledger(20)" in board
    assert "تقدم الرتبة" in board and "سجل نقاط الخدمة" in board

def test_faction_task_board_uses_server_payroll_and_reports_awarded_salary():
    board = MAIN.split("func _show_police_task_board(payload: Dictionary) -> void:", 1)[1].split("func _show_task_report_form(", 1)[0]
    assert "ApiClient.poll_faction_payroll()" in board
    assert "GameCore.profile.faction_on_duty" in board
    assert "تحقق من الراتب المستحق" in board
    assert "faction_payroll_received.connect(_on_faction_payroll_received)" in MAIN
    assert "func _on_faction_payroll_received(amount: int, xp_amount: int) -> void:" in MAIN
    assert "راتب الفصيل" in MAIN


def test_faction_progression_dashboard_is_readable_and_faction_scoped():
    panel = MAIN.split("func _show_faction_progression(payload: Dictionary) -> void:", 1)[1].split("func _show_faction_leave_pending", 1)[0]
    for field in (
        'payload.get("faction_id"',
        'payload.get("rank_number"',
        'payload.get("service_points"',
        'payload.get("faction_xp"',
        'payload.get("unique_tasks_completed"',
        'payload.get("rank_catalog"',
        'payload.get("promotion_eligible"',
    ):
        assert field in panel
    for faction, color in (
        ('"police"', 'Color("#4C9BE8")'),
        ('"army"', 'Color("#68B879")'),
        ('"republican_guard"', 'Color("#D4AF37")'),
        ('"ems"', 'Color("#E36B70")'),
    ):
        assert faction in panel
        assert color in panel
    assert "ProgressBar.new()" in panel
    assert "سُلّم رتب " in panel
    assert "لا تنتقل إلى فصيل آخر" in panel
    assert "JSON.stringify(payload" not in panel


def test_faction_progression_dashboard_uses_authoritative_remaining_requirements():
    panel = MAIN.split("func _show_faction_progression(payload: Dictionary) -> void:", 1)[1].split("func _show_faction_leave_pending", 1)[0]
    for field in (
        'payload.get("points_remaining"',
        'payload.get("xp_remaining"',
        'payload.get("tasks_remaining"',
        'payload.get("succession_required"',
        'payload.get("next_rank_required_points"',
        'payload.get("next_rank_required_xp"',
        'payload.get("next_rank_required_tasks"',
    ):
        assert field in panel
    assert "points_bar.visible = points_required > 0" in panel
    assert "xp_bar.visible = xp_required > 0" in panel
    assert "tasks_bar.visible = tasks_required > 0" in panel
    assert "الرتبة التالية قيادية وتتطلب شغور المنصب" in panel


def test_faction_task_board_uses_its_own_faction_identity_color():
    board = MAIN.split("func _show_police_task_board(payload: Dictionary) -> void:", 1)[1].split("func _show_task_report_form(", 1)[0]
    assert 'var faction_accent: Color = faction_colors.get(faction_id' in board
    assert 'heading.add_theme_color_override("font_color", faction_accent)' in board
    assert 'identity.add_theme_color_override("font_color", faction_accent)' in board
    assert 'title_label.add_theme_color_override("font_color", faction_accent)' in board


def test_faction_roster_uses_one_full_featured_server_backed_panel():
    assert 'faction_roster_panel.call("open_panel")' in MAIN
    assert '"v41_faction_members": _show_faction_roster(payload)' not in MAIN
    assert "func _show_faction_roster(payload: Dictionary) -> void:" not in MAIN
    roster_panel = (ROOT / "scripts/ui/faction_roster_panel.gd").read_text(encoding="utf-8")
    assert "func open_panel() -> void:" in roster_panel
    assert "ApiClient.fetch_v41_faction_members(search_input.text, status, sorting, _page, 25)" in roster_panel
    for feature in ("search_input", "status_filter", "sort_filter", "_change_page", "allowed_actions", "target_account_id"):
        assert feature in roster_panel
    assert "لا توجد عضوية فصيل معتمدة" in roster_panel


def test_faction_task_evidence_selects_live_nearby_players_without_manual_account_ids():
    assert 'func fetch_nearby_players(radius: float = 12.0) -> Error:' in API
    assert '"/rp/nearby-players?radius="' in API
    assert 'pending_faction_task_evidence' in MAIN
    assert '_show_nearby_faction_task_evidence_picker(payload)' in MAIN
    assert 'func _execute_faction_task_evidence(' in MAIN
    assert '_select_nearby_faction_task_evidence.bind(target_id, display_name, window)' in MAIN
    executor = MAIN.split("func _execute_faction_task_evidence(", 1)[1].split("func _show_task_evidence_action_form(", 1)[0]
    selector = MAIN.split("func _select_nearby_faction_task_evidence(", 1)[1].split("func _execute_faction_task_evidence(", 1)[0]
    assert "-> bool:" in executor
    assert "return false" in executor and "_set_status(\"تم إرسال إجراء %s إلى الخادم بنجاح أولي.\" % task_title)" in executor
    assert "أُرسل إجراء المهمة إلى الخادم للاعب" not in selector

    form = MAIN.split("func _show_task_evidence_action_form(", 1)[1].split("func _show_task_report_form(", 1)[0]
    assert "ApiClient.fetch_nearby_players(12.0)" in form
    assert "رقم حساب اللاعب القريب" not in form


def test_police_checkpoint_evidence_does_not_require_a_nearby_target():
    assert '("police","نقطة تفتيش"): ("checkpoint",False)' in V27
    assert 'if data.action in ("traffic_control","case_followup"):' in V23


def test_simple_army_tasks_keep_the_advanced_squad_operations_workflow():
    board = MAIN.split("func _show_army_missions_window() -> void:", 1)[1].split("func _show_army_armory_window()", 1)[0]
    assert "عمليات الجيش الجماعية والمتقدمة" in board
    assert "_show_army_advanced_operations_window()" in board
    advanced = MAIN.split("func _show_army_advanced_operations_window() -> void:", 1)[1]
    for method in (
        "ApiClient.fetch_v95_army_operations_catalog()",
        "ApiClient.start_v95_army_operation(",
        "ApiClient.join_v95_army_operation(",
        "ApiClient.advance_v95_army_operation(",
        "ApiClient.report_v95_army_operation(",
        "ApiClient.review_v95_army_operation(",
        "ApiClient.cancel_v95_army_operation(",
    ):
        assert method in advanced
    assert "army_current_operation_next_stage" in advanced
    assert "stage_id := LineEdit.new()" not in advanced
    assert 'cancel_operation.text = "إلغاء العملية النشطة"' in advanced


def test_v23_faction_targets_and_read_models_are_server_isolated():
    helper = V23.split("def require_same_server_target(", 1)[1].split("def record_action(", 1)[0]
    assert "actor_account.server_id != target_account.server_id" in helper
    assert 'require_same_server_target(account.id, data.target_account_id, db=db)' in V23
    assert 'require_same_server_target(account.id, target_account_id, db=db)' in V23
    assert 'require_same_server_target(account.id, data.visitor_account_id, db=db)' in V23

    police_action = V23.split('@app.post("/v23/police/actions")', 1)[1].split("police_equipment =", 1)[0]
    warrant_write = V23.split('@app.post("/v23/police/warrants")', 1)[1].split('@app.get("/v23/police/warrants")', 1)[0]
    custody_write = V23.split('@app.post("/v23/police/custody")', 1)[1].split('@app.post("/v23/police/custody/surrender")', 1)[0]
    custody_release = V23.split('@app.post("/v23/police/custody/{target_account_id}/release")', 1)[1].split('@app.get("/v23/factions/records")', 1)[0]
    guard_permit = V23.split('@app.post("/v23/guard/entry-permits")', 1)[1].split('@app.post("/v23/guard/missions")', 1)[0]
    guard_mission = V23.split('@app.post("/v23/guard/missions")', 1)[1].split('@app.get("/v23/hospital/facilities")', 1)[0]
    army_permit = V23.split('@app.post("/v23/army/permits")', 1)[1].split('guard_rooms =', 1)[0]
    ems_intake = V23.split('@app.post("/v23/ems/intake")', 1)[1].split('@app.post("/v23/ems/treat")', 1)[0]
    ems_transport = V23.split('@app.post("/v23/ems/transport")', 1)[1].split('@app.get("/v23/factions/attendance")', 1)[0]
    for route in (police_action, warrant_write, custody_write, custody_release, guard_permit, guard_mission, ems_intake, ems_transport, army_permit):
        assert "require_same_server_target(" in route

    warrant_list = V23.split('@app.get("/v23/police/warrants")', 1)[1].split('@app.get("/v23/police/custody/me")', 1)[0]
    custody_list = V23.split('@app.get("/v23/police/custody")', 1)[1].split('@app.post("/v23/police/custody")', 1)[0]
    records_list = V23.split('@app.get("/v23/factions/records")', 1)[1].split('@app.get("/v23/army/base/access")', 1)[0]
    attendance_list = V23.split('@app.get("/v23/factions/attendance")', 1)[1].split("new_vehicles =", 1)[0]
    assert ".join(Account, Account.id == V23PoliceWarrant.target_account_id)" in warrant_list
    assert "Account.server_id == account.server_id" in warrant_list
    assert ".join(Account, Account.id == V23PoliceCustody.target_account_id)" in custody_list
    assert "Account.server_id == account.server_id" in custody_list
    assert ".join(Account, Account.id == V23FactionRecord.actor_account_id)" in records_list
    assert "Account.server_id == account.server_id" in records_list
    assert ".join(Account, Account.id == V23FactionAttendance.account_id)" in attendance_list
    assert "Account.server_id == account.server_id" in attendance_list

    nearby = V23.split("def require_nearby_player(", 1)[1].split("def require_same_server_target(", 1)[0]
    assert "actor_account.server_id != target_account.server_id" in nearby


def test_v23_cross_server_isolation_has_runtime_regression_coverage():
    integration = (ROOT / "backend/tests/v23_test.py").read_text(encoding="utf-8")
    assert "V23 faction operations and read models are isolated to the caller's game server." in integration
    for marker in (
        '"/v23/police/actions"',
        '"/v23/police/warrants"',
        '"/v23/police/custody"',
        '"/v23/guard/missions"',
        '"/v23/guard/entry-permits"',
        '"/v23/ems/intake"',
        '"/v23/ems/transport"',
        '"/v23/army/permits"',
        '"/v23/ems/treat"',
        '"/v23/ems/revive"',
        '"/v23/factions/records"',
        '"/v23/factions/attendance"',
    ):
        assert marker in integration


def test_v40_command_appointments_and_records_cannot_cross_servers():
    v40 = (ROOT / "backend/app/faction_command_v40.py").read_text(encoding="utf-8")
    appointment = v40.split('@app.post("/v40/factions/members/appoint")', 1)[1].split('@app.post("/v40/factions/uniform/refresh")', 1)[0]
    records = v40.split('@app.get("/v40/factions/records")', 1)[1].split("Base.metadata.create_all", 1)[0]
    assert 'Account = ns["Account"]' in v40
    assert "target_account.server_id != account.server_id" in appointment
    assert ".join(Account, Account.id == V23FactionRecord.actor_account_id)" in records
    assert "Account.server_id == account.server_id" in records


def test_v65_recruitment_board_and_interview_lifecycle_are_server_bound():
    v65 = (ROOT / "backend/app/faction_recruitment_v65.py").read_text(encoding="utf-8")
    same_server = v65.split("def _require_same_server_account(", 1)[1].split("def _require_same_server_room(", 1)[0]
    same_room = v65.split("def _require_same_server_room(", 1)[1].split("def _world_position(", 1)[0]
    board = v65.split('@app.get("/factions/recruitment/board")', 1)[1].split('@app.post("/factions/recruitment/interview/start")', 1)[0]
    interview = v65.split('@app.post("/factions/recruitment/interview/start")', 1)[1].split('@app.post("/factions/recruitment/training/complete")', 1)[0]
    invite = v65.split('@app.post("/factions/recruitment/invite/respond")', 1)[1].split('@app.post("/factions/recruitment/interview/result")', 1)[0]
    result = v65.split('@app.post("/factions/recruitment/interview/result")', 1)[1]
    assert "actor_account.server_id != target_account.server_id" in same_server
    assert "actor_session[0] != target_session[0]" in same_room
    assert ".join(Account, Account.id == FactionRecruitment.account_id)" in board
    assert "Account.server_id == account.server_id" in board
    assert interview.count("Account.server_id == account.server_id") >= 3
    assert "_require_same_server_room(account.id, row.account_id, db)" in interview
    assert "_require_same_server_account(invite.issued_by, account.id, db)" in invite
    assert "row.account_id != account.id or row.faction_id != invite.faction_id" in invite
    assert "_require_same_server_room(account.id, row.account_id, db)" in result


def test_police_and_army_armory_stocks_are_partitioned_by_server():
    assert '__tablename__ = "v23_faction_stock"' in V23
    assert '__tablename__ = "v23_faction_stock_by_server"' in V23
    assert '__tablename__ = "v23_police_equipment_stock"' in V23
    assert '__tablename__ = "v23_police_equipment_stock_by_server"' in V23
    assert 'UniqueConstraint("server_id", "faction_id", "item_id"' in V23
    assert 'UniqueConstraint("server_id", "item_id"' in V23
    assert "V23FactionStockLegacy.quantity" in V23
    assert "V23PoliceEquipmentStockLegacy.quantity" in V23
    assert 'faction_stock_row(db, account.server_id, "army"' in V23
    assert "police_stock_row(db, account.server_id" in V23
    assert "V23FactionStock.server_id == account.server_id" in V23
    assert "V23PoliceEquipmentStock.server_id == server_id" in V23
    runtime = (ROOT / "backend/tests/v23_test.py").read_text(encoding="utf-8")
    assert "legacy shared balance into the isolated server stock table" in runtime
    assert "Army depot stock is separate per server" in runtime


def test_v95_army_operations_are_explicitly_server_owned():
    operation = V23.split("class V23ArmyOperation(Base):", 1)[1].split("class V23ArmyOperationMember(Base):", 1)[0]
    migration = V23.split("# Existing deployments already have this table", 1)[1].split("class V23ArmyOperationMember(Base):", 1)[0]
    same_server = V23.split("def _v95_army_operation_same_server(", 1)[1].split('@app.get("/v95/army/operations/catalog")', 1)[0]
    assert 'server_id: Mapped[str] = mapped_column(String(40), default="main", nullable=False, index=True)' in operation
    assert "ALTER TABLE v23_army_operations ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main'" in migration
    assert "CREATE INDEX IF NOT EXISTS ix_v23_army_operations_server_id" in migration
    assert "operation.server_id == account.server_id" in same_server
    for marker in (
        '@app.post("/v95/army/operations")',
        '@app.post("/v95/army/operations/{operation_id}/join")',
        '@app.post("/v95/army/operations/{operation_id}/stage")',
        '@app.post("/v95/army/operations/{operation_id}/report")',
        '@app.post("/v95/army/operations/{operation_id}/cancel")',
        '@app.get("/v95/army/operations/me")',
        '@app.get("/v95/army/operations/pending")',
        '@app.post("/v95/army/operations/{operation_id}/review")',
    ):
        section = V23.split(marker, 1)[1].split("\n    @app.", 1)[0]
        assert "V23ArmyOperation.server_id == account.server_id" in section
    review = V23.split('@app.post("/v95/army/operations/{operation_id}/review")', 1)[1].split('@app.get("/v23/army/armory")', 1)[0]
    assert "Account.server_id == operation.server_id" in review
    schema = (ROOT / "backend/sql/schema_postgresql.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS v23_army_operations" in schema
    assert "server_id VARCHAR(40) NOT NULL DEFAULT 'main'" in schema


def test_v104_runtime_migration_is_idempotent_and_backfills_army_operation_owner():
    assert 'if inspect(engine).has_table("v23_army_operations")' in V23
    assert 'if "server_id" not in _operation_columns:' in V23
    assert "COALESCE(" in V23 and "accounts.server_id" in V23


def test_v27_task_board_roster_and_members_are_isolated_by_server():
    table = V27.split('faction_tasks=Table("v27_faction_tasks"', 1)[1].split('checkouts=Table', 1)[0]
    assert 'Column("server_id",String(40),nullable=False,default="main",server_default="main",index=True)' in table
    assert "ALTER TABLE v27_faction_tasks ADD COLUMN server_id VARCHAR(40) NOT NULL DEFAULT 'main'" in V27
    assert "ix_v27_faction_tasks_server_id" in V27
    helper = V27.split("def require_same_server_member(", 1)[1].split("def task_actor(", 1)[0]
    assert "target_account.server_id!=account.server_id" in helper

    roster = V27.split('@app.get("/v27/factions/roster")', 1)[1].split('@app.get("/v27/factions/rooms/access")', 1)[0]
    rank = V27.split('@app.patch("/v27/factions/members/rank")', 1)[1].split('@app.patch("/v27/factions/members/unit")', 1)[0]
    unit = V27.split('@app.patch("/v27/factions/members/unit")', 1)[1].split('@app.post("/v27/factions/members/dismiss")', 1)[0]
    dismiss = V27.split('@app.post("/v27/factions/members/dismiss")', 1)[1].split('@app.post("/v27/factions/tasks/review")', 1)[0]
    assert ".join(Account,Account.id==FactionMembership.account_id)" in roster
    assert "Account.server_id==account.server_id" in roster
    assert "require_same_server_member(account,data.account_id,db)" in rank
    assert "require_same_server_member(account,data.account_id,db)" in unit
    assert "require_same_server_member(account,data.account_id,db)" in dismiss

    seed = V27.split("def seed_tasks(", 1)[1].split("def ", 1)[0]
    assert "faction_tasks.c.server_id==server_id" in seed
    assert "values(server_id=server_id" in seed
    board = V27.split('@app.get("/v27/factions/tasks")', 1)[1].split('@app.post("/v27/factions/tasks/claim")', 1)[0]
    claim = V27.split('@app.post("/v27/factions/tasks/claim")', 1)[1].split('@app.post("/v27/factions/tasks/complete")', 1)[0]
    complete = V27.split('@app.post("/v27/factions/tasks/complete")', 1)[1]
    review = V27.split('@app.post("/v27/factions/tasks/review")', 1)[1].split('@app.get("/v27/factions/tasks")', 1)[0]
    for route in (board, claim, complete, review):
        assert "faction_tasks.c.server_id==account.server_id" in route
    assert "Account.server_id==account.server_id" in board
    assert "Account.server_id==account.server_id" in review
    runtime = (ROOT / "backend/tests/test_faction_tasks_v278.py").read_text(encoding="utf-8")
    assert "A second game server owns independent task instances" in runtime
    assert "main_ids.isdisjoint(remote_ids)" in runtime
    assert "'task_id':patrol['id']" in runtime
    assert "'task_id':patrol['id'],'decision':'approve'" in runtime


def test_shared_faction_board_exposes_the_server_authorized_faction_fleet():
    board = MAIN.split("func _show_police_task_board(payload: Dictionary) -> void:", 1)[1].split("func _show_task_report_form(", 1)[0]
    assert 'fleet_button.text = "مركبات الفصيل"' in board
    assert 'ApiClient.fetch_v27_faction_fleet()' in board
    assert 'overview_actions.add_child(fleet_button)' in board
    assert 'ApiClient.checkout_v27_faction_vehicle(captured_model)' in MAIN
    assert 'ApiClient.return_v27_faction_vehicle()' in MAIN
