extends CanvasLayer
## V54: Arabic-first personal garage using the existing server-owned vehicle services.

var _panel: PanelContainer
var _list: VBoxContainer
var _status: Label
var _vehicle_select: OptionButton
var _upgrade_select: OptionButton
var _color_input: LineEdit
var _buyer_account_input: LineEdit
var _sale_price_input: LineEdit
var _auction_buy_now_input: LineEdit
var _offers_list: VBoxContainer
var _market_list: VBoxContainer
var _market_model_filter: LineEdit
var _market_min_price_filter: LineEdit
var _market_max_price_filter: LineEdit
var _market_duration_select: OptionButton
var _market_previous_button: Button
var _market_next_button: Button
var _market_page_label: Label
var _market_offset := 0
var _market_page_size := 20
var _market_has_next := false
var _auction_list: VBoxContainer
var _auction_history_list: VBoxContainer
var _auction_bid_history_list: VBoxContainer
var _ownership_history_list: VBoxContainer
var _selected_vehicle_id := 0
var _vehicles: Array = []
var _pending_operation := ""
var _main_node: Node3D
var _station_id := ""
var _station_service_kind := ""
var _station_display_name := ""
var _service_title: Label
var _service_row: HBoxContainer
var _upgrade_row: HBoxContainer
var _color_row: HBoxContainer
var _repair_button: Button
var _refuel_button: Button
var _upgrade_button: Button
signal store_requested(vehicle_id: int)

func configure(main_node: Node3D) -> void:
    _main_node = main_node
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)
    _build_ui()

func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    root.layout_direction = Control.LAYOUT_DIRECTION_RTL
    add_child(root)

    var toggle := Button.new()
    toggle.text = "مرآبي"
    toggle.position = Vector2(18, 260)
    toggle.custom_minimum_size = Vector2(150, 46)
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.set_anchors_preset(Control.PRESET_TOP_LEFT)
    var viewport_width := get_viewport().get_visible_rect().size.x
    var panel_width := minf(460.0, maxf(290.0, viewport_width - 24.0))
    _panel.offset_left = 12
    _panel.offset_top = 72
    _panel.offset_right = 12 + panel_width
    _panel.offset_bottom = 700
    _panel.visible = false
    root.add_child(_panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 7)
    _panel.add_child(body)

    var heading := Label.new()
    heading.text = "المرآب الشخصي"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 22)
    body.add_child(heading)

    var subtitle := Label.new()
    subtitle.text = "إدارة مركباتك وصيانتها وتأمينها وترقيتها"
    subtitle.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    body.add_child(subtitle)

    _status = Label.new()
    _status.text = "اضغط تحديث لتحميل مركباتك"
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_status)

    _vehicle_select = OptionButton.new()
    _vehicle_select.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _vehicle_select.item_selected.connect(_on_vehicle_selected)
    body.add_child(_vehicle_select)

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.custom_minimum_size = Vector2(0, 230)
    body.add_child(scroll)
    _list = VBoxContainer.new()
    _list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _list.add_theme_constant_override("separation", 5)
    scroll.add_child(_list)

    var driving_row := HBoxContainer.new()
    body.add_child(driving_row)
    _add_action_button(driving_row, "إخراج للقيادة", _spawn_selected_vehicle)
    _add_action_button(driving_row, "إرجاع للمرآب", _store_selected_vehicle)

    _service_title = Label.new()
    _service_title.text = "خدمات المركبة — افتح مضخة أو كراجاً من المدينة"
    _service_title.add_theme_font_size_override("font_size", 17)
    body.add_child(_service_title)

    _service_row = HBoxContainer.new()
    body.add_child(_service_row)
    _repair_button = _add_action_button(_service_row, "إصلاح", _repair_vehicle)
    _refuel_button = _add_action_button(_service_row, "تعبئة الوقود", _refuel_vehicle)

    var insurance_row := HBoxContainer.new()
    body.add_child(insurance_row)
    _add_action_button(insurance_row, "تأمين 7 أيام", _renew_insurance)
    _add_action_button(insurance_row, "مطالبة تأمين", _claim_insurance)
    _add_action_button(insurance_row, "إيداع بالمرآب", _store_vehicle)
    _add_action_button(insurance_row, "قفل / فتح", _toggle_lock)

    _upgrade_row = HBoxContainer.new()
    body.add_child(_upgrade_row)
    _upgrade_select = OptionButton.new()
    _upgrade_select.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    for item in ["المحرك", "الفرامل", "التعليق", "الأداء"]:
        _upgrade_select.add_item(item)
    _upgrade_row.add_child(_upgrade_select)
    _upgrade_button = _add_action_button(_upgrade_row, "شراء ترقية", _upgrade_vehicle)
    _service_row.visible = false
    _upgrade_row.visible = false
    _service_title.visible = false

    _color_row = HBoxContainer.new()
    body.add_child(_color_row)
    _color_input = LineEdit.new()
    _color_input.placeholder_text = "لون HEX مثال #20252B"
    _color_input.text = "#20252B"
    _color_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _color_row.add_child(_color_input)
    _add_action_button(_color_row, "تغيير اللون", _change_color)

    var market_title := Label.new()
    market_title.text = "سوق بيع السيارات بين اللاعبين"
    market_title.add_theme_font_size_override("font_size", 17)
    body.add_child(market_title)

    var market_hint := Label.new()
    market_hint.text = "انشر سيارتك المخزنة بسعر ثابت ليشتريها أي لاعب. وتبقى عروض البيع المباشرة بموافقة الطرفين."
    market_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(market_hint)

    var buyer_row := HBoxContainer.new()
    body.add_child(buyer_row)
    _buyer_account_input = LineEdit.new()
    _buyer_account_input.placeholder_text = "رقم حساب المشتري"
    _buyer_account_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _buyer_account_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    buyer_row.add_child(_buyer_account_input)
    _sale_price_input = LineEdit.new()
    _sale_price_input.placeholder_text = "السعر بالدولار"
    _sale_price_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _sale_price_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    buyer_row.add_child(_sale_price_input)

    var market_actions := HBoxContainer.new()
    body.add_child(market_actions)
    _add_action_button(market_actions, "إرسال عرض بيع", _create_sale_offer)
    _add_action_button(market_actions, "تحديث العروض", _load_sale_offers)

    _offers_list = VBoxContainer.new()
    _offers_list.add_theme_constant_override("separation", 5)
    body.add_child(_offers_list)

    var public_market_filter_row := HBoxContainer.new()
    body.add_child(public_market_filter_row)
    _market_model_filter = LineEdit.new()
    _market_model_filter.placeholder_text = "معرّف الطراز (اختياري)"
    _market_model_filter.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    public_market_filter_row.add_child(_market_model_filter)
    _market_min_price_filter = LineEdit.new()
    _market_min_price_filter.placeholder_text = "أقل سعر"
    _market_min_price_filter.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _market_min_price_filter.custom_minimum_size.x = 78
    public_market_filter_row.add_child(_market_min_price_filter)
    _market_max_price_filter = LineEdit.new()
    _market_max_price_filter.placeholder_text = "أعلى سعر"
    _market_max_price_filter.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _market_max_price_filter.custom_minimum_size.x = 78
    public_market_filter_row.add_child(_market_max_price_filter)
    _market_duration_select = OptionButton.new()
    _market_duration_select.add_item("24 ساعة")
    _market_duration_select.set_item_metadata(0, 24)
    _market_duration_select.add_item("3 أيام")
    _market_duration_select.set_item_metadata(1, 72)
    _market_duration_select.add_item("7 أيام")
    _market_duration_select.set_item_metadata(2, 168)
    _market_duration_select.select(1)
    public_market_filter_row.add_child(_market_duration_select)
    var public_market_actions := HBoxContainer.new()
    body.add_child(public_market_actions)
    _add_action_button(public_market_actions, "نشر السيارة المختارة", _publish_used_vehicle)
    _add_action_button(public_market_actions, "بحث وتحديث السوق", _load_used_vehicle_market)
    var public_market_title := Label.new()
    public_market_title.text = "إعلانات اللاعبين — سوق المستعمل العام"
    public_market_title.add_theme_font_size_override("font_size", 17)
    body.add_child(public_market_title)
    var market_scroll := ScrollContainer.new()
    market_scroll.custom_minimum_size = Vector2(0, 170)
    market_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_child(market_scroll)
    _market_list = VBoxContainer.new()
    _market_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _market_list.add_theme_constant_override("separation", 5)
    market_scroll.add_child(_market_list)
    var market_paging := HBoxContainer.new()
    body.add_child(market_paging)
    _market_previous_button = Button.new()
    _market_previous_button.text = "السابق"
    _market_previous_button.disabled = true
    _market_previous_button.pressed.connect(func(): _change_market_page(-1))
    market_paging.add_child(_market_previous_button)
    _market_page_label = Label.new()
    _market_page_label.text = "الصفحة 1"
    _market_page_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _market_page_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    market_paging.add_child(_market_page_label)
    _market_next_button = Button.new()
    _market_next_button.text = "التالي"
    _market_next_button.disabled = true
    _market_next_button.pressed.connect(func(): _change_market_page(1))
    market_paging.add_child(_market_next_button)

    var auction_title := Label.new()
    auction_title.text = "مزاد السيارات المستعملة"
    auction_title.add_theme_font_size_override("font_size", 17)
    body.add_child(auction_title)
    var auction_hint := Label.new()
    auction_hint.text = "اعرض سيارتك المخزنة للمزايدة. المزايدات بالدولار وتُحجز من رصيد المزايد حتى يتجاوزها لاعب آخر."
    auction_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(auction_hint)
    _auction_buy_now_input = LineEdit.new()
    _auction_buy_now_input.placeholder_text = "سعر الشراء الفوري بالدولار (اختياري)"
    _auction_buy_now_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    body.add_child(_auction_buy_now_input)
    var auction_actions := HBoxContainer.new()
    body.add_child(auction_actions)
    _add_action_button(auction_actions, "عرض السيارة في المزاد", _create_vehicle_auction)
    _add_action_button(auction_actions, "تحديث المزادات", _load_vehicle_auctions)
    _auction_list = VBoxContainer.new()
    _auction_list.add_theme_constant_override("separation", 5)
    body.add_child(_auction_list)

    var footer := HBoxContainer.new()
    body.add_child(footer)
    _add_action_button(footer, "تحديث", _load_vehicles)
    _add_action_button(footer, "إغلاق", _close_panel)

func _add_action_button(parent: Node, label: String, callback: Callable) -> Button:
    var button := Button.new()
    button.text = label
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.pressed.connect(callback)
    parent.add_child(button)
    return button

func _close_panel() -> void:
    _panel.visible = false
    _station_id = ""
    _station_service_kind = ""
    _station_display_name = ""
    _refresh_station_controls()

func _refresh_station_controls() -> void:
    var is_fuel := _station_service_kind == "fuel"
    var is_repair := _station_service_kind == "repair"
    var is_tuning := _station_service_kind == "tuning"
    _service_title.visible = is_fuel or is_repair or is_tuning
    _service_row.visible = is_fuel or is_repair
    _refuel_button.visible = is_fuel
    _repair_button.visible = is_repair
    _upgrade_row.visible = is_tuning
    _color_row.visible = is_tuning
    if is_fuel:
        _service_title.text = _station_display_name + " • مضخات الوقود"
    elif is_repair:
        _service_title.text = _station_display_name + " • ورشة الإصلاح"
    elif is_tuning:
        _service_title.text = _station_display_name + " • مركز التعديل والترقية"

func open_station_service(station_id: String, service_kind: String, display_name: String) -> void:
    var premium_stations := [
        "fuel_station_premium_01", "fuel_station_premium_02",
        "fuel_station_premium_03", "fuel_station_premium_04",
    ]
    var all_stations := premium_stations + [
        "fuel_station_standard_01", "fuel_station_standard_02",
        "fuel_station_standard_03", "fuel_station_standard_04",
        "fuel_station_standard_05",
    ]
    if station_id not in all_stations or service_kind not in ["fuel", "repair", "tuning"]:
        _status.text = "معرّف محطة الخدمة أو نوعها غير صالح."
        return
    if service_kind in ["repair", "tuning"] and station_id not in premium_stations:
        _status.text = "هذا المرفق غير متاح في محطة الوقود العادية."
        return
    if ApiClient.access_token.is_empty():
        _status.text = "سجّل الدخول أولاً لاستخدام خدمات مركباتك."
        return
    _station_id = station_id
    _station_service_kind = service_kind
    _station_display_name = display_name
    _refresh_station_controls()
    _panel.visible = true
    _load_vehicles()

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _station_id = ""
        _station_service_kind = ""
        _station_display_name = ""
        _refresh_station_controls()
        if _vehicles.is_empty():
            _load_vehicles()
        else:
            _load_sale_offers()
            _load_vehicle_auctions()
            _load_used_vehicle_market()

func _load_vehicles() -> void:
    if not _begin_request("vehicle_mine", "جارٍ تحميل المرآب..."):
        return
    var err := ApiClient.fetch_my_vehicles()
    if err != OK:
        _end_request("تعذر إرسال طلب المرآب.")

func _begin_request(operation: String, message: String) -> bool:
    if not _pending_operation.is_empty():
        _status.text = "انتظر انتهاء العملية الحالية."
        return false
    _pending_operation = operation
    _status.text = message
    _set_controls_disabled(true)
    return true

func _end_request(message: String) -> void:
    _pending_operation = ""
    _status.text = message
    _set_controls_disabled(false)

func _set_controls_disabled(disabled: bool) -> void:
    if is_instance_valid(_vehicle_select):
        _vehicle_select.disabled = disabled
    if is_instance_valid(_upgrade_select):
        _upgrade_select.disabled = disabled

func _selected_vehicle() -> Dictionary:
    for item in _vehicles:
        if item is Dictionary and int(item.get("id", 0)) == _selected_vehicle_id:
            return item
    return {}

func _selected_is_shared_driver() -> bool:
    return bool(_selected_vehicle().get("shared_driver", false))

func _deny_owner_only_action() -> bool:
    if _selected_is_shared_driver():
        _status.text = "هذه مركبة عصابة مفوّضة: القيادة والإرجاع والقفل فقط. البيع والصيانة والتأمين والترقيات تبقى للمالك."
        return true
    return false

func _render_vehicles() -> void:
    _vehicle_select.clear()
    for child in _list.get_children():
        child.queue_free()
    var previous_id := _selected_vehicle_id
    _selected_vehicle_id = 0
    for item in _vehicles:
        if not item is Dictionary:
            continue
        var vehicle_id := int(item.get("id", 0))
        var is_shared := bool(item.get("shared_driver", false))
        var stored_text := "مركبة عصابة مفوّضة" if is_shared else ("داخل المرآب" if bool(item.get("stored", true)) else "خارج المرآب")
        var label := "%s | %s | #%d" % [str(item.get("display_name", item.get("model_id", "مركبة"))), stored_text, vehicle_id]
        _vehicle_select.add_item(label)
        if _selected_vehicle_id == 0:
            _selected_vehicle_id = vehicle_id
        if vehicle_id == previous_id:
            _vehicle_select.select(_vehicle_select.item_count - 1)
            _selected_vehicle_id = vehicle_id
        var card := PanelContainer.new()
        _list.add_child(card)
        var details := VBoxContainer.new()
        card.add_child(details)
        var name := Label.new()
        name.text = str(item.get("display_name", "مركبة")) + " — " + str(item.get("plate", "بدون لوحة"))
        if is_shared:
            name.text += " | بتفويض العصابة"
        details.add_child(name)
        var state := Label.new()
        state.text = "الحالة: %s | القفل: %s | الصحة: %d/1000 | الوقود: %.1f%%" % [
            stored_text,
            "مغلق" if bool(item.get("locked", true)) else "مفتوح",
            int(item.get("health", 1000)),
            float(item.get("fuel", 100.0))
        ]
        details.add_child(state)
        var market := Label.new()
        market.text = "حالة السوق: " + str(item.get("market_status_ar", "غير محددة"))
        details.add_child(market)
        var upgrades := Label.new()
        upgrades.text = "المحرك %d/5 | الفرامل %d/5 | التعليق %d/5 | الأداء %d/5" % [
            int(item.get("engine_level", 0)), int(item.get("brakes_level", 0)),
            int(item.get("suspension_level", 0)), int(item.get("performance_level", 0))
        ]
        details.add_child(upgrades)
        var insurance_until := int(item.get("insurance_until", 0))
        var insurance := Label.new()
        insurance.text = "التأمين: ساري" if insurance_until > int(Time.get_unix_time_from_system()) else "التأمين: منتهي أو غير موجود"
        details.add_child(insurance)
    if _vehicle_select.item_count > 0:
        if _vehicle_select.selected < 0:
            _vehicle_select.select(0)
        _status.text = "لديك %d مركبة مسجلة في المرآب." % _vehicles.size()
    else:
        _status.text = "لا تملك مركبات بعد. يمكنك شراء مركبة من المعارض."

func _on_vehicle_selected(index: int) -> void:
    if index >= 0 and index < _vehicle_select.item_count:
        var item: Variant = _vehicles[index]
        if item is Dictionary:
            _selected_vehicle_id = int(item.get("id", 0))

func _send_vehicle_action(operation: String, message: String, callback: Callable) -> void:
    if _selected_vehicle_id <= 0:
        _status.text = "اختر مركبة أولاً."
        return
    if not _begin_request(operation, message):
        return
    var err: Error = callback.call()
    if err != OK:
        _end_request("تعذر إرسال العملية. تحقق من الاتصال وحاول مجدداً.")

func _spawn_selected_vehicle() -> void:
    var vehicle := _selected_vehicle()
    if vehicle.is_empty():
        _status.text = "لا توجد مركبة محددة. اشترِ مركبة أولاً من المعرض."
        return
    if not bool(vehicle.get("stored", true)):
        _status.text = "هذه المركبة خارج المرآب بالفعل."
        return
    if not is_instance_valid(_main_node) or not bool(_main_node.call("can_spawn_personal_vehicle")):
        _status.text = "يجب الوقوف داخل موقفك الأبيض والتأكد من خلو مساحة إخراج السيارة."
        return
    var spawn_position: Vector3 = _main_node.call("get_personal_parking_spawn_position")
    _send_vehicle_action("vehicle_spawn", "جارٍ إخراج المركبة إلى الموقف...", func(): return ApiClient.spawn_owned_vehicle(_selected_vehicle_id, spawn_position))

func _store_selected_vehicle() -> void:
    var vehicle := _selected_vehicle()
    if vehicle.is_empty():
        _status.text = "اختر مركبة أولاً."
        return
    if bool(vehicle.get("stored", true)):
        _status.text = "المركبة موجودة بالفعل داخل المرآب."
        return
    if not _begin_request("vehicle_store", "جارٍ إرجاع المركبة إلى المرآب..."):
        return
    store_requested.emit(_selected_vehicle_id)

func _create_sale_offer() -> void:
    if _deny_owner_only_action(): return
    var vehicle := _selected_vehicle()
    if vehicle.is_empty():
        _status.text = "اختر السيارة التي تريد بيعها."
        return
    if not bool(vehicle.get("stored", true)):
        _status.text = "أودع السيارة في المرآب قبل إنشاء عرض البيع."
        return
    var buyer_id := int(_buyer_account_input.text.strip_edges())
    var price := int(_sale_price_input.text.strip_edges())
    if buyer_id <= 0 or price <= 0:
        _status.text = "أدخل رقم حساب المشتري والسعر بالدولار بشكل صحيح."
        return
    _send_vehicle_action("vehicle_sale_offer", "جارٍ إرسال عرض البيع للمشتري...", func(): return ApiClient.create_vehicle_sale_offer(_selected_vehicle_id, buyer_id, price))

func _load_sale_offers() -> void:
    if not _pending_operation.is_empty():
        return
    if not _begin_request("vehicle_sale_offers", "جارٍ تحميل عروض البيع والشراء..."):
        return
    var err := ApiClient.fetch_vehicle_sale_offers()
    if err != OK:
        _end_request("تعذر تحميل عروض البيع.")

func _create_vehicle_auction() -> void:
    if _deny_owner_only_action(): return
    var vehicle := _selected_vehicle()
    if vehicle.is_empty():
        _status.text = "اختر سيارة مملوكة لك لعرضها في المزاد."
        return
    if not bool(vehicle.get("stored", true)):
        _status.text = "يجب أن تكون السيارة داخل المرآب قبل إدراجها في المزاد."
        return
    var start_price := int(_sale_price_input.text.strip_edges())
    var buy_now := int(_auction_buy_now_input.text.strip_edges())
    if start_price <= 0 or (buy_now > 0 and buy_now < start_price):
        _status.text = "أدخل سعراً ابتدائياً صحيحاً، واجعل الشراء الفوري أعلى منه أو اتركه فارغاً."
        return
    var title := str(vehicle.get("display_name", vehicle.get("model_id", "سيارة"))) + " | " + str(vehicle.get("plate", ""))
    _send_vehicle_action("auction_create", "جارٍ إدراج السيارة في المزاد...", func(): return ApiClient.create_auction("vehicle", _selected_vehicle_id, title, start_price, buy_now, 24))

func _load_vehicle_auctions() -> void:
    if not _pending_operation.is_empty():
        return
    if not _begin_request("auction_list", "جارٍ تحميل مزادات السيارات..."):
        return
    var err := ApiClient.fetch_auctions()
    if err != OK:
        _end_request("تعذر تحميل المزادات.")

func _bid_vehicle_auction(listing_id: int, amount: int) -> void:
    if listing_id <= 0 or amount <= 0:
        return
    _send_vehicle_action("auction_bid", "جارٍ تسجيل مزايدتك...", func(): return ApiClient.bid_auction(listing_id, amount))

func _buy_vehicle_auction_now(listing_id: int) -> void:
    if listing_id <= 0:
        return
    _send_vehicle_action("auction_buy_now", "جارٍ تنفيذ الشراء الفوري...", func(): return ApiClient.buy_auction_now(listing_id))

func _cancel_vehicle_auction(listing_id: int) -> void:
    if listing_id <= 0:
        return
    _send_vehicle_action("auction_cancel", "جارٍ إلغاء المزاد وإرجاع السيارة إلى المرآب...", func(): return ApiClient.cancel_auction(listing_id))

func _render_vehicle_auctions(rows: Array) -> void:
    for child in _auction_list.get_children():
        child.queue_free()
    var vehicle_rows := []
    for row in rows:
        if row is Dictionary and str(row.get("item_type", "")) == "vehicle":
            vehicle_rows.append(row)
    if vehicle_rows.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد سيارات معروضة في المزاد حالياً."
        _auction_list.add_child(empty)
        return
    for listing in vehicle_rows:
        var listing_id := int(listing.get("id", 0))
        var highest := int(listing.get("highest_bid", 0))
        var start := int(listing.get("start_price", 0))
        var minimum := maxi(start, highest + 1)
        var buy_now := int(listing.get("buy_now_price", 0))
        var card := PanelContainer.new()
        _auction_list.add_child(card)
        var content := VBoxContainer.new()
        card.add_child(content)
        var heading := Label.new()
        heading.text = str(listing.get("title", "سيارة مستعملة"))
        content.add_child(heading)
        var info := Label.new()
        info.text = "البائع #%d | البداية: %s$ | أعلى مزايدة: %s$" % [int(listing.get("seller_id", 0)), _format_money(start), _format_money(highest)]
        content.add_child(info)
        var expiry := Label.new()
        expiry.text = "ينتهي: " + Time.get_datetime_string_from_unix_time(int(listing.get("ends_at", 0)), true)
        content.add_child(expiry)
        if bool(listing.get("is_owner", false)):
            var own_note := Label.new()
            own_note.text = "هذا إعلان سيارتك — لا يمكنك المزايدة على إعلانك."
            content.add_child(own_note)
            if highest <= 0:
                var own_actions := HBoxContainer.new()
                content.add_child(own_actions)
                _add_action_button(own_actions, "إلغاء الإعلان وإرجاع السيارة", func(): _cancel_vehicle_auction(listing_id))
        else:
            var bid_input := LineEdit.new()
            bid_input.placeholder_text = "مزايدتك بالدولار — الحد الأدنى %d" % minimum
            bid_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            content.add_child(bid_input)
            var actions := HBoxContainer.new()
            content.add_child(actions)
            _add_action_button(actions, "زايد", func(): _bid_vehicle_auction(listing_id, int(bid_input.text.strip_edges())))
            if buy_now > 0:
                _add_action_button(actions, "شراء فوري: %s$" % _format_money(buy_now), func(): _buy_vehicle_auction_now(listing_id))

func _confirm_sale_offer(offer_id: int) -> void:
    if offer_id <= 0:
        return
    _send_vehicle_action("vehicle_sale_confirm", "جارٍ تأكيد موافقتك على البيع...", func(): return ApiClient.confirm_vehicle_sale_offer(offer_id))

func _cancel_sale_offer(offer_id: int) -> void:
    if offer_id <= 0:
        return
    _send_vehicle_action("vehicle_sale_cancel", "جارٍ إلغاء عرض البيع...", func(): return ApiClient.cancel_vehicle_sale_offer(offer_id))

func _render_sale_offers(rows: Array) -> void:
    for child in _offers_list.get_children():
        child.queue_free()
    if rows.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد عروض بيع أو شراء معلّقة."
        _offers_list.add_child(empty)
        return
    for offer in rows:
        if not offer is Dictionary:
            continue
        var offer_id := int(offer.get("id", 0))
        var seller_id := int(offer.get("seller_id", 0))
        var buyer_id := int(offer.get("buyer_id", 0))
        var price := int(offer.get("price", 0))
        var card := PanelContainer.new()
        _offers_list.add_child(card)
        var content := VBoxContainer.new()
        card.add_child(content)
        var heading := Label.new()
        heading.text = "عرض #%d | السيارة #%d | %s$" % [offer_id, int(offer.get("vehicle_id", 0)), _format_money(price)]
        content.add_child(heading)
        var parties := Label.new()
        parties.text = "البائع #%d — المشتري #%d" % [seller_id, buyer_id]
        content.add_child(parties)
        var approvals := Label.new()
        approvals.text = "موافقة البائع: %s | موافقة المشتري: %s" % [
            "تمت" if bool(offer.get("seller_confirmed", false)) else "بانتظار",
            "تمت" if bool(offer.get("buyer_confirmed", false)) else "بانتظار"
        ]
        content.add_child(approvals)
        var actions := HBoxContainer.new()
        content.add_child(actions)
        _add_action_button(actions, "موافقة", func(): _confirm_sale_offer(offer_id))
        _add_action_button(actions, "إلغاء العرض", func(): _cancel_sale_offer(offer_id))

func _publish_used_vehicle() -> void:
    var vehicle := _selected_vehicle()
    if vehicle.is_empty():
        _status.text = "اختر مركبة تملكها أولاً."
        return
    if not bool(vehicle.get("stored", true)):
        _status.text = "أودع المركبة في المرآب قبل نشرها في السوق."
        return
    var price := int(_sale_price_input.text.strip_edges())
    if price <= 1 or price > 10000000:
        _status.text = "أدخل سعر بيع صحيحاً بالدولار في خانة السعر."
        return
    var duration_hours := int(_market_duration_select.get_item_metadata(_market_duration_select.selected)) if is_instance_valid(_market_duration_select) else 72
    _send_vehicle_action("used_market_create", "جارٍ نشر المركبة في سوق المستعمل...", func(): return ApiClient.create_used_vehicle_listing(_selected_vehicle_id, price, duration_hours))

func _change_market_page(direction: int) -> void:
    if direction == 0:
        return
    var target_offset := _market_offset + direction * _market_page_size
    if target_offset < 0 or (direction > 0 and not _market_has_next):
        return
    _market_offset = target_offset
    _load_used_vehicle_market(false)

func _load_used_vehicle_market(reset_page: bool = true) -> void:
    if reset_page:
        _market_offset = 0
    if not _begin_request("used_market_list", "جارٍ تحميل إعلانات اللاعبين..."):
        return
    var model_filter := _market_model_filter.text.strip_edges() if is_instance_valid(_market_model_filter) else ""
    var min_price := int(_market_min_price_filter.text) if is_instance_valid(_market_min_price_filter) and _market_min_price_filter.text.is_valid_int() else 0
    var max_price := int(_market_max_price_filter.text) if is_instance_valid(_market_max_price_filter) and _market_max_price_filter.text.is_valid_int() else 0
    if max_price > 0 and min_price > max_price:
        _end_request("الحد الأدنى للسعر أكبر من الحد الأعلى.")
        return
    var err := ApiClient.fetch_used_vehicle_market(model_filter, min_price, max_price, _market_page_size + 1, _market_offset)
    if err != OK:
        _end_request("تعذر تحميل سوق المستعمل.")

func _buy_used_vehicle_listing(listing_id: int) -> void:
    if listing_id <= 0:
        return
    if not _begin_request("used_market_buy", "جارٍ تأكيد الشراء ونقل ملكية المركبة..."):
        return
    var err := ApiClient.buy_used_vehicle_listing(listing_id)
    if err != OK:
        _end_request("تعذر إرسال طلب الشراء.")

func _cancel_used_vehicle_listing(listing_id: int) -> void:
    if listing_id <= 0:
        return
    if not _begin_request("used_market_cancel", "جارٍ سحب إعلان المركبة..."):
        return
    var err := ApiClient.cancel_used_vehicle_listing(listing_id)
    if err != OK:
        _end_request("تعذر سحب الإعلان.")

func _render_used_vehicle_market(rows: Array) -> void:
    for child in _market_list.get_children():
        child.queue_free()
    _market_has_next = rows.size() > _market_page_size
    if is_instance_valid(_market_previous_button):
        _market_previous_button.disabled = _market_offset <= 0
    if is_instance_valid(_market_next_button):
        _market_next_button.disabled = not _market_has_next
    if is_instance_valid(_market_page_label):
        _market_page_label.text = "الصفحة " + str(int(_market_offset / _market_page_size) + 1)
    if rows.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد سيارات معروضة في هذه الصفحة. جرّب تغيير البحث أو العودة للصفحة السابقة."
        _market_list.add_child(empty)
        return
    var visible_rows := rows.slice(0, mini(rows.size(), _market_page_size))
    for listing in visible_rows:
        if not listing is Dictionary:
            continue
        var listing_id := int(listing.get("id", 0))
        var vehicle_id := int(listing.get("vehicle_id", 0))
        var seller_name := str(listing.get("seller_name", "لاعب"))
        var card := PanelContainer.new()
        _market_list.add_child(card)
        var content := VBoxContainer.new()
        card.add_child(content)
        var heading := Label.new()
        heading.text = "%s — %s$" % [str(listing.get("display_name", listing.get("model_id", "سيارة مستعملة"))), _format_money(int(listing.get("price", 0)))]
        content.add_child(heading)
        var condition := Label.new()
        condition.text = "الحالة %d/1000 | الوقود %.0f%% | المسافة %.1f كم" % [int(listing.get("health", 1000)), float(listing.get("fuel", 100.0)), float(listing.get("odometer", 0.0))]
        content.add_child(condition)
        var details := Label.new()
        details.text = "إعلان #%d | البائع: %s" % [listing_id, seller_name]
        content.add_child(details)
        var owned_by_me := false
        for owned in _vehicles:
            if owned is Dictionary and int(owned.get("id", 0)) == vehicle_id:
                owned_by_me = true
                break
        var actions := HBoxContainer.new()
        content.add_child(actions)
        if owned_by_me:
            _add_action_button(actions, "سحب إعلاني", func(): _cancel_used_vehicle_listing(listing_id))
        else:
            _add_action_button(actions, "شراء الآن", func(): _buy_used_vehicle_listing(listing_id))

func _active_vehicle_lease_token() -> String:
    if not is_instance_valid(_main_node) or not _main_node.has_method("get_active_vehicle_lease_token_for"):
        return ""
    return str(_main_node.call("get_active_vehicle_lease_token_for", _selected_vehicle_id))

func _repair_vehicle() -> void:
    if _station_service_kind != "repair" or _station_id.is_empty():
        _status.text = "الإصلاح متاح فقط داخل كراج التصليح في المحطات المتكاملة."
        return
    var vehicle := _selected_vehicle()
    if vehicle.is_empty() or bool(vehicle.get("stored", true)):
        _status.text = "أخرج المركبة بعقد قيادة نشط إلى كراج التصليح أولاً."
        return
    var lease_token := _active_vehicle_lease_token()
    if lease_token.length() < 32:
        _status.text = "يجب أن تكون هذه المركبة هي المركبة التي تقودها بعقد صالح."
        return
    _send_vehicle_action("vehicle_service", "جارٍ فحص المركبة وإصلاحها في الكراج...", func(): return ApiClient.service_vehicle(_selected_vehicle_id, "repair", _station_id, lease_token))

func _refuel_vehicle() -> void:
    if _station_service_kind != "fuel" or _station_id.is_empty():
        _status.text = "التعبئة متاحة فقط عند مضخات محطات الوقود."
        return
    var vehicle := _selected_vehicle()
    if vehicle.is_empty() or bool(vehicle.get("stored", true)):
        _status.text = "أخرج المركبة بعقد قيادة نشط واصطف بجانب المضخة."
        return
    var lease_token := _active_vehicle_lease_token()
    if lease_token.length() < 32:
        _status.text = "يجب أن تكون هذه المركبة هي المركبة التي تقودها بعقد صالح."
        return
    _send_vehicle_action("vehicle_service", "جارٍ قراءة العداد وتعبئة الوقود...", func(): return ApiClient.service_vehicle(_selected_vehicle_id, "refuel", _station_id, lease_token))

func _renew_insurance() -> void:
    if _deny_owner_only_action(): return
    _send_vehicle_action("vehicle_insurance", "جارٍ تجديد التأمين لمدة 7 أيام...", func(): return ApiClient.insure_owned_vehicle(_selected_vehicle_id, "renew"))

func _claim_insurance() -> void:
    if _deny_owner_only_action(): return
    _send_vehicle_action("vehicle_insurance", "جارٍ إرسال مطالبة التأمين...", func(): return ApiClient.insure_owned_vehicle(_selected_vehicle_id, "claim"))

func _store_vehicle() -> void:
    _store_selected_vehicle()

func _toggle_lock() -> void:
    var vehicle := _selected_vehicle()
    if vehicle.is_empty():
        _status.text = "اختر مركبة أولاً."
        return
    var lease_token := ""
    if bool(vehicle.get("shared_driver", false)):
        if not is_instance_valid(_main_node) or not _main_node.has_method("get_active_vehicle_lease_token_for"):
            _status.text = "أخرج المركبة المفوّضة أولاً حتى تحصل على عقد القيادة."
            return
        lease_token = str(_main_node.call("get_active_vehicle_lease_token_for", _selected_vehicle_id))
        if lease_token.length() < 32:
            _status.text = "القفل متاح فقط للسائق الذي يملك عقد القيادة النشط."
            return
    var next_locked := not bool(vehicle.get("locked", true))
    _send_vehicle_action("vehicle_lock", "جارٍ تغيير حالة القفل...", func(): return ApiClient.set_owned_vehicle_lock(_selected_vehicle_id, next_locked, lease_token))

func _upgrade_vehicle() -> void:
    if _station_service_kind != "tuning" or _station_id.is_empty():
        _status.text = "الترقيات متاحة فقط داخل كراج التعديل في المحطات المتكاملة."
        return
    var vehicle := _selected_vehicle()
    if vehicle.is_empty() or not bool(vehicle.get("stored", true)):
        _status.text = "أودع المركبة في المرآب قبل تنفيذ الترقية."
        return
    var upgrades := ["engine", "brakes", "suspension", "performance"]
    var index := clampi(_upgrade_select.selected, 0, upgrades.size() - 1)
    _send_vehicle_action("vehicle_upgrade", "جارٍ فحص المركبة وتنفيذ الترقية...", func(): return ApiClient.upgrade_owned_vehicle(_selected_vehicle_id, upgrades[index], _station_id))

func _change_color() -> void:
    if _station_service_kind != "tuning" or _station_id.is_empty():
        _status.text = "تغيير اللون والإضافات متاحان داخل كراج التعديل فقط."
        return
    var vehicle := _selected_vehicle()
    if vehicle.is_empty() or not bool(vehicle.get("stored", true)):
        _status.text = "أودع المركبة في المرآب قبل تعديلها."
        return
    var color := _color_input.text.strip_edges().to_upper()
    if color.length() != 7 or not color.begins_with("#"):
        _status.text = "أدخل اللون بصيغة HEX مثل #20252B."
        return
    _send_vehicle_action("vehicle_custom", "جارٍ تغيير لون المركبة داخل كراج التعديل...", func(): return ApiClient.customize_owned_vehicle(_selected_vehicle_id, {"color":color}, _station_id))

func store_request_failed(message: String) -> void:
    if _pending_operation == "vehicle_store":
        _end_request(message)

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "vehicle_spawn":
        if success:
            _pending_operation = ""
            _set_controls_disabled(false)
            _status.text = "تم إخراج المركبة. اقترب منها واضغط زر التفاعل للدخول والقيادة."
            _load_vehicles()
        else:
            _end_request("تعذر إخراج المركبة: " + str(payload.get("detail", "تحقق من حالتها.")))
        return
    if operation == "vehicle_store":
        if success:
            _pending_operation = ""
            _set_controls_disabled(false)
            _status.text = "تم إرجاع المركبة وحفظها في المرآب."
            _load_vehicles()
        else:
            _end_request("تعذر إرجاع المركبة: " + str(payload.get("detail", "تحقق من عهدة القيادة.")))
        return
    if operation == "auction_list":
        if not success:
            _end_request("فشل تحميل المزادات: " + str(payload.get("detail", "خطأ في الاتصال")))
            return
        _pending_operation = ""
        _set_controls_disabled(false)
        var listings: Variant = payload.get("items", [])
        _render_vehicle_auctions(listings if listings is Array else [])
        return
    if operation == "auction_cancel":
        if success:
            _pending_operation = ""
            _set_controls_disabled(false)
            _status.text = "تم إلغاء المزاد وإرجاع السيارة إلى المرآب بأمان."
            _load_vehicles()
            _load_vehicle_auctions()
        else:
            _end_request("تعذر إلغاء المزاد: " + str(payload.get("detail", "لا يمكن الإلغاء بعد بدء المزايدات.")))
        return
    if operation in ["auction_create", "auction_bid", "auction_buy_now"]:
        if success:
            _pending_operation = ""
            _set_controls_disabled(false)
            _status.text = "تم إدراج السيارة في المزاد." if operation == "auction_create" else "تم تسجيل العملية في المزاد."
            if operation == "auction_create":
                _sale_price_input.clear()
                _auction_buy_now_input.clear()
                _load_vehicles()
            _load_vehicle_auctions()
        else:
            _end_request("تعذرت عملية المزاد: " + str(payload.get("detail", "تحقق من الرصيد وحالة المزاد.")))
        return
    if operation == "used_market_list":
        if not success:
            _end_request("فشل تحميل سوق المستعمل: " + str(payload.get("detail", "خطأ في الاتصال")))
            return
        _pending_operation = ""
        _set_controls_disabled(false)
        var market_rows: Variant = payload.get("items", [])
        _render_used_vehicle_market(market_rows if market_rows is Array else [])
        _status.text = "تم تحديث إعلانات سوق المستعمل."
        _load_vehicles()
        return
    if operation in ["used_market_create", "used_market_buy", "used_market_cancel"]:
        if success:
            _pending_operation = ""
            _set_controls_disabled(false)
            _status.text = "تم نشر سيارتك في السوق العام." if operation == "used_market_create" else ("تم الشراء ونقل الملكية إلى حسابك." if operation == "used_market_buy" else "تم سحب إعلان سيارتك.")
            _load_used_vehicle_market()
        else:
            _end_request("لم تكتمل عملية سوق المستعمل: " + str(payload.get("detail", "تحقق من ملكية السيارة ورصيدك.")))
        return
    if operation == "vehicle_sale_offers":
        if not success:
            _end_request("فشل تحميل العروض: " + str(payload.get("detail", "خطأ في الاتصال")))
            return
        _pending_operation = ""
        _set_controls_disabled(false)
        var rows: Variant = payload.get("items", [])
        _render_sale_offers(rows if rows is Array else [])
        _status.text = "تم تحديث عروض البيع والشراء."
        return
    if operation in ["vehicle_sale_offer", "vehicle_sale_confirm", "vehicle_sale_cancel"]:
        if success:
            _pending_operation = ""
            _set_controls_disabled(false)
            _status.text = "تم إرسال العرض. ينتظر موافقة الطرفين." if operation == "vehicle_sale_offer" else "تم تحديث حالة عرض البيع."
            if operation == "vehicle_sale_offer":
                _buyer_account_input.clear()
                _sale_price_input.clear()
            _load_sale_offers()
            if operation == "vehicle_sale_confirm":
                _load_vehicles()
        else:
            _end_request("لم تكتمل عملية السوق: " + str(payload.get("detail", "تحقق من حالة العرض والرصيد.")))
        return
    if operation == "vehicle_mine":
        if not success:
            _end_request("فشل تحميل المرآب: " + str(payload.get("detail", "خطأ في الاتصال")))
            return
        var rows: Variant = payload.get("items", [])
        _vehicles = rows if rows is Array else []
        _pending_operation = ""
        _set_controls_disabled(false)
        _render_vehicles()
        if _station_service_kind.is_empty():
            _load_sale_offers()
            _load_vehicle_auctions()
        return
    if operation != _pending_operation:
        return
    if success:
        var detail := "اكتملت العملية بنجاح."
        if payload.has("cost"):
            detail += " التكلفة: %s$" % _format_money(int(payload.get("cost", 0)))
        if payload.has("cash"):
            detail += " | النقد: %s$" % _format_money(int(payload.get("cash", 0)))
        if payload.has("bank"):
            detail += " | البنك: %s$" % _format_money(int(payload.get("bank", 0)))
        _pending_operation = ""
        _set_controls_disabled(false)
        _status.text = detail
        _load_vehicles()
    else:
        _end_request("لم تنجح العملية: " + str(payload.get("detail", "راجع حالة المركبة والرصيد.")))

func _format_money(amount: int) -> String:
    var raw := str(maxi(0, amount))
    var result := ""
    for index in range(raw.length()):
        if index > 0 and (raw.length() - index) % 3 == 0:
            result += ","
        result += raw.substr(index, 1)
    return result
