extends CanvasLayer
class_name WiseEmsHospital

const SAVE_PATH := "user://wise_ems_data.json"
const RANKS := ["ممرض", "مسعف", "مسعف أول", "فني طبي", "طبيب متدرب", "طبيب مقيم", "طبيب", "طبيب أول", "أخصائي / جراح", "استشاري أول", "كبير الجراحين / رئيس قسم", "نائب كبير الأطباء الثاني", "نائب كبير الأطباء الأول", "كبير الأطباء"]
const HOSPITAL := Vector3(14, 0, -14)
const CLINICS := [Vector3(35,0,44), Vector3(-88,0,62), Vector3(110,0,-72), Vector3(-42,0,-28)]
var game: Node3D
var panel: PanelContainer
var info: RichTextLabel
var name_input: LineEdit
var active_call: Dictionary = {}
var calls: Array[Dictionary] = []
var employees: Array[Dictionary] = []
var records: Array[Dictionary] = []
var current_rank := "مواطن"
var on_duty := false
var mission_stage := ""
var mission_patient := Vector3.ZERO
var patient_condition := "مستقر"
var patient_hp := 100
var shift_started := 0
var wages := 0
var ambulance_out := false
var _save_clock := 0.0
var _dispatch_poll_clock := 0.0
var _dispatch_request_pending := false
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
        var public_rank := RANKS.find(current_rank)
        if _dispatch_poll_clock >= 8.0 and not _dispatch_request_pending and faction in ["ems", "emergency medical services"] and public_rank >= 5:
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
    _button(box, "إسعاف أولي: استهلاك ضمادة", _first_aid)
    _button(box, "استخدام حقيبة طبية / تثبيت الإصابة", _use_kit)
    _button(box, "تثبيت مصاب فاقد الوعي — حقيبة علاج", _stabilize_patient)
    _button(box, "إنعاش مصاب فاقد الوعي — كيس دم", _revive_patient)
    _button(box, "تحميل المصاب ونقله للمستشفى", _load_patient)
    _button(box, "إنهاء المهمة وتسليم الحالة", _complete_mission)
    _button(box, "فحص سريري بالمستشفى", _examine)
    _button(box, "علاج / عملية جراحية", _treat_hospital)
    name_input = LineEdit.new()
    name_input.placeholder_text = "اسم الموظف (للتعيين/الإجازة)"
    box.add_child(name_input)
    _button(box, "تعيين موظف (مدير المستشفى)", _hire)
    _button(box, "ترقية الموظف التالي", _promote)
    _button(box, "منح إجازة / عودة من الإجازة", _leave)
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
    if game == null or not is_instance_valid(game.player): return
    if ApiClient.access_token.is_empty():
        _notice("تسجيل الدخول مطلوب لإرسال بلاغ إسعاف حقيقي إلى مركز الطوارئ.")
        return
    if not active_call.is_empty() and str(active_call.get("status")) not in ["closed", "resolved", "cancelled"]:
        _notice("لديك بلاغ قائم بالفعل."); return
    var pos: Vector3 = game.player.global_position
    var api_error: Error = ApiClient.create_rp_emergency_incident("ems", "medical", "حالة طبية طارئة — مصاب يحتاج إسعافاً فورياً")
    if api_error != OK:
        _notice("تعذر إرسال البلاغ إلى خادم الطوارئ: %s" % error_string(api_error)); return
    active_call = {"id":0,"caller":"لاعب","type":"إصابة طارئة","position":[pos.x,pos.y,pos.z],"details":"بلاغ قيد اعتماد الخادم","status":"creating","unit":"","created":Time.get_datetime_string_from_system(),"online":true,"online_kind":"rp","create_pending":true}
    calls.append(active_call)
    mission_patient = pos
    _record("إرسال بلاغ إسعاف — بانتظار رقم الحالة من الخادم")
    _save_data(); _refresh()
    _notice("أُرسل طلب البلاغ. انتظر تأكيد مركز الطوارئ قبل استلام الحالة أو علاجها.")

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
    if current_rank == "مواطن":
        _notice("يجب قبول طلب الالتحاق أولاً."); return
    if not ApiClient.access_token.is_empty():
        var faction := str(GameCore.profile.get("faction","")).to_lower()
        if faction not in ["ems","emergency medical services"]:
            _notice("يجب أن تقبل الإدارة طلب انضمامك إلى الإسعاف أولاً."); return
        var duty_error: Error = ApiClient.toggle_faction_duty()
        if duty_error != OK: _notice("تعذر تحديث المناوبة على الخادم: %s" % error_string(duty_error))
        else: _notice("جارٍ اعتماد حالة المناوبة على خادم الفصيل...")
        return
    on_duty = not on_duty
    if on_duty: shift_started = int(Time.get_unix_time_from_system())
    else:
        var mins := maxi(1, int((Time.get_unix_time_from_system()-shift_started)/60))
        var pay := mins * (100 + RANKS.find(current_rank)*30)
        wages += pay
        _record("إنهاء مناوبة (%d دقيقة) — أجر $%d" % [mins,pay])
        _notice("انتهت المناوبة. أضيف $%d إلى سجل الأجور." % pay)
    _save_data(); _refresh()

func _accept_call() -> void:
    if RANKS.find(current_rank) < 5: _notice("خدمة الاستجابة للطوارئ واستلام البلاغات تبدأ من الرتبة 5."); return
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
    if RANKS.find(current_rank) < 2: _notice("العلاج الأساسي يبدأ من الرتبة 2."); return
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
    if not GameCore.use_inventory_item("bandage", 1):
        _notice("لا توجد ضمادات كافية. استلمها من مستودع الإسعاف أولاً.")
        return
    patient_hp = mini(100,patient_hp+20)
    patient_condition = "مستقر بعد الإسعاف الأولي"
    _record("إنعاش قلبي رئوي، إيقاف نزيف ومراقبة العلامات الحيوية")
    _refresh()
    _notice("استُخدمت إجراءات الإنعاش وإيقاف النزيف. جهّز النقل للمستشفى.")

func _use_kit() -> void:
    if RANKS.find(current_rank) < 2: _notice("استخدام حقيبة العلاج يبدأ من الرتبة 2."); return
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

func _stabilize_patient() -> void:
    _request_ranked_field_treatment("stabilize", 5, "تثبيت المصاب يتطلب رتبة 4 أو أعلى وحقيبة علاج.")

func _revive_patient() -> void:
    _request_ranked_field_treatment("revive", 6, "الإنعاش المتقدم يتطلب رتبة 5 أو أعلى وكيس دم.")

func _request_ranked_field_treatment(treatment: String, minimum_rank: int, denial: String) -> void:
    if mission_stage != "scene" or not _at_scene():
        _notice("يجب الوصول إلى المصاب أولاً.")
        return
    if RANKS.find(current_rank) + 1 < minimum_rank:
        _notice(denial)
        return
    if not bool(active_call.get("online", false)) or int(active_call.get("id", 0)) <= 0:
        _notice("هذا الإجراء يتطلب بلاغاً معتمداً واتصالاً بالخادم لحماية المخزون وحالة المصاب.")
        return
    if treatment_request_pending:
        _notice("انتظر اعتماد الإجراء الطبي السابق.")
        return
    var treatment_error: Error = ApiClient.treat_rp_emergency_patient(int(active_call.get("id", 0)), treatment)
    if treatment_error != OK:
        _notice("تعذر إرسال الإجراء الطبي: %s" % error_string(treatment_error))
        return
    treatment_request_pending = true
    _notice("أُرسل طلب الإجراء. سيتحقق الخادم من حالة المصاب والرتبة وكيس الدم/حقيبة العلاج قبل الاستهلاك.")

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
    if mission_stage != "transport" or game == null: _notice("لا توجد حالة جاهزة للتسليم."); return
    if not _at_hospital():
        _notice("توجه إلى مدخل المستشفى أو منطقة تسليم الحالات داخله."); return
    if bool(active_call.get("online",false)):
        if not pending_incident_status.is_empty(): _notice("انتظر تأكيد الخطوة السابقة من الخادم."); return
        var resolve_error: Error = ApiClient.update_rp_emergency_incident(int(active_call.get("id",0)), "resolved", "تم تسليم المصاب فعلياً إلى المستشفى بعد النقل")
        if resolve_error != OK:
            _notice("تعذر إرسال التسليم إلى الخادم: %s. لم تُسجل مكافأة المهمة." % error_string(resolve_error))
            return
        pending_incident_status = "resolved"
        _notice("تم إرسال التسليم. تنتظر الوحدة تأكيد المستشفى من الخادم قبل اعتماد المكافأة.")
        return
    _finalize_mission_completion()


func _finalize_mission_completion() -> void:
    active_call["status"] = "closed"
    active_call["closed"] = Time.get_datetime_string_from_system()
    var reward := 650 + patient_hp * 3
    wages += reward
    var completed := 0
    for e in employees:
        if str(e.get("name")) == "اللاعب":
            completed = int(e.get("missions",0)) + 1
            e["missions"] = completed
            var career_rank: String = str(RANKS[mini(RANKS.size()-1, 1 + int(completed / 3))])
            e["rank"] = career_rank
            current_rank = career_rank
            break
    _record("تسليم الحالة للمستشفى — مكافأة مهمة $%d" % reward)
    if completed > 0 and completed % 3 == 0:
        _record("ترقية آلية حسب الخبرة والمهام: " + current_rank)
    mission_stage = ""
    pending_incident_status = ""
    ambulance_out = false
    _set_call_marker(Vector3.ZERO)
    if game and game.has_method("_set_ems_ambulance"): game.call("_set_ems_ambulance", false)
    _save_data(); _refresh(); _notice("تم تسليم الحالة بنجاح. استحقت الوحدة مكافأة $%d." % reward)

func _examine() -> void:
    if not _at_hospital(): _notice("يجب أن تكون داخل مبنى المستشفى أو عند مدخله."); return
    _record("فحص سريري: العلامات الحيوية، التقييم والإحالة")
    _notice("غرفة الفحص: تم تسجيل العلامات الحيوية وخطة العلاج.")

func _treat_hospital() -> void:
    if not _at_hospital(): _notice("غرفة العمليات والعلاج داخل المستشفى فقط."); return
    if RANKS.find(current_rank) < 4: _notice("العلاج النهائي بالمستشفى يبدأ من الرتبة 4 الطبية أو أعلى."); return
    if ApiClient.access_token.is_empty():
        _notice("العلاج الطبي المعتمد يتطلب اتصالاً بالخادم؛ لا يمكن منح تعافٍ محلي غير موثق.")
        return
    if active_call.is_empty() or not bool(active_call.get("online",false)) or str(active_call.get("status","")) != "resolved":
        _notice("يجب تسليم حالة إسعاف معتمدة إلى المستشفى أولاً.")
        return
    if treatment_request_pending:
        _notice("انتظر نتيجة طلب العلاج السابق.")
        return
    var treatment_error: Error = ApiClient.treat_rp_emergency_patient(int(active_call.get("id",0)), "hospital_treatment")
    if treatment_error != OK:
        _notice("تعذر إرسال العلاج إلى الخادم: %s" % error_string(treatment_error))
        return
    treatment_request_pending = true
    _notice("أُرسل طلب العلاج النهائي. لن تتغير صحة المريض إلا بعد تأكيد الخادم ووجود الطبيب والمريض داخل المستشفى.")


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

func _hire() -> void:
    if current_rank != "مدير طبي": _notice("صلاحية التعيين لمدير المستشفى فقط."); return
    var n := name_input.text.strip_edges()
    if n.is_empty(): _notice("أدخل اسم الموظف."); return
    employees.append({"name":n,"rank":"متدرب إسعاف","status":"موظف","leave":false,"pay":0})
    _record("تعيين موظف: " + n); _save_data(); _refresh()

func _promote() -> void:
    if current_rank not in ["رئيس قسم","مدير طبي"]: _notice("الترقية متاحة لرئيس الأطباء ومدير المستشفى."); return
    var n := name_input.text.strip_edges()
    for e in employees:
        if str(e.name) == n:
            var idx := RANKS.find(str(e.rank))
            if idx >= RANKS.size()-1: _notice("الموظف في أعلى رتبة."); return
            e.rank = RANKS[idx+1]; e.status = "موظف"
            _record("ترقية %s إلى %s" % [n,e.rank]); _save_data(); _refresh(); return
    _notice("لم يتم العثور على الموظف.")

func _leave() -> void:
    var n := name_input.text.strip_edges()
    for e in employees:
        if str(e.name) == n:
            e.leave = not bool(e.get("leave",false)); e.status = "في إجازة" if e.leave else "موظف"
            _record(("منح إجازة: " if e.leave else "عودة من الإجازة: ") + n); _save_data(); _refresh(); return
    _notice("لم يتم العثور على الموظف.")

func _show_records() -> void:
    _refresh()
    _notice("عرض أحدث 20 سجل مناوبة/مهمة في لوحة القسم.")


func handle_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "faction_membership":
        if success and bool(payload.get("member",false)) and str(payload.get("faction","")).to_lower() == "ems":
            current_rank = str(RANKS[clampi(int(payload.get("rank",1))-1,0,RANKS.size()-1)])
            on_duty = bool(payload.get("on_duty",false))
            _refresh()
    elif operation == "faction_duty":
        if success:
            on_duty = bool(payload.get("on_duty",false))
            if on_duty:
                shift_started = int(Time.get_unix_time_from_system())
                _notice("تم اعتماد بدء المناوبة في سجل الفصيل على الخادم.")
            else:
                var minutes := maxi(1,int((Time.get_unix_time_from_system()-shift_started)/60))
                var pay := minutes*(100+RANKS.find(current_rank)*30)
                wages += pay
                _record("إنهاء مناوبة خادمية (%d دقيقة) — سجل محلي $%d" % [minutes,pay])
                _notice("اعتمد الخادم إنهاء المناوبة. الأجر التفصيلي الرسمي يحدده نظام رواتب الفصيل.")
            _save_data(); _refresh()
        else:
            _notice("رفض الخادم تغيير المناوبة: %s" % payload.get("detail",""))
    elif operation == "faction_apply":
        if success: _notice("تم تسجيل طلب الالتحاق رقم %s وبانتظار مراجعة الإدارة." % payload.get("application_id",""))
        else: _notice("تعذر تقديم طلب الالتحاق: %s" % payload.get("detail",""))
    elif operation == "rp_emergency_create":
        if success:
            var incident: Dictionary = payload.get("incident",{})
            online_dispatch_id = int(incident.get("id",0))
            if not active_call.is_empty() and bool(active_call.get("create_pending",false)):
                active_call["id"] = online_dispatch_id
                active_call["status"] = str(incident.get("status","open"))
                active_call["create_pending"] = false
                active_call["online"] = true
                active_call["online_kind"] = "rp"
                var position: Dictionary = incident.get("position",{})
                active_call["position"] = [float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0))]
                mission_patient = Vector3(float(position.get("x",0)),float(position.get("y",0)),float(position.get("z",0)))
                _set_call_marker(mission_patient)
                _notice("اعتمد الخادم البلاغ الطبي رقم %d. أصبح متاحاً لمركز الإسعاف." % online_dispatch_id)
            else:
                _notice("وصل تأكيد البلاغ لكن لم تعد هناك عملية إنشاء محلية مطابقة.")
        else:
            if not active_call.is_empty() and bool(active_call.get("create_pending",false)):
                active_call.clear()
                mission_stage = ""
                _set_call_marker(Vector3.ZERO)
            _notice("تعذر إنشاء البلاغ الطبي على الخادم: %s" % payload.get("detail",""))
        _save_data(); _refresh()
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
            if str(payload.get("treatment","")) == "hospital_treatment":
                patient_condition = "متعافٍ — علاج المستشفى معتمد خادمياً"
                _record("اعتمد الخادم العلاج النهائي بالمستشفى؛ الصحة 100%")
            else:
                patient_condition = "تم تسجيل العلاج الطبي على الخادم"
                _record("أكد الخادم تنفيذ العلاج الطبي وتحديث حالة المصاب")
            _save_data(); _refresh()
            _notice("اعتمد الخادم العلاج الطبي. الصحة الحالية: %d%%." % patient_hp)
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
        call_text = "بلاغ #%s — %s — %s" % [active_call.get("id"),active_call.get("status"),active_call.get("unit","بدون وحدة")]
    var roster := ""
    for e in employees:
        roster += "\n• %s — %s (%s)" % [e.get("name"),e.get("rank"),e.get("status")]
    var log := ""
    for r in records.slice(0,mini(5,records.size())):
        log += "\n• %s: %s" % [r.get("at"),r.get("event")]
    return "الرتبة: %s | الحالة: %s | الأجور: $%d\nالمناوبة: %s | السيارة: %s\n%s\nالمصاب: %s (%d%%)\nالمستشفى: X 14 / Z -14\nالموظفون:%s\nآخر السجلات:%s" % [current_rank,"في إجازة" if _is_on_leave() else "متاح",wages,"على رأس العمل" if on_duty else "خارج الخدمة","في مهمة" if ambulance_out else "متاحة",call_text,patient_condition,patient_hp,roster,log]

func _refresh() -> void:
    if info: info.text = _summary()

func _is_on_leave() -> bool:
    for e in employees:
        if str(e.get("name")) == "اللاعب" and bool(e.get("leave",false)): return true
    return false

func _save_data() -> void:
    var f := FileAccess.open(SAVE_PATH,FileAccess.WRITE)
    if f: f.store_string(JSON.stringify({"calls":calls,"employees":employees,"records":records,"wages":wages,"active_call":active_call,"patient_hp":patient_hp,"patient_condition":patient_condition}))

func _load_data() -> void:
    if not FileAccess.file_exists(SAVE_PATH): return
    var f := FileAccess.open(SAVE_PATH,FileAccess.READ)
    if not f: return
    var d = JSON.parse_string(f.get_as_text())
    if typeof(d) != TYPE_DICTIONARY: return
    calls.assign(d.get("calls",[])); employees.assign(d.get("employees",[])); records.assign(d.get("records",[]))
    wages = int(d.get("wages",0)); active_call = d.get("active_call",{})
    patient_hp = int(d.get("patient_hp",100)); patient_condition = str(d.get("patient_condition","مستقر"))
    for e in employees:
        if str(e.get("name")) == "اللاعب": current_rank = str(e.get("rank","مواطن"))
