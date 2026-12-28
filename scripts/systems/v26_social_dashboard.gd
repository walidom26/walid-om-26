extends CanvasLayer
## Arabic V26 player-facing dashboard. It uses the existing server APIs; no fake voice is shown.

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
var mission_summary: Label
var mission_claim_button: Button
var location_input: LineEdit

const BG := Color("#0b141a")
const CARD := Color("#14252d")
const TEAL := Color("#45d6bd")
const GOLD := Color("#e2b968")
const INK := Color("#eaf2f4")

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
    b.add_theme_stylebox_override("hover", _style(Color("#2d5962"))); b.pressed.connect(cb); return b

func _line(placeholder: String) -> LineEdit:
    var e := LineEdit.new(); e.placeholder_text = placeholder; e.alignment = HORIZONTAL_ALIGNMENT_RIGHT; e.custom_minimum_size.y = 42
    e.add_theme_color_override("font_color", INK); e.add_theme_stylebox_override("normal", _style(Color("#102027"))); return e

func _label(text: String, size := 15, color := INK) -> Label:
    var l := Label.new(); l.text = text; l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT; l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    l.add_theme_font_size_override("font_size", size); l.add_theme_color_override("font_color", color); return l

func _build() -> void:
    panel = PanelContainer.new(); panel.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); panel.add_theme_stylebox_override("panel", _style(BG, TEAL)); add_child(panel)
    var margin := MarginContainer.new(); margin.add_theme_constant_override("margin_left", 28); margin.add_theme_constant_override("margin_right", 28); margin.add_theme_constant_override("margin_top", 22); margin.add_theme_constant_override("margin_bottom", 22); panel.add_child(margin)
    var root := VBoxContainer.new(); root.add_theme_constant_override("separation", 10); margin.add_child(root)
    var header := HBoxContainer.new(); root.add_child(header); var title := _label("مركز المدينة V26 — العلاقات والعالم الحي", 25, TEAL); title.size_flags_horizontal = Control.SIZE_EXPAND_FILL; header.add_child(title); header.add_child(_button("إغلاق", func(): visible = false))
    root.add_child(_label("المكالمات الصوتية غير مفعّلة: يعرض النظام signaling-only فقط حتى نشر WebRTC/SFU وTURN فعليين.", 13, GOLD))
    var row1 := HBoxContainer.new(); root.add_child(row1)
    row1.add_child(_button("كتالوج V26", func(): V26WorldService.catalog(), true)); row1.add_child(_button("حالة العالم", func(): V26WorldService.world_state())); row1.add_child(_button("الفعاليات", func(): V26WorldService.events())); row1.add_child(_button("الحوادث", func(): V26WorldService.incidents()))
    var missions_row := HBoxContainer.new(); root.add_child(missions_row)
    missions_row.add_child(_button("المهام اليومية V52", func(): ApiClient.fetch_v52_daily_missions(), true))
    mission_claim_button = _button("استلام مكافأة المهمة", func(): ApiClient.claim_v52_daily_mission("two_civilian_jobs"))
    missions_row.add_child(mission_claim_button)
    mission_summary = _label("لم يتم تحميل تقدم المهام اليومية بعد.", 14, GOLD)
    root.add_child(mission_summary)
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
    var scroll := ScrollContainer.new(); scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL; root.add_child(scroll)
    output = RichTextLabel.new(); output.bbcode_enabled = true; output.scroll_active = true; output.fit_content = true; output.custom_minimum_size.y = 260; output.add_theme_font_size_override("normal_font_size", 14); output.add_theme_color_override("default_color", INK); output.text = "[right]اختر نظاماً لقراءة الحالة.[/right]"; scroll.add_child(output)

func open() -> void:
    visible = true
    V26WorldService.world_state()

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

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if not visible: return
    if not operation.begins_with("v26_") and not operation.begins_with("v52_"): return
    if not success:
        status_line.text = "رفض/خطأ الخادم: " + str(payload.get("detail", payload)); status_line.add_theme_color_override("font_color", Color("#ff8e8e")); return
    status_line.text = "اكتمل الطلب الحقيقي: " + operation; status_line.add_theme_color_override("font_color", GOLD)
    if operation == "v52_daily_missions":
        _render_daily_missions(payload)
    elif operation == "v52_daily_mission_claim":
        mission_summary.text = "تم استلام المكافأة: +250$ و +30 XP. جارٍ تحديث التقدم..."
        ApiClient.fetch_v52_daily_missions()
    output.text = "[right][font_size=18][color=#45d6bd]" + operation + "[/color][/font_size]\n" + str(payload).replace("{", "{\n").replace("}", "\n}").replace(",", ",\n") + "[/right]"


func _render_daily_missions(payload: Dictionary) -> void:
    var missions: Array = payload.get("missions", [])
    if missions.is_empty():
        mission_summary.text = "لا توجد مهام يومية متاحة حالياً."
        mission_claim_button.disabled = true
        return
    var mission: Dictionary = missions[0]
    var progress := int(mission.get("progress", 0))
    var target := maxi(1, int(mission.get("target", 1)))
    var reward: Dictionary = mission.get("reward", {})
    var claimed := bool(mission.get("claimed", false))
    var completed := bool(mission.get("completed", false))
    mission_summary.text = str(mission.get("title_ar", "مهمة يومية")) + "\n" + str(mission.get("description_ar", "")) + "\nالتقدم: %d / %d\nالمكافأة: %s$ + %s XP\nالحالة: %s" % [progress, target, str(reward.get("cash", 0)), str(reward.get("xp", 0)), ("تم الاستلام" if claimed else ("جاهزة للاستلام" if completed else "قيد الإنجاز"))]
    mission_claim_button.disabled = claimed or not completed
