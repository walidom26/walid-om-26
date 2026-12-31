extends CanvasLayer
class_name WiseEmsHospital

const SAVE_PATH := "user://wise_ems_data.json"
const RANKS := ["متدرب", "مسعف", "مسعف أول", "ممرض", "ممرض أول", "طبيب", "طبيب مختص", "رئيس قسم", "مدير طبي"]
const HOSPITAL := Vector3(14, 0, -14)
const CLINICS := [Vector3(35,0,44), Vector3(-88,0,62), Vector3(110,0,-72), Vector3(-42,0,-28)]
var game: Node3D
var panel: PanelContainer
var info: RichTextLabel
var active_call: Dictionary = {}
var calls: Array[Dictionary] = []
var records: Array[Dictionary] = []
var current_rank := "مواطن"
var on_duty := false
var mission_stage := ""
var mission_patient := Vector3.ZERO
var patient_condition := "مستقر"
var patient_hp := 100
var ambulance_out := false
var _save_clock := 0.0
var _dispatch_poll_clock := 0.0
var _dispatch_request_pending := false
var incident_create_pending := false
var online_dispatch_id := 0
var pending_incident_status := ""
var treatment_request_pending := false
var call_marker: Node3D

func _ready() -> void:
    layer = 30
    _load_data()
    _build_ui()
    _refresh()

func configure(root: Node3D) -> void:
    game = root

func _process(delta: float) -> void:
    _save_clock += delta
    if _save_clock > 25.0:
        _save_clock = 0.0
        _save_data()
    if on_duty and not ApiClient.access_token.is_empty():
        _dispatch_poll_clock += delta
        var faction := str(GameCore.profile.get("faction", "")).to_lower()
        if _dispatch_poll_clock >= 8.0 and not _dispatch_request_pending and not incident_create_pending and faction in ["ems", "emergency medical services"]:
            _dispatch_poll_clock = 0.0
            _dispatch_request_pending = ApiClient.fetch_rp_emergency_incidents("ems") == OK

func _build_ui() -> void:
    var root := Control.new()
    root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    add_child(root)
    var button := Button.new()
    button.text = "الإسعاف | H"
    button.position = Vector2(14, 145)
    button.custom_minimum_size = Vector2(148, 42)
    root.add_child(button)
    button.pressed.connect(_toggle)
    panel = PanelContainer.new()
    panel.position = Vector2(14, 194)
    panel.size = Vector2(380, 510)
    panel.visible = false
    root.add_child(panel)
    var scroll := ScrollContainer.new()
    scroll.custom_minimum_size = Vector2(360, 490)
    panel.add_child(scroll)
    var box := VBoxContainer.new()
    box.add_theme_constant_override("separation", 7)
    box.custom_minimum_size.x = 340
    scroll.add_child(box)
    var title := Label.new()
    title.text = "WISE CITY | هيئة الإسعاف والمستشفى"
    title.add_theme_font_size_override("font_size", 19)
    box.add_child(title)
    info = RichTextLabel.new()
    info.custom_minimum_size = Vector2(330, 118)
    info.fit_content = true
    box.add_child(info)
    _button(box, "طلب إسعاف طارئ (112)", _request_help)
    _button(box, "طلب الالتحاق / تسجيل موظف", _apply_job)
    _button(box, "بدء / إنهاء المناوبة", _toggle_duty)
    _button(box, "استلام البلاغ وإرسال سيارة إسعاف", _accept_call)
    _button(box, "تحديد موقع البلاغ على الخريطة", _navigate_call)
    _button(box, "الوصول للمصاب وتقييم الحالة", _assess)
    _button(box, "إسعاف أولي: إنعاش + إيقاف نزيف", _first_aid)
    _button(box, "استخدام حقيبة طبية / تثبيت الإصابة", _use_kit)
    _button(box, "تحميل المصاب ونقله للمستشفى", _load_patient)
    _button(box, "إنهاء المهمة وتسليم الحالة", _complete_mission)
    _button(box, "فحص سريري بالمستشفى", _examine)
    _button(box, "علاج / عملية جراحية", _treat_hospital)
    _button(box, "إدارة أعضاء هيئة الإسعاف", _open_server_roster)
    _button(box, "مهام الإسعاف والتقدم", _open_faction_tasks)
    var server_leave_reason := LineEdit.new()
    server_leave_reason.placeholder_text = "سبب الإجازة الخادمية (5 أحرف على الأقل)"
    box.add_child(server_leave_reason)
    var server_leave_duration := OptionButton.new()
    server_leave_duration.add_item("12 ساعة", 12)
    server_leave_duration.add_item("24 ساعة", 24)
    server_leave_duration.add_item("3 أيام", 72)
    server_leave_duration.select(1)
    box.add_child(server_leave_duration)
    _button(box, "إرسال طلب إجازة إلى قيادة الإسعاف", func():
        if ApiClient.access_token.is_empty():
            _notice("طلب الإجازة الرسمي يتطلب الاتصال بحسابك.")
            return
        if server_leave_reason.text.strip_edges().length() < 5:
            _notice("اكتب سبباً واضحاً لا يقل عن 5 أحرف.")
            return
        var leave_error: Error = ApiClient.request_faction_leave(server_leave_reason.text.strip_edges(), server_leave_duration.get_selected_id())
        if leave_error != OK:
            _notice("تعذر إرسال طلب الإجازة: %s" % error_string(leave_error))
        else:
            _notice("أُرسل طلب الإجازة إلى قيادة الإسعاف للمراجعة.")
    )
    _button(box, "تحديث حالة الإجازة", func():
        if ApiClient.access_token.is_empty():
            _notice("حالة الإجازة الرسمية تتطلب تسجيل الدخول.")
            return
        var status_error: Error = ApiClient.fetch_faction_leave_status()
        if status_error != OK: _notice("تعذر تحميل حالة الإجازة: %s" % error_string(status_error))
    )
    _button(box, "طلبات الإجازة المعلقة للقيادة", func():
        if ApiClient.access_token.is_empty():
            _notice("عرض الطلبات المعلقة يتطلب تسجيل الدخول.")
            return
        var pending_error: Error = ApiClient.fetch_pending_faction_leaves()
        if pending_error != OK: _notice("تعذر تحميل الطلبات: %s" % error_string(pending_error))
    )
    _button(box, "سجل المناوبات والمهام", _show_records)
    _button(box, "إغلاق", _toggle)

func _button(parent: VBoxContainer, caption: String, action: Callable) -> void:
    var b := Button.new()
    b.text = caption
    b.custom_minimum_size.y = 34
    parent.add_child(b)
    b.pressed.connect(action)

func _toggle() -> void:
    panel.visible = not panel.visible
    _refresh()

func _input(event: InputEvent) -> void:
    if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_H:
        _toggle()

func _request_help() -> void:
    if ApiClient.access_token.is_empty():
        _notice("يجب تسجيل الدخول لإرسال بلاغ طوارئ حقيقي إلى مركز البلاغات.")
        return
    if incident_create_pending:
        _notice("طلب البلاغ قيد الإرسال؛ انتظر تأكيد مركز البلاغات.")
        return
    if game == null or not is_instance_valid(game.player):
        _notice("تعذر تحديد موقع اللاعب حالياً.")
        return
    if not active_call.is_empty() and str(active_call.get("status", "")) not in ["closed", "resolved"]:
        _notice("لديك بلاغ قائم بالفعل.")
        return
    incident_create_pending = true
    var api_error: Error = ApiClient.create_rp_emergency_incident("ems", "medical", "حالة طبية طارئة — مصاب يحتاج إسعافاً فورياً")
    if api_error != OK:
        incident_create_pending = false
        _notice("تعذر إرسال البلاغ إلى خادم الطوارئ: %s" % error_string(api_error))
        return
    _notice("جارٍ إرسال بلاغ الطوارئ إلى مركز البلاغات. لن يظهر كبلاغ نشط قبل تأكيد الخادم.")


func _apply_job() -> void:
    if ApiClient.access_token.is_empty():
        _notice("يجب تسجيل الدخول أولاً لتقديم طلب الانضمام الرسمي إلى هيئة الإسعاف.")
        return
    var faction := str(GameCore.profile.get("faction", "")).to_lower()
    if faction in ["ems", "emergency medical services"]:
        _notice("أنت عضو في هيئة الإسعاف بالفعل. يتم تحميل رتبتك من الخادم.")
        ApiClient.fetch_faction_membership()
        return
    if is_instance_valid(game) and is_instance_valid(game.faction_recruitment_panel):
        game.faction_recruitment_panel.call("open_faction_application", "ems")
        return
    _notice("افتح علامة الانضمام عند مدخل مقر الإسعاف لإكمال العقد والتدريب الرسمي.")

func _toggle_duty() -> void:
    if ApiClient.access_token.is_empty():
        _notice("تسجيل الدخول مطلوب لبدء مناوبة الإسعاف الرسمية.")
        return
    var faction := str(GameCore.profile.get("faction", "")).to_lower()
    if faction not in ["ems", "emergency medical services"]:
        _notice("يجب أن تكون عضويتك في الإسعاف معتمدة من الخادم أولاً.")
        return
    var duty_error: Error = ApiClient.toggle_faction_duty()
    if duty_error != OK:
        _notice("تعذر تحديث المناوبة على الخادم: %s" % error_string(duty_error))
    else:
        _notice("جارٍ اعتماد حالة المناوبة على خادم الفصيل. الرواتب تُحتسب عبر نظام الرواتب الرسمي.")


func _accept_call() -> void:
    if not on_duty: _notice("ابدأ المناوبة قبل استلام البلاغات."); return
    if active_call.is_empty(): _notice("لا توجد بلاغات مفتوحة."); return
    if bool(active_call.get("online",false)) and str(active_call.get("status","")) == "accepted":
        if not pending_incident_status.is_empty(): _notice("انتظر تأكيد الخادم للخطوة السابقة."); return
        var retry_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "enroute", "إعادة محاولة اعتماد توجه وحدة الإسعاف إلى البلاغ")
        if retry_error != OK:
            _notice("تعذرت إعادة محاولة تحديث حالة الوحدة: %s" % error_string(retry_error))
        else:
            pending_incident_status = "enroute"
            _notice("جارٍ إعادة اعتماد توجه وحدة الإسعاف إلى الموقع...")
        return
    if active_call.get("status") != "open": _notice("لا توجد بلاغات مفتوحة."); return
    if bool(active_call.get("online",false)):
        var claim_error: Error = ApiClient.claim_rp_emergency_incident(int(active_call.get("id",0)))
        if claim_error != OK: _notice("تعذر استلام البلاغ من الخادم: %s" % error_string(claim_error)); return
    active_call["status"] = "accepted"
    if game and game.has_method("_set_ems_ambulance"): game.call("_set_ems_ambulance", true)
    active_call["unit"] = "AMB-%03d" % (1 + calls.size() % 999)
    mission_stage = "enroute"
    ambulance_out = true
    _record("استلام البلاغ وإرسال " + str(active_call.unit))
    _save_data(); _refresh()
    _notice("تم تخصيص سيارة إسعاف. اتبع إحداثيات البلاغ وتوجه للمصاب.")

func _navigate_call() -> void:
    if active_call.is_empty(): _notice("لا يوجد موقع بلاغ."); return
    var p: Array = active_call.get("position", [0,0,0])
    mission_patient = Vector3(float(p[0]),float(p[1]),float(p[2]))
    _notice("موقع المصاب: X %.1f / Z %.1f — اتجه إلى علامة البلاغ." % [mission_patient.x,mission_patient.z])

func _assess() -> void:
    if not _at_scene(): return
    if mission_stage != "enroute" and mission_stage != "scene": _notice("استلم البلاغ أولاً."); return
    if bool(active_call.get("online",false)):
        if not pending_incident_status.is_empty(): _notice("انتظر تأكيد الخطوة السابقة من الخادم."); return
        var status_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "on_scene", "وصول الوحدة إلى موقع البلاغ")
        if status_error != OK:
            _notice("تعذر إرسال الوصول إلى الخادم: %s" % error_string(status_error))
            return
        pending_incident_status = "on_scene"
        _notice("جارٍ تأكيد وصول الوحدة إلى موقع البلاغ...")
        return
    mission_stage = "scene"
    _record("وصلت الوحدة إلى موقع المصاب — تقييم أولي: " + patient_condition)
    _notice("تم التقييم الأولي. الحالة: %s | العلامات الحيوية: %d%%" % [patient_condition,patient_hp])
    _refresh()

func _at_scene() -> bool:
    if game == null: return false
    if game.player.global_position.distance_to(mission_patient) > 18.0:
        _notice("أنت بعيد عن موقع البلاغ. اقترب لمسافة 18 متراً."); return false
    return true

func _first_aid() -> void:
    if mission_stage != "scene" or not _at_scene(): _notice("يجب الوصول إلى المصاب وتقييمه أولاً."); return
    if bool(active_call.get("online",false)):
        if treatment_request_pending: _notice("انتظر تأكيد العلاج السابق من الخادم."); return
        var treatment_error: Error = ApiClient.treat_rp_emergency_patient(int(active_call.get("id",0)), "first_aid")
        if treatment_error != OK:
            _notice("تعذر إرسال الإسعاف الأولي إلى الخادم: %s" % error_string(treatment_error))
        else:
            treatment_request_pending = true
            _notice("جارٍ اعتماد الإسعاف الأولي وتحديث حالة المصاب من الخادم...")
        return
    patient_hp = mini(100,patient_hp+28)
    patient_condition = "مستقر بعد الإنعاش الأولي"
    _record("إنعاش قلبي رئوي، إيقاف نزيف ومراقبة العلامات الحيوية")
    _refresh()
    _notice("استُخدمت إجراءات الإنعاش وإيقاف النزيف. جهّز النقل للمستشفى.")

func _use_kit() -> void:
    if mission_stage != "scene" or not _at_scene(): _notice("عدة الإسعاف تُستخدم بجانب المصاب فقط."); return
    if bool(active_call.get("online",false)):
        if treatment_request_pending: _notice("انتظر تأكيد العلاج السابق من الخادم."); return
        var treatment_error: Error = ApiClient.treat_rp_emergency_patient(int(active_call.get("id",0)), "medical_kit")
        if treatment_error != OK:
            _notice("تعذر إرسال استخدام حقيبة الإسعاف إلى الخادم: %s" % error_string(treatment_error))
        else:
            treatment_request_pending = true
            _notice("أُرسل طلب استخدام حقيبة الإسعاف. سيعتمد الخادم الاستهلاك والعلاج.")
        return
    if not GameCore.use_inventory_item("medical_kit", 1):
        _notice("لا توجد حقيبة إسعاف في مخزونك. استلم حصتك من مخزن المستشفى أولاً.")
        return
    patient_hp = mini(100,patient_hp+22)
    _record("استخدام حقيبة الإسعاف: ضماد، جبيرة، أكسجين")
    _refresh(); _notice("تم استهلاك حقيبة إسعاف واحدة: تضميد الجرح وتثبيت الإصابة وإعطاء الأكسجين.")

func _load_patient() -> void:
    if mission_stage != "scene" or not _at_scene(): _notice("اقترب من المصاب وأكمل التقييم قبل التحميل."); return
    if bool(active_call.get("online",false)):
        if not pending_incident_status.is_empty(): _notice("انتظر تأكيد الخطوة السابقة من الخادم."); return
        var transport_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "transporting", "تم تحميل المصاب وبدء نقله إلى المستشفى")
        if transport_error != OK:
            _notice("تعذر تسجيل بدء النقل على الخادم: %s" % error_string(transport_error))
            return
        pending_incident_status = "transporting"
        _notice("جارٍ تأكيد تحميل المصاب وبدء النقل...")
        return
    mission_stage = "transport"
    _record("تحميل المصاب وتثبيته على النقالة — النقل إلى المستشفى")
    _notice("تم تحميل المريض. قد السيارة/تحرك إلى مدخل المستشفى عند X 14 / Z -14.")

func _complete_mission() -> void:
    if mission_stage != "transport" or game == null:
        _notice("لا توجد حالة جاهزة للتسليم.")
        return
    if not bool(active_call.get("online", false)) or ApiClient.access_token.is_empty():
        _notice("لا يمكن اعتماد تسليم محلي. يجب أن تكون الحالة مرتبطة ببلاغ خادمي حقيقي.")
        return
    if not _at_hospital():
        _notice("توجه إلى مدخل المستشفى أو منطقة تسليم الحالات داخله.")
        return
    if not pending_incident_status.is_empty():
        _notice("انتظر تأكيد الخطوة السابقة من الخادم.")
        return
    var resolve_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "resolved", "تم تسليم المصاب فعلياً إلى المستشفى بعد النقل")
    if resolve_error != OK:
        _notice("تعذر إرسال التسليم إلى الخادم: %s. لم تُعتمد المهمة أو نقاطها." % error_string(resolve_error))
        return
    pending_incident_status = "resolved"
    _notice("تم إرسال التسليم إلى المستشفى. ينتظر النظام تأكيد الخادم قبل إغلاق البلاغ وتسجيل دليل مهمة النقل.")

func _finalize_mission_completion() -> void:
    # This is only called after the server confirms the hospital handoff.
    # Wages, service points and rank progression are never granted locally.
    active_call["status"] = "closed"
    active_call["closed"] = Time.get_datetime_string_from_system()
    _record("أكد الخادم تسليم الحالة إلى المستشفى؛ دليل النقل حُفظ في سجل الفصيل")
    mission_stage = ""
    pending_incident_status = ""
    ambulance_out = false
    _set_call_marker(Vector3.ZERO)
    if game and game.has_method("_set_ems_ambulance"):
        game.call("_set_ems_ambulance", false)
    if not ApiClient.access_token.is_empty():
        ApiClient.fetch_v27_faction_tasks()
        ApiClient.fetch_v41_faction_progression()
        ApiClient.fetch_v41_faction_service_points_ledger(20)
    _save_data()
    _refresh()
    _notice("تم تسليم الحالة واعتمادها خادمياً. ستظهر نقاط المهمة والترقية بعد إرسال المهمة ومراجعتها من قيادة الإسعاف.")


func _examine() -> void:
    if not _at_hospital(): _notice("يجب أن تكون داخل مبنى المستشفى أو عند مدخله."); return
    _record("فحص سريري: العلامات الحيوية، التقييم والإحالة")
    _notice("غرفة الفحص: تم تسجيل العلامات الحيوية وخطة العلاج.")

func _treat_hospital() -> void:
    if not _at_hospital(): _notice("غرفة العمليات والعلاج داخل المستشفى فقط."); return
    if current_rank not in ["طبيب","طبيب مختص","رئيس قسم","مدير طبي"]: _notice("هذه الخدمة تتطلب طبيباً مرخصاً أو أعلى."); return
    patient_hp = 100; patient_condition = "متعافٍ"
    _record("علاج بالمستشفى / تدخل جراحي — الحالة مستقرة")
    _notice("اكتمل العلاج. استقرت الحالة وغادر المريض بعد المراقبة.")


func _set_call_marker(world_position: Vector3) -> void:
    if is_instance_valid(call_marker):
        call_marker.queue_free()
        call_marker = null
    if game == null or world_position == Vector3.ZERO: return
    call_marker = Node3D.new()
    call_marker.name = "EMS_SOS_World_Marker"
    call_marker.position = game.to_local(world_position + Vector3(0,3.2,0))
    game.add_child(call_marker)
    var beacon := MeshInstance3D.new()
    var cylinder := CylinderMesh.new()
    cylinder.top_radius = 0.32
    cylinder.bottom_radius = 0.55
    cylinder.height = 2.4
    beacon.mesh = cylinder
    var mat := StandardMaterial3D.new()
    mat.albedo_color = Color(0.92,0.10,0.10,0.78)
    mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    mat.emission_enabled = true
    mat.emission = Color(0.8,0.04,0.02)
    beacon.material_override = mat
    call_marker.add_child(beacon)
    var label := Label3D.new()
    label.text = "SOS  •  EMS RESPONSE"
    label.position = Vector3(0,1.7,0)
    label.font_size = 34
    label.modulate = Color(1.0,0.9,0.82)
    label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
    call_marker.add_child(label)

func _at_hospital() -> bool:
    if game == null or not is_instance_valid(game.player): return false
    if bool(game.get("interior_active")) and str(game.get("active_interior_name")) == "مستشفى وايز سيتي العام": return true
    return game.player.global_position.distance_to(HOSPITAL) <= 30.0

func _open_server_roster() -> void:
    if ApiClient.access_token.is_empty():
        _notice("إدارة أعضاء الفصيل تتطلب تسجيل الدخول.")
        return
    if is_instance_valid(game):
        var roster_panel: Variant = game.get("faction_roster_panel")
        if is_instance_valid(roster_panel) and roster_panel.has_method("open_panel"):
            roster_panel.call("open_panel")
            return
    var roster_error: Error = ApiClient.fetch_v41_faction_members("", "all", "rank_desc", 1, 25)
    if roster_error != OK:
        _notice("تعذر تحميل أعضاء الإسعاف من الخادم: %s" % error_string(roster_error))
    else:
        _notice("جارٍ تحميل سجل الأعضاء الرسمي. تُنفذ الترقية والإجازات والصلاحيات من لوحة القيادة المعتمدة.")

func _open_faction_tasks() -> void:
    if ApiClient.access_token.is_empty():
        _notice("مهام الفصيل تتطلب تسجيل الدخول.")
        return
    var task_error: Error = ApiClient.fetch_v27_faction_tasks()
    if task_error != OK:
        _notice("تعذر تحميل مهام الإسعاف: %s" % error_string(task_error))
    else:
        _notice("جارٍ تحميل المهام المتسلسلة. لا تُحتسب نقاط الخدمة إلا بعد تنفيذ الحدث ومراجعة القيادة.")

func _show_records() -> void:
    if ApiClient.access_token.is_empty():
        _notice("سجل الخدمة الرسمي يتطلب تسجيل الدخول.")
        return
    var records_error: Error = ApiClient.fetch_v23_faction_records(20)
    if records_error != OK:
        _notice("تعذر تحميل سجل الخدمة الرسمي: %s" % error_string(records_error))
        return
    var points_error: Error = ApiClient.fetch_v41_faction_service_points_ledger(20)
    if points_error != OK:
        _notice("تم طلب سجل الإجراءات؛ تعذر تحديث سجل نقاط الخدمة: %s" % error_string(points_error))
    else:
        _notice("جارٍ تحميل سجل إجراءات الفصيل ونقاط الخدمة المعتمدة من الخادم.")

func handle_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "faction_membership":
        if success and bool(payload.get("member",false)) and str(payload.get("faction","")).to_lower() == "ems":
            current_rank = str(RANKS[clampi(int(payload.get("rank",1))-1,0,RANKS.size()-1)])
            on_duty = bool(payload.get("on_duty",false))
            _refresh()
    elif operation == "faction_duty":
        if success:
            on_duty = bool(payload.get("on_duty", false))
            if on_duty:
                _notice("اعتمد الخادم بدء مناوبة الإسعاف. يمكنك الآن استلام البلاغات الرسمية.")
            else:
                _notice("اعتمد الخادم إنهاء المناوبة. الرواتب ونقاط الخبرة تُسجل عبر نظام الفصيل الرسمي، لا من هذا الجهاز.")
            _save_data()
            _refresh()
        else:
            _notice("رفض الخادم تغيير المناوبة: %s" % payload.get("detail", ""))
    elif operation == "faction_apply":
        if success: _notice("تم تسجيل طلب الالتحاق رقم %s وبانتظار مراجعة الإدارة." % payload.get("application_id",""))
        else: _notice("تعذر تقديم طلب الالتحاق: %s" % payload.get("detail",""))
    elif operation == "rp_emergency_create":
        incident_create_pending = false
        if success:
            var incident: Dictionary = payload.get("incident", {})
            var confirmed_id := int(incident.get("id", 0))
            var position: Dictionary = incident.get("position", {})
            if confirmed_id <= 0 or position.is_empty():
                _notice("وصل رد غير مكتمل من مركز البلاغات؛ لم يتم إنشاء بلاغ محلي.")
                _refresh()
                return
            online_dispatch_id = confirmed_id
            mission_patient = Vector3(
                float(position.get("x", 0)),
                float(position.get("y", 0)),
                float(position.get("z", 0))
            )
            var confirmed_call := {
                "id": confirmed_id,
                "caller": str(incident.get("caller_id", "أنت")),
                "type": "إصابة طارئة",
                "position": [mission_patient.x, mission_patient.y, mission_patient.z],
                "details": str(incident.get("description", "بلاغ طبي")),
                "status": str(incident.get("status", "open")),
                "unit": str(incident.get("assigned_to", "")),
                "created": str(incident.get("created_at", "")),
                "online": true,
                "online_kind": "rp",
            }
            var existing_index := -1
            for index in range(calls.size()):
                if int(calls[index].get("id", 0)) == confirmed_id:
                    existing_index = index
                    break
            if existing_index >= 0:
                calls[existing_index] = confirmed_call
            else:
                calls.push_front(confirmed_call)
            active_call = confirmed_call
            _set_call_marker(mission_patient)
            _record("أكد مركز البلاغات إنشاء البلاغ الخادمي رقم %d" % confirmed_id)
            _save_data()
            _refresh()
            _notice("أُنشئ البلاغ رقم %d في مركز البلاغات، وموقعه مؤكد من الخادم." % confirmed_id)
        else:
            active_call = {}
            online_dispatch_id = 0
            mission_stage = ""
            if is_instance_valid(call_marker):
                call_marker.queue_free()
            call_marker = null
            _refresh()
            _notice("تعذر إنشاء البلاغ الطبي على الخادم: %s" % payload.get("detail", "أعد المحاولة بعد التحقق من الاتصال."))
    elif operation == "rp_emergency_list":
        _dispatch_request_pending = false
        if success:
            var items: Array = payload.get("incidents",[])
            for item in items:
                if typeof(item) != TYPE_DICTIONARY: continue
                var position: Dictionary = item.get("position",{})
                var found := false
                for existing in calls:
                    if int(existing.get("id",-1)) == int(item.get("id",-2)):
                        existing["status"] = str(item.get("status","open"))
                        existing["unit"] = str(item.get("assigned_to",""))
                        found = true
                        break
                if not found:
                    calls.push_front({"id":int(item.get("id",0)),"type":"إصابة طارئة","caller":str(item.get("caller_id","مواطن")),"details":str(item.get("description","بلاغ طبي")),"position":[float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0))],"status":str(item.get("status","open")),"unit":str(item.get("assigned_to","")),"online":true,"online_kind":"rp"})
            if active_call.is_empty() or str(active_call.get("status")) in ["closed","resolved"]:
                for call in calls:
                    if str(call.get("status")) == "open": active_call = call; break
            if not active_call.is_empty() and str(active_call.get("status")) == "open":
                var p: Array = active_call.get("position",[0,0,0])
                mission_patient = Vector3(float(p[0]),float(p[1]),float(p[2]))
                _set_call_marker(mission_patient)
            _save_data(); _refresh()
    elif operation == "rp_emergency_claim":
        if success:
            var incident: Dictionary = payload.get("incident",{})
            active_call["status"] = "accepted"
            var position: Dictionary = incident.get("position",{})
            if not position.is_empty():
                active_call["position"] = [float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0))]
                mission_patient = Vector3(float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0)))
            var status_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)),"enroute","تم تخصيص وحدة إسعاف وتوجهها إلى البلاغ")
            if status_error != OK:
                _notice("تم استلام الحالة لكن تعذر تحديث حالة الوحدة: %s" % error_string(status_error))
            else:
                pending_incident_status = "enroute"
                _notice("تم حجز البلاغ لك خادمياً. جارٍ اعتماد توجه الوحدة إلى الموقع.")
        else:
            active_call["status"] = "open"
            mission_stage = ""
            _notice("تعذر حجز البلاغ: %s" % payload.get("detail","قد يكون مسعف آخر استلمه"))
    elif operation == "rp_emergency_status":
        var requested_status := pending_incident_status
        pending_incident_status = ""
        if success:
            var incident_result: Dictionary = payload.get("incident",{})
            var server_status := str(incident_result.get("status",""))
            if server_status in ["enroute", "on_scene", "transporting", "resolved"]:
                active_call["status"] = server_status
            match requested_status:
                "on_scene":
                    mission_stage = "scene"
                    _record("أكد الخادم وصول الوحدة إلى موقع المصاب")
                    _notice("أكد الخادم وصول الوحدة. يمكن الآن تقييم المصاب.")
                "transporting":
                    mission_stage = "transport"
                    _record("أكد الخادم تحميل المصاب وبدء النقل")
                    _notice("أكد الخادم بدء النقل. توجه إلى المستشفى لتسليم الحالة.")
                "resolved":
                    _finalize_mission_completion()
                    return
            _save_data(); _refresh()
        else:
            _notice("رفض الخادم تحديث حالة البلاغ: %s. لم تُعتمد الخطوة أو مكافأتها." % payload.get("detail","خطأ غير معروف"))
            _save_data(); _refresh()
    elif operation == "rp_emergency_treat":
        treatment_request_pending = false
        if success:
            patient_hp = int(payload.get("health_after",patient_hp))
            patient_condition = "تم تسجيل العلاج الطبي على الخادم"
            _record("أكد الخادم تنفيذ العلاج الطبي وتحديث حالة المصاب")
            _save_data(); _refresh()
        else:
            _notice("رفض الخادم إجراء العلاج: %s. لم تُحدّث حالة المصاب." % payload.get("detail","خطأ غير معروف"))


func _record(text: String) -> void:
    records.push_front({"at":Time.get_datetime_string_from_system(),"event":text,"rank":current_rank})
    if records.size() > 100: records.resize(100)

func _notice(text: String) -> void:
    if info: info.text = "[b]%s[/b]\n\n%s" % [_summary(),text]

func _summary() -> String:
    var call_text := "لا توجد بلاغات"
    if not active_call.is_empty():
        call_text = "بلاغ #%s — %s — %s" % [active_call.get("id"), active_call.get("status"), active_call.get("unit", "بدون وحدة")]
    var log := ""
    for entry in records.slice(0, mini(4, records.size())):
        log += "\n• %s: %s" % [entry.get("at", ""), entry.get("event", "")]
    var leave_status := "في إجازة معتمدة" if _is_on_leave() else "متاح"
    return "الرتبة الخادمية: %s | الحالة: %s\nالمناوبة: %s | سيارة الإسعاف: %s\n%s\nالمصاب: %s (%d%%)\nالمستشفى: X 14 / Z -14\nالمكافآت والرتب ونقاط الخدمة: من الخادم الرسمي\nملاحظات الجلسة:%s" % [
        current_rank,
        leave_status,
        "على رأس العمل" if on_duty else "خارج الخدمة",
        "في مهمة" if ambulance_out else "متاحة",
        call_text,
        patient_condition,
        patient_hp,
        log
    ]

func _refresh() -> void:
    if info:
        info.text = _summary()

func _is_on_leave() -> bool:
    return bool(GameCore.profile.get("faction_on_leave", false))

func _save_data() -> void:
    var file := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
    if file:
        # Persist only local dispatch cache and session notes. Never cache authority data.
        file.store_string(JSON.stringify({
            "calls": calls,
            "records": records,
            "active_call": active_call,
            "patient_hp": patient_hp,
            "patient_condition": patient_condition
        }))

func _load_data() -> void:
    if not FileAccess.file_exists(SAVE_PATH):
        return
    var file := FileAccess.open(SAVE_PATH, FileAccess.READ)
    if file == null:
        return
    var data: Variant = JSON.parse_string(file.get_as_text())
    if not data is Dictionary:
        return
    if data.get("calls", []) is Array:
        calls.assign(data.get("calls", []))
    if data.get("records", []) is Array:
        records.assign(data.get("records", []))
    var saved_call: Variant = data.get("active_call", {})
    # Old local/offline calls are not valid emergency dispatches.
    active_call = saved_call if saved_call is Dictionary and bool(saved_call.get("online", false)) else {}
    patient_hp = clampi(int(data.get("patient_hp", 100)), 0, 100)
    patient_condition = str(data.get("patient_condition", "مستقر"))

