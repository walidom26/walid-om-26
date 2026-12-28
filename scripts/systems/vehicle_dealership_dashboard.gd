extends CanvasLayer
## Arabic-first vehicle showroom browser. Purchases and balances remain server-authoritative.

const DEALERSHIPS := [
    {"id":"regular", "label":"الاقتصادي والعائلي"},
    {"id":"luxury", "label":"الفاخر"},
    {"id":"motorcycles", "label":"الدراجات"},
    {"id":"sports", "label":"الرياضي"},
    {"id":"legendary", "label":"الأسطوري"},
    {"id":"elite_royal", "label":"النخبة الملكية"},
]

var _catalog: Array = []
var _active_dealership := "regular"
var _panel: PanelContainer
var _list: VBoxContainer
var _status: Label
var _pending_model_id := ""

func configure(_main_node: Node3D) -> void:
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
    toggle.text = "معارض السيارات"
    toggle.position = Vector2(18, 205)
    toggle.custom_minimum_size = Vector2(180, 48)
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.set_anchors_preset(Control.PRESET_TOP_LEFT)
    var viewport_width := get_viewport().get_visible_rect().size.x
    var panel_width := minf(440.0, maxf(280.0, viewport_width - 24.0))
    _panel.offset_left = 12
    _panel.offset_top = 72
    _panel.offset_right = 12 + panel_width
    _panel.offset_bottom = 680
    _panel.visible = false
    root.add_child(_panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 8)
    _panel.add_child(body)

    var heading := Label.new()
    heading.text = "معارض WISE CITY"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 22)
    body.add_child(heading)

    var subtitle := Label.new()
    subtitle.text = "اختر معرضاً، راجع المواصفات والسعر، ثم اشترِ سيارتك"
    subtitle.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    subtitle.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(subtitle)

    # A 3-column grid keeps all six categories usable on narrow Android screens.
    var tabs := GridContainer.new()
    tabs.columns = 3
    tabs.add_theme_constant_override("h_separation", 4)
    tabs.add_theme_constant_override("v_separation", 4)
    body.add_child(tabs)
    for dealer in DEALERSHIPS:
        var tab := Button.new()
        tab.text = str(dealer.label)
        tab.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        var dealer_id := str(dealer.id)
        tab.pressed.connect(func(): _select_dealership(dealer_id))
        tabs.add_child(tab)

    _status = Label.new()
    _status.text = "يتم تحميل قائمة السيارات..."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_status)

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.custom_minimum_size = Vector2(0, 360)
    body.add_child(scroll)

    _list = VBoxContainer.new()
    _list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _list.add_theme_constant_override("separation", 8)
    scroll.add_child(_list)

    var footer := HBoxContainer.new()
    body.add_child(footer)
    var refresh := Button.new()
    refresh.text = "تحديث"
    refresh.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    refresh.pressed.connect(func(): _load_catalog())
    footer.add_child(refresh)
    var close := Button.new()
    close.text = "إغلاق"
    close.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    close.pressed.connect(func(): _panel.visible = false)
    footer.add_child(close)

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible and _catalog.is_empty():
        _load_catalog()

func _load_catalog() -> void:
    _status.text = "جارٍ تحميل المعارض..."
    var err := ApiClient.fetch_vehicle_catalog()
    if err != OK:
        _status.text = "تعذر إرسال طلب قائمة السيارات. حاول بعد لحظات."

func _select_dealership(dealer_id: String) -> void:
    _active_dealership = dealer_id
    _render_catalog()

func open_dealership(dealer_id: String) -> void:
    # Resolve the stable city venue ID to the dealership inventory category.
    var venue_to_dealer := {
        "standard_dealership": "regular",
        "luxury_dealership": "luxury",
        "motorcycle_dealership": "motorcycles",
        "sports_dealership": "sports",
        "legendary_dealership": "legendary",
        "elite_royal_dealership": "elite_royal"
    }
    dealer_id = str(venue_to_dealer.get(dealer_id, dealer_id))
    var valid_ids := ["regular", "luxury", "motorcycles", "sports", "legendary", "elite_royal"]
    if not valid_ids.has(dealer_id):
        dealer_id = "regular"
    _active_dealership = dealer_id
    if not is_instance_valid(_panel):
        _build_ui()
    _panel.visible = true
    if _catalog.is_empty():
        _load_catalog()
    else:
        _render_catalog()

func _belongs_to_dealership(item: Dictionary) -> bool:
    var category := str(item.get("category", "")).strip_edges().to_lower()
    var price := int(item.get("price", 0))
    match _active_dealership:
        "regular":
            # Economy and family vehicles share one civilian showroom.
            # Used vehicles are deliberately excluded: they are sold player-to-player.
            return price > 0 and not (category in ["luxury", "sports", "motorcycle", "legendary", "elite_royal", "taxi", "truck", "bus", "delivery", "commercial", "heavy", "police", "swat", "ambulance", "army", "republican_guard", "mechanic", "fire"])
        "elite_royal":
            return category == "elite_royal" and int(item.get("gold_price", 0)) > 0
        "luxury":
            return category == "luxury" and price > 0
        "motorcycles":
            return category == "motorcycle" and price > 0
        "sports":
            return category == "sports" and price > 0
        "legendary":
            return category == "legendary" and (price > 0 or int(item.get("gold_price", 0)) > 0)
    return false

func _render_catalog() -> void:
    for child in _list.get_children():
        child.queue_free()
    var visible_items: Array = []
    for item in _catalog:
        if item is Dictionary and _belongs_to_dealership(item):
            visible_items.append(item)
    # Each showroom opens with affordable stock first; premium models remain
    # visible below, with stable name ordering for equal prices.
    visible_items.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
        var category_order := {
            "economy": 0, "family": 1, "taxi": 2, "suv": 3, "offroad": 4,
            "pickup": 5, "electric": 6, "luxury": 7, "motorcycle": 8,
            "sports": 9, "legendary": 10, "elite_royal": 11
        }
        var category_a := str(a.get("category", ""))
        var category_b := str(b.get("category", ""))
        var order_a := int(category_order.get(category_a, 99))
        var order_b := int(category_order.get(category_b, 99))
        if order_a != order_b:
            return order_a < order_b
        var price_a := int(a.get("price", 0))
        var price_b := int(b.get("price", 0))
        if price_a != price_b:
            return price_a < price_b
        return str(a.get("name", "")) < str(b.get("name", ""))
    )
    var count := 0
    for item in visible_items:
        count += 1
        var card := PanelContainer.new()
        _list.add_child(card)
        var content := VBoxContainer.new()
        content.add_theme_constant_override("separation", 4)
        card.add_child(content)

        var name := Label.new()
        name.text = str(item.get("name", item.get("id", "مركبة")))
        name.add_theme_font_size_override("font_size", 18)
        content.add_child(name)

        var category := Label.new()
        var category_label := str(item.get("category_ar", ""))
        if category_label.is_empty():
            var category_labels := {
                "economy": "اقتصادية", "family": "عائلية", "suv": "دفع رباعي",
                "offroad": "طرق وعرة", "pickup": "بيك أب", "electric": "كهربائية",
                "luxury": "فاخرة", "sports": "رياضية", "motorcycle": "دراجة نارية",
                "legendary": "أسطورية", "elite_royal": "النخبة الملكية"
            }
            category_label = str(category_labels.get(str(item.get("category", "")), "مركبة"))
        category.text = "%s | %s مقاعد" % [category_label, str(item.get("seats", 2))]
        content.add_child(category)

        var specs := Label.new()
        specs.text = "السرعة القصوى: %s كم/س | 0–100 تقريباً: %s ث" % [
            str(item.get("top_speed_kmh", round(float(item.get("max_speed", 0.0)) * 3.6))),
            str(item.get("zero_to_100_s", "—"))
        ]
        content.add_child(specs)
        var drivetrain := Label.new()
        var powertrain_text := str(item.get("powertrain", ""))
        var drive_text := str(item.get("drivetrain", ""))
        var efficiency_text := ""
        if item.has("fuel_consumption_l_100km"):
            efficiency_text = " | استهلاك: %s لتر/100كم" % str(item.get("fuel_consumption_l_100km"))
        elif item.has("energy_consumption_kwh_100km"):
            efficiency_text = " | طاقة: %s ك.و.س/100كم | مدى: %s كم" % [
                str(item.get("energy_consumption_kwh_100km")), str(item.get("range_km", "—"))
            ]
        drivetrain.text = "%s | %s%s" % [powertrain_text, drive_text, efficiency_text]
        drivetrain.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        content.add_child(drivetrain)

        var price := Label.new()
        var cost := int(item.get("price", 0))
        var gold_cost := int(item.get("gold_price", 0))
        price.text = ("السعر: %s ذهب 🪙" % _format_money(gold_cost)) if gold_cost > 0 and cost <= 0 else ("السعر: %s$" % _format_money(cost) if cost > 0 else "غير متاحة للبيع المدني")
        content.add_child(price)

        var buy := Button.new()
        var gold_cost := int(item.get("gold_price", 0))
        buy.text = "شراء بالذهب" if gold_cost > 0 and cost <= 0 else "شراء السيارة"
        buy.disabled = (cost <= 0 and gold_cost <= 0) or not bool(item.get("available_to_players", false)) or not _pending_model_id.is_empty()
        var model_id := str(item.get("id", ""))
        buy.pressed.connect(func(): _buy_vehicle(model_id, gold_cost > 0 and cost <= 0))
        content.add_child(buy)
    _status.text = ("لا توجد مركبات نخبة ملكية مضافة بعد؛ لن نعرض مركبة قبل توفر أصلها الحقيقي." if count == 0 and _active_dealership == "elite_royal" else "عدد المركبات في هذا المعرض: %d" % count)

func _buy_vehicle(model_id: String, use_gold: bool = false) -> void:
    if model_id.is_empty() or not _pending_model_id.is_empty():
        return
    _pending_model_id = model_id
    _status.text = "جارٍ التحقق من رصيد الذهب..." if use_gold else "جارٍ تنفيذ عملية الشراء والتحقق من رصيد البنك..."
    var err := ApiClient.buy_vehicle_with_gold(model_id) if use_gold else ApiClient.buy_vehicle(model_id)
    if err != OK:
        _pending_model_id = ""
        _status.text = "تعذر إرسال عملية الشراء. حاول مجدداً."
        _render_catalog()
    else:
        _render_catalog()

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "vehicle_catalog":
        if success:
            var rows: Variant = payload.get("items", [])
            _catalog = rows if rows is Array else []
            _render_catalog()
        else:
            _status.text = "فشل تحميل قائمة المعارض من السيرفر."
    elif operation in ["vehicle_buy", "vehicle_buy_gold"] and not _pending_model_id.is_empty():
        var purchased_model := _pending_model_id
        _pending_model_id = ""
        if success:
            if operation == "vehicle_buy_gold":
                _status.text = "تم شراء المركبة بالذهب. رقمها: %s | اللوحة: %s | رصيد الذهب: %s 🪙" % [
                    str(payload.get("vehicle_id", "—")), str(payload.get("plate", "—")), _format_money(int(payload.get("gold", 0)))
                ]
            else:
                _status.text = "تم شراء المركبة بنجاح. رقمها: %s | اللوحة: %s | رصيد البنك: %s$" % [
                    str(payload.get("vehicle_id", "—")), str(payload.get("plate", "—")), _format_money(int(payload.get("bank", 0)))
                ]
            # Refresh the server-owned garage immediately so a completed purchase
            # appears there without requiring the player to close and reopen it.
            ApiClient.fetch_my_vehicles()
        else:
            _status.text = "لم تتم عملية الشراء: %s" % str(payload.get("detail", "تحقق من رصيد البنك وحاول مجدداً."))
        _render_catalog()

func _format_money(amount: int) -> String:
    var raw := str(maxi(0, amount))
    var result := ""
    for index in range(raw.length()):
        if index > 0 and (raw.length() - index) % 3 == 0:
            result += ","
        result += raw.substr(index, 1)
    return result
