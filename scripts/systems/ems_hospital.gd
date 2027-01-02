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
var online_dispatch_id := 0
var pending_incident_status := ""
var treatment_request_pending := false
var incident_create_pending := false
var incident_claim_pending := false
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
    _button(box, "علاج الشخصية داخل المستشفى", _treat_hospital)
    _button(box, "قائمة أعضاء الإسعاف والرتب والصلاحيات", _open_server_roster)
    _button(box, "مهام الإسعاف والتقدم", _open_faction_tasks)
    _button(box, "مركبات هيئة الإسعاف", _open_server_faction_fleet)
    _button(box, "تحديث سجل الخدمة والتقدم", _show_records)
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
    if not is_instance_valid(game) or not is_instance_valid(game.player):
        _notice("يتعذر تحديد موقع اللاعب حالياً.")
        return
    if ApiClient.access_token.is_empty():
        _notice("إرسال بلاغ إسعاف يتطلب تسجيل الدخول والاتصال بأحد الخوادم.")
        return
    if incident_create_pending:
        _notice("جارٍ إرسال البلاغ؛ انتظر تأكيد مركز العمليات.")
        return
    if not active_call.is_empty() and str(active_call.get("status","")) not in ["closed","resolved","cancelled"]:
        _notice("لديك بلاغ طبي قائم بالفعل.")
        return
    var api_error: Error = ApiClient.create_rp_emergency_incident("ems", "medical", "حالة طبية طارئة — مصاب يحتاج إسعافاً فورياً")
    if api_error != OK:
        _notice("تعذر إرسال البلاغ إلى خادم الطوارئ: %s" % error_string(api_error))
        return
    incident_create_pending = true
    _notice("أُرسل طلب البلاغ إلى مركز العمليات. لن يظهر البلاغ حتى يؤكد الخادم رقمه وموقعه.")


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
        _notice("تسجيل الدخول إلى خادم اللعبة مطلوب لبدء مناوبة الإسعاف.")
        return
    var faction := str(GameCore.profile.get("faction","")).to_lower()
    if faction not in ["ems","emergency medical services"]:
        _notice("يجب أن تكون عضواً معتمداً في هيئة الإسعاف أولاً.")
        ApiClient.fetch_faction_membership()
        return
    var duty_error: Error = ApiClient.toggle_faction_duty()
    if duty_error != OK:
        _notice("تعذر تحديث المناوبة على الخادم: %s" % error_string(duty_error))
    else:
        _notice("أُرسل طلب تغيير المناوبة؛ ستظهر الحالة بعد تأكيد الخادم.")


func _accept_call() -> void:
    if ApiClient.access_token.is_empty():
        _notice("استلام البلاغات يتطلب اتصالاً بالخادم.")
        return
    if not on_duty:
        _notice("ابدأ المناوبة المعتمدة من الخادم قبل استلام البلاغات.")
        return
    if active_call.is_empty() or not bool(active_call.get("online",false)):
        _notice("لا يوجد بلاغ خادمي متاح للاستلام.")
        return
    if incident_claim_pending or not pending_incident_status.is_empty():
        _notice("يوجد طلب استلام أو تحديث حالة قيد التأكيد.")
        return
    var incident_id := int(active_call.get("id",0))
    if incident_id <= 0:
        _notice("رقم البلاغ غير صالح؛ أعد تحميل قائمة البلاغات.")
        return
    if str(active_call.get("status","")) == "accepted":
        var retry_error: Error = ApiClient.update_rp_emergency_incident(incident_id, "enroute", "إعادة محاولة اعتماد توجه وحدة الإسعاف إلى البلاغ")
        if retry_error != OK:
            _notice("تعذرت إعادة محاولة تحديث حالة الوحدة: %s" % error_string(retry_error))
        else:
            pending_incident_status = "enroute"
            _notice("جارٍ اعتماد توجه وحدة الإسعاف إلى الموقع...")
        return
    if str(active_call.get("status","")) != "open":
        _notice("البلاغ لم يعد متاحاً للاستلام.")
        return
    var claim_error: Error = ApiClient.claim_rp_emergency_incident(incident_id)
    if claim_error != OK:
        _notice("تعذر إرسال طلب استلام البلاغ: %s" % error_string(claim_error))
        return
    incident_claim_pending = true
    _notice("أُرسل طلب استلام البلاغ؛ لن تُخصص المركبة قبل موافقة الخادم.")


func _navigate_call() -> void:
    if active_call.is_empty(): _notice("لا يوجد موقع بلاغ."); return
    var p: Array = active_call.get("position", [0,0,0])
    mission_patient = Vector3(float(p[0]),float(p[1]),float(p[2]))
    _notice("موقع المصاب: X %.1f / Z %.1f — اتجه إلى علامة البلاغ." % [mission_patient.x,mission_patient.z])

func _assess() -> void:
    if not _at_scene():
        return
    if ApiClient.access_token.is_empty() or active_call.is_empty() or not bool(active_call.get("online",false)):
        _notice("تقييم الحالة يتطلب بلاغاً خادمياً معتمداً.")
        return
    if mission_stage != "enroute" and mission_stage != "scene":
        _notice("استلم البلاغ وتوجه إلى المصاب أولاً.")
        return
    if not pending_incident_status.is_empty():
        _notice("انتظر تأكيد الخطوة السابقة من الخادم.")
        return
    var status_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "on_scene", "وصول الوحدة إلى موقع البلاغ")
    if status_error != OK:
        _notice("تعذر إرسال الوصول إلى الخادم: %s" % error_string(status_error))
        return
    pending_incident_status = "on_scene"
    _notice("جارٍ تأكيد وصول الوحدة إلى موقع البلاغ من مركز العمليات...")


func _at_scene() -> bool:
    if game == null: return false
    if game.player.global_position.distance_to(mission_patient) > 18.0:
        _notice("أنت بعيد عن موقع البلاغ. اقترب لمسافة 18 متراً."); return false
    return true

func _first_aid() -> void:
    if mission_stage != "scene" or not _at_scene():
        _notice("يجب الوصول إلى المصاب وتقييم الحالة أولاً.")
        return
    if ApiClient.access_token.is_empty() or active_call.is_empty() or not bool(active_call.get("online",false)):
        _notice("العلاج الطبي يتطلب حالة إسعاف معتمدة من الخادم.")
        return
    if treatment_request_pending:
        _notice("انتظر تأكيد العلاج السابق من الخادم.")
        return
    var treatment_error: Error = ApiClient.treat_rp_emergency_patient(int(active_call.get("id",0)), "first_aid")
    if treatment_error != OK:
        _notice("تعذر إرسال الإسعاف الأولي إلى الخادم: %s" % error_string(treatment_error))
    else:
        treatment_request_pending = true
        _notice("جارٍ اعتماد الإسعاف الأولي وتحديث حالة المصاب من الخادم...")


func _use_kit() -> void:
    if mission_stage != "scene" or not _at_scene():
        _notice("عدة الإسعاف تُستخدم بجانب المصاب بعد التقييم فقط.")
        return
    if ApiClient.access_token.is_empty() or active_call.is_empty() or not bool(active_call.get("online",false)):
        _notice("استهلاك عدة الإسعاف يجب أن يُسجل في بلاغ خادمي معتمد.")
        return
    if treatment_request_pending:
        _notice("انتظر تأكيد العلاج السابق من الخادم.")
        return
    var treatment_error: Error = ApiClient.treat_rp_emergency_patient(int(active_call.get("id",0)), "medical_kit")
    if treatment_error != OK:
        _notice("تعذر إرسال استخدام حقيبة الإسعاف إلى الخادم: %s" % error_string(treatment_error))
    else:
        treatment_request_pending = true
        _notice("أُرسل طلب استخدام حقيبة الإسعاف؛ سيعتمد الخادم المخزون والعلاج.")


func _load_patient() -> void:
    if mission_stage != "scene" or not _at_scene():
        _notice("اقترب من المصاب وأكمل التقييم قبل التحميل.")
        return
    if ApiClient.access_token.is_empty() or active_call.is_empty() or not bool(active_call.get("online",false)):
        _notice("تسجيل نقل المصاب يتطلب بلاغاً خادمياً معتمداً.")
        return
    if not pending_incident_status.is_empty():
        _notice("انتظر تأكيد الخطوة السابقة من الخادم.")
        return
    var transport_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "transporting", "تم تحميل المصاب وبدء نقله إلى المستشفى")
    if transport_error != OK:
        _notice("تعذر تسجيل بدء النقل على الخادم: %s" % error_string(transport_error))
        return
    pending_incident_status = "transporting"
    _notice("جارٍ تأكيد تحميل المصاب وبدء النقل من مركز العمليات...")


func _complete_mission() -> void:
    if mission_stage != "transport" or game == null:
        _notice("لا توجد حالة نقل جاهزة للتسليم.")
        return
    if not _at_hospital():
        _notice("توجه إلى مدخل المستشفى أو منطقة تسليم الحالات داخله.")
        return
    if ApiClient.access_token.is_empty() or active_call.is_empty() or not bool(active_call.get("online",false)):
        _notice("لا يمكن اعتماد تسليم دون بلاغ إسعاف خادمي.")
        return
    if not pending_incident_status.is_empty():
        _notice("انتظر تأكيد الخطوة السابقة من الخادم.")
        return
    var resolve_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "resolved", "تم تسليم المصاب فعلياً إلى المستشفى بعد النقل")
    if resolve_error != OK:
        _notice("تعذر إرسال التسليم إلى الخادم: %s. لم تُسجل مكافأة المهمة." % error_string(resolve_error))
        return
    pending_incident_status = "resolved"
    _notice("تم إرسال التسليم. تنتظر الوحدة تأكيد المستشفى من الخادم قبل إغلاق البلاغ.")


func _finalize_mission_completion() -> void:
    if active_call.is_empty():
        return
    active_call["status"] = "resolved"
    _record("أكد الخادم تسليم المصاب إلى المستشفى وإغلاق البلاغ")
    mission_stage = ""
    pending_incident_status = ""
    ambulance_out = false
    _set_call_marker(Vector3.ZERO)
    if game and game.has_method("_set_ems_ambulance"):
        game.call("_set_ems_ambulance", false)
    ApiClient.fetch_v41_faction_progression()
    ApiClient.fetch_v41_faction_service_points_ledger(20)
    ApiClient.fetch_v23_faction_records(20)
    ApiClient.fetch_faction_membership()
    _save_data()
    _refresh()
    _notice("أكد الخادم تسليم الحالة. تم تحديث سجل الإسعاف وتقدم الخدمة من الخادم.")


func _examine() -> void:
    if not _at_hospital(): _notice("يجب أن تكون داخل مبنى المستشفى أو عند مدخله."); return
    _record("فحص سريري: العلامات الحيوية، التقييم والإحالة")
    _notice("غرفة الفحص: تم تسجيل العلامات الحيوية وخطة العلاج.")

func _treat_hospital() -> void:
    if not _at_hospital():
        _notice("العلاج الطبي متاح من داخل المستشفى أو عند مدخله فقط.")
        return
    if ApiClient.access_token.is_empty():
        _notice("العلاج الطبي يحتاج إلى حساب متصل حتى تُحدّث الصحة والمحفظة خادمياً.")
        return
    var treatment_error: Error = ApiClient.request_hospital_treatment()
    if treatment_error != OK:
        _notice("تعذر إرسال طلب العلاج: %s" % error_string(treatment_error))
        return
    _notice("أُرسل طلب العلاج إلى المستشفى. سيُحدّث الخادم الصحة والرصيد بعد التحقق من الموقع والتكلفة.")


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
        _notice("قائمة الأعضاء والرتب تتطلب اتصالاً خادمياً.")
        return
    if not is_instance_valid(game) or not is_instance_valid(game.faction_roster_panel):
        _notice("لوحة أعضاء الفصيل غير متاحة حالياً.")
        return
    game.faction_roster_panel.call("open_panel")

func _open_faction_tasks() -> void:
    if ApiClient.access_token.is_empty():
        _notice("مهام الإسعاف المتسلسلة تتطلب تسجيل الدخول.")
        return
    var task_error: Error = ApiClient.fetch_v27_faction_tasks()
    if task_error != OK:
        _notice("تعذر تحميل مهام الإسعاف: %s" % error_string(task_error))
    else:
        _notice("جارٍ تحميل مهام الإسعاف المتسلسلة. لا تُحتسب نقاط الخدمة إلا بعد تنفيذ الدليل ومراجعة القيادة.")

func _open_server_faction_fleet() -> void:
    if ApiClient.access_token.is_empty():
        _notice("أسطول الإسعاف الرسمي يتطلب تسجيل الدخول.")
        return
    var fleet_error: Error = ApiClient.fetch_v27_faction_fleet()
    if fleet_error != OK:
        _notice("تعذر تحميل أسطول الإسعاف: %s" % error_string(fleet_error))
    else:
        _notice("جارٍ تحميل مركبات الإسعاف المصرح بها وفق الرتبة والوحدة والتأهيل.")

func _show_records() -> void:
    if ApiClient.access_token.is_empty():
        _notice("سجل المناوبات ونقاط الخدمة الرسمي يتطلب تسجيل الدخول.")
        return
    var progression_error: Error = ApiClient.fetch_v41_faction_progression()
    var ledger_error: Error = ApiClient.fetch_v41_faction_service_points_ledger(20)
    var records_error: Error = ApiClient.fetch_v23_faction_records(20)
    if progression_error != OK and ledger_error != OK and records_error != OK:
        _notice("تعذر تحميل سجل الخدمة من الخادم.")
    else:
        _notice("أُرسلت طلبات تحديث الرتبة ونقاط الخدمة وسجل مهام الإسعاف من الخادم.")


func handle_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "faction_membership":
        if success and bool(payload.get("member",false)) and str(payload.get("faction","")).to_lower() == "ems":
            current_rank = str(RANKS[clampi(int(payload.get("rank",1))-1,0,RANKS.size()-1)])
            on_duty = bool(payload.get("on_duty",false))
            _refresh()
    elif operation == "faction_duty":
        if success:
            on_duty = bool(payload.get("on_duty",false))
            _record("اعتمد الخادم " + ("بدء مناوبة الإسعاف" if on_duty else "إنهاء مناوبة الإسعاف"))
            ApiClient.fetch_v41_faction_progression()
            ApiClient.fetch_v41_faction_service_points_ledger(20)
            ApiClient.fetch_v23_faction_records(20)
            _notice("اعتمد الخادم حالة المناوبة. الراتب ونقاط الخدمة والسجل الرسمي تُقرأ من نظام الفصيل.")
            _save_data()
            _refresh()
        else:
            _notice("رفض الخادم تغيير المناوبة: %s" % payload.get("detail",""))
    elif operation == "faction_apply":
        if success: _notice("تم تسجيل طلب الالتحاق رقم %s وبانتظار مراجعة الإدارة." % payload.get("application_id",""))
        else: _notice("تعذر تقديم طلب الالتحاق: %s" % payload.get("detail",""))
    elif operation == "hospital_treatment":
        if success:
            var cost := int(payload.get("cost",0))
            var health := int(payload.get("health",100))
            var cash := int(payload.get("cash",0))
            ApiClient.fetch_medical_status()
            _notice("أكد الخادم العلاج الطبي. الصحة: %d%% | التكلفة: $%d | الرصيد: $%d." % [health,cost,cash])
        else:
            _notice("رفض الخادم العلاج الطبي: %s" % payload.get("detail","تحقق من موقع المستشفى ورصيدك."))
    elif operation == "rp_emergency_create":
        incident_create_pending = false
        if success:
            var incident: Dictionary = payload.get("incident",{})
            var confirmed_id := int(incident.get("id",0))
            var position: Dictionary = incident.get("position",{})
            if confirmed_id <= 0 or position.is_empty():
                active_call = {}
                _notice("رد الخادم لا يحتوي رقم بلاغ وموقعاً صالحين؛ لم تُنشأ حالة محلية.")
                return
            var confirmed_call: Dictionary = {
                "id": confirmed_id,
                "caller": str(incident.get("caller_id","مواطن")),
                "type": "إصابة طارئة",
                "position": [float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0))],
                "details": str(incident.get("description","بلاغ طبي")),
                "status": str(incident.get("status","open")),
                "unit": str(incident.get("assigned_to","")),
                "created": str(incident.get("created_at","")),
                "online": true,
                "online_kind": "rp"
            }
            active_call = confirmed_call
            online_dispatch_id = confirmed_id
            calls.push_front(confirmed_call)
            mission_patient = Vector3(float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0)))
            _set_call_marker(mission_patient)
            patient_condition = "بانتظار تقييم المسعف"
            patient_hp = 100
            _record("أكد الخادم إنشاء البلاغ الطبي رقم %d" % confirmed_id)
            _save_data()
            _notice("أنشأ الخادم بلاغ الإسعاف رقم %d وأكد موقع المصاب." % confirmed_id)
        else:
            active_call = {}
            _notice("تعذر إنشاء البلاغ الطبي على الخادم: %s" % payload.get("detail",""))
    elif operation == "rp_emergency_list":
        _dispatch_request_pending = false
        if success:
            var items: Array = payload.get("incidents",[])
            for item in items:
                if typeof(item) != TYPE_DICTIONARY:
                    continue
                var incident_id := int(item.get("id",0))
                var position: Dictionary = item.get("position",{})
                if incident_id <= 0 or position.is_empty():
                    continue
                var server_call: Dictionary = {
                    "id": incident_id,
                    "type": "إصابة طارئة",
                    "caller": str(item.get("caller_id","مواطن")),
                    "details": str(item.get("description","بلاغ طبي")),
                    "position": [float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0))],
                    "status": str(item.get("status","open")),
                    "unit": str(item.get("assigned_to","")),
                    "assigned_to": int(item.get("assigned_to",0)),
                    "created": str(item.get("created_at","")),
                    "online": true,
                    "online_kind": "rp"
                }
                var found := false
                for existing in calls:
                    if int(existing.get("id",-1)) == incident_id:
                        existing.merge(server_call,true)
                        found = true
                        break
                if not found:
                    calls.push_front(server_call)

            # Restore an incident already assigned to this EMS character after reconnect.
            var my_active_call: Dictionary = {}
            for call in calls:
                var call_status := str(call.get("status",""))
                if int(call.get("assigned_to",0)) == ApiClient.current_account_id and call_status in ["accepted","enroute","on_scene","transporting"]:
                    my_active_call = call
                    break
            if not my_active_call.is_empty():
                active_call = my_active_call
                online_dispatch_id = int(active_call.get("id",0))
                var my_position: Array = active_call.get("position",[0,0,0])
                mission_patient = Vector3(float(my_position[0]),float(my_position[1]),float(my_position[2]))
                ambulance_out = true
                match str(active_call.get("status","")):
                    "accepted":
                        # Claim succeeded but the enroute transition may not have completed yet.
                        mission_stage = ""
                    "enroute":
                        mission_stage = "enroute"
                    "on_scene":
                        mission_stage = "scene"
                    "transporting":
                        mission_stage = "transport"
                _set_call_marker(mission_patient)
            elif active_call.is_empty() or str(active_call.get("status","")) in ["closed","resolved","cancelled"]:
                active_call = {}
                ambulance_out = false
                mission_stage = ""
                for call in calls:
                    if str(call.get("status","")) == "open" and int(call.get("assigned_to",0)) == 0:
                        active_call = call
                        var open_position: Array = active_call.get("position",[0,0,0])
                        mission_patient = Vector3(float(open_position[0]),float(open_position[1]),float(open_position[2]))
                        _set_call_marker(mission_patient)
                        break
            _save_data()
            _refresh()
    elif operation == "rp_emergency_claim":
        incident_claim_pending = false
        if success:
            var incident: Dictionary = payload.get("incident",{})
            var confirmed_id := int(incident.get("id",0))
            if confirmed_id <= 0 or active_call.is_empty() or confirmed_id != int(active_call.get("id",0)):
                _notice("تعذر مطابقة رد استلام البلاغ مع البلاغ الحالي.")
                return
            active_call["status"] = "accepted"
            active_call["unit"] = str(incident.get("assigned_to",""))
            var position: Dictionary = incident.get("position",{})
            if not position.is_empty():
                active_call["position"] = [float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0))]
                mission_patient = Vector3(float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0)))
                _set_call_marker(mission_patient)
            if game and game.has_method("_set_ems_ambulance"):
                game.call("_set_ems_ambulance", true)
            ambulance_out = true
            var status_error: Error = ApiClient.update_rp_emergency_incident(confirmed_id, "enroute", "تم تخصيص وحدة إسعاف وتوجهها إلى البلاغ")
            if status_error != OK:
                _notice("اعتمد الخادم استلام البلاغ، لكن تعذر إرسال حالة التوجه: %s" % error_string(status_error))
                _refresh()
            else:
                pending_incident_status = "enroute"
                _notice("اعتمد الخادم استلام البلاغ. جارٍ تسجيل توجه سيارة الإسعاف.")
        else:
            _notice("رفض الخادم استلام البلاغ: %s" % payload.get("detail","قد يكون مسعف آخر استلمه"))
    elif operation == "rp_emergency_status":
        var requested_status := pending_incident_status
        pending_incident_status = ""
        if success:
            var incident_result: Dictionary = payload.get("incident",{})
            var server_status := str(incident_result.get("status",""))
            if server_status in ["enroute", "on_scene", "transporting", "resolved"]:
                active_call["status"] = server_status
            match requested_status:
                "enroute":
                    mission_stage = "enroute"
                    ambulance_out = true
                    _record("أكد الخادم توجه وحدة الإسعاف إلى البلاغ")
                    _notice("اعتمد مركز العمليات تحرك سيارة الإسعاف؛ اتبع علامة موقع المصاب.")
                "on_scene":
                    mission_stage = "scene"
                    _record("أكد الخادم وصول الوحدة إلى موقع المصاب")
                    _notice("أكد الخادم وصول الوحدة. يمكن الآن تقييم المصاب.")
                "transporting":
                    mission_stage = "transport"
                    _record("أكد الخادم تحميل المصاب وبدء النقل")
                    _notice("أكد الخادم بدء النقل. توجه إلى المستشفى لتسليم الحالة.")
                "resolved":
                    patient_hp = int(payload.get("patient_health",75))
                    patient_condition = "تم تسليم المصاب إلى المستشفى واستعاد وعيه"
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
        call_text = "بلاغ #%s — %s — %s" % [active_call.get("id"),active_call.get("status"),active_call.get("unit","بانتظار التخصيص")]
    var log := ""
    for r in records.slice(0,mini(5,records.size())):
        log += "\n• %s: %s" % [r.get("at"),r.get("event")]
    return "الرتبة المعتمدة: %s\nالمناوبة: %s | سيارة الإسعاف: %s\n%s\nالمصاب: %s (%d%%)\nالمستشفى: X 14 / Z -14\nالأعضاء والرواتب ونقاط الخدمة: من الخادم\nآخر ملاحظات العرض:%s" % [current_rank,"على رأس العمل" if on_duty else "خارج الخدمة","في مهمة" if ambulance_out else "متاحة",call_text,patient_condition,patient_hp,log]

func _refresh() -> void:
    if info: info.text = _summary()

func _save_data() -> void:
    # Cache display notes only; membership, roster, payroll and active incidents are server-owned.
    var f := FileAccess.open(SAVE_PATH,FileAccess.WRITE)
    if f:
        f.store_string(JSON.stringify({"records":records}))

func _load_data() -> void:
    if not FileAccess.file_exists(SAVE_PATH):
        return
    var f := FileAccess.open(SAVE_PATH,FileAccess.READ)
    if not f:
        return
    var d = JSON.parse_string(f.get_as_text())
    if typeof(d) == TYPE_DICTIONARY:
        records.assign(d.get("records",[]))
