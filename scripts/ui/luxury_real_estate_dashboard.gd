extends CanvasLayer
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")
## Mobile-first real-estate dashboard. Purchases route through GameCore's
## validated property service; the catalogue is display data, not ownership state.

const PROPERTY_SYSTEM = preload("res://scripts/systems/property_system.gd")

var _offers: Array[Dictionary] = []
var _root: Node
var _panel: PanelContainer
var _content: VBoxContainer
var _status: Label
var _tab := "market"

func configure(game_root: Node) -> void:
    _root = game_root
    _offers = PROPERTY_SYSTEM.get_catalog()
    layer = 35
    _build()
    UI_THEME.apply(self, "", true)

func _build() -> void:
    var open_button := Button.new()
    open_button.name = "RealEstateOpenButton"
    open_button.text = "العقارات"
    open_button.position = Vector2(16, 190)
    open_button.custom_minimum_size = Vector2(112, 46)
    open_button.add_theme_color_override("font_color", Color("#F2D58A"))
    open_button.pressed.connect(_toggle)
    add_child(open_button)

    _panel = PanelContainer.new()
    _panel.name = "LuxuryRealEstatePanel"
    _panel.position = Vector2(12, 245)
    _panel.size = Vector2(420, 430)
    _panel.visible = false
    _panel.add_theme_stylebox_override("panel", _panel_style())
    add_child(_panel)

    var margin := MarginContainer.new()
    for edge in ["margin_left","margin_right","margin_top","margin_bottom"]:
        margin.add_theme_constant_override(edge, 12)
    _panel.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    margin.add_child(column)
    var head := HBoxContainer.new()
    column.add_child(head)
    var title := Label.new()
    title.text = "WISE CITY | العقارات الفاخرة"
    title.add_theme_color_override("font_color", Color("#D4AF37"))
    title.add_theme_font_size_override("font_size", 18)
    title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    head.add_child(title)
    var close := Button.new()
    close.text = "×"
    close.pressed.connect(func(): _panel.hide())
    head.add_child(close)

    var tabs := HBoxContainer.new()
    column.add_child(tabs)
    _tab_button(tabs, "المعرض", "market")
    _tab_button(tabs, "ممتلكاتي", "owned")
    _status = Label.new()
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.add_theme_color_override("font_color", Color("#E6C875"))
    column.add_child(_status)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    _content = VBoxContainer.new()
    _content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _content.add_theme_constant_override("separation", 10)
    scroll.add_child(_content)
    _refresh()

func _panel_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#101722")
    style.border_color = Color("#A88735")
    style.set_border_width_all(2)
    style.set_corner_radius_all(12)
    style.content_margin_left = 8
    style.content_margin_right = 8
    style.content_margin_top = 8
    style.content_margin_bottom = 8
    return style

func _tab_button(parent: HBoxContainer, label: String, value: String) -> void:
    var button := Button.new()
    button.text = label
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.pressed.connect(func():
        _tab = value
        _refresh()
    )
    parent.add_child(button)

func _toggle() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _refresh()

func _refresh() -> void:
    if not is_instance_valid(_content):
        return
    for child in _content.get_children():
        child.queue_free()
    if _tab == "market":
        _build_market()
    else:
        _build_owned()

func _build_market() -> void:
    _heading("معرض العقارات | أسعار ثابتة من كتالوج المدينة")
    for offer in _offers:
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _card_style())
        _content.add_child(card)
        var box := VBoxContainer.new()
        box.add_theme_constant_override("separation", 5)
        card.add_child(box)
        var name := Label.new()
        name.text = str(offer.get("name", ""))
        name.add_theme_font_size_override("font_size", 16)
        name.add_theme_color_override("font_color", Color("#F0D58A"))
        box.add_child(name)
        var details := Label.new()
        details.text = "%s  •  %s  •  %s\nالسعر: WC$ %s" % [str(offer.kind),str(offer.area),str(offer.size),_format_money(int(offer.get("price", 0)))]
        details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        box.add_child(details)
        var actions := HBoxContainer.new()
        box.add_child(actions)
        _purchase_button(actions, offer, "CASH", "شراء نقداً")
        _purchase_button(actions, offer, "BANK", "شراء بالبنك")

func _purchase_button(parent: HBoxContainer, offer: Dictionary, method: String, label: String) -> void:
    var button := Button.new()
    button.text = label
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.pressed.connect(func():
        if not is_instance_valid(_root):
            _set_status("خدمة اللعبة غير متاحة.")
            return
        var result: Dictionary = GameCore.purchase_property(str(offer.get("id", "")), str(offer.get("name", "")), int(offer.get("price", 0)), method)
        if bool(result.get("ok", false)):
            _set_status("تم تسجيل الملكية محلياً. احتفظ بنسخة الحفظ؛ اعتماد الملكية الجماعية يتطلب الخادم.")
            _refresh()
        else:
            _set_status("تعذر الشراء: " + _reason_ar(str(result.get("reason", "unknown"))))
    )
    parent.add_child(button)

func _build_owned() -> void:
    _heading("العقارات المسجلة باسم شخصيتك")
    var owned: Array = GameCore.profile.get("properties", [])
    if owned.is_empty():
        _label("لا تملك عقارات حالياً. افتح المعرض لاختيار عقارك الأول.")
        return
    for property in owned:
        var box := PanelContainer.new()
        box.add_theme_stylebox_override("panel", _card_style())
        _content.add_child(box)
        var col := VBoxContainer.new()
        box.add_child(col)
        _label_to(col, str(property.get("name", property.get("id", "عقار"))))
        _label_to(col, "رقم العقار: %s\nالسعر المسجل: WC$ %s\nالمفاتيح: %d" % [
            str(property.get("id","")), _format_money(int(property.get("price",0))),
            (property.get("keys",[]) as Array).size()
        ])
        var lock := Button.new()
        lock.text = "تحديث حالة القفل"
        lock.pressed.connect(func():
            var current := bool(property.get("locked", true))
            var result: Dictionary = PROPERTY_SYSTEM.set_door(property, GameCore.get_property_actor_id(), current)
            _set_status("تم تحديث حالة الباب." if bool(result.get("ok",false)) else "تعذر تغيير حالة الباب: " + _reason_ar(str(result.get("reason","unknown"))))
            GameCore.save_local()
            _refresh()
        )
        col.add_child(lock)
        var key_target := LineEdit.new()
        key_target.placeholder_text = "معرّف اللاعب لمنحه المفتاح"
        col.add_child(key_target)
        var key_row := HBoxContainer.new()
        col.add_child(key_row)
        var grant := Button.new()
        grant.text = "منح مفتاح"
        grant.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        grant.pressed.connect(func():
            var result: Dictionary = GameCore.grant_property_key(str(property.get("id", "")), key_target.text.strip_edges())
            _set_status("تم منح المفتاح." if bool(result.get("ok", false)) else "تعذر منح المفتاح: " + _reason_ar(str(result.get("reason", "unknown"))))
            _refresh()
        )
        key_row.add_child(grant)
        var revoke := Button.new()
        revoke.text = "سحب مفتاح"
        revoke.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        revoke.pressed.connect(func():
            var result: Dictionary = GameCore.revoke_property_key(str(property.get("id", "")), key_target.text.strip_edges())
            _set_status("تم سحب المفتاح." if bool(result.get("ok", false)) else "تعذر سحب المفتاح: " + _reason_ar(str(result.get("reason", "unknown"))))
            _refresh()
        )
        key_row.add_child(revoke)
        var finance: Dictionary = PROPERTY_SYSTEM.get_property_finance_summary(property)
        _label_to(col, "الإيجار: WC$ %s | فواتير غير مدفوعة: WC$ %s" % [_format_money(int(finance.get("rent_price", 0))), _format_money(int(finance.get("unpaid_utilities", 0)))])
        if str(property.get("owner_id", "")) == GameCore.get_property_actor_id():
            var bill_heading := Label.new()
            bill_heading.text = "إدارة فواتير الخدمات"
            bill_heading.add_theme_color_override("font_color", Color("#D4AF37"))
            col.add_child(bill_heading)
            var period_input := LineEdit.new()
            var current_date := Time.get_datetime_dict_from_system()
            period_input.text = "%04d-%02d" % [int(current_date.get("year", 2026)), int(current_date.get("month", 1))]
            period_input.placeholder_text = "الفترة YYYY-MM"
            col.add_child(period_input)
            var bill_values := HBoxContainer.new()
            col.add_child(bill_values)
            var electricity_input := LineEdit.new()
            electricity_input.placeholder_text = "الكهرباء"
            electricity_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            electricity_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
            bill_values.add_child(electricity_input)
            var water_input := LineEdit.new()
            water_input.placeholder_text = "الماء"
            water_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            water_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
            bill_values.add_child(water_input)
            var service_input := LineEdit.new()
            service_input.placeholder_text = "الخدمات"
            service_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            service_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
            bill_values.add_child(service_input)
            var create_bill := Button.new()
            create_bill.text = "إصدار فاتورة الخدمات"
            create_bill.pressed.connect(func():
                var electricity_text := electricity_input.text.strip_edges()
                var water_text := water_input.text.strip_edges()
                var service_text := service_input.text.strip_edges()
                if not electricity_text.is_valid_int() or not water_text.is_valid_int() or (not service_text.is_empty() and not service_text.is_valid_int()):
                    _set_status("أدخل أرقاماً صحيحة في خانات الفاتورة.")
                    return
                var result: Dictionary = GameCore.create_property_utility_bill(
                    str(property.get("id", "")),
                    period_input.text.strip_edges(),
                    int(electricity_text),
                    int(water_text),
                    int(service_text) if not service_text.is_empty() else 0
                )
                _set_status("تم إصدار الفاتورة: WC$ %s" % _format_money(int(result.get("total", 0))) if bool(result.get("ok", false)) else "تعذر إصدار الفاتورة: " + _reason_ar(str(result.get("reason", "unknown"))))
                _refresh()
            )
            col.add_child(create_bill)
        var bills: Array = property.get("utility_bills", [])
        for bill in bills:
            if not bool(bill.get("paid", false)):
                var bill_button := Button.new()
                bill_button.text = "دفع فاتورة %s — WC$ %s" % [str(bill.get("period_id", "")), _format_money(int(bill.get("total", 0)))]
                bill_button.pressed.connect(func():
                    var result: Dictionary = GameCore.pay_property_utility_bill(str(property.get("id", "")), str(bill.get("period_id", "")))
                    _set_status("تم دفع الفاتورة." if bool(result.get("ok", false)) else "تعذر الدفع: " + _reason_ar(str(result.get("reason", "unknown"))))
                    _refresh()
                )
                col.add_child(bill_button)
        var listing_price := LineEdit.new()
        listing_price.placeholder_text = "سعر عرض العقار للبيع"
        listing_price.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
        col.add_child(listing_price)
        var listing_row := HBoxContainer.new()
        col.add_child(listing_row)
        var list_button := Button.new()
        list_button.text = "عرض للبيع"
        list_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        list_button.pressed.connect(func():
            var result: Dictionary = GameCore.list_property_for_sale(str(property.get("id", "")), int(listing_price.text))
            _set_status("تم إدراج العقار للبيع." if bool(result.get("ok", false)) else "تعذر الإدراج: " + _reason_ar(str(result.get("reason", "unknown"))))
            _refresh()
        )
        listing_row.add_child(list_button)
        var unlist_button := Button.new()
        unlist_button.text = "إلغاء العرض"
        unlist_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        unlist_button.pressed.connect(func():
            var result: Dictionary = GameCore.unlist_property(str(property.get("id", "")))
            _set_status("تم إلغاء عرض البيع." if bool(result.get("ok", false)) else "تعذر الإلغاء: " + _reason_ar(str(result.get("reason", "unknown"))))
            _refresh()
        )
        listing_row.add_child(unlist_button)


        var property_id := str(property.get("id", ""))
        var enter_home := Button.new()
        enter_home.text = "دخول العقار • استوديو التأثيث باللمس"
        enter_home.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        enter_home.disabled = not GameCore.property_can_enter(property_id)
        enter_home.pressed.connect(func():
            if is_instance_valid(_root) and _root.has_method("open_owned_property"):
                _root.call("open_owned_property", property_id)
            else:
                _set_status("مشهد العقار غير متاح حالياً.")
        )
        col.add_child(enter_home)
        _build_furniture_controls(col, property_id, property)

func _build_furniture_controls(parent: VBoxContainer, property_id: String, property: Dictionary) -> void:
    var separator := HSeparator.new()
    parent.add_child(separator)
    var heading := Label.new()
    heading.text = "استوديو تأثيث العقار"
    heading.add_theme_color_override("font_color", Color("#D4AF37"))
    parent.add_child(heading)
    var catalog: Array[Dictionary] = PROPERTY_SYSTEM.get_furniture_catalog()
    var picker := OptionButton.new()
    picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    for item in catalog:
        var index := picker.item_count
        picker.add_item("%s — WC$ %s" % [str(item.get("name", "")), _format_money(int(item.get("price", 0)))])
        picker.set_item_metadata(index, str(item.get("id", "")))
    parent.add_child(picker)

    var inventory: Array = property.get("furniture_inventory", [])
    var inventory_text := "المخزون: "
    if inventory.is_empty():
        inventory_text += "فارغ"
    else:
        var first_stock := true
        for stock in inventory:
            var entry: Dictionary = PROPERTY_SYSTEM.get_furniture_entry(str(stock.get("item_id", "")))
            if not first_stock:
                inventory_text += "، "
            inventory_text += "%s × %d" % [str(entry.get("name", stock.get("item_id", ""))), int(stock.get("quantity", 0))]
            first_stock = false
    _label_to(parent, inventory_text)

    var purchase_row := HBoxContainer.new()
    parent.add_child(purchase_row)
    var buy_cash := Button.new()
    buy_cash.text = "شراء نقداً"
    buy_cash.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    buy_cash.pressed.connect(func():
        if picker.item_count == 0:
            return
        var item_id := str(picker.get_item_metadata(picker.selected))
        var result: Dictionary = GameCore.purchase_property_furniture(property_id, item_id, "CASH")
        _set_status("تم شراء قطعة الأثاث وإضافتها للمخزون." if bool(result.get("ok", false)) else "تعذر الشراء: " + _reason_ar(str(result.get("reason", "unknown"))))
        _refresh()
    )
    purchase_row.add_child(buy_cash)
    var buy_bank := Button.new()
    buy_bank.text = "شراء بالبنك"
    buy_bank.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    buy_bank.pressed.connect(func():
        if picker.item_count == 0:
            return
        var item_id := str(picker.get_item_metadata(picker.selected))
        var result: Dictionary = GameCore.purchase_property_furniture(property_id, item_id, "BANK")
        _set_status("تم شراء قطعة الأثاث وإضافتها للمخزون." if bool(result.get("ok", false)) else "تعذر الشراء: " + _reason_ar(str(result.get("reason", "unknown"))))
        _refresh()
    )
    purchase_row.add_child(buy_bank)

    var room_picker := OptionButton.new()
    var rooms := [
        ["living_room", "غرفة المعيشة"], ["bedroom", "غرفة النوم"],
        ["kitchen", "المطبخ"], ["dining_room", "غرفة الطعام"],
        ["office", "المكتب"], ["bathroom", "الحمام"], ["balcony", "الشرفة"]
    ]
    for room in rooms:
        var room_index := room_picker.item_count
        room_picker.add_item(room[1])
        room_picker.set_item_metadata(room_index, room[0])
    parent.add_child(room_picker)

    var touch_editor_label := Label.new()
    touch_editor_label.text = "وضع باللمس: اسحب المعاينة داخل الغرفة، ثم ثبّت القطعة."
    touch_editor_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    touch_editor_label.add_theme_color_override("font_color", Color("#E6C875"))
    parent.add_child(touch_editor_label)
    var touch_editor_row := HBoxContainer.new()
    parent.add_child(touch_editor_row)
    var preview_button := Button.new()
    preview_button.text = "معاينة شفافة"
    preview_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    preview_button.pressed.connect(func():
        if picker.item_count == 0:
            return
        var item_id := str(picker.get_item_metadata(picker.selected))
        var room_id := str(room_picker.get_item_metadata(room_picker.selected))
        var result: Dictionary = GameCore.begin_property_furniture_preview(property_id, item_id, room_id)
        _set_status("اسحب المعاينة الشفافة إلى المكان المطلوب." if bool(result.get("ok", false)) else "تعذر بدء المعاينة: " + _reason_ar(str(result.get("reason", "unknown"))))
    )
    touch_editor_row.add_child(preview_button)
    var rotate_preview_button := Button.new()
    rotate_preview_button.text = "تدوير 15°"
    rotate_preview_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    rotate_preview_button.pressed.connect(func():
        _set_status("تم تدوير المعاينة." if GameCore.rotate_property_furniture_preview(property_id, 15.0) else "تعذر تدوير المعاينة: لا توجد مساحة كافية أو أن المعاينة غير نشطة.")
    )
    touch_editor_row.add_child(rotate_preview_button)
    var confirm_preview_button := Button.new()
    confirm_preview_button.text = "تثبيت القطعة"
    confirm_preview_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    confirm_preview_button.pressed.connect(func():
        var result: Dictionary = GameCore.confirm_property_furniture_preview(property_id)
        _set_status("تم تثبيت الأثاث وحفظه." if bool(result.get("ok", false)) else "تعذر التثبيت: " + _reason_ar(str(result.get("reason", "unknown"))))
        if bool(result.get("ok", false)):
            _refresh()
    )
    touch_editor_row.add_child(confirm_preview_button)
    var cancel_preview_button := Button.new()
    cancel_preview_button.text = "إلغاء"
    cancel_preview_button.pressed.connect(func():
        GameCore.cancel_property_furniture_preview(property_id)
        _set_status("تم إلغاء المعاينة دون استهلاك قطعة من المخزون.")
    )
    touch_editor_row.add_child(cancel_preview_button)
    var touch_editor_row_two := HBoxContainer.new()
    parent.add_child(touch_editor_row_two)
    var change_room_button := Button.new()
    change_room_button.text = "نقل للغرفة المختارة"
    change_room_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    change_room_button.pressed.connect(func():
        var room_id := str(room_picker.get_item_metadata(room_picker.selected))
        var result: Dictionary = GameCore.change_property_furniture_preview_room(property_id, room_id)
        _set_status("تم نقل المعاينة إلى الغرفة المختارة." if bool(result.get("ok", false)) else "تعذر نقل المعاينة: " + _reason_ar(str(result.get("reason", "unknown"))))
    )
    touch_editor_row_two.add_child(change_room_button)
    var scale_down_button := Button.new()
    scale_down_button.text = "تصغير"
    scale_down_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scale_down_button.pressed.connect(func():
        var result: Dictionary = GameCore.scale_property_furniture_preview(property_id, -0.1)
        _set_status("تم تصغير المعاينة." if bool(result.get("ok", false)) else "تعذر تغيير الحجم: " + _reason_ar(str(result.get("reason", "unknown"))))
    )
    touch_editor_row_two.add_child(scale_down_button)
    var scale_up_button := Button.new()
    scale_up_button.text = "تكبير"
    scale_up_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scale_up_button.pressed.connect(func():
        var result: Dictionary = GameCore.scale_property_furniture_preview(property_id, 0.1)
        _set_status("تم تكبير المعاينة." if bool(result.get("ok", false)) else "تعذر تغيير الحجم: " + _reason_ar(str(result.get("reason", "unknown"))))
    )
    touch_editor_row_two.add_child(scale_up_button)

    var coordinates := HBoxContainer.new()
    parent.add_child(coordinates)
    var x_input := SpinBox.new()
    x_input.min_value = -10.0
    x_input.max_value = 10.0
    x_input.step = 0.5
    x_input.prefix = "X "
    x_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    coordinates.add_child(x_input)
    var z_input := SpinBox.new()
    z_input.min_value = -10.0
    z_input.max_value = 10.0
    z_input.step = 0.5
    z_input.prefix = "Z "
    z_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    coordinates.add_child(z_input)
    var rotation_input := SpinBox.new()
    rotation_input.min_value = 0
    rotation_input.max_value = 359
    rotation_input.step = 15
    rotation_input.suffix = "°"
    rotation_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    coordinates.add_child(rotation_input)

    var place_button := Button.new()
    place_button.text = "وضع القطعة في الغرفة"
    place_button.pressed.connect(func():
        if picker.item_count == 0:
            return
        var item_id := str(picker.get_item_metadata(picker.selected))
        var room_id := str(room_picker.get_item_metadata(room_picker.selected))
        var result: Dictionary = GameCore.place_property_furniture(property_id, item_id, room_id, Vector3(x_input.value, 0.0, z_input.value), deg_to_rad(rotation_input.value))
        _set_status("تم وضع القطعة وحفظ موقعها." if bool(result.get("ok", false)) else "تعذر الوضع: " + _reason_ar(str(result.get("reason", "unknown"))))
        _refresh()
    )
    parent.add_child(place_button)

    var placed_picker := OptionButton.new()
    var placed: Array = property.get("furniture", [])
    for piece in placed:
        var placed_index := placed_picker.item_count
        var model: Dictionary = PROPERTY_SYSTEM.get_furniture_entry(str(piece.get("item_id", "")))
        placed_picker.add_item(str(model.get("name", piece.get("item_id", "قطعة"))) + " — " + str(piece.get("room_id", "living_room")))
        placed_picker.set_item_metadata(placed_index, str(piece.get("uid", "")))
    parent.add_child(placed_picker)
    if placed.is_empty():
        placed_picker.disabled = true
    var placed_actions := HBoxContainer.new()
    parent.add_child(placed_actions)
    var move_button := Button.new()
    move_button.text = "تحريك / تدوير"
    move_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    move_button.disabled = placed.is_empty()
    move_button.pressed.connect(func():
        if placed_picker.item_count == 0:
            return
        var uid := str(placed_picker.get_item_metadata(placed_picker.selected))
        var room_id := str(room_picker.get_item_metadata(room_picker.selected))
        var result: Dictionary = GameCore.move_property_furniture(property_id, uid, room_id, Vector3(x_input.value, 0.0, z_input.value), deg_to_rad(rotation_input.value))
        _set_status("تم تحديث مكان واتجاه القطعة." if bool(result.get("ok", false)) else "تعذر التحريك: " + _reason_ar(str(result.get("reason", "unknown"))))
        _refresh()
    )
    placed_actions.add_child(move_button)
    var remove_button := Button.new()
    remove_button.text = "إزالة وإرجاع للمخزون"
    remove_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    remove_button.disabled = placed.is_empty()
    remove_button.pressed.connect(func():
        if placed_picker.item_count == 0:
            return
        var uid := str(placed_picker.get_item_metadata(placed_picker.selected))
        var result: Dictionary = GameCore.remove_property_furniture(property_id, uid)
        _set_status("تمت إزالة القطعة وإرجاعها للمخزون." if bool(result.get("ok", false)) else "تعذرت الإزالة: " + _reason_ar(str(result.get("reason", "unknown"))))
        _refresh()
    )
    placed_actions.add_child(remove_button)

func _card_style() -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#182332")
    style.border_color = Color("#65552F")
    style.set_border_width_all(1)
    style.set_corner_radius_all(8)
    style.content_margin_left = 9
    style.content_margin_right = 9
    style.content_margin_top = 7
    style.content_margin_bottom = 7
    return style

func _heading(value: String) -> void:
    _label(value)

func _label(value: String) -> void:
    _label_to(_content, value)

func _label_to(parent: Node, value: String) -> void:
    var label := Label.new()
    label.text = value
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    parent.add_child(label)

func _set_status(value: String) -> void:
    _status.text = value

func _format_money(value: int) -> String:
    return "%s" % value

func _reason_ar(reason: String) -> String:
    match reason:
        "insufficient_funds": return "رصيدك غير كافٍ."
        "unavailable", "owned": return "العقار مملوك بالفعل."
        "price_mismatch": return "السعر لا يطابق سجل العقار."
        "invalid_payment_method": return "طريقة الدفع غير صالحة."
        "invalid_price": return "سعر العقار غير صالح."
        "invalid_target": return "معرّف اللاعب غير صالح."
        "key_limit": return "وصل العقار إلى الحد الأقصى للمفاتيح."
        "property_in_use": return "العقار مشغول ولا يمكن عرضه للبيع."
        "already_paid": return "الفاتورة مدفوعة مسبقاً."
        "invalid_bill": return "مبالغ الفاتورة غير صالحة؛ أدخل مبلغاً موجباً دون قيم سالبة."
        "invalid_bill_period": return "صيغة الفترة غير صحيحة. استخدم YYYY-MM وشهراً من 01 إلى 12."
        "invalid_account_balance": return "بيانات الرصيد غير صالحة؛ راجع حسابك."
        "bill_limit": return "إجمالي الفاتورة يتجاوز الحد المسموح."
        "permission_denied": return "ليست لديك صلاحية تنفيذ هذا الإجراء."
        "bill_not_found": return "الفاتورة غير موجودة."
        "period_already_billed": return "تم إصدار فاتورة هذه الفترة مسبقاً."
        "door_locked": return "افتح باب العقار قبل إدارة الأثاث."
        "furniture_not_owned": return "اشترِ القطعة أولاً قبل وضعها."
        "unknown_furniture": return "قطعة الأثاث غير موجودة في الكتالوج."
        "invalid_transform": return "الموقع أو الدوران أو الحجم خارج الحدود المسموحة."
        "placement_overlap": return "المكان قريب جداً من قطعة أخرى؛ اختر موضعاً مختلفاً."
        "outside_room_bounds": return "حجم القطعة أو موقعها يتجاوز حدود الغرفة؛ حرّكها إلى الداخل أو اختر غرفة أوسع."
        "invalid_room_dimensions": return "أبعاد الغرفة غير صالحة؛ راجع إعدادات مساحة العقار."
        "furniture_limit": return "وصل العقار إلى الحد الأقصى لعدد قطع الأثاث."
        "editor_not_ready": return "افتح داخل العقار أولاً حتى يتم تشغيل محرر الأثاث."
        "editor_actor_missing": return "تعذر تحديد مالك جلسة محرر الأثاث."
        "preview_not_active": return "لا توجد معاينة نشطة."
        "furniture_model_missing": return "ملف نموذج الأثاث غير متاح."
        "furniture_model_invalid": return "تعذر تحميل نموذج الأثاث."
        _: return reason
