extends CanvasLayer
## Arabic-first live racing dashboard. Server remains authoritative for race state and prizes.

var _main: Node3D
var _races: Array = []
var _active_race_id := 0
var _checkpoint_pending := false
var _checkpoint_retry_at := 0.0
var _panel: PanelContainer
var _race_list: VBoxContainer
var _status: Label
var _vehicle_select: OptionButton
var _vehicle_ids: Array[int] = []
var _race_title: LineEdit
var _checkpoint_json: TextEdit
var _schedule_poll_elapsed := 0.0
var _schedule_week_key := ""
var _last_hourly_notice := -1

func _process(delta: float) -> void:
    if not ApiClient.has_authenticated_session():
        return
    _schedule_poll_elapsed += delta
    if _schedule_poll_elapsed >= 60.0:
        _schedule_poll_elapsed = 0.0
        ApiClient.fetch_v52_race_schedule()
        ApiClient.fetch_v52_races()

func configure(main_node: Node3D) -> void:
    _main = main_node
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)
    _build_ui()
    visible = true

func is_live_racing() -> bool:
    return _active_race_id > 0

func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.layout_direction = Control.LAYOUT_DIRECTION_RTL
    add_child(root)

    var toggle := Button.new()
    toggle.text = "سباقات السيارات"
    toggle.position = Vector2(18, 150)
    toggle.custom_minimum_size = Vector2(180, 48)
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
    var viewport_width := get_viewport().get_visible_rect().size.x
    var panel_width := minf(460.0, maxf(300.0, viewport_width - 24.0))
    _panel.offset_left = -panel_width
    _panel.offset_top = 72
    _panel.offset_right = -12
    _panel.offset_bottom = 720
    _panel.visible = false
    root.add_child(_panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 8)
    _panel.add_child(body)

    var heading := Label.new()
    heading.text = "مركز سباقات WISE CITY"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 22)
    body.add_child(heading)

    var subtitle := Label.new()
    subtitle.text = "الثلاثاء والجمعة 20:00 | رسم الدخول 30,000$ | حتى 100 متسابق | الأول 800,000$ + 30 ذهب، الثاني 500,000$ + 20، الثالث 300,000$ + 10، المراكز 4–10: 180,000$، 120,000$، 90,000$، 65,000$، 45,000$، 30,000$، 20,000$"
    subtitle.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    subtitle.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(subtitle)

    var refresh := Button.new()
    refresh.text = "تحديث السباقات"
    refresh.pressed.connect(func(): ApiClient.fetch_v52_races())
    body.add_child(refresh)

    _status = Label.new()
    _status.text = "اتصل بالسيرفر لعرض السباقات."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_status)

    var vehicle_label := Label.new()
    vehicle_label.text = "اختر سيارتك المسجلة:"
    body.add_child(vehicle_label)
    _vehicle_select = OptionButton.new()
    _vehicle_select.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _vehicle_select.add_item("حمّل سياراتك أولاً")
    body.add_child(_vehicle_select)
    var vehicles_refresh := Button.new()
    vehicles_refresh.text = "تحديث قائمة سياراتي"
    vehicles_refresh.pressed.connect(func(): ApiClient.fetch_my_vehicles())
    body.add_child(vehicles_refresh)

    var scroll := ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(0, 230)
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    body.add_child(scroll)
    _race_list = VBoxContainer.new()
    _race_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(_race_list)

    var admin_title := Label.new()
    admin_title.text = "إنشاء مسار جديد (للإدارة)"
    body.add_child(admin_title)
    _race_title = LineEdit.new()
    _race_title.placeholder_text = "اسم السباق"
    body.add_child(_race_title)
    _checkpoint_json = TextEdit.new()
    _checkpoint_json.custom_minimum_size = Vector2(0, 100)
    _checkpoint_json.placeholder_text = "[{\"key\":\"start\",\"x\":0,\"y\":0,\"z\":0,\"radius\":12},{\"key\":\"finish\",\"x\":100,\"y\":0,\"z\":100,\"radius\":12}]"
    body.add_child(_checkpoint_json)
    var create := Button.new()
    create.text = "إنشاء السباق"
    create.pressed.connect(_create_race)
    body.add_child(create)

    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): _panel.visible = false)
    body.add_child(close)

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        ApiClient.fetch_v52_races()

func _create_race() -> void:
    var parsed: Variant = JSON.parse_string(_checkpoint_json.text)
    if not parsed is Array or parsed.size() < 2:
        _set_status("أدخل نقاط مسار صحيحة بصيغة JSON.")
        return
    var points: Array[Dictionary] = []
    for item in parsed:
        if not item is Dictionary:
            _set_status("كل نقطة يجب أن تكون كائناً يحتوي key و x و y و z.")
            return
        points.append(item)
    var err := ApiClient.create_v52_race(_race_title.text, points, 100)
    if err != OK:
        _set_status("تعذر إرسال طلب إنشاء السباق. تحقق من البيانات والاتصال.")

func _join_race(race_id: int) -> void:
    if _vehicle_select == null or _vehicle_select.selected < 0 or _vehicle_select.selected >= _vehicle_ids.size():
        _set_status("اختر سيارة سليمة ومملوكة لك وخارج المرآب من قائمة سياراتك.")
        return
    var vehicle_id := _vehicle_ids[_vehicle_select.selected]
    _active_race_id = race_id
    var err := ApiClient.join_v52_race(race_id, vehicle_id)
    if err != OK:
        _active_race_id = 0
        _set_status("تعذر إرسال طلب الانضمام.")

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "vehicle_mine":
        if success:
            _vehicle_ids.clear()
            _vehicle_select.clear()
            var rows: Array = payload.get("items", [])
            for item in rows:
                if not item is Dictionary:
                    continue
                var extras: Variant = item.get("extras", [])
                var training_lease: bool = extras is Array and extras.has("driving_school")
                var is_civilian_vehicle: bool = not bool(item.get("job_vehicle", false)) and not training_lease
                if is_civilian_vehicle and not bool(item.get("stored", true)) and int(item.get("health", 0)) > 0:
                    _vehicle_ids.append(int(item.get("id", 0)))
                    _vehicle_select.add_item("%s | %s | %s" % [str(item.get("display_name", item.get("model_id", "سيارة"))), str(item.get("plate", "")), str(item.get("id", ""))])
            if _vehicle_ids.is_empty():
                _vehicle_select.add_item("لا توجد سيارة سليمة خارج المرآب")
        else:
            _set_status("تعذر تحميل سياراتك من السيرفر.")
    elif operation == "v52_races":
        if success and payload.get("items", []) is Array:
            _races = payload.get("items", [])
            _render_races()
            ApiClient.fetch_v52_gold_balance()
        elif success and payload.get("races", []) is Array:
            _races = payload.get("races", [])
            _render_races()
            ApiClient.fetch_v52_gold_balance()
        elif not success:
            _set_status("تعذر تحميل السباقات. تحقق من تسجيل الدخول واتصال السيرفر.")
    elif operation == "v52_race_schedule":
        if success:
            var schedule: Variant = payload.get("data", payload)
            if schedule is Dictionary:
                var week_key := str(schedule.get("week_key", ""))
                if week_key != _schedule_week_key:
                    _schedule_week_key = week_key
                    _last_hourly_notice = -1
                var seconds_left := int(schedule.get("seconds_until_start", 0))
                var race_status := str(schedule.get("race_status", ""))
                var weekday_label := "الثلاثاء" if str(schedule.get("weekday", "")) == "Tuesday" else "الجمعة"
                if race_status == "running" and seconds_left == 0:
                    _set_status("انطلق سباق %s الأسبوعي! التسجيل مغلق والسباق بدأ تلقائياً." % weekday_label)
                    ApiClient.fetch_v52_races()
                elif seconds_left > 0 and seconds_left <= 86400:
                    var hours_left := int(ceil(float(seconds_left) / 3600.0))
                    if hours_left != _last_hourly_notice:
                        _last_hourly_notice = hours_left
                        _set_status("تذكير سباق %s الأسبوعي: الانطلاق بعد %d ساعة تقريباً. رسم الدخول 30,000$." % [weekday_label, hours_left])
    elif operation == "v52_gold_balance":
        if success:
            var gold_data: Variant = payload.get("data", payload)
            if gold_data is Dictionary:
                _set_status("رصيد الذهب: %s" % str(gold_data.get("balance", 0)))
            ApiClient.fetch_my_vehicles()
        else:
            ApiClient.fetch_my_vehicles()
    elif operation == "v52_race_join":
        if success:
            var join_result: Variant = payload.get("data", payload)
            if join_result is Dictionary and bool(join_result.get("already_joined", false)):
                _set_status("أنت مسجل بالفعل في هذا السباق؛ لم يُخصم أي رسم إضافي.")
            else:
                var paid_fee := int(join_result.get("entry_fee_paid", 30000)) if join_result is Dictionary else 30000
                _set_status("تم تسجيلك ودفع رسم المشاركة %s$. انتظر إشارة الانطلاق وتوجه إلى نقاط المسار." % paid_fee)
            ApiClient.fetch_v52_races()
        else:
            _active_race_id = 0
            var rejection := str(payload.get("detail", "لم يستوفِ طلبك شروط السباق أو رصيد المشاركة."))
            _set_status("رفض السيرفر الانضمام: " + rejection)
    elif operation == "v52_race_checkpoint":
        _checkpoint_pending = false
        _checkpoint_retry_at = float(Time.get_ticks_msec()) / 1000.0 + 2.2
        if success:
            if bool(payload.get("finished", false)):
                _active_race_id = 0
                _set_status("وصلت إلى خط النهاية! يتم ترتيب النتائج من السيرفر.")
            ApiClient.fetch_v52_races()
        else:
            _set_status("لم تُقبل نقطة المسار بعد. اقترب من العلامة وتأكد من اتصالك.")
    elif operation == "v52_race_create":
        if success:
            _set_status("تم إنشاء السباق.")
            ApiClient.fetch_v52_races()
        else:
            _set_status("تعذر إنشاء السباق. قد تحتاج صلاحية إدارة.")
    elif operation == "v52_race_start":
        if success:
            _set_status("بدأ السباق.")
            ApiClient.fetch_v52_races()
        else:
            _set_status("لم يسمح السيرفر ببدء السباق.")
    elif operation == "v52_race_leaderboard":
        if success:
            var rows: Array = payload.get("items", [])
            var lines: PackedStringArray = []
            for row in rows:
                lines.append("%s. %s — %s ثانية" % [str(row.get("place", 0)), str(row.get("display_name", "Player")), str(row.get("elapsed_seconds", 0))])
            _set_status("ترتيب السباق:\n" + ("\n".join(lines) if not lines.is_empty() else "لا توجد نتائج نهائية بعد."))
    elif operation == "v52_race_settle":
        if success:
            _active_race_id = 0
            _set_status("تم تسجيل الجوائز في سجلات الدولار والذهب.")
            ApiClient.fetch_v52_races()
        else:
            _set_status("تعذر توزيع الجوائز.")

func _render_races() -> void:
    for child in _race_list.get_children():
        child.queue_free()
    if _races.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد سباقات حالياً."
        _race_list.add_child(empty)
        return
    for race in _races:
        if not race is Dictionary:
            continue
        var own_entry: Variant = race.get("my_entry")
        var this_race_id := int(race.get("id", 0))
        var entry_status := str(own_entry.get("status", "")) if own_entry is Dictionary else ""
        var race_is_live := race_status_is_running(race)
        if this_race_id == _active_race_id and (not race_is_live or entry_status != "racing"):
            _active_race_id = 0
        if race_is_live and entry_status == "racing":
            _active_race_id = this_race_id
        var card := PanelContainer.new()
        var column := VBoxContainer.new()
        card.add_child(column)
        var race_status := str(race.get("status", ""))
        var title := Label.new()
        title.text = "%s  •  %s" % [str(race.get("title", "سباق")), race_status]
        column.add_child(title)
        var info := Label.new()
        info.text = "المتسابقون: %s/%s   |   نقاط المسار: %s   |   رسم الدخول: %s$" % [str(race.get("registered_players", 0)), str(race.get("max_players", 100)), str(race.get("checkpoint_count", 0)), str(race.get("entry_fee", 30000))]
        column.add_child(info)
        var actions := HBoxContainer.new()
        var race_id := int(race.get("id", 0))
        var join := Button.new()
        join.text = "انضمام"
        join.disabled = race_status != "open" or (own_entry is Dictionary)
        join.pressed.connect(func(): _join_race(race_id))
        actions.add_child(join)
        var start := Button.new()
        start.text = "بدء"
        start.disabled = race_status != "open"
        start.pressed.connect(func(): ApiClient.start_v52_race(race_id))
        actions.add_child(start)
        var settle := Button.new()
        settle.text = "توزيع الجوائز"
        settle.disabled = race_status != "running"
        settle.pressed.connect(func(): ApiClient.settle_v52_race(race_id))
        actions.add_child(settle)
        var leaderboard := Button.new()
        leaderboard.text = "الترتيب"
        leaderboard.pressed.connect(func(): ApiClient.fetch_v52_race_leaderboard(race_id))
        actions.add_child(leaderboard)
        column.add_child(actions)
        _race_list.add_child(card)

func race_status_is_running(race: Dictionary) -> bool:
    return str(race.get("status", "")) == "running"

func update_local_position(position: Vector3) -> void:
    var now_seconds := float(Time.get_ticks_msec()) / 1000.0
    if _active_race_id <= 0 or _checkpoint_pending or now_seconds < _checkpoint_retry_at:
        return
    for race in _races:
        if not race is Dictionary or int(race.get("id", 0)) != _active_race_id:
            continue
        if not race_status_is_running(race):
            return
        var entry: Variant = race.get("my_entry")
        if not entry is Dictionary or str(entry.get("status", "")) != "racing":
            return
        var points: Variant = race.get("checkpoints", [])
        var index := int(entry.get("next_checkpoint", 0))
        if not points is Array or index < 0 or index >= points.size():
            return
        var point: Dictionary = points[index]
        var target := Vector3(float(point.get("x", 0.0)), float(point.get("y", 0.0)), float(point.get("z", 0.0)))
        var radius := float(point.get("radius", 12.0))
        if position.distance_to(target) <= radius:
            _checkpoint_pending = true
            _checkpoint_retry_at = now_seconds + 2.2
            var request_error := ApiClient.submit_v52_race_checkpoint(_active_race_id, str(point.get("key", "")))
            if request_error != OK:
                _checkpoint_pending = false
        return

func _set_status(message: String) -> void:
    if is_instance_valid(_status):
        _status.text = message
