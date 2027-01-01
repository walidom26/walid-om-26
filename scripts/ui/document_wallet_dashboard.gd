
extends CanvasLayer
## Arabic, mobile-first document wallet. Server responses remain the source of truth.
var _panel: PanelContainer
var _body: VBoxContainer
var _status: Label
var _target_select: OptionButton
var _nearby_players: Dictionary = {}
var _vehicle_id: LineEdit
var _document_type: OptionButton
var _wallet: Dictionary = {}
var _incoming: Array = []
var _outgoing: Array = []
var _poll_elapsed := 0.0
var _known_incoming_ids: Dictionary = {}
var _resignation_initial_dialog: ConfirmationDialog
var _resignation_final_dialog: ConfirmationDialog
var _resignation_reason := ""
var _resignation_intent_id := 0
var _resignation_busy := false

func _ready() -> void:
    layer = 38
    ApiClient.request_finished.connect(_on_request_finished)
    ApiClient.live_player_update.connect(_on_remote_player_update)
    ApiClient.live_player_avatar.connect(_on_remote_player_avatar)
    ApiClient.world_player_left.connect(_on_remote_player_left)
    _build()
    refresh()

func _build() -> void:
    var open := Button.new()
    open.name = "DocumentWalletOpenButton"
    open.text = "الوثائق"
    open.position = Vector2(16, 245)
    open.custom_minimum_size = Vector2(116, 48)
    open.add_theme_color_override("font_color", Color("#F0D58A"))
    open.pressed.connect(_on_open_pressed)
    add_child(open)
    _panel = PanelContainer.new()
    _panel.name = "LuxuryDocumentWallet"
    _panel.position = Vector2(12, 300)
    _panel.size = Vector2(440, 540)
    _panel.visible = false
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#0F141E")
    style.border_color = Color("#D4AF37")
    style.set_border_width_all(2)
    style.set_corner_radius_all(16)
    _panel.add_theme_stylebox_override("panel", style)
    add_child(_panel)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 12)
    margin.add_theme_constant_override("margin_right", 12)
    margin.add_theme_constant_override("margin_top", 12)
    margin.add_theme_constant_override("margin_bottom", 12)
    _panel.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 8)
    margin.add_child(column)
    var header := HBoxContainer.new()
    column.add_child(header)
    var title := Label.new()
    title.text = "WISE CITY RP  |  مركز الوثائق"
    title.add_theme_color_override("font_color", Color("#D4AF37"))
    title.add_theme_font_size_override("font_size", 18)
    title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    header.add_child(title)
    var close := Button.new()
    close.text = "×"
    close.pressed.connect(func(): _panel.hide())
    header.add_child(close)
    var refresh_button := Button.new()
    refresh_button.text = "تحديث السجل"
    refresh_button.pressed.connect(refresh)
    column.add_child(refresh_button)
    _status = Label.new()
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.add_theme_color_override("font_color", Color("#E8D49B"))
    column.add_child(_status)
    _resignation_initial_dialog = ConfirmationDialog.new()
    _resignation_initial_dialog.title = "تأكيد بدء الاستقالة"
    _resignation_initial_dialog.dialog_text = "هل تريد بدء مهلة الاستقالة؟ لن تُنهى العضوية قبل مرور 20 ثانية وتأكيدك النهائي."
    _resignation_initial_dialog.confirmed.connect(_start_resignation)
    _resignation_initial_dialog.canceled.connect(_cancel_resignation)
    add_child(_resignation_initial_dialog)
    _resignation_final_dialog = ConfirmationDialog.new()
    _resignation_final_dialog.title = "التأكيد النهائي للاستقالة"
    _resignation_final_dialog.dialog_text = "انتهت مهلة الانتظار. هل تؤكد إنهاء عضويتك وإعادتك إلى الحالة المدنية؟"
    _resignation_final_dialog.confirmed.connect(_confirm_resignation)
    _resignation_final_dialog.canceled.connect(_cancel_resignation)
    add_child(_resignation_final_dialog)
    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    column.add_child(scroll)
    _body = VBoxContainer.new()
    _body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _body.add_theme_constant_override("separation", 8)
    scroll.add_child(_body)

func _on_open_pressed() -> void:
    _panel.visible = not _panel.visible
    if _panel.visible:
        refresh()

func _process(delta: float) -> void:
    if not is_instance_valid(_panel) or not _panel.visible:
        return
    _poll_elapsed += delta
    if _poll_elapsed >= 5.0:
        _poll_elapsed = 0.0
        ApiClient.fetch_v29_document_requests()
        ApiClient.fetch_v29_outgoing_document_requests()

func refresh() -> void:
    if not is_instance_valid(_body): return
    ApiClient.fetch_v29_document_wallet()
    ApiClient.fetch_v29_document_requests()
    ApiClient.fetch_v29_outgoing_document_requests()

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    var resignation_operation := operation in ["v42_self_resignation_start", "v42_self_resignation_confirm"]
    if not operation.begins_with("v29_") and not resignation_operation: return
    if not success:
        if resignation_operation:
            _resignation_busy = false
        _status.text = "تعذر تنفيذ الطلب: " + str(payload.get("detail", payload.get("message", "خطأ في الاتصال")))
        return
    match operation:
        "v29_document_wallet":
            _wallet = payload.get("documents", {})
            _render()
        "v29_document_requests":
            _incoming = payload.get("requests", [])
            for request in _incoming:
                var request_id := int(request.get("id", 0))
                if request_id > 0 and not _known_incoming_ids.has(request_id):
                    _known_incoming_ids[request_id] = true
                    _status.text = "لديك طلب وثيقة جديد من اللاعب #%s" % str(request.get("requester_id", "?"))
            _render()
        "v29_document_outgoing":
            _outgoing = payload.get("requests", [])
            _render()
        "v29_document_present":
            _status.text = "تم إصدار نسخة عرض موثقة. صلاحيتها 30 ثانية ونطاق العرض متران."
            _render_document(payload.get("document", {}), str(payload.get("document_type", "")))
        "v29_document_request":
            _status.text = "تم إرسال طلب الوثيقة إلى اللاعب."
            refresh()
        "v29_document_decision":
            _status.text = "تم تسجيل قرارك: " + str(payload.get("status", ""))
            refresh()
        "v42_self_resignation_start":
            _resignation_intent_id = int(payload.get("intent_id", 0))
            if _resignation_intent_id > 0:
                _run_resignation_countdown()
            else:
                _resignation_busy = false
                _status.text = "لم يتم إنشاء طلب الاستقالة؛ حاول مجدداً."
        "v42_self_resignation_confirm":
            _resignation_busy = false
            _resignation_intent_id = 0
            _status.text = "تمت الاستقالة بعد التأكيد المزدوج وحُفظ السبب في الأرشيف المهني."
            refresh()

func _start_resignation() -> void:
    if _resignation_busy:
        return
    _resignation_busy = true
    _status.text = "جارٍ بدء مهلة الاستقالة الآمنة..."
    var err := ApiClient.start_v42_self_resignation(_resignation_reason)
    if err != OK:
        _resignation_busy = false
        _status.text = "تعذر بدء الاستقالة: " + str(err)

func _run_resignation_countdown() -> void:
    for remaining in range(20, 0, -1):
        _status.text = "مهلة تأكيد الاستقالة: %d ثانية..." % remaining
        await get_tree().create_timer(1.0).timeout
    _status.text = "انتهت مهلة الانتظار. راجع التأكيد النهائي."
    _resignation_final_dialog.popup_centered()

func _confirm_resignation() -> void:
    if _resignation_intent_id <= 0:
        _resignation_busy = false
        _status.text = "انتهت جلسة التأكيد؛ ابدأ الاستقالة من جديد."
        return
    var err := ApiClient.confirm_v42_self_resignation(_resignation_intent_id)
    if err != OK:
        _resignation_busy = false
        _status.text = "تعذر إرسال التأكيد النهائي: " + str(err)

func _cancel_resignation() -> void:
    _resignation_busy = false
    _resignation_intent_id = 0
    _status.text = "تم إلغاء التأكيد من الواجهة. الطلب المعلق سينتهي تلقائياً."

func _render() -> void:
    if not is_instance_valid(_body): return
    for child in _body.get_children(): child.queue_free()
    if _wallet.is_empty():
        _add_label("جاري تحميل الملف المدني والممتلكات...")
        return
    var identity: Dictionary = _wallet.get("identity", {})
    _heading("بطاقة التعريف الشخصية")
    _add_label("الاسم: %s\nرقم الهوية: %s\nرقم اللاعب: %s\nالصفة: %s" % [
        identity.get("full_name", "—"), identity.get("identity_number", "—"),
        identity.get("player_id", "—"), identity.get("occupation_type", "civilian")])
    _present_button("عرض بطاقة التعريف", "identity")
    _heading("رخصة السياقة")
    var licenses: Array = _wallet.get("driving_license", [])
    if licenses.is_empty(): _add_label("لا توجد رخصة مسجلة.")
    else:
        for lic in licenses:
            _add_label("النوع: %s  |  الحالة: %s" % [lic.get("type", "—"), lic.get("status", "—")])
    _present_button("عرض رخصة السياقة", "driving_license")
    var weapon_permit: Dictionary = _wallet.get("weapon_permit", {})
    _heading("تصريح حمل السلاح")
    if bool(weapon_permit.get("active", false)):
        _add_label("التصريح ساري حتى: %s" % _format_document_date(weapon_permit.get("expires_at")))
    else:
        _add_label("لا يوجد تصريح سلاح ساري. يجب اجتياز دورة ميدان الرماية أولاً.")
    _present_button("عرض تصريح حمل السلاح", "weapon_permit")
    var work: Dictionary = _wallet.get("work_record", {})
    var careers: Array = work.get("careers", [])
    if not careers.is_empty():
        _heading("دفتر سجل العمل — الأرشيف المهني")
        _add_label("عدد الفصائل التي خدم فيها: %d\nعدد فترات الخدمة: %d\nالحالة الحالية: %s" % [
            int(work.get("total_factions", 0)), int(work.get("total_service_periods", careers.size())),
            "على رأس الخدمة" if bool(work.get("active", false)) else "انتهت الخدمة"])
        for career in careers:
            var status := "نشط" if bool(career.get("active", false)) else "منتهٍ"
            _add_label("%s — %s — أعلى رتبة: %s" % [
                career.get("faction_name", career.get("faction_id", "فصيل")),
                status, str(career.get("highest_rank_name", career.get("highest_rank", "—")))])
        _present_button("فتح الأرشيف المهني الكامل", "work_record")
    if bool(work.get("active", false)):
        var resign_reason := LineEdit.new()
        resign_reason.placeholder_text = "سبب الاستقالة (5 أحرف على الأقل)"
        _body.add_child(resign_reason)
        var resign_button := Button.new()
        resign_button.text = "تقديم استقالة وتسجيل نهاية الخدمة"
        resign_button.pressed.connect(func():
            if _resignation_busy:
                _status.text = "هناك عملية استقالة قيد التنفيذ."
                return
            _resignation_reason = resign_reason.text.strip_edges()
            if _resignation_reason.length() < 5 or _resignation_reason.length() > 300:
                _status.text = "اكتب سبب الاستقالة بين 5 و300 حرف."
            else:
                _resignation_initial_dialog.popup_centered())
        _body.add_child(resign_button)
    var ownership: Dictionary = _wallet.get("ownership", {})
    _heading("بطاقة الممتلكات")
    _add_label("المركبات: %d  |  العقارات: %d\nالمحال والشركات: %d  |  الأراضي: %d" % [
        ownership.get("vehicle_count", 0), ownership.get("property_count", 0),
        ownership.get("business_count", 0), ownership.get("land_count", 0)])
    _present_button("عرض بطاقة الممتلكات", "property_ownership")
    var vehicles: Array = ownership.get("vehicles", [])
    if not vehicles.is_empty():
        _heading("مواصفات المركبات")
        for vehicle in vehicles:
            var button := Button.new()
            button.text = "%s  •  %s" % [vehicle.get("name", "مركبة"), vehicle.get("plate", "—")]
            button.pressed.connect(func(): _present_vehicle(int(vehicle.get("id", 0))))
            _body.add_child(button)
    var permissions: Dictionary = _wallet.get("permissions", {})
    if bool(permissions.get("can_request_documents", false)):
        _heading("طلب وثيقة من لاعب قريب")
        _target_select = OptionButton.new()
        _body.add_child(_target_select)
        _refresh_nearby_options()
        _document_type = OptionButton.new()
        for item in ["بطاقة التعريف", "رخصة السياقة", "تصريح حمل السلاح", "مواصفات المركبة", "دفتر سجل العمل", "بطاقة الممتلكات"]:
            _document_type.add_item(item)
        _body.add_child(_document_type)
        _vehicle_id = LineEdit.new()
        _vehicle_id.placeholder_text = "رقم المركبة عند طلب مواصفاتها"
        _vehicle_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
        _body.add_child(_vehicle_id)
        var request := Button.new()
        request.text = "إرسال طلب الوثيقة"
        request.pressed.connect(_send_request)
        _body.add_child(request)
    else:
        _add_label("طلب وثائق اللاعبين متاح للشرطة والجيش والحرس الجمهوري أثناء الخدمة من الرتبة الأولى.")
    _heading("طلبات واردة")
    if _incoming.is_empty(): _add_label("لا توجد طلبات معلقة.")
    for item in _incoming:
        var row := HBoxContainer.new()
        _body.add_child(row)
        var label := Label.new()
        label.text = "طلب من اللاعب #%s — %s" % [item.get("requester_id", "?"), _document_ar(str(item.get("document_type", "")))]
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        row.add_child(label)
        var approve := Button.new()
        approve.text = "موافقة"
        approve.pressed.connect(func(): _decide(int(item.get("id", 0)), "approve"))
        row.add_child(approve)
        var reject := Button.new()
        reject.text = "رفض"
        reject.pressed.connect(func(): _decide(int(item.get("id", 0)), "reject"))
        row.add_child(reject)
    _heading("سجل طلباتي")
    for item in _outgoing:
        _add_label("#%s — %s — %s" % [item.get("id", "?"), _document_ar(str(item.get("document_type", ""))), item.get("status", "")])
        if str(item.get("status", "")) == "approved":
            var view := Button.new()
            view.text = "عرض الوثيقة المستلمة"
            view.pressed.connect(func(): _render_document(item.get("document", {}), str(item.get("document_type", ""))))
            _body.add_child(view)

func _render_document(document: Dictionary, kind: String) -> void:
    _heading("نسخة العرض: " + _document_ar(kind))
    if kind == "property_ownership":
        var own: Dictionary = document.get("property_ownership", document.get("ownership", {}))
        _add_label("المركبات: %d\nالعقارات: %d\nالمحال والشركات: %d\nالأراضي: %d" % [
            own.get("vehicle_count", 0), own.get("property_count", 0),
            own.get("business_count", 0), own.get("land_count", 0)])
        var categories: Dictionary = own.get("property_type_counts", {})
        for category in categories.keys(): _add_label("%s: %d" % [str(category), int(categories[category])])
        for item in own.get("properties", []): _add_label("%s — %s" % [item.get("name", "عقار"), item.get("type", "عقار")])
        for item in own.get("businesses", []): _add_label("نشاط تجاري: " + str(item.get("name", "")))
    elif kind == "identity":
        var identity: Dictionary = document.get("identity", {})
        var violations: Dictionary = identity.get("violations", {})
        _add_label("الاسم الكامل: %s\nالعمر: %s\nرقم الهوية: %s\nرقم اللاعب: %s\nالصفة: %s\nالجنح: %s | الانتهاكات: %s | الجنايات: %s" % [
            identity.get("full_name", "—"), str(identity.get("age", "غير مسجل")),
            identity.get("identity_number", "—"), str(identity.get("player_id", "—")),
            identity.get("occupation_type", "مدني"),
            _display_unknown(violations.get("misdemeanors")), _display_unknown(violations.get("violations")),
            _display_unknown(violations.get("felonies"))])
    elif kind == "work_record":
        var work: Dictionary = document.get("work_record", {})
        _add_label("إجمالي الفصائل: %d\nالحالة الحالية: %s" % [
            int(work.get("total_factions", 0)),
            "على رأس الخدمة" if bool(work.get("active", false)) else "مدني / لا توجد عضوية نشطة"])
        var careers: Array = work.get("careers", [])
        if careers.is_empty():
            _add_label("لا توجد تجارب خدمة مسجلة.")
        for career in careers:
            _heading(str(career.get("faction_name", career.get("faction_id", "الفصيل"))))
            _add_label("تاريخ الانضمام: %s\nالرتبة عند الانضمام: %s\nأعلى رتبة: %s\nالرتبة الحالية: %s\nالحالة: %s" % [
                _format_document_date(career.get("join_at")),
                str(career.get("initial_rank_name", career.get("initial_rank", "—"))),
                str(career.get("highest_rank_name", career.get("highest_rank", "—"))),
                str(career.get("current_rank_name", career.get("current_rank", "—"))),
                "نشط" if bool(career.get("active", false)) else "انتهت الخدمة"])
            _heading("تاريخ الترقيات والتخفيضات")
            if career.get("rank_history", []).is_empty():
                _add_label("لا توجد تغييرات رتب مسجلة.")
            for entry in career.get("rank_history", []):
                _add_label("%s ← %s | %s | %s" % [
                    str(entry.get("old_rank_name", entry.get("old_rank", "—"))),
                    str(entry.get("new_rank_name", entry.get("new_rank", "—"))),
                    _format_document_date(entry.get("date")), str(entry.get("reason", ""))])
            _heading("العقوبات")
            if career.get("penalties", []).is_empty():
                _add_label("لا توجد عقوبات مسجلة.")
            for penalty in career.get("penalties", []):
                _add_label("%s | %s" % [str(penalty.get("action", "")), str(penalty.get("details", ""))])
            _heading("نهاية الخدمة")
            var exit_record: Variant = career.get("exit")
            if exit_record == null:
                _add_label("لا يوجد خروج مسجل.")
            else:
                _add_label("النوع: %s\nالتاريخ: %s\nالسبب: %s\nالمسؤول: %s\nطرد نهائي: %s" % [
                    _career_exit_ar(str(exit_record.get("type", ""))), _format_document_date(exit_record.get("date")),
                    str(exit_record.get("reason", "")), str(exit_record.get("decided_by", "غير مسجل")),
                    "نعم — ممنوع من العودة" if bool(exit_record.get("permanent", false)) else "لا"])
    elif kind == "vehicle_specs":
        var vehicle: Dictionary = document.get("vehicle_specs", document.get("selected_vehicle", {}))
        var mods: Dictionary = vehicle.get("modifications", {})
        _add_label("رقم المركبة (VIN): %s\nنوع المركبة: %s\nاسم المالك: %s\nرقم اللوحة: %s\nالفحص التقني: %s\nالتأمين: %s\nالمحرك: %s\nالفرامل: %s\nنظام التعليق: %s\nالإطارات: %s\nاللون: %s" % [
            vehicle.get("vin", "—"), vehicle.get("name", "—"), vehicle.get("owner_name", "—"),
            vehicle.get("plate", "—"), vehicle.get("inspection_status", "not_recorded"),
            vehicle.get("insurance_status", "—"), str(mods.get("engine", 0)),
            str(mods.get("brakes", 0)), str(mods.get("suspension", 0)),
            str(mods.get("wheels", "standard")), vehicle.get("color", "—")])
    elif kind == "driving_license":
        for license_record in document.get("driving_license", []):
            _add_label("النوع: %s\nالحالة: %s\nتاريخ الإصدار: %s\nتاريخ الانتهاء: %s" % [
                license_record.get("type", "—"), license_record.get("status", "—"),
                _format_document_date(license_record.get("issued_at")),
                _format_document_date(license_record.get("expires_at"))])
    elif kind == "weapon_permit":
        var permit: Dictionary = document.get("weapon_permit", {})
        _add_label("الحالة: %s\nرقم التصريح: %s\nتاريخ الإصدار: %s\nتاريخ الانتهاء: %s" % [
            "ساري" if bool(permit.get("active", false)) else str(permit.get("status", "غير موجود")),
            str(permit.get("id", "—")),
            _format_document_date(permit.get("issued_at")),
            _format_document_date(permit.get("expires_at"))])

func _send_request() -> void:
    var target := int(_target_select.get_item_metadata(_target_select.selected)) if is_instance_valid(_target_select) and _target_select.item_count > 0 else 0
    if target <= 0:
        _status.text = "لا يوجد لاعب قريب ضمن مترين. اقترب منه أولاً."
        return
    var types := ["identity", "driving_license", "weapon_permit", "vehicle_specs", "work_record", "property_ownership"]
    var selected_index: int = clampi(_document_type.selected, 0, types.size() - 1)
    var selected_type: String = str(types[selected_index])
    var vehicle_id := int(_vehicle_id.text) if selected_type == "vehicle_specs" and is_instance_valid(_vehicle_id) else 0
    ApiClient.request_v29_document(target, selected_type, vehicle_id)

func _present_button(label: String, kind: String) -> void:
    var button := Button.new()
    button.text = label
    button.pressed.connect(func(): ApiClient.present_v29_document(kind))
    _body.add_child(button)

func _present_vehicle(vehicle_id: int) -> void:
    ApiClient.present_v29_document("vehicle_specs", vehicle_id)

func _decide(request_id: int, decision: String) -> void:
    ApiClient.decide_v29_document_request(request_id, decision)

func _heading(value: String) -> void:
    var label := Label.new()
    label.text = value
    label.add_theme_color_override("font_color", Color("#D4AF37"))
    label.add_theme_font_size_override("font_size", 16)
    _body.add_child(label)

func _add_label(value: String) -> void:
    var label := Label.new()
    label.text = value
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    label.add_theme_color_override("font_color", Color("#E6EAF0"))
    _body.add_child(label)

func _document_ar(kind: String) -> String:
    return {"identity":"بطاقة التعريف", "driving_license":"رخصة السياقة", "weapon_permit":"تصريح حمل السلاح",
        "vehicle_specs":"مواصفات المركبة", "work_record":"دفتر سجل العمل",
        "property_ownership":"بطاقة الممتلكات"}.get(kind, kind)


func _on_remote_player_update(account_id: int, position: Vector3, _heading: float, _animation_state: String) -> void:
    var local_player := get_tree().get_first_node_in_group("local_player") as Node3D
    if not is_instance_valid(local_player) or account_id <= 0:
        return
    var distance := local_player.global_position.distance_to(position)
    if distance <= 2.0:
        var entry: Dictionary = _nearby_players.get(account_id, {})
        entry["position"] = position
        entry["distance"] = distance
        if not entry.has("name"):
            entry["name"] = "لاعب #%d" % account_id
        _nearby_players[account_id] = entry
    else:
        _nearby_players.erase(account_id)
    _refresh_nearby_options()

func _on_remote_player_avatar(account_id: int, avatar: Dictionary) -> void:
    if not _nearby_players.has(account_id):
        return
    var entry: Dictionary = _nearby_players[account_id]
    entry["name"] = str(avatar.get("display_name", avatar.get("name", "لاعب #%d" % account_id)))
    _nearby_players[account_id] = entry
    _refresh_nearby_options()

func _on_remote_player_left(account_id: int) -> void:
    _nearby_players.erase(account_id)
    _refresh_nearby_options()

func _refresh_nearby_options() -> void:
    if not is_instance_valid(_target_select):
        return
    var previous := 0
    if _target_select.item_count > 0 and _target_select.selected >= 0:
        previous = int(_target_select.get_item_metadata(_target_select.selected))
    _target_select.clear()
    _target_select.add_item("اختر لاعباً قريباً (≤ 2 متر)")
    _target_select.set_item_metadata(0, 0)
    var ids: Array = _nearby_players.keys()
    ids.sort()
    for account_id in ids:
        var entry: Dictionary = _nearby_players[account_id]
        var index := _target_select.item_count
        _target_select.add_item("%s — %.1f م" % [str(entry.get("name", "لاعب")), float(entry.get("distance", 0.0))])
        _target_select.set_item_metadata(index, int(account_id))
        if int(account_id) == previous:
            _target_select.select(index)


func _format_document_date(value: Variant) -> String:
    var stamp := int(value) if value != null else 0
    if stamp <= 0:
        return "غير مسجل"
    return Time.get_datetime_string_from_unix_time(stamp, true)


func _display_unknown(value: Variant) -> String:
    return "غير متاح" if value == null else str(value)


func _career_exit_ar(value: String) -> String:
    return {
        "resignation": "استقالة",
        "expulsion": "طرد إداري",
        "permanent_expel": "طرد نهائي دون حق العودة"
    }.get(value, value)