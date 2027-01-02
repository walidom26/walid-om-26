extends CanvasLayer
## V100 civic services: one permanent identity, practical licences and period missions.

var _main: Node
var _window: Window
var _content: VBoxContainer
var _signature_field: LineEdit
var _status: Label
var _service := ""
var _driving_session_id := 0
var _weapon_session_id := 0
var _weapon_aim_buttons: Array[Button] = []
var _weapon_target_tiles: Array[PanelContainer] = []
var _weapon_target := 1
var _weapon_target_lane := -1
var _weapon_hits := 0
var _weapon_attempts := 0
var _mission_payload: Dictionary = {}
var _pending_level_ups: Array = []

const GOLD := Color("#D4AF37")
const INK := Color("#0F141E")
const MUTED := Color("#AAB4C2")
const GREEN := Color("#64D8A6")

func _ready() -> void:
    layer = 32
    add_to_group("civic_services_dashboard")
    if not ApiClient.request_finished.is_connected(_on_request_finished):
        ApiClient.request_finished.connect(_on_request_finished)

func configure(main_node: Node) -> void:
    _main = main_node

func open_service(service: String) -> void:
    _service = service
    _weapon_session_id = 0
    _close_window()
    var titles := {
        "identity": "البلدية • إصدار بطاقة التعريف",
        "driving": "مدرسة تعليم السياقة • الرخصة",
        "weapon": "مركز التدريب • رخصة حمل السلاح",
        "missions": "لوحة المهام • اليومية والأسبوعية",
    }
    _window = Window.new()
    _window.title = str(titles.get(service, "خدمات المدينة"))
    _window.size = Vector2i(560, 650)
    _window.min_size = Vector2i(440, 500)
    add_child(_window)
    var backdrop := PanelContainer.new()
    backdrop.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    var panel_style := StyleBoxFlat.new()
    panel_style.bg_color = INK
    panel_style.border_color = GOLD
    panel_style.set_border_width_all(2)
    panel_style.set_corner_radius_all(14)
    panel_style.content_margin_left = 16
    panel_style.content_margin_right = 16
    panel_style.content_margin_top = 14
    panel_style.content_margin_bottom = 14
    backdrop.add_theme_stylebox_override("panel", panel_style)
    _window.add_child(backdrop)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    backdrop.add_child(scroll)
    _content = VBoxContainer.new()
    _content.layout_direction = Control.LAYOUT_DIRECTION_RTL
    _content.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _content.add_theme_constant_override("separation", 10)
    scroll.add_child(_content)
    _status = Label.new()
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.add_theme_color_override("font_color", MUTED)
    _content.add_child(_status)

    match service:
        "identity":
            _build_identity()
            ApiClient.fetch_v100_civic_dashboard()
        "driving":
            _build_driving()
            ApiClient.fetch_v100_civic_dashboard()
        "weapon":
            _build_weapon()
            ApiClient.fetch_v100_civic_dashboard()
        "missions":
            _build_missions()
            ApiClient.fetch_v100_missions()
        _:
            _add_text("هذه الخدمة غير معروفة.", GOLD)
    _window.popup_centered()

func open_missions() -> void:
    open_service("missions")

func _close_window() -> void:
    if is_instance_valid(_window):
        _window.queue_free()
    _window = null
    _content = null
    _status = null

func _add_text(value: String, color: Color = MUTED, large: bool = false) -> Label:
    var label := Label.new()
    label.text = value
    label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    label.add_theme_color_override("font_color", color)
    label.add_theme_font_size_override("font_size", 20 if large else 15)
    _content.add_child(label)
    return label

func _add_button(value: String, callback: Callable, disabled: bool = false) -> Button:
    var button := Button.new()
    button.text = value
    button.disabled = disabled
    button.custom_minimum_size = Vector2(0, 48)
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.add_theme_color_override("font_color", Color("#F5F3EA"))
    button.add_theme_color_override("font_disabled_color", MUTED)
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#1A2635")
    style.border_color = Color("#806A2D")
    style.set_border_width_all(1)
    style.set_corner_radius_all(9)
    style.content_margin_left = 10
    style.content_margin_right = 10
    button.add_theme_stylebox_override("normal", style)
    var hover := style.duplicate()
    hover.bg_color = Color("#25374A")
    hover.border_color = GOLD
    button.add_theme_stylebox_override("hover", hover)
    button.pressed.connect(callback)
    _content.add_child(button)
    return button

func _build_identity() -> void:
    _add_text("خدمات السجل المدني • بلدية وايز سيتي", GOLD, true)
    _add_text("تُصدر بطاقة التعريف مرة واحدة فقط ابتداءً من المستوى 5، وتبقى دائمة ومرتبطة بشخصيتك.")
    var profile: Dictionary = GameCore.profile if GameCore.profile is Dictionary else {}
    var display_name := str(profile.get("display_name", profile.get("name", "")))

    # A document-style request sheet, distinct from the dark service shell.
    var paper := PanelContainer.new()
    var paper_style := StyleBoxFlat.new()
    paper_style.bg_color = Color("#EFE5D1")
    paper_style.border_color = Color("#B99A5A")
    paper_style.set_border_width_all(2)
    paper_style.set_corner_radius_all(7)
    paper_style.content_margin_left = 18
    paper_style.content_margin_right = 18
    paper_style.content_margin_top = 18
    paper_style.content_margin_bottom = 18
    paper.add_theme_stylebox_override("panel", paper_style)
    _content.add_child(paper)

    var document := VBoxContainer.new()
    document.layout_direction = Control.LAYOUT_DIRECTION_RTL
    document.add_theme_constant_override("separation", 12)
    paper.add_child(document)

    var city_heading := Label.new()
    city_heading.text = "بلدية وايز سيتي RP"
    city_heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    city_heading.add_theme_color_override("font_color", Color("#70552A"))
    city_heading.add_theme_font_size_override("font_size", 17)
    document.add_child(city_heading)

    var document_title := Label.new()
    document_title.text = "طلب بطاقة التعريف"
    document_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    document_title.add_theme_color_override("font_color", Color("#172333"))
    document_title.add_theme_font_size_override("font_size", 25)
    document.add_child(document_title)

    var separator := HSeparator.new()
    separator.add_theme_color_override("separator", Color("#B99A5A"))
    document.add_child(separator)

    var identity_name := Label.new()
    identity_name.text = "اسم الشخصية المسجل: " + (display_name if not display_name.is_empty() else "يتم جلبه من الخادم")
    identity_name.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    identity_name.add_theme_color_override("font_color", Color("#26384A"))
    document.add_child(identity_name)

    var signature_caption := Label.new()
    signature_caption.text = "توقيع صاحب الطلب — اكتب اسم شخصيتك كما هو مسجل:"
    signature_caption.add_theme_color_override("font_color", Color("#26384A"))
    document.add_child(signature_caption)

    _signature_field = LineEdit.new()
    _signature_field.placeholder_text = "التوقيع الكامل"
    _signature_field.text = display_name
    _signature_field.alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _signature_field.custom_minimum_size.y = 46
    _signature_field.add_theme_color_override("font_color", Color("#172333"))
    _signature_field.add_theme_color_override("font_placeholder_color", Color("#7B8792"))
    var input_style := StyleBoxFlat.new()
    input_style.bg_color = Color("#FFF9EE")
    input_style.border_color = Color("#B99A5A")
    input_style.set_border_width_all(1)
    input_style.set_corner_radius_all(5)
    input_style.content_margin_left = 9
    input_style.content_margin_right = 9
    _signature_field.add_theme_stylebox_override("normal", input_style)
    _signature_field.add_theme_stylebox_override("focus", input_style)
    document.add_child(_signature_field)

    var document_footer := Label.new()
    document_footer.text = "إقرار: أؤكد أن الاسم والتوقيع يعودان إلى شخصيتي داخل المدينة. تصدر البطاقة مرة واحدة ولا تحتاج إلى تجديد."
    document_footer.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    document_footer.add_theme_color_override("font_color", Color("#526071"))
    document_footer.add_theme_font_size_override("font_size", 13)
    document.add_child(document_footer)

    _add_button("توقيع الطلب وإصدار بطاقة التعريف", func():
        var error := ApiClient.issue_v100_identity(_signature_field.text)
        _set_status("تم إرسال طلب الإصدار إلى البلدية." if error == OK else "تعذر إرسال الطلب: " + error_string(error))
    )
    _add_button("تحديث حالة البطاقة والرخص", func(): ApiClient.fetch_v100_civic_dashboard())

func _build_driving() -> void:
    _add_text("مسار تأهيل السائقين", GOLD, true)
    _add_text("تستلم سيارة تعليم مؤقتة مجاناً. قُد عبر ست نقاط داخل المدينة، احترم السرعة عند التقاطعات، ثم اصطف أمام المدرسة. لا تُضاف سيارة التدريب إلى المرآب.")
    var steps := [
        "1 • الخروج الآمن من المدرسة",
        "2 • اتباع المسار الحضري",
        "3 • اجتياز التقاطع",
        "4 • القيادة في الشارع الرئيسي",
        "5 • الانعطاف والعودة",
        "6 • الاصطفاف أمام مدرسة السياقة",
    ]
    for item in steps:
        _add_text(item, Color("#D9E1EA"))
    _add_text("النجاح يمنح رخصة قيادة دائمة. يمكن إكمال التدريب مرة واحدة؛ الرخصة لا تنتهي.", GREEN)
    _add_button("ابدأ التدريب واستلم سيارة التعليم", func():
        var error := ApiClient.start_v100_training("driving")
        _set_status("جارٍ طلب سيارة التعليم من الخادم." if error == OK else "تعذر بدء التدريب: " + error_string(error))
    )
    _add_button("تحديث حالة الرخصة", func(): ApiClient.fetch_v100_civic_dashboard())

func _build_weapon() -> void:
    _add_text("تأهيل حمل السلاح • ميدان الأهداف", GOLD, true)
    _add_text("اختبار تفاعلي من 10 أهداف. يظهر الهدف في أحد ثلاثة مواضع: اليسار أو الوسط أو اليمين. اختر موضعه الصحيح، ويحسب الخادم النتيجة. تحتاج إلى 8 إصابات على الأقل.")
    _add_text("بعد النجاح تحصل على رخصة حمل السلاح الدائمة. هذا تصريح حمل، وليس تصريحاً لاستخدام السلاح خارج قواعد اللعب أو قوانين الفصائل.", Color("#D9E1EA"))
    _add_button("ابدأ تدريب الأهداف", func():
        var error := ApiClient.start_v100_training("weapon")
        _set_status("جارٍ تجهيز ميدان الرمي." if error == OK else "تعذر بدء التدريب: " + error_string(error))
    )
    _add_button("تحديث حالة الرخصة", func(): ApiClient.fetch_v100_civic_dashboard())

func _render_weapon_targets(payload: Dictionary) -> void:
    _weapon_session_id = int(payload.get("session_id", _weapon_session_id))
    _weapon_target = int(payload.get("target", _weapon_target))
    _weapon_target_lane = int(payload.get("target_lane", _weapon_target_lane))
    _weapon_hits = int(payload.get("hits", _weapon_hits))
    _weapon_attempts = int(payload.get("attempts", _weapon_attempts))
    _weapon_aim_buttons.clear()
    _clear_content_except_status()
    _add_text("ميدان الرمي • الجولة النشطة", GOLD, true)
    _add_text("النتيجة: %d / 10 إصابات • المحاولات: %d / 10" % [_weapon_hits, _weapon_attempts])
    if bool(payload.get("finished", false)):
        _add_text(str(payload.get("message_ar", "انتهى التدريب.")), GREEN, true)
        _add_button("تحديث بطاقة الرخص", func(): ApiClient.fetch_v100_civic_dashboard())
        return
    if payload.has("hit"):
        var last_hit := bool(payload.get("hit", false))
        _add_text("نتيجة الهدف السابق: " + ("إصابة صحيحة ✓" if last_hit else "لم تصب الهدف ✕"),
            GREEN if last_hit else Color("#F2A36F"))
    if _weapon_target > 10 or _weapon_target_lane < 0:
        _add_text("جارٍ تجهيز لوحة الهدف التالية…", MUTED)
        return

    var lanes := ["اليسار", "الوسط", "اليمين"]
    _add_text("الهدف رقم %02d — ركّز على اللوحة ثم اختر موضعه:" % _weapon_target, Color("#F2E9D5"), true)
    var board := HBoxContainer.new()
    board.layout_direction = Control.LAYOUT_DIRECTION_LTR
    board.alignment = BoxContainer.ALIGNMENT_CENTER
    board.add_theme_constant_override("separation", 18)
    _content.add_child(board)
    _weapon_target_tiles.clear()
    for lane in range(3):
        var tile := PanelContainer.new()
        tile.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        var tile_style := StyleBoxFlat.new()
        tile_style.bg_color = Color("#243244") if lane == _weapon_target_lane else Color("#151F2B")
        tile_style.border_color = GOLD if lane == _weapon_target_lane else Color("#405064")
        tile_style.set_border_width_all(2 if lane == _weapon_target_lane else 1)
        tile_style.set_corner_radius_all(10)
        tile.add_theme_stylebox_override("panel", tile_style)
        var tile_label := Label.new()
        tile_label.text = "◎\n" + lanes[lane]
        tile_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
        tile_label.add_theme_color_override("font_color", Color("#FFF0B5") if lane == _weapon_target_lane else MUTED)
        tile_label.add_theme_font_size_override("font_size", 23 if lane == _weapon_target_lane else 18)
        tile.add_child(tile_label)
        board.add_child(tile)
        _weapon_target_tiles.append(tile)

    _add_text("احفظ موضع الهدف خلال الوميض، ثم اختر اليسار أو الوسط أو اليمين بعد اختفائه.", MUTED)
    _weapon_aim_buttons.append(_add_button("التصويب يساراً", Callable(self, "_submit_weapon_aim").bind(0)))
    _weapon_aim_buttons.append(_add_button("التصويب في الوسط", Callable(self, "_submit_weapon_aim").bind(1)))
    _weapon_aim_buttons.append(_add_button("التصويب يميناً", Callable(self, "_submit_weapon_aim").bind(2)))
    for button in _weapon_aim_buttons:
        button.disabled = true

    # Brief visual flash: the player must remember the lane before choosing.
    var flashed_target := _weapon_target
    await get_tree().create_timer(1.15).timeout
    if not is_instance_valid(_window) or _service != "weapon" or _weapon_target != flashed_target:
        return
    for tile in _weapon_target_tiles:
        if is_instance_valid(tile):
            var hidden_style := StyleBoxFlat.new()
            hidden_style.bg_color = Color("#151F2B")
            hidden_style.border_color = Color("#405064")
            hidden_style.set_border_width_all(1)
            hidden_style.set_corner_radius_all(10)
            tile.add_theme_stylebox_override("panel", hidden_style)
            var tile_label := tile.get_child(0) as Label
            if is_instance_valid(tile_label):
                tile_label.add_theme_color_override("font_color", MUTED)
                tile_label.add_theme_font_size_override("font_size", 18)
    for button in _weapon_aim_buttons:
        if is_instance_valid(button):
            button.disabled = false
    _add_button("إلغاء اختبار الأهداف", func(): _cancel_weapon_training())
    _set_status("اختفى الهدف. اختر موضعه الذي حفظته.")

func _submit_weapon_aim(aim_lane: int) -> void:
    for button in _weapon_aim_buttons:
        if is_instance_valid(button):
            button.disabled = true
    var error := ApiClient.submit_v100_weapon_target(_weapon_session_id, _weapon_target, aim_lane)
    if error != OK:
        for button in _weapon_aim_buttons:
            if is_instance_valid(button):
                button.disabled = false
        _set_status("تعذر تسجيل المحاولة: " + error_string(error))


func _cancel_driving_training() -> void:
    if _driving_session_id <= 0:
        return
    var error := ApiClient.cancel_v100_training("driving", _driving_session_id)
    _set_status("جارٍ إلغاء التدريب واسترجاع سيارة التعليم." if error == OK else "تعذر طلب الإلغاء: " + error_string(error))


func _cancel_weapon_training() -> void:
    if _weapon_session_id <= 0:
        return
    var error := ApiClient.cancel_v100_training("weapon", _weapon_session_id)
    _set_status("جارٍ إنهاء الاختبار الحالي." if error == OK else "تعذر إلغاء الاختبار: " + error_string(error))


func _build_missions() -> void:
    _add_text("إنجازات المدينة ومكافآتها", GOLD, true)
    _add_text("تتجدد المهام اليومية عند منتصف الليل، والأسبوعية يوم الاثنين حسب ساعة المدينة. يستطيع اللاعب الجديد والقديم المشاركة، والمكافآت تُستلم مرة واحدة لكل فترة.")
    _add_button("تحديث المهام", func(): ApiClient.fetch_v100_missions())

func _render_missions(payload: Dictionary) -> void:
    _mission_payload = payload.duplicate(true)
    _clear_content_except_status()
    _add_text("لوحة التقدم والمهام", GOLD, true)
    var profile: Dictionary = GameCore.profile if GameCore.profile is Dictionary else {}
    _add_text("المستوى %s  •  الخبرة %s" % [str(profile.get("level", "?")), str(profile.get("xp", "?"))], Color("#F2E9D5"), true)
    _render_level_ups(_pending_level_ups)
    _pending_level_ups.clear()
    var level_rewards: Array = profile.get("level_rewards", [])
    if not level_rewards.is_empty():
        _add_text("آخر هدايا المستويات", GOLD, true)
        for reward in level_rewards:
            if reward is Dictionary:
                _add_text("المستوى %d • %s • $%d" % [
                    int(reward.get("level", 0)), str(reward.get("gift", "")),
                    int(reward.get("cash_reward", 0))
                ], Color("#D9E1EA"))
    _render_mission_period(payload.get("daily", {}), "المهام اليومية", "daily")
    _render_mission_period(payload.get("weekly", {}), "المهام الأسبوعية", "weekly")
    _add_button("تحديث القائمة", func(): ApiClient.fetch_v100_missions())

func _render_level_ups(values: Array) -> void:
    if values.is_empty():
        return
    _add_text("تهانينا على الترقية!", GREEN, true)
    for reward in values:
        if reward is Dictionary:
            _add_text("المستوى %d • %s • مكافأة نقدية $%d" % [
                int(reward.get("level", 0)),
                str(reward.get("gift", "هدية المستوى")),
                int(reward.get("cash_reward", 0))
            ], Color("#FFF0B5"))


func _render_mission_period(data: Dictionary, title: String, period: String) -> void:
    _add_text(title, GOLD, true)
    var rows: Array = data.get("missions", [])
    for mission in rows:
        if not mission is Dictionary:
            continue
        var progress := int(mission.get("progress", 0))
        var target := int(mission.get("target", 1))
        var reward: Dictionary = mission.get("reward", {})
        var state := "تم الاستلام ✓" if bool(mission.get("claimed", false)) else ("جاهزة للاستلام" if bool(mission.get("completed", false)) else "قيد التقدم")
        _add_text("%s\n%s\nالتقدم: %d / %d  •  %s\nالمكافأة: $%d + %d XP" % [
            str(mission.get("title_ar", "")), str(mission.get("description_ar", "")),
            progress, target, state, int(reward.get("cash", 0)), int(reward.get("xp", 0))
        ], Color("#E6EBF1"))
        if bool(mission.get("completed", false)) and not bool(mission.get("claimed", false)):
            var key := str(mission.get("id", ""))
            _add_button("استلام مكافأة: " + str(mission.get("title_ar", "")), func():
                var error := ApiClient.claim_v100_mission(period, key)
                _set_status("أُرسل طلب استلام المكافأة." if error == OK else "تعذر إرسال الطلب: " + error_string(error))
            )

func _clear_content_except_status() -> void:
    for child in _content.get_children():
        if child != _status:
            child.queue_free()

func _set_status(value: String) -> void:
    if is_instance_valid(_status):
        _status.text = value

func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    if not is_instance_valid(_window):
        return
    if operation not in ["v100_civic_dashboard", "v100_identity_issue", "v100_training_start",
            "v100_weapon_target", "v100_training_cancel", "v100_missions", "v100_mission_claim"]:
        return
    if not success:
        _set_status(str(payload.get("detail", "تعذر تنفيذ الطلب.")))
        if operation == "v100_weapon_target":
            for button in _weapon_aim_buttons:
                if is_instance_valid(button):
                    button.disabled = false
        return
    match operation:
        "v100_civic_dashboard":
            var card: Dictionary = payload.get("identity_card", {}) if payload.get("identity_card", {}) is Dictionary else {}
            var licenses: Array = payload.get("licenses", [])
            var active_training: Array = payload.get("active_training", [])
            var active_drive: Dictionary = {}
            var active_weapon: Dictionary = {}
            for training in active_training:
                if not training is Dictionary:
                    continue
                if str(training.get("course", "")) == "driving":
                    active_drive = training
                elif str(training.get("course", "")) == "weapon":
                    active_weapon = training
            if _service == "identity":
                if is_instance_valid(_signature_field) and not str(payload.get("display_name", "")).is_empty():
                    _signature_field.text = str(payload.get("display_name", ""))
                _set_status("بطاقة دائمة: " + str(card.get("number", "لم تصدر بعد")) if not card.is_empty() else
                    "المستوى الحالي %d. %s" % [int(payload.get("level", 1)), "يمكنك الإصدار ابتداءً من المستوى 5." if int(payload.get("level", 1)) < 5 else "وقّع باسم شخصيتك لإصدار البطاقة."])
            elif _service == "driving":
                var has_driving := false
                for license in licenses:
                    if license is Dictionary and str(license.get("type", "")) == "driving":
                        has_driving = true
                if not active_drive.is_empty():
                    _driving_session_id = int(active_drive.get("id", 0))
                    _clear_content_except_status()
                    _add_text("لديك درس سياقة نشط محفوظ من آخر نقطة.", GOLD, true)
                    _add_text("سيارة التدريب ومسارها أُعيدا إلى العالم. تابع من موضع السيارة أو ألغِ الجلسة للبدء من جديد.", Color("#D9E1EA"))
                    _add_button("إلغاء الدرس وإرجاع سيارة التعليم", func(): _cancel_driving_training())
                    _set_status("جلسة السياقة النشطة: نقطة %d من 6." % (int(active_drive.get("step", 0)) + 1))
                else:
                    _set_status("رخصة السياقة صالحة ودائمة ✓" if has_driving else "لا توجد رخصة قيادة بعد. ابدأ المسار العملي.")
            elif _service == "weapon":
                var has_weapon := false
                for license in licenses:
                    if license is Dictionary and str(license.get("type", "")) == "weapon":
                        has_weapon = true
                if not active_weapon.is_empty():
                    _weapon_session_id = int(active_weapon.get("id", 0))
                    _weapon_target = int(active_weapon.get("step", 0)) + 1
                    _weapon_hits = int(active_weapon.get("score", 0))
                    _weapon_attempts = int(active_weapon.get("attempts", 0))
                    _render_weapon_targets({
                        "session_id":_weapon_session_id, "target":_weapon_target,
                        "target_lane":int(active_weapon.get("target_lane", -1)),
                        "hits":_weapon_hits, "attempts":_weapon_attempts
                    })
                    _set_status("تم استئناف اختبار الرمي من الهدف %d." % _weapon_target)
                else:
                    _set_status("رخصة حمل السلاح صالحة ودائمة ✓" if has_weapon else "لا توجد رخصة حمل سلاح بعد. ابدأ تدريب الأهداف.")
        "v100_identity_issue":
            var card: Dictionary = payload.get("identity_card", {})
            _set_status("تم إصدار بطاقة التعريف الدائمة: " + str(card.get("number", "")))
            ApiClient.fetch_v100_civic_dashboard()
        "v100_training_start":
            if str(payload.get("course", "")) == "weapon":
                _weapon_session_id = int(payload.get("session_id", 0))
                _weapon_target = 1
                _weapon_hits = 0
                _weapon_attempts = 0
                _render_weapon_targets({"session_id":_weapon_session_id,"target":1,
                    "target_lane":int(payload.get("target_lane", -1)),"hits":0,"attempts":0})
                _set_status("بدأ الاختبار. ركز على كل هدف.")
            else:
                _driving_session_id = int(payload.get("session_id", 0))
                _set_status("تم تجهيز سيارة التعليم. اقترب منها واضغط دخول/خروج، ثم اتبع علامات المسار.")
                _add_button("إلغاء التدريب وإرجاع السيارة", func(): _cancel_driving_training())
        "v100_weapon_target":
            _weapon_target = int(payload.get("target", _weapon_target))
            _weapon_hits = int(payload.get("hits", _weapon_hits))
            _weapon_attempts = int(payload.get("attempts", _weapon_attempts))
            _render_weapon_targets(payload)
            _render_level_ups(payload.get("level_ups", []))
            _set_status(str(payload.get("message_ar", "")))
            if bool(payload.get("passed", false)):
                ApiClient.fetch_v100_civic_dashboard()
        "v100_training_cancel":
            if str(payload.get("course", "")) == "weapon":
                _weapon_session_id = 0
                _weapon_aim_buttons.clear()
                _clear_content_except_status()
                _build_weapon()
            else:
                _driving_session_id = 0
                _clear_content_except_status()
                _build_driving()
            _set_status("تم إلغاء التدريب وتنظيف سيارة التعليم أو جلسة الرمي.")
            ApiClient.fetch_v100_civic_dashboard()
        "v100_missions":
            _render_missions(payload)
        "v100_mission_claim":
            var reward: Dictionary = payload.get("reward", {})
            _pending_level_ups = payload.get("level_ups", []).duplicate(true)
            _set_status("استلمت $%d و %d XP. المستوى الحالي: %s." % [
                int(reward.get("cash", 0)), int(reward.get("xp", 0)), str(payload.get("level", ""))
            ])
            if GameCore.profile is Dictionary:
                GameCore.profile["level"] = int(payload.get("level", GameCore.profile.get("level", 1)))
                GameCore.profile["xp"] = int(payload.get("xp", GameCore.profile.get("xp", 0)))
                GameCore.profile["cash"] = int(payload.get("cash", GameCore.profile.get("cash", 0)))
            ApiClient.fetch_v100_missions()
