extends CanvasLayer
## V87: server-backed property ownership and guest-access management.
## The backend remains authoritative for purchases and access permissions.
signal property_selected(property_id: int)

var _panel: PanelContainer
var _status: Label
var _catalog_list: VBoxContainer
var _owned_list: VBoxContainer
var _access_list: VBoxContainer
var _guest_account: LineEdit
var _access_level: OptionButton
var _selected_property_id := 0
var _pending_operation := ""
var _catalog: Array = []
var _owned: Array = []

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
    toggle.text = "عقاراتي"
    toggle.position = Vector2(18, 318)
    toggle.custom_minimum_size = Vector2(142, 44)
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.position = Vector2(12, 70)
    _panel.size = Vector2(minf(520.0, maxf(300.0, get_viewport().get_visible_rect().size.x - 24.0)), minf(650.0, get_viewport().get_visible_rect().size.y - 90.0))
    _panel.visible = false
    root.add_child(_panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 6)
    _panel.add_child(body)

    var heading := Label.new()
    heading.text = "إدارة العقارات والمساكن"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 20)
    body.add_child(heading)

    _status = Label.new()
    _status.text = "اتصل بالخادم لعرض العقارات المتاحة وممتلكاتك."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_status)

    var refresh := Button.new()
    refresh.text = "تحديث العقارات والممتلكات"
    refresh.pressed.connect(_refresh_all)
    body.add_child(refresh)

    var catalog_title := Label.new()
    catalog_title.text = "العقارات المتاحة للشراء"
    catalog_title.add_theme_font_size_override("font_size", 16)
    body.add_child(catalog_title)
    var catalog_scroll := ScrollContainer.new()
    catalog_scroll.custom_minimum_size = Vector2(0, 125)
    catalog_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_child(catalog_scroll)
    _catalog_list = VBoxContainer.new()
    _catalog_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    catalog_scroll.add_child(_catalog_list)

    var owned_title := Label.new()
    owned_title.text = "ممتلكاتي"
    owned_title.add_theme_font_size_override("font_size", 16)
    body.add_child(owned_title)
    var owned_scroll := ScrollContainer.new()
    owned_scroll.custom_minimum_size = Vector2(0, 115)
    owned_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_child(owned_scroll)
    _owned_list = VBoxContainer.new()
    _owned_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    owned_scroll.add_child(_owned_list)

    var access_title := Label.new()
    access_title.text = "مفاتيح الدخول والصلاحيات"
    access_title.add_theme_font_size_override("font_size", 16)
    body.add_child(access_title)
    var guest_row := HBoxContainer.new()
    body.add_child(guest_row)
    _guest_account = LineEdit.new()
    _guest_account.placeholder_text = "رقم حساب اللاعب"
    _guest_account.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    _guest_account.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    guest_row.add_child(_guest_account)
    _access_level = OptionButton.new()
    _access_level.add_item("ضيف")
    _access_level.set_item_metadata(0, "guest")
    _access_level.add_item("مقيم")
    _access_level.set_item_metadata(1, "resident")
    guest_row.add_child(_access_level)

    var access_actions := HBoxContainer.new()
    body.add_child(access_actions)
    var grant := Button.new()
    grant.text = "منح صلاحية"
    grant.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    grant.pressed.connect(_grant_access)
    access_actions.add_child(grant)
    var refresh_access := Button.new()
    refresh_access.text = "تحديث المفاتيح"
    refresh_access.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    refresh_access.pressed.connect(_load_access)
    access_actions.add_child(refresh_access)

    var access_scroll := ScrollContainer.new()
    access_scroll.custom_minimum_size = Vector2(0, 100)
    access_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_child(access_scroll)
    _access_list = VBoxContainer.new()
    _access_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    access_scroll.add_child(_access_list)

    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): _panel.visible = false)
    body.add_child(close)

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _refresh_all()

func _refresh_all() -> void:
    if not _begin("property_catalog", "جارٍ تحميل قائمة العقارات..."):
        return
    var err := ApiClient.fetch_property_catalog()
    if err != OK:
        _finish("تعذر إرسال طلب قائمة العقارات.")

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

func _clear_list(container: VBoxContainer) -> void:
    for child in container.get_children():
        child.queue_free()

func _render_catalog() -> void:
    _clear_list(_catalog_list)
    var owned_keys: Dictionary = {}
    for property in _owned:
        if property is Dictionary:
            owned_keys[str(property.get("property_key", ""))] = true
    for item in _catalog:
        if not item is Dictionary:
            continue
        var property_id := str(item.get("id", ""))
        var row := HBoxContainer.new()
        _catalog_list.add_child(row)
        var details := Label.new()
        details.text = "%s — %s$" % [str(item.get("name", property_id)), _format_money(int(item.get("price", 0)))]
        details.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(details)
        var buy := Button.new()
        buy.text = "مملوك" if owned_keys.has(property_id) else "شراء"
        buy.disabled = owned_keys.has(property_id) or property_id.is_empty()
        buy.pressed.connect(func(): _buy(property_id))
        row.add_child(buy)
    if _catalog.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد عقارات متاحة حالياً."
        _catalog_list.add_child(empty)

func _render_owned() -> void:
    _clear_list(_owned_list)
    for item in _owned:
        if not item is Dictionary:
            continue
        var property_id := int(item.get("id", 0))
        var row := HBoxContainer.new()
        _owned_list.add_child(row)
        var details := Label.new()
        details.text = "%s | #%d" % [str(item.get("display_name", "عقار")), property_id]
        details.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(details)
        var manage := Button.new()
        manage.text = "إدارة"
        manage.disabled = property_id <= 0
        manage.pressed.connect(func(): _select_property(property_id))
        row.add_child(manage)
    if _owned.is_empty():
        var empty := Label.new()
        empty.text = "لا تملك عقاراً بعد. يمكنك شراء عقار من القائمة أعلاه."
        _owned_list.add_child(empty)

func _buy(property_key: String) -> void:
    if property_key.is_empty() or not _begin("property_buy", "جارٍ التحقق من الرصيد وشراء العقار من الخادم..."):
        return
    var err := ApiClient.buy_property(property_key)
    if err != OK:
        _finish("تعذر إرسال طلب الشراء.")

func _select_property(property_id: int) -> void:
    if property_id <= 0:
        return
    _selected_property_id = property_id
    property_selected.emit(property_id)
    _load_access()

func _load_access() -> void:
    if _selected_property_id <= 0:
        _status.text = "اختر أحد عقاراتك أولاً."
        return
    if not _begin("property_access_list", "جارٍ تحميل صلاحيات العقار..."):
        return
    var err := ApiClient.fetch_property_access(_selected_property_id)
    if err != OK:
        _finish("تعذر تحميل صلاحيات العقار.")

func _grant_access() -> void:
    var guest_id := int(_guest_account.text.strip_edges())
    if _selected_property_id <= 0 or guest_id <= 0:
        _status.text = "اختر عقاراً وأدخل رقم حساب صحيحاً."
        return
    var access_level := str(_access_level.get_item_metadata(_access_level.selected))
    if not _begin("property_access_grant", "جارٍ إرسال صلاحية الدخول إلى الخادم..."):
        return
    var err := ApiClient.grant_property_access(_selected_property_id, guest_id, access_level)
    if err != OK:
        _finish("تعذر إرسال صلاحية الدخول.")

func _revoke_access(guest_id: int) -> void:
    if _selected_property_id <= 0 or guest_id <= 0:
        return
    if not _begin("property_access_revoke", "جارٍ إلغاء مفتاح الدخول..."):
        return
    var err := ApiClient.revoke_property_access(_selected_property_id, guest_id)
    if err != OK:
        _finish("تعذر إلغاء صلاحية الدخول.")

func _render_access(rows: Array) -> void:
    _clear_list(_access_list)
    for entry in rows:
        if not entry is Dictionary:
            continue
        var guest_id := int(entry.get("account_id", 0))
        var row := HBoxContainer.new()
        _access_list.add_child(row)
        var details := Label.new()
        var level := "مقيم" if str(entry.get("access_level", "")) == "resident" else "ضيف"
        details.text = "الحساب #%d — %s" % [guest_id, level]
        details.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(details)
        var revoke := Button.new()
        revoke.text = "إلغاء"
        revoke.disabled = guest_id <= 0
        revoke.pressed.connect(func(): _revoke_access(guest_id))
        row.add_child(revoke)
    if rows.is_empty():
        var empty := Label.new()
        empty.text = "لم تمنح أي لاعب صلاحية دخول لهذا العقار."
        _access_list.add_child(empty)

func _format_money(amount: int) -> String:
    return str(maxi(0, amount))

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation != _pending_operation:
        return
    if not success:
        _finish("لم تكتمل العملية: " + str(payload.get("detail", "تحقق من الاتصال والصلاحيات.")))
        return
    match operation:
        "property_catalog":
            var catalog: Variant = payload
            _catalog = catalog if catalog is Array else payload.get("items", [])
            _pending_operation = "property_mine"
            _status.text = "جارٍ تحميل ممتلكاتك..."
            var err := ApiClient.fetch_my_properties()
            if err != OK:
                _finish("تعذر تحميل ممتلكاتك.")
        "property_mine":
            var rows: Variant = payload
            _owned = rows if rows is Array else payload.get("items", [])
            _render_catalog()
            _render_owned()
            _finish("تم تحديث العقارات وممتلكاتك من الخادم.")
        "property_buy":
            _finish("تم شراء العقار بنجاح وتأكيد الخصم من الخادم.")
            _refresh_all()
        "property_access_list":
            var access_rows: Variant = payload
            _render_access(access_rows if access_rows is Array else payload.get("items", []))
            _finish("تم تحديث مفاتيح الدخول للعقار #%d." % _selected_property_id)
        "property_access_grant":
            _pending_operation = "property_access_list"
            _status.text = "تم منح الصلاحية؛ جارٍ تحديث القائمة..."
            var grant_err := ApiClient.fetch_property_access(_selected_property_id)
            if grant_err != OK:
                _finish("تم إرسال الصلاحية لكن تعذر تحديث القائمة.")
        "property_access_revoke":
            _pending_operation = "property_access_list"
            _status.text = "تم إلغاء الصلاحية؛ جارٍ تحديث القائمة..."
            var revoke_err := ApiClient.fetch_property_access(_selected_property_id)
            if revoke_err != OK:
                _finish("تم إلغاء الصلاحية لكن تعذر تحديث القائمة.")
