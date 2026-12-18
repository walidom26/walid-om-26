extends CanvasLayer
## Mobile-first real-estate dashboard. Purchases route through GameCore's
## validated property service; the catalogue is display data, not ownership state.

const OFFERS := [
    {"id":"APT_DOWNTOWN_01","name":"شقة رويال — وسط المدينة","area":"وسط المدينة","kind":"شقة فاخرة","price":850000,"size":"145 م²","rooms":"3 غرف","model":"res://assets/models/buildings/apartment_blocks/apartment-block-01.glb"},
    {"id":"APT_BUSINESS_02","name":"شقة بريميوم — الحي التجاري","area":"الحي التجاري","kind":"شقة تنفيذية","price":1120000,"size":"180 م²","rooms":"4 غرف","model":"res://assets/models/buildings/apartment_blocks/apartment-block-02.glb"},
    {"id":"VILLA_ROYAL_01","name":"فيلا رويال — الحي الراقي","area":"الحي الراقي","kind":"فيلا مستقلة","price":2500000,"size":"420 م²","rooms":"6 غرف","model":"res://assets/models/buildings/generated_modern_apartment/modern_apartment_building_retextured.glb"},
    {"id":"SHOP_COMMERCIAL_01","name":"محل تجاري — الشارع الرئيسي","area":"المنطقة التجارية","kind":"محل تجاري","price":1200000,"size":"95 م²","rooms":"واجهة + مخزن","model":"res://assets/models/user_pack/costa_vista_cc0/models/props/cafe_table.glb"},
    {"id":"OFFICE_EXEC_01","name":"مكتب تنفيذي — أبراج الأعمال","area":"حي الأعمال","kind":"مكتب فاخر","price":950000,"size":"120 م²","rooms":"3 مكاتب","model":"res://assets/models/generated/interiors/ergonomic_office_chair.glb"}
]

var _root: Node
var _panel: PanelContainer
var _content: VBoxContainer
var _status: Label
var _tab := "market"

func configure(game_root: Node) -> void:
    _root = game_root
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
    for offer in OFFERS:
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _card_style())
        _content.add_child(card)
        var box := VBoxContainer.new()
        box.add_theme_constant_override("separation", 5)
        card.add_child(box)
        var name := Label.new()
        name.text = str(offer.name)
        name.add_theme_font_size_override("font_size", 16)
        name.add_theme_color_override("font_color", Color("#F0D58A"))
        box.add_child(name)
        var details := Label.new()
        details.text = "%s  •  %s  •  %s\nالسعر: WC$ %s" % [str(offer.kind),str(offer.area),str(offer.size),_format_money(int(offer.price))]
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
        if not is_instance_valid(_root) or not _root.has_method("get"):
            _set_status("خدمة اللعبة غير متاحة.")
            return
        var result: Dictionary = GameCore.purchase_property(str(offer.id), str(offer.name), int(offer.price), method)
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
            var result: Dictionary = WisePropertySystem.set_door(property, str(GameCore.profile.get("name","Citizen")), current)
            _set_status("تم تحديث حالة الباب." if bool(result.get("ok",false)) else "تعذر تغيير حالة الباب: " + _reason_ar(str(result.get("reason","unknown"))))
            GameCore.save_local()
            _refresh()
        )
        col.add_child(lock)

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
        _: return reason
