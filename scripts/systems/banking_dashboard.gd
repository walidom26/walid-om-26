extends CanvasLayer
## V91: server-authoritative bank balances, cash/ATM movement, player transfers and ledger.

var _panel: PanelContainer
var _status: Label
var _balance: Label
var _ledger: VBoxContainer
var _move_amount: LineEdit
var _recipient_id: LineEdit
var _transfer_amount: LineEdit
var _transfer_memo: LineEdit
var _pending_move := false
var _pending_transfer := false
var _move_key := ""
var _move_signature := ""
var _transfer_key := ""
var _transfer_signature := ""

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
    toggle.text = "البنك"
    toggle.position = Vector2(18, 430)
    toggle.custom_minimum_size = Vector2(132, 42)
    toggle.pressed.connect(_toggle_panel)
    root.add_child(toggle)

    _panel = PanelContainer.new()
    _panel.position = Vector2(12, 68)
    var viewport := get_viewport().get_visible_rect().size
    _panel.size = Vector2(minf(430.0, maxf(296.0, viewport.x - 24.0)), minf(590.0, maxf(360.0, viewport.y - 84.0)))
    _panel.visible = false
    root.add_child(_panel)

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 5)
    _panel.add_child(body)

    var heading := Label.new()
    heading.text = "بنك وايز سيتي"
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    heading.add_theme_font_size_override("font_size", 18)
    body.add_child(heading)

    _balance = Label.new()
    _balance.text = "النقد: --  |  البنك: --"
    _balance.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _balance.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    body.add_child(_balance)

    var refresh := Button.new()
    refresh.text = "تحديث الرصيد وكشف الحساب"
    refresh.pressed.connect(_refresh)
    body.add_child(refresh)

    var move_title := Label.new()
    move_title.text = "الصراف الآلي"
    move_title.add_theme_font_size_override("font_size", 14)
    body.add_child(move_title)

    _move_amount = _line(body, "المبلغ للإيداع أو السحب", "500")
    var move_buttons := HBoxContainer.new()
    body.add_child(move_buttons)
    var deposit := Button.new()
    deposit.text = "إيداع نقدي"
    deposit.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    deposit.pressed.connect(_deposit)
    move_buttons.add_child(deposit)
    var withdraw := Button.new()
    withdraw.text = "سحب نقدي"
    withdraw.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    withdraw.pressed.connect(_withdraw)
    move_buttons.add_child(withdraw)

    var transfer_title := Label.new()
    transfer_title.text = "تحويل إلى لاعب على الخادم نفسه"
    transfer_title.add_theme_font_size_override("font_size", 14)
    body.add_child(transfer_title)
    _recipient_id = _line(body, "رقم حساب المستلم", "")
    _transfer_amount = _line(body, "مبلغ التحويل (حتى 50,000$)", "")
    _transfer_memo = _line(body, "سبب التحويل", "تحويل لاعب")
    var transfer := Button.new()
    transfer.text = "تأكيد التحويل البنكي"
    transfer.pressed.connect(_transfer)
    body.add_child(transfer)

    _status = Label.new()
    _status.text = "تتم مراجعة كل حركة مالية من الخادم."
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.add_theme_font_size_override("font_size", 10)
    body.add_child(_status)

    var ledger_title := Label.new()
    ledger_title.text = "آخر الحركات المالية"
    ledger_title.add_theme_font_size_override("font_size", 14)
    body.add_child(ledger_title)
    var scroll := ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(0, 120)
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    body.add_child(scroll)
    _ledger = VBoxContainer.new()
    _ledger.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(_ledger)

func _line(parent: VBoxContainer, placeholder_text: String, initial: String) -> LineEdit:
    var field := LineEdit.new()
    field.placeholder_text = placeholder_text
    field.text = initial
    field.clear_button_enabled = true
    field.custom_minimum_size = Vector2(0, 34)
    parent.add_child(field)
    return field

func open_dashboard() -> void:
    _panel.visible = true
    _refresh()

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        _refresh()

func _refresh() -> void:
    if not ApiClient.has_authenticated_session():
        _status.text = "سجّل الدخول واختر شخصية أولاً."
        return
    _status.text = "جارٍ تحميل الحساب وكشف الحركات..."
    ApiClient.fetch_v22_economy_account()
    ApiClient.fetch_v22_financial_ledger(30)

func _amount_from(field: LineEdit) -> int:
    var raw := field.text.strip_edges()
    if raw.is_empty() or not raw.is_valid_int():
        return 0
    return int(raw)

func _make_key(prefix: String) -> String:
    return prefix + "_" + str(Time.get_ticks_usec())

func _deposit() -> void:
    _move_cash("deposit")

func _withdraw() -> void:
    _move_cash("withdraw")

func _move_cash(kind: String) -> void:
    if _pending_move:
        _status.text = "انتظر اكتمال الحركة المالية الحالية."
        return
    var amount := _amount_from(_move_amount)
    if amount <= 0 or amount > 50000:
        _status.text = "أدخل مبلغاً صحيحاً بين 1 و50,000 دولار."
        return
    var signature := kind + ":" + str(amount)
    if signature != _move_signature:
        _move_signature = signature
        _move_key = _make_key("v91_" + kind)
    _pending_move = true
    _status.text = "جارٍ تنفيذ العملية والتحقق من الرصيد..."
    var err := ApiClient.deposit_v22_cash_to_bank(amount, _move_key) if kind == "deposit" else ApiClient.withdraw_v22_bank_to_cash(amount, _move_key)
    if err != OK:
        _pending_move = false
        _status.text = "تعذر إرسال العملية؛ تحقق من الاتصال ثم أعد المحاولة."

func _transfer() -> void:
    if _pending_transfer:
        _status.text = "انتظر اكتمال التحويل الحالي."
        return
    var recipient := _amount_from(_recipient_id)
    var amount := _amount_from(_transfer_amount)
    var memo := _transfer_memo.text.strip_edges()
    if recipient <= 0 or amount <= 0 or amount > 50000 or memo.length() < 2 or memo.length() > 120:
        _status.text = "تحقق من رقم المستلم والمبلغ والسبب."
        return
    var signature := "%d:%d:%s" % [recipient, amount, memo]
    if signature != _transfer_signature:
        _transfer_signature = signature
        _transfer_key = _make_key("v91_transfer")
    _pending_transfer = true
    _status.text = "جارٍ تنفيذ التحويل..."
    var err := ApiClient.transfer_v22_money(recipient, amount, _transfer_key, "bank", "bank", memo)
    if err != OK:
        _pending_transfer = false
        _status.text = "تعذر إرسال التحويل؛ تحقق من الاتصال ثم أعد المحاولة."

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "v22_economy_account":
        if not success:
            _status.text = "تعذر تحميل رصيد البنك: " + str(payload.get("detail", "خطأ اتصال"))
            return
        _balance.text = "النقد: %s$  |  البنك: %s$" % [str(int(payload.get("cash", 0))), str(int(payload.get("bank", 0)))]
    elif operation == "v22_ledger":
        if success:
            _render_ledger(payload)
    elif operation == "v22_deposit" or operation == "v22_withdraw":
        _pending_move = false
        if not success:
            _status.text = "رفض الخادم العملية: " + str(payload.get("detail", "تحقق من الرصيد"))
            return
        _move_key = ""
        _move_signature = ""
        _status.text = "تمت العملية في الخادم."
        _refresh()
    elif operation == "v22_transfer":
        _pending_transfer = false
        if not success:
            _status.text = "رفض الخادم التحويل: " + str(payload.get("detail", "تحقق من الحساب والرصيد"))
            return
        _transfer_key = ""
        _transfer_signature = ""
        _status.text = "تم التحويل بنجاح."
        _refresh()

func _render_ledger(payload: Variant) -> void:
    for child in _ledger.get_children():
        child.queue_free()
    if not payload is Array or payload.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد حركات مالية مسجلة بعد."
        _ledger.add_child(empty)
        return
    var shown := 0
    for row in payload:
        if not row is Dictionary:
            continue
        var kind := str(row.get("kind", ""))
        if kind == "transfer_reference" or kind == "pocket_move_reference":
            continue
        var delta := int(row.get("delta", 0))
        var sign := "+" if delta > 0 else ""
        var line := Label.new()
        line.text = "%s%s$  |  %s  |  %s" % [sign, str(delta), str(row.get("pocket", "bank")), str(row.get("memo", row.get("kind", "")))]
        line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        line.add_theme_font_size_override("font_size", 10)
        _ledger.add_child(line)
        shown += 1
        if shown >= 20:
            break
    if shown == 0:
        var empty := Label.new()
        empty.text = "لا توجد حركات مالية ظاهرة."
        _ledger.add_child(empty)
