extends CanvasLayer
## In-world gang room management panel. All sensitive actions remain backend-authoritative.

var panel: PanelContainer
var title_label: Label
var body: VBoxContainer
var status_label: Label
var scroll: ScrollContainer

func _ready() -> void:
    layer = 55
    _build_ui()
    visible = false

func _build_ui() -> void:
    var backdrop := ColorRect.new()
    backdrop.color = Color(0.015, 0.025, 0.04, 0.72)
    backdrop.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    add_child(backdrop)
    panel = PanelContainer.new()
    panel.anchor_left = 0.5
    panel.anchor_right = 0.5
    panel.anchor_top = 0.5
    panel.anchor_bottom = 0.5
    panel.offset_left = -330
    panel.offset_right = 330
    panel.offset_top = -270
    panel.offset_bottom = 270
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#0F141E")
    style.border_color = Color("#D4AF37")
    style.set_border_width_all(2)
    style.set_corner_radius_all(14)
    style.content_margin_left = 18
    style.content_margin_right = 18
    style.content_margin_top = 14
    style.content_margin_bottom = 14
    panel.add_theme_stylebox_override("panel", style)
    add_child(panel)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 10)
    panel.add_child(column)
    var header := HBoxContainer.new()
    column.add_child(header)
    title_label = Label.new()
    title_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    title_label.add_theme_color_override("font_color", Color("#E8D39A"))
    title_label.add_theme_font_size_override("font_size", 22)
    header.add_child(title_label)
    var close := Button.new()
    close.text = "إغلاق"
    close.pressed.connect(func(): visible = false)
    header.add_child(close)
    status_label = Label.new()
    status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    status_label.add_theme_color_override("font_color", Color("#B8C3D1"))
    column.add_child(status_label)
    scroll = ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(0, 410)
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    body = VBoxContainer.new()
    body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_theme_constant_override("separation", 8)
    scroll.add_child(body)

func _clear(title: String, status := "") -> void:
    visible = true
    title_label.text = title
    status_label.text = status
    for child in body.get_children():
        child.queue_free()

func show_shop(payload: Dictionary) -> void:
    _clear("متجر العصابة", "الدفع من رصيد العصابة فقط. يتحقق الخادم من الرتبة والرصيد.")
    var balances: Dictionary = payload.get("balances", {})
    _add_line("الخزينة: %s$   •   الألماس: %s   •   النفوذ: %s" % [
        str(balances.get("treasury", 0)), str(balances.get("diamonds", 0)), str(balances.get("influence", 0))])
    var can_purchase := bool(payload.get("can_purchase", false))
    for item in payload.get("items", []):
        if not item is Dictionary:
            continue
        var key := str(item.get("item_key", ""))
        var currency := str(item.get("currency", ""))
        var cost := int(item.get("cost", 0))
        var row := HBoxContainer.new()
        body.add_child(row)
        var label := Label.new()
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        label.text = "%s  •  %d %s" % [key, cost, currency]
        row.add_child(label)
        if bool(item.get("unlocked", false)):
            var done := Label.new()
            done.text = "مفتوح"
            done.add_theme_color_override("font_color", Color("#71D6A2"))
            row.add_child(done)
        else:
            var buy := Button.new()
            buy.text = "شراء"
            buy.disabled = not can_purchase
            buy.pressed.connect(_purchase_item.bind(key))
            row.add_child(buy)

func show_stock(payload: Dictionary) -> void:
    _clear("مخزن العصابة", "المواد مشتركة. السحب يُسجل على الخادم ويضيفها إلى مخزون اللاعب.")
    var rows: Array = payload.get("stock", [])
    if rows.is_empty():
        _add_line("المخزن فارغ حالياً. اشترِ الإمدادات من متجر العصابة.")
    for entry in rows:
        if not entry is Dictionary:
            continue
        var item_key := str(entry.get("item_key", ""))
        var quantity := int(entry.get("quantity", 0))
        var row := HBoxContainer.new()
        body.add_child(row)
        var label := Label.new()
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        label.text = "%s  •  الكمية: %d" % [item_key, quantity]
        row.add_child(label)
        var withdraw := Button.new()
        withdraw.text = "فتح صندوق" if item_key == "diamond_crate" else "سحب 1"
        withdraw.disabled = quantity <= 0
        if item_key == "diamond_crate":
            withdraw.pressed.connect(_open_diamond_crate)
        else:
            withdraw.pressed.connect(_withdraw_stock.bind(item_key))
        row.add_child(withdraw)


func _open_diamond_crate() -> void:
    var reference := "gangcrate:%d:%d:%d" % [int(Time.get_unix_time_from_system()), Time.get_ticks_usec(), randi()]
    var error := ApiClient.v64_gang_open_diamond_crate(reference)
    status_label.text = "جارٍ فتح الصندوق وتسجيل الغنيمة..." if error == OK else "تعذر فتح الصندوق: " + error_string(error)

func _withdraw_stock(item_key: String) -> void:
    var reference := "gangstock:%d:%d:%d" % [
        int(Time.get_unix_time_from_system()), Time.get_ticks_usec(), randi()]
    var error := ApiClient.v64_gang_stock_withdraw(item_key, 1, reference)
    status_label.text = "جارٍ سحب المادة من المخزن..." if error == OK else "تعذر إرسال السحب: " + error_string(error)

func show_ledger(rows: Array) -> void:
    _clear("خزينة العصابة وسجل العمليات", "الإيداع من رصيدك الشخصي إلى الخزينة المشتركة. كل حركة لها مرجع فريد.")
    var deposit_row := HBoxContainer.new()
    body.add_child(deposit_row)
    var deposit_amount := LineEdit.new()
    deposit_amount.placeholder_text = "مبلغ الإيداع بالدولار"
    deposit_amount.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    deposit_amount.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    deposit_row.add_child(deposit_amount)
    var deposit_button := Button.new()
    deposit_button.text = "إيداع"
    deposit_button.pressed.connect(_deposit_to_gang.bind(deposit_amount))
    deposit_row.add_child(deposit_button)
    for entry in rows:
        if entry is Dictionary:
            _add_line("%s  |  %s  |  %s  |  %s" % [
                str(entry.get("currency", "")), str(entry.get("amount", 0)),
                str(entry.get("reason", "")), str(entry.get("created_at", ""))])


func _deposit_to_gang(amount_input: LineEdit) -> void:
    var amount := amount_input.text.strip_edges().to_int()
    var reference := "gangdeposit:%d:%d:%d" % [
        int(Time.get_unix_time_from_system()), Time.get_ticks_usec(), randi()]
    var error := ApiClient.v64_gang_deposit(amount, reference)
    status_label.text = "جارٍ إيداع المبلغ في خزينة العصابة..." if error == OK else "تعذر إرسال الإيداع: " + error_string(error)

func show_members(payload: Dictionary) -> void:
    var capabilities: Array = payload.get("capabilities", [])
    var rank_name := str(payload.get("rank", "recruit"))
    var current_account_id := int(payload.get("account_id", 0))
    _clear("أعضاء العصابة والرتب", "رتبتك: %s • كل إجراء حساس يتحقق منه الخادم." % rank_name)
    if "members.invite" in capabilities:
        var invite_row := HBoxContainer.new()
        body.add_child(invite_row)
        var invite_account := LineEdit.new()
        invite_account.placeholder_text = "رقم حساب اللاعب"
        invite_account.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        invite_row.add_child(invite_account)
        var invite_button := Button.new()
        invite_button.text = "إرسال دعوة"
        invite_button.pressed.connect(_invite_member.bind(invite_account))
        invite_row.add_child(invite_button)
    for member in payload.get("members", []):
        if not member is Dictionary:
            continue
        var row := HBoxContainer.new()
        body.add_child(row)
        var account_id := int(member.get("account_id", 0))
        var label := Label.new()
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        var member_rank := str(member.get("rank", "recruit"))
        member_rank = {"officer":"commander", "member":"fighter"}.get(member_rank, member_rank)
        label.text = "الحساب #%d  •  %s" % [account_id, member_rank]
        row.add_child(label)
        var ranks := ["leader", "deputy", "commander", "coordinator", "fighter", "recruit"]
        var actor_rank_index := ranks.find(rank_name)
        var current_rank_index := ranks.find(member_rank)
        if "members.manage" in capabilities and account_id != current_account_id and actor_rank_index >= 0 and current_rank_index > actor_rank_index:
            var rank := OptionButton.new()
            for rank_index in range(actor_rank_index + 1, ranks.size()):
                rank.add_item(ranks[rank_index])
            var selected_rank_index := ranks.find(member_rank) - actor_rank_index - 1
            rank.select(maxi(0, selected_rank_index))
            row.add_child(rank)
            var apply := Button.new()
            apply.text = "تحديث"
            apply.pressed.connect(_change_rank.bind(account_id, rank, actor_rank_index))
            row.add_child(apply)
            var remove_button := Button.new()
            remove_button.text = "إزالة"
            remove_button.pressed.connect(_remove_member.bind(account_id))
            row.add_child(remove_button)
        if rank_name == "leader" and account_id != current_account_id and member_rank != "leader":
            var transfer_button := Button.new()
            transfer_button.text = "نقل القيادة"
            transfer_button.pressed.connect(_transfer_leadership.bind(account_id))
            row.add_child(transfer_button)


func _invite_member(account_input: LineEdit) -> void:
    var account_id := account_input.text.strip_edges().to_int()
    var error := ApiClient.v64_gang_invite(account_id)
    status_label.text = "جارٍ إرسال الدعوة..." if error == OK else "تعذر إرسال الدعوة: " + error_string(error)

func _remove_member(account_id: int) -> void:
    var error := ApiClient.v64_gang_remove_member(account_id, "إزالة من لوحة إدارة مقر العصابة")
    status_label.text = "جارٍ التحقق من صلاحية الإزالة..." if error == OK else "تعذر إرسال الإزالة: " + error_string(error)

func _transfer_leadership(account_id: int) -> void:
    var error := ApiClient.v64_gang_transfer_leadership(account_id, "نقل القيادة بطلب الزعيم الحالي")
    status_label.text = "جارٍ تنفيذ نقل القيادة..." if error == OK else "تعذر نقل القيادة: " + error_string(error)

func show_boards(payload: Dictionary) -> void:
    _clear("لوحات التوب السبعة", "الفترة الحالية: " + str(payload.get("period", "all_time")) + " • ترتيب العصابات حسب النفوذ الجماعي.")
    var period_row := HBoxContainer.new()
    body.add_child(period_row)
    for item in [{"label":"يومي","key":"daily"},{"label":"أسبوعي","key":"weekly"},{"label":"موسمي","key":"seasonal"},{"label":"كلي","key":"all_time"}]:
        var period_button := Button.new()
        period_button.text = str(item.label)
        period_button.pressed.connect(_load_board_period.bind(str(item.key)))
        period_row.add_child(period_button)
    var boards: Dictionary = payload.get("boards", {})
    var titles := {
        "gangs":"العصابات", "individuals":"الأفراد", "smuggling":"التهريب",
        "training":"التدريب", "captures":"الاستيلاءات", "money":"المال", "diamonds":"الألماس"
    }
    for key in titles:
        _add_line("— " + str(titles[key]) + " —")
        var rows: Array = boards.get(key, [])
        for index in range(mini(rows.size(), 10)):
            _add_line("%d. %s" % [index + 1, str(rows[index])])

func show_status(title: String, message: String) -> void:
    _clear(title, message)

func _purchase_item(item_key: String) -> void:
    var reference := "gangshop:%d:%d:%d" % [
        int(Time.get_unix_time_from_system()), Time.get_ticks_usec(), randi()]
    var error := ApiClient.v64_gang_purchase(item_key, reference)
    status_label.text = "جارٍ إرسال عملية الشراء..." if error == OK else "تعذر إرسال الطلب: " + error_string(error)

func _change_rank(account_id: int, rank_picker: OptionButton, actor_rank_index: int) -> void:
    var ranks := ["leader", "deputy", "commander", "coordinator", "fighter", "recruit"]
    var chosen_index := actor_rank_index + 1 + rank_picker.selected
    if chosen_index < 1 or chosen_index >= ranks.size():
        status_label.text = "الرتبة المختارة خارج صلاحياتك."
        return
    var chosen: String = str(ranks[chosen_index])
    var error := ApiClient.v64_gang_change_rank(account_id, chosen, "تغيير رتبة من لوحة المقر")
    status_label.text = "جارٍ التحقق من صلاحية تغيير الرتبة..." if error == OK else "تعذر إرسال الطلب: " + error_string(error)

func _add_line(value: String) -> void:
    var label := Label.new()
    label.text = value
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    label.add_theme_color_override("font_color", Color("#D5DCE5"))
    body.add_child(label)

func _load_board_period(period: String) -> void:
    status_label.text = "جارٍ تحميل ترتيب الفترة " + period
    var error := ApiClient.v64_gang_boards(20, period)
    if error != OK:
        status_label.text = "تعذر تحميل الترتيب: " + error_string(error)

func show_activity_sites(payload: Dictionary) -> void:
    _clear("مواقع أنشطة العصابات", "هذه مواقع PvE مستقلة عن استيلاءات الجبل والمدينة والميناء.")
    var sites: Dictionary = payload.get("sites", {})
    var names := {
        "industrial_complex":"المجمع الصناعي • صعب • حراس مسلحون • نفوذ مرتفع",
        "smuggling_route":"مسار التهريب • خطير • عصابات NPC منافسة • نفوذ متوسط",
        "resource_yard":"ساحة الموارد • سهل • دوريات حراسة • نفوذ منخفض"
    }
    for key in ["industrial_complex", "smuggling_route", "resource_yard"]:
        if sites.has(key):
            _add_line(str(names.get(key, key)))
    _add_line("مفاتيح الاستيلاء العامة ثابتة: mountain / city / port")
