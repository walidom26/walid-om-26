extends CanvasLayer
## Full-screen rescue countdown shown only while the server reports a downed player.
var _panel: PanelContainer
var _timer_label: Label
var _status_label: Label
var _call_button: Button
var _death_button: Button
var _respawn_button: Button
var _poll_elapsed := 0.0
var _pending := false
var _is_down := false
var _remaining := 0.0

func _ready() -> void:
    layer = 80
    _build()
    ApiClient.request_finished.connect(_on_api_result)
    set_process(true)
    ApiClient.fetch_medical_status()

func _build() -> void:
    var shade := ColorRect.new()
    shade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    shade.color = Color(0.015, 0.02, 0.035, 0.88)
    shade.mouse_filter = Control.MOUSE_FILTER_STOP
    add_child(shade)
    var center := CenterContainer.new()
    center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    shade.add_child(center)
    _panel = PanelContainer.new()
    _panel.custom_minimum_size = Vector2(320, 330)
    center.add_child(_panel)
    var box := VBoxContainer.new()
    box.add_theme_constant_override("separation", 14)
    _panel.add_child(box)
    var title := Label.new()
    title.text = "🚑 حالة حرجة — أنت ساقط"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    title.add_theme_font_size_override("font_size", 23)
    title.add_theme_color_override("font_color", Color("#e2b968"))
    box.add_child(title)
    var detail := Label.new()
    detail.text = "لا تتحرك. انتظر وصول فريق الإسعاف وإنعاشك."
    detail.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    detail.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    box.add_child(detail)
    _timer_label = Label.new()
    _timer_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _timer_label.add_theme_font_size_override("font_size", 48)
    _timer_label.add_theme_color_override("font_color", Color("#ff6666"))
    box.add_child(_timer_label)
    _status_label = Label.new()
    _status_label.text = "أرسل نداءً إلى مركز عمليات الإسعاف."
    _status_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    box.add_child(_status_label)
    _call_button = Button.new()
    _call_button.text = "📞 اتصال بالإسعاف"
    _call_button.custom_minimum_size = Vector2(0, 54)
    _call_button.pressed.connect(_call_ems)
    box.add_child(_call_button)
    _death_button = Button.new()
    _death_button.text = "☠ اختيار الموت"
    _death_button.custom_minimum_size = Vector2(0, 48)
    _death_button.pressed.connect(_choose_death)
    box.add_child(_death_button)
    _respawn_button = Button.new()
    _respawn_button.text = "🏥 العودة إلى المستشفى"
    _respawn_button.custom_minimum_size = Vector2(0, 48)
    _respawn_button.pressed.connect(_respawn)
    box.add_child(_respawn_button)
    _respawn_button.visible = false
    visible = false

func _process(delta: float) -> void:
    if not ApiClient.has_authenticated_session():
        return
    _poll_elapsed += delta
    if _poll_elapsed >= 1.0 and not _pending:
        _poll_elapsed = 0.0
        _pending = true
        ApiClient.fetch_medical_status()
    if _is_down:
        _remaining = maxf(0.0, _remaining - delta)
        _timer_label.text = "%02d:%02d" % [int(_remaining / 60.0), int(_remaining) % 60]

func _call_ems() -> void:
    if _pending: return
    _pending = true
    _call_button.disabled = true
    var err := ApiClient.call_ems_from_down_state()
    if err != OK:
        _pending = false
        _call_button.disabled = false
        _status_label.text = "تعذر إرسال النداء. تحقق من الاتصال وحاول مجددًا."

func _choose_death() -> void:
    if _pending: return
    _pending = true
    _death_button.disabled = true
    var err := ApiClient.choose_medical_death()
    if err != OK:
        _pending = false
        _death_button.disabled = false
        _status_label.text = "تعذر تنفيذ الطلب. حاول مجددًا."

 
func _respawn() -> void:
    if _pending: return
    _pending = true
    _respawn_button.disabled = true
    var err := ApiClient.respawn_medical_player()
    if err != OK:
        _pending = false
        _respawn_button.disabled = false
        _status_label.text = "تعذر العودة إلى المستشفى. تحقق من الاتصال وحاول مجدداً."

func _on_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "medical_status":
        _pending = false
        if not success: return
        var dead := bool(payload.get("is_dead", false))
        _is_down = bool(payload.get("is_down", false))
        _remaining = int(payload.get("remaining_seconds", 0))
        visible = _is_down or dead
        _respawn_button.visible = dead
        _respawn_button.disabled = not dead
        _death_button.visible = _is_down
        _call_button.visible = _is_down and not dead
        var local_player := get_tree().get_first_node_in_group("local_player")
        if is_instance_valid(local_player):
            local_player.set_physics_process(not _is_down and not dead)
            local_player.set_process(not _is_down and not dead)
        if dead:
            _timer_label.text = "00:00"
            _status_label.text = "انتهت مهلة الإنقاذ. يمكنك العودة إلى المستشفى واستئناف اللعب."
            _call_button.disabled = true
            _death_button.disabled = true
            _respawn_button.disabled = false
        elif _is_down:
            _timer_label.text = "%02d:%02d" % [int(_remaining / 60.0), int(_remaining) % 60]
            _call_button.disabled = bool(payload.get("ems_called", false))
            if _call_button.disabled:
                _status_label.text = "تم إرسال نداء الإسعاف. انتظر وصول المسعف."
            else:
                _status_label.text = "لديك 40 ثانية حتى الوفاة. اتصل بالإسعاف الآن."
        else:
            _call_button.disabled = false
            _death_button.disabled = false
            _respawn_button.disabled = true
    elif operation == "medical_call_ems":
        _pending = false
        _call_button.disabled = success
        _status_label.text = "وصل نداءك إلى غرفة عمليات الإسعاف." if success else "فشل إرسال النداء. حاول مجددًا."
    elif operation == "medical_choose_death":
        _pending = false
        if success:
            _status_label.text = "تم تسجيل الوفاة. جاري تجهيز العودة إلى المستشفى."
            ApiClient.fetch_medical_status()
        else:
            _death_button.disabled = false
            _status_label.text = "لا يمكن تنفيذ اختيار الموت الآن."
    elif operation == "medical_respawn":
        _pending = false
        if success:
            var position: Dictionary = payload.get("position", {})
            var local_player := get_tree().get_first_node_in_group("local_player")
            if local_player is CharacterBody3D and position.size() == 3:
                var body := local_player as CharacterBody3D
                body.global_position = Vector3(float(position.get("x",14.0)), float(position.get("y",0.15)), float(position.get("z",-14.0)))
                body.velocity = Vector3.ZERO
                body.set_physics_process(true)
                body.set_process(true)
            _is_down = false
            _remaining = 0.0
            visible = false
            _respawn_button.disabled = true
            _status_label.text = "عدت إلى المستشفى. صحتك 75٪؛ اطلب العلاج عند الحاجة."
        else:
            _respawn_button.disabled = false
            _status_label.text = "تعذر العودة الآن؛ تحقق من حالة الإنقاذ."
