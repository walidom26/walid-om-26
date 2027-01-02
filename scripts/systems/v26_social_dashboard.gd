extends CanvasLayer
## Arabic V26 player-facing dashboard. It uses the existing server APIs; no fake voice is shown.
signal event_waypoint_requested(active: bool, position: Vector3, caption: String)

var panel: PanelContainer
var output: RichTextLabel
var status_line: Label
var target_input: LineEdit
var gift_input: LineEdit
var group_input: LineEdit
var relation_id_input: LineEdit
var group_id_input: LineEdit
var group_member_input: LineEdit
var group_action_select: OptionButton
var event_id_input: LineEdit
var location_input: LineEdit
var v96_event_select: OptionButton
var v96_role_select: OptionButton

const BG := Color("#0F141E")
const CARD := Color("#171F2B")
const TEAL := Color("#D4AF37")
const GOLD := Color("#E9D9A6")
const INK := Color("#F5F1E8")

func _ready() -> void:
    layer = 70
    ApiClient.request_finished.connect(_on_request_finished)
    _build()
    visible = false

func _style(bg: Color, border := Color("#294650")) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = bg; s.border_color = border; s.set_border_width_all(1); s.set_corner_radius_all(10)
    s.content_margin_left = 14; s.content_margin_right = 14; s.content_margin_top = 10; s.content_margin_bottom = 10
    return s

func _button(text: String, cb: Callable, primary := false) -> Button:
    var b := Button.new(); b.text = text; b.custom_minimum_size.y = 42; b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    b.add_theme_font_size_override("font_size", 15); b.add_theme_color_override("font_color", Color("#102027") if primary else INK)
    b.add_theme_stylebox_override("normal", _style(TEAL if primary else CARD, TEAL if primary else Color("#294650")))
    b.add_theme_stylebox_override("hover", _style(Color("#2B2618"), Color("#D4AF37"))); b.pressed.connect(cb); return b

func _line(placeholder: String) -> LineEdit:
    var e := LineEdit.new(); e.placeholder_text = placeholder; e.alignment = HORIZONTAL_ALIGNMENT_RIGHT; e.custom_minimum_size.y = 42
    e.add_theme_color_override("font_color", INK); e.add_theme_stylebox_override("normal", _style(Color("#102027"))); return e

func _label(text: String, size := 15, color := INK) -> Label:
    var l := Label.new(); l.text = text; l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT; l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    l.add_theme_font_size_override("font_size", size); l.add_theme_color_override("font_color", color); return l

func _build() -> void:
    panel = PanelContainer.new(); panel.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); panel.add_theme_stylebox_override("panel", _style(BG, TEAL)); add_child(panel)
    var margin := MarginContainer.new(); margin.add_theme_constant_override("margin_left", 14); margin.add_theme_constant_override("margin_right", 14); margin.add_theme_constant_override("margin_top", 12); margin.add_theme_constant_override("margin_bottom", 12); panel.add_child(margin)
    var page_scroll := ScrollContainer.new()
    page_scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    page_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    page_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    margin.add_child(page_scroll)
    var root := VBoxContainer.new()
    root.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    root.add_theme_constant_override("separation", 10)
    page_scroll.add_child(root)
    var header := HBoxContainer.new(); root.add_child(header); var title := _label("مركز المدينة V26 — العلاقات والعالم الحي", 25, TEAL); title.size_flags_horizontal = Control.SIZE_EXPAND_FILL; header.add_child(title); header.add_child(_button("إغلاق", func(): visible = false))
    root.add_child(_label("المكالمات الصوتية غير مفعّلة: يعرض النظام signaling-only فقط حتى نشر WebRTC/SFU وTURN فعليين.", 13, GOLD))
    var row1 := HBoxContainer.new(); root.add_child(row1)
    row1.add_child(_button("كتالوج V26", func(): V26WorldService.catalog(), true)); row1.add_child(_button("حالة العالم", func(): V26WorldService.world_state())); row1.add_child(_button("الفعاليات", func(): V26WorldService.events())); row1.add_child(_button("الحوادث", func(): V26WorldService.incidents()))
    var missions_row := HBoxContainer.new(); root.add_child(missions_row)
    missions_row.add_child(_button("المهام اليومية V52", func(): ApiClient.fetch_v52_daily_missions(), true))
    missions_row.add_child(_button("استلام مكافأة المهمة", func(): ApiClient.claim_v52_daily_mission("two_civilian_jobs")))
    var v96_card := PanelContainer.new()
    v96_card.add_theme_stylebox_override("panel", _style(Color("#141C28"), Color("#D4AF37")))
    root.add_child(v96_card)
    var v96_box := VBoxContainer.new()
    v96_box.add_theme_constant_override("separation", 7)
    v96_card.add_child(v96_box)
    var v96_header := HBoxContainer.new()
    v96_box.add_child(v96_header)
    var v96_title := _label("روزنامة فعاليات WISE CITY V96", 18, GOLD)
    v96_title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    v96_header.add_child(v96_title)
    v96_header.add_child(_button("تحديث الجدول", func(): ApiClient.fetch_v96_live_event_schedule(), true))
    v96_box.add_child(_label("فعاليات يومية متغيرة، لقاءات مدنية، أنشطة عصابات ومناورات الفصائل. الحضور يُثبت من موقع الخادم.", 12, INK))
    v96_event_select = OptionButton.new()
    v96_event_select.custom_minimum_size.y = 42
    v96_event_select.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    v96_event_select.add_theme_color_override("font_color", INK)
    v96_event_select.add_theme_stylebox_override("normal", _style(Color("#0F141E"), Color("#8D7428")))
    v96_event_select.item_selected.connect(_on_v96_event_selected)
    v96_box.add_child(v96_event_select)
    v96_role_select = OptionButton.new()
    for role in [
        ["مساند", "support"], ["كشاف", "scout"], ["تقني", "technician"],
        ["اقتحام", "assault"], ["سائق", "driver"], ["حماية الحمولة", "cargo_guard"]
    ]:
        v96_role_select.add_item(role[0])
        v96_role_select.set_item_metadata(v96_role_select.item_count - 1, role[1])
    v96_role_select.select(0)
    v96_role_select.custom_minimum_size.y = 40
    v96_role_select.add_theme_color_override("font_color", INK)
    v96_box.add_child(v96_role_select)
    var v96_actions := HBoxContainer.new()
    v96_box.add_child(v96_actions)
    v96_actions.add_child(_button("التسجيل", func(): _v96_register_selected(), true))
    v96_actions.add_child(_button("تأكيد الحضور", func(): _v96_checkin_selected()))
    v96_actions.add_child(_button("استلام المكافأة", func(): _v96_claim_selected()))
    var v96_roster_row := HBoxContainer.new()
    v96_box.add_child(v96_roster_row)
    v96_roster_row.add_child(_button("تنفيذ المرحلة التالية", func(): _v96_advance_selected(), true))
    v96_roster_row.add_child(_button("تشكيل فريق العصابة", func(): _v96_roster_selected()))
    v96_roster_row.add_child(_button("تحديث دوري", func(): _v96_update_role_selected()))
    v96_roster_row.add_child(_button("سجل مشاركاتي", func(): ApiClient.fetch_v96_live_event_history()))
    var card := PanelContainer.new(); card.add_theme_stylebox_override("panel", _style(CARD)); root.add_child(card)
    var social := VBoxContainer.new(); social.add_theme_constant_override("separation", 7); card.add_child(social); social.add_child(_label("العلاقات، الهدايا، المجموعات والراديو", 17, GOLD))
    target_input = _line("رقم حساب الصديق/المستلم"); social.add_child(target_input)
    relation_id_input = _line("رقم طلب العلاقة للقبول/الرفض/الإنهاء"); social.add_child(relation_id_input)
    gift_input = _line("معرّف الغرض والكمية مثال: gift_box:1"); social.add_child(gift_input)
    group_input = _line("اسم المجموعة"); social.add_child(group_input)
    group_id_input = _line("رقم المجموعة للانضمام/المغادرة/الإدارة"); social.add_child(group_id_input)
    group_member_input = _line("معرف العضو لإزالته أو تغيير رتبته"); social.add_child(group_member_input)
    group_action_select = OptionButton.new()
    for item in [["إزالة عضو", "remove"], ["ترقية عضو", "promote"], ["خفض رتبة عضو", "demote"]]:
        group_action_select.add_item(item[0])
        group_action_select.set_item_metadata(group_action_select.item_count - 1, item[1])
    social.add_child(group_action_select)
    event_id_input = _line("رقم الفعالية للتسجيل/الإلغاء/النتيجة"); social.add_child(event_id_input)
    location_input = _line("موقع الزيارة"); social.add_child(location_input)
    var social_row := HBoxContainer.new(); social.add_child(social_row)
    social_row.add_child(_button("طلب صداقة", func(): V26WorldService.relationship(int(target_input.text), "friend")))
    social_row.add_child(_button("العلاقات وحالة الاتصال", func(): V26WorldService.relationships()))
    social_row.add_child(_button("قبول العلاقة", func(): V26WorldService.relationship_decision(int(relation_id_input.text), "accept")))
    social_row.add_child(_button("رفض/إنهاء العلاقة", func(): V26WorldService.relationship_decision(int(relation_id_input.text), "reject")))
    social_row.add_child(_button("إرسال هدية", func(): _send_gift()))
    social_row.add_child(_button("سجل الهدايا", func(): V26WorldService.gift_history()))
    social_row.add_child(_button("إنشاء مجموعة", func(): V26WorldService.create_group(group_input.text.strip_edges(), "city_activity")))
    var group_row := HBoxContainer.new(); social.add_child(group_row)
    group_row.add_child(_button("قائمة المجموعات", func(): V26WorldService.groups()))
    group_row.add_child(_button("تفاصيل المجموعة", func(): V26WorldService.group_detail(int(group_id_input.text))))
    group_row.add_child(_button("انضمام للمجموعة", func(): V26WorldService.join_group(int(group_id_input.text))))
    group_row.add_child(_button("مغادرة المجموعة", func(): V26WorldService.leave_group(int(group_id_input.text))))
    group_row.add_child(_button("إدارة العضو", func(): V26WorldService.group_member_action(int(group_id_input.text), int(group_member_input.text), str(group_action_select.get_item_metadata(group_action_select.selected)))))
    var visit_row := HBoxContainer.new(); social.add_child(visit_row)
    visit_row.add_child(_button("دعوة لزيارة", func(): _create_visit()))
    visit_row.add_child(_button("الزيارات", func(): V26WorldService.visits()))
    var event_row := HBoxContainer.new(); root.add_child(event_row)
    event_row.add_child(_button("التسجيل في فعالية", func(): V26WorldService.event_action(int(event_id_input.text), "join")))
    event_row.add_child(_button("إلغاء التسجيل", func(): V26WorldService.event_action(int(event_id_input.text), "leave")))
    event_row.add_child(_button("إرسال النتيجة", func(): V26WorldService.event_action(int(event_id_input.text), "complete", 0)))
    var world_row := HBoxContainer.new(); root.add_child(world_row)
    world_row.add_child(_button("انضمام لراديو المدينة", func(): V26WorldService.join_radio("public", "city")))
    world_row.add_child(_button("بدء فعالية سباق", func(): V26WorldService.create_event("race", "سباق المدينة", "city_plaza", int(Time.get_unix_time_from_system()) + 60, int(Time.get_unix_time_from_system()) + 1800, 250)))
    world_row.add_child(_button("تفضيلات الأداء", func(): V26WorldService.set_preferences(true, false, true, true, false)))
    status_line = _label("جاهز — كل النتائج تصل من الخادم وتظهر أدناه", 14, GOLD); root.add_child(status_line)
    output = RichTextLabel.new()
    output.bbcode_enabled = true
    output.scroll_active = false
    output.fit_content = true
    output.custom_minimum_size.y = 260
    output.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    output.add_theme_font_size_override("normal_font_size", 14)
    output.add_theme_color_override("default_color", INK)
    output.text = "[right]اختر نظاماً لقراءة الحالة.[/right]"
    root.add_child(output)

func open() -> void:
    visible = true
    V26WorldService.world_state()
    ApiClient.fetch_v96_live_event_schedule()

func _send_gift() -> void:
    var parts := gift_input.text.split(":")
    if parts.size() != 2 or int(target_input.text) <= 0 or int(parts[1]) <= 0:
        status_line.text = "أدخل المستلم ومعرّف الغرض والكمية بصيغة gift_box:1"; return
    V26WorldService.send_gift(int(target_input.text), parts[0].strip_edges(), int(parts[1]), "هدية من داخل المدينة")

func _create_visit() -> void:
    var visitor := int(target_input.text)
    var location := location_input.text.strip_edges()
    if visitor <= 0 or location.length() < 2:
        status_line.text = "أدخل رقم الزائر وموقع الزيارة"; return
    var now := int(Time.get_unix_time_from_system())
    V26WorldService.create_visit(visitor, location, now + 60, now + 3600)

func _on_v96_event_selected(index: int) -> void:
    if not is_instance_valid(v96_event_select) or index < 0 or index >= v96_event_select.item_count:
        event_waypoint_requested.emit(false, Vector3.ZERO, "")
        return
    var metadata: Variant = v96_event_select.get_item_metadata(index)
    if not metadata is Dictionary:
        event_waypoint_requested.emit(false, Vector3.ZERO, "")
        return
    var objectives: Array = metadata.get("objectives", [])
    if objectives.is_empty() or not objectives[0] is Dictionary:
        event_waypoint_requested.emit(false, Vector3.ZERO, "")
        return
    var first: Dictionary = objectives[0]
    var target := Vector3(float(first.get("x", 0.0)), float(first.get("y", 0.0)), float(first.get("z", 0.0)))
    event_waypoint_requested.emit(true, target, str(first.get("title_ar", "نقطة المهمة")))

func _v96_selection() -> Dictionary:
    if not is_instance_valid(v96_event_select) or v96_event_select.item_count <= 0 or v96_event_select.selected < 0:
        return {}
    var meta: Variant = v96_event_select.get_item_metadata(v96_event_select.selected)
    return meta if meta is Dictionary else {}

func _v96_register_selected() -> void:
    var item := _v96_selection()
    if item.is_empty():
        status_line.text = "حدّث جدول الفعاليات واختر حدثاً أولاً."; return
    var role := str(v96_role_select.get_item_metadata(v96_role_select.selected))
    ApiClient.register_v96_live_event(str(item.get("event_key", "")), str(item.get("event_date", "")), role)

func _v96_checkin_selected() -> void:
    var item := _v96_selection()
    if item.is_empty():
        status_line.text = "اختر فعالية من الجدول أولاً."; return
    ApiClient.checkin_v96_live_event(str(item.get("event_key", "")), str(item.get("event_date", "")))

func _v96_advance_selected() -> void:
    var item := _v96_selection()
    if item.is_empty():
        status_line.text = "اختر مهمة ميدانية من الجدول أولاً."; return
    ApiClient.advance_v96_live_event(str(item.get("event_key", "")), str(item.get("event_date", "")))

func _v96_claim_selected() -> void:
    var item := _v96_selection()
    if item.is_empty():
        status_line.text = "اختر الفعالية التي انتهيت منها أولاً."; return
    ApiClient.claim_v96_live_event_reward(str(item.get("event_key", "")), str(item.get("event_date", "")))

func _v96_roster_selected() -> void:
    var item := _v96_selection()
    if item.is_empty():
        status_line.text = "اختر فعالية العصابات أولاً."; return
    ApiClient.fetch_v96_live_event_roster(str(item.get("event_key", "")), str(item.get("event_date", "")))


func _v96_update_role_selected() -> void:
    var item := _v96_selection()
    if item.is_empty() or str(item.get("event_key", "")) != "diamond_facility":
        status_line.text = "اختر عملية منشأة الألماس أولاً لتحديث دورك."; return
    var role := str(v96_role_select.get_item_metadata(v96_role_select.selected))
    var result: Error = ApiClient.update_v96_diamond_role(role, str(item.get("event_date", "")))
    if result != OK:
        status_line.text = "تعذر إرسال تغيير الدور: " + error_string(result)

func _render_v96_schedule(payload: Dictionary) -> void:
    if not is_instance_valid(v96_event_select): return
    v96_event_select.clear()
    var lines: Array[String] = ["[right][font_size=18][color=#D4AF37]تقويم WISE CITY — V96[/color][/font_size]"]
    var events: Array = payload.get("events", [])
    for event_data in events:
        if not event_data is Dictionary: continue
        var event_key := str(event_data.get("event_key", ""))
        var event_date := str(event_data.get("event_date", ""))
        var title_ar := str(event_data.get("title_ar", event_key))
        var start_at := str(event_data.get("start", ""))
        var category := str(event_data.get("category", "public"))
        var label_text := "%s  •  %s  •  %s" % [event_date, start_at, title_ar]
        v96_event_select.add_item(label_text)
        v96_event_select.set_item_metadata(v96_event_select.item_count - 1,
            {"event_key":event_key,"event_date":event_date,"category":category,
             "objectives":event_data.get("mission_objectives", [])})
        lines.append("[color=#E9D9A6]%s[/color]  —  %s  [%s]" % [event_date, title_ar, start_at])
        lines.append(str(event_data.get("description_ar", "")))
        var objectives: Array = event_data.get("mission_objectives", [])
        for objective in objectives:
            if objective is Dictionary:
                lines.append("  • " + str(objective.get("title_ar", objective.get("key", ""))))
    if v96_event_select.item_count > 0:
        v96_event_select.select(0)
        _on_v96_event_selected(0)
    lines.append("")
    lines.append("مكافأة الحضور محدودة بثلاث مرات يومياً. لا توجد عقوبة عند الغياب أو سلسلة دخول قسرية.")
    lines.append("عملية الألماس قابلة للعب بعد التسجيل واكتمال الفريق: بوابة الوصول، تعطيل الكاميرات، استخراج الرمز، تجاوز الليزر، فتح الخزنة، حمل الحقيبة ثم الهروب من المخرج الصحيح. الخادم يتحقق من كل تفاعل ومكافأة.")
    lines.append("[/right]")
    output.text = "\n".join(lines)

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if not visible: return
    if not operation.begins_with("v26_") and not operation.begins_with("v52_") and not operation.begins_with("v96_"): return
    if not success:
        status_line.text = "رفض/خطأ الخادم: " + str(payload.get("detail", payload)); status_line.add_theme_color_override("font_color", Color("#ff8e8e")); return
    status_line.text = "اكتمل الطلب الحقيقي: " + operation; status_line.add_theme_color_override("font_color", GOLD)
    if operation == "v96_event_schedule":
        _render_v96_schedule(payload)
        return
    if operation == "v96_diamond_role":
        if success:
            status_line.text = str(payload.get("notice_ar", "تم تحديث دورك."))
            var selected := _v96_selection()
            if not selected.is_empty():
                ApiClient.fetch_v96_live_event_roster("diamond_facility", str(selected.get("event_date", "")))
                ApiClient.fetch_v96_diamond_state(str(selected.get("event_date", "")))
        return
    if operation == "v96_event_advance":
        var next_value: Variant = payload.get("next_objective", null)
        if next_value is Dictionary:
            var next_stage: Dictionary = next_value
            var target := Vector3(float(next_stage.get("x", 0.0)), float(next_stage.get("y", 0.0)), float(next_stage.get("z", 0.0)))
            event_waypoint_requested.emit(true, target, str(next_stage.get("title_ar", "المرحلة التالية")))
        else:
            event_waypoint_requested.emit(false, Vector3.ZERO, "")
    output.text = "[right][font_size=18][color=#D4AF37]" + operation + "[/color][/font_size]\n" + str(payload).replace("{", "{\n").replace("}", "\n}").replace(",", ",\n") + "[/right]"
