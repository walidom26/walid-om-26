extends CanvasLayer
## Arabic storefront and owner management overlay backed by V53/V291 server APIs.
signal interior_transition_requested(payload: Dictionary)
var _toggle: Button
var _panel: PanelContainer
var _status: Label
var _businesses: Array[Dictionary] = []
var _owned: Dictionary = {}
var _employment: Dictionary = {}
var _pending_storefront_enter := false
var _selected_business_id := 0
var _products_box: VBoxContainer
var _sales_label: Label
var _business_select: OptionButton
var _nearby_button: Button
var _player: Node3D
var _locations: Array[Dictionary] = []
var _nearby_location_key := ""
var _filter_location_key := ""
var _active_store_interior_id := ""
var _active_store_business_id := 0
var _active_store_floor := -1
var _busy := false
var _proximity_elapsed := 0.0

func _ready() -> void:
    layer = 72
    _build_ui()
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)

func _style_button(button: Button, primary: bool = false) -> void:
    button.custom_minimum_size.y = maxf(button.custom_minimum_size.y, 42.0)
    button.add_theme_font_size_override("font_size", 13)
    var normal := StyleBoxFlat.new()
    normal.bg_color = Color("#17212D") if not primary else Color("#302819")
    normal.border_color = Color("#806A3D") if not primary else Color("#D4AF37")
    normal.set_border_width_all(1)
    normal.set_corner_radius_all(8)
    normal.content_margin_left = 10
    normal.content_margin_right = 10
    normal.content_margin_top = 7
    normal.content_margin_bottom = 7
    var hover := normal.duplicate() as StyleBoxFlat
    hover.bg_color = Color("#243244") if not primary else Color("#44371E")
    hover.border_color = Color("#D4AF37")
    var pressed := normal.duplicate() as StyleBoxFlat
    pressed.bg_color = Color("#4B3B1D")
    pressed.border_color = Color("#F2D27B")
    var disabled := normal.duplicate() as StyleBoxFlat
    disabled.bg_color = Color("#121923")
    disabled.border_color = Color("#303A46")
    button.add_theme_stylebox_override("normal", normal)
    button.add_theme_stylebox_override("hover", hover)
    button.add_theme_stylebox_override("pressed", pressed)
    button.add_theme_stylebox_override("disabled", disabled)
    button.add_theme_color_override("font_color", Color("#F4EBDD"))
    button.add_theme_color_override("font_hover_color", Color("#FFE8A6"))
    button.add_theme_color_override("font_pressed_color", Color("#FFFFFF"))
    button.add_theme_color_override("font_disabled_color", Color("#78818B"))


func _style_label(label: Label, color: Color, size: int = 13) -> void:
    label.add_theme_color_override("font_color", color)
    label.add_theme_font_size_override("font_size", size)


func _build_ui() -> void:
    _toggle = Button.new()
    _toggle.text = "متجر المدينة"
    _toggle.custom_minimum_size = Vector2(156, 48)
    _style_button(_toggle, true)
    _toggle.anchor_left = 1.0
    _toggle.anchor_top = 1.0
    _toggle.anchor_right = 1.0
    _toggle.anchor_bottom = 1.0
    _toggle.offset_left = -166
    _toggle.offset_top = -66
    _toggle.offset_right = -18
    _toggle.offset_bottom = -18
    _toggle.pressed.connect(_toggle_panel)
    add_child(_toggle)
    _nearby_button = Button.new()
    _nearby_button.text = "تفاعل مع المحل"
    _nearby_button.custom_minimum_size = Vector2(190, 46)
    _style_button(_nearby_button, true)
    _nearby_button.anchor_left = 1.0
    _nearby_button.anchor_top = 1.0
    _nearby_button.anchor_right = 1.0
    _nearby_button.anchor_bottom = 1.0
    _nearby_button.offset_left = -198
    _nearby_button.offset_top = -120
    _nearby_button.offset_right = -18
    _nearby_button.offset_bottom = -76
    _nearby_button.visible = false
    _nearby_button.pressed.connect(_open_nearby_store)
    add_child(_nearby_button)

    _panel = PanelContainer.new()
    _panel.visible = false
    _panel.anchor_left = 0.5
    _panel.anchor_top = 0.5
    _panel.anchor_right = 0.5
    _panel.anchor_bottom = 0.5
    var viewport_size := get_viewport().get_visible_rect().size
    var panel_width := minf(460.0, maxf(280.0, viewport_size.x - 20.0))
    var panel_height := minf(560.0, maxf(280.0, viewport_size.y - 24.0))
    _panel.offset_left = -panel_width * 0.5
    _panel.offset_top = -panel_height * 0.5
    _panel.offset_right = panel_width * 0.5
    _panel.offset_bottom = panel_height * 0.5
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#0F141E")
    style.border_color = Color("#D4AF37")
    style.set_border_width_all(1)
    style.set_corner_radius_all(14)
    style.content_margin_left = 12
    style.content_margin_right = 12
    style.content_margin_top = 10
    style.content_margin_bottom = 10
    _panel.add_theme_stylebox_override("panel", style)
    add_child(_panel)

    var root := VBoxContainer.new()
    root.layout_direction = Control.LAYOUT_DIRECTION_RTL
    root.add_theme_constant_override("separation", 9)
    _panel.add_child(root)
    var header := HBoxContainer.new()
    root.add_child(header)
    var title := Label.new()
    title.text = "إدارة المتاجر والأعمال"
    title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_label(title, Color("#F6EBD3"), 19)
    header.add_child(title)
    var close := Button.new()
    close.text = "×"
    close.custom_minimum_size = Vector2(40, 40)
    _style_button(close)
    close.pressed.connect(func(): _panel.visible = false)
    header.add_child(close)

    _status = Label.new()
    _status.text = "اتصل بالخادم لعرض المتاجر."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _style_label(_status, Color("#C6D0DD"), 12)
    root.add_child(_status)

    var actions := HBoxContainer.new()
    root.add_child(actions)
    var refresh := Button.new()
    refresh.text = "تحديث المتاجر"
    refresh.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    refresh.pressed.connect(_refresh)
    actions.add_child(refresh)
    var report := Button.new()
    report.text = "تقرير المبيعات"
    report.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _style_button(refresh, true)
    _style_button(report)
    report.pressed.connect(_fetch_sales)
    actions.add_child(report)

    _business_select = OptionButton.new()
    _business_select.item_selected.connect(_on_business_selected)
    _style_button(_business_select)
    root.add_child(_business_select)

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    root.add_child(scroll)
    _products_box = VBoxContainer.new()
    _products_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _products_box.add_theme_constant_override("separation", 9)
    scroll.add_child(_products_box)
    _sales_label = Label.new()
    _sales_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _style_label(_sales_label, Color("#D4AF37"), 12)
    root.add_child(_sales_label)

func configure(player: Node3D) -> void:
    _player = player


func set_store_interior_context(interior_id: String, business_id: int, floor_index: int) -> void:
    _active_store_interior_id = interior_id
    _active_store_business_id = business_id
    _active_store_floor = floor_index
    if is_instance_valid(_products_box):
        _render_products()


func _is_customer_store_active(business_id: int) -> bool:
    return (
        business_id > 0
        and _active_store_business_id == business_id
        and _active_store_interior_id == "business:%d" % business_id
        and _active_store_floor == 0
    )

func _process(delta: float) -> void:
    _proximity_elapsed += delta
    if _proximity_elapsed < 0.2 or not is_instance_valid(_player):
        return
    _proximity_elapsed = 0.0
    var closest_distance := 7.5
    var closest_store: Node3D
    for node in get_tree().get_nodes_in_group("business_storefront"):
        if not node is Node3D:
            continue
        var store := node as Node3D
        var entrance := store.global_position + Vector3(0, 0, 4.5)
        var distance := _player.global_position.distance_to(entrance)
        if distance < closest_distance:
            closest_distance = distance
            closest_store = store
    if is_instance_valid(closest_store):
        _nearby_location_key = str(closest_store.get_meta("business_location_key", ""))
        _nearby_button.text = "تفاعل: " + str(closest_store.get_meta("store_name", "المحل"))
        _nearby_button.visible = true
    else:
        _nearby_location_key = ""
        _nearby_button.visible = false

func _open_nearby_store() -> void:
    if _nearby_location_key.is_empty():
        return
    _filter_location_key = _nearby_location_key
    _panel.visible = true
    _status.text = "جارٍ التحقق من ملكية ومخزون هذا المحل..."
    _refresh()

func _enter_filtered_storefront() -> void:
    if _pending_storefront_enter:
        return
    var target_id := 0
    for business in _businesses:
        if not _is_visible_business(business):
            continue
        target_id = int(business.get("id", 0))
        break
    if target_id <= 0:
        return
    var result: Error = ApiClient.enter_v291_business(target_id)
    if result == OK:
        _pending_storefront_enter = true
        _busy = true
        _status.text = "جارٍ فتح نسخة المتجر المشتركة والتحقق من المدخل..."
    else:
        _status.text = "تعذر إرسال طلب دخول المتجر: " + error_string(result)

func _enter_staff_area(business_id: int) -> void:
    if _busy or business_id <= 0:
        return
    var result: Error = ApiClient.enter_v291_business_staff_area(business_id)
    if result == OK:
        _busy = true
        _status.text = "جارٍ التحقق من صلاحية الموظفين..."
    else:
        _status.text = "تعذر إرسال طلب منطقة الموظفين: " + error_string(result)

func _return_customer_area(business_id: int) -> void:
    if _busy or business_id <= 0:
        return
    var result: Error = ApiClient.return_v291_business_customer_area(business_id)
    if result == OK:
        _busy = true
        _status.text = "جارٍ اعتماد العودة إلى صالة الزبائن..."
    else:
        _status.text = "تعذر إرسال طلب العودة: " + error_string(result)

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _filter_location_key = ""
        if _businesses.is_empty():
            _refresh()
        else:
            _render_products()

func _refresh() -> void:
    if _busy:
        return
    _busy = true
    _status.text = "جارٍ تحميل المتاجر..."
    var result: Error = ApiClient.fetch_v53_public_businesses()
    if result != OK:
        _busy = false
        _status.text = "تعذر إرسال الطلب. تحقق من تسجيل الدخول والاتصال."

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "v53_public_businesses":
        if not success:
            _busy = false
            _status.text = "فشل تحميل المتاجر: " + str(payload.get("detail", "خطأ اتصال"))
            return
        _businesses.clear()
        var received: Variant = payload.get("businesses", [])
        if received is Array:
            for item in received:
                if item is Dictionary:
                    _businesses.append(item)
        _status.text = "المتاجر المسجلة: " + str(_businesses.size())
        ApiClient.fetch_v53_my_businesses()
    elif operation == "v53_my_businesses":
        if success:
            _owned.clear()
            _employment.clear()
            var owned_data: Variant = payload.get("owned", [])
            if owned_data is Array:
                for item in owned_data:
                    if item is Dictionary:
                        _owned[int(item.get("id", 0))] = item
            var employment_data: Variant = payload.get("employment", [])
            if employment_data is Array:
                for item in employment_data:
                    if item is Dictionary:
                        _employment[int(item.get("business_id", 0))] = str(item.get("status", ""))
            var locations_error: Error = ApiClient.fetch_v53_business_locations()
            if locations_error != OK:
                _busy = false
                _status.text = "تعذر طلب قائمة مواقع الاستثمار."
        else:
            _busy = false
            _status.text = "تعذر تحميل بيانات ملكيتك."
    elif operation == "v53_business_locations":
        _busy = false
        if not success:
            _status.text = "تعذر تحميل مواقع الاستثمار: " + str(payload.get("detail", ""))
            return
        _locations.clear()
        var received_locations: Variant = payload.get("locations", [])
        if received_locations is Array:
            for location in received_locations:
                if location is Dictionary:
                    _locations.append(location)
        _render_products()
        if not _filter_location_key.is_empty():
            _enter_filtered_storefront()
    elif operation == "v291_business_enter":
        _busy = false
        if success:
            _pending_storefront_enter = false
            var transition := payload.duplicate(true)
            transition["action"] = "enter"
            interior_transition_requested.emit(transition)
            _status.text = "تم الدخول إلى المتجر المشترك: " + str(payload.get("name_ar", "المتجر"))
            _render_products()
        else:
            _pending_storefront_enter = false
            _status.text = "تعذر دخول المتجر: " + str(payload.get("detail", "تحقق من قربك من المدخل"))
    elif operation == "v291_business_staff_area":
        _busy = false
        if success:
            var transition := payload.duplicate(true)
            transition["action"] = "staff_area"
            interior_transition_requested.emit(transition)
            _status.text = "تم فتح منطقة الموظفين للمالك والموظف النشط."
        else:
            _status.text = "منطقة الموظفين محمية: " + str(payload.get("detail", "ليس لديك صلاحية"))
    elif operation == "v291_business_customer_area":
        _busy = false
        if success:
            var transition := payload.duplicate(true)
            transition["action"] = "customer_area"
            interior_transition_requested.emit(transition)
            _status.text = "عدت إلى صالة الزبائن."
        else:
            _status.text = "تعذر العودة إلى صالة الزبائن: " + str(payload.get("detail", ""))
    elif operation == "v291_business_exit":
        _busy = false
        if success:
            var transition := payload.duplicate(true)
            transition["action"] = "exit"
            interior_transition_requested.emit(transition)
            _status.text = "تم الخروج إلى مدخل المتجر."
        else:
            _status.text = "تعذر الخروج من المتجر: " + str(payload.get("detail", "أعد المحاولة"))
    elif operation in ["v53_business_purchase", "v53_business_restock", "v53_business_buy"]:
        _busy = false
        if success:
            _status.text = "تم تنفيذ العملية بنجاح. جارٍ تحديث بيانات المحل."
            _sales_label.text = ""
            _refresh()
        else:
            _status.text = "لم تتم العملية: " + str(payload.get("detail", "يرجى المحاولة لاحقاً"))
    elif operation == "v53_business_sales":
        _busy = false
        if not success:
            _sales_label.text = "تعذر عرض التقرير: " + str(payload.get("detail", ""))
            return
        var sales: Variant = payload.get("sales", [])
        var total := 0
        var lines: PackedStringArray = []
        if sales is Array:
            for sale in sales:
                if not sale is Dictionary:
                    continue
                var amount := int(sale.get("total", 0))
                total += amount
                var product_key := str(sale.get("product_key", "منتج"))
                var quantity := int(sale.get("quantity", 0))
                var unit_price := int(sale.get("unit_price", 0))
                lines.append("%s × %d  |  %d للوحدة  |  الإجمالي %d" % [
                    product_key, quantity, unit_price, amount
                ])
        var count: int = sales.size() if sales is Array else 0
        _sales_label.text = "تقرير آخر %d عملية  |  إجمالي المبيعات: %d" % [count, total]
        if not lines.is_empty():
            _sales_label.text += "\n" + "\n".join(lines)

func _is_visible_business(business: Dictionary) -> bool:
    if _filter_location_key.is_empty():
        return true
    var location: Variant = business.get("location", {})
    return location is Dictionary and str(location.get("key", "")) == _filter_location_key

func _find_filtered_location() -> Dictionary:
    for location in _locations:
        if str(location.get("location_key", "")) == _filter_location_key:
            return location
    return {}

func _render_products() -> void:
    for child in _products_box.get_children():
        child.queue_free()
    _business_select.clear()
    var visible_count := 0
    var owner_index := 0
    _selected_business_id = 0
    for business in _businesses:
        if not _is_visible_business(business):
            continue
        visible_count += 1
        if bool(business.get("is_owner", false)):
            _business_select.add_item(str(business.get("name_ar", "متجري")))
            _business_select.set_item_metadata(_business_select.item_count - 1, int(business.get("id", 0)))
            if _selected_business_id == 0:
                _selected_business_id = int(business.get("id", 0))
                owner_index = _business_select.item_count - 1
    if _business_select.item_count > 0:
        _business_select.select(owner_index)
    else:
        _selected_business_id = 0
        _business_select.add_item("لا يوجد متجر مملوك لعرض التقرير")
        _business_select.set_item_disabled(0, true)
    if visible_count == 0:
        var empty := Label.new()
        if _filter_location_key.is_empty():
            empty.text = "لا توجد متاجر مسجلة حالياً."
            _products_box.add_child(empty)
            return
        var vacant_location := _find_filtered_location()
        if vacant_location.is_empty():
            empty.text = "تعذر العثور على بيانات هذا الموقع."
            _products_box.add_child(empty)
            return
        empty.text = str(vacant_location.get("name_ar", "موقع تجاري")) + "\nسعر الرخصة: " + str(vacant_location.get("price", 0))
        _products_box.add_child(empty)
        if bool(vacant_location.get("occupied", false)):
            var occupied_label := Label.new()
            occupied_label.text = "هذا المحل مملوك للاعب آخر."
            _products_box.add_child(occupied_label)
        else:
            var buy_location := Button.new()
            buy_location.text = "شراء هذا المحل وبدء النشاط"
            buy_location.disabled = _busy
            _style_button(buy_location, true)
            buy_location.pressed.connect(_buy_location.bind(str(vacant_location.get("business_key", "")), _filter_location_key))
            _products_box.add_child(buy_location)
        return
    for business in _businesses:
        if not _is_visible_business(business):
            continue
        var business_id := int(business.get("id", 0))
        var owner := bool(business.get("is_owner", false))
        var owned_data: Dictionary = _owned.get(business_id, {})
        var business_location: Dictionary = business.get("location", {})
        var heading := Label.new()
        heading.text = str(business.get("name_ar", "متجر")) + "  •  " + str(business_location.get("name_ar", "موقع غير محدد")) + ("  •  شركتك" if owner else "")
        _style_label(heading, Color("#F0DCA8"), 15)
        _products_box.add_child(heading)
        if owner:
            var balance := Label.new()
            balance.text = "رصيد الشركة: " + str(owned_data.get("balance", 0))
            _style_label(balance, Color("#8ED5B1"), 13)
            _products_box.add_child(balance)
        var employment_status := str(_employment.get(business_id, ""))
        if owner or employment_status == "active":
            var staff_area := Button.new()
            staff_area.text = "دخول منطقة الموظفين والصيانة"
            staff_area.disabled = _busy
            _style_button(staff_area)
            staff_area.pressed.connect(_enter_staff_area.bind(business_id))
            _products_box.add_child(staff_area)
            var customer_area := Button.new()
            customer_area.text = "العودة إلى صالة الزبائن"
            customer_area.disabled = _busy
            _style_button(customer_area)
            customer_area.pressed.connect(_return_customer_area.bind(business_id))
            _products_box.add_child(customer_area)
        var products: Variant = business.get("products", [])
        if products is Array:
            for product in products:
                if product is Dictionary:
                    _add_product_row(business_id, owner, product)
        var divider := HSeparator.new()
        _products_box.add_child(divider)

func _buy_location(business_key: String, location_key: String) -> void:
    if _busy:
        return
    var result: Error = ApiClient.buy_v53_business(business_key, location_key)
    if result == OK:
        _busy = true
        _status.text = "جارٍ إتمام شراء المحل من رصيد البنك..."
    else:
        _status.text = "تعذر إرسال طلب شراء المحل: " + error_string(result)

func _add_product_row(business_id: int, owner: bool, product: Dictionary) -> void:
    var row := HBoxContainer.new()
    _products_box.add_child(row)
    var info := Label.new()
    info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    info.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    info.text = "%s  |  السعر %d  |  المخزون %d" % [
        str(product.get("name_ar", product.get("product_key", ""))),
        int(product.get("unit_price", 0)), int(product.get("quantity", 0))
    ]
    _style_label(info, Color("#D3DCE8"), 12)
    row.add_child(info)
    if owner:
        var restock := Button.new()
        restock.text = "توريد 5"
        restock.disabled = _busy
        _style_button(restock)
        restock.pressed.connect(_restock.bind(business_id, str(product.get("product_key", ""))))
        row.add_child(restock)
    else:
        var buy := Button.new()
        buy.text = "شراء"
        var customer_floor_active := _is_customer_store_active(business_id)
        buy.disabled = _busy or int(product.get("quantity", 0)) < 1 or not customer_floor_active
        buy.tooltip_text = "" if customer_floor_active else "ادخل صالة الزبائن لهذا المتجر لإتمام الشراء"
        _style_button(buy, true)
        buy.pressed.connect(_purchase.bind(business_id, str(product.get("product_key", ""))))
        row.add_child(buy)

func _restock(business_id: int, product_key: String) -> void:
    if _busy:
        return
    var result: Error = ApiClient.v53_business_restock(business_id, product_key, 5)
    if result == OK:
        _busy = true
    else:
        _status.text = "تعذر إرسال طلب التوريد."

func _purchase(business_id: int, product_key: String) -> void:
    if not _is_customer_store_active(business_id):
        _status.text = "يجب أن تكون داخل صالة الزبائن لهذا المتجر لإتمام الشراء."
        return
    if _busy:
        return
    var result: Error = ApiClient.v53_business_purchase(business_id, product_key, 1)
    if result == OK:
        _busy = true
    else:
        _status.text = "تعذر إرسال طلب الشراء."
func _on_business_selected(index: int) -> void:
    if index >= 0 and index < _business_select.item_count:
        _selected_business_id = int(_business_select.get_item_metadata(index))

func _fetch_sales() -> void:
    if _selected_business_id <= 0:
        _sales_label.text = "تقرير المبيعات متاح لصاحب المتجر فقط."
        return
    if _busy:
        return
    var result: Error = ApiClient.v53_business_sales(_selected_business_id, 50)
    if result == OK:
        _busy = true
    else:
        _sales_label.text = "تعذر إرسال طلب التقرير."
