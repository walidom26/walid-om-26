extends CanvasLayer
## V26.1 Arabic server-authoritative administration console.
## Every mutating action is sent to the existing V25 API and is audited server-side.

var panel: PanelContainer
var output: RichTextLabel
var target_input: LineEdit
var player_search_input: LineEdit
var reason_input: LineEdit
var action_select: OptionButton
var ticket_input: LineEdit
var ticket_reply_input: LineEdit
var ticket_admin_input: LineEdit
var ticket_status_select: OptionButton
var status_line: Label
var confirmation_token := ""
var pending_sensitive_action := ""
var pending_sensitive_target := 0
var pending_sensitive_position := Vector3.ZERO

const BG := Color("#0b141a")
const CARD := Color("#14252d")
const TEAL := Color("#45d6bd")
const GOLD := Color("#e2b968")
const INK := Color("#eaf2f4")
const MUTED := Color("#9cb0b5")

func _ready() -> void:
    layer = 80
    ApiClient.request_finished.connect(_on_request_finished)
    _build()
    visible = false

func _style(bg: Color, border := Color("#294650")) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = bg
    s.border_color = border
    s.set_border_width_all(1)
    s.set_corner_radius_all(10)
    s.content_margin_left = 14
    s.content_margin_right = 14
    s.content_margin_top = 10
    s.content_margin_bottom = 10
    return s

func _button(text: String, cb: Callable, primary := false) -> Button:
    var b := Button.new()
    b.text = text
    b.custom_minimum_size.y = 42
    b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    b.add_theme_font_size_override("font_size", 15)
    b.add_theme_color_override("font_color", Color("#102027") if primary else INK)
    b.add_theme_stylebox_override("normal", _style(TEAL if primary else CARD, TEAL if primary else Color("#294650")))
    b.add_theme_stylebox_override("hover", _style(Color("#2d5962")))
    b.pressed.connect(cb)
    return b

func _line(placeholder: String) -> LineEdit:
    var e := LineEdit.new()
    e.placeholder_text = placeholder
    e.alignment = HORIZONTAL_ALIGNMENT_RIGHT
    e.custom_minimum_size.y = 42
    e.add_theme_color_override("font_color", INK)
    e.add_theme_stylebox_override("normal", _style(Color("#102027")))
    return e

func _label(text: String, size := 15, color := INK) -> Label:
    var l := Label.new()
    l.text = text
    l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    l.add_theme_font_size_override("font_size", size)
    l.add_theme_color_override("font_color", color)
    l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    return l

func _build() -> void:
    panel = PanelContainer.new()
    panel.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    panel.add_theme_stylebox_override("panel", _style(BG, TEAL))
    add_child(panel)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 28)
    margin.add_theme_constant_override("margin_right", 28)
    margin.add_theme_constant_override("margin_top", 22)
    margin.add_theme_constant_override("margin_bottom", 22)
    panel.add_child(margin)
    var root := VBoxContainer.new()
    root.add_theme_constant_override("separation", 10)
    margin.add_child(root)
    var header := HBoxContainer.new()
    root.add_child(header)
    var title := _label("لوحة إدارة WISE CITY — تشغيل الخادم", 25, TEAL)
    title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    header.add_child(title)
    header.add_child(_button("إغلاق", func(): visible = false))
    root.add_child(_label("لا توجد إجراءات شكلية: الصلاحيات، التأكيد، التنفيذ، والحفظ تتم على الخادم. تظهر رسائل الرفض هنا.", 13, MUTED))
    var tabs := HBoxContainer.new()
    tabs.add_theme_constant_override("separation", 6)
    root.add_child(tabs)
    tabs.add_child(_button("لوحة الملخص", func(): _load_dashboard(), true))
    tabs.add_child(_button("اللاعبون والمراقبة", func(): _load_players()))
    tabs.add_child(_button("التذاكر والمحادثات", func(): _load_tickets()))
    tabs.add_child(_button("الفصائل والبلاغات", func(): _load_tools()))
    tabs.add_child(_button("السجلات", func(): _load_audit()))
    var actions := PanelContainer.new()
    actions.add_theme_stylebox_override("panel", _style(CARD))
    root.add_child(actions)
    var action_box := VBoxContainer.new()
    action_box.add_theme_constant_override("separation", 7)
    actions.add_child(action_box)
    action_box.add_child(_label("إجراء مباشر على لاعب — النقل، الإحضار، التجميد، العقوبات", 16, GOLD))
    var fields := HBoxContainer.new()
    action_box.add_child(fields)
    target_input = _line("رقم حساب اللاعب المستهدف")
    target_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    fields.add_child(target_input)
    reason_input = _line("السبب الإجباري — 5 أحرف على الأقل")
    reason_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    fields.add_child(reason_input)
    action_select = OptionButton.new()
    for item in [["تحذير","warn"],["كتم الدردشة","mute"],["رفع كتم الدردشة","unmute"],["كتم الصوت","voice_mute"],["رفع كتم الصوت","voice_unmute"],["تجميد","freeze"],["رفع التجميد","unfreeze"],["مراقبة","spectate"],["نقل","teleport"],["إحضار","bring"],["إخراج من المركبة","eject_vehicle"],["سجن","jail"],["طرد","kick"],["حظر","ban"],["رفع الحظر","pardon"]]:
        action_select.add_item(item[0])
        action_select.set_item_metadata(action_select.item_count - 1, item[1])
    action_box.add_child(action_select)
    var action_row := HBoxContainer.new()
    action_box.add_child(action_row)
    action_row.add_child(_button("تنفيذ مع تحقق الصلاحية", func(): _perform_action(), true))
    action_row.add_child(_button("قراءة تفاصيل اللاعب", func(): _load_player_detail()))
    action_row.add_child(_button("قراءة سجل اللاعب", func(): _load_player_history()))
    var ticket_box := PanelContainer.new()
    ticket_box.add_theme_stylebox_override("panel", _style(CARD))
    root.add_child(ticket_box)
    var ticket_content := VBoxContainer.new()
    ticket_content.add_theme_constant_override("separation", 7)
    ticket_box.add_child(ticket_content)
    ticket_content.add_child(_label("التذاكر والمحادثات — فتح، رد، تعيين، إغلاق وإعادة فتح", 16, GOLD))
    var ticket_fields := HBoxContainer.new()
    ticket_content.add_child(ticket_fields)
    ticket_input = _line("رقم التذكرة")
    ticket_fields.add_child(ticket_input)
    ticket_admin_input = _line("رقم الإداري للتعيين")
    ticket_fields.add_child(ticket_admin_input)
    ticket_reply_input = _line("الرد على اللاعب")
    ticket_content.add_child(ticket_reply_input)
    ticket_status_select = OptionButton.new()
    for item in [["قيد المعالجة", "in_progress"], ["بانتظار اللاعب", "waiting_player"], ["مغلقة", "closed"], ["مفتوحة", "open"]]:
        ticket_status_select.add_item(item[0])
        ticket_status_select.set_item_metadata(ticket_status_select.item_count - 1, item[1])
    ticket_content.add_child(ticket_status_select)
    var ticket_actions := HBoxContainer.new()
    ticket_content.add_child(ticket_actions)
    ticket_actions.add_child(_button("قائمة التذاكر", func(): _load_tickets(), true))
    ticket_actions.add_child(_button("فتح التذكرة والمحادثة", func(): _load_ticket()))
    ticket_actions.add_child(_button("إرسال الرد", func(): _reply_ticket()))
    ticket_actions.add_child(_button("تعيين لإداري", func(): _assign_ticket()))
    ticket_actions.add_child(_button("تحديث الحالة", func(): _update_ticket_status()))
    var search_box := HBoxContainer.new()
    root.add_child(search_box)
    player_search_input = _line("بحث باسم اللاعب أو المعرف")
    search_box.add_child(player_search_input)
    search_box.add_child(_button("بحث عن اللاعبين", func(): _search_players(), true))
    search_box.add_child(_button("الصلاحيات والرتبة", func(): V25AdminService.permissions()))
    status_line = _label("جاهز — اختر عملية من الأعلى", 14, GOLD)
    root.add_child(status_line)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    root.add_child(scroll)
    output = RichTextLabel.new()
    output.bbcode_enabled = true
    output.fit_content = true
    output.scroll_active = true
    output.custom_minimum_size.y = 260
    output.add_theme_font_size_override("normal_font_size", 14)
    output.add_theme_color_override("default_color", INK)
    output.text = "[right]ستظهر هنا نتائج الخادم، بما فيها الرفض وأخطاء الصلاحيات.[/right]"
    scroll.add_child(output)

func open() -> void:
    visible = true
    _load_dashboard()

func _set_status(text: String, error := false) -> void:
    status_line.text = text
    status_line.add_theme_color_override("font_color", Color("#ff8e8e") if error else GOLD)

func _show(title: String, data: Variant) -> void:
    output.text = "[right][font_size=18][color=#45d6bd]" + title + "[/color][/font_size]\n" + str(data).replace("{", "{\n").replace("}", "\n}").replace(",", ",\n") + "[/right]"

func _load_dashboard() -> void:
    var err := V25AdminService.dashboard()
    if err != OK: _set_status("تعذر طلب لوحة الملخص: " + str(err), true)

func _load_players() -> void:
    var search := player_search_input.text.strip_edges() if is_instance_valid(player_search_input) else ""
    var err := V25AdminService.players(search, 100)
    if err != OK: _set_status("تعذر تحميل اللاعبين: " + str(err), true)

func _search_players() -> void:
    _load_players()

func _load_tickets() -> void:
    var err := V25AdminService.tickets()
    if err != OK: _set_status("تعذر تحميل التذاكر: " + str(err), true)

func _ticket_id() -> int:
    return int(ticket_input.text.strip_edges()) if is_instance_valid(ticket_input) else 0

func _load_ticket() -> void:
    var id := _ticket_id()
    if id <= 0: _set_status("أدخل رقم تذكرة صحيحاً", true); return
    var err := V25AdminService.ticket(id)
    if err != OK: _set_status("تعذر فتح التذكرة: " + str(err), true)

func _reply_ticket() -> void:
    var id := _ticket_id()
    var body := ticket_reply_input.text.strip_edges() if is_instance_valid(ticket_reply_input) else ""
    if id <= 0 or body.is_empty(): _set_status("أدخل رقم التذكرة والرد", true); return
    var err := V25AdminService.ticket_message(id, body)
    if err != OK: _set_status("تعذر إرسال الرد: " + str(err), true)

func _assign_ticket() -> void:
    var id := _ticket_id()
    var admin_id := int(ticket_admin_input.text.strip_edges()) if is_instance_valid(ticket_admin_input) else 0
    if id <= 0 or admin_id <= 0: _set_status("أدخل رقم التذكرة ورقم الإداري", true); return
    var err := V25AdminService.ticket_assign(id, admin_id)
    if err != OK: _set_status("تعذر تعيين التذكرة: " + str(err), true)

func _update_ticket_status() -> void:
    var id := _ticket_id()
    if id <= 0: _set_status("أدخل رقم تذكرة صحيحاً", true); return
    var state := str(ticket_status_select.get_item_metadata(ticket_status_select.selected))
    var err := V25AdminService.ticket_status(id, state)
    if err != OK: _set_status("تعذر تحديث الحالة: " + str(err), true)

func _load_tools() -> void:
    var err := V25AdminService.tools_summary()
    if err != OK: _set_status("تعذر تحميل أدوات المراقبة: " + str(err), true)

func _load_audit() -> void:
    var err := V25AdminService.admin_audit(300)
    if err != OK: _set_status("تعذر تحميل السجلات: " + str(err), true)

func _load_player_detail() -> void:
    var id := int(target_input.text)
    if id <= 0: _set_status("أدخل رقم حساب صحيحاً", true); return
    var err := V25AdminService.player_detail(id)
    if err != OK: _set_status("تعذر قراءة اللاعب: " + str(err), true)

func _load_player_history() -> void:
    var id := int(target_input.text)
    if id <= 0: _set_status("أدخل رقم حساب صحيحاً", true); return
    var err := V25AdminService.player_history(id)
    if err != OK: _set_status("تعذر قراءة السجل: " + str(err), true)

func _perform_action() -> void:
    var id := int(target_input.text)
    var reason := reason_input.text.strip_edges()
    if id <= 0 or reason.length() < 5:
        _set_status("أدخل رقم الحساب وسبباً من 5 أحرف على الأقل", true); return
    var action := str(action_select.get_item_metadata(action_select.selected))
    var position := Vector3.ZERO
    if action == "teleport" or action == "bring": position = Vector3(0, 0.15, 8)
    pending_sensitive_action = action
    pending_sensitive_target = id
    pending_sensitive_position = position
    if action in ["teleport", "bring", "kick", "jail", "ban", "pardon"]:
        var confirm_err := V25AdminService.prepare_confirmation("players." + ("pardon" if action == "pardon" else action), id)
        if confirm_err != OK: _set_status("رفض طلب التأكيد: " + str(confirm_err), true)
        else: _set_status("تم طلب رمز تأكيد آمن من الخادم…", false)
    else:
        var err := V25AdminService.player_action(id, action, reason, "", 0, position)
        if err != OK: _set_status("تعذر إرسال الإجراء: " + str(err), true)

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if not visible: return
    if not success:
        _set_status("رفض/خطأ الخادم في " + operation + ": " + str(payload.get("detail", payload)), true)
        _show("تفاصيل الرفض", payload)
        return
    if operation == "v25_confirm":
        confirmation_token = str(payload.get("confirmation_token", ""))
        if confirmation_token.is_empty(): _set_status("لم يعط الخادم رمز تأكيد", true); return
        var err := V25AdminService.player_action(pending_sensitive_target, pending_sensitive_action, reason_input.text.strip_edges(), confirmation_token, 0, pending_sensitive_position)
        if err != OK: _set_status("تعذر تنفيذ الإجراء المؤكد: " + str(err), true)
        return
    if operation.begins_with("v25_") or operation in ["admin_dashboard", "admin_players", "admin_player_detail", "admin_player_history"]:
        _set_status("اكتمل الطلب على الخادم: " + operation)
        _show(operation, payload)
