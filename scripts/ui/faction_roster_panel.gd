extends CanvasLayer
## Live server-backed faction roster and rank progression. No local/mock member data.

var game_root: Node3D
var toggle_button: Button
var panel: PanelContainer
var search_input: LineEdit
var status_filter: OptionButton
var sort_filter: OptionButton
var roster_column: VBoxContainer
var summary_label: Label
var progression_label: Label
var points_progress: ProgressBar
var rank_ladder_column: VBoxContainer
var service_points_history_column: VBoxContainer
var status_label: Label
var page_label: Label
var _page := 1
var _pages := 0
var _busy := false
var action_dialog: AcceptDialog
var reason_input: LineEdit
var target_account_input: LineEdit
var add_member_button: Button
var audit_button: Button
var audit_column: VBoxContainer
var pending_action := ""
var pending_target_account_id := 0
var uniform_status_label: Label

func _ready() -> void:
    layer = 46
    ApiClient.request_finished.connect(_on_api_result)
    _build_ui()

func configure(root: Node3D) -> void:
    game_root = root

func _build_ui() -> void:
    toggle_button = Button.new()
    toggle_button.text = "أعضاء الفصيل"
    toggle_button.position = Vector2(18, 198)
    toggle_button.custom_minimum_size = Vector2(174, 42)
    toggle_button.pressed.connect(_toggle_panel)
    add_child(toggle_button)

    panel = PanelContainer.new()
    panel.name = "FactionRosterWindow"
    panel.position = Vector2(18, 72)
    panel.size = Vector2(390, 620)
    panel.visible = false
    add_child(panel)

    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    panel.add_child(scroll)
    var column := VBoxContainer.new()
    column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    column.add_theme_constant_override("separation", 8)
    scroll.add_child(column)

    var title := Label.new()
    title.text = "إدارة الفصيل • قائمة الأعضاء"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    title.add_theme_font_size_override("font_size", 19)
    column.add_child(title)

    summary_label = Label.new()
    summary_label.text = "تُحمّل الإحصائيات من الخادم بعد تسجيل الدخول."
    summary_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(summary_label)

    progression_label = Label.new()
    progression_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(progression_label)
    points_progress = ProgressBar.new()
    points_progress.custom_minimum_size = Vector2(0, 14)
    points_progress.show_percentage = false
    points_progress.visible = false
    column.add_child(points_progress)
    var ladder_title := Label.new()
    ladder_title.text = "سُلّم الرتب"
    column.add_child(ladder_title)
    rank_ladder_column = VBoxContainer.new()
    rank_ladder_column.add_theme_constant_override("separation", 2)
    column.add_child(rank_ladder_column)
    var history_title := Label.new()
    history_title.text = "سجل نقاط الخدمة"
    column.add_child(history_title)
    service_points_history_column = VBoxContainer.new()
    service_points_history_column.add_theme_constant_override("separation", 2)
    column.add_child(service_points_history_column)

    search_input = LineEdit.new()
    search_input.placeholder_text = "ابحث باسم الشخصية..."
    search_input.text_submitted.connect(_on_search_submitted)
    column.add_child(search_input)

    var filters := HBoxContainer.new()
    status_filter = OptionButton.new()
    for item in [["الكل", "all"], ["متصل", "online"], ["غير متصل", "offline"]]:
        status_filter.add_item(item[0])
        status_filter.set_item_metadata(status_filter.item_count - 1, item[1])
    status_filter.item_selected.connect(_on_filter_changed)
    filters.add_child(status_filter)
    sort_filter = OptionButton.new()
    for item in [["الأعلى رتبة", "rank_desc"], ["الأقل رتبة", "rank_asc"], ["الاسم أ–ي", "name_asc"], ["الاسم ي–أ", "name_desc"]]:
        sort_filter.add_item(item[0])
        sort_filter.set_item_metadata(sort_filter.item_count - 1, item[1])
    sort_filter.item_selected.connect(_on_filter_changed)
    filters.add_child(sort_filter)
    column.add_child(filters)

    var refresh_button := Button.new()
    refresh_button.text = "تحديث القائمة والتقدم"
    refresh_button.pressed.connect(_refresh)
    column.add_child(refresh_button)
    var uniform_button := Button.new()
    uniform_button.text = "استلام الزي الرسمي للفصيل"
    uniform_button.tooltip_text = "يصرف الخادم الزي الموافق للرتبة والوحدة والمهمة الحالية"
    uniform_button.pressed.connect(_issue_official_uniform)
    column.add_child(uniform_button)
    uniform_status_label = Label.new()
    uniform_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    uniform_status_label.text = "الزي الرسمي: لم يتم تحميل ملف الفصيل بعد."
    column.add_child(uniform_status_label)
    add_member_button = Button.new()
    add_member_button.text = "إضافة لاعب إلى الفصيل"
    add_member_button.visible = false
    add_member_button.pressed.connect(_open_add_member)
    column.add_child(add_member_button)
    audit_button = Button.new()
    audit_button.text = "سجل عمليات القيادة"
    audit_button.visible = false
    audit_button.pressed.connect(_show_audit)
    column.add_child(audit_button)
    audit_column = VBoxContainer.new()
    audit_column.visible = false
    column.add_child(audit_column)

    status_label = Label.new()
    status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(status_label)

    action_dialog = AcceptDialog.new()
    action_dialog.title = "تأكيد إجراء القيادة"
    action_dialog.dialog_text = "اكتب سبب الإجراء:"
    reason_input = LineEdit.new()
    reason_input.placeholder_text = "سبب واضح لا يقل عن 5 أحرف"
    reason_input.custom_minimum_size = Vector2(320, 42)
    action_dialog.add_child(reason_input)
    target_account_input = LineEdit.new()
    target_account_input.placeholder_text = "رقم حساب اللاعب داخل هذا السيرفر"
    target_account_input.custom_minimum_size = Vector2(320, 42)
    target_account_input.visible = false
    action_dialog.add_child(target_account_input)
    action_dialog.confirmed.connect(_submit_member_action)
    add_child(action_dialog)

    roster_column = VBoxContainer.new()
    roster_column.add_theme_constant_override("separation", 5)
    column.add_child(roster_column)

    var paging := HBoxContainer.new()
    var previous := Button.new()
    previous.text = "السابق"
    previous.pressed.connect(func(): _change_page(-1))
    paging.add_child(previous)
    page_label = Label.new()
    page_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    page_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    paging.add_child(page_label)
    var next := Button.new()
    next.text = "التالي"
    next.pressed.connect(func(): _change_page(1))
    paging.add_child(next)
    column.add_child(paging)

func _on_search_submitted(_value: String) -> void:
    _page = 1
    _refresh()

func _on_filter_changed(_index: int) -> void:
    _page = 1
    _refresh()

func _toggle_panel() -> void:
    panel.visible = not panel.visible
    if panel.visible:
        _page = 1
        _refresh()

func _refresh() -> void:
    if _busy:
        return
    if ApiClient.access_token.is_empty():
        status_label.text = "سجّل الدخول واختر شخصية داخل السيرفر أولاً."
        return
    _busy = true
    status_label.text = "جارٍ جلب البيانات الحقيقية من الخادم..."
    ApiClient.fetch_v41_faction_progression()
    ApiClient.fetch_v41_faction_service_points_ledger(10)
    var status := str(status_filter.get_item_metadata(status_filter.selected))
    var sorting := str(sort_filter.get_item_metadata(sort_filter.selected))
    var err := ApiClient.fetch_v41_faction_members(search_input.text, status, sorting, _page, 25)
    if err != OK:
        _busy = false
        status_label.text = "تعذر إرسال الطلب: " + str(err)

func _issue_official_uniform() -> void:
    if ApiClient.access_token.is_empty():
        status_label.text = "سجّل الدخول واختر شخصية داخل السيرفر أولاً."
        return
    status_label.text = "جارٍ طلب صرف الزي الرسمي من الخادم..."
    var err := ApiClient.refresh_v40_official_uniform(true)
    if err != OK:
        status_label.text = "تعذر إرسال طلب الزي الرسمي: " + str(err)


func _change_page(delta: int) -> void:
    var target := _page + delta
    if target < 1 or target > _pages:
        return
    _page = target
    _refresh()

func _on_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "v40_faction_profile":
        if success:
            if not bool(payload.get("member", false)):
                uniform_status_label.text = "الزي الرسمي: لا توجد عضوية فصيل معتمدة."
            else:
                var uniform: Dictionary = payload.get("uniform", {}) if payload.get("uniform", {}) is Dictionary else {}
                var uniform_name := str(uniform.get("label", uniform.get("id", "زي الفصيل")))
                var unit_name := str(payload.get("unit_id", "غير محددة"))
                var rank_value := int(payload.get("rank", 0))
                var duty_text := "في الخدمة" if bool(payload.get("on_duty", false)) else "خارج الخدمة"
                uniform_status_label.text = "الزي المعتمد: %s\\nالوحدة: %s • الرتبة: %d • %s" % [uniform_name, unit_name, rank_value, duty_text]
        else:
            uniform_status_label.text = "تعذر تحميل بيانات الزي: " + str(payload.get("detail", ""))
        return
    if operation == "v40_uniform_refresh":
        if success:
            status_label.text = "اعتمد الخادم صرف الزي الرسمي. جارٍ تحديث ملف الفصيل والمظهر..."
            ApiClient.fetch_v40_faction_profile()
        else:
            status_label.text = "رفض الخادم صرف الزي: " + str(payload.get("detail", "تحقق من العضوية وحالة الدوام"))
        return
    if operation.begins_with("v42_faction_member_"):
        _busy = false
        if success:
            var expelled := bool(payload.get("expelled", false))
            var third_reprimand := expelled and payload.has("reprimands")
            if third_reprimand:
                status_label.text = "تم طرد العضو تلقائياً بعد التوبيخ الثالث."
            elif expelled:
                status_label.text = "تم طرد العضو من الفصيل."
            else:
                status_label.text = str(payload.get("message", "تم تنفيذ الإجراء بنجاح."))
            _page = 1
            _refresh()
        else:
            status_label.text = "رفض الخادم الإجراء: " + str(payload.get("detail", "تعذر التنفيذ"))
        return
    if operation == "v42_faction_audit":
        for child in audit_column.get_children():
            child.queue_free()
        audit_column.visible = true
        if success:
            var entries: Array = payload.get("entries", []) if payload.get("entries", []) is Array else []
            if entries.is_empty():
                var empty_audit := Label.new()
                empty_audit.text = "لا توجد عمليات إدارية مسجلة."
                audit_column.add_child(empty_audit)
            for entry in entries:
                var audit_line := Label.new()
                audit_line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
                audit_line.text = "#%d • %s • %s" % [
                    int(entry.get("id", 0)), str(entry.get("action", "")), str(entry.get("details", ""))
                ]
                audit_column.add_child(audit_line)
        else:
            var audit_error := Label.new()
            audit_error.text = "تعذر تحميل سجل القيادة: " + str(payload.get("detail", ""))
            audit_column.add_child(audit_error)
        return
    if operation == "v41_faction_progression":
        if success:
            var rank_no := int(payload.get("rank_number", -1))
            var next_rank: Variant = payload.get("next_rank", null)
            var next_text := "أعلى رتبة" if next_rank == null else "الرتبة التالية: %s" % str(next_rank.get("rank_name", ""))
            var points := int(payload.get("service_points", 0))
            var threshold_configured := bool(payload.get("thresholds_configured", false))
            var point_text := "نقاط الخدمة: %d" % points
            if threshold_configured and next_rank != null:
                point_text += " • المتبقي: %d" % int(payload.get("points_remaining", 0))
                if bool(payload.get("promotion_eligible", false)):
                    point_text += "\nمستوفٍ للنقاط — بانتظار قرار القيادة"
            elif next_rank != null:
                point_text += "\nحدود النقاط لم تُضبط بعد على الخادم."
            progression_label.text = "رتبتك: %s ( %d )\n%s\n%s\nالترقية يقررها القائد يدوياً." % [str(payload.get("rank_name", "غير محدد")), rank_no, next_text, point_text]
            points_progress.visible = threshold_configured and next_rank != null
            if points_progress.visible:
                points_progress.max_value = max(1, int(payload.get("next_rank_required_points", 1)))
                points_progress.value = min(points, points_progress.max_value)
            for child in rank_ladder_column.get_children():
                child.queue_free()
            var rank_rows: Array = payload.get("rank_catalog", []) if payload.get("rank_catalog", []) is Array else []
            for rank_row in rank_rows:
                var rank_line := Label.new()
                var marker := "●" if bool(rank_row.get("is_current", false)) else ("◉" if bool(rank_row.get("is_next", false)) else "○")
                var required := " — %d نقطة" % int(rank_row.get("required_points", 0)) if rank_row.get("required_points", null) != null else ""
                rank_line.text = "%s  %02d  %s%s" % [marker, int(rank_row.get("rank_number", 0)), str(rank_row.get("rank_name", "")), required]
                rank_ladder_column.add_child(rank_line)
        else:
            progression_label.text = "تعذر تحميل سلم الرتب: " + str(payload.get("detail", ""))
        return
    if operation == "v41_faction_service_points_ledger":
        for child in service_points_history_column.get_children():
            child.queue_free()
        if success:
            var entries: Array = payload.get("entries", []) if payload.get("entries", []) is Array else []
            if entries.is_empty():
                var empty_history := Label.new()
                empty_history.text = "لا توجد نقاط مكتسبة مسجلة بعد."
                service_points_history_column.add_child(empty_history)
            for entry in entries:
                var history_line := Label.new()
                history_line.text = "+%d نقطة • %s" % [int(entry.get("points", 0)), str(entry.get("source", "نشاط معتمد"))]
                service_points_history_column.add_child(history_line)
        else:
            var history_error := Label.new()
            history_error.text = "تعذر تحميل سجل النقاط."
            service_points_history_column.add_child(history_error)
        return
    if operation != "v41_faction_members":
        return
    _busy = false
    if not success:
        status_label.text = "تعذر تحميل القائمة: " + str(payload.get("detail", payload.get("http_status", "خطأ غير معروف")))
        return
    _pages = int(payload.get("pages", 0))
    _page = int(payload.get("page", _page))
    summary_label.text = "%s • إجمالي: %d • متصل: %d • غير متصل: %d" % [
        str(payload.get("faction_name", "الفصيل")),
        int(payload.get("total", 0)), int(payload.get("online", 0)), int(payload.get("offline", 0))
    ]
    add_member_button.visible = bool(payload.get("can_add_members", false))
    audit_button.visible = bool(payload.get("can_read_audit", false))
    page_label.text = "صفحة %d من %d" % [_page, max(1, _pages)]
    status_label.text = "تم تحميل %d عضواً في هذه الصفحة." % (payload.get("members", []).size())
    for child in roster_column.get_children():
        child.queue_free()
    var members: Array = payload.get("members", []) if payload.get("members", []) is Array else []
    if members.is_empty():
        var empty := Label.new()
        empty.text = "لا يوجد أعضاء مطابقون للبحث أو الفلتر."
        roster_column.add_child(empty)
    for member in members:
        var card := PanelContainer.new()
        var row := VBoxContainer.new()
        card.add_child(row)
        var name := Label.new()
        name.text = str(member.get("character_name", "لا يوجد اسم"))
        name.add_theme_font_size_override("font_size", 16)
        row.add_child(name)
        var details := Label.new()
        details.text = "%s • رتبة %d • %s%s" % [
            str(member.get("rank_name", "غير محدد")),
            int(member.get("rank_number", 0)),
            "متصل" if bool(member.get("online", false)) else "غير متصل",
            " • في الخدمة" if bool(member.get("on_duty", false)) else ""
        ]
        row.add_child(details)
        var reprimands := Label.new()
        reprimands.text = "التوبيخات: %d / 3" % int(member.get("reprimands", 0))
        row.add_child(reprimands)
        var target_id := int(member.get("target_account_id", 0))
        if target_id > 0:
            var actions := HBoxContainer.new()
            var action_labels := {"promote":"ترقية", "demote":"تخفيض", "reprimand":"توبيخ", "expel":"طرد"}
            var allowed: Array = member.get("allowed_actions", []) if member.get("allowed_actions", []) is Array else []
            for action_key in allowed:
                var action_button := Button.new()
                action_button.text = str(action_labels.get(str(action_key), str(action_key)))
                action_button.pressed.connect(_open_member_action.bind(str(action_key), target_id, str(member.get("character_name", ""))))
                actions.add_child(action_button)
            row.add_child(actions)
        roster_column.add_child(card)


func _open_member_action(action: String, target_id: int, display_name: String) -> void:
    pending_action = action
    pending_target_account_id = target_id
    reason_input.text = ""
    target_account_input.visible = false
    var labels := {"promote":"ترقية", "demote":"تخفيض", "reprimand":"توبيخ", "expel":"طرد"}
    action_dialog.title = str(labels.get(action, "إجراء"))
    action_dialog.dialog_text = "الإجراء على: %s\\nاكتب السبب:" % display_name
    action_dialog.popup_centered()


func _open_add_member() -> void:
    pending_action = "add"
    pending_target_account_id = 0
    target_account_input.text = ""
    target_account_input.visible = true
    reason_input.text = ""
    action_dialog.title = "إضافة عضو جديد"
    action_dialog.dialog_text = "أدخل رقم حساب اللاعب داخل هذا السيرفر ثم اكتب سبب الإضافة:"
    action_dialog.popup_centered()


func _show_audit() -> void:
    audit_column.visible = true
    for child in audit_column.get_children():
        child.queue_free()
    var loading := Label.new()
    loading.text = "جارٍ تحميل سجل القيادة..."
    audit_column.add_child(loading)
    var err := ApiClient.fetch_v42_faction_audit(50)
    if err != OK:
        loading.text = "تعذر إرسال طلب السجل: " + str(err)

func _submit_member_action() -> void:
    var reason := reason_input.text.strip_edges()
    if pending_action == "add":
        pending_target_account_id = int(target_account_input.text.strip_edges())
    if pending_target_account_id <= 0 or reason.length() < 5:
        status_label.text = "تحقق من رقم الحساب واكتب سبباً لا يقل عن 5 أحرف."
        return
    var err := ApiClient.manage_v42_faction_member(pending_action, pending_target_account_id, reason)
    if err != OK:
        status_label.text = "تعذر إرسال الإجراء: " + str(err)
