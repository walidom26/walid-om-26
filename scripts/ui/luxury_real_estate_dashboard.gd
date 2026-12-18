extends CanvasLayer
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
            var result: Dictionary = PROPERTY_SYSTEM.set_door(property, str(GameCore.profile.get("name","Citizen")), current)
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
        "bill_not_found": return "الفاتورة غير موجودة."
        "period_already_billed": return "تم إصدار فاتورة هذه الفترة مسبقاً."
        _: return reason
