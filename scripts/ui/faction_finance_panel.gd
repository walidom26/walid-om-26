extends Window
## Luxury dark-glass faction finance console. All balances and permissions come from the server.

const BG := Color("#0F141E")
const PANEL := Color("#172131")
const PANEL_ALT := Color("#1C293A")
const GOLD := Color("#D4AF37")
const MUTED := Color("#AAB6C5")
const WHITE := Color("#F4F6FA")
const GREEN := Color("#58C995")
const RED := Color("#E87979")

var balance_label: Label
var pending_label: Label
var payroll_label: Label
var payroll_count_label: Label
var fleet_expense_label: Label
var fleet_telemetry_label: Label
var status_label: Label
var stock_list: VBoxContainer
var request_list: VBoxContainer
var ledger_list: VBoxContainer
var fleet_history_list: VBoxContainer
var contract_list: VBoxContainer
var item_select: OptionButton
var quantity_input: SpinBox
var price_input: SpinBox
var reason_input: LineEdit
var procurement_form_card: PanelContainer
var procurement_submit_button: Button
var stock_issue_enabled := false
var decision_reason := "مراجعة طلب شراء وفق ميزانية الفصيل"
var procurement_idempotency_key := ""
var stock_issue_keys: Dictionary = {}

func _ready() -> void:
    title = "WISE CITY • الإدارة المالية للفصيل"
    size = Vector2i(720, 760)
    min_size = Vector2i(560, 600)
    _build_ui()
    _show_section("stock")
    if not ApiClient.request_finished.is_connected(_on_api_result):
        ApiClient.request_finished.connect(_on_api_result)
    tree_exiting.connect(_disconnect_api)
    _refresh_all()

func _disconnect_api() -> void:
    if is_instance_valid(ApiClient) and ApiClient.request_finished.is_connected(_on_api_result):
        ApiClient.request_finished.disconnect(_on_api_result)

func _panel_style(color: Color = PANEL) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = color
    style.border_color = Color("#35445A")
    style.set_border_width_all(1)
    style.set_corner_radius_all(12)
    style.content_margin_left = 12
    style.content_margin_right = 12
    style.content_margin_top = 10
    style.content_margin_bottom = 10
    return style

func _label(value: String, color: Color = WHITE, font_size: int = 14) -> Label:
    var label := Label.new()
    label.text = value
    label.add_theme_color_override("font_color", color)
    label.add_theme_font_size_override("font_size", font_size)
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    return label

func _button(value: String, callback: Callable, primary: bool = false) -> Button:
    var button := Button.new()
    button.text = value
    button.custom_minimum_size.y = 42
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.add_theme_color_override("font_color", WHITE)
    var normal := _panel_style(GOLD.darkened(0.72) if primary else PANEL_ALT)
    normal.border_color = GOLD if primary else Color("#35445A")
    button.add_theme_stylebox_override("normal", normal)
    var hover := _panel_style(Color("#27364A"))
    hover.border_color = GOLD
    button.add_theme_stylebox_override("hover", hover)
    button.pressed.connect(callback)
    return button

func _build_ui() -> void:
    var root := PanelContainer.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.add_theme_stylebox_override("panel", _panel_style(BG))
    add_child(root)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 14)
    margin.add_theme_constant_override("margin_right", 14)
    margin.add_theme_constant_override("margin_top", 14)
    margin.add_theme_constant_override("margin_bottom", 14)
    root.add_child(margin)
    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 10)
    margin.add_child(body)

    var header := PanelContainer.new()
    header.add_theme_stylebox_override("panel", _panel_style(PANEL))
    body.add_child(header)
    var header_row := HBoxContainer.new()
    header.add_child(header_row)
    var heading := _label("WISE CITY RP\nمركز الخزينة والمستودعات", GOLD, 19)
    heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    header_row.add_child(heading)
    header_row.add_child(_button("تحديث", _refresh_all, true))

    var metrics := HBoxContainer.new()
    body.add_child(metrics)
    var balance_card := PanelContainer.new()
    balance_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    balance_card.add_theme_stylebox_override("panel", _panel_style(PANEL_ALT))
    metrics.add_child(balance_card)
    var balance_box := VBoxContainer.new()
    balance_card.add_child(balance_box)
    balance_box.add_child(_label("رصيد الخزينة", MUTED, 12))
    balance_label = _label("— $", GOLD, 23)
    balance_box.add_child(balance_label)
    var pending_card := PanelContainer.new()
    pending_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    pending_card.add_theme_stylebox_override("panel", _panel_style(PANEL_ALT))
    metrics.add_child(pending_card)
    var pending_box := VBoxContainer.new()
    pending_card.add_child(pending_box)
    pending_box.add_child(_label("طلبات قيد المراجعة", MUTED, 12))
    pending_label = _label("—", WHITE, 23)
    pending_box.add_child(pending_label)
    var payroll_card := PanelContainer.new()
    payroll_card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    payroll_card.add_theme_stylebox_override("panel", _panel_style(PANEL_ALT))
    metrics.add_child(payroll_card)
    var payroll_box := VBoxContainer.new()
    payroll_card.add_child(payroll_box)
    payroll_box.add_child(_label("رواتب آخر 30 يوماً", MUTED, 12))
    payroll_label = _label("— $", GOLD, 23)
    payroll_box.add_child(payroll_label)
    payroll_count_label = _label("— دفعة", MUTED, 11)
    payroll_box.add_child(payroll_count_label)
    fleet_expense_label = _label("تشغيل الأسطول: — $ • 0 عملية", MUTED, 11)
    payroll_box.add_child(fleet_expense_label)
    fleet_telemetry_label = _label("حالة المركبة: بانتظار بيانات القيادة الخادمية", MUTED, 11)
    payroll_box.add_child(fleet_telemetry_label)

    var tabs := HBoxContainer.new()
    body.add_child(tabs)
    tabs.add_child(_button("المستودع", func(): _show_section("stock")))
    tabs.add_child(_button("المشتريات", func(): _show_section("requests")))
    tabs.add_child(_button("عقود التوريد", func(): _show_section("contracts")))
    tabs.add_child(_button("السجل المالي", func(): _show_section("ledger")))
    tabs.add_child(_button("سجل الأسطول", func(): _show_section("fleet")))

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    body.add_child(scroll)
    var content := VBoxContainer.new()
    content.name = "FinanceContent"
    content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    content.add_theme_constant_override("separation", 10)
    scroll.add_child(content)

    content.add_child(_section_title("المخزون المتاح"))
    stock_list = VBoxContainer.new()
    stock_list.add_theme_constant_override("separation", 6)
    content.add_child(stock_list)

    content.add_child(HSeparator.new())
    content.add_child(_section_title("طلب توريد جديد"))
    procurement_form_card = PanelContainer.new()
    procurement_form_card.add_theme_stylebox_override("panel", _panel_style(PANEL))
    content.add_child(procurement_form_card)
    var form := VBoxContainer.new()
    form.add_theme_constant_override("separation", 7)
    procurement_form_card.add_child(form)
    item_select = OptionButton.new()
    for entry in [
        ["حقيبة إسعاف", "medical_kit"], ["ضماد طبي", "bandage"],
        ["أدوية", "medicine"], ["بطارية لاسلكي", "radio_battery"],
        ["مستلزمات الزي", "uniform_kit"], ["عدة صيانة مركبة", "vehicle_repair_kit"],
        ["مستلزمات تدريب", "training_supply"]
    ]:
        item_select.add_item(str(entry[0]))
        item_select.set_item_metadata(item_select.item_count - 1, str(entry[1]))
    form.add_child(_field_label("الصنف"))
    form.add_child(item_select)
    var numbers := HBoxContainer.new()
    form.add_child(numbers)
    quantity_input = SpinBox.new()
    quantity_input.min_value = 1
    quantity_input.max_value = 100
    quantity_input.value = 1
    quantity_input.prefix = "الكمية "
    quantity_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    numbers.add_child(quantity_input)
    price_input = SpinBox.new()
    price_input.min_value = 1
    price_input.max_value = 5000000
    price_input.step = 100
    price_input.value = 1000
    price_input.prefix = "سعر الوحدة $ "
    price_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    numbers.add_child(price_input)
    reason_input = LineEdit.new()
    reason_input.placeholder_text = "سبب التوريد والحاجة التشغيلية (8 أحرف على الأقل)"
    form.add_child(reason_input)
    procurement_submit_button = _button("إرسال طلب التوريد للمراجعة", _submit_procurement, true)
    form.add_child(procurement_submit_button)

    content.add_child(HSeparator.new())
    content.add_child(_section_title("طلبات الشراء"))
    request_list = VBoxContainer.new()
    request_list.add_theme_constant_override("separation", 7)
    content.add_child(request_list)

    content.add_child(HSeparator.new())
    content.add_child(_section_title("عقود التوريد"))
    contract_list = VBoxContainer.new()
    contract_list.add_theme_constant_override("separation", 7)
    content.add_child(contract_list)

    content.add_child(HSeparator.new())
    content.add_child(_section_title("آخر الحركات المالية"))
    ledger_list = VBoxContainer.new()
    ledger_list.add_theme_constant_override("separation", 5)
    content.add_child(ledger_list)

    content.add_child(HSeparator.new())
    content.add_child(_section_title("سجل تشغيل الأسطول • آخر 30 يوماً"))
    fleet_history_list = VBoxContainer.new()
    fleet_history_list.add_theme_constant_override("separation", 6)
    content.add_child(fleet_history_list)

    status_label = _label("يتم تحميل بيانات الخادم...", MUTED, 12)
    body.add_child(status_label)

func _section_title(value: String) -> Label:
    return _label(value, GOLD, 16)

func _field_label(value: String) -> Label:
    return _label(value, MUTED, 12)

func _show_section(section: String) -> void:
    var content := find_child("FinanceContent", true, false) as VBoxContainer
    if not is_instance_valid(content):
        return
    for child in content.get_children():
        if child == stock_list:
            child.visible = section == "stock"
        elif child == request_list:
            child.visible = section == "requests"
        elif child == ledger_list:
            child.visible = section == "ledger"
        elif child == contract_list:
            child.visible = section == "contracts"
        elif child == fleet_history_list:
            child.visible = section == "fleet"
        elif child is PanelContainer:
            child.visible = section == "requests"
        elif child is Label:
            child.visible = (child.text == "المخزون المتاح" and section == "stock") or (child.text == "طلب توريد جديد" and section == "requests") or (child.text == "طلبات الشراء" and section == "requests") or (child.text == "عقود التوريد" and section == "contracts") or (child.text == "آخر الحركات المالية" and section == "ledger") or (child.text == "سجل تشغيل الأسطول • آخر 30 يوماً" and section == "fleet")
        else:
            child.visible = true

func _decide_request(request_id: int, decision: String) -> void:
    var err := ApiClient.decide_v99_procurement(request_id, decision, decision_reason)
    if err != OK:
        status_label.text = "تعذر إرسال القرار: " + str(err)

func _refresh_all() -> void:
    status_label.text = "جارٍ تحديث الرصيد والمخزون والطلبات والسجل من الخادم..."
    ApiClient.fetch_v99_faction_finance()
    ApiClient.fetch_v99_procurement_requests()
    ApiClient.fetch_v99_faction_finance_ledger(20)
    ApiClient.fetch_v99_faction_fleet_history(50)
    ApiClient.v100_faction_fleet_state()
    ApiClient.fetch_v99_business_contracts()

func _submit_procurement() -> void:
    var reason := reason_input.text.strip_edges()
    if reason.length() < 8:
        status_label.text = "اكتب سبب التوريد بوضوح قبل الإرسال."
        return
    var item_key := str(item_select.get_item_metadata(item_select.selected))
    if procurement_idempotency_key.is_empty():
        procurement_idempotency_key = Crypto.new().generate_random_bytes(24).hex_encode()
    var err := ApiClient.create_v99_procurement(item_key, int(quantity_input.value), int(price_input.value), reason, procurement_idempotency_key)
    if err != OK:
        status_label.text = "تعذر إرسال الطلب: " + str(err)
    else:
        status_label.text = "أُرسل الطلب للتحقق؛ لا تعِد الضغط حتى يصل تأكيد الخادم."

func _on_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if not operation.begins_with("v99_") and not operation.begins_with("v100_"):
        return
    if not success:
        status_label.text = "رفض الخادم العملية: " + str(payload.get("detail", "خطأ غير معروف"))
        return
    match operation:
        "v100_fleet_state":
            var state: Variant = payload.get("state")
            if not bool(payload.get("active", false)):
                fleet_telemetry_label.text = "حالة المركبة: لا توجد إعارة فصيل نشطة."
            elif not (state is Dictionary):
                fleet_telemetry_label.text = "حالة المركبة: تم استلامها؛ لم تصل عينة قيادة بعد."
            else:
                var position: Dictionary = state.get("position", {})
                fleet_telemetry_label.text = "وقود %.1f%% • صحة %d/1000 • مسافة %.0f م • سرعة %.1f م/ث" % [float(state.get("fuel_percent", 100.0)), int(state.get("health", 1000)), float(state.get("odometer_m", 0.0)), float(state.get("speed", 0.0))]
        "v100_fleet_telemetry", "v100_fleet_collision":
            ApiClient.v100_faction_fleet_state()
            status_label.text = "تم تحديث قياسات الأسطول من الخادم."
        "v99_finance_overview":
            balance_label.text = "%s $" % _format_money(int(payload.get("balance", 0)))
            payroll_label.text = "%s $" % _format_money(int(payload.get("payroll_expense_30d", 0)))
            payroll_count_label.text = "%s دفعة راتب" % str(payload.get("payroll_payments_30d", 0))
            fleet_expense_label.text = "تشغيل الأسطول: %s $ • %s عملية" % [_format_money(int(payload.get("fleet_expense_30d", 0))), str(payload.get("fleet_service_events_30d", 0))]
            procurement_submit_button.disabled = not bool(payload.get("can_request", false))
            stock_issue_enabled = bool(payload.get("can_issue", false))
            var stock: Array = payload.get("inventory", [])
            _render_stock(stock)
        "v99_procurement_list":
            var requests: Array = payload.get("requests", [])
            var can_decide := bool(payload.get("can_decide", false))
            _render_requests(requests, can_decide)
            var pending := 0
            for entry in requests:
                if str(entry.get("status", "")) == "pending":
                    pending += 1
            pending_label.text = str(pending)
        "v99_finance_ledger":
            _render_ledger(payload.get("entries", []))
        "v99_fleet_history":
            _render_fleet_history(payload.get("events", []), str(payload.get("scope", "personal")))
        "v99_business_contract_list":
            _render_business_contracts(payload.get("contracts", []), bool(payload.get("can_decide", false)))
        "v99_business_contract_decide", "v99_business_contract_confirm":
            status_label.text = "تم تأكيد مرحلة العقد من الخادم. جارٍ تحديث العقود والخزينة..."
            _refresh_all()
        "v99_procurement_create":
            procurement_idempotency_key = ""
            reason_input.clear()
            status_label.text = "أكد الخادم تسجيل طلب التوريد. جارٍ تحديث البيانات..."
            _refresh_all()
        "v99_procurement_decide":
            status_label.text = "أكد الخادم قرار الطلب. جارٍ تحديث البيانات..."
            _refresh_all()
        "v99_stock_issue":
            stock_issue_keys.clear()
            status_label.text = "تم الصرف وإضافة %s إلى حقيبتك. جارٍ تحديث المستودع..." % str(payload.get("issued", 0))
            _refresh_all()
    if operation in ["v99_finance_overview", "v99_procurement_list", "v99_finance_ledger", "v99_fleet_history"]:
        status_label.text = "البيانات محدثة من الخادم • لا تُعرض أرصدة محلية تقديرية."


func _render_fleet_history(entries: Array, scope: String) -> void:
    for child in fleet_history_list.get_children():
        child.queue_free()
    fleet_history_list.add_child(_label(
        "نطاق السجل: " + ("كامل الفصيل • صلاحية إشراف" if scope == "faction" else "نشاطك الشخصي"),
        MUTED, 12
    ))
    if entries.is_empty():
        fleet_history_list.add_child(_label("لا توجد حركات أسطول مسجلة خلال آخر 30 يوماً.", MUTED))
        return
    for entry in entries:
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _panel_style(PANEL_ALT))
        fleet_history_list.add_child(card)
        var box := VBoxContainer.new()
        box.add_theme_constant_override("separation", 3)
        card.add_child(box)
        var event_key := str(entry.get("event", ""))
        var event_name := "إخراج مركبة" if event_key == "vehicle.dispatch" else ("إرجاع مركبة" if event_key == "vehicle.return" else ("تعبئة وقود" if event_key == "fleet_refuel" else "صيانة مركبة"))
        var vehicle_name := str(entry.get("vehicle", "—"))
        box.add_child(_label("%s • %s" % [event_name, vehicle_name], GOLD, 14))
        var driver := str(entry.get("driver", ""))
        var detail := "السائق: %s • رقم الحساب: %s" % [driver if not driver.is_empty() else "عضو الفصيل", str(entry.get("account_id", 0))]
        var amount := int(entry.get("amount", 0))
        if amount > 0:
            detail += " • التكلفة: %s $" % _format_money(amount)
        box.add_child(_label(detail, WHITE, 12))
        var reason := str(entry.get("reason", ""))
        if not reason.is_empty():
            box.add_child(_label("السبب: " + reason, MUTED, 11))
        box.add_child(_label(str(entry.get("created_at", "")), MUTED, 10))

func _render_stock(entries: Array) -> void:
    for child in stock_list.get_children():
        child.queue_free()
    if entries.is_empty():
        stock_list.add_child(_label("المستودع فارغ حالياً. ارفع طلب توريد معتمداً لإضافة المخزون.", MUTED))
        return
    for entry in entries:
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _panel_style(PANEL_ALT))
        stock_list.add_child(card)
        var row := HBoxContainer.new()
        card.add_child(row)
        var info := _label("%s\nالكمية: %s" % [str(entry.get("name_ar", entry.get("item_key", "صنف"))), str(entry.get("quantity", 0))], WHITE, 14)
        info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(info)
        var issue := Button.new()
        issue.text = "صرف 1"
        issue.pressed.connect(func():
            var item_key := str(entry.get("item_key", ""))
            if not stock_issue_keys.has(item_key):
                stock_issue_keys[item_key] = Crypto.new().generate_random_bytes(24).hex_encode()
            var err := ApiClient.issue_v99_faction_stock(item_key, 1, "صرف مستودع معتمد", str(stock_issue_keys[item_key]))
            if err != OK:
                status_label.text = "تعذر طلب الصرف: " + str(err)
            else:
                status_label.text = "أُرسل طلب الصرف؛ ننتظر تأكيد الخادم."
        )
        issue.disabled = not stock_issue_enabled
        row.add_child(issue)

func _render_requests(entries: Array, can_decide: bool) -> void:
    for child in request_list.get_children():
        child.queue_free()
    if entries.is_empty():
        request_list.add_child(_label("لا توجد طلبات توريد مسجلة.", MUTED))
        return
    for entry in entries:
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _panel_style(PANEL))
        request_list.add_child(card)
        var box := VBoxContainer.new()
        card.add_child(box)
        box.add_child(_label("#%s • %s × %s • %s $" % [
            str(entry.get("id", "—")), str(entry.get("item_key", "")),
            str(entry.get("quantity", 0)), _format_money(int(entry.get("total_price", 0)))
        ], WHITE, 13))
        box.add_child(_label("الحالة: %s • السبب: %s" % [
            str(entry.get("status", "")), str(entry.get("reason", ""))
        ], MUTED, 12))
        if can_decide and str(entry.get("status", "")) == "pending":
            var actions := HBoxContainer.new()
            box.add_child(actions)
            var request_id := int(entry.get("id", 0))
            actions.add_child(_button("اعتماد", _decide_request.bind(request_id, "approve"), true))
            actions.add_child(_button("رفض", _decide_request.bind(request_id, "reject")))

func _decide_business_contract(contract_id: int, decision: String) -> void:
    var err := ApiClient.decide_v99_business_contract(contract_id, decision,
        "مراجعة العرض والميزانية ومتطلبات التوريد")
    if err != OK:
        status_label.text = "تعذر إرسال قرار العقد: " + str(err)

func _confirm_business_contract(contract_id: int) -> void:
    var err := ApiClient.confirm_v99_business_contract_delivery(contract_id)
    if err != OK:
        status_label.text = "تعذر تأكيد الاستلام: " + str(err)

func _render_business_contracts(entries: Array, can_decide: bool) -> void:
    for child in contract_list.get_children():
        child.queue_free()
    if entries.is_empty():
        contract_list.add_child(_label("لا توجد عروض توريد للفصيل حالياً.", MUTED))
        return
    for entry in entries:
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _panel_style(PANEL))
        contract_list.add_child(card)
        var box := VBoxContainer.new()
        card.add_child(box)
        box.add_child(_label("#%s • %s • %s $" % [
            str(entry.get("id", "—")), str(entry.get("title", "عقد توريد")),
            _format_money(int(entry.get("amount", 0)))
        ], WHITE, 14))
        box.add_child(_label("الشركة #%s • الحالة: %s" % [
            str(entry.get("business_id", "—")), str(entry.get("status", ""))
        ], GOLD, 12))
        box.add_child(_label(str(entry.get("details", "")), MUTED, 12))
        var state := str(entry.get("status", ""))
        var contract_id := int(entry.get("id", 0))
        if can_decide and state == "pending":
            var actions := HBoxContainer.new()
            box.add_child(actions)
            actions.add_child(_button("اعتماد وحجز المبلغ", _decide_business_contract.bind(contract_id, "approve"), true))
            actions.add_child(_button("رفض العرض", _decide_business_contract.bind(contract_id, "reject")))
        elif can_decide and state == "delivered":
            box.add_child(_button("تأكيد الاستلام وصرف المبلغ", _confirm_business_contract.bind(contract_id), true))

func _render_ledger(entries: Array) -> void:
    for child in ledger_list.get_children():
        child.queue_free()
    if entries.is_empty():
        ledger_list.add_child(_label("لا توجد حركات مالية بعد.", MUTED))
        return
    for entry in entries:
        var amount := int(entry.get("amount", 0))
        var color := GREEN if amount > 0 else (RED if amount < 0 else MUTED)
        ledger_list.add_child(_label("#%s • %s • %s%s $" % [
            str(entry.get("id", "—")), str(entry.get("event_key", "")),
            "+" if amount > 0 else "", _format_money(amount)
        ], color, 12))

func _format_money(value: int) -> String:
    var raw := str(abs(value))
    var parts := PackedStringArray()
    while raw.length() > 3:
        parts.push_front(raw.substr(raw.length() - 3, 3))
        raw = raw.substr(0, raw.length() - 3)
    parts.push_front(raw)
    return ("-" if value < 0 else "") + ",".join(parts)
