extends CanvasLayer
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")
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
var career_label: Label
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
var faction_xp_progress: ProgressBar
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
var leadership_report_button: Button
var leadership_report_column: VBoxContainer
var unit_center_button: Button
var unit_center_column: VBoxContainer
var pending_action := ""
var pending_target_account_id := 0
var uniform_status_label: Label
var task_board_column: VBoxContainer
var task_board_status: Label
var task_report_dialog: AcceptDialog
var task_report_input: LineEdit
var pending_task_id := 0
var pending_task_mode := ""

func _ready() -> void:
    layer = 46
    ApiClient.request_finished.connect(_on_api_result)
    _build_ui()
    UI_THEME.apply(self, "", true)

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
    var career_title := Label.new()
    career_title.text = "الملف المهني وسجل الدوام"
    career_title.add_theme_font_size_override("font_size", 17)
    column.add_child(career_title)
    career_label = Label.new()
    career_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    career_label.text = "يُحمّل سجل الخدمة والراتب من الخادم."
    column.add_child(career_label)
    var career_refresh := Button.new()
    career_refresh.text = "تحديث الملف المهني"
    career_refresh.pressed.connect(_refresh_career)
    column.add_child(career_refresh)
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
    faction_xp_progress = ProgressBar.new()
    faction_xp_progress.custom_minimum_size = Vector2(0, 14)
    faction_xp_progress.show_percentage = false
    faction_xp_progress.visible = false
    column.add_child(faction_xp_progress)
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

    var task_title := Label.new()
    task_title.text = "مركز المهام والعمليات"
    task_title.add_theme_font_size_override("font_size", 18)
    column.add_child(task_title)
    task_board_status = Label.new()
    task_board_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    task_board_status.text = "تُحمّل المهام المعتمدة من الخادم."
    column.add_child(task_board_status)
    var task_refresh := Button.new()
    task_refresh.text = "تحديث مهام الفصيل"
    task_refresh.pressed.connect(_refresh_task_board)
    column.add_child(task_refresh)
    task_board_column = VBoxContainer.new()
    task_board_column.add_theme_constant_override("separation", 6)
    column.add_child(task_board_column)
    task_report_dialog = AcceptDialog.new()
    task_report_dialog.title = "تقرير المهمة"
    task_report_dialog.dialog_text = "اكتب تقريراً واضحاً عن التنفيذ أو سبب قرار المراجعة:"
    task_report_input = LineEdit.new()
    task_report_input.placeholder_text = "التقرير / سبب القرار (5 أحرف على الأقل)"
    task_report_input.custom_minimum_size = Vector2(320, 44)
    task_report_dialog.add_child(task_report_input)
    task_report_dialog.confirmed.connect(_submit_task_report)
    add_child(task_report_dialog)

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
    leadership_report_button = Button.new()
    leadership_report_button.text = "تقرير أداء أعضاء الفصيل"
    leadership_report_button.visible = false
    leadership_report_button.pressed.connect(_show_leadership_report)
    column.add_child(leadership_report_button)
    leadership_report_column = VBoxContainer.new()
    leadership_report_column.visible = false
    leadership_report_column.add_theme_constant_override("separation", 5)
    column.add_child(leadership_report_column)
    unit_center_button = Button.new()
    unit_center_button.text = "مركز قيادة الوحدات"
    unit_center_button.visible = false
    unit_center_button.pressed.connect(_show_unit_center)
    column.add_child(unit_center_button)
    unit_center_column = VBoxContainer.new()
    unit_center_column.visible = false
    unit_center_column.add_theme_constant_override("separation", 7)
    column.add_child(unit_center_column)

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

func open_panel() -> void:
    if not is_instance_valid(panel):
        return
    panel.visible = true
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
    _refresh_career()
    ApiClient.fetch_v41_faction_service_points_ledger(10)
    _refresh_task_board()
    var status := str(status_filter.get_item_metadata(status_filter.selected))
    var sorting := str(sort_filter.get_item_metadata(sort_filter.selected))
    var err := ApiClient.fetch_v41_faction_members(search_input.text, status, sorting, _page, 25)
    if err != OK:
        _busy = false
        status_label.text = "تعذر إرسال الطلب: " + str(err)

func _refresh_career() -> void:
    if ApiClient.access_token.is_empty():
        return
    var err := ApiClient.fetch_v41_faction_career(12)
    if err != OK:
        career_label.text = "تعذر طلب الملف المهني: " + str(err)

func _change_page(delta: int) -> void:
    var target := _page + delta
    if target < 1 or target > _pages:
        return
    _page = target
    _refresh()

func _on_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "v27_faction_unit_update":
        if success:
            status_label.text = "تم تحديث وحدة العضو وتسجيل الإجراء في سجل الفصيل."
            _show_unit_center()
        else:
            status_label.text = "تعذر تغيير الوحدة: " + str(payload.get("detail", payload.get("http_status", "")))
        return
    if operation == "v41_faction_units":
        for child in unit_center_column.get_children():
            child.queue_free()
        unit_center_column.visible = true
        if not success:
            var unit_error := Label.new()
            unit_error.text = "تعذر تحميل مركز الوحدات: " + str(payload.get("detail", ""))
            unit_center_column.add_child(unit_error)
            return
        var unit_title := Label.new()
        unit_title.text = "هيكل الوحدات • %s • %d عضواً" % [str(payload.get("faction_name", "الفصيل")), int(payload.get("total_members", 0))]
        unit_title.add_theme_font_size_override("font_size", 16)
        unit_center_column.add_child(unit_title)
        var unit_rows: Array = payload.get("units", []) if payload.get("units", []) is Array else []
        for unit_data in unit_rows:
            if not unit_data is Dictionary:
                continue
            var unit_card := PanelContainer.new()
            var unit_box := VBoxContainer.new()
            unit_box.add_theme_constant_override("separation", 3)
            unit_card.add_child(unit_box)
            var unit_heading := Label.new()
            unit_heading.text = "%s  •  %d عضو" % [_unit_display_name(str(unit_data.get("unit_id", "general"))), int(unit_data.get("member_count", 0))]
            unit_heading.add_theme_font_size_override("font_size", 15)
            unit_box.add_child(unit_heading)
            var tasks: Dictionary = unit_data.get("tasks", {}) if unit_data.get("tasks", {}) is Dictionary else {}
            var unit_stats := Label.new()
            unit_stats.text = "متصلون: %d • في الخدمة: %d • خارج الخدمة: %d\nالمهام: مفتوحة %d • مستلمة %d • مراجعة %d • مكتملة %d" % [
                int(unit_data.get("online", 0)), int(unit_data.get("on_duty", 0)), int(unit_data.get("off_duty", 0)),
                int(tasks.get("open", 0)), int(tasks.get("claimed", 0)), int(tasks.get("review", 0)), int(tasks.get("completed", 0))
            ]
            unit_stats.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            unit_box.add_child(unit_stats)
            var unit_members: Array = unit_data.get("members", []) if unit_data.get("members", []) is Array else []
            for member_data in unit_members:
                if not member_data is Dictionary:
                    continue
                var member_line := Label.new()
                member_line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
                member_line.text = "%s • %s • %s • %s" % [
                    str(member_data.get("character_name", "عضو")),
                    str(member_data.get("rank_name", "")),
                    "متصل" if bool(member_data.get("online", false)) else "غير متصل",
                    "في الخدمة" if bool(member_data.get("on_duty", false)) else "خارج الخدمة"
                ]
                unit_box.add_child(member_line)
                if bool(member_data.get("can_assign_unit", false)):
                    var assignment_row := HBoxContainer.new()
                    var unit_picker := OptionButton.new()
                    unit_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
                    var selected_option := 0
                    for option_index in range(unit_rows.size()):
                        var option_data: Dictionary = unit_rows[option_index]
                        var option_id := str(option_data.get("unit_id", "general"))
                        unit_picker.add_item(_unit_display_name(option_id))
                        unit_picker.set_item_metadata(option_index, option_id)
                        if option_id == str(member_data.get("unit_id", "general")):
                            selected_option = option_index
                    if unit_picker.item_count > 0:
                        unit_picker.select(selected_option)
                    assignment_row.add_child(unit_picker)
                    var assign_button := Button.new()
                    assign_button.text = "تعيين الوحدة"
                    assign_button.pressed.connect(_assign_member_unit.bind(int(member_data.get("account_id", 0)), unit_picker))
                    assignment_row.add_child(assign_button)
                    unit_box.add_child(assignment_row)
            unit_center_column.add_child(unit_card)
        return
    if operation == "v41_faction_leadership_report":
        for child in leadership_report_column.get_children():
            child.queue_free()
        leadership_report_column.visible = true
        if not success:
            var report_error := Label.new()
            report_error.text = "تعذر تحميل تقرير الأداء: " + str(payload.get("detail", ""))
            leadership_report_column.add_child(report_error)
            return
        var report_title := Label.new()
        report_title.text = "تقرير الأداء المهني • %d عضواً" % int(payload.get("total_members", 0))
        report_title.add_theme_font_size_override("font_size", 16)
        leadership_report_column.add_child(report_title)
        var report_note := Label.new()
        report_note.text = "ترتيب المؤشرات حسب نقاط الخدمة ثم XP ثم الدوام. هذه بيانات متابعة وليست ترقية تلقائية."
        report_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        leadership_report_column.add_child(report_note)
        var report_members: Array = payload.get("members", []) if payload.get("members", []) is Array else []
        if report_members.is_empty():
            var no_members := Label.new()
            no_members.text = "لا توجد سجلات أداء لعرضها حالياً."
            leadership_report_column.add_child(no_members)
        for index in range(report_members.size()):
            var item: Dictionary = report_members[index]
            var online_text := "متصل" if bool(item.get("online", false)) else "غير متصل"
            var duty_text := "في الخدمة" if bool(item.get("on_duty", false)) else "خارج الخدمة"
            var seconds := int(item.get("recorded_duty_seconds", 0))
            var performance_line := Label.new()
            performance_line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            performance_line.text = "%d. %s • %s • %s\n%s | نقاط الخدمة: %d • XP: %d\nالدوام المسجل: %d س %d د • الإنذارات: %d • إجراءات القيادة: %d" % [
                index + 1, str(item.get("character_name", "عضو")), str(item.get("rank_name", "")),
                online_text, duty_text, int(item.get("service_points", 0)), int(item.get("faction_xp", 0)),
                int(seconds / 3600), int((seconds % 3600) / 60),
                int(item.get("reprimands", 0)), int(item.get("leadership_actions", 0))
            ]
            leadership_report_column.add_child(performance_line)
        return
    if operation == "v41_faction_career":
        if not success:
            career_label.text = "تعذر تحميل الملف المهني: " + str(payload.get("detail", payload.get("http_status", "خطأ غير معروف")))
            return
        var total_seconds := int(payload.get("total_recorded_duty_seconds", 0))
        var total_hours := int(total_seconds / 3600)
        var total_minutes := int((total_seconds % 3600) / 60)
        var elapsed := int(payload.get("active_elapsed_seconds", 0))
        var elapsed_text := "%d ساعة و%d دقيقة" % [int(elapsed / 3600), int((elapsed % 3600) / 60)]
        var duty_state := "على رأس العمل" if bool(payload.get("on_duty", false)) else "خارج الخدمة"
        career_label.text = "الحالة: %s • الرتبة: %s (%d)\nمدة الدوام الحالي: %s\nإجمالي الدوام المسجل: %d ساعة و%d دقيقة\nراتب كل 30 دقيقة: %s$ • خبرة كل 30 دقيقة: %s XP\nخبرة الفصيل الحالية: %s XP" % [
            duty_state, str(payload.get("rank_name", "غير محدد")), int(payload.get("rank_number", 0)),
            elapsed_text, total_hours, total_minutes,
            str(payload.get("salary_per_30_minutes", "—")), str(payload.get("xp_per_30_minutes", "—")),
            str(payload.get("faction_xp", 0))
        ]
        var last_salary := int(payload.get("last_salary_at", 0))
        if last_salary > 0:
            career_label.text += "\nآخر تحديث لعداد الراتب: " + Time.get_datetime_string_from_unix_time(last_salary)
        var attendance: Array = payload.get("attendance", []) if payload.get("attendance", []) is Array else []
        career_label.text += "\nآخر سجلات الدوام:"
        if attendance.is_empty():
            career_label.text += "\nلا توجد جلسات دوام مسجلة بعد."
        else:
            for session in attendance.slice(0, 5):
                var started := int(session.get("started_at", 0))
                var ended := int(session.get("ended_at", 0))
                var duration := int(session.get("duration_seconds", 0))
                var session_state := "مفتوح" if ended <= 0 else "منتهٍ"
                career_label.text += "\n• %s — %d د %s" % [
                    Time.get_datetime_string_from_unix_time(started), int(duration / 60), session_state
                ]
        return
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
    if operation == "v27_faction_tasks":
        _render_task_board(success, payload)
        return
    if operation == "v27_faction_task_claim":
        if success:
            task_board_status.text = "تم استلام المهمة. نفّذ نشاطها داخل نظام الفصيل ثم أرسل تقريرك."
            _refresh_task_board()
        else:
            task_board_status.text = "تعذر استلام المهمة: " + str(payload.get("detail", ""))
        return
    if operation == "v27_faction_task_complete":
        if success:
            task_board_status.text = "تم إرسال تقرير المهمة إلى المراجعة القيادية؛ لا تُمنح النقاط قبل الاعتماد."
            _refresh_task_board()
            ApiClient.fetch_v41_faction_progression()
            ApiClient.fetch_v41_faction_service_points_ledger(10)
        else:
            task_board_status.text = "تعذر إرسال المهمة: " + str(payload.get("detail", ""))
        return
    if operation == "v27_faction_task_review":
        if success:
            task_board_status.text = "تم تسجيل قرار المراجعة في سجل الفصيل."
            _refresh_task_board()
            ApiClient.fetch_v41_faction_progression()
            ApiClient.fetch_v41_faction_service_points_ledger(10)
        else:
            task_board_status.text = "تعذر حفظ قرار المراجعة: " + str(payload.get("detail", ""))
        return
    if operation == "v41_faction_progression":
        if success:
            UI_THEME.apply(self, str(payload.get("faction_id", payload.get("faction_name", ""))), true)
            var rank_no := int(payload.get("rank_number", -1))
            var next_rank: Variant = payload.get("next_rank", null)
            var next_text := "أعلى رتبة" if next_rank == null else "الرتبة التالية: %s" % str(next_rank.get("rank_name", ""))
            var faction_xp := int(payload.get("faction_xp", 0))
            var next_xp := int(payload.get("next_rank_required_xp", 0))
            var service_points := int(payload.get("service_points", 0))
            var next_points := int(payload.get("next_rank_required_points", 0))
            var points_remaining := int(payload.get("points_remaining", 0))
            var required_qualification := str(payload.get("next_rank_required_qualification_name", ""))
            var qualification_completed := bool(payload.get("next_rank_qualification_completed", true))
            var xp_remaining := int(payload.get("xp_remaining", 0))
            var tasks_done := int(payload.get("unique_tasks_completed", 0))
            var tasks_required := int(payload.get("next_rank_required_tasks", 0))
            var tasks_remaining := int(payload.get("tasks_remaining", 0))
            var task_types_done := int(payload.get("unique_task_types_completed", 0))
            var task_types_required := int(payload.get("required_task_types", 0))
            var progress_text := "خبرة الفصيل: %s / %s XP" % [str(faction_xp), str(next_xp)]
            if next_rank != null:
                progress_text += " • متبقي %s XP" % str(xp_remaining)
                progress_text += "\nنقاط الخدمة: %d / %d • المتبقي: %d" % [service_points, next_points, points_remaining]
                progress_text += "\nمهام هذه الرتبة: %d / %d • أنواع المهام: %d / %d" % [tasks_done, tasks_required, task_types_done, task_types_required]
                if not required_qualification.is_empty():
                    progress_text += "\nالتأهيل المطلوب: %s • %s" % [required_qualification, "مكتمل" if qualification_completed else "غير مكتمل"]
                if bool(payload.get("succession_required", false)):
                    progress_text += "\nالرتبة 13 تتطلب تعييناً قيادياً منفصلاً."
                elif bool(payload.get("promotion_eligible", false)):
                    progress_text += "\nاكتملت النقاط والخبرة والمهام والتأهيل — بانتظار قرار القيادة."
                else:
                    progress_text += "\nاستوفِ نقاط الخدمة والخبرة والمهام والتأهيل لفتح أهلية الترقية."
            else:
                progress_text = "أعلى رتبة في السلم القيادي."
            progression_label.text = "رتبتك: %s ( %d )\n%s\n%s\nالترقية يقررها القائد يدوياً." % [str(payload.get("rank_name", "غير محدد")), rank_no, next_text, progress_text]
            faction_xp_progress.visible = next_rank != null
            if faction_xp_progress.visible:
                faction_xp_progress.max_value = max(1, next_xp)
                faction_xp_progress.value = min(faction_xp, faction_xp_progress.max_value)
            for child in rank_ladder_column.get_children():
                child.queue_free()
            var rank_rows: Array = payload.get("rank_catalog", []) if payload.get("rank_catalog", []) is Array else []
            var rank_distribution: Array = payload.get("rank_distribution", []) if payload.get("rank_distribution", []) is Array else []
            for rank_row in rank_rows:
                var rank_number := int(rank_row.get("rank_number", 0))
                var member_count := 0
                for distribution_row in rank_distribution:
                    if int(distribution_row.get("rank_number", -1)) == rank_number:
                        member_count = int(distribution_row.get("members", 0))
                        break
                var rank_line := Label.new()
                rank_line.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
                var is_current := bool(rank_row.get("is_current", false))
                var is_next := bool(rank_row.get("is_next", false))
                var marker := "★ الحالية" if is_current else ("◆ التالية" if is_next else "🔒 مقفلة")
                var required := " • %s XP • %s مهام" % [str(rank_row.get("required_xp", 0)), str(rank_row.get("required_unique_tasks", 0))] if rank_row.get("required_xp", null) != null else ""
                var points_value: Variant = rank_row.get("required_points", null)
                var points_text := " • %s نقطة خدمة" % str(points_value) if points_value != null else ""
                var qualification_name := str(rank_row.get("required_qualification_name", ""))
                var qualification_text := " • تأهيل: %s" % qualification_name if not qualification_name.is_empty() else ""
                rank_line.text = "%s  |  %02d — %s%s%s%s  |  👥 %d عضو" % [
                    marker, rank_number, str(rank_row.get("rank_name", "")), required, points_text, qualification_text, member_count
                ]
                rank_line.add_theme_font_size_override("font_size", 13 if not is_current else 15)
                if is_current:
                    rank_line.add_theme_color_override("font_color", UI_THEME.faction_accent(str(payload.get("faction_id", ""))))
                elif is_next:
                    rank_line.add_theme_color_override("font_color", UI_THEME.TEXT)
                else:
                    rank_line.add_theme_color_override("font_color", UI_THEME.MUTED)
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
                history_line.text = "+%d نقطة • %s • مرحلة الرتبة %d" % [int(entry.get("points", 0)), str(entry.get("source", "نشاط معتمد")), int(entry.get("rank_number", -1))]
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
    var leadership: Dictionary = payload.get("faction_totals", {}) if payload.get("faction_totals", {}) is Dictionary else {}
    summary_label.text = "%s\nإجمالي الأعضاء: %d • متصل: %d • غير متصل: %d\nعلى رأس العمل: %d • خارج الخدمة: %d\nالإنذارات المسجلة: %d" % [
        str(payload.get("faction_name", "الفصيل")),
        int(leadership.get("members", payload.get("total", 0))),
        int(leadership.get("online", payload.get("online", 0))),
        int(leadership.get("offline", payload.get("offline", 0))),
        int(leadership.get("on_duty", 0)),
        int(leadership.get("off_duty", 0)),
        int(leadership.get("reprimands", 0))
    ]
    var rank_summary: Array = leadership.get("rank_distribution", []) if leadership.get("rank_distribution", []) is Array else []
    if not rank_summary.is_empty():
        var rank_parts: PackedStringArray = []
        for rank_item in rank_summary:
            rank_parts.append("%s: %d" % [str(rank_item.get("rank_name", "رتبة")), int(rank_item.get("members", 0))])
        summary_label.text += "\nتوزيع الرتب: " + " • ".join(rank_parts)
    add_member_button.visible = bool(payload.get("can_add_members", false))
    audit_button.visible = bool(payload.get("can_read_audit", false))
    var actor_rank := int(payload.get("actor_rank", -1))
    self_resign_button.visible = actor_rank >= 0
    self_leave_button.visible = actor_rank >= 0
    self_leave_status_button.visible = actor_rank >= 0
    _refresh_own_leave_status()
    leave_requests_button.visible = actor_rank >= 11
    leadership_report_button.visible = actor_rank >= 11
    unit_center_button.visible = actor_rank >= 11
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


func _assign_member_unit(account_id: int, picker: OptionButton) -> void:
    if account_id <= 0 or picker.get_selected() < 0:
        status_label.text = "اختر عضواً ووحدة صحيحة."
        return
    var unit_id := str(picker.get_item_metadata(picker.get_selected()))
    var err := ApiClient.set_v27_faction_member_unit(account_id, unit_id)
    if err != OK:
        status_label.text = "تعذر إرسال تعيين الوحدة: " + str(err)
    else:
        status_label.text = "جارٍ اعتماد تعيين الوحدة من الخادم..."


func _unit_display_name(unit_id: String) -> String:
    var labels := {
        "general": "الوحدة العامة",
        "patrol": "الدوريات", "traffic": "شرطة المرور", "investigations": "التحقيقات والأدلة",
        "fto": "التدريب الميداني", "swat": "التدخل الخاص SWAT", "ufs": "الوحدات الخاصة",
        "infantry": "المشاة", "training": "التدريب العسكري", "base_security": "أمن القاعدة",
        "logistics": "الإمداد واللوجستيات", "operations": "العمليات",
        "personal_protection": "الحماية الشخصية", "government_protection": "حماية المنشآت الحكومية",
        "convoy": "تأمين المواكب", "ceremonial": "المراسم والتشريفات",
        "heavy_vehicles": "الآليات الثقيلة",
        "ambulance": "فرق الإسعاف", "emergency": "الطوارئ", "triage": "الفرز الطبي",
        "medical_center": "المركز الطبي", "transport": "النقل الطبي"
    }
    return str(labels.get(unit_id, unit_id.replace("_", " ").capitalize()))


func _show_unit_center() -> void:
    unit_center_column.visible = true
    for child in unit_center_column.get_children():
        child.queue_free()
    var loading := Label.new()
    loading.text = "جارٍ تحميل الوحدات والأعضاء والمهام من الخادم..."
    unit_center_column.add_child(loading)
    var err := ApiClient.fetch_v41_faction_units()
    if err != OK:
        loading.text = "تعذر إرسال طلب مركز الوحدات: " + str(err)


func _show_leadership_report() -> void:
    leadership_report_column.visible = true
    for child in leadership_report_column.get_children():
        child.queue_free()
    var loading := Label.new()
    loading.text = "جارٍ تحميل مؤشرات الأداء من الخادم..."
    leadership_report_column.add_child(loading)
    var err := ApiClient.fetch_v41_faction_leadership_report(50)
    if err != OK:
        loading.text = "تعذر إرسال طلب التقرير: " + str(err)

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


func _refresh_task_board() -> void:
    if not is_instance_valid(task_board_status):
        return
    if ApiClient.access_token.is_empty():
        task_board_status.text = "سجّل الدخول لعرض مهام فصيلك."
        return
    task_board_status.text = "جارٍ تحميل المهام وتسلسلها من الخادم..."
    var err := ApiClient.fetch_v27_faction_tasks()
    if err != OK:
        task_board_status.text = "تعذر إرسال طلب المهام: " + str(err)


func _render_task_board(success: bool, payload: Dictionary) -> void:
    for child in task_board_column.get_children():
        child.queue_free()
    if not success:
        task_board_status.text = "تعذر تحميل مهام الفصيل: " + str(payload.get("detail", ""))
        return
    var sequence: Dictionary = payload.get("task_sequence", {}) if payload.get("task_sequence", {}) is Dictionary else {}
    var total := int(sequence.get("total", 0))
    var completed := int(sequence.get("completed", 0))
    var next_task := str(sequence.get("next_task", ""))
    var duty_text := "على رأس العمل" if bool(payload.get("on_duty", false)) else "خارج الخدمة"
    task_board_status.text = "مسار المهام: %d / %d • %s" % [completed, total, duty_text]
    if not next_task.is_empty():
        task_board_status.text += "\nالمهمة التالية المطلوبة: " + next_task
    var tasks: Array = payload.get("tasks", []) if payload.get("tasks", []) is Array else []
    if tasks.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد مهام متاحة حالياً لهذا الفصيل أو الرتبة."
        task_board_column.add_child(empty)
        return
    for task in tasks:
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", UI_THEME._panel_style(UI_THEME.SURFACE, UI_THEME.faction_accent(str(payload.get("faction_id", "")))))
        var body := VBoxContainer.new()
        body.add_theme_constant_override("separation", 5)
        card.add_child(body)
        var heading := Label.new()
        heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        heading.text = str(task.get("title", "مهمة فصيل"))
        heading.add_theme_font_size_override("font_size", 15)
        body.add_child(heading)
        var status_key := str(task.get("status", "open"))
        var status_name: String = str({"open":"مفتوحة","claimed":"قيد التنفيذ","pending_review":"بانتظار مراجعة القيادة","completed":"مكتملة"}.get(status_key, status_key))
        var details := Label.new()
        details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        details.text = "%s • مكافأة %d نقطة • الحد الأدنى للرتبة %d" % [status_name, int(task.get("points_reward", 0)), int(task.get("min_rank", 0))]
        body.add_child(details)
        if bool(task.get("evidence_required", false)):
            var evidence := Label.new()
            evidence.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            evidence.text = "الدليل المطلوب: %s • %s" % [str(task.get("evidence_label", "حدث فعلي")), "متحقق" if bool(task.get("evidence_verified", false)) else "لم يتحقق بعد"]
            body.add_child(evidence)
        if bool(task.get("assigned_to_me", false)) and status_key == "claimed":
            var complete_button := Button.new()
            complete_button.text = "إرسال تقرير الإتمام"
            complete_button.pressed.connect(_open_task_report.bind(int(task.get("id", 0)), "complete"))
            body.add_child(complete_button)
        elif bool(task.get("available", false)) and status_key == "open":
            var claim_button := Button.new()
            claim_button.text = "استلام المهمة"
            claim_button.pressed.connect(_claim_task.bind(int(task.get("id", 0))))
            body.add_child(claim_button)
        if bool(task.get("review_available", false)) and status_key == "pending_review":
            var report := Label.new()
            report.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            report.text = "تقرير العضو: " + str(task.get("review_report", "لا يوجد تقرير"))
            body.add_child(report)
            var decisions := HBoxContainer.new()
            var approve := Button.new()
            approve.text = "اعتماد المهمة"
            approve.pressed.connect(_open_task_report.bind(int(task.get("id", 0)), "approve"))
            decisions.add_child(approve)
            var reject := Button.new()
            reject.text = "إرجاع المهمة"
            reject.pressed.connect(_open_task_report.bind(int(task.get("id", 0)), "reject"))
            decisions.add_child(reject)
            body.add_child(decisions)
        task_board_column.add_child(card)


func _claim_task(task_id: int) -> void:
    if task_id <= 0:
        return
    task_board_status.text = "جارٍ حجز المهمة..."
    var err := ApiClient.claim_v27_faction_task(task_id)
    if err != OK:
        task_board_status.text = "تعذر إرسال طلب الاستلام: " + str(err)


func _open_task_report(task_id: int, mode: String) -> void:
    if task_id <= 0:
        return
    pending_task_id = task_id
    pending_task_mode = mode
    task_report_input.text = ""
    task_report_dialog.title = "تقرير إتمام المهمة" if mode == "complete" else ("اعتماد المهمة" if mode == "approve" else "إرجاع المهمة")
    task_report_dialog.dialog_text = "اكتب تقرير التنفيذ:" if mode == "complete" else "اكتب سبب قرار القيادة:"
    task_report_dialog.popup_centered()


func _submit_task_report() -> void:
    var report := task_report_input.text.strip_edges()
    if pending_task_id <= 0 or report.length() < 5:
        task_board_status.text = "اكتب تقريراً أو سبباً من 5 أحرف على الأقل."
        return
    var err: Error = OK
    if pending_task_mode == "complete":
        err = ApiClient.complete_v27_faction_task(pending_task_id, report)
    else:
        err = ApiClient.review_v27_faction_task(pending_task_id, "approve" if pending_task_mode == "approve" else "reject", report)
    if err != OK:
        task_board_status.text = "تعذر إرسال العملية: " + str(err)
    else:
        task_board_status.text = "جارٍ إرسال العملية إلى الخادم..."
    pending_task_id = 0
    pending_task_mode = ""


func _refresh_own_leave_status() -> void:
    var err := ApiClient.fetch_v42_faction_leave_status()
    if err != OK:
        status_label.text = "تعذر إرسال طلب تحديث حالة الإجازة: " + str(err)
