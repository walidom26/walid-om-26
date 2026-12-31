extends CanvasLayer
## V88: server-backed inventory and shop panel. Item ownership and consumption stay on the server.

var _panel: PanelContainer
var _status: Label
var _inventory_list: VBoxContainer
var _shop_list: VBoxContainer
var _shop_heading: Label
var _shop_filter := "all"
var _current_shop_id := "general"
var _active_vendor_id := ""
var _active_vendor_name := ""
var _vendor_item_filter: Array[String] = []
var _pending_operation := ""
var _inventory: Array = []
var _shop_catalog: Array = []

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
    toggle.text = "الحقيبة"
    toggle.position = Vector2(18, 370)
    toggle.custom_minimum_size = Vector2(142, 44)
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.position = Vector2(12, 70)
    var viewport := get_viewport().get_visible_rect().size
    _panel.size = Vector2(minf(500.0, maxf(300.0, viewport.x - 24.0)), minf(650.0, viewport.y - 90.0))
    _panel.visible = false
    root.add_child(_panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 6)
    _panel.add_child(body)

    var heading := Label.new()
    heading.text = "الحقيبة والمتجر"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 20)
    body.add_child(heading)

    _status = Label.new()
    _status.text = "مخزونك ومشترياتك محفوظة على الخادم."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_status)

    var refresh := Button.new()
    refresh.text = "تحديث الحقيبة والمتجر"
    refresh.pressed.connect(_refresh)
    body.add_child(refresh)

    var inventory_title := Label.new()
    inventory_title.text = "أغراضي"
    inventory_title.add_theme_font_size_override("font_size", 16)
    body.add_child(inventory_title)
    var inventory_scroll := ScrollContainer.new()
    inventory_scroll.custom_minimum_size = Vector2(0, 180)
    inventory_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_child(inventory_scroll)
    _inventory_list = VBoxContainer.new()
    _inventory_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    inventory_scroll.add_child(_inventory_list)

    _shop_heading = Label.new()
    _shop_heading.text = "المتجر"
    _shop_heading.add_theme_font_size_override("font_size", 16)
    body.add_child(_shop_heading)
    var filter_row := HBoxContainer.new()
    body.add_child(filter_row)
    for filter_data in [
        ["الكل", "all"], ["مسدسات", "pistol"], ["رشاشات", "smg"],
        ["بنادق", "rifle"], ["ذخيرة ودروع", "ammunition_armor"]
    ]:
        var filter_button := Button.new()
        filter_button.text = str(filter_data[0])
        var captured_filter := str(filter_data[1])
        filter_button.pressed.connect(_set_shop_filter.bind(captured_filter))
        filter_row.add_child(filter_button)
    var shop_scroll := ScrollContainer.new()
    shop_scroll.custom_minimum_size = Vector2(0, 180)
    shop_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_child(shop_scroll)
    _shop_list = VBoxContainer.new()
    _shop_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    shop_scroll.add_child(_shop_list)

    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(_close_panel)
    body.add_child(close)

func _close_panel() -> void:
    _panel.visible = false
    _active_vendor_id = ""
    _active_vendor_name = ""
    _vendor_item_filter.clear()
    _current_shop_id = "general"
    _shop_filter = "all"
    _shop_heading.text = "المتجر"

func open_city_pharmacy(venue_id: String, display_name: String) -> void:
    if venue_id not in ["pharmacy_01", "pharmacy_02", "pharmacy_03", "pharmacy_04"]:
        _status.text = "معرّف الصيدلية غير صالح."
        return
    if ApiClient.access_token.is_empty():
        _panel.visible = true
        _status.text = "سجّل الدخول لشراء المستلزمات الطبية وحفظها في حقيبتك."
        return
    _active_vendor_id = venue_id
    _active_vendor_name = display_name
    _vendor_item_filter = ["medkit", "bandage", "medicine", "pills"]
    _current_shop_id = "general"
    _shop_filter = "all"
    _shop_heading.text = display_name + " • مستلزمات طبية"
    _panel.visible = true
    _refresh()

func open_weapon_shop(venue_id: String) -> void:
    _active_vendor_id = ""
    _active_vendor_name = ""
    _vendor_item_filter.clear()
    _current_shop_id = venue_id
    match venue_id:
        "weapon_shop_01": _shop_filter = "pistol"
        "weapon_shop_02": _shop_filter = "smg"
        "weapon_shop_03": _shop_filter = "rifle"
        "weapon_shop_04": _shop_filter = "ammunition_armor"
        _: _shop_filter = "all"
    _panel.visible = true
    _refresh()

func _set_shop_filter(filter_id: String) -> void:
    _shop_filter = filter_id
    _render_shop()

func _toggle_panel() -> void:
    if _panel.visible:
        _close_panel()
        return
    _panel.visible = true
    _active_vendor_id = ""
    _active_vendor_name = ""
    _vendor_item_filter.clear()
    _current_shop_id = "general"
    _shop_filter = "all"
    _shop_heading.text = "المتجر"
    _refresh()

func _refresh() -> void:
    if not _begin("inventory_list", "جارٍ تحميل حقيبتك..."):
        return
    var err := ApiClient.fetch_inventory()
    if err != OK:
        _finish("تعذر إرسال طلب الحقيبة.")

func _begin(operation: String, message: String) -> bool:
    if not _pending_operation.is_empty():
        _status.text = "انتظر انتهاء العملية الحالية."
        return false
    _pending_operation = operation
    _status.text = message
    return true

func _finish(message: String) -> void:
    _pending_operation = ""
    _status.text = message

func _clear(container: VBoxContainer) -> void:
    for child in container.get_children():
        child.queue_free()

func _render_inventory() -> void:
    _clear(_inventory_list)
    for item in _inventory:
        if not item is Dictionary:
            continue
        var item_id := str(item.get("item_id", ""))
        var quantity := int(item.get("quantity", 0))
        var row := HBoxContainer.new()
        _inventory_list.add_child(row)
        var label := Label.new()
        label.text = "%s × %d" % [str(item.get("name", item_id)), quantity]
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(label)
        if item_id in ["water", "soda", "sandwich", "burger", "meal"]:
            var use := Button.new()
            use.text = "استخدم"
            use.disabled = quantity <= 0
            use.pressed.connect(func(): _use_item(item_id))
            row.add_child(use)
    if _inventory.is_empty():
        var empty := Label.new()
        empty.text = "حقيبتك فارغة حالياً."
        _inventory_list.add_child(empty)

func _render_shop() -> void:
    _clear(_shop_list)
    var titles := {"all":"المتجر العام","pistol":"متجر المسدسات","smg":"متجر الرشاشات",
        "rifle":"متجر البنادق","ammunition_armor":"متجر الذخيرة والدروع"}
    _shop_heading.text = _active_vendor_name + " • مستلزمات طبية" if not _active_vendor_id.is_empty() else str(titles.get(_shop_filter, "المتجر"))
    for item in _shop_catalog:
        if not item is Dictionary:
            continue
        var kind := str(item.get("kind", ""))
        var category := str(item.get("category", ""))
        var item_id := str(item.get("id", ""))
        if not _vendor_item_filter.is_empty() and not _vendor_item_filter.has(item_id):
            continue
        if _active_vendor_id.is_empty() and _shop_filter == "pistol" and category != "pistol":
            continue
        if _active_vendor_id.is_empty() and _shop_filter == "smg" and category != "smg":
            continue
        if _active_vendor_id.is_empty() and _shop_filter == "rifle" and category != "rifle":
            continue
        if _active_vendor_id.is_empty() and _shop_filter == "ammunition_armor" and kind not in ["ammunition", "armor"]:
            continue
        if _active_vendor_id.is_empty():
            if _shop_filter == "all" or _shop_filter.is_empty():
                pass
            elif _shop_filter not in ["pistol", "smg", "rifle", "ammunition_armor"]:
                continue
        var row := HBoxContainer.new()
        _shop_list.add_child(row)
        var label := Label.new()
        var price_text := "%s$" % str(maxi(0, int(item.get("price", 0))))
        var gold_price := maxi(0, int(item.get("price_gold", 0)))
        if gold_price > 0:
            price_text += " + %d ذهب" % gold_price
        var category_names := {"pistol":"مسدسات", "smg":"رشاشات", "rifle":"بنادق"}
        var kind_names := {"weapon":"سلاح", "ammunition":"ذخيرة", "armor":"درع"}
        var category_label := str(category_names.get(category, kind_names.get(kind, "")))
        var category_text := " • " + category_label if not category_label.is_empty() else ""
        label.text = "%s%s — %s" % [str(item.get("name", item_id)), category_text, price_text]
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(label)
        var buy := Button.new()
        buy.text = "شراء"
        buy.disabled = item_id.is_empty() or int(item.get("price", 0)) <= 0 or not _is_item_allowed_for_current_shop(item)
        if not _active_vendor_id.is_empty():
            var vendor_id := _active_vendor_id
            buy.pressed.connect(func(): _buy_vendor_item(vendor_id, item_id))
        else:
            buy.pressed.connect(func(): _buy_item(item_id))
        row.add_child(buy)
    if _shop_catalog.is_empty():
        var empty := Label.new()
        empty.text = "المتجر غير متاح حالياً."
        _shop_list.add_child(empty)

func _is_item_allowed_for_current_shop(item: Dictionary) -> bool:
    var kind := str(item.get("kind", ""))
    var category := str(item.get("category", ""))
    if _current_shop_id == "general":
        return kind not in ["weapon", "ammunition", "armor"]
    match _current_shop_id:
        "weapon_shop_01": return category == "pistol"
        "weapon_shop_02": return category == "smg"
        "weapon_shop_03": return category == "rifle"
        "weapon_shop_04": return kind in ["ammunition", "armor"]
        _: return false

func _buy_item(item_id: String) -> void:
    if item_id.is_empty() or not _begin("shop_buy", "جارٍ شراء الغرض والتحقق من رصيدك..."):
        return
    var err := ApiClient.buy_shop_item(item_id, _current_shop_id)
    if err != OK:
        _finish("تعذر إرسال طلب الشراء.")

func _buy_vendor_item(venue_id: String, item_id: String) -> void:
    if venue_id.is_empty() or item_id.is_empty() or not _begin(
        "v292_city_vendor_purchase",
        "جارٍ التحقق من وجودك عند الصيدلية ومن رصيدك ومخزونك...",
    ):
        return
    var err := ApiClient.buy_v292_city_pharmacy_item(venue_id, item_id)
    if err != OK:
        _finish("تعذر إرسال طلب شراء المستلزم الطبي.")

func _use_item(item_id: String) -> void:
    if item_id.is_empty() or not _begin("use_item", "جارٍ استخدام الغرض وتحديث احتياجات الشخصية..."):
        return
    var err := ApiClient.use_inventory_item(item_id)
    if err != OK:
        _finish("تعذر إرسال طلب الاستخدام.")

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation != _pending_operation:
        return
    if not success:
        _finish("لم تكتمل العملية: " + str(payload.get("detail", "تحقق من الرصيد والمخزون.")))
        return
    match operation:
        "inventory_list":
            var rows: Variant = payload.get("items", [])
            _inventory = rows if rows is Array else []
            _render_inventory()
            _pending_operation = "shop_catalog"
            _status.text = "جارٍ تحميل المتجر..."
            var err := ApiClient.fetch_shop_catalog()
            if err != OK:
                _finish("تم تحديث الحقيبة لكن تعذر تحميل المتجر.")
        "shop_catalog":
            var rows: Variant = payload.get("items", [])
            _shop_catalog = rows if rows is Array else []
            _render_shop()
            _finish("تم تحديث الحقيبة والمتجر.")
        "v292_city_vendor_purchase":
            _finish("تم الشراء من الصيدلية وتحديث رصيدك وحقيبتك.")
            _refresh()
        "shop_buy":
            var gold_text := "دون تغيير"
            if payload.has("gold") and payload.get("gold") != null:
                gold_text = str(payload.get("gold"))
            _finish("تم شراء %s • الرصيد النقدي: $%s • الذهب: %s" % [
                str(payload.get("item", "الغرض")), str(payload.get("cash", "—")), gold_text
            ])
            _refresh()
        "use_item":
            var hunger := int(payload.get("hunger", 0))
            var thirst := int(payload.get("thirst", 0))
            _finish("تم استخدام الغرض. الجوع %d/100 | العطش %d/100." % [hunger, thirst])
            _refresh()