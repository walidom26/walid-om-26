extends CanvasLayer
## Luxury mobile dashboard for the private V73 gang headquarters.
signal exit_requested

var _panel: PanelContainer
var _status: Label
var _amount: LineEdit
var _member_account_id: LineEdit
var _rank_option: OptionButton
var _training_id := 0
var _activity_id := 0
var _activity_pending := false
var _inside := false
var _activity_key := "resources"
var _activity_objectives: Array = []
var _current_objective_key := ""


func _ready() -> void:
	layer = 35
	_build_ui()
	visible = false
	ApiClient.request_finished.connect(_on_api_result)


func open_hq() -> void:
	_inside = true
	visible = true
	_status.text = "جارٍ تحميل بيانات العصابة..."
	ApiClient.fetch_v73_gang_hq()
	ApiClient.fetch_v73_gang_active_activity()
	ApiClient.fetch_v73_gang_leaderboards()
	ApiClient.fetch_v73_gang_individual_leaderboards()


func close_hq() -> void:
	_inside = false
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
	var withdraw := _button("سحب", "withdraw")
	amount_row.add_child(withdraw)
	column.add_child(amount_row)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(0.0, 142.0)
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	column.add_child(scroll)
	var scroll_content := VBoxContainer.new()
	scroll_content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scroll_content.add_theme_constant_override("separation", 5)
	scroll.add_child(scroll_content)
	var rank_row := HBoxContainer.new()
	_member_account_id = LineEdit.new()
	_member_account_id.placeholder_text = "ID العضو"
	_member_account_id.custom_minimum_size.x = 72
	rank_row.add_child(_member_account_id)
	_rank_option = OptionButton.new()
	_rank_option.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for rank in [["زعيم","leader"],["نائب","deputy"],["قائد","captain"],["منسق","coordinator"],["محارب","warrior"],["مجند","recruit"]]:
		_rank_option.add_item(rank[0])
		_rank_option.set_item_metadata(_rank_option.item_count - 1, rank[1])
	rank_row.add_child(_rank_option)
	rank_row.add_child(_button("تغيير الرتبة", "rank_change"))
	scroll_content.add_child(rank_row)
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
		["اعتماد التدريب", "training_complete"],
		["منطقة الموارد", "activity_resources"],
		["منطقة التهريب", "activity_smuggling"],
		["المنطقة الصناعية", "activity_industrial"],
		["تأكيد الهدف الحالي", "activity_objective"],
		["إنهاء النشاط واستلام المكافأة", "activity_complete"],
		["المكافأة اليومية", "daily"],
		["تحديث التوب", "leaderboards"]
	]:
		var b := _button(spec[0], spec[1])
		grid.add_child(b)
	var bottom := HBoxContainer.new()
	column.add_child(bottom)
	var refresh := _button("تحديث", "refresh")
	bottom.add_child(refresh)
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
	match action:
		"deposit":
			var amount := _read_amount()
			if amount > 0: ApiClient.deposit_v73_gang_vault(amount)
		"withdraw":
			var amount := _read_amount()
			if amount > 0: ApiClient.withdraw_v73_gang_vault(amount)
		"store_outfit":
			ApiClient.purchase_v73_gang_item("gang_outfit")
		"store_ammo":
			ApiClient.purchase_v73_gang_item("ammo_bundle")
		"training_start":
			ApiClient.start_v73_gang_training()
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
			ApiClient.change_v73_gang_rank(int(_member_account_id.text), rank_key)
		"daily":
			ApiClient.claim_v73_gang_daily_reward()
		"leaderboards":
			ApiClient.fetch_v73_gang_leaderboards()
			ApiClient.fetch_v73_gang_individual_leaderboards()
		"refresh":
			ApiClient.fetch_v73_gang_hq()
			ApiClient.fetch_v73_gang_leaderboards()
		"exit":
			exit_requested.emit()
	_status.text = "تم إرسال الطلب إلى الخادم..."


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
	if not _inside and _activity_id <= 0 and not _activity_pending:
		return
	if not success and operation.begins_with("v73_gang_"):
		if operation == "v73_gang_activity_start":
			_activity_pending = false
			if not _inside:
				visible = false
		_status.text = "تعذر تنفيذ العملية: " + str(payload.get("detail", payload))
		return
	match operation:
		"v73_gang_hq_state":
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
		"v73_gang_vault_deposit", "v73_gang_vault_withdraw":
			_status.text = "تم تحديث الخزنة. رصيدك: %s | رصيد العصابة: %s" % [
				str(payload.get("personal_cash", "—")), str(payload.get("gang_cash", "—"))]
		"v73_gang_store_purchase":
			_status.text = "تم الشراء وإضافة العنصر إلى مخزون العصابة."
		"v73_gang_rank_change":
			_status.text = "تم تحديث رتبة العضو وفق صلاحيات القيادة."
		"v73_gang_training_start":
			_training_id = int(payload.get("training_id", payload.get("id", 0)))
			_status.text = "بدأ التدريب. بعد إكمال التمرين اضغط اعتماد التدريب."
		"v73_gang_training_complete":
			_training_id = 0
			_status.text = "اكتملت جلسة التدريب وتم اعتماد مكافأتها."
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
		"v73_gang_activity_complete":
			_activity_id = 0
			_activity_objectives.clear()
			_current_objective_key = ""
			_set_activity_waypoint({})
			_status.text = "تم اعتماد النشاط ومكافآته."
			if not _inside:
				visible = false
		"v73_gang_daily_claim":
			_status.text = "تم استلام المكافأة اليومية."
		"v73_gang_leaderboards", "v73_gang_individual_leaderboards":
			_status.text = "تم تحديث لوحات الترتيب من بيانات الخادم."
