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
var self_resign_button: Button
var self_leave_button: Button
var self_leave_status_button: Button
var self_initial_dialog: ConfirmationDialog
var self_final_dialog: ConfirmationDialog
var leave_requests_button: Button
var leave_requests_column: VBoxContainer
var leave_review_dialog: ConfirmationDialog
var leave_duration_option: OptionButton
var leave_review_request_id := 0
var leave_review_decision := "approve"
var resignation_intent_id := 0
var leave_intent_id := 0
var _self_flow_busy := false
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
    var self_actions := HBoxContainer.new()
    self_resign_button = Button.new()
    self_resign_button.text = "استقالة"
    self_resign_button.pressed.connect(_open_self_resignation_confirmation)
    self_actions.add_child(self_resign_button)
    self_leave_button = Button.new()
    self_leave_button.text = "طلب إجازة"
    self_leave_button.pressed.connect(_begin_leave_request_wait)
    self_actions.add_child(self_leave_button)
    self_leave_status_button = Button.new()
    self_leave_status_button.text = "حالة الإجازة"
    self_leave_status_button.pressed.connect(_refresh_own_leave_status)
    self_resign_button.visible = false
    self_leave_button.visible = false
    column.add_child(self_actions)
    self_leave_status_button.visible = false
    column.add_child(self_leave_status_button)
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
    leave_requests_button = Button.new()
    leave_requests_button.text = "طلبات إجازات الأعضاء"
    leave_requests_button.visible = false
    leave_requests_button.pressed.connect(_show_leave_requests)
    column.add_child(leave_requests_button)
    leave_requests_column = VBoxContainer.new()
    leave_requests_column.visible = false
    column.add_child(leave_requests_column)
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

    self_initial_dialog = ConfirmationDialog.new()
    self_initial_dialog.title = "تأكيد طلب الاستقالة"
    self_initial_dialog.dialog_text = "هل أنت متأكد أنك تريد الاستقالة؟ ستبدأ مهلة انتظار 20 ثانية، وبعدها سيظهر تأكيد أخير قبل إنهاء عضويتك وإعادتك إلى الحالة المدنية."
    self_initial_dialog.confirmed.connect(_start_self_resignation)
    self_initial_dialog.canceled.connect(_cancel_self_action_flow)
    add_child(self_initial_dialog)
    self_final_dialog = ConfirmationDialog.new()
    self_final_dialog.title = "التأكيد النهائي للاستقالة"
    self_final_dialog.dialog_text = "انتهت مهلة الانتظار. هل تؤكد الآن الاستقالة نهائياً؟ سيتم تسجيلها فوراً في دفتر سجل عملك."
    self_final_dialog.confirmed.connect(_confirm_self_resignation)
    self_final_dialog.canceled.connect(_cancel_self_action_flow)
    add_child(self_final_dialog)
    leave_review_dialog = ConfirmationDialog.new()
    leave_review_dialog.title = "قرار طلب الإجازة"
    leave_review_dialog.confirmed.connect(_submit_leave_decision)
    leave_duration_option = OptionButton.new()
    leave_duration_option.add_item("12 ساعة", 43200)
    leave_duration_option.add_item("24 ساعة", 86400)
    leave_duration_option.add_item("3 أيام", 259200)
    leave_review_dialog.add_child(leave_duration_option)
    add_child(leave_review_dialog)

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
    ApiClient.fetch_v40_faction_profile()
    ApiClient.fetch_v41_faction_progression()
    ApiClient.fetch_v41_faction_service_points_ledger(10)
    var status := str(status_filter.get_item_metadata(status_filter.selected))
    var sorting := str(sort_filter.get_item_metadata(sort_filter.selected))
    var err := ApiClient.fetch_v41_faction_members(search_input.text, status, sorting, _page, 25)
    if err != OK:
        _busy = false
        status_label.text = "تعذر إرسال الطلب: " + str(err)

func _change_page(delta: int) -> void:
    var target := _page + delta
    if target < 1 or target > _pages:
        return
    _page = target
    _refresh()

func _on_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "v42_self_resignation_start":
        if success:
            resignation_intent_id = int(payload.get("intent_id", 0))
            _run_resignation_countdown()
        else:
            _self_flow_busy = false
            status_label.text = "تعذر بدء الاستقالة: " + str(payload.get("detail", "تعذر التنفيذ"))
        return
    if operation == "v42_self_resignation_confirm":
        _self_flow_busy = false
        if success:
            GameCore.profile.faction = "Civilian"
            GameCore.profile.faction_id = "civilian"
            GameCore.profile.rank = 0
            GameCore.profile.faction_rank = 0
            GameCore.profile.faction_on_duty = false
            GameCore.save_local()
            status_label.text = "تمت استقالتك بنجاح، وأصبحت مدنياً. سُجلت الاستقالة مباشرة في دفتر سجل عملك."
            self_resign_button.visible = false
            self_leave_button.visible = false
            leave_requests_button.visible = false
            panel.visible = false
        else:
            status_label.text = "لم تكتمل الاستقالة: " + str(payload.get("detail", "تعذر التنفيذ"))
        return
    if operation == "v42_faction_leave_me":
        if success:
            var leave_status := str(payload.get("status", "none"))
            if leave_status == "pending":
                status_label.text = "طلب إجازتك قيد انتظار موافقة القائد أو أحد نوابه."
            elif leave_status == "approved":
                var ends_at := int(payload.get("ends_at", 0))
                if ends_at > int(Time.get_unix_time_from_system()):
                    status_label.text = "إجازتك معتمدة لمدة %d ساعة، وتنتهي عند الموعد المسجل." % int(payload.get("duration_hours", 0))
                else:
                    status_label.text = "انتهت إجازتك المعتمدة؛ يمكنك العودة إلى الدوام."
            elif leave_status == "rejected":
                status_label.text = "تم رفض طلب الإجازة. يمكنك تقديم طلب جديد لاحقاً."
            else:
                status_label.text = "لا يوجد طلب إجازة مسجل حالياً."
        else:
            status_label.text = "تعذر جلب حالة الإجازة: " + str(payload.get("detail", ""))
        return
    if operation == "v42_faction_leave_start":
        if success:
            leave_intent_id = int(payload.get("intent_id", 0))
            _run_leave_request_countdown()
        else:
            _self_flow_busy = false
            status_label.text = "تعذر بدء طلب الإجازة: " + str(payload.get("detail", "تعذر التنفيذ"))
        return
    if operation == "v42_faction_leave_confirm":
        _self_flow_busy = false
        if success:
            status_label.text = "تم إرسال طلب الإجازة إلى القائد ونوابه. انتظر قرارهم؛ لم تبدأ الإجازة بعد."
        else:
            status_label.text = "تعذر تأكيد طلب الإجازة: " + str(payload.get("detail", "تعذر التنفيذ"))
        return
    if operation == "v42_faction_leave_requests":
        _render_leave_requests(success, payload)
        return
    if operation == "v42_faction_leave_decision":
        if success:
            status_label.text = "تم حفظ قرار الإجازة وتسجيله في سجل الفصيل."
            _show_leave_requests()
        else:
            status_label.text = "تعذر حفظ قرار الإجازة: " + str(payload.get("detail", "تعذر التنفيذ"))
        return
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
    if operation.begins_with("v42_faction_member_"):
        _busy = false
        if success:
            var expelled := bool(payload.get("expelled", false))
            var third_reprimand := expelled and payload.has("reprimands")
            if third_reprimand:
                status_label.text = "تم طرد العضو تلقائياً بعد التوبيخ الثالث."
            elif bool(payload.get("permanent", false)):
                status_label.text = "تم الطرد النهائي وتسجيل ملخص السبب في دفتر سجل العمل؛ العودة إلى هذا الفصيل ممنوعة."
            elif bool(payload.get("resigned", false)):
                status_label.text = "تم تسجيل استقالة اللاعب وإنهاء خدمته وحفظ السبب في دفتر سجل العمل."
            elif expelled:
                status_label.text = "تم طرد العضو من الفصيل وتسجيل السبب في دفتر سجل العمل."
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
                point_text += " / %d • المتبقي: %d • التقدم: %d%%" % [
                    int(payload.get("next_rank_required_points", 0)),
                    int(payload.get("points_remaining", 0)),
                    int(payload.get("progress_percent", 0))
                ]
                point_text += "\nأعضاء الفصيل: %d • متصل الآن: %d" % [
                    int(payload.get("member_count_total", 0)),
                    int(payload.get("member_count_online", 0))
                ]
                var required_qualification := str(payload.get("next_rank_required_qualification_name", ""))
                if not required_qualification.is_empty():
                    point_text += "\nالتأهيل المطلوب: %s — %s" % [
                        required_qualification,
                        "مكتمل" if bool(payload.get("next_rank_qualification_completed", false)) else "لم تجتز الاختبار بعد"
                    ]
                if bool(payload.get("promotion_eligible", false)):
                    point_text += "\nاكتملت النقاط والكفاءة — بانتظار قرار القائد أو النواب"
            elif next_rank == null:
                point_text += "\nوصلت إلى أعلى رتبة في السلم."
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
                var qualification_name := str(rank_row.get("required_qualification_name", ""))
                var qualification_status := ""
                if not qualification_name.is_empty():
                    qualification_status = " • تأهيل: %s %s" % [qualification_name, "✓" if bool(rank_row.get("qualification_completed", false)) else "🔒"]
                rank_line.text = "%s  %02d  %s%s%s" % [marker, int(rank_row.get("rank_number", 0)), str(rank_row.get("rank_name", "")), required, qualification_status]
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
    var actor_rank := int(payload.get("actor_rank", -1))
    self_resign_button.visible = actor_rank >= 0
    self_leave_button.visible = actor_rank >= 0
    self_leave_status_button.visible = actor_rank >= 0
    _refresh_own_leave_status()
    leave_requests_button.visible = actor_rank >= 11
    if actor_rank >= 11:
        _show_leave_requests()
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
            var action_labels := {"promote":"ترقية", "demote":"تخفيض", "reprimand":"توبيخ", "resign":"تسجيل استقالة", "expel":"طرد عادي", "expel_permanent":"طرد نهائي"}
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
    var labels := {"promote":"ترقية", "demote":"تخفيض", "reprimand":"توبيخ", "resign":"تسجيل استقالة اللاعب", "expel":"طرد عادي", "expel_permanent":"طرد نهائي"}
    action_dialog.title = str(labels.get(action, "إجراء"))
    if action == "expel_permanent":
        reason_input.placeholder_text = "ملخص سبب الطرد النهائي في جملة واحدة (5–180 حرفاً)"
        action_dialog.dialog_text = "الطرد النهائي على: %s\nاكتب ملخص السبب في جملة واحدة؛ سيُحفظ في دفتر سجل العمل ويُمنع اللاعب من العودة لهذا الفصيل." % display_name
    else:
        reason_input.placeholder_text = "سبب واضح لا يقل عن 5 أحرف"
        action_dialog.dialog_text = "الإجراء على: %s\nاكتب السبب:" % display_name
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
    if pending_action == "expel_permanent":
        var endings := reason.count(".") + reason.count("!") + reason.count("?") + reason.count("؟")
        if reason.contains("\n") or reason.contains("\r") or reason.length() > 180 or endings > 1:
            status_label.text = "اكتب ملخص السبب في جملة واحدة فقط، بحد أقصى 180 حرفاً."
            return
    var err := ApiClient.manage_v42_faction_member(pending_action, pending_target_account_id, reason)
    if err != OK:
        status_label.text = "تعذر إرسال الإجراء: " + str(err)



func _open_self_resignation_confirmation() -> void:
    if _self_flow_busy:
        return
    self_initial_dialog.popup_centered()


func _start_self_resignation() -> void:
    if _self_flow_busy:
        return
    _self_flow_busy = true
    status_label.text = "جارٍ تسجيل بداية مهلة الاستقالة..."
    var err := ApiClient.start_v42_self_resignation()
    if err != OK:
        _self_flow_busy = false
        status_label.text = "تعذر بدء الاستقالة: " + str(err)


func _run_resignation_countdown() -> void:
    for remaining in range(20, 0, -1):
        status_label.text = "مهلة تأكيد الاستقالة: %d ثانية. يمكنك إلغاء العملية بإغلاق اللوحة." % remaining
        await get_tree().create_timer(1.0).timeout
    status_label.text = "انتهت مهلة الانتظار. راجع التأكيد النهائي للاستقالة."
    self_final_dialog.popup_centered()


func _confirm_self_resignation() -> void:
    if resignation_intent_id <= 0:
        _self_flow_busy = false
        status_label.text = "انتهت جلسة تأكيد الاستقالة؛ ابدأ من جديد."
        return
    var err := ApiClient.confirm_v42_self_resignation(resignation_intent_id)
    if err != OK:
        _self_flow_busy = false
        status_label.text = "تعذر إرسال التأكيد النهائي: " + str(err)


func _begin_leave_request_wait() -> void:
    if _self_flow_busy:
        return
    _self_flow_busy = true
    status_label.text = "جارٍ بدء مهلة طلب الإجازة الآمنة..."
    var err := ApiClient.start_v42_faction_leave()
    if err != OK:
        _self_flow_busy = false
        status_label.text = "تعذر بدء طلب الإجازة: " + str(err)


func _run_leave_request_countdown() -> void:
    for remaining in range(20, 0, -1):
        status_label.text = "قبل تأكيد طلب الإجازة، انتظر %d ثانية..." % remaining
        await get_tree().create_timer(1.0).timeout
    status_label.text = "انتهى الانتظار. أكد إرسال طلب الإجازة إلى القائد ونوابه."
    if self_initial_dialog.confirmed.is_connected(_start_self_resignation):
        self_initial_dialog.confirmed.disconnect(_start_self_resignation)
    if not self_initial_dialog.confirmed.is_connected(_submit_leave_request):
        self_initial_dialog.confirmed.connect(_submit_leave_request)
    self_initial_dialog.title = "تأكيد طلب الإجازة"
    self_initial_dialog.dialog_text = "هل تؤكد إرسال طلب الإجازة؟ لن تبدأ الإجازة إلا بعد موافقة القائد أو أحد نوابه وتحديد المدة."
    self_initial_dialog.popup_centered()


func _submit_leave_request() -> void:
    self_initial_dialog.confirmed.disconnect(_submit_leave_request)
    self_initial_dialog.confirmed.connect(_start_self_resignation)
    self_initial_dialog.title = "تأكيد طلب الاستقالة"
    self_initial_dialog.dialog_text = "هل أنت متأكد أنك تريد الاستقالة؟ ستبدأ مهلة انتظار 20 ثانية، وبعدها سيظهر تأكيد أخير قبل إنهاء عضويتك وإعادتك إلى الحالة المدنية."
    if leave_intent_id <= 0:
        _self_flow_busy = false
        status_label.text = "انتهت مهلة طلب الإجازة؛ ابدأ من جديد."
        return
    var err := ApiClient.confirm_v42_faction_leave(leave_intent_id)
    if err != OK:
        _self_flow_busy = false
        status_label.text = "تعذر إرسال تأكيد طلب الإجازة: " + str(err)
    else:
        status_label.text = "جارٍ تأكيد طلب الإجازة..."


func _show_leave_requests() -> void:
    leave_requests_column.visible = true
    for child in leave_requests_column.get_children():
        child.queue_free()
    var loading := Label.new()
    loading.text = "جارٍ تحميل طلبات الإجازة..."
    leave_requests_column.add_child(loading)
    var err := ApiClient.fetch_v42_faction_leave_requests()
    if err != OK:
        loading.text = "تعذر إرسال طلبات الإجازة: " + str(err)


func _render_leave_requests(success: bool, payload: Dictionary) -> void:
    for child in leave_requests_column.get_children():
        child.queue_free()
    leave_requests_column.visible = true
    if not success:
        var error_line := Label.new()
        error_line.text = "تعذر تحميل طلبات الإجازة: " + str(payload.get("detail", ""))
        leave_requests_column.add_child(error_line)
        return
    var requests: Array = payload.get("requests", []) if payload.get("requests", []) is Array else []
    if requests.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد طلبات إجازة معلقة."
        leave_requests_column.add_child(empty)
        return
    for item in requests:
        var card := PanelContainer.new()
        var row := VBoxContainer.new()
        card.add_child(row)
        var who := Label.new()
        who.text = "%s • طلب إجازة" % str(item.get("character_name", "لاعب"))
        row.add_child(who)
        var actions := HBoxContainer.new()
        var approve := Button.new()
        approve.text = "قبول وتحديد المدة"
        approve.pressed.connect(_open_leave_review.bind(int(item.get("id", 0)), "approve", str(item.get("character_name", ""))))
        actions.add_child(approve)
        var reject := Button.new()
        reject.text = "رفض"
        reject.pressed.connect(_open_leave_review.bind(int(item.get("id", 0)), "reject", str(item.get("character_name", ""))))
        actions.add_child(reject)
        row.add_child(actions)
        leave_requests_column.add_child(card)


func _open_leave_review(request_id: int, decision: String, display_name: String) -> void:
    leave_review_request_id = request_id
    leave_review_decision = decision
    leave_review_dialog.title = "قرار إجازة • " + display_name
    if decision == "approve":
        leave_duration_option.visible = true
        leave_review_dialog.dialog_text = "اختر مدة الإجازة قبل الموافقة:"
    else:
        leave_duration_option.visible = false
        leave_review_dialog.dialog_text = "هل تؤكد رفض طلب الإجازة؟"
    leave_review_dialog.popup_centered()


func _submit_leave_decision() -> void:
    if leave_review_request_id <= 0:
        return
    var duration := int(leave_duration_option.get_item_id(leave_duration_option.selected)) if leave_review_decision == "approve" else 0
    var err := ApiClient.decide_v42_faction_leave_request(leave_review_request_id, leave_review_decision, duration)
    if err != OK:
        status_label.text = "تعذر إرسال قرار الإجازة: " + str(err)



func _cancel_self_action_flow() -> void:
    _self_flow_busy = false
    if self_initial_dialog.confirmed.is_connected(_submit_leave_request):
        self_initial_dialog.confirmed.disconnect(_submit_leave_request)
    if not self_initial_dialog.confirmed.is_connected(_start_self_resignation):
        self_initial_dialog.confirmed.connect(_start_self_resignation)
    self_initial_dialog.title = "تأكيد طلب الاستقالة"
    self_initial_dialog.dialog_text = "هل أنت متأكد أنك تريد الاستقالة؟ ستبدأ مهلة انتظار 20 ثانية، وبعدها سيظهر تأكيد أخير قبل إنهاء عضويتك وإعادتك إلى الحالة المدنية."
    status_label.text = "تم إلغاء العملية؛ لم تتغير عضويتك في الفصيل."


func _refresh_own_leave_status() -> void:
    var err := ApiClient.fetch_v42_faction_leave_status()
    if err != OK:
        status_label.text = "تعذر إرسال طلب تحديث حالة الإجازة: " + str(err)
