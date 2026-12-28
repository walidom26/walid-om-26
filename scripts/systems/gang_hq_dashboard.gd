extends CanvasLayer
## Luxury mobile dashboard for the private V73 gang headquarters.
signal exit_requested

var _panel: PanelContainer
var _status: Label
var _amount: LineEdit
var _member_account_id: LineEdit
var _invite_id: LineEdit
var _rank_option: OptionButton
var _training_id := 0
var _activity_id := 0
var _activity_pending := false
var _inside := false
var _session_heartbeat_elapsed := 0.0
var _activity_key := "resources"
var _activity_objectives: Array = []
var _current_objective_key := ""
var _gang_hq_no := 0
var _security_lockdown := false
var _selected_camera_key := "gate_west"
var _selected_camera_pan := 0.0
var _selected_camera_tilt := 0.0
var _selected_camera_fov := 70.0
var _selected_camera_enabled := true
var _diplomacy_target_id: LineEdit
var _diplomacy_record_id: LineEdit
var _treasury_request_id: LineEdit
var _treasury_reason: LineEdit
var _asset_item_key: LineEdit
var _asset_quantity: LineEdit
var _asset_source: LineEdit
var _asset_destination: LineEdit
var _asset_reason: LineEdit
var _asset_vehicle_id: LineEdit
var _fleet_access_record_id: LineEdit
var _facility_property_id: LineEdit
var _facility_door_key: LineEdit
var _warning_history_offset := 0
var _warning_history_total := 0
var _warning_history_pending := false
var _warning_history_display: RichTextLabel


func _ready() -> void:
	layer = 35
	_build_ui()
	visible = false
	ApiClient.request_finished.connect(_on_api_result)

func _request_warning_history(offset: int) -> void:
	if _warning_history_pending:
		return
	_warning_history_pending = true
	var request_error := ApiClient.fetch_v80_gang_warning_history(30, clampi(offset, 0, 100000))
	if request_error != OK:
		_warning_history_pending = false
		_status.text = "تعذر طلب سجل التحذيرات. حاول مجدداً."


func _process(delta: float) -> void:
	if not _inside or ApiClient.active_gang_hq_session_token.length() < 32:
		_session_heartbeat_elapsed = 0.0
		return
	_session_heartbeat_elapsed += delta
	if _session_heartbeat_elapsed >= 45.0:
		_session_heartbeat_elapsed = 0.0
		ApiClient.heartbeat_v85_gang_hq()


func open_hq() -> void:
	_inside = true
	visible = true
	_status.text = "جارٍ تحميل بيانات العصابة..."
	ApiClient.fetch_v73_gang_hq()
	ApiClient.fetch_v73_gang_active_activity()
	ApiClient.fetch_v73_gang_leaderboards()
	ApiClient.fetch_v73_gang_individual_leaderboards()
	ApiClient.fetch_v76_gang_security()
	ApiClient.fetch_v76_gang_security_events()
	ApiClient.fetch_v77_gang_diplomacy()
	ApiClient.fetch_v77_gang_season()
	ApiClient.fetch_v79_treasury_requests()
	ApiClient.fetch_v80_gang_members()
	ApiClient.fetch_v80_gang_invites()
	_request_warning_history(0)
	ApiClient.fetch_v81_gang_assets()
	ApiClient.fetch_v81_asset_movements()
	ApiClient.fetch_v82_fleet_access()
	ApiClient.fetch_v84_gang_facilities()


func close_hq(revoke_server_session: bool = true) -> void:
	var was_inside := _inside
	_inside = false
	_session_heartbeat_elapsed = 0.0
	if revoke_server_session and was_inside and ApiClient.active_gang_hq_session_token.length() >= 32:
		ApiClient.exit_v85_gang_hq()
	var world := get_tree().get_first_node_in_group("world_expansion")
	if is_instance_valid(world) and world.has_method("set_gang_training_active"):
		world.call("set_gang_training_active", false)
	if is_instance_valid(world) and world.has_method("close_gang_cctv"):
		world.call("close_gang_cctv")
	# Keep only the objective controls alive while a field activity is in progress.
	visible = _activity_id > 0 or _activity_pending


func _build_ui() -> void:
	var root := Control.new()
	root.name = "GangHQRoot"
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(root)
	_panel = PanelContainer.new()
	_panel.name = "LuxuryGangPanel"
	_panel.anchor_left = 1.0
	_panel.anchor_right = 1.0
	_panel.anchor_top = 0.02
	_panel.anchor_bottom = 0.98
	_panel.offset_left = -330.0
	_panel.offset_right = -12.0
	_panel.offset_top = 0.0
	_panel.offset_bottom = 0.0
	root.add_child(_panel)
	var style := StyleBoxFlat.new()
	style.bg_color = Color("#0f141e")
	style.border_color = Color("#c7a15a")
	style.set_border_width_all(2)
	style.set_corner_radius_all(16)
	style.content_margin_left = 14
	style.content_margin_right = 14
	style.content_margin_top = 12
	style.content_margin_bottom = 12
	_panel.add_theme_stylebox_override("panel", style)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 4)
	_panel.add_child(column)
	var heading := Label.new()
	heading.text = "WISE CITY  |  مقر العصابة"
	heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	heading.add_theme_color_override("font_color", Color("#e6c27a"))
	heading.add_theme_font_size_override("font_size", 17)
	column.add_child(heading)
	_status = Label.new()
	_status.text = "بانتظار بيانات الخادم"
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status.add_theme_color_override("font_color", Color("#e6eaf0"))
	column.add_child(_status)
	var amount_row := HBoxContainer.new()
	_amount = LineEdit.new()
	_amount.placeholder_text = "المبلغ"
	_amount.text = "500"
	_amount.custom_minimum_size.x = 100
	amount_row.add_child(_amount)
	var deposit := _button("إيداع", "deposit")
	amount_row.add_child(deposit)
	var withdraw := _button("طلب سحب", "withdraw")
	amount_row.add_child(withdraw)
	column.add_child(amount_row)
	var treasury_row := HBoxContainer.new()
	_treasury_reason = LineEdit.new()
	_treasury_reason.placeholder_text = "سبب الطلب / الإنذار / الإزالة (8 أحرف على الأقل)"
	_treasury_reason.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	treasury_row.add_child(_treasury_reason)
	_treasury_request_id = LineEdit.new()
	_treasury_request_id.placeholder_text = "رقم الطلب"
	_treasury_request_id.custom_minimum_size.x = 70
	treasury_row.add_child(_treasury_request_id)
	column.add_child(treasury_row)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0.0, 142.0)
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	column.add_child(scroll)
	var scroll_content := VBoxContainer.new()
	scroll_content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll_content.add_theme_constant_override("separation", 5)
	scroll.add_child(scroll_content)
	var warning_heading := Label.new()
	warning_heading.text = "سجل التحذيرات والعقوبات"
	warning_heading.add_theme_color_override("font_color", Color("#e6c27a"))
	scroll_content.add_child(warning_heading)
	_warning_history_display = RichTextLabel.new()
	_warning_history_display.fit_content = true
	_warning_history_display.scroll_active = false
	_warning_history_display.custom_minimum_size = Vector2(0.0, 72.0)
	_warning_history_display.add_theme_color_override("default_color", Color("#e6eaf0"))
	scroll_content.add_child(_warning_history_display)
	var rank_row := HBoxContainer.new()
	_member_account_id = LineEdit.new()
	_member_account_id.placeholder_text = "ID العضو / اللاعب"
	_member_account_id.custom_minimum_size.x = 72
	rank_row.add_child(_member_account_id)
	_rank_option = OptionButton.new()
	_rank_option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for rank in [["نائب","deputy"],["قائد","captain"],["منسق","coordinator"],["محارب","warrior"],["مجند","recruit"]]:
		_rank_option.add_item(rank[0])
		_rank_option.set_item_metadata(_rank_option.item_count - 1, rank[1])
	rank_row.add_child(_rank_option)
	rank_row.add_child(_button("تغيير الرتبة", "rank_change"))
	scroll_content.add_child(rank_row)
	var invite_row := HBoxContainer.new()
	_invite_id = LineEdit.new()
	_invite_id.placeholder_text = "رقم الدعوة الواردة"
	_invite_id.custom_minimum_size.x = 100
	invite_row.add_child(_invite_id)
	invite_row.add_child(_button("تحديث الدعوات", "invites_refresh"))
	invite_row.add_child(_button("قبول الدعوة", "invite_accept"))
	invite_row.add_child(_button("رفض الدعوة", "invite_decline"))
	scroll_content.add_child(invite_row)
	var diplomacy_inputs := HBoxContainer.new()
	_diplomacy_target_id = LineEdit.new()
	_diplomacy_target_id.placeholder_text = "ID العصابة المستهدفة"
	_diplomacy_target_id.custom_minimum_size.x = 110
	diplomacy_inputs.add_child(_diplomacy_target_id)
	_diplomacy_record_id = LineEdit.new()
	_diplomacy_record_id.placeholder_text = "ID التحالف/الحرب"
	_diplomacy_record_id.custom_minimum_size.x = 100
	diplomacy_inputs.add_child(_diplomacy_record_id)
	scroll_content.add_child(diplomacy_inputs)
	var asset_row := HBoxContainer.new()
	_asset_item_key = LineEdit.new()
	_asset_item_key.placeholder_text = "مفتاح العنصر: ammo_bundle"
	_asset_item_key.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	asset_row.add_child(_asset_item_key)
	_asset_quantity = LineEdit.new()
	_asset_quantity.placeholder_text = "الكمية"
	_asset_quantity.text = "1"
	_asset_quantity.custom_minimum_size.x = 58
	asset_row.add_child(_asset_quantity)
	scroll_content.add_child(asset_row)
	var storage_row := HBoxContainer.new()
	_asset_source = LineEdit.new()
	_asset_source.placeholder_text = "من: vault"
	_asset_source.text = "vault"
	_asset_source.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	storage_row.add_child(_asset_source)
	_asset_destination = LineEdit.new()
	_asset_destination.placeholder_text = "إلى: armory"
	_asset_destination.text = "armory"
	_asset_destination.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	storage_row.add_child(_asset_destination)
	scroll_content.add_child(storage_row)
	var vehicle_row := HBoxContainer.new()
	_asset_vehicle_id = LineEdit.new()
	_asset_vehicle_id.placeholder_text = "رقم مركبتك المملوكة"
	_asset_vehicle_id.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	vehicle_row.add_child(_asset_vehicle_id)
	vehicle_row.add_child(_button("سبب العملية", "asset_reason_hint"))
	scroll_content.add_child(vehicle_row)
	_asset_reason = LineEdit.new()
	_asset_reason.placeholder_text = "سبب الحركة / الصرف / الصيانة (8 أحرف)"
	scroll_content.add_child(_asset_reason)
	_fleet_access_record_id = LineEdit.new()
	_fleet_access_record_id.placeholder_text = "رقم التصريح / الحجز V82"
	scroll_content.add_child(_fleet_access_record_id)
	var facility_row := HBoxContainer.new()
	_facility_property_id = LineEdit.new()
	_facility_property_id.placeholder_text = "رقم العقار للمرفق V84"
	_facility_property_id.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	facility_row.add_child(_facility_property_id)
	_facility_door_key = LineEdit.new()
	_facility_door_key.placeholder_text = "مفتاح الباب"
	_facility_door_key.text = "main_gate"
	_facility_door_key.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	facility_row.add_child(_facility_door_key)
	scroll_content.add_child(facility_row)
	var grid := GridContainer.new()
	grid.columns = 2
	grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	grid.add_theme_constant_override("h_separation", 6)
	grid.add_theme_constant_override("v_separation", 4)
	scroll_content.add_child(grid)
	for spec in [
		["المتجر: زي العصابة", "store_outfit"],
		["شراء الذخيرة", "store_ammo"],
		["بدء التدريب", "training_start"],
		["إطلاق تدريبي • تصويب مركزي", "training_fire"],
		["إنهاء الجلسة (نقاط حضور)", "training_complete"],
		["منطقة الموارد", "activity_resources"],
		["منطقة التهريب", "activity_smuggling"],
		["المنطقة الصناعية", "activity_industrial"],
		["تأكيد الهدف الحالي", "activity_objective"],
		["إنهاء النشاط واستلام المكافأة", "activity_complete"],
		["المكافأة اليومية", "daily"],
		["تحديث التوب", "leaderboards"],
		["مراقبة البوابة الغربية", "camera_gate_west"],
		["مراقبة البوابة الشرقية", "camera_gate_east"],
		["مراقبة المحيط الشمالي", "camera_perimeter_north"],
		["مراقبة المرآب", "camera_garage"],
		["إيقاف عرض الكاميرا", "cctv_stop"],
		["تحريك الكاميرا يساراً", "camera_pan_left"],
		["تحريك الكاميرا يميناً", "camera_pan_right"],
		["رفع زاوية الكاميرا", "camera_tilt_up"],
		["خفض زاوية الكاميرا", "camera_tilt_down"],
		["تقريب الصورة", "camera_zoom_in"],
		["إبعاد الصورة", "camera_zoom_out"],
		["إيقاف/تشغيل الكاميرا المختارة", "camera_toggle"],
		["تحديث الأمن والسجلات", "security_refresh"],
		["تفعيل/إلغاء الإغلاق الأمني", "security_lockdown"],
		["دورية البوابة: مسار الدخول", "patrol_gate_entrance"],
		["دورية المحيط: المسار الخارجي", "patrol_perimeter_route"],
		["دورية المحيط: المرآب", "patrol_perimeter_garage"],
		["إيقاف دورية المحيط", "patrol_perimeter_pause"],
		["ترتيب موسم العصابات", "season_refresh"],
		["استلام جائزة الموسم", "season_claim"],
		["اقتراح تحالف", "alliance_propose"],
		["قبول التحالف المحدد", "alliance_accept"],
		["إنهاء التحالف المحدد", "alliance_end"],
		["إعلان حرب رسمية", "war_propose"],
		["قبول إعلان الحرب", "war_accept"],
		["رفض إعلان الحرب", "war_reject"],
		["تحديث الدبلوماسية", "diplomacy_refresh"],
		["عرض نقاط الحرب المحددة", "war_score_refresh"],
		["اعتماد النتيجة بعد انتهاء الحرب", "war_finalize"],
		["تحديث طلبات الخزنة", "treasury_refresh"],
		["اعتماد طلب السحب", "treasury_approve"],
		["إلغاء طلب السحب", "treasury_cancel"],
		["رفض طلب السحب", "treasury_reject"],
		["تحديث أعضاء العصابة", "members_refresh"],
		["إرسال دعوة لعضو", "member_invite"],
		["ترقية العضو إلى ضابط", "member_promote"],
		["إعادة العضو إلى رتبة عضو", "member_demote"],
		["إصدار إنذار للعضو", "member_warning"],
		["إزالة عضو من العصابة", "member_remove"],
		["سجل إدارة العضوية", "members_audit"],
		["سجل التحذيرات والعقوبات", "warnings_history"],
		["التحذيرات الأقدم", "warnings_history_next"],
		["التحذيرات الأحدث", "warnings_history_previous"],
		["أحدث التحذيرات", "warnings_history_latest"],
		["مغادرة العصابة", "member_leave"],
		["تحديث ممتلكات العصابة V81", "assets_refresh"],
		["شراء مخزون للخزنة", "asset_purchase"],
		["نقل مخزون بين الأقسام", "asset_transfer"],
		["صرف عهدة لعضو", "asset_issue"],
		["إرجاع عهدتي للخزنة", "asset_return"],
		["استرجاع عهدة عضو", "asset_reclaim"],
		["إضافة مركبتي للأسطول", "fleet_register"],
		["إيقاف المركبة للصيانة", "fleet_maintenance"],
		["إعادة المركبة للخدمة", "fleet_available"],
		["سحب مركبتي من الأسطول", "fleet_withdraw"],
		["سجل حركة الممتلكات", "assets_movements"],
		["تحديث تصاريح الأسطول V82", "fleet_access_refresh"],
		["منح تصريح وصول لعضو", "fleet_access_grant"],
		["حجز تصريح مركبة", "fleet_book"],
		["تأكيد تفويض الاستلام", "fleet_handover"],
		["إلغاء تصريح الوصول", "fleet_access_revoke"],
		["إنهاء حجز المركبة", "fleet_release"],
		["إلغاء قيادة العضو فوراً", "fleet_driver_revoke"],
		["تحديث مرافق العصابة V84", "facilities_refresh"],
		["تسجيل عقار بموافقة مالكه", "facility_register"],
		["اعتماد طلب المرفق", "facility_approve"],
		["إلغاء تخصيص المرفق", "facility_retire"],
		["التحقق من دخول الباب", "facility_access"],
		["الخروج الآمن من الباب", "facility_exit"],
		["قفل الباب المحدد", "facility_lock"],
		["فتح الباب المحدد", "facility_unlock"],
		["سجل دخول المقر", "facility_logs"],
		["عرض السائق الحالي", "fleet_driver_active"]
	]:
		var b := _button(spec[0], spec[1])
		grid.add_child(b)
	var bottom := HBoxContainer.new()
	column.add_child(bottom)
	var refresh := _button("تحديث", "refresh")
	bottom.add_child(refresh)
	var audit := _button("سجل دخول المقر", "audit")
	bottom.add_child(audit)
	var leave := _button("مغادرة المقر", "exit")
	bottom.add_child(leave)


func _button(caption: String, action: String) -> Button:
	var button := Button.new()
	button.text = caption
	button.custom_minimum_size = Vector2(0, 34)
	button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	button.add_theme_color_override("font_color", Color("#f4ead6"))
	var normal := StyleBoxFlat.new()
	normal.bg_color = Color("#263344")
	normal.border_color = Color("#8f7545")
	normal.set_border_width_all(1)
	normal.set_corner_radius_all(8)
	button.add_theme_stylebox_override("normal", normal)
	button.pressed.connect(_on_action.bind(action))
	return button


func _on_action(action: String) -> void:
	if not _inside and not action in ["activity_objective", "activity_complete"]:
		return
	if action == "audit":
		ApiClient.fetch_v85_gang_hq_audit()
		return
	match action:
		"deposit":
			var amount := _read_amount()
			if amount > 0: ApiClient.deposit_v73_gang_vault(amount)
		"withdraw":
			var amount := _read_amount()
			if amount > 0 and _treasury_reason.text.strip_edges().length() >= 8:
				ApiClient.create_v79_treasury_request(amount, _treasury_reason.text)
			else:
				_status.text = "أدخل مبلغاً صحيحاً وسبباً لا يقل عن 8 أحرف."
		"treasury_refresh":
			ApiClient.fetch_v79_treasury_requests()
		"treasury_approve":
			var request_id := _read_positive_id(_treasury_request_id, "أدخل رقم طلب السحب.")
			if request_id > 0: ApiClient.approve_v79_treasury_request(request_id)
		"treasury_cancel":
			var cancel_id := _read_positive_id(_treasury_request_id, "أدخل رقم طلب السحب.")
			if cancel_id > 0: ApiClient.cancel_v79_treasury_request(cancel_id)
		"treasury_reject":
			var reject_id := _read_positive_id(_treasury_request_id, "أدخل رقم طلب السحب.")
			if reject_id > 0: ApiClient.reject_v79_treasury_request(reject_id)
		"invites_refresh":
			ApiClient.fetch_v80_gang_invites()
		"invite_accept":
			var accepted_invite := _read_positive_id(_invite_id, "أدخل رقم الدعوة الواردة.")
			if accepted_invite > 0: ApiClient.accept_v80_gang_invite(accepted_invite)
		"invite_decline":
			var declined_invite := _read_positive_id(_invite_id, "أدخل رقم الدعوة الواردة.")
			if declined_invite > 0: ApiClient.decline_v80_gang_invite(declined_invite)
		"member_leave":
			if _treasury_reason.text.strip_edges().length() >= 8:
				ApiClient.leave_v80_gang(_treasury_reason.text)
			else:
				_status.text = "أدخل سبب المغادرة (8 أحرف على الأقل)."
		"members_refresh":
			ApiClient.fetch_v80_gang_members()
		"member_invite":
			var invite_account := _read_positive_id(_member_account_id, "أدخل رقم حساب اللاعب.")
			if invite_account > 0: ApiClient.create_v80_gang_invite(invite_account)
		"member_promote":
			var promote_account := _read_positive_id(_member_account_id, "أدخل رقم حساب العضو.")
			if promote_account > 0: ApiClient.set_v80_gang_member_rank(promote_account, "captain")
		"member_demote":
			var demote_account := _read_positive_id(_member_account_id, "أدخل رقم حساب العضو.")
			if demote_account > 0: ApiClient.set_v80_gang_member_rank(demote_account, "recruit")
		"member_warning":
			var warning_account := _read_positive_id(_member_account_id, "أدخل رقم حساب العضو.")
			if warning_account > 0 and _treasury_reason.text.strip_edges().length() >= 8:
				ApiClient.warn_v80_gang_member(warning_account, _treasury_reason.text)
			else:
				_status.text = "أدخل رقم الحساب وسبباً لا يقل عن 8 أحرف."
		"member_remove":
			var remove_account := _read_positive_id(_member_account_id, "أدخل رقم حساب العضو.")
			if remove_account > 0 and _treasury_reason.text.strip_edges().length() >= 8:
				ApiClient.remove_v80_gang_member(remove_account, _treasury_reason.text)
			else:
				_status.text = "أدخل رقم الحساب وسبب الإزالة (8 أحرف على الأقل)."
		"members_audit":
			ApiClient.fetch_v80_gang_audit()
		"warnings_history", "warnings_history_latest":
			_request_warning_history(0)
		"warnings_history_next":
			var next_warning_offset := _warning_history_offset + 30
			if next_warning_offset < _warning_history_total:
				_request_warning_history(next_warning_offset)
			else:
				_status.text = "وصلت إلى نهاية سجل التحذيرات. الإجمالي: %d" % _warning_history_total
		"warnings_history_previous":
			if _warning_history_offset >= 30:
				_request_warning_history(maxi(0, _warning_history_offset - 30))
			else:
				_status.text = "أنت في أحدث صفحة من سجل التحذيرات."
		"assets_refresh":
			ApiClient.fetch_v81_gang_assets()
		"asset_purchase":
			if _asset_quantity.text.is_valid_int() and int(_asset_quantity.text) > 0:
				ApiClient.purchase_v73_gang_item(_asset_item_key.text, int(_asset_quantity.text))
			else: _status.text = "أدخل كمية صحيحة."
		"asset_transfer":
			if _asset_quantity.text.is_valid_int() and int(_asset_quantity.text) > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.transfer_v81_storage(_asset_item_key.text, int(_asset_quantity.text), _asset_source.text.strip_edges(), _asset_destination.text.strip_edges(), _asset_reason.text)
			else: _status.text = "تحقق من الكمية وسبب النقل."
		"asset_issue":
			var custody_target := _read_positive_id(_member_account_id, "أدخل ID العضو المستلم.")
			if custody_target > 0 and _asset_quantity.text.is_valid_int() and int(_asset_quantity.text) > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.issue_v81_storage(_asset_item_key.text, int(_asset_quantity.text), custody_target, _asset_source.text.strip_edges(), _asset_reason.text)
			else: _status.text = "أدخل العضو والكمية والسبب."
		"asset_return":
			if _asset_quantity.text.is_valid_int() and int(_asset_quantity.text) > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.return_v81_storage(_asset_item_key.text, int(_asset_quantity.text), _asset_reason.text)
			else: _status.text = "أدخل الكمية وسبب الإرجاع."
		"asset_reclaim":
			var reclaim_target := _read_positive_id(_member_account_id, "أدخل ID العضو صاحب العهدة.")
			if reclaim_target > 0 and _asset_quantity.text.is_valid_int() and int(_asset_quantity.text) > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.reclaim_v81_storage(_asset_item_key.text, int(_asset_quantity.text), reclaim_target, _asset_reason.text)
			else: _status.text = "أدخل العضو والكمية وسبب الاسترجاع."
		"fleet_register":
			var register_vehicle := _read_positive_id(_asset_vehicle_id, "أدخل رقم المركبة.")
			if register_vehicle > 0: ApiClient.register_v81_fleet_vehicle(register_vehicle, _asset_reason.text)
		"fleet_maintenance", "fleet_available":
			var fleet_vehicle := _read_positive_id(_asset_vehicle_id, "أدخل رقم المركبة.")
			if fleet_vehicle > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.set_v81_fleet_status(fleet_vehicle, "maintenance" if action == "fleet_maintenance" else "available", _asset_reason.text)
		"fleet_withdraw":
			var withdraw_vehicle := _read_positive_id(_asset_vehicle_id, "أدخل رقم المركبة.")
			if withdraw_vehicle > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.withdraw_v81_fleet_vehicle(withdraw_vehicle, _asset_reason.text)
		"assets_movements":
			ApiClient.fetch_v81_asset_movements()
		"fleet_access_refresh":
			ApiClient.fetch_v82_fleet_access()
		"fleet_access_grant":
			var grant_vehicle := _read_positive_id(_asset_vehicle_id, "أدخل رقم المركبة.")
			var grant_member := _read_positive_id(_member_account_id, "أدخل ID العضو المستفيد.")
			if grant_vehicle > 0 and grant_member > 0:
				ApiClient.grant_v82_fleet_access(grant_vehicle, grant_member, _asset_reason.text)
		"fleet_book":
			var book_vehicle := _read_positive_id(_asset_vehicle_id, "أدخل رقم المركبة.")
			if book_vehicle > 0: ApiClient.book_v82_fleet_vehicle(book_vehicle)
		"fleet_handover":
			var handover_id := _read_positive_id(_fleet_access_record_id, "أدخل رقم الحجز.")
			if handover_id > 0: ApiClient.confirm_v82_fleet_handover(handover_id, _asset_reason.text)
		"fleet_access_revoke":
			var key_id := _read_positive_id(_fleet_access_record_id, "أدخل رقم التصريح.")
			if key_id > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.revoke_v82_fleet_access(key_id, _asset_reason.text)
		"fleet_release":
			var release_id := _read_positive_id(_fleet_access_record_id, "أدخل رقم الحجز.")
			if release_id > 0: ApiClient.release_v82_fleet_booking(release_id, _asset_reason.text)
		"fleet_driver_active":
			var active_vehicle := _read_positive_id(_asset_vehicle_id, "أدخل رقم المركبة.")
			if active_vehicle > 0: ApiClient.fetch_v83_active_driver(active_vehicle)
		"fleet_driver_revoke":
			var revoke_vehicle := _read_positive_id(_asset_vehicle_id, "أدخل رقم المركبة.")
			if revoke_vehicle > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.revoke_v83_shared_driver(revoke_vehicle, _asset_reason.text)
			else:
				_status.text = "أدخل رقم المركبة وسبباً لا يقل عن 8 أحرف."
		"facilities_refresh":
			ApiClient.fetch_v84_gang_facilities()
		"facility_register":
			var register_property := _read_positive_id(_facility_property_id, "أدخل رقم العقار.")
			if register_property > 0: ApiClient.register_v84_gang_facility(register_property)
		"facility_approve":
			var approve_property := _read_positive_id(_facility_property_id, "أدخل رقم العقار.")
			if approve_property > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.approve_v84_gang_facility(approve_property, _asset_reason.text)
			else: _status.text = "أدخل رقم العقار وسبب اعتماد لا يقل عن 8 أحرف."
		"facility_retire":
			var retire_property := _read_positive_id(_facility_property_id, "أدخل رقم العقار.")
			if retire_property > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.retire_v84_gang_facility(retire_property, _asset_reason.text)
			else: _status.text = "أدخل رقم العقار وسبب إلغاء لا يقل عن 8 أحرف."
		"facility_access", "facility_exit":
			var access_property := _read_positive_id(_facility_property_id, "أدخل رقم العقار.")
			if access_property > 0:
				ApiClient.check_v84_facility_access(access_property, _facility_door_key.text,
					"enter" if action == "facility_access" else "exit")
		"facility_lock", "facility_unlock":
			var door_property := _read_positive_id(_facility_property_id, "أدخل رقم العقار.")
			if door_property > 0 and _asset_reason.text.strip_edges().length() >= 8:
				ApiClient.set_v84_facility_door(door_property, _facility_door_key.text,
					action == "facility_lock", _asset_reason.text)
			else: _status.text = "أدخل العقار والباب وسبباً لا يقل عن 8 أحرف."
		"facility_logs":
			var logs_property := _read_positive_id(_facility_property_id, "أدخل رقم العقار.")
			if logs_property > 0: ApiClient.fetch_v84_facility_logs(logs_property)
		"asset_reason_hint":
			_status.text = "اكتب سبباً واضحاً في خانة سبب العملية قبل النقل أو الصرف أو تغيير حالة المركبة."
		"store_outfit":
			ApiClient.purchase_v73_gang_item("gang_outfit")
		"store_ammo":
			ApiClient.purchase_v73_gang_item("ammo_bundle")
		"training_start":
			ApiClient.start_v73_gang_training()
		"training_fire":
			if _training_id <= 0:
				_status.text = "ابدأ جلسة التدريب أولاً."
			else:
				var world := get_tree().get_first_node_in_group("world_expansion")
				if not is_instance_valid(world) or not world.has_method("fire_gang_training_shot"):
					_status.text = "نظام ميدان التدريب غير متاح حالياً."
				else:
					var shot: Dictionary = world.call("fire_gang_training_shot")
					if not bool(shot.get("ok", false)):
						_status.text = str(shot.get("reason", "تعذر تنفيذ الطلقة التدريبية."))
					elif bool(shot.get("hit", false)):
						_status.text = "إصابة %s: +%d | إصابات: %d | إخفاقات: %d | مجموع محلي: %d — لا تُرسل هذه النقاط للخادم." % [str(shot.get("zone", "outer")), int(shot.get("points", 0)), int(shot.get("hits", 0)), int(shot.get("misses", 0)), int(shot.get("score", 0))]
					else:
						_status.text = "لم تصب الهدف | إصابات: %d | إخفاقات: %d | مجموع محلي: %d — لا تُرسل هذه النقاط للخادم." % [int(shot.get("hits", 0)), int(shot.get("misses", 0)), int(shot.get("score", 0))]
		"training_complete":
			if _training_id > 0: ApiClient.complete_v73_gang_training(_training_id)
			else: _status.text = "ابدأ جلسة التدريب أولاً."
		"activity_resources":
			_start_activity("resources")
		"activity_smuggling":
			_start_activity("smuggling")
		"activity_industrial":
			_start_activity("industrial")
		"activity_objective":
			if _activity_id > 0 and not _current_objective_key.is_empty():
				ApiClient.complete_v73_gang_activity_objective(_activity_id, _current_objective_key)
			else:
				_status.text = "لا يوجد هدف ميداني نشط."
		"activity_complete":
			if _activity_id > 0: ApiClient.complete_v73_gang_activity(_activity_id)
			else: _status.text = "ابدأ نشاطاً أولاً."
		"rank_change":
			if not _member_account_id.text.strip_edges().is_valid_int() or int(_member_account_id.text) <= 0:
				_status.text = "أدخل رقم حساب العضو بشكل صحيح."
				return
			var rank_key := str(_rank_option.get_item_metadata(_rank_option.selected))
			ApiClient.set_v80_gang_member_rank(int(_member_account_id.text), rank_key)
		"daily":
			ApiClient.claim_v73_gang_daily_reward()
		"leaderboards":
			ApiClient.fetch_v73_gang_leaderboards()
			ApiClient.fetch_v73_gang_individual_leaderboards()
		"camera_gate_west":
			ApiClient.view_v76_gang_camera("gate_west")
		"camera_gate_east":
			ApiClient.view_v76_gang_camera("gate_east")
		"camera_perimeter_north":
			ApiClient.view_v76_gang_camera("perimeter_north")
		"camera_garage":
			ApiClient.view_v76_gang_camera("garage")
		"camera_pan_left":
			_configure_selected_camera(_selected_camera_pan - 12.0, _selected_camera_tilt, _selected_camera_fov, _selected_camera_enabled)
		"camera_pan_right":
			_configure_selected_camera(_selected_camera_pan + 12.0, _selected_camera_tilt, _selected_camera_fov, _selected_camera_enabled)
		"camera_tilt_up":
			_configure_selected_camera(_selected_camera_pan, _selected_camera_tilt + 5.0, _selected_camera_fov, _selected_camera_enabled)
		"camera_tilt_down":
			_configure_selected_camera(_selected_camera_pan, _selected_camera_tilt - 5.0, _selected_camera_fov, _selected_camera_enabled)
		"camera_zoom_in":
			_configure_selected_camera(_selected_camera_pan, _selected_camera_tilt, _selected_camera_fov - 5.0, _selected_camera_enabled)
		"camera_zoom_out":
			_configure_selected_camera(_selected_camera_pan, _selected_camera_tilt, _selected_camera_fov + 5.0, _selected_camera_enabled)
		"camera_toggle":
			_configure_selected_camera(_selected_camera_pan, _selected_camera_tilt, _selected_camera_fov, not _selected_camera_enabled)
		"cctv_stop":
			var world := get_tree().get_first_node_in_group("world_expansion")
			if is_instance_valid(world) and world.has_method("close_gang_cctv"):
				world.call("close_gang_cctv")
			_status.text = "تمت العودة إلى كاميرا اللاعب."
		"security_refresh":
			ApiClient.fetch_v76_gang_security()
			ApiClient.fetch_v76_gang_security_events()
		"security_lockdown":
			ApiClient.set_v76_gang_lockdown(not _security_lockdown)
		"patrol_gate_entrance":
			ApiClient.assign_v76_gang_patrol("gate", "entrance", "active")
		"patrol_perimeter_route":
			ApiClient.assign_v76_gang_patrol("perimeter", "perimeter", "active")
		"patrol_perimeter_garage":
			ApiClient.assign_v76_gang_patrol("perimeter", "garage", "active")
		"patrol_perimeter_pause":
			ApiClient.assign_v76_gang_patrol("perimeter", "stationary", "paused")
		"season_refresh":
			ApiClient.fetch_v77_gang_season()
		"season_claim":
			ApiClient.claim_v77_gang_season_prize()
		"alliance_propose":
			var alliance_target_id := _read_positive_id(_diplomacy_target_id, "أدخل رقم العصابة المستهدفة.")
			if alliance_target_id > 0: ApiClient.propose_v77_gang_alliance(alliance_target_id)
		"alliance_accept":
			var alliance_accept_id := _read_positive_id(_diplomacy_record_id, "أدخل رقم طلب التحالف.")
			if alliance_accept_id > 0: ApiClient.accept_v77_gang_alliance(alliance_accept_id)
		"alliance_end":
			var alliance_end_id := _read_positive_id(_diplomacy_record_id, "أدخل رقم التحالف.")
			if alliance_end_id > 0: ApiClient.end_v77_gang_alliance(alliance_end_id)
		"war_propose":
			var war_target_id := _read_positive_id(_diplomacy_target_id, "أدخل رقم العصابة المستهدفة.")
			if war_target_id > 0: ApiClient.propose_v77_gang_war(war_target_id)
		"war_accept":
			var war_accept_id := _read_positive_id(_diplomacy_record_id, "أدخل رقم إعلان الحرب.")
			if war_accept_id > 0: ApiClient.accept_v77_gang_war(war_accept_id)
		"war_reject":
			var war_reject_id := _read_positive_id(_diplomacy_record_id, "أدخل رقم إعلان الحرب.")
			if war_reject_id > 0: ApiClient.reject_v77_gang_war(war_reject_id)
		"war_score_refresh":
			var score_war_id := _read_positive_id(_diplomacy_record_id, "أدخل رقم الحرب لعرض نقاطها.")
			if score_war_id > 0: ApiClient.fetch_v78_gang_war_score(score_war_id)
		"war_finalize":
			var finalize_war_id := _read_positive_id(_diplomacy_record_id, "أدخل رقم الحرب المنتهية.")
			if finalize_war_id > 0: ApiClient.finalize_v78_gang_war(finalize_war_id)
		"diplomacy_refresh":
			ApiClient.fetch_v77_gang_diplomacy()
		"refresh":
			ApiClient.fetch_v73_gang_hq()
			ApiClient.fetch_v73_gang_leaderboards()
		"exit":
			exit_requested.emit()
	_status.text = "تم إرسال الطلب إلى الخادم..."


func _configure_selected_camera(pan: float, tilt: float, fov: float, enabled: bool) -> void:
	if _selected_camera_key.is_empty():
		_status.text = "اختر كاميرا أولاً."
		return
	var next_pan := clampf(pan, -180.0, 180.0)
	var next_tilt := clampf(tilt, -35.0, 35.0)
	var next_fov := clampf(fov, 35.0, 90.0)
	ApiClient.configure_v76_gang_camera(_selected_camera_key, enabled, next_pan, next_tilt, next_fov)


func _read_positive_id(field: LineEdit, error_message: String) -> int:
	if field == null or not field.text.strip_edges().is_valid_int() or int(field.text) <= 0:
		_status.text = error_message
		return 0
	return int(field.text)


func _read_amount() -> int:
	if not _amount.text.is_valid_int():
		_status.text = "أدخل مبلغاً صحيحاً."
		return 0
	var amount := int(_amount.text)
	if amount <= 0 or amount > 1000000:
		_status.text = "المبلغ يجب أن يكون بين 1 و1,000,000."
		return 0
	return amount


func _start_activity(key: String) -> void:
	_activity_key = key
	_activity_pending = true
	ApiClient.start_v73_gang_activity(key)


func _set_activity_waypoint(objective: Dictionary) -> void:
	var world := get_tree().get_first_node_in_group("world_expansion")
	if is_instance_valid(world) and world.has_method("set_gang_activity_waypoint"):
		world.call("set_gang_activity_waypoint", objective)


func _on_api_result(operation: String, success: bool, payload: Dictionary) -> void:
	# Always release the history request lock, even if the HQ was closed while
	# the response was in flight; otherwise reopening the HQ would block paging.
	if operation == "v80_warning_history":
		_warning_history_pending = false
	if not _inside and _activity_id <= 0 and not _activity_pending:
		return
	if not success and operation == "v85_gang_hq_heartbeat":
		var world := get_tree().get_first_node_in_group("world_expansion")
		if is_instance_valid(world) and world.has_method("handle_gang_hq_session_lost"):
			world.call("handle_gang_hq_session_lost")
		_inside = false
		_session_heartbeat_elapsed = 0.0
		visible = _activity_id > 0 or _activity_pending
		_status.text = "انتهت صلاحية جلسة المقر أو تم إلغاؤها. أُعيدت الشخصية إلى المدخل؛ ادخل مجدداً من الباب الرئيسي."
		return
	if not success and (operation.begins_with("v73_gang_") or operation.begins_with("v76_gang_") or operation.begins_with("v77_gang_") or operation.begins_with("v79_treasury_") or operation.begins_with("v80_") or operation.begins_with("v81_") or operation.begins_with("v82_") or operation.begins_with("v83_") or operation.begins_with("v84_") or operation.begins_with("v85_")):
		if operation == "v73_gang_activity_start":
			_activity_pending = false
			if not _inside:
				visible = false
		_status.text = "تعذر تنفيذ العملية: " + str(payload.get("detail", payload))
		return
	match operation:
		"v73_gang_hq_state":
			_gang_hq_no = int(payload.get("hq_no", 0))
			var members: Array = payload.get("members", []) if payload.get("members", []) is Array else []
			var member_lines: Array[String] = []
			for member in members.slice(0, 5):
				member_lines.append("#%s — %s" % [str(member.get("account_id", "?")), str(member.get("rank", "member"))])
			_status.text = "العصابة: %s | المقر %s | الغرفة %s\nرتبتك: %s | الأعضاء: %s\n%s" % [
				str(payload.get("gang_name", "—")), str(payload.get("hq_no", "—")),
				str(payload.get("room_no", "—")), str(payload.get("rank", "—")),
				str(members.size()), " | ".join(member_lines)]
		"v73_gang_active_activity":
			if bool(payload.get("active", false)):
				_activity_id = int(payload.get("activity_id", 0))
				_activity_pending = false
				_activity_objectives = payload.get("objectives", []) if payload.get("objectives", []) is Array else []
				var next_objective: Dictionary = payload.get("next_objective", {}) if payload.get("next_objective", {}) is Dictionary else {}
				_current_objective_key = str(next_objective.get("key", ""))
				_set_activity_waypoint(next_objective)
				if not next_objective.is_empty():
					_status.text = "استعدنا نشاطك السابق. الهدف الحالي: " + str(next_objective.get("title", ""))
				else:
					_status.text = "استعدنا النشاط؛ كل الأهداف مكتملة، يمكنك استلام المكافأة بعد المدة المطلوبة."
			else:
				_activity_id = 0
				_activity_objectives.clear()
				_current_objective_key = ""
				_set_activity_waypoint({})
		"v73_gang_vault_deposit":
			_status.text = "تم إيداع المبلغ. رصيدك: %s | رصيد العصابة: %s" % [
				str(payload.get("personal_cash", "—")), str(payload.get("gang_cash", "—"))]
		"v79_treasury_create":
			_treasury_request_id.text = str(payload.get("request_id", ""))
			_status.text = "تم إرسال طلب السحب #%s بمبلغ %s. ينتظر موافقة الزعيم أو النائب." % [
				str(payload.get("request_id", "—")), str(payload.get("amount", "—"))]
			ApiClient.fetch_v79_treasury_requests()
		"v79_treasury_list":
			var requests: Array = payload.get("requests", []) if payload.get("requests", []) is Array else []
			var pending := 0
			var request_lines: Array[String] = []
			for request in requests:
				var state := str(request.get("status", ""))
				if state == "pending": pending += 1
				if request_lines.size() < 5:
					request_lines.append("#%s | %s | %s | %s" % [
						str(request.get("id", "—")), str(request.get("amount", 0)),
						state, str(request.get("reason", ""))])
			_status.text = "خزنة العصابة: %s | الطلبات المعلقة: %d | السجلات: %d\n%s" % [
				str(payload.get("treasury_cash", 0)), pending, requests.size(),
				"\n".join(request_lines)]
		"v79_treasury_approve":
			_status.text = "تم اعتماد الطلب #%s وصرف %s إلى صاحبه. رصيد الخزنة: %s" % [
				str(payload.get("request_id", "—")), str(payload.get("amount", "—")),
				str(payload.get("treasury_cash", "—"))]
			ApiClient.fetch_v79_treasury_requests()
		"v79_treasury_cancel":
			_status.text = "تم إلغاء طلب السحب #%s." % str(payload.get("request_id", "—"))
			ApiClient.fetch_v79_treasury_requests()
		"v79_treasury_reject":
			_status.text = "تم رفض طلب السحب #%s وتسجيل القرار في سجل العصابة." % str(payload.get("request_id", "—"))
			ApiClient.fetch_v79_treasury_requests()
		"v80_members":
			var members: Array = payload.get("members", []) if payload.get("members", []) is Array else []
			var member_lines: Array[String] = []
			for item in members.slice(0, 8):
				member_lines.append("#%s | %s | إنذارات: %s" % [
					str(item.get("account_id", "—")),
					str(item.get("effective_rank", item.get("rank", "member"))),
					str(item.get("active_warnings", 0))])
			_status.text = "إدارة الأعضاء V80 | العدد النشط: %s\n%s" % [
				str(payload.get("member_count", members.size())), "\n".join(member_lines)]
		"v80_invites":
			var invites: Array = payload.get("invites", []) if payload.get("invites", []) is Array else []
			var invite_lines: Array[String] = []
			for item in invites.slice(0, 6):
				invite_lines.append("#%s | %s | تنتهي: %s" % [str(item.get("id", "—")), str(item.get("gang_name", "عصابة")), str(item.get("expires_at", "—"))])
			_status.text = "دعوات العصابات الواردة: %s\n%s" % [str(invites.size()), "\n".join(invite_lines)]
		"v80_invite_accept":
			_status.text = "تم قبول الدعوة والانضمام إلى العصابة."
			ApiClient.fetch_v80_gang_members()
		"v80_invite_decline":
			_status.text = "تم رفض الدعوة."
			ApiClient.fetch_v80_gang_invites()
		"v80_invite":
			_status.text = "تم إرسال الدعوة رقم #%s وتنتهي بعد 24 ساعة." % str(payload.get("invite_id", "—"))
		"v80_rank":
			_status.text = "تم تحديث رتبة العضو #%s إلى %s." % [
				str(payload.get("account_id", "—")), str(payload.get("rank", "—"))]
			ApiClient.fetch_v80_gang_members()
		"v80_remove":
			_status.text = "تمت إزالة العضو #%s من العصابة مع تسجيل السبب." % str(payload.get("account_id", "—"))
			ApiClient.fetch_v80_gang_members()
		"v80_warning":
			_status.text = "تم تسجيل الإنذار #%s | الإنذارات النشطة: %s | إزالة تلقائية: %s" % [
				str(payload.get("warning_id", "—")), str(payload.get("active_warnings", 0)),
				"نعم" if bool(payload.get("member_removed", false)) else "لا"]
			ApiClient.fetch_v80_gang_members()
		"v80_leave":
			_status.text = "تمت مغادرة العصابة. أعد تسجيل الدخول لتحديث صلاحيات الجلسة."
		"v80_warning_history":
			_warning_history_pending = false
			var warnings: Array = payload.get("warnings", []) if payload.get("warnings", []) is Array else []
			_warning_history_total = int(payload.get("total", 0))
			_warning_history_offset = int(payload.get("offset", _warning_history_offset))
			var warning_lines: Array[String] = []
			for warning in warnings:
				var archived := str(warning.get("effective_status", "")) == "archived"
				warning_lines.append("#%s | لاعب #%s (%s) | %s | %s | %s" % [
					str(warning.get("id", "—")), str(warning.get("target_id", "—")),
					str(warning.get("target_name", "لاعب")),
					"مؤرشف" if archived else "نشط",
					str(warning.get("issuer_name", "الإدارة")),
					str(warning.get("reason", ""))])
			_warning_history_display.text = "الإجمالي: %s | الصفحة تبدأ من: %s\n%s" % [
				str(_warning_history_total), str(_warning_history_offset),
				"\n".join(warning_lines) if not warning_lines.is_empty() else "لا توجد تحذيرات في هذه الصفحة."]
			_status.text = "تم تحديث سجل التحذيرات والعقوبات."
		"v80_audit":
			var events: Array = payload.get("events", []) if payload.get("events", []) is Array else []
			var audit_lines: Array[String] = []
			for item in events.slice(0, 8):
				audit_lines.append("%s | #%s ← #%s | %s" % [
					str(item.get("action", "event")), str(item.get("target_id", "—")),
					str(item.get("actor_id", "—")), str(item.get("reason", ""))])
			_status.text = "سجل إدارة العصابة V80 | الأحداث: %s\n%s" % [
				str(events.size()), "\n".join(audit_lines)]
		"v73_gang_store_purchase":
			_status.text = "تم الشراء وإضافة العنصر إلى مخزون العصابة."
		"v81_assets":
			var stock: Array = payload.get("storage", []) if payload.get("storage", []) is Array else []
			var custody: Array = payload.get("custody", []) if payload.get("custody", []) is Array else []
			var fleet: Array = payload.get("fleet", []) if payload.get("fleet", []) is Array else []
			var stock_lines: Array[String] = []
			for item in stock.slice(0, 6):
				stock_lines.append("%s ×%s — %s" % [str(item.get("item_key", "—")), str(item.get("quantity", 0)), str(item.get("location", "vault"))])
			var custody_lines: Array[String] = []
			for item in custody.slice(0, 5):
				custody_lines.append("#%s | %s ×%s" % [str(item.get("account_id", "—")), str(item.get("item_key", "—")), str(item.get("quantity", 0))])
			var fleet_lines: Array[String] = []
			for vehicle in fleet.slice(0, 5):
				fleet_lines.append("#%s %s | %s | المساهم #%s" % [str(vehicle.get("vehicle_id", "—")), str(vehicle.get("display_name", vehicle.get("model_id", "مركبة"))), str(vehicle.get("display_status", vehicle.get("status", "—"))), str(vehicle.get("contributor_id", "—"))])
			var treasury: Dictionary = payload.get("treasury", {}) if payload.get("treasury", {}) is Dictionary else {}
			_status.text = "ممتلكات العصابة V81 | الخزنة: %s نقداً / %s ألماس / %s نفوذ\nالمخزون: %d نوع/موقع | العهد: %d | الأسطول: %d مركبة\n%s\nالعهد المسجلة:\n%s\n%s\nتنبيه: الملكية القانونية للمركبة تبقى للمساهم." % [
				str(treasury.get("cash", 0)), str(treasury.get("diamonds", 0)), str(treasury.get("influence", 0)),
				stock.size(), custody.size(), fleet.size(), "\n".join(stock_lines), "\n".join(custody_lines), "\n".join(fleet_lines)]
		"v81_movements":
			var events: Array = payload.get("events", []) if payload.get("events", []) is Array else []
			var lines: Array[String] = []
			for event in events.slice(0, 8):
				lines.append("%s | %s ×%s | #%s" % [str(event.get("action", "—")), str(event.get("item_key", "—")), str(event.get("quantity", 0)), str(event.get("actor_id", "—"))])
			_status.text = "سجل الممتلكات V81: %d حركة\n%s" % [events.size(), "\n".join(lines)]
		"v81_store_purchase":
			_status.text = "تم شراء %s ×%s وإيداعها في الخزنة المركزية." % [str(payload.get("item_key", "—")), str(payload.get("quantity", 0))]
			ApiClient.fetch_v81_gang_assets()
		"v81_storage_transfer":
			_status.text = "تم نقل %s ×%s من %s إلى %s." % [str(payload.get("item_key", "—")), str(payload.get("quantity", 0)), str(payload.get("source", "")), str(payload.get("destination", ""))]
			ApiClient.fetch_v81_gang_assets()
		"v81_storage_issue":
			_status.text = "تم تسجيل عهدة %s ×%s للعضو #%s." % [str(payload.get("item_key", "—")), str(payload.get("quantity_issued", 0)), str(payload.get("account_id", "—"))]
			ApiClient.fetch_v81_gang_assets()
		"v81_storage_return":
			_status.text = "تم إرجاع %s ×%s إلى الخزنة." % [str(payload.get("item_key", "—")), str(payload.get("quantity_returned", 0))]
			ApiClient.fetch_v81_gang_assets()
		"v81_storage_reclaim":
			_status.text = "تم استرجاع %s ×%s من عهدة العضو #%s." % [str(payload.get("item_key", "—")), str(payload.get("quantity_reclaimed", 0)), str(payload.get("account_id", "—"))]
			ApiClient.fetch_v81_gang_assets()
		"v81_fleet_register":
			_status.text = "تم تسجيل المركبة #%s في أسطول العصابة. تبقى الملكية القانونية لصاحبها." % str(payload.get("vehicle_id", "—"))
			ApiClient.fetch_v81_gang_assets()
		"v81_fleet_status":
			_status.text = "تم تحديث حالة المركبة #%s إلى %s." % [str(payload.get("vehicle_id", "—")), str(payload.get("status", "—"))]
			ApiClient.fetch_v81_gang_assets()
		"v81_fleet_withdraw":
			_status.text = "تم سحب المركبة #%s من قائمة أسطول العصابة." % str(payload.get("vehicle_id", "—"))
			ApiClient.fetch_v81_gang_assets()
		"v83_driver_revoke":
			_status.text = "تم إيقاف تفويض السائق وإعادة المركبة #%s إلى حالة التخزين الآمن." % str(payload.get("vehicle_id", "—"))
			ApiClient.fetch_v82_fleet_access()
		"v83_driver_active":
			_status.text = "السائق الحالي للمركبة #%s: الحساب #%s | انتهاء التصريح: %s" % [str(payload.get("vehicle_id", "—")), str(payload.get("driver_id", "—")), str(payload.get("expires_at", "—"))]
		"v82_fleet_access":
			var keys: Array = payload.get("keys", []) if payload.get("keys", []) is Array else []
			var bookings: Array = payload.get("bookings", []) if payload.get("bookings", []) is Array else []
			var lines: Array[String] = []
			for item in keys.slice(0, 5):
				lines.append("تصريح #%s | مركبة #%s | عضو #%s" % [str(item.get("id", "—")), str(item.get("vehicle_id", "—")), str(item.get("grantee_id", "—"))])
			for item in bookings.slice(0, 5):
				lines.append("حجز #%s | مركبة #%s | %s" % [str(item.get("id", "—")), str(item.get("vehicle_id", "—")), str(item.get("status", "—"))])
			_status.text = "تصاريح الأسطول V82/V83 | التصاريح: %d | الحجوزات: %d\n%s\nالتفويض المؤكد يتيح للسائق المعيّن إصدار عقد قيادة خادمي مؤقت؛ الملكية والصيانة والبيع تبقى للمالك." % [keys.size(), bookings.size(), "\n".join(lines)]
		"v82_fleet_access_grant":
			_fleet_access_record_id.text = str(payload.get("key_id", ""))
			_status.text = "تم تسجيل تصريح وصول #%s للعضو #%s. يحتاج حجزاً وتأكيد المالك قبل بدء القيادة." % [str(payload.get("key_id", "—")), str(payload.get("grantee_id", "—"))]
			ApiClient.fetch_v82_fleet_access()
		"v82_fleet_access_revoke":
			_status.text = "تم إلغاء تصريح الوصول #%s وإبطال حجوزاته النشطة." % str(payload.get("key_id", "—"))
			ApiClient.fetch_v82_fleet_access()
		"v82_fleet_book":
			_fleet_access_record_id.text = str(payload.get("booking_id", ""))
			_status.text = "تم حجز التصريح #%s لمدة 15 دقيقة. هذا ليس إذناً بتشغيل المركبة بعد." % str(payload.get("booking_id", "—"))
			ApiClient.fetch_v82_fleet_access()
		"v82_fleet_handover":
			_status.text = "أكد المالك التفويض للحجز #%s. يمكن للعضو المعيّن الآن إخراج المركبة بعقد قيادة مؤقت." % str(payload.get("booking_id", "—"))
			ApiClient.fetch_v82_fleet_access()
		"v82_fleet_release":
			_status.text = "تم إنهاء حجز المركبة #%s." % str(payload.get("booking_id", "—"))
			ApiClient.fetch_v82_fleet_access()
		"v73_gang_rank_change":
			_status.text = "تم تحديث رتبة العضو وفق صلاحيات القيادة."
		"v73_gang_training_start":
			_training_id = int(payload.get("training_id", payload.get("id", 0)))
			var world := get_tree().get_first_node_in_group("world_expansion")
			if is_instance_valid(world) and world.has_method("set_gang_training_active"):
				world.call("set_gang_training_active", _training_id > 0)
			_status.text = "بدأ التدريب التفاعلي. وجّه منتصف الكاميرا نحو لوحة الهدف واضغط إطلاق تدريبي. هذه التجربة ليست تقييماً لدقة التصويب؛ النقاط محلية فقط ومكافأة الخادم الحالية للحضور بعد 30 ثانية."
		"v73_gang_training_complete":
			_training_id = 0
			var world := get_tree().get_first_node_in_group("world_expansion")
			if is_instance_valid(world) and world.has_method("set_gang_training_active"):
				world.call("set_gang_training_active", false)
			_status.text = "اكتملت جلسة الحضور وتم اعتماد مكافأتها. تقييم التصويب الفعلي يحتاج ربط أحداث إصابة موثوقة من محرك اللعبة؛ نتائج التصويب المحلية لا تدخل في ترتيب العصابات أو مكافآت الخادم."
		"v73_gang_activity_start":
			_activity_pending = false
			_activity_id = int(payload.get("activity_id", payload.get("id", 0)))
			_activity_objectives = payload.get("objectives", []) if payload.get("objectives", []) is Array else []
			_current_objective_key = ""
			if not _activity_objectives.is_empty():
				var first_objective: Dictionary = _activity_objectives[0]
				_current_objective_key = str(first_objective.get("key", ""))
				_set_activity_waypoint(first_objective)
				_status.text = "بدأ النشاط. توجه إلى الهدف الأول: " + str(first_objective.get("title", ""))
			else:
				_status.text = "بدأ النشاط، لكن لم تصل أهدافه من الخادم."
		"v73_gang_activity_objective":
			var next_objective: Dictionary = payload.get("next_objective", {}) if payload.get("next_objective", {}) is Dictionary else {}
			if next_objective.is_empty():
				_current_objective_key = ""
				_set_activity_waypoint({})
				_status.text = "اكتملت جميع الأهداف الميدانية. انتظر المدة المطلوبة ثم استلم المكافأة."
			else:
				_current_objective_key = str(next_objective.get("key", ""))
				_set_activity_waypoint(next_objective)
				_status.text = "تم اعتماد الهدف. توجه إلى: " + str(next_objective.get("title", ""))
		"v76_gang_security_state":
			_security_lockdown = bool(payload.get("lockdown", false))
			var world := get_tree().get_first_node_in_group("world_expansion")
			var guards: Array = payload.get("guards", []) if payload.get("guards", []) is Array else []
			if is_instance_valid(world) and world.has_method("apply_gang_security_state"):
				world.call("apply_gang_security_state", int(payload.get("hq_no", _gang_hq_no)), guards)
			var cameras: Array = payload.get("cameras", []) if payload.get("cameras", []) is Array else []
			var camera_count := cameras.size()
			_status.text = "أمن المقر %02d | كاميرات متصلة: %d/4 | الإغلاق: %s | نقاط الحراسة: %d" % [
				int(payload.get("hq_no", _gang_hq_no)), camera_count,
				"مفعّل" if _security_lockdown else "مفتوح", guards.size()]
		"v76_gang_camera_view":
			_selected_camera_key = str(payload.get("camera_key", ""))
			_selected_camera_pan = float(payload.get("pan", 0.0))
			_selected_camera_tilt = float(payload.get("tilt", 0.0))
			_selected_camera_fov = float(payload.get("fov", 70.0))
			_selected_camera_enabled = true
			var world := get_tree().get_first_node_in_group("world_expansion")
			var opened := false
			if is_instance_valid(world) and world.has_method("open_gang_cctv"):
				opened = bool(world.call("open_gang_cctv", int(payload.get("hq_no", _gang_hq_no)),
					str(payload.get("camera_key", "")), float(payload.get("pan", 0.0)),
					float(payload.get("tilt", 0.0)), float(payload.get("fov", 70.0))))
			_status.text = "تم فتح البث المباشر." if opened else "تعذر العثور على كاميرا هذا المقر."
		"v76_gang_lockdown":
			_security_lockdown = bool(payload.get("lockdown", false))
			_status.text = "تم %s الإغلاق الأمني للمقر." % ("تفعيل" if _security_lockdown else "إلغاء")
			ApiClient.fetch_v76_gang_security()
		"v76_gang_patrol_assignment":
			_status.text = "تم تحديث مسار دورية %s." % str(payload.get("guard_key", ""))
			ApiClient.fetch_v76_gang_security()
		"v76_gang_camera_config":
			_selected_camera_pan = float(payload.get("pan", _selected_camera_pan))
			_selected_camera_tilt = float(payload.get("tilt", _selected_camera_tilt))
			_selected_camera_fov = float(payload.get("fov", _selected_camera_fov))
			_selected_camera_enabled = bool(payload.get("enabled", _selected_camera_enabled))
			var world := get_tree().get_first_node_in_group("world_expansion")
			if is_instance_valid(world):
				if _selected_camera_enabled:
					world.call("open_gang_cctv", _gang_hq_no, _selected_camera_key,
						_selected_camera_pan, _selected_camera_tilt, _selected_camera_fov)
				else:
					world.call("close_gang_cctv")
			_status.text = "تم تحديث إعدادات الكاميرا."
			ApiClient.fetch_v76_gang_security()
		"v76_gang_security_events":
			var events: Array = payload.get("events", []) if payload.get("events", []) is Array else []
			var event_lines: Array[String] = []
			for event in events.slice(0, 3):
				event_lines.append("%s | %s | #%s" % [
					str(event.get("event_type", "event")), str(event.get("subject_key", "")),
					str(event.get("actor_account_id", "—"))])
			_status.text = "سجل الأمن: %d حدثاً مسجلاً.\n%s" % [events.size(), "\n".join(event_lines)]
		"v77_gang_diplomacy":
			var alliances: Array = payload.get("alliances", []) if payload.get("alliances", []) is Array else []
			var wars: Array = payload.get("wars", []) if payload.get("wars", []) is Array else []
			_status.text = "الدبلوماسية | التحالفات النشطة: %s/%s | سجل التحالفات: %d | الحروب/الطلبات: %d" % [
				str(payload.get("active_alliance_count", 0)), str(payload.get("alliance_limit", 3)),
				alliances.size(), wars.size()]
		"v77_gang_alliance_propose":
			_status.text = "تم إرسال طلب التحالف رقم #%s إلى العصابة المستهدفة." % str(payload.get("alliance_id", "—"))
			ApiClient.fetch_v77_gang_diplomacy()
		"v77_gang_alliance_accept", "v77_gang_alliance_end":
			_status.text = "تم تحديث حالة التحالف: " + str(payload.get("status", "—"))
			ApiClient.fetch_v77_gang_diplomacy()
		"v77_gang_war_propose":
			_status.text = "تم تسجيل إعلان الحرب رقم #%s. ينتظر موافقة قيادة العصابة الأخرى." % str(payload.get("war_id", "—"))
			ApiClient.fetch_v77_gang_diplomacy()
		"v77_gang_war_accept":
			_status.text = "بدأت الحرب الرسمية لمدة 48 ساعة. النقاط القتالية لا تُحتسب قبل ربط أحداث موثقة من الخادم."
			ApiClient.fetch_v77_gang_diplomacy()
		"v77_gang_war_reject":
			_status.text = "تم رفض إعلان الحرب وإغلاق الطلب."
			ApiClient.fetch_v77_gang_diplomacy()
		"v78_gang_war_score":
			var left: Dictionary = payload.get("left", {}) if payload.get("left", {}) is Dictionary else {}
			var right: Dictionary = payload.get("right", {}) if payload.get("right", {}) is Dictionary else {}
			_status.text = "نتيجة الحرب #%s | %s: %s نقطة (%s نشاط موثق)\n%s: %s نقطة (%s نشاط موثق)\nالنقاط مصدرها أنشطة ميدانية مكتملة ومتحقق منها بالخادم فقط." % [
				str(payload.get("war_id", "—")), str(left.get("gang_name", "الفريق الأول")),
				str(left.get("points", 0)), str(left.get("verified_activities", 0)),
				str(right.get("gang_name", "الفريق الثاني")), str(right.get("points", 0)),
				str(right.get("verified_activities", 0))]
		"v78_gang_war_finalize":
			var final_result: Dictionary = payload.get("result", {}) if payload.get("result", {}) is Dictionary else {}
			var final_state := "تعادل" if str(final_result.get("status", "")) == "draw" else "تم اعتماد الفائز"
			_status.text = "تم إغلاق سجل الحرب #%s: %s. النقاط: %s مقابل %s." % [
				str(final_result.get("war_id", "—")), final_state,
				str(final_result.get("left_points", 0)), str(final_result.get("right_points", 0))]
		"v77_gang_season_state":
			var rank_value: Variant = payload.get("rank", null)
			var rank_text := str(rank_value) if rank_value != null else "غير مصنف"
			var previous_rank_value: Variant = payload.get("previous_rank", null)
			var previous_rank_text := str(previous_rank_value) if previous_rank_value != null else "خارج المراكز الثلاثة"
			var reward_state := "تم الاستلام" if bool(payload.get("claimed", false)) else ("مؤهل للجائزة" if bool(payload.get("claimable", false)) else "لا توجد جائزة مستحقة")
			var season_board: Array = payload.get("leaderboard", []) if payload.get("leaderboard", []) is Array else []
			var season_lines: Array[String] = []
			for entry in season_board.slice(0, 3):
				season_lines.append("%s. %s — %s نقطة" % [
					str(entry.get("place", "—")), str(entry.get("gang_name", "عصابة")),
					str(entry.get("points", 0))])
			_status.text = "الموسم الحالي %s | ترتيبك: %s | النقاط: %s | الأنشطة: %s\nجائزة الموسم السابق %s: المركز %s | %s\n%s" % [
				str(payload.get("season_key", "—")), rank_text, str(payload.get("points", 0)),
				str(payload.get("completed_activities", 0)), str(payload.get("previous_season_key", "—")),
				previous_rank_text, reward_state, "\n".join(season_lines)]
		"v77_gang_season_claim":
			var reward: Dictionary = payload.get("reward", {}) if payload.get("reward", {}) is Dictionary else {}
			_status.text = "تم استلام جائزة المركز %s: %s نقداً، %s ألماس، %s نفوذ." % [
				str(payload.get("place", "—")), str(reward.get("cash", 0)),
				str(reward.get("diamonds", 0)), str(reward.get("influence", 0))]
			ApiClient.fetch_v77_gang_season()
		"v73_gang_activity_complete":
			_activity_id = 0
			_activity_objectives.clear()
			_current_objective_key = ""
			_set_activity_waypoint({})
			var war_score: Dictionary = payload.get("war_score", {}) if payload.get("war_score", {}) is Dictionary else {}
			_status.text = "تم اعتماد النشاط ومكافآته." + (" | أضيفت %s نقطة للحرب #%s." % [
				str(war_score.get("points_added", 0)), str(war_score.get("war_id", "—"))]
				if not war_score.is_empty() else "")
			if not _inside:
				visible = false
		"v73_gang_daily_claim":
			_status.text = "تم استلام المكافأة اليومية."
		"v84_facilities":
			var facilities: Array = payload.get("facilities", []) if payload.get("facilities", []) is Array else []
			var facility_lines: Array[String] = []
			for item in facilities.slice(0, 6):
				facility_lines.append("#%s | عقار %s | %s | المالك #%s" % [
					str(item.get("id", "—")), str(item.get("property_id", "—")),
					str(item.get("status", "—")), str(item.get("owner_id", "—"))])
			_status.text = "مرافق العصابة V84 | %d مرفقاً\n%s" % [facilities.size(), "\n".join(facility_lines)]
		"v84_facility_register":
			_status.text = "تم تسجيل طلب المرفق للعقار #%s بموافقة المالك. الحالة: %s" % [
				str(payload.get("property_id", "—")), str(payload.get("status", "pending"))]
			ApiClient.fetch_v84_gang_facilities()
		"v84_facility_approve", "v84_facility_retire":
			_status.text = "تم تحديث حالة المرفق للعقار #%s: %s" % [
				str(payload.get("property_id", "—")), str(payload.get("status", "—"))]
			ApiClient.fetch_v84_gang_facilities()
		"v84_facility_access":
			_status.text = "دخول الباب: %s | %s" % [
				"مسموح" if bool(payload.get("allowed", false)) else "مرفوض",
				str(payload.get("reason", "—"))]
		"v84_facility_door":
			_status.text = "تم %s الباب %s للعقار #%s." % [
				"قفل" if bool(payload.get("locked", false)) else "فتح",
				str(payload.get("door_key", "—")), str(payload.get("property_id", "—"))]
		"v84_facility_logs":
			var facility_events: Array = payload.get("events", []) if payload.get("events", []) is Array else []
			var facility_event_lines: Array[String] = []
			for event in facility_events.slice(0, 10):
				facility_event_lines.append("#%s | لاعب %s | %s | %s" % [
					str(event.get("id", "—")), str(event.get("account_id", "—")),
					str(event.get("action", "—")), str(event.get("reason", ""))])
			_status.text = "سجل دخول المرفق: %d حدثاً\n%s" % [
				facility_events.size(), "\n".join(facility_event_lines)]
		"v85_gang_hq_audit":
			var events: Array = payload.get("events", []) if payload.get("events", []) is Array else []
			var audit_lines: Array[String] = []
			for event in events.slice(0, 12):
				audit_lines.append("#%s | %s | لاعب %s | %s" % [
					str(event.get("id", "—")), str(event.get("action", "—")),
					str(event.get("account_id", "—")), str(event.get("reason", ""))])
			_status.text = "سجل أمن المقر V85 | %d حدثاً\n%s" % [events.size(), "\n".join(audit_lines)]
		"v73_gang_leaderboards", "v73_gang_individual_leaderboards":
			_status.text = "تم تحديث لوحات الترتيب من بيانات الخادم."
