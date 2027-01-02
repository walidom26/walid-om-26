extends Control
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")
## Compact mobile-first access to the V64 gameplay services.
var _game_root: Node
var _panel: PanelContainer
var _body: VBoxContainer
var _status: Label
var _vitals_text: Label
var _contract_text: Label
var _profile_text: Label
var _active_tab := "contracts"

func configure(game_root: Node) -> void:
    _game_root = game_root
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    mouse_filter = Control.MOUSE_FILTER_PASS
    _build_ui()
    UI_THEME.apply(self, "", true)
    _connect_services()
    _refresh_all()

func _build_ui() -> void:
    var tabs := HBoxContainer.new()
    tabs.set_anchors_preset(Control.PRESET_TOP_RIGHT)
    tabs.position = Vector2(-318, 126)
    tabs.size = Vector2(306, 42)
    tabs.add_theme_constant_override("separation", 5)
    add_child(tabs)
    _add_tab_button(tabs, "المهام", "contracts")
    _add_tab_button(tabs, "الحالة", "vitals")
    _add_tab_button(tabs, "الملف", "profile")

    _panel = PanelContainer.new()
    _panel.name = "GameplaySystemsPanel"
    _panel.position = Vector2(12, 174)
    _panel.size = Vector2(minf(440.0, get_viewport_rect().size.x - 24.0), 450)
    _panel.visible = false
    add_child(_panel)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 12)
    margin.add_theme_constant_override("margin_right", 12)
    margin.add_theme_constant_override("margin_top", 10)
    margin.add_theme_constant_override("margin_bottom", 10)
    _panel.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    margin.add_child(column)
    var heading_row := HBoxContainer.new()
    column.add_child(heading_row)
    var heading := Label.new()
    heading.text = "أنظمة وايز سيتي"
    heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    heading.add_theme_font_size_override("font_size", 19)
    heading_row.add_child(heading)
    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): _panel.visible = false)
    heading_row.add_child(close)
    _status = Label.new()
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.add_theme_color_override("font_color", Color(0.95, 0.82, 0.48))
    column.add_child(_status)
    var divider := HSeparator.new()
    column.add_child(divider)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    _body = VBoxContainer.new()
    _body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _body.add_theme_constant_override("separation", 8)
    scroll.add_child(_body)

func _add_tab_button(parent: HBoxContainer, title: String, tab: String) -> void:
    var button := Button.new()
    button.text = title
    button.custom_minimum_size = Vector2(96, 40)
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.pressed.connect(func(): _show_tab(tab))
    parent.add_child(button)

func _connect_services() -> void:
    if not ContractSystem.contract_tick.is_connected(_on_contract_tick):
        ContractSystem.contract_tick.connect(_on_contract_tick)
    if not ContractSystem.contract_accepted.is_connected(_on_contract_changed):
        ContractSystem.contract_accepted.connect(_on_contract_changed)
    if not ContractSystem.contract_completed.is_connected(_on_contract_completed):
        ContractSystem.contract_completed.connect(_on_contract_completed)
    if not ContractSystem.contract_failed.is_connected(_on_contract_failed):
        ContractSystem.contract_failed.connect(_on_contract_failed)
    if not VitalsVehicleSystem.vitals_changed.is_connected(_on_vitals_changed):
        VitalsVehicleSystem.vitals_changed.connect(_on_vitals_changed)
    if not VitalsVehicleSystem.vehicle_state_changed.is_connected(_on_vehicle_changed):
        VitalsVehicleSystem.vehicle_state_changed.connect(_on_vehicle_changed)
    if not ProfileAchievementsSystem.profile_updated.is_connected(_on_profile_updated):
        ProfileAchievementsSystem.profile_updated.connect(_on_profile_updated)
    if not ProfileAchievementsSystem.achievement_unlocked.is_connected(_on_achievement_unlocked):
        ProfileAchievementsSystem.achievement_unlocked.connect(_on_achievement_unlocked)
    if not WantedReputationSystem.wanted_changed.is_connected(_on_wanted_changed):
        WantedReputationSystem.wanted_changed.connect(_on_wanted_changed)
    if not WantedReputationSystem.jurisdiction_denied.is_connected(_on_system_notice):
        WantedReputationSystem.jurisdiction_denied.connect(_on_system_notice)
    if not VitalsVehicleSystem.vehicle_action_rejected.is_connected(_on_vehicle_action_rejected):
        VitalsVehicleSystem.vehicle_action_rejected.connect(_on_vehicle_action_rejected)
    if not ContractSystem.contract_error.is_connected(_on_system_notice):
        ContractSystem.contract_error.connect(_on_system_notice)

func _show_tab(tab: String) -> void:
    _active_tab = tab
    _panel.visible = true
    _refresh_all()

func _refresh_all() -> void:
    if not is_instance_valid(_body):
        return
    for child in _body.get_children():
        child.queue_free()
    match _active_tab:
        "contracts": _build_contracts_tab()
        "vitals": _build_vitals_tab()
        "profile": _build_profile_tab()

func _build_contracts_tab() -> void:
    _add_heading("العقود والمهام السريعة")
    var active: Dictionary = ContractSystem.active_contract
    if not active.is_empty():
        var seconds := ContractSystem.get_remaining_seconds()
        _contract_text = _add_label("العقد النشط: %s\\nوجهة التسليم: %s\\nالوقت المتبقي: %s" % [str(active.get("title", "")), str(active.get("destination", "نقطة التسليم")), _format_time(seconds)])
        var finish := Button.new()
        finish.text = "تسليم المهمة"
        finish.pressed.connect(func():
            var err := ContractSystem.request_completion()
            _set_status("أُرسل طلب إكمال المهمة إلى الخادم." if err == OK else "تعذر إرسال الإكمال: " + error_string(err))
        )
        _body.add_child(finish)
        var cancel := Button.new()
        cancel.text = "إلغاء العقد"
        cancel.pressed.connect(func():
            ContractSystem.cancel_contract()
            _refresh_all()
        )
        _body.add_child(cancel)
        return
    _add_label("اختر عقداً واحداً. تبدأ المهلة بعد اعتماد الخادم.")
    for item in ContractSystem.get_board():
        var row := VBoxContainer.new()
        _body.add_child(row)
        var label := Label.new()
        label.text = "%s\\n%s\\nالوجهة: %s\\nالمكافأة: WC$ %d + %d خبرة | المهلة: %d دقيقة" % [
            str(item.title), str(item.description), str(item.get("destination", "نقطة محددة")),
            int(item.cash), int(item.xp), int(item.duration) / 60
        ]
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        row.add_child(label)
        var accept := Button.new()
        accept.text = "قبول العقد"
        var contract_id := str(item.id)
        accept.pressed.connect(func():
            var err := ContractSystem.accept_contract(contract_id)
            _set_status("أُرسل طلب قبول العقد إلى الخادم." if err == OK else "تعذر قبول العقد: " + error_string(err))
        )
        row.add_child(accept)
        row.add_child(HSeparator.new())

func _build_vitals_tab() -> void:
    _add_heading("حالة الشخصية")
    _vitals_text = _add_label("")
    _refresh_vitals_text()
    var food_row := HBoxContainer.new()
    _body.add_child(food_row)
    _add_action_button(food_row, "تناول وجبة", func(): VitalsVehicleSystem.use_consumable("sandwich", 30.0, 5.0))
    _add_action_button(food_row, "شرب ماء", func(): VitalsVehicleSystem.use_consumable("water", 0.0, 35.0))
    _body.add_child(HSeparator.new())
    _add_heading("المركبة الحالية")
    var vehicle_id := _get_active_vehicle_id()
    if vehicle_id <= 0:
        _add_label("لا توجد مركبة شخصية مستدعاة حالياً.")
        return
    var state: Dictionary = VitalsVehicleSystem.vehicle_states.get(str(vehicle_id), {})
    _add_label("رقم المركبة: %d\nالوقود: %.0f%% | السلامة: %.0f%%\nالمحرك: %s\nالقفل: %s" % [
        vehicle_id, float(state.get("fuel", 0.0)), float(state.get("health", 0.0)),
        "يعمل" if bool(state.get("engine_on", false)) else "متوقف",
        "مغلق" if bool(state.get("locked", true)) else "مفتوح"
    ])
    var vehicle_row := HBoxContainer.new()
    _body.add_child(vehicle_row)
    _add_action_button(vehicle_row, "قفل", func(): _request_vehicle(vehicle_id, "lock"))
    _add_action_button(vehicle_row, "فتح", func(): _request_vehicle(vehicle_id, "unlock"))
    var engine_row := HBoxContainer.new()
    _body.add_child(engine_row)
    _add_action_button(engine_row, "تشغيل المحرك", func(): _request_vehicle(vehicle_id, "engine_start"))
    _add_action_button(engine_row, "إطفاء المحرك", func(): _request_vehicle(vehicle_id, "engine_stop"))
    var service_row := HBoxContainer.new()
    _body.add_child(service_row)
    _add_action_button(service_row, "إصلاح", func(): _request_vehicle(vehicle_id, "repair"))
    _add_action_button(service_row, "تعبئة الوقود", func(): _request_vehicle(vehicle_id, "refuel"))

func _build_profile_tab() -> void:
    _add_heading("الملف والإنجازات")
    var snapshot := ProfileAchievementsSystem.get_profile_snapshot()
    var stats: Dictionary = snapshot.get("statistics", {})
    var player_profile: Dictionary = snapshot.get("profile", {})
    _profile_text = _add_label("%s | المستوى %d\nالرصيد: WC$ %d | الخبرة: %d XP\nالعقود المكتملة: %d\nالمسافة: %d كم\nالمركبات: %d\nوقت اللعب: %d دقيقة\nالسمعة: %d\nالمطلوبية: %d/5" % [
        str(player_profile.get("display_name", "Citizen")), int(player_profile.get("level", 1)),
        int(player_profile.get("cash", 0)), int(player_profile.get("xp", 0)),
        int(stats.get("contracts_completed", 0)), int(stats.get("distance_km", 0)),
        int(stats.get("vehicles_owned", 0)), int(stats.get("playtime_minutes", 0)),
        WantedReputationSystem.reputation, WantedReputationSystem.wanted_level
    ])
    _add_heading("سجل المخالفات الأخير")
    if WantedReputationSystem.offence_history.is_empty():
        _add_label("لا توجد مخالفات مسجلة.")
    else:
        for offence in WantedReputationSystem.offence_history.slice(0, 5):
            _add_label("%s — شدة %d" % [str(offence.get("description", offence.get("code", "مخالفة"))), int(offence.get("severity", 1))])
    _add_heading("الألقاب المفتوحة")
    if ProfileAchievementsSystem.unlocked.is_empty():
        _add_label("لم تفتح إنجازات بعد. أكمل العقود وحقق أهداف القيادة.")
    else:
        for achievement_id in ProfileAchievementsSystem.unlocked:
            var spec_title := achievement_id
            for spec in ProfileAchievementsSystem.ACHIEVEMENTS:
                if str(spec.id) == achievement_id:
                    spec_title = str(spec.title)
                    break
            var button := Button.new()
            button.text = "استخدام لقب: " + spec_title
            button.pressed.connect(func():
                ProfileAchievementsSystem.set_title(achievement_id)
                _set_status("أُرسل طلب تغيير اللقب إلى الخادم.")
            )
            _body.add_child(button)

func _add_heading(value: String) -> void:
    var label := Label.new()
    label.text = value
    label.add_theme_font_size_override("font_size", 17)
    _body.add_child(label)

func _add_label(value: String) -> Label:
    var label := Label.new()
    label.text = value
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _body.add_child(label)
    return label

func _add_action_button(parent: HBoxContainer, title: String, action: Callable) -> void:
    var button := Button.new()
    button.text = title
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.pressed.connect(action)
    parent.add_child(button)

func _request_vehicle(vehicle_id: int, action: String) -> void:
    var err := VitalsVehicleSystem.request_vehicle_action(str(vehicle_id), action)
    _set_status("أُرسل طلب المركبة إلى الخادم." if err == OK else "تعذر تنفيذ الإجراء: " + error_string(err))

func _get_active_vehicle_id() -> int:
    if not is_instance_valid(_game_root):
        return 0
    return int(_game_root.get("active_server_vehicle_id"))

func _refresh_vitals_text() -> void:
    if not is_instance_valid(_vitals_text):
        return
    var data: Dictionary = VitalsVehicleSystem.vitals
    _vitals_text.text = "الصحة: %.0f%%\nالجوع: %.0f%%\nالعطش: %.0f%%\nالحالة: %s" % [
        float(data.get("health", 100.0)), float(data.get("hunger", 100.0)),
        float(data.get("thirst", 100.0)), str(data.get("condition", "healthy"))
    ]

func _format_time(seconds: int) -> String:
    return "%02d:%02d" % [seconds / 60, seconds % 60]

func _set_status(message: String) -> void:
    if is_instance_valid(_status):
        _status.text = message

func _on_contract_tick(_contract_id: String, seconds_left: int) -> void:
    if _active_tab == "contracts" and is_instance_valid(_contract_text):
        _contract_text.text = "الوقت المتبقي: " + _format_time(seconds_left)

func _on_contract_changed(_contract_id: String) -> void:
    if _active_tab == "contracts": _refresh_all()

func _on_contract_completed(_contract_id: String, reward_cash: int, reward_xp: int) -> void:
    _set_status("اكتملت المهمة: +WC$ %d و+%d خبرة." % [reward_cash, reward_xp])
    _refresh_all()

func _on_contract_failed(_contract_id: String, reason: String) -> void:
    _set_status("لم تكتمل المهمة: " + reason)
    _refresh_all()

func _on_vitals_changed(_snapshot: Dictionary) -> void:
    if _active_tab == "vitals": _refresh_vitals_text()

func _on_vehicle_changed(_vehicle_id: String, _snapshot: Dictionary) -> void:
    if _active_tab == "vitals": _refresh_all()

func _on_profile_updated(_profile: Dictionary) -> void:
    if _active_tab == "profile": _refresh_all()

func _on_achievement_unlocked(_id: String, title: String, reward_cash: int, reward_xp: int) -> void:
    _set_status("إنجاز جديد: %s — WC$ %d + %d خبرة" % [title, reward_cash, reward_xp])
    if _active_tab == "profile": _refresh_all()

func _on_wanted_changed(level: int, _reason: String) -> void:
    if _active_tab == "profile": _refresh_all()

func _on_system_notice(message: String) -> void:
    _set_status(message)

func _on_vehicle_action_rejected(_vehicle_id: String, reason: String) -> void:
    _set_status(reason)
