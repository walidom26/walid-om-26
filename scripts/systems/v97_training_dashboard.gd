extends CanvasLayer
## V97 touch-first training controller. Server responses remain the source of progress.

signal route_waypoint_requested(active: bool, target: Vector3, caption: String)

var _game_root: Node
var _panel: PanelContainer
var _status: Label
var _progress: Label
var _action: Button
var _course_id := ""
var _session_id := 0
var _step_index := 0
var _hit_count := 0
var _request_pending := false

func configure(game_root: Node) -> void:
    _game_root = game_root
    layer = 24
    visible = false
    _build_ui()
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)

func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    root.mouse_filter = Control.MOUSE_FILTER_PASS
    add_child(root)
    _panel = PanelContainer.new()
    _panel.position = Vector2(12, 150)
    _panel.size = Vector2(310, 330)
    _panel.visible = false
    root.add_child(_panel)
    var margin := MarginContainer.new()
    margin.add_theme_constant_override("margin_left", 12)
    margin.add_theme_constant_override("margin_right", 12)
    margin.add_theme_constant_override("margin_top", 10)
    margin.add_theme_constant_override("margin_bottom", 10)
    _panel.add_child(margin)
    var column := VBoxContainer.new()
    column.add_theme_constant_override("separation", 9)
    margin.add_child(column)
    var heading_row := HBoxContainer.new()
    column.add_child(heading_row)
    var heading := Label.new()
    heading.text = "أكاديمية وايز للتدريب"
    heading.add_theme_font_size_override("font_size", 18)
    heading.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    heading_row.add_child(heading)
    var close := Button.new()
    close.text = "×"
    close.custom_minimum_size = Vector2(36, 34)
    close.pressed.connect(func(): _panel.visible = false)
    heading_row.add_child(close)
    _status = Label.new()
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.text = "اختر مسار التدريب من موقعه داخل المدينة."
    column.add_child(_status)
    _progress = Label.new()
    _progress.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _progress.text = "لا توجد جلسة نشطة."
    column.add_child(_progress)
    _action = Button.new()
    _action.text = "ابدأ التدريب"
    _action.custom_minimum_size.y = 46
    _action.pressed.connect(_on_primary_action)
    column.add_child(_action)
    var refresh := Button.new()
    refresh.text = "تحديث التراخيص"
    refresh.pressed.connect(func():
        if _request_pending:
            _set_status("هناك طلب تدريب قيد المعالجة؛ انتظر رد الخادم.")
            return
        _request_pending = true
        _action.disabled = true
        var err := ApiClient.fetch_v97_training_state()
        if err != OK:
            _request_pending = false
            _action.disabled = false
            _set_status("تعذر التحديث: " + error_string(err))
        else:
            _set_status("جارٍ تحديث سجل التدريب...")
    )
    column.add_child(refresh)

func open_course(course_id: String) -> void:
    if not course_id in ["driving", "weapon"]:
        return
    if _request_pending:
        _panel.visible = true
        visible = true
        _set_status("هناك طلب تدريب قيد المعالجة؛ انتظر رد الخادم قبل تغيير الدورة.")
        return
    if _course_id != course_id:
        _session_id = 0
        _step_index = 0
        _hit_count = 0
    _course_id = course_id
    route_waypoint_requested.emit(false, Vector3.ZERO, "")
    _action.disabled = true
    _panel.visible = true
    visible = true
    _request_pending = true
    var state_error := ApiClient.fetch_v97_training_state()
    if state_error != OK:
        _request_pending = false
        _action.disabled = false
        _set_status("تعذر تحميل سجل التدريب: " + error_string(state_error))
    if course_id == "driving":
        _status.text = "مدرسة تعليم السياقة — أكمل مسار المدينة بالمركبة. اجتز العلامات بالترتيب."
        _progress.text = "5 نقاط قيادة • احترام التقاطعات وممر المشاة والعودة إلى المدرسة."
        _action.text = "بدء اختبار القيادة"
    else:
        _status.text = "ميدان الرماية المدني — اتبع تعليمات السلامة وأصب الأهداف الخمسة."
        _progress.text = "5 أهداف ثابتة • يجب الوقوف على خط الرماية."
        _action.text = "بدء اختبار الرماية"

func _on_primary_action() -> void:
    if _course_id.is_empty() or _request_pending:
        return
    if _session_id <= 0:
        _request_pending = true
        _action.disabled = true
        var err := ApiClient.start_v97_training(_course_id)
        if err != OK:
            _request_pending = false
            _action.disabled = false
            _set_status("تعذر بدء التدريب: " + error_string(err))
        else:
            _set_status("جارٍ التحقق من موقعك وبدء الجلسة...")
        return
    if _course_id == "weapon":
        if is_instance_valid(_game_root) and _game_root.has_method("fire_v97_training_shot"):
            _game_root.call("fire_v97_training_shot")
        else:
            _set_status("وحدة التصويب غير جاهزة.")
    else:
        _set_status("اتبع العلامة الذهبية التالية؛ يسجل الخادم النقطة عند وصولك إليها.")

func advance_checkpoint(index: int) -> Error:
    if _course_id != "driving" or _session_id <= 0:
        return ERR_UNCONFIGURED
    if _request_pending:
        return ERR_BUSY
    if index != _step_index:
        return ERR_INVALID_PARAMETER
    _request_pending = true
    _action.disabled = true
    var request_error := ApiClient.advance_v97_training_checkpoint(_session_id, index)
    if request_error != OK:
        _request_pending = false
        _action.disabled = false
    return request_error

func record_target_hit(index: int) -> Error:
    if _course_id != "weapon" or _session_id <= 0:
        return ERR_UNCONFIGURED
    if _request_pending:
        return ERR_BUSY
    _request_pending = true
    _action.disabled = true
    var request_error := ApiClient.record_v97_training_target_hit(_session_id, index)
    if request_error != OK:
        _request_pending = false
        _action.disabled = false
    return request_error

func has_active_weapon_course() -> bool:
    return _course_id == "weapon" and _session_id > 0 and _hit_count < 5

func _set_route_waypoint(checkpoint: Variant) -> void:
    if not checkpoint is Dictionary:
        route_waypoint_requested.emit(false, Vector3.ZERO, "")
        return
    var coordinates: Variant = checkpoint.get("position", [])
    if not coordinates is Array or coordinates.size() != 3:
        route_waypoint_requested.emit(false, Vector3.ZERO, "")
        return
    var target := Vector3(float(coordinates[0]), float(coordinates[1]), float(coordinates[2]))
    route_waypoint_requested.emit(true, target, str(checkpoint.get("title_ar", "نقطة القيادة التالية")))

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if operation in ["v97_training_me", "v97_training_start", "v97_training_checkpoint", "v97_training_target_hit"]:
        _request_pending = false
    if not visible and not _panel.visible:
        return
    if operation == "v97_training_start":
        if not success:
            _action.disabled = false
            _set_status(str(payload.get("detail", "تعذر بدء التدريب.")))
            return
        _session_id = int(payload.get("session_id", 0))
        _action.disabled = false
        _step_index = int(payload.get("step_index", 0))
        if _course_id == "driving":
            _progress.text = "الجلسة #%d — توجه إلى نقطة القيادة 1 من 5." % _session_id
            _set_status("انطلقت الجولة. قد بهدوء واتبع العلامات الذهبية.")
            _action.text = "اتبع مسار القيادة"
            _set_route_waypoint(payload.get("next_checkpoint", {}))
        else:
            _progress.text = "الجلسة #%d — الأهداف المصابة: 0 من 5." % _session_id
            _set_status("قف على خط الرماية، وجّه الكاميرا نحو الهدف ثم اضغط تسجيل إصابة.")
            _action.text = "تسجيل إصابة الهدف"
        return
    if operation == "v97_training_checkpoint":
        if not success:
            _action.disabled = false
            _set_status(str(payload.get("detail", "لم تُقبل نقطة المسار.")))
            return
        _action.disabled = false
        _step_index = int(payload.get("step_index", _step_index))
        if bool(payload.get("completed", false)):
            _set_status("ممتاز! أكملت التدريب العملي. رخصة السياقة أصبحت في محفظة وثائقك.")
            _progress.text = "تم اجتياز 5 من 5 نقاط — رخصة السياقة سارية لمدة سنة."
            _session_id = 0
            _action.text = "تم إصدار الرخصة"
            _action.disabled = true
            route_waypoint_requested.emit(false, Vector3.ZERO, "")
        else:
            _progress.text = "الجلسة #%d — تقدمك %d من 5. تابع إلى العلامة التالية." % [_session_id, _step_index]
            _set_status("تم اعتماد النقطة السابقة من الخادم.")
            _set_route_waypoint(payload.get("next_checkpoint", {}))
        return
    if operation == "v97_training_target_hit":
        if not success:
            _action.disabled = false
            _set_status(str(payload.get("detail", "لم يتم اعتماد الإصابة.")))
            return
        _action.disabled = false
        _hit_count = int(payload.get("hits", _hit_count))
        if bool(payload.get("completed", false)):
            _set_status("أحسنت! اجتزت ميدان الرماية. رخصة السلاح أضيفت إلى وثائقك.")
            _progress.text = "تمت إصابة 5 من 5 أهداف — رخصة السلاح سارية لمدة سنة."
            _session_id = 0
            _action.text = "تم إصدار الرخصة"
            _action.disabled = true
        else:
            _progress.text = "الجلسة #%d — إصابات مؤكدة: %d من 5." % [_session_id, _hit_count]
            _set_status("تم تسجيل الإصابة. انتقل إلى هدف مختلف.")
        return
    if operation == "v97_training_me":
        if not success:
            _action.disabled = false
            _set_status(str(payload.get("detail", "تعذر تحميل سجل التدريب من الخادم.")))
            return
        var car: Variant = payload.get("driving_license", null)
        var weapon: Variant = payload.get("weapon_permit", null)
        var car_status := "غير متوفرة" if not car is Dictionary else str(car.get("status", "غير متوفرة"))
        var weapon_status := "غير متوفرة" if not weapon is Dictionary else str(weapon.get("status", "غير متوفرة"))
        var sessions: Array = payload.get("sessions", [])
        var active_session: Dictionary = {}
        var other_active_session: Dictionary = {}
        for session_data in sessions:
            if session_data is Dictionary and str(session_data.get("status", "")) == "active":
                if str(session_data.get("course_id", "")) == _course_id:
                    active_session = session_data
                else:
                    other_active_session = session_data
        if not active_session.is_empty():
            _session_id = int(active_session.get("id", 0))
            _step_index = int(active_session.get("step_index", 0))
            if _course_id == "weapon":
                var recorded_hits := str(active_session.get("hit_targets", ""))
                _hit_count = recorded_hits.split(",", false).size() if not recorded_hits.is_empty() else 0
                _progress.text = "جلسة قائمة — إصابات مؤكدة: %d من 5\nرخصة السياقة: %s" % [_hit_count, car_status]
                _action.text = "تسجيل إصابة الهدف"
            else:
                _progress.text = "جلسة قائمة — نقاط القيادة: %d من 5\nرخصة السلاح: %s" % [_step_index, weapon_status]
                _action.text = "متابعة مسار القيادة"
                _set_route_waypoint(active_session.get("next_checkpoint", {}))
            _set_status("استعدنا جلستك النشطة من الخادم؛ أكمل من حيث توقفت.")
            _action.disabled = false
        else:
            _session_id = 0
            _step_index = 0
            _hit_count = 0
            route_waypoint_requested.emit(false, Vector3.ZERO, "")
            _progress.text = "رخصة السياقة: %s\nرخصة السلاح: %s" % [car_status, weapon_status]
            if not other_active_session.is_empty():
                var other_course := str(other_active_session.get("course_id", ""))
                var other_label := "مدرسة تعليم السياقة" if other_course == "driving" else "ميدان الرماية"
                _progress.text = "لديك جلسة نشطة في: %s\nأكملها أولاً قبل بدء دورة أخرى." % other_label
                _action.text = "جلسة تدريب أخرى نشطة"
                _action.disabled = true
                _set_status("جلسة أخرى محفوظة على هذا السيرفر. افتح " + other_label + " لمتابعتها دون فقدان تقدمك.")
            elif _course_id == "weapon" and weapon_status == "active":
                _action.text = "رخصة السلاح سارية"
                _action.disabled = true
                _set_status("لديك تصريح حمل سلاح ساري؛ لا تحتاج إلى إعادة اختبار الرماية الآن.")
            elif _course_id == "driving" and car_status == "active":
                _action.text = "رخصة السياقة سارية"
                _action.disabled = true
                _set_status("لديك رخصة قيادة سارية؛ تظهر صلاحيتها في محفظة الوثائق.")
            else:
                _action.text = "بدء اختبار الرماية" if _course_id == "weapon" else "بدء اختبار القيادة"
                _action.disabled = false
                _set_status("تم تحديث سجل التراخيص من الخادم.")

func _set_status(value: String) -> void:
    if is_instance_valid(_status):
        _status.text = value
