extends CanvasLayer
## Arabic RTL first-run/account/character flow and service-backed smartphone shell.
signal entered_world
signal status_changed(message: String)
signal control_settings_requested
signal map_requested
signal appearance_ready(data: Dictionary)

var _root: Control
var _card: PanelContainer
var _body: VBoxContainer
var _status: Label
var _email: LineEdit
var _password: LineEdit
var _server: LineEdit
var _server_note: Label
var _onboarding := false
var _appearance_setup_required := false
var _first_entry_tutorial_step := 0
var _first_entry_tutorial_key := ""
var _awaiting_server_selection := false
var _is_entered := false
var _current_account_id := 0
var _active_character_profile: Dictionary = {}
var _active_character_appearance: Dictionary = {}
var _gender := "male"
var _skin := "medium"
var _hair := "short"
var _hair_color := "black"
var _outfit := {"top":"street_jacket","bottom":"denim","shoes":"sneakers","body_type":"average","age_group":"adult"}
var _appearance_controls: Dictionary = {}
var _phone_page := "الرئيسية"
var _training_controls: Array[OptionButton] = []
var _active_training_course := ""
var _brand_logo: TextureRect
var _brand_elapsed := 0.0
var _loading_overlay: Control
var _loading_reason: Label
var _loading_detail: Label
var _loading_active := false
var _content_retry_button: Button
var _phone_cash_label: Label
var _phone_bank_label: Label
var _phone_ledger_box: VBoxContainer
var _phone_app_grid: GridContainer
var _phone_wallet_updated := false

const INK := Color("#eaf2f4")
const MUTED := Color("#a6b7bb")
const TEAL := Color("#45d6bd")
const GOLD := Color("#e2b968")
const BASE := Color("#101a20")
const PANEL := Color("#1b2a31")
const DISCORD_INVITE_URL := "https://discord.gg/KzwbzX3Uc"

func _build_loading_overlay() -> void:
    _loading_overlay = Control.new()
    _loading_overlay.name = "WiseCityConnectionOverlay"
    _loading_overlay.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _loading_overlay.visible = false
    _loading_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
    _root.add_child(_loading_overlay)
    var shade := ColorRect.new()
    shade.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    shade.color = Color(0.015, 0.025, 0.04, 0.94)
    _loading_overlay.add_child(shade)
    var center := CenterContainer.new()
    center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _loading_overlay.add_child(center)
    var panel := PanelContainer.new()
    panel.custom_minimum_size = Vector2(300, 300)
    center.add_child(panel)
    var stack := VBoxContainer.new()
    stack.alignment = BoxContainer.ALIGNMENT_CENTER
    stack.add_theme_constant_override("separation", 12)
    panel.add_child(stack)
    var logo_stage := Control.new()
    logo_stage.custom_minimum_size = Vector2(280, 170)
    logo_stage.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
    stack.add_child(logo_stage)
    var logo := TextureRect.new()
    logo.texture = load("res://assets/ui/wise_city_splash.svg") as Texture2D
    logo.position = Vector2(24, 20)
    logo.size = Vector2(232, 130)
    logo.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    logo_stage.add_child(logo)
    _loading_reason = Label.new()
    _loading_reason.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _loading_reason.add_theme_font_size_override("font_size", 21)
    _loading_reason.add_theme_color_override("font_color", GOLD)
    stack.add_child(_loading_reason)
    _loading_detail = Label.new()
    _loading_detail.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _loading_detail.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _loading_detail.add_theme_color_override("font_color", MUTED)
    stack.add_child(_loading_detail)
    _content_retry_button = Button.new()
    _content_retry_button.text = "إعادة المحاولة"
    _content_retry_button.custom_minimum_size = Vector2(180, 48)
    _content_retry_button.visible = false
    _content_retry_button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
    _content_retry_button.pressed.connect(_on_content_retry_pressed)
    stack.add_child(_content_retry_button)

func _operation_title(operation: String) -> String:
    var labels := {
        "health_check":"جارٍ التحقق من الاتصال بالخادم وقاعدة البيانات…",
        "login":"جارٍ تسجيل الدخول والتحقق من بياناتك…",
        "register":"جارٍ إنشاء حسابك وتجهيز شخصيتك…",
        "profile":"جارٍ تحميل ملف اللاعب…",
        "appearance_fetch":"جارٍ تحميل مظهر الشخصية…",
        "appearance_save":"جارٍ حفظ مظهر شخصيتك…",
        "wardrobe_owned":"جارٍ تحميل خزانة الملابس…", "wardrobe_buy":"جارٍ شراء قطعة الملابس…",
        "appearance_service":"جارٍ تنفيذ خدمة المظهر…",
        "logout":"جارٍ تسجيل الخروج بأمان…",
        "save_position":"جارٍ حفظ موقعك في المدينة…",
        "friends":"جارٍ تحميل قائمة الأصدقاء…",
        "messages":"جارٍ تحميل الرسائل…"
    }
    return str(labels.get(operation, "جارٍ تنفيذ طلبك، انتظر من فضلك…"))

func _on_request_started(operation: String) -> void:
    _loading_active = true
    _loading_overlay.visible = true
    _loading_reason.text = _operation_title(operation)
    _loading_detail.text = "يتم التواصل مع خوادم WISE CITY RP. لا تغلق اللعبة."

func _on_world_connection_changed(connected: bool) -> void:
    if connected:
        _show_loading_message("تم الاتصال بعالم المدينة بنجاح.", "الاتصال المباشر نشط.")
    elif _is_entered:
        # The login shell is hidden while playing; reveal it so the full-screen overlay is visible.
        _root.visible = true
        _show_loading_message("انقطع اتصالك بعالم المدينة.", "تحقق من الإنترنت. سنحاول إعادة الاتصال تلقائياً.")

func _show_loading_message(reason: String, detail: String) -> void:
    _loading_overlay.visible = true
    _loading_reason.text = reason
    _loading_detail.text = detail
    get_tree().create_timer(2.5).timeout.connect(func():
        if not _loading_active and is_instance_valid(_loading_overlay):
            _loading_overlay.visible = false
            if _is_entered:
                _root.visible = false
    )

func _on_faction_payroll_received(amount: int, xp_amount: int) -> void:
    status_changed.emit("تم إيداع راتب الفصيل: %s$ و +%s XP" % [amount, xp_amount])

func _ready() -> void:
    layer = 20
    ApiClient.request_started.connect(_on_request_started)
    ApiClient.faction_payroll_received.connect(_on_faction_payroll_received)
    ApiClient.request_finished.connect(_on_request_finished)
    ApiClient.world_connection_changed.connect(_on_world_connection_changed)
    ApiClient.phone_call_invite_received.connect(_on_phone_call_invite_received)
    ApiClient.phone_call_status_received.connect(_on_phone_call_status_received)
    ContentPackages.manifest_loaded.connect(_on_content_manifest_loaded)
    ContentPackages.download_progress.connect(_on_content_download_progress)
    ContentPackages.package_installed.connect(_on_content_package_installed)
    ContentPackages.download_failed.connect(_on_content_download_failed)
    _build_shell()
    if not ApiClient.global_access_token.is_empty() and not ApiClient.api_base_url.is_empty():
        var resume_error := ApiClient.fetch_multiplayer_servers()
        if resume_error != OK:
            _show_auth()
    else:
        _show_auth()
    call_deferred("_start_content_delivery")

func _on_phone_call_invite_received(call_id: int, caller_account_id: int, expires_at: int) -> void:
    if call_id <= 0:
        return
    var remaining := maxi(0, expires_at - int(Time.get_unix_time_from_system()))
    _message("📞 مكالمة واردة من الحساب #%d — افتح الهاتف ثم المكالمات لقبولها. تنتهي خلال %d ثانية." % [caller_account_id, remaining])
    if _phone_page == "المكالمات":
        ApiClient.fetch_v86_phone_calls()

func _on_phone_call_status_received(call_id: int, status: String, actor_account_id: int) -> void:
    if call_id <= 0:
        return
    match status:
        "accepted":
            _message("📞 قبل الصديق المكالمة. يمكنك فتح الهاتف والانضمام للصوت.")
        "declined":
            _message("تم رفض مكالمتك من الحساب #%d." % actor_account_id)
        "ended":
            if VoiceInterviewSystem.phone_call_id == call_id:
                VoiceInterviewSystem.leave_phone_call()
            _message("انتهت المكالمة الخاصة.")
    if _phone_page == "المكالمات":
        ApiClient.fetch_v86_phone_calls()

func _start_content_delivery() -> void:
    if ContentPackages.delivery_complete:
        return
    if is_instance_valid(_content_retry_button):
        _content_retry_button.visible = false
    # Existing builds remain playable while no production content origin is configured.
    # Once a trusted HTTPS manifest URL is supplied by the deployment, packages are
    # downloaded and verified before the player is allowed to continue onboarding.
    if not str(ProjectSettings.get_setting("wise_city/content_manifest_url", "")).begins_with("https://"):
        return
    _on_request_started("content_download")
    _loading_detail.text = "يتم فحص تحديثات ملفات المدينة والتحقق من سلامتها."
    if not await ContentPackages.load_manifest():
        _on_content_download_failed("manifest", "تعذر تحميل قائمة ملفات اللعبة والتحقق منها.")
        return
    for package_id in ContentPackages.packages.keys():
        var installed_path := str(ContentPackages.packages[package_id]["path"])
        var expected_hash := str(ContentPackages.packages[package_id]["sha256"])
        if FileAccess.file_exists(installed_path) and ContentPackages.mount_verified_package(installed_path, expected_hash):
            continue
        _loading_reason.text = "جارٍ تنزيل ملفات المدينة…"
        _loading_detail.text = "الحزمة: %s" % str(package_id)
        if not await ContentPackages.download_package(str(package_id)):
            return
    _loading_active = false
    _loading_overlay.visible = false
    # The first city scene was constructed before external PCK files were mounted.
    # Reload it once so world builders and preload paths can resolve the new assets.
    if not ContentPackages.scene_reloaded_after_mount:
        ContentPackages.scene_reloaded_after_mount = true
        get_tree().call_deferred("reload_current_scene")

func _on_content_manifest_loaded(package_count: int) -> void:
    _loading_detail.text = "تم العثور على %d حزمة للتحقق والتنزيل." % package_count

func _on_content_download_progress(package_id: String, received: int, total: int) -> void:
    var percent := int(round(float(received) * 100.0 / maxf(1.0, float(total))))
    _loading_reason.text = "جارٍ تنزيل ملفات المدينة… %d%%" % percent
    _loading_detail.text = "%s — %s / %s ميغابايت" % [
        package_id,
        str(snappedf(float(received) / 1048576.0, 0.1)),
        str(snappedf(float(total) / 1048576.0, 0.1))
    ]

func _on_content_package_installed(package_id: String, destination: String) -> void:
    _loading_detail.text = "تم التحقق من %s بنجاح." % package_id

func _on_content_download_failed(package_id: String, reason: String) -> void:
    _loading_active = false
    _loading_reason.text = "تعذر تجهيز ملفات اللعبة"
    _loading_detail.text = "%s: %s" % [package_id, reason]
    _loading_overlay.visible = true
    if is_instance_valid(_content_retry_button):
        _content_retry_button.visible = true

func _on_content_retry_pressed() -> void:
    if is_instance_valid(_content_retry_button):
        _content_retry_button.visible = false
    _loading_active = true
    call_deferred("_start_content_delivery")

func _build_shell() -> void:
    _root = Control.new()
    _root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _root.mouse_filter = Control.MOUSE_FILTER_STOP
    _root.layout_direction = Control.LAYOUT_DIRECTION_RTL
    add_child(_root)
    var dim := ColorRect.new()
    dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    # Keep the un-authenticated world hidden; the city is revealed only after the onboarding flow completes.
    dim.color = Color(0.025, 0.055, 0.065, 1.0)
    _root.add_child(dim)
    var center := CenterContainer.new()
    center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _root.add_child(center)
    _card = PanelContainer.new()
    # A PanelContainer with a zero minimum can collapse inside CenterContainer.
    # That left only the dim overlay visible on some Android landscape devices.
    # Give the authentication/character card a real responsive footprint.
    var viewport_size := get_viewport().get_visible_rect().size
    # Fit narrow Android portrait screens as well as landscape phones.
    # The previous 420x500 minimum could force the card beyond the viewport,
    # hiding fields and actions on compact devices.
    _card.custom_minimum_size = Vector2(
        minf(560.0, maxf(280.0, viewport_size.x - 32.0)),
        minf(620.0, maxf(260.0, viewport_size.y - 24.0))
    )
    _card.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
    _card.size_flags_vertical = Control.SIZE_SHRINK_CENTER
    center.add_child(_card)
    var style := StyleBoxFlat.new()
    style.bg_color = BASE
    style.border_color = Color(TEAL, 0.7)
    style.set_border_width_all(1)
    style.set_corner_radius_all(22)
    style.content_margin_left = 24
    style.content_margin_right = 24
    style.content_margin_top = 22
    style.content_margin_bottom = 22
    _card.add_theme_stylebox_override("panel", style)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    scroll.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    _card.add_child(scroll)
    _body = VBoxContainer.new()
    _body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _body.add_theme_constant_override("separation", 12)
    scroll.add_child(_body)
    # Keep the modal overlay as the last child so it renders above the auth card and dim layer.
    _build_loading_overlay()

func _clear() -> void:
    for child in _body.get_children():
        child.queue_free()
    _status = null

func _title(text: String, subtitle: String = "") -> void:
    var logo_stage := Control.new()
    logo_stage.name = "WiseCityBrandStage"
    logo_stage.custom_minimum_size = Vector2(320, 170)
    logo_stage.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
    _body.add_child(logo_stage)
    var brand := TextureRect.new()
    brand.name = "WiseCityLuxuryBrand"
    brand.texture = load("res://assets/ui/wise_city_splash.svg") as Texture2D
    brand.position = Vector2(8, 4)
    brand.size = Vector2(304, 162)
    brand.custom_minimum_size = Vector2(304, 162)
    brand.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    brand.pivot_offset = brand.custom_minimum_size * 0.5
    brand.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _brand_logo = brand
    _brand_elapsed = 0.0
    logo_stage.add_child(brand)
    var heading := Label.new()
    heading.text = text
    heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    heading.add_theme_color_override("font_color", INK)
    heading.add_theme_font_size_override("font_size", 28)
    _body.add_child(heading)
    if not subtitle.is_empty():
        var sub := Label.new()
        sub.text = subtitle
        sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        sub.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        sub.add_theme_color_override("font_color", MUTED)
        _body.add_child(sub)
    var rule := HSeparator.new()
    _body.add_child(rule)
    var discord_button := _button("انضم إلى مجتمعنا على Discord  ↗", _open_discord)
    discord_button.icon = load("res://assets/ui/discord_mark.svg") as Texture2D
    discord_button.expand_icon = false
    discord_button.add_theme_color_override("font_color", Color("#d9dcff"))

func _open_discord() -> void:
    var error_code := OS.shell_open(DISCORD_INVITE_URL)
    if error_code != OK:
        _message("تعذر فتح Discord. تحقق من اتصال الإنترنت أو افتح الرابط: " + DISCORD_INVITE_URL)
    else:
        _message("جارٍ فتح دعوة مجتمع WISE CITY RP على Discord…")

func _field(placeholder: String, secret := false, initial := "") -> LineEdit:
    var field := LineEdit.new()
    field.placeholder_text = placeholder
    field.text = initial
    field.secret = secret
    field.alignment = HORIZONTAL_ALIGNMENT_RIGHT
    field.custom_minimum_size.y = 48
    field.add_theme_color_override("font_color", INK)
    field.add_theme_stylebox_override("normal", _field_style())
    field.add_theme_stylebox_override("focus", _field_style(true))
    _body.add_child(field)
    return field

func _field_style(active := false) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = PANEL
    s.border_color = TEAL if active else Color("#34464e")
    s.set_border_width_all(1)
    s.set_corner_radius_all(10)
    s.content_margin_left = 12
    s.content_margin_right = 12
    return s

func _button(label: String, callback: Callable, primary := false) -> Button:
    var b := Button.new()
    b.text = label
    b.custom_minimum_size.y = 48
    b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    b.add_theme_font_size_override("font_size", 16)
    b.add_theme_color_override("font_color", Color("#102027") if primary else INK)
    var normal := StyleBoxFlat.new()
    normal.bg_color = TEAL if primary else PANEL
    normal.border_color = Color(TEAL, 0.5) if not primary else TEAL
    normal.set_border_width_all(1)
    normal.set_corner_radius_all(10)
    b.add_theme_stylebox_override("normal", normal)
    var hover := normal.duplicate() as StyleBoxFlat
    hover.bg_color = Color("#70e6d0") if primary else Color("#263b44")
    b.add_theme_stylebox_override("hover", hover)
    var pressed_style := normal.duplicate() as StyleBoxFlat
    pressed_style.bg_color = Color("#37bda8") if primary else Color("#304852")
    b.add_theme_stylebox_override("pressed", pressed_style)
    b.add_theme_stylebox_override("focus", hover)
    b.pressed.connect(callback)
    _body.add_child(b)
    return b

func _message(text: String) -> void:
    if is_instance_valid(_loading_detail):
        _loading_detail.text = text
    if is_instance_valid(_status):
        _status.text = text
    status_changed.emit(text)

func _status_line() -> void:
    _status = Label.new()
    _status.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.add_theme_color_override("font_color", GOLD)
    _body.add_child(_status)

func _show_auth() -> void:
    _clear()
    _title("مرحباً بك في WISE CITY RP", "عِش مدينتك، ابنِ شخصيتك، واكتب قصتك.")
    _email = _field("البريد الإلكتروني")
    _email.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_EMAIL_ADDRESS
    _password = _field("كلمة المرور", true)
    _button("تسجيل الدخول", func():
        if _validate_login():
            _onboarding = false
            var err := ApiClient.login(_email.text.strip_edges(), _password.text)
            if err != OK:
                _message("تعذر بدء تسجيل الدخول: " + str(err))
    , true)
    _button("إنشاء حساب جديد", func():
        if not _validate_login():
            return
        _onboarding = true
        var err := ApiClient.register_account(_email.text.strip_edges(), _password.text)
        if err != OK:
            _onboarding = false
            _message("تعذر إنشاء الحساب: " + str(err))
    )
    var advanced := VBoxContainer.new()
    advanced.name = "AdvancedServerSettings"
    advanced.visible = false
    advanced.add_theme_constant_override("separation", 8)
    _body.add_child(advanced)
    var toggle := _button("إعدادات الاتصال المتقدمة", func():
        advanced.visible = not advanced.visible
    )
    _body.move_child(toggle, _body.get_child_count() - 2)
    _server = LineEdit.new()
    _server.placeholder_text = "عنوان خادم API — HTTPS"
    _server.text = ApiClient.api_base_url
    _server.alignment = HORIZONTAL_ALIGNMENT_LEFT
    _server.custom_minimum_size.y = 48
    _server.add_theme_stylebox_override("normal", _field_style())
    _server.add_theme_stylebox_override("focus", _field_style(true))
    advanced.add_child(_server)
    var save_button := Button.new()
    save_button.text = "حفظ عنوان الخادم"
    save_button.custom_minimum_size.y = 44
    save_button.pressed.connect(func():
        var ok := ApiClient.configure_server(_server.text)
        _server_note.text = "تم حفظ عنوان الخادم." if ok else "العنوان غير صالح. استخدم HTTPS، أو localhost للتطوير."
        _message(_server_note.text)
    )
    advanced.add_child(save_button)
    var health_button := Button.new()
    health_button.text = "فحص اتصال الخادم"
    health_button.custom_minimum_size.y = 44
    health_button.pressed.connect(func():
        if ApiClient.api_base_url.strip_edges().is_empty():
            _message("لم يُضبط عنوان الخادم بعد؛ لا يمكن تسجيل الدخول قبل ضبطه.")
            return
        var err := ApiClient.check_server_health()
        if err != OK:
            _message("تعذر بدء فحص الخادم: " + str(err))
    )
    advanced.add_child(health_button)
    _server_note = Label.new()
    _server_note.text = "الخادم غير مضبوط على هذا الجهاز." if ApiClient.api_base_url.is_empty() else "عنوان الخادم محفوظ؛ افحص جاهزيته قبل تسجيل الدخول."
    _server_note.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    _server_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _server_note.add_theme_color_override("font_color", GOLD)
    advanced.add_child(_server_note)
    _status_line()

func _validate_login() -> bool:
    var api_url := ApiClient.api_base_url.strip_edges().to_lower()
    var local_http := api_url.begins_with("http://127.0.0.1") or api_url.begins_with("http://localhost")
    if not api_url.begins_with("https://") and not local_http:
        _message("لأمان كلمة المرور، استخدم API عبر HTTPS. HTTP مسموح فقط إلى localhost للتطوير.")
        return false
    if not _email.text.contains("@") or _email.text.length() > 254:
        _message("أدخل بريداً إلكترونياً صالحاً.")
        return false
    if _password.text.length() < 10:
        _message("كلمة المرور يجب أن تكون 10 أحرف على الأقل.")
        return false
    return true

func _show_server_selection(servers: Array) -> void:
    _awaiting_server_selection = false
    _clear()
    _title("اختر خادمك", "أربعة سيرفرات للمدينة نفسها وبنفس الأنظمة. LEGACY مفتوح حالياً، والبقية ستُفتح مع تحديثات مستقبلية.")
    if servers.is_empty():
        _message("لم تُرجع الخدمة أي خوادم. لا يمكن الدخول دون قائمة موثوقة.")
        _button("إعادة المحاولة", func():
            var err := ApiClient.fetch_multiplayer_servers()
            if err != OK: _message("تعذر بدء الطلب: " + str(err))
        , true)
        _status_line()
        return
    for raw_server in servers:
        if not raw_server is Dictionary:
            continue
        var server: Dictionary = raw_server
        var server_id := str(server.get("server_id", ""))
        var server_name := str(server.get("name", server_id))
        var status := str(server.get("status", "configured")).to_lower()
        var capacity := int(server.get("capacity", 1000))
        var online_value: Variant = server.get("online", null)
        var online_text := "عدد اللاعبين غير متاح" if online_value == null else str(int(online_value)) + " لاعب متصل"
        var open := status == "online" and not server_id.is_empty()
        var state_text := "متاح للدخول" if open else "قريباً — مغلق حالياً"
        var detail := server_name + "\\n" + "الخريطة نفسها في جميع الخوادم" + "  •  " + str(capacity) + " لاعب كحد إعداد" + "\\n" + online_text + "  •  " + state_text
        var card := PanelContainer.new()
        card.custom_minimum_size.y = 112
        card.add_theme_stylebox_override("panel", _field_style(open))
        _body.add_child(card)
        var row := HBoxContainer.new()
        row.add_theme_constant_override("separation", 12)
        card.add_child(row)
        var emblem := TextureRect.new()
        var emblem_paths := {
            "main":"res://assets/ui/servers/legacy.svg",
            "elite":"res://assets/ui/servers/elite.svg",
            "royal":"res://assets/ui/servers/royal.svg",
            "prime":"res://assets/ui/servers/prime.svg"
        }
        var emblem_path := str(emblem_paths.get(server_id, "res://assets/ui/wise_city_splash.svg"))
        emblem.texture = load(emblem_path) as Texture2D
        emblem.custom_minimum_size = Vector2(76, 76)
        emblem.expand_mode = TextureRect.EXPAND_FIT_WIDTH_PROPORTIONAL
        emblem.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
        row.add_child(emblem)
        var stack := VBoxContainer.new()
        stack.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        stack.add_theme_constant_override("separation", 5)
        row.add_child(stack)
        var name_label := Label.new()
        name_label.text = server_name
        name_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        name_label.add_theme_font_size_override("font_size", 19)
        name_label.add_theme_color_override("font_color", GOLD if open else MUTED)
        stack.add_child(name_label)
        var info := Label.new()
        info.text = "الخريطة نفسها في جميع الخوادم" + "  •  " + str(capacity) + " لاعب كحد إعداد"
        info.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        info.add_theme_color_override("font_color", MUTED)
        stack.add_child(info)
        var state := Label.new()
        state.text = online_text + "  •  " + state_text
        state.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        state.add_theme_color_override("font_color", TEAL if open else GOLD)
        stack.add_child(state)
        var choose := _button("دخول هذا الخادم" if open else "غير متاح حالياً", func():
            var raw_ws_url: Variant = server.get("ws_url", "")
            var ws_url := "" if raw_ws_url == null else str(raw_ws_url)
            if not ApiClient.select_multiplayer_server(server_id, ws_url, str(server.get("world", "main"))):
                _message("تعذر اختيار الخادم. تحقق من بياناته.")
                return
            _message("تم اختيار " + server_name + ". جارٍ فحص خانة الشخصية الخاصة بهذا السيرفر…")
            var character_error := ApiClient.fetch_characters()
            if character_error != OK:
                _message("تعذر تحميل الشخصيات: " + str(character_error))
        , open)
        choose.disabled = not open
    _status_line()



func _show_character_slot(characters: Array) -> void:
    _clear()
    var server_id := ApiClient.selected_server_id
    _title("شخصيتك في " + server_id.to_upper(), "لكل حساب شخصية مستقلة في كل سيرفر. سيتم فتح شخصيتك المحفوظة تلقائياً أو إنشاء شخصية جديدة إذا لم تكن موجودة.")
    var existing: Dictionary = {}
    for raw_character in characters:
        if raw_character is Dictionary and str(raw_character.get("server_id", "")) == server_id:
            existing = raw_character
            break
    if not existing.is_empty():
        # Returning account: select the saved character immediately and proceed
        # to the player lobby after the server returns its profile and appearance.
        _message("تم العثور على شخصيتك في هذا السيرفر. جارٍ تحميل واجهة اللاعب…")
        var select_error := ApiClient.select_character(server_id)
        if select_error != OK:
            _message("تعذر استرجاع الشخصية: " + str(select_error))
        return
    else:
        _message("لا توجد شخصية في هذا السيرفر بعد. أنشئ واحدة؛ بياناتها ستكون مستقلة عن بقية السيرفرات.")
        var character_name := _field("اسم الشخصية داخل السيرفر (3 إلى 24 حرفاً)")
        _button("إنشاء الشخصية", func():
            var clean_name := character_name.text.strip_edges()
            if clean_name.length() < 3 or clean_name.length() > 24:
                _message("اسم الشخصية يجب أن يكون بين 3 و24 حرفاً.")
                return
            _onboarding = true
            var err := ApiClient.create_character(clean_name)
            if err != OK:
                _onboarding = false
                _message("تعذر إنشاء الشخصية: " + str(err))
        , true)
    _button("العودة إلى اختيار السيرفر", func():
        var err := ApiClient.fetch_multiplayer_servers()
        if err != OK: _message("تعذر تحميل قائمة السيرفرات: " + str(err))
    )
    _status_line()

func _show_player_lobby() -> void:
    _clear()
    var server_id := ApiClient.selected_server_id.to_upper()
    var player_name := str(_active_character_profile.get("display_name", _active_character_profile.get("character_name", GameCore.profile.get("name", "شخصيتي"))))
    if player_name.strip_edges().is_empty():
        player_name = "شخصيتي"
    _title("واجهة اللاعب", "أهلاً " + player_name + " — ملفك في خادم " + server_id + " جاهز. تقدمك وممتلكاتك محفوظة لهذا الخادم وحده.")
    var identity := PanelContainer.new()
    identity.custom_minimum_size.y = 100
    identity.add_theme_stylebox_override("panel", _field_style(true))
    _body.add_child(identity)
    var identity_stack := VBoxContainer.new()
    identity_stack.add_theme_constant_override("separation", 7)
    identity.add_child(identity_stack)
    var identity_name := Label.new()
    identity_name.text = player_name
    identity_name.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    identity_name.add_theme_font_size_override("font_size", 24)
    identity_name.add_theme_color_override("font_color", GOLD)
    identity_stack.add_child(identity_name)
    var level := int(_active_character_profile.get("level", GameCore.profile.get("level", 1)))
    var cash := int(_active_character_profile.get("cash", GameCore.profile.get("cash", 0)))
    var bank := int(_active_character_profile.get("bank", GameCore.profile.get("bank", 0)))
    var stats := Label.new()
    stats.text = "المستوى %d   •   النقد %s$   •   البنك %s$" % [level, str(cash), str(bank)]
    stats.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    stats.add_theme_color_override("font_color", INK)
    identity_stack.add_child(stats)
    var faction_name := str(_active_character_profile.get("faction", "مدني"))
    var job_name := str(_active_character_profile.get("job", "بدون وظيفة"))
    var role_label := Label.new()
    role_label.text = "الفصيل: " + faction_name + "   •   الوظيفة: " + job_name
    role_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    role_label.add_theme_color_override("font_color", INK)
    _body.add_child(role_label)
    var server_label := Label.new()
    server_label.text = "السيرفر: " + server_id + "  |  شخصية مستقلة محفوظة"
    server_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    server_label.add_theme_color_override("font_color", MUTED)
    _body.add_child(server_label)
    var rewards := Label.new()
    rewards.text = "ملف السيرفر والمكافآت والفعاليات الخاصة بشخصيتك"
    rewards.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    rewards.add_theme_color_override("font_color", GOLD)
    _body.add_child(rewards)
    _button("بدء اللعبة", _start_selected_character, true)
    _button("تغيير السيرفر", func():
        var err := ApiClient.fetch_multiplayer_servers()
        if err != OK:
            _message("تعذر تحميل قائمة السيرفرات: " + str(err))
    )
    _status_line()

func _start_selected_character() -> void:
    if _active_character_profile.is_empty() and _active_character_appearance.is_empty():
        _message("لم يكتمل تحميل ملف الشخصية بعد.")
        return
    if _onboarding:
        _first_entry_tutorial_key = "%d_%s" % [_current_account_id, ApiClient.selected_server_id]
        _show_first_entry_tutorial()
        return
    _enter_selected_character()

func _show_first_entry_tutorial() -> void:
    var steps: Array[Dictionary] = [
        {"title":"مرحباً بك في مدينة الحكمة","body":"هذه جولتك الأولى. ستبدأ من المستشفى المركزي، ومن هناك تتعرف على المدينة ومرافقها قبل الانطلاق بحرية."},
        {"title":"التنقل واستكشاف المدينة","body":"استخدم عصا الحركة على يسار الشاشة وأزرار التفاعل على اليمين. راقب الخريطة المصغرة واتبع علامات المواقع."},
        {"title":"مهنة سائق الأجرة","body":"يمكنك لاحقاً زيارة مركز سيارات الأجرة، استلام مركبة مرخصة، وقبول رحلات اللاعبين الحقيقيين."},
        {"title":"الميكانيكي والمرآب","body":"تعرف على ورشة الصيانة والمرآب. إصلاح المركبات وتخزينها واسترجاعها يعتمد على ملكيتك وصلاحياتك."},
        {"title":"الملابس والمتاجر","body":"يمكنك تخصيص مظهرك من الخدمات المسموحة، وزيارة المتاجر ومراكز التسوق داخل المدينة."},
        {"title":"الفصائل والقانون","body":"الشرطة والجيش والحرس الجمهوري والإسعاف لها مقار ورتب وصلاحيات. الانضمام يتم عبر الطلب والتأهيل."},
        {"title":"أنت جاهز للانطلاق","body":"اكتملت جولة التعريف. ستبدأ داخل المستشفى المركزي، ويمكنك استكشاف المدينة ومقابلة اللاعبين المتصلين."}
    ]
    var config := ConfigFile.new()
    var config_path := "user://wise_city_onboarding.cfg"
    config.load(config_path)
    # The backend is authoritative; this local file is only a display cache.
    _first_entry_tutorial_step = clampi(_first_entry_tutorial_step, 0, steps.size() - 1)
    config.set_value(_first_entry_tutorial_key, "step", _first_entry_tutorial_step)
    config.set_value(_first_entry_tutorial_key, "completed", false)
    config.save(config_path)
    var step: Dictionary = steps[_first_entry_tutorial_step]
    _clear()
    _title(str(step["title"]), "دليل اللاعب الجديد • %d من %d" % [_first_entry_tutorial_step + 1, steps.size()])
    var description := Label.new()
    description.text = str(step["body"])
    description.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    description.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    description.custom_minimum_size.y = 110
    description.add_theme_color_override("font_color", INK)
    _body.add_child(description)
    var progress := ProgressBar.new()
    progress.min_value = 0
    progress.max_value = steps.size()
    progress.value = _first_entry_tutorial_step + 1
    _body.add_child(progress)
    _button("متابعة", func(): _advance_first_entry_tutorial(steps.size()), true)
    _button("العودة إلى واجهة اللاعب", func():
        _show_player_lobby()
    )

func _advance_first_entry_tutorial(step_count: int) -> void:
    if step_count != 7 or _first_entry_tutorial_step >= step_count:
        _message("حالة الجولة غير صالحة. أعد تحميل تقدم التدريب من الخادم.")
        return
    var next_step := mini(_first_entry_tutorial_step + 1, step_count)
    var save_error := ApiClient.save_onboarding_progress(next_step, next_step == step_count)
    if save_error != OK:
        _message("تعذر حفظ تقدم الجولة على الخادم: " + str(save_error) + ". لم يتم تجاوز هذه المرحلة.")
        return
    _message("جارٍ حفظ تقدم جولتك على الخادم…")

func _enter_selected_character() -> void:
    if _active_character_profile.is_empty() and _active_character_appearance.is_empty():
        _message("لم يكتمل تحميل ملف الشخصية بعد.")
        return
    appearance_ready.emit(_active_character_appearance.duplicate(true))
    _is_entered = true
    _root.visible = false
    entered_world.emit()

func _show_character() -> void:
    _clear()
    _title("إنشاء الشخصية", "شخصية واحدة لكل حساب داخل هذا السيرفر. اختر اسمها ومظهرها؛ تقدمها وممتلكاتها تبقى مستقلة عن بقية السيرفرات.")
    var gender_select := OptionButton.new()
    gender_select.add_item("ذكر")
    gender_select.set_item_metadata(0, "male")
    gender_select.add_item("أنثى")
    gender_select.set_item_metadata(1, "female")
    gender_select.custom_minimum_size.y = 48
    gender_select.item_selected.connect(func(i: int): _gender = str(gender_select.get_item_metadata(i)))
    _body.add_child(gender_select)
    var skin_select := _option("درجة البشرة", [["فاتح","light"],["متوسط","medium"],["داكن","dark"]], "medium")
    skin_select.item_selected.connect(func(i: int): _skin = str(skin_select.get_item_metadata(i)))
    var hair_select := _option("تسريحة الشعر", [["قصير","short"],["مجعد","curly"],["طويل","long"],["قصير جداً","buzz"],["أصلع","bald"]], "short")
    hair_select.item_selected.connect(func(i: int): _hair = str(hair_select.get_item_metadata(i)))
    var color_select := _option("لون الشعر", [["أسود","black"],["بني","brown"],["أشقر","blonde"],["أحمر","red"]], "black")
    color_select.item_selected.connect(func(i: int): _hair_color = str(color_select.get_item_metadata(i)))
    _appearance_controls["skin"] = skin_select
    _appearance_controls["hair"] = hair_select
    _appearance_controls["color"] = color_select
    _option_outfit("نوع الجسم", "body_type", [["نحيف","slim"],["متوسط","average"],["رياضي","athletic"],["منحنيات","curvy"],["ممتلئ","stocky"]])
    _option_outfit("الفئة العمرية", "age_group", [["شاب","young"],["بالغ","adult"],["ناضج","mature"],["كبير السن","senior"]])
    _option_outfit("الملابس العلوية", "top", [["سترة حضرية","street_jacket"],["قميص","shirt"],["هودي","hoodie"],["فستان","dress"],["معطف طويل","trenchcoat"],["تي شيرت","tshirt"]])
    _option_outfit("الملابس السفلية", "bottom", [["جينز","denim"],["شورت","shorts"],["تنورة","skirt"]])
    _option_outfit("الأحذية", "shoes", [["أحذية يومية","sneakers"],["أحذية طويلة","boots"]])
    _button("حفظ الشخصية والدخول إلى المدينة", func():
        var err := ApiClient.save_character_appearance(_gender, _skin, _hair, _hair_color, _outfit.duplicate(true))
        if err != OK: _message("تعذر حفظ المظهر: " + str(err))
    , true)
    _status_line()

func _option(title: String, options: Array, selected_value: String) -> OptionButton:
    var row := VBoxContainer.new()
    _body.add_child(row)
    var label := Label.new()
    label.text = title
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    label.add_theme_color_override("font_color", MUTED)
    row.add_child(label)
    var select := OptionButton.new()
    select.custom_minimum_size.y = 44
    var selected_index := 0
    for entry in options:
        select.add_item(str(entry[0]))
        select.set_item_metadata(select.item_count - 1, str(entry[1]))
        if str(entry[1]) == selected_value: selected_index = select.item_count - 1
    select.select(selected_index)
    row.add_child(select)
    return select

func _option_outfit(title: String, slot: String, choices: Array) -> void:
    var select := _option(title, choices, str(_outfit.get(slot, "none")))
    select.item_selected.connect(func(i: int): _outfit[slot] = str(select.get_item_metadata(i)))

func toggle_phone() -> void:
    if not _is_entered: return
    if _root.visible:
        _root.visible = false
        return
    _show_phone()
    _root.visible = true

func open_driving_school_terminal() -> void:
    if not _is_entered:
        return
    _show_phone()
    _root.visible = true
    _open_phone_app("civic")

func open_weapon_training_terminal() -> void:
    if not _is_entered:
        return
    _show_phone()
    _root.visible = true
    _open_phone_app("civic")
    ApiClient.fetch_weapon_range_state()

func _phone_panel_style(accent: Color = Color("#45d6bd")) -> StyleBoxFlat:
    var style := StyleBoxFlat.new()
    style.bg_color = Color("#17252d")
    style.border_color = Color(accent, 0.32)
    style.set_border_width_all(1)
    style.set_corner_radius_all(16)
    style.content_margin_left = 16
    style.content_margin_right = 16
    style.content_margin_top = 14
    style.content_margin_bottom = 14
    return style

func _phone_header(title_text: String, subtitle: String, with_back := true) -> void:
    var header := HBoxContainer.new()
    header.layout_direction = Control.LAYOUT_DIRECTION_RTL
    header.add_theme_constant_override("separation", 10)
    _body.add_child(header)
    var text_stack := VBoxContainer.new()
    text_stack.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    text_stack.add_theme_constant_override("separation", 3)
    header.add_child(text_stack)
    var title_label := Label.new()
    title_label.text = title_text
    title_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    title_label.add_theme_font_size_override("font_size", 24)
    title_label.add_theme_color_override("font_color", GOLD)
    text_stack.add_child(title_label)
    var subtitle_label := Label.new()
    subtitle_label.text = subtitle
    subtitle_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    subtitle_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    subtitle_label.add_theme_font_size_override("font_size", 13)
    subtitle_label.add_theme_color_override("font_color", MUTED)
    text_stack.add_child(subtitle_label)
    if with_back:
        var back := Button.new()
        back.text = "‹"
        back.tooltip_text = "العودة إلى تطبيقات الهاتف"
        back.custom_minimum_size = Vector2(48, 48)
        back.add_theme_font_size_override("font_size", 28)
        back.add_theme_color_override("font_color", INK)
        back.add_theme_stylebox_override("normal", _phone_panel_style())
        back.add_theme_stylebox_override("hover", _field_style(true))
        back.pressed.connect(_show_phone)
        header.add_child(back)
    var rule := HSeparator.new()
    _body.add_child(rule)

func _phone_app_button(icon: String, label: String, app_key: String) -> void:
    var button := Button.new()
    button.text = icon + "\n" + label
    button.tooltip_text = label
    button.custom_minimum_size = Vector2(0, 82)
    button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    button.add_theme_font_size_override("font_size", 16)
    button.add_theme_color_override("font_color", INK)
    button.add_theme_stylebox_override("normal", _phone_panel_style())
    var hover := _phone_panel_style(TEAL)
    hover.bg_color = Color("#213740")
    button.add_theme_stylebox_override("hover", hover)
    button.add_theme_stylebox_override("pressed", _field_style(true))
    button.pressed.connect(func(): _open_phone_app(app_key))
    _phone_app_grid.add_child(button)

func _add_wallet_amount(parent: Control, caption: String, amount: String, accent: Color) -> Label:
    var card := PanelContainer.new()
    card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    card.add_theme_stylebox_override("panel", _phone_panel_style(accent))
    parent.add_child(card)
    var stack := VBoxContainer.new()
    stack.alignment = BoxContainer.ALIGNMENT_CENTER
    stack.add_theme_constant_override("separation", 6)
    card.add_child(stack)
    var caption_label := Label.new()
    caption_label.text = caption
    caption_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    caption_label.add_theme_font_size_override("font_size", 14)
    caption_label.add_theme_color_override("font_color", MUTED)
    stack.add_child(caption_label)
    var amount_label := Label.new()
    amount_label.text = amount
    amount_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    amount_label.add_theme_font_size_override("font_size", 24)
    amount_label.add_theme_color_override("font_color", accent)
    stack.add_child(amount_label)
    var currency_label := Label.new()
    currency_label.text = "USD"
    currency_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    currency_label.add_theme_font_size_override("font_size", 11)
    currency_label.add_theme_color_override("font_color", MUTED)
    stack.add_child(currency_label)
    return amount_label

func _render_phone_ledger(rows: Array) -> void:
    if not is_instance_valid(_phone_ledger_box):
        return
    for child in _phone_ledger_box.get_children():
        child.queue_free()
    if rows.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد حركات مالية حديثة."
        empty.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        empty.add_theme_color_override("font_color", MUTED)
        _phone_ledger_box.add_child(empty)
        return
    var visible_count := 0
    for raw_row in rows.slice(0, mini(rows.size(), 20)):
        if not raw_row is Dictionary:
            continue
        var row: Dictionary = raw_row
        if str(row.get("kind", "")) == "transfer_reference":
            continue
        var transaction := PanelContainer.new()
        transaction.add_theme_stylebox_override("panel", _phone_panel_style())
        _phone_ledger_box.add_child(transaction)
        var line := HBoxContainer.new()
        line.layout_direction = Control.LAYOUT_DIRECTION_RTL
        line.add_theme_constant_override("separation", 10)
        transaction.add_child(line)
        var detail := VBoxContainer.new()
        detail.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        detail.add_theme_constant_override("separation", 3)
        line.add_child(detail)
        var memo_label := Label.new()
        memo_label.text = str(row.get("memo", row.get("kind", "حركة مالية")))
        memo_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        memo_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        memo_label.add_theme_color_override("font_color", INK)
        detail.add_child(memo_label)
        var pocket_label := Label.new()
        pocket_label.text = "النقد المحمول" if str(row.get("pocket", "bank")) == "cash" else "الحساب البنكي"
        pocket_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        pocket_label.add_theme_font_size_override("font_size", 11)
        pocket_label.add_theme_color_override("font_color", MUTED)
        detail.add_child(pocket_label)
        var delta := int(row.get("delta", 0))
        var amount := Label.new()
        amount.text = ("+" if delta > 0 else "") + _format_currency(delta)
        amount.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
        amount.add_theme_font_size_override("font_size", 17)
        amount.add_theme_color_override("font_color", TEAL if delta >= 0 else Color("#ff8b86"))
        line.add_child(amount)
        visible_count += 1
    if visible_count == 0:
        var empty_after_filter := Label.new()
        empty_after_filter.text = "لا توجد حركات مالية حديثة."
        empty_after_filter.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        empty_after_filter.add_theme_color_override("font_color", MUTED)
        _phone_ledger_box.add_child(empty_after_filter)

func _format_currency(amount: int) -> String:
    var digits := str(abs(amount))
    var grouped := ""
    for index in range(digits.length()):
        if index > 0 and (digits.length() - index) % 3 == 0:
            grouped += ","
        grouped += digits[index]
    return ("-" if amount < 0 else "") + grouped

func open_social_app(app: String) -> void:
    if app not in ["contacts", "bank"]:
        return
    _root.visible = true
    _open_phone_app(app)

func open_wardrobe_app() -> void:
    if not _is_entered or ApiClient.access_token.is_empty():
        _message("تسجيل الدخول مطلوب لاستخدام خزانة الملابس.")
        return
    _root.visible = true
    _open_phone_app("wardrobe")

func open_appearance_service_app(app_key: String) -> void:
    if app_key not in ["barber", "beauty_clinic"] or not _is_entered or ApiClient.access_token.is_empty():
        _message("سجّل الدخول أولاً لاستخدام خدمات المظهر.")
        return
    _root.visible = true
    _open_phone_app(app_key)

func _show_phone() -> void:
    _clear()
    _phone_page = "الرئيسية"
    _phone_cash_label = null
    _phone_bank_label = null
    _phone_ledger_box = null
    _phone_header("WISE CITY", "هاتف المدينة الذكي  •  الخدمات الرسمية", false)
    var player_name := str(_active_character_profile.get("display_name", GameCore.profile.get("name", "لاعب المدينة")))
    var welcome := PanelContainer.new()
    welcome.add_theme_stylebox_override("panel", _phone_panel_style(GOLD))
    _body.add_child(welcome)
    var welcome_stack := VBoxContainer.new()
    welcome_stack.add_theme_constant_override("separation", 5)
    welcome.add_child(welcome_stack)
    var greeting := Label.new()
    greeting.text = "مرحباً، " + player_name
    greeting.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    greeting.add_theme_font_size_override("font_size", 21)
    greeting.add_theme_color_override("font_color", INK)
    welcome_stack.add_child(greeting)
    var account_line := Label.new()
    account_line.text = "وضع تجريبي محلي  •  الخدمات السحابية تتطلب تسجيل الدخول" if _current_account_id <= 0 else "حساب %d  •  خادم %s  •  بياناتك محفوظة" % [_current_account_id, ApiClient.selected_server_id.to_upper()]
    account_line.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    account_line.add_theme_font_size_override("font_size", 12)
    account_line.add_theme_color_override("font_color", MUTED)
    welcome_stack.add_child(account_line)
    var section := Label.new()
    section.text = "خدماتك"
    section.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    section.add_theme_font_size_override("font_size", 17)
    section.add_theme_color_override("font_color", GOLD)
    _body.add_child(section)
    _phone_app_grid = GridContainer.new()
    _phone_app_grid.columns = 2
    _phone_app_grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _phone_app_grid.add_theme_constant_override("h_separation", 10)
    _phone_app_grid.add_theme_constant_override("v_separation", 10)
    _body.add_child(_phone_app_grid)
    var apps := [
        ["◈", "البنك والتحويل", "bank"], ["⌖", "الوظائف", "jobs"],
        ["✦", "الفصائل", "factions"], ["▰", "المركبات", "vehicles"],
        ["▤", "الهوية والتراخيص", "civic"], ["⌂", "العقارات", "properties"],
        ["✉", "الرسائل", "messages"], ["♧", "جهات الاتصال", "contacts"],
        ["!", "الطوارئ", "emergency"], ["⌕", "الخريطة", "map"],
        ["↗", "المكالمات", "calls"], ["◇", "سوق اللاعبين", "market"],
        ["▱", "المزادات", "auctions"], ["⚑", "البلاغات", "reports"],
        ["⚙", "الإعدادات", "settings"], ["●", "الإشعارات", "notifications"],
        ["♜", "الخزانة والملابس", "wardrobe"], ["✂", "الحلاق", "barber"],
        ["✧", "عيادة التجميل", "beauty_clinic"]
    ]
    for app_data in apps:
        _phone_app_button(str(app_data[0]), str(app_data[1]), str(app_data[2]))
    _status_line()
    _button("إغلاق الهاتف", func(): _root.visible = false)
    if not _phone_wallet_updated and not ApiClient.global_access_token.is_empty():
        var wallet_error := ApiClient.fetch_v22_economy_account()
        if wallet_error == OK:
            _phone_wallet_updated = true

func _open_phone_app(app: String) -> void:
    _clear()
    var names := {"contacts":"جهات الاتصال","messages":"الرسائل","calls":"المكالمات","emergency":"الطوارئ 911","map":"الخرائط","bank":"البنك","jobs":"الوظائف","factions":"الفصائل","properties":"العقارات","vehicles":"المركبات","civic":"الهوية والتراخيص","market":"سوق اللاعبين","auctions":"المزادات","reports":"البلاغات","settings":"الإعدادات","notifications":"الإشعارات","wardrobe":"الخزانة والملابس","barber":"الحلاق","beauty_clinic":"عيادة التجميل"}
    _phone_page = str(names.get(app, "الهاتف"))
    _phone_header(_phone_page, "خدمات آمنة مرتبطة بحسابك في خادم المدينة.")
    match app:
        "wardrobe":
            var wardrobe_error := ApiClient.fetch_character_wardrobe()
            if wardrobe_error != OK:
                _message("تعذر تحميل الخزانة: " + str(wardrobe_error))
        "barber":
            _add_appearance_service_control("hair_style", "اختيار قصة الشعر", [
                ["قصير — 150", "short"], ["طويل — 250", "long"], ["مجعد — 300", "curly"],
                ["عسكري — 120", "buzz"], ["حليق — 100", "bald"]
            ])
        "beauty_clinic":
            _add_appearance_service_control("hair_color", "لون الشعر", [
                ["أسود — 100", "black"], ["بني — 150", "brown"], ["أشقر — 300", "blonde"],
                ["أحمر — 250", "red"], ["رمادي — 180", "gray"]
            ])
            _add_appearance_service_control("skin_tone", "درجة لون البشرة", [
                ["فاتح — 400", "light"], ["متوسط — 400", "medium"], ["داكن — 400", "dark"]
            ])
        "contacts":
            _button("الأصدقاء والطلبات الواردة", func():
                var e := ApiClient.fetch_friends()
                if e != OK: _message("تعذر تحميل قائمة الأصدقاء: " + str(e))
            , true)
            _button("قائمة المحظورين", func():
                var e := ApiClient.fetch_blocked_friends()
                if e != OK: _message("تعذر تحميل المحظورين: " + str(e))
            )
            _button("إضافة صديق", func():
                var f := _field("رقم حساب اللاعب")
                _button("إرسال طلب الصداقة", func():
                    if not f.text.is_valid_int() or int(f.text) <= 0:
                        _message("أدخل رقم حساب صحيحاً.")
                        return
                    var e := ApiClient.request_friend(int(f.text))
                    _message("تعذر الطلب: " + str(e) if e != OK else "أُرسل طلب الصداقة.")
                )
            )
            var load_error := ApiClient.fetch_friends()
            if load_error != OK: _message("تعذر تحميل الأصدقاء: " + str(load_error))
        "messages":
            var recipient := _field("رقم حساب المستلم")
            recipient.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            var body := _field("نص الرسالة")
            _button("إرسال رسالة هاتف خاصة", func():
                var e := ApiClient.send_phone_message(int(recipient.text), body.text)
                _message("تعذر إرسال الرسالة: " + str(e) if e != OK else "أُرسلت الرسالة الخاصة إلى الخادم.")
            , true)
            _button("تحميل صندوق الرسائل الخاصة", func():
                var e := ApiClient.fetch_phone_messages(false)
                if e != OK: _message("تعذر تحميل الرسائل: " + str(e))
            )
        "calls":
            var peer_id := _field("رقم حساب الصديق المقبول")
            peer_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            _button("إرسال طلب مكالمة خاصة", func():
                if not peer_id.text.is_valid_int() or int(peer_id.text) <= 0:
                    _message("أدخل رقم حساب صحيحاً.")
                    return
                var e := ApiClient.create_v86_phone_call(int(peer_id.text))
                _message("تعذر بدء المكالمة: " + str(e) if e != OK else "أُرسل طلب الاتصال إلى صديقك. مدة الرنين 45 ثانية.")
            , true)
            _button("تحديث المكالمات الواردة والصادرة", func():
                var e := ApiClient.fetch_v86_phone_calls()
                if e != OK: _message("تعذر تحميل سجل المكالمات: " + str(e))
            )
            _button("طلب خدمة طوارئ — يرسل موقعك الحالي", func():
                var e := ApiClient.create_dispatch_call("police", "طلب مساعدة من الهاتف", get_tree().get_first_node_in_group("player").global_position if get_tree().get_first_node_in_group("player") else Vector3.ZERO)
                _message("تعذر إرسال البلاغ: " + str(e) if e != OK else "تم إرسال نداء الطوارئ إلى غرفة العمليات.")
            )
        "emergency":
            _message("مركز الطوارئ الموحد: موقعك يؤخذ من آخر موضع محفوظ على الخادم، ولا يقبل الهاتف إحداثيات مزيفة.")
            var emergency_note := _field("وصف الحالة ومعلومات تساعد فرق الاستجابة")
            _button("إرسال نداء إسعاف EMS", func():
                var e := ApiClient.create_rp_emergency_incident("ems", "medical", emergency_note.text.strip_edges())
                _message("تعذر إرسال النداء: " + str(e) if e != OK else "أُرسل نداء الإسعاف إلى مركز العمليات.")
            , true)
            _button("إرسال بلاغ للشرطة", func():
                var e := ApiClient.create_rp_emergency_incident("police", "crime", emergency_note.text.strip_edges())
                _message("تعذر إرسال البلاغ: " + str(e) if e != OK else "أُرسل البلاغ إلى غرفة عمليات الشرطة.")
            , true)
            _button("طلب المساعدة الميكانيكية", func():
                var e := ApiClient.create_rp_emergency_incident("mechanic", "vehicle", emergency_note.text.strip_edges())
                _message("تعذر إرسال الطلب: " + str(e) if e != OK else "أُرسل طلب الميكانيكي.")
            , true)
            _button("طلب الحماية الأمنية", func():
                var e := ApiClient.create_rp_emergency_incident("security", "security", emergency_note.text.strip_edges())
                _message("تعذر إرسال الطلب: " + str(e) if e != OK else "أُرسل طلب الحماية.")
            , true)
            _message("لوحة الاستجابة الميدانية — جميع المراحل تُعتمد من الخادم وتُسجل في سجل البلاغ.")
            var service_field := _field("لوحة الموظف: police / ems / mechanic / security")
            _button("تحميل بلاغات خدمتي (للموظف المناوب)", func():
                var e := ApiClient.fetch_rp_emergency_incidents(service_field.text.strip_edges().to_lower())
                if e != OK: _message("تعذر تحميل البلاغات: " + str(e))
            , true)
            var incident_field := _field("رقم البلاغ")
            incident_field.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            _button("استلام البلاغ", func(): ApiClient.claim_rp_emergency_incident(int(incident_field.text)))
            _button("تسجيل الانطلاق إلى الموقع", func(): ApiClient.update_rp_emergency_incident(int(incident_field.text), "enroute"))
            _button("تسجيل الوصول إلى الموقع", func(): ApiClient.update_rp_emergency_incident(int(incident_field.text), "on_scene"))
            _button("إسعاف أولي للمريض", func(): ApiClient.treat_rp_emergency_patient(int(incident_field.text), "first_aid"))
            _button("تثبيت حالة فاقد الوعي", func(): ApiClient.treat_rp_emergency_patient(int(incident_field.text), "stabilize"))
            _button("إنعاش متقدم (رتبة إسعاف 4+)", func(): ApiClient.treat_rp_emergency_patient(int(incident_field.text), "revive"))
            var outcome_field := _field("نتيجة التدخل / تقرير الإغلاق")
            _button("إغلاق البلاغ بعد إتمام الخدمة", func(): ApiClient.update_rp_emergency_incident(int(incident_field.text), "resolved", outcome_field.text.strip_edges()))
            _button("إلغاء البلاغ المفتوح الذي أنشأته", func(): ApiClient.update_rp_emergency_incident(int(incident_field.text), "cancelled", "إلغاء من صاحب البلاغ"))
            _button("عرض سجل البلاغ والعلاج", func(): ApiClient.fetch_rp_emergency_history(int(incident_field.text)))
        "civic":
            _message("السجل المدني ومدرسة القيادة: السيارات تتطلب رخصة سارية تُكتسب بعد جولة عملية ونقاط قيادة. الدراجات النارية لا تتطلب رخصة سيارة. الحافلات والشاحنات مخصصة لورديات النقل ولا تُباع للمواطنين.")
            _button("عرض بطاقة المواطن والرخص والتسجيلات", func(): ApiClient.fetch_v28_civic_identity(), true)
            _button("فتح اختبار قواعد المرور — مراجعة اختيارية", func():
                var exam_error := ApiClient.fetch_v28_license_questions()
                if exam_error != OK: _message("تعذر تحميل أسئلة المراجعة: " + str(exam_error))
            )
            _button("التسجيل في مدرسة تعليم السياقة — 500$ من البنك", func():
                var e := ApiClient.enroll_driving_school()
                _message("تعذر التسجيل: " + str(e) if e != OK else "أُرسل طلب التسجيل إلى مدرسة القيادة.")
            , true)
            _button("عرض حالة الرخصة والحصة العملية", func():
                var e := ApiClient.fetch_driving_school_state()
                if e != OK: _message("تعذر تحميل حالة التدريب: " + str(e))
            )
            _button("بدء / استئناف الحصة العملية", func():
                var e := ApiClient.start_driving_school()
                _message("تعذر بدء الحصة: " + str(e) if e != OK else "جارٍ تجهيز سيارة التدريب.")
            , true)
            _button("تأكيد الوصول إلى نقطة التدريب التالية", func():
                var e := ApiClient.complete_driving_school_checkpoint()
                _message("تعذر تسجيل النقطة: " + str(e) if e != OK else "أُرسل طلب اعتماد نقطة التدريب إلى الخادم.")
            , true)
            _button("إلغاء الحصة العملية", func():
                var e := ApiClient.cancel_driving_school()
                _message("تعذر إلغاء الحصة: " + str(e) if e != OK else "أُرسل طلب إلغاء الحصة.")
            )
            _message("مركز تدريب الرماية المدنية: 8 محاولات على أهداف متتابعة. تحتاج إلى 6 إصابات و30 نقطة على الأقل لإصدار تصريح حمل السلاح لمدة سنة.")
            _button("عرض تصريح السلاح وحالة التدريب", func():
                var e := ApiClient.fetch_weapon_range_state()
                if e != OK: _message("تعذر تحميل حالة تصريح السلاح: " + str(e))
            )
            _button("التسجيل في دورة الرماية — 500$ من البنك", func():
                var e := ApiClient.enroll_weapon_range()
                _message("تعذر التسجيل: " + str(e) if e != OK else "أُرسل طلب التسجيل إلى مركز تدريب الرماية.")
            , true)
            _button("بدء / استئناف دورة الرماية", func():
                var e := ApiClient.start_weapon_range()
                _message("تعذر بدء الدورة: " + str(e) if e != OK else "تم تجهيز ميدان الأهداف. اتبع رقم الهدف التالي.")
            , true)
            _button("إطلاق محاولة تدريبية على الهدف التالي", func():
                var world := get_tree().get_first_node_in_group("world_expansion")
                if not is_instance_valid(world) or not world.has_method("fire_weapon_range_training_shot"):
                    _message("ميدان الرماية غير متاح حالياً.")
                    return
                world.call("set_weapon_range_training_active", true)
                var shot: Dictionary = world.call("fire_weapon_range_training_shot")
                if not bool(shot.get("ok", false)):
                    _message(str(shot.get("reason", "تعذر تنفيذ المحاولة.")))
                    return
                var ray_origin: Vector3 = shot.get("ray_origin", Vector3.ZERO)
                var ray_direction: Vector3 = shot.get("ray_direction", Vector3.ZERO)
                var e := ApiClient.submit_weapon_range_shot(ray_origin, ray_direction)
                if e != OK: _message("تعذر تسجيل المحاولة: " + str(e))
            , true)
            _button("إلغاء دورة الرماية الحالية", func():
                var e := ApiClient.cancel_weapon_range()
                _message("تعذر إلغاء الدورة: " + str(e) if e != OK else "أُرسل طلب إلغاء الدورة.")
            )
            var vehicle_id := _field("رقم مركبتك المسجلة في المرآب")
            vehicle_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            _button("تسجيل المركبة — 750 WCR / 30 يوماً", func():
                var e := ApiClient.register_v28_owned_vehicle(int(vehicle_id.text))
                _message("تعذر تسجيل المركبة: " + str(e) if e != OK else "أُرسل طلب التسجيل إلى الخادم.")
            , true)
            _button("فحص مروري للمركبة (للشرطة المناوبة رتبة 2+)", func():
                var e := ApiClient.fetch_v28_road_check(int(vehicle_id.text))
                _message("تعذر الفحص: " + str(e) if e != OK else "أُرسل طلب الفحص المروري إلى الخادم.")
            )
        "map":
            var map_card := PanelContainer.new()
            map_card.add_theme_stylebox_override("panel", _phone_panel_style(GOLD))
            _body.add_child(map_card)
            var map_description := Label.new()
            map_description.text = "افتح خريطة المدينة الحية لمشاهدة موقعك والطرق والمناطق الرئيسية."
            map_description.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
            map_description.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            map_description.add_theme_color_override("font_color", INK)
            map_card.add_child(map_description)
            _button("عرض خريطة المدينة", func():
                _root.visible = false
                map_requested.emit()
            , true)
        "bank":
            var account_card := PanelContainer.new()
            account_card.add_theme_stylebox_override("panel", _phone_panel_style(GOLD))
            _body.add_child(account_card)
            var account_label := Label.new()
            account_label.text = "رقم الحساب  %d     •     العملة  USD" % _current_account_id
            account_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
            account_label.add_theme_color_override("font_color", INK)
            account_card.add_child(account_label)
            var balances := HBoxContainer.new()
            balances.layout_direction = Control.LAYOUT_DIRECTION_RTL
            balances.add_theme_constant_override("separation", 10)
            _body.add_child(balances)
            _phone_bank_label = _add_wallet_amount(balances, "الرصيد البنكي", "—", GOLD)
            _phone_cash_label = _add_wallet_amount(balances, "النقد المحمول", "—", TEAL)
            var wallet_status := Label.new()
            wallet_status.name = "WalletDataStatus"
            wallet_status.text = "جارٍ مزامنة الأرصدة الآمنة من الخادم…"
            wallet_status.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
            wallet_status.add_theme_color_override("font_color", MUTED)
            _body.add_child(wallet_status)
            _button("تحديث أرصدة المحفظة", func():
                var e := ApiClient.fetch_v22_economy_account()
                if e != OK: _message("تعذر تحميل الأرصدة: " + str(e))
            , true)
            _button("تحديث سجل المعاملات", func():
                var e := ApiClient.fetch_v22_financial_ledger(10)
                if e != OK: _message("تعذر تحميل سجل المعاملات: " + str(e))
            )
            var ledger_title := Label.new()
            ledger_title.text = "آخر الحركات"
            ledger_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
            ledger_title.add_theme_font_size_override("font_size", 17)
            ledger_title.add_theme_color_override("font_color", GOLD)
            _body.add_child(ledger_title)
            _phone_ledger_box = VBoxContainer.new()
            _phone_ledger_box.name = "WalletLedger"
            _phone_ledger_box.add_theme_constant_override("separation", 7)
            _body.add_child(_phone_ledger_box)
            _render_phone_ledger([])
            var recipient := _field("رقم حساب المستلم")
            recipient.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            var amount := _field("قيمة التحويل (حد أقصى 50,000)")
            amount.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            var from_pocket := OptionButton.new()
            from_pocket.add_item("الخصم من البنك")
            from_pocket.set_item_metadata(0, "bank")
            from_pocket.add_item("الخصم من النقد المحمول")
            from_pocket.set_item_metadata(1, "cash")
            _body.add_child(from_pocket)
            var to_pocket := OptionButton.new()
            to_pocket.add_item("إيداع لدى المستلم في البنك")
            to_pocket.set_item_metadata(0, "bank")
            to_pocket.add_item("إيداع لدى المستلم كنقد")
            to_pocket.set_item_metadata(1, "cash")
            _body.add_child(to_pocket)
            var memo := _field("بيان التحويل (اختياري)")
            _button("تأكيد التحويل", func():
                if not recipient.text.is_valid_int() or int(recipient.text) <= 0:
                    _message("أدخل رقم حساب مستلماً صحيحاً.")
                    return
                if not amount.text.is_valid_int() or int(amount.text) <= 0 or int(amount.text) > 50000:
                    _message("قيمة التحويل يجب أن تكون بين 1 و50,000.")
                    return
                if int(recipient.text) == _current_account_id:
                    _message("لا يمكن التحويل إلى حسابك نفسه.")
                    return
                var key := "%d-%d" % [int(Time.get_unix_time_from_system()), randi()]
                var note := memo.text.strip_edges()
                if note.is_empty(): note = "تحويل عبر هاتف Wise"
                var e := ApiClient.transfer_v22_money(int(recipient.text), int(amount.text), key,
                    str(from_pocket.get_item_metadata(from_pocket.selected)),
                    str(to_pocket.get_item_metadata(to_pocket.selected)), note)
                _message("تعذر بدء التحويل: " + str(e) if e != OK else "جارٍ التحقق من التحويل لدى الخادم…")
            , true)
            var transfer_note := Label.new()
            transfer_note.text = "لن يُخصم المبلغ إلا بعد اعتماد التحويل من الخادم. الحد الأعلى للعملية 50,000 USD."
            transfer_note.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
            transfer_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            transfer_note.add_theme_font_size_override("font_size", 12)
            transfer_note.add_theme_color_override("font_color", MUTED)
            _body.add_child(transfer_note)
            var refresh_error := ApiClient.fetch_v22_economy_account()
            if refresh_error != OK: _message("تعذر تحميل الأرصدة: " + str(refresh_error))
        "jobs":
            _button("تحميل الوظائف المتاحة", func(): ApiClient.fetch_jobs(), true)
            _button("استلام الحافلة من المحطة أو الشاحنة من مستودع الميناء — بعد بدء الوردية", func():
                var e := ApiClient.dispatch_job_fleet_vehicle()
                _message("تعذر استلام مركبة المهمة: " + str(e) if e != OK else "جارٍ التحقق من ورديتك وتجهيز مركبة النقل.")
            )
        "factions":
            _button("عرض الرتب والصلاحيات والزي والراتب", func(): ApiClient.fetch_v23_faction_overview(), true)
            _button("عرض كتالوج الفصائل والوحدات", func(): ApiClient.fetch_v23_faction_catalog())
            _button("التقديم للشرطة — عقد وتدريب ومقابلة", func(): _open_faction_recruitment("police"))
            _button("التقديم للجيش — عقد وتدريب ومقابلة", func(): _open_faction_recruitment("army"))
            _button("التقديم للحرس الجمهوري — عقد وتدريب ومقابلة", func(): _open_faction_recruitment("republican_guard"))
            _button("التقديم للإسعاف — عقد وتدريب ومقابلة", func(): _open_faction_recruitment("ems"))
            _button("SWAT: تأهيل وحدة الشرطة الخاصة", func(): ApiClient.fetch_v23_training_exam("swat_qualification"))
            _button("دورات الشرطة الأساسية والمرور والتحقيق", func():
                var e := ApiClient.fetch_v23_training_exam("police_basic")
                if e == OK: _message("اختر الإجابات في نموذج الاختبار الذي سيظهر بعد تحميل الدورة.")
            )
            _button("دورة الجيش الأساسية والإمداد", func(): ApiClient.fetch_v23_training_exam("army_basic"))
            _button("دورات الحرس: الحراسة والموكب", func(): ApiClient.fetch_v23_training_exam("guard_security"))
            _button("دورات الإسعاف والإنعاش", func(): ApiClient.fetch_v23_training_exam("ems_first_aid"))
            _button("بدء/إنهاء الدوام وتسجيل الحضور", func(): ApiClient.toggle_faction_duty())
            _button("مستودع عتاد الشرطة/الجيش/الحرس — حسب الرتبة والدوام", func():
                var armory_error := ApiClient.fetch_v68_faction_armory()
                if armory_error != OK: _message("تعذر فتح مستودع العتاد: " + str(armory_error))
            )
            var payroll_note := Label.new()
            payroll_note.text = "الراتب وXP يُصرفان تلقائياً كل 30 دقيقة أثناء الدوام"
            payroll_note.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
            payroll_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            payroll_note.add_theme_color_override("font_color", GOLD)
            _body.add_child(payroll_note)
            _button("عرض سجل الحضور والمهام", func(): ApiClient.fetch_v23_faction_records())
            _button("لوحة المتدربين والمقابلات — قيادة الفصيل", _open_faction_recruitment_board)
            _button("الشرطة: تفتيش لاعب", func(): _submit_faction_action("search"))
            _button("الشرطة: تكبيل لاعب", func(): _submit_faction_action("cuff"))
            _button("الشرطة: فك تكبيل لاعب", func(): _submit_faction_action("uncuff"))
            _button("الشرطة: توقيف لاعب", func(): _submit_faction_action("detain"))
            _button("الشرطة: تسجيل نقل موقوف", func(): _submit_faction_action("transport"))
            _button("الشرطة: فتح مطاردة", func(): _submit_faction_action("chase"))
            _button("الشرطة: إنشاء حاجز", func(): _submit_faction_action("barrier"))
            _button("الشرطة: تسجيل نقطة تفتيش", func(): _submit_faction_action("checkpoint"))
            _button("الشرطة: استجواب", func(): _submit_faction_action("interrogate"))
            _button("الشرطة: تحقيق", func(): _submit_faction_action("investigate"))
            _button("الشرطة: تسجيل دليل", func(): _submit_faction_action("evidence"))
            var fine_target := _field("رقم حساب المخالف — يتطلب وحدة المرور")
            var fine_reason := _field("سبب المخالفة الموثق")
            var fine_amount := _field("قيمة المخالفة")
            fine_amount.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            _button("الشرطة: إصدار مخالفة مرورية", func():
                var e := ApiClient.issue_v23_police_fine(int(fine_target.text), fine_reason.text.strip_edges(), int(fine_amount.text))
                if e != OK: _message("تعذر إصدار المخالفة: " + str(e))
            , true)
            _button("SWAT: نشر الوحدة", func(): _submit_faction_action("swat_deploy"))
            _button("الجيش: دخول القاعدة والمستودع", func(): ApiClient.fetch_v23_army_base_access())
            _button("الجيش: عرض المستودع", func(): ApiClient.fetch_v23_armory())
            _button("الجيش: بدء مهمة حماية القاعدة", func(): ApiClient.create_v23_army_mission("base_security", "مهمة RP داخل القاعدة العسكرية"))
            _button("الحرس: عرض المقر والطوابق والغرف", func(): ApiClient.fetch_v23_guard_headquarters())
            _button("الحرس: تكليف مرافقة رسمية", func(): ApiClient.create_v23_guard_mission("convoy", 0, "مرافقة RP مصرح بها"))
            _button("الإسعاف: عرض المستشفى وغرف العلاج", func(): ApiClient.fetch_v23_hospital_facilities())
            var patient_id := _field("رقم حساب المريض / اللاعب")
            var symptoms := _field("أعراض أو تفاصيل الحالة")
            _button("الإسعاف: استقبال وفرز مريض", func(): ApiClient.create_v23_ems_intake(int(patient_id.text), symptoms.text, "routine"))
            _button("الإسعاف: علاج أولي", func(): ApiClient.treat_v23_ems_patient(int(patient_id.text), symptoms.text))
            _button("الإسعاف: إنعاش مصاب مؤهل", func(): ApiClient.revive_v23_ems_patient(int(patient_id.text), symptoms.text))
            _button("الإسعاف: نقل إلى المستشفى", func(): ApiClient.transport_v23_ems_patient(int(patient_id.text), "نقل RP إلى المستشفى المركزي"))
            _button("عرض مرآب الفصيل", func(): ApiClient.fetch_faction_vehicle_garage())
            var faction_vehicle := _field("معرّف مركبة فصيل مسموحة")
            _button("استلام مركبة فصيل", func(): ApiClient.dispatch_faction_vehicle(faction_vehicle.text.strip_edges()))
            var faction_site := _field("معرّف الفصيل للمقر: police / army / republican_guard / ems")
            _button("V27: عرض كتالوج جميع الفصائل والرتب", func(): ApiClient.fetch_v27_faction_catalog())
            _button("V27: عرض مقار الفصائل والغرف", func(): ApiClient.fetch_v27_faction_facilities())
            _button("V27: فتح إدارة أعضاء الفصيل", func(): ApiClient.fetch_v27_faction_roster(), true)
            var command_target := _field("رقم حساب العضو لإدارة رتبته أو وحدته")
            var command_rank := _field("الرتبة الجديدة (رقم)")
            command_rank.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            _button("V27: ترقية/تخفيض عضو (للقائد المخوّل)", func(): ApiClient.set_v27_faction_member_rank(int(command_target.text), int(command_rank.text)))
            var command_unit := _field("الوحدة الجديدة مثل patrol أو swat أو logistics")
            _button("V27: تعيين عضو إلى وحدة (للقائد المخوّل)", func(): ApiClient.set_v27_faction_member_unit(int(command_target.text), command_unit.text.strip_edges()))
            _button("V27: فحص صلاحيات غرف مقرك", func(): ApiClient.fetch_v27_faction_facility(faction_site.text.strip_edges().to_lower()))
            _button("V27: عرض أسطول مركبات فصيلك وشروطه", func(): ApiClient.fetch_v27_faction_fleet())
            var v27_vehicle := _field("معرّف مركبة الأسطول مثل police_sedan أو swat_van")
            _button("V27: استلام مركبة الفصيل مع التحقق", func(): ApiClient.checkout_v27_faction_vehicle(v27_vehicle.text.strip_edges()))
            _button("V27: إعادة مركبة الفصيل", func(): ApiClient.return_v27_faction_vehicle())
            _button("V27: عرض قائمة حركات الفصائل المطلوبة", func(): ApiClient.fetch_v27_faction_animation_catalog())
        "properties": _service_button("شراء شقة البداية من البنك", func(): ApiClient.buy_property("studio_01"))
        "vehicles": _service_button("تحميل المرآب", func(): ApiClient.fetch_my_vehicles())
        "market":
            var item_id := _field("معرّف الغرض المراد عرضه")
            var quantity := _field("الكمية")
            var price := _field("السعر للوحدة")
            quantity.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            price.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
            _button("تحميل سوق اللاعبين", func():
                var e := ApiClient.fetch_player_trades()
                if e != OK: _message("تعذر تحميل السوق: " + str(e))
            )
            _button("إنشاء عرض بيع في السوق", func():
                var e := ApiClient.create_player_trade(item_id.text.strip_edges(), int(quantity.text), int(price.text))
                _message("تعذر إنشاء العرض: " + str(e) if e != OK else "أُرسل عرض البيع إلى السوق الخادمي.")
            , true)
        "auctions": _service_button("تحميل المزادات", func(): ApiClient.fetch_auctions())
        "reports":
            var target := _field("رقم حساب اللاعب المُبلّغ عنه")
            var description := _field("تفاصيل البلاغ")
            _button("إرسال البلاغ", func():
                var e := ApiClient.submit_player_report(int(target.text), "player_report", description.text)
                _message("تعذر إرسال البلاغ: " + str(e) if e != OK else "أُرسل البلاغ للمراجعة.")
            , true)
        "settings":
            _root.visible = false
            control_settings_requested.emit()
        "notifications": _service_button("تحميل الرسائل والتنبيهات غير المقروءة", func(): ApiClient.fetch_phone_messages(true))
    _status_line()
    _button("رجوع إلى تطبيقات الهاتف", func(): _show_phone())

func _service_button(label: String, action: Callable) -> void:
    _button(label, func():
        var e: Error = action.call()
        _message("تعذر تنفيذ الطلب: " + str(e) if e != OK else "أُرسل الطلب إلى الخادم.")
    , true)
    return

func _submit_faction_action(action: String) -> void:
    var target := _field("رقم حساب اللاعب المستهدف — اتركه فارغاً لنقطة/حاجز")
    var details := _field("سبب الإجراء / رقم الواقعة")
    _button("تأكيد إجراء الفصيل: " + action, func():
        var e := ApiClient.perform_v23_police_action(action, int(target.text), details.text.strip_edges())
        if e != OK: _message("تعذر إرسال الإجراء: " + str(e))
    , true)

func _show_v23_training_exam(payload: Dictionary) -> void:
    _clear()
    _title(str(payload.get("title", "اختبار الفصيل")), "أجب عن الأسئلة. يتحقق الخادم من الإجابات ويقرر النجاح والاعتماد.")
    _active_training_course = str(payload.get("course_id", ""))
    _training_controls.clear()
    for question in payload.get("questions", []):
        var prompt := Label.new()
        prompt.text = str(question.get("prompt", ""))
        prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        prompt.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        prompt.add_theme_color_override("font_color", INK)
        _body.add_child(prompt)
        var select := OptionButton.new()
        select.custom_minimum_size.y = 44
        for option in question.get("options", []): select.add_item(str(option))
        _body.add_child(select)
        _training_controls.append(select)
    _button("إرسال الاختبار إلى الخادم", func():
        var answers := {}
        for index in range(_training_controls.size()): answers[str(index + 1)] = _training_controls[index].selected
        var e := ApiClient.submit_v23_training_exam(_active_training_course, answers)
        if e != OK: _message("تعذر إرسال الاختبار: " + str(e))
    , true)
    _button("العودة إلى الهاتف", func(): _open_phone_app("factions"))

func _show_v27_faction_roster(payload: Dictionary) -> void:
    _clear()
    var faction_id := str(payload.get("faction_id", "unknown"))
    _title("إدارة أعضاء الفصيل", "القائمة الحقيقية المحمّلة من الخادم — لا تظهر إلا عضوية فصيلك.")
    var members: Array = payload.get("members", [])
    var summary := Label.new()
    summary.text = "الفصيل: %s  |  عدد الأعضاء: %d" % [faction_id, members.size()]
    summary.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    summary.add_theme_color_override("font_color", GOLD)
    _body.add_child(summary)
    for member_value in members:
        if not member_value is Dictionary:
            continue
        var member: Dictionary = member_value
        var account_id := int(member.get("account_id", 0))
        var row := PanelContainer.new()
        var style := StyleBoxFlat.new()
        style.bg_color = PANEL
        style.set_corner_radius_all(12)
        style.content_margin_left = 12
        style.content_margin_right = 12
        style.content_margin_top = 10
        style.content_margin_bottom = 10
        row.add_theme_stylebox_override("panel", style)
        _body.add_child(row)
        var column := VBoxContainer.new()
        row.add_child(column)
        var heading := Label.new()
        heading.text = "عضو #%d  |  الرتبة %d  |  الوحدة %s  |  %s" % [account_id, int(member.get("rank", 1)), str(member.get("unit_id", "general")), "في الدوام" if bool(member.get("on_duty", false)) else "خارج الدوام"]
        heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        heading.add_theme_color_override("font_color", INK)
        column.add_child(heading)
        var rank_input := LineEdit.new()
        rank_input.placeholder_text = "الرتبة الجديدة (رقم)"
        rank_input.text = str(member.get("rank", 1))
        rank_input.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
        column.add_child(rank_input)
        var unit_input := LineEdit.new()
        unit_input.placeholder_text = "الوحدة الجديدة مثل patrol أو swat"
        unit_input.text = str(member.get("unit_id", "general"))
        column.add_child(unit_input)
        var reason_input := LineEdit.new()
        reason_input.placeholder_text = "سبب الفصل (5 أحرف على الأقل)"
        column.add_child(reason_input)
        var promote := Button.new()
        promote.text = "حفظ الرتبة"
        promote.custom_minimum_size.y = 42
        promote.pressed.connect(func():
            var new_rank := int(rank_input.text)
            var e := ApiClient.set_v27_faction_member_rank(account_id, new_rank)
            _message("تم إرسال طلب تعديل الرتبة." if e == OK else "تعذر إرسال تعديل الرتبة: " + str(e))
        )
        column.add_child(promote)
        var unit := Button.new()
        unit.text = "حفظ الوحدة"
        unit.custom_minimum_size.y = 42
        unit.pressed.connect(func():
            var e := ApiClient.set_v27_faction_member_unit(account_id, unit_input.text.strip_edges())
            _message("تم إرسال طلب تغيير الوحدة." if e == OK else "تعذر تغيير الوحدة: " + str(e))
        )
        column.add_child(unit)
        var dismiss := Button.new()
        dismiss.text = "فصل العضو"
        dismiss.custom_minimum_size.y = 42
        dismiss.pressed.connect(func():
            var reason := reason_input.text.strip_edges()
            if reason.length() < 5:
                _message("اكتب سبباً واضحاً للفصل (5 أحرف على الأقل).")
                return
            var e := ApiClient.dismiss_v27_faction_member(account_id, reason)
            _message("أُرسل قرار الفصل إلى الخادم للتحقق من الدوام والعهدة والصلاحيات." if e == OK else "تعذر إرسال قرار الفصل: " + str(e))
        )
        column.add_child(dismiss)
    _button("تحديث قائمة الأعضاء", func(): ApiClient.fetch_v27_faction_roster(), true)
    _button("العودة إلى الهاتف", func(): _open_phone_app("factions"))
    _status_line()

func _show_v28_license_exam(payload: Dictionary) -> void:
    _clear()
    _title("اختبار رخصة القيادة", "أجب عن الأسئلة الخمسة. النجاح من 4 إجابات صحيحة.")
    var application_id := _field("رقم طلب الرخصة")
    application_id.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_NUMBER
    var selectors: Array[OptionButton] = []
    for question in payload.get("questions", []):
        var heading := Label.new()
        heading.text = str(question.get("id", "")) + " — " + str(question.get("question", ""))
        heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        heading.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        heading.add_theme_color_override("font_color", INK)
        _body.add_child(heading)
        var selector := OptionButton.new()
        selector.custom_minimum_size.y = 44
        selector.add_item("اختر الإجابة")
        selector.set_item_id(0, -1)
        var options: Array = question.get("options", [])
        for i in range(options.size()):
            selector.add_item(str(options[i]), i)
        selector.select(0)
        _body.add_child(selector)
        selectors.append(selector)
    _button("إرسال الإجابات للتصحيح", func():
        var values: Array[int] = []
        for selector in selectors:
            var selected := selector.get_selected_id()
            if selected < 0:
                _message("أكمل الإجابة عن جميع الأسئلة أولاً.")
                return
            values.append(selected)
        var e := ApiClient.submit_v28_license_exam(int(application_id.text), values)
        _message("تعذر إرسال الاختبار: " + str(e) if e != OK else "أُرسلت الإجابات إلى الخادم للتصحيح.")
    , true)
    _button("العودة إلى تطبيق الهوية والتراخيص", func(): _open_phone_app("civic"))

func _render_friend_list(payload: Dictionary) -> void:
    _clear()
    _phone_header("الأصدقاء", "الأصدقاء المقبولون والطلبات الواردة • بيانات مباشرة من الخادم")
    var rows: Array = payload.get("items", payload.get("friends", []))
    var friend_count := 0
    var request_count := 0
    var request_heading_added := false
    var friend_heading_added := false
    for raw in rows:
        if not raw is Dictionary: continue
        var row: Dictionary = raw
        var status := str(row.get("status", ""))
        var incoming := bool(row.get("incoming", false))
        if status == "pending":
            if incoming:
                request_count += 1
                if not request_heading_added:
                    var request_heading := Label.new()
                    request_heading.text = "طلبات الصداقة المعلّقة"
                    request_heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
                    request_heading.add_theme_font_size_override("font_size", 16)
                    request_heading.add_theme_color_override("font_color", GOLD)
                    _body.add_child(request_heading)
                    request_heading_added = true
                var request_card := PanelContainer.new()
                request_card.add_theme_stylebox_override("panel", _phone_panel_style(GOLD))
                _body.add_child(request_card)
                var request_stack := VBoxContainer.new()
                request_stack.add_theme_constant_override("separation", 6)
                request_card.add_child(request_stack)
                var request_name := Label.new()
                request_name.text = str(row.get("display_name", "لاعب"))
                request_name.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
                request_name.add_theme_color_override("font_color", INK)
                request_stack.add_child(request_name)
                var actions := HBoxContainer.new()
                actions.layout_direction = Control.LAYOUT_DIRECTION_RTL
                request_stack.add_child(actions)
                var accept := Button.new()
                accept.text = "قبول"
                accept.pressed.connect(func():
                    var e := ApiClient.review_friend_request(int(row.get("id", 0)), true)
                    if e != OK: _message("تعذر قبول الطلب: " + str(e))
                )
                actions.add_child(accept)
                var reject := Button.new()
                reject.text = "رفض / إزالة"
                reject.pressed.connect(func():
                    var e := ApiClient.remove_friend(int(row.get("id", 0)))
                    if e != OK: _message("تعذر إزالة الطلب: " + str(e))
                )
                actions.add_child(reject)
            continue
        if status != "accepted": continue
        friend_count += 1
        if not friend_heading_added:
            var friend_heading := Label.new()
            friend_heading.text = "قائمة الأصدقاء"
            friend_heading.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
            friend_heading.add_theme_font_size_override("font_size", 16)
            friend_heading.add_theme_color_override("font_color", GOLD)
            _body.add_child(friend_heading)
            friend_heading_added = true
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _phone_panel_style(TEAL))
        _body.add_child(card)
        var stack := VBoxContainer.new()
        stack.add_theme_constant_override("separation", 5)
        card.add_child(stack)
        var top := HBoxContainer.new()
        top.layout_direction = Control.LAYOUT_DIRECTION_RTL
        stack.add_child(top)
        var identity := VBoxContainer.new()
        identity.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        top.add_child(identity)
        var name_line := HBoxContainer.new()
        name_line.layout_direction = Control.LAYOUT_DIRECTION_RTL
        name_line.add_theme_constant_override("separation", 7)
        identity.add_child(name_line)
        var online_dot := Label.new()
        var is_online := bool(row.get("online", false))
        online_dot.text = "●" if is_online else "○"
        online_dot.add_theme_font_size_override("font_size", 13)
        online_dot.add_theme_color_override("font_color", Color("#42D879") if is_online else MUTED)
        name_line.add_child(online_dot)
        var name_label := Label.new()
        name_label.text = str(row.get("display_name", "لاعب"))
        name_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        name_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        name_label.add_theme_font_size_override("font_size", 17)
        name_label.add_theme_color_override("font_color", INK)
        name_line.add_child(name_label)
        var faction_label := Label.new()
        var gang_name := str(row.get("gang_name", ""))
        faction_label.text = "(" + (gang_name if not gang_name.is_empty() else str(row.get("faction_name", "مدني"))) + ")"
        faction_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        faction_label.add_theme_font_size_override("font_size", 13)
        faction_label.add_theme_color_override("font_color", Color("#F59E0B") if not gang_name.is_empty() else Color(str(row.get("faction_color", "#FFFFFF"))))
        identity.add_child(faction_label)
        var actions := HBoxContainer.new()
        actions.layout_direction = Control.LAYOUT_DIRECTION_LTR
        stack.add_child(actions)
        var message_button := Button.new()
        message_button.text = "✉ رسائل"
        message_button.pressed.connect(func():
            _open_friend_message(int(row.get("account_id", 0)), str(row.get("display_name", "صديق")))
        )
        actions.add_child(message_button)
        var call_button := Button.new()
        call_button.text = "☎ اتصال"
        call_button.disabled = not is_online
        call_button.pressed.connect(func():
            var call_error := ApiClient.create_v86_phone_call(int(row.get("account_id", 0)))
            _message("تعذر بدء المكالمة: " + str(call_error) if call_error != OK else "أُرسل طلب الاتصال إلى " + str(row.get("display_name", "صديق")) + ".")
        )
        actions.add_child(call_button)
        var remove_button := Button.new()
        remove_button.text = "إزالة"
        remove_button.pressed.connect(func():
            var e := ApiClient.remove_friend(int(row.get("id", 0)))
            if e != OK: _message("تعذر إزالة الصديق: " + str(e))
        )
        actions.add_child(remove_button)
        var block_button := Button.new()
        block_button.text = "حظر"
        block_button.pressed.connect(func():
            var e := ApiClient.block_friend(int(row.get("account_id", 0)))
            if e != OK: _message("تعذر حظر اللاعب: " + str(e))
        )
        actions.add_child(block_button)
    var summary := Label.new()
    summary.text = "%d صديقاً  •  %d طلباً وارداً" % [friend_count, request_count]
    summary.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    summary.add_theme_color_override("font_color", MUTED)
    _body.add_child(summary)
    _button("تحديث القائمة", func(): ApiClient.fetch_friends(), true)
    _button("عرض المحظورين", func(): ApiClient.fetch_blocked_friends())
    _button("العودة إلى الهاتف", func(): _open_phone_app("contacts"))


func _render_v86_phone_calls(payload: Dictionary) -> void:
    _clear()
    _phone_header("مكالمات الأصدقاء", "طلبات الاتصال الخاصة • إشارات موثوقة من خادم الشخصية")
    var calls: Array = payload.get("calls", [])
    if calls.is_empty():
        var empty := Label.new()
        empty.text = "لا توجد مكالمات حديثة أو طلبات واردة."
        empty.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
        empty.add_theme_color_override("font_color", MUTED)
        _body.add_child(empty)
    for raw in calls:
        if not raw is Dictionary: continue
        var call: Dictionary = raw
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _phone_panel_style(GOLD if str(call.get("direction", "")) == "incoming" else TEAL))
        _body.add_child(card)
        var stack := VBoxContainer.new()
        card.add_child(stack)
        var label := Label.new()
        var direction := "واردة" if str(call.get("direction", "")) == "incoming" else "صادرة"
        var peer_id := int(call.get("peer_account_id", 0))
        var peer_name := str(call.get("peer_display_name", "")).strip_edges()
        if peer_name.is_empty():
            peer_name = "لاعب #%d" % peer_id
        var status_labels := {
            "ringing": "يرن الآن", "accepted": "تم القبول",
            "declined": "مرفوضة", "missed": "لم يُرد عليها",
            "ended": "انتهت", "cancelled": "أُلغيت"
        }
        var status_text := str(status_labels.get(str(call.get("status", "")), "غير معروفة"))
        label.text = "مكالمة %s: %s • %s" % [direction, peer_name, status_text]
        label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        stack.add_child(label)
        var actions := HBoxContainer.new()
        actions.layout_direction = Control.LAYOUT_DIRECTION_RTL
        stack.add_child(actions)
        var call_id := int(call.get("call_id", 0))
        var status := str(call.get("status", ""))
        if status == "ringing" and direction == "واردة":
            var accept := Button.new()
            accept.text = "قبول"
            accept.pressed.connect(func(): ApiClient.decide_v86_phone_call(call_id, "accept"))
            actions.add_child(accept)
            var decline := Button.new()
            decline.text = "رفض"
            decline.pressed.connect(func(): ApiClient.decide_v86_phone_call(call_id, "decline"))
            actions.add_child(decline)
        elif status in ["ringing", "accepted"]:
            var end_button := Button.new()
            end_button.text = "إنهاء"
            end_button.pressed.connect(func(): ApiClient.end_v86_phone_call(call_id))
            actions.add_child(end_button)
        if status == "accepted":
            var audio_connected := VoiceInterviewSystem.phone_call_connected and VoiceInterviewSystem.phone_call_id == call_id
            if not audio_connected:
                var audio_button := Button.new()
                audio_button.text = "الاتصال بالصوت الخاص"
                audio_button.pressed.connect(func():
                    var token_error := ApiClient.fetch_v86_phone_call_audio_token(call_id)
                    if token_error != OK: _message("تعذر طلب غرفة الصوت: " + str(token_error))
                    else: _message("جارٍ تجهيز اتصال الصوت الخاص...")
                )
                actions.add_child(audio_button)
            else:
                var audio_state := Label.new()
                audio_state.text = "الصوت الخاص متصل"
                audio_state.add_theme_color_override("font_color", TEAL)
                stack.add_child(audio_state)
                if VoiceInterviewSystem.phone_call_microphone_enabled:
                    var mute_button := Button.new()
                    mute_button.text = "كتم ميكروفون المكالمة"
                    mute_button.pressed.connect(func(): VoiceInterviewSystem.set_phone_call_microphone(false))
                    actions.add_child(mute_button)
                else:
                    var mic_button := Button.new()
                    mic_button.text = "فتح ميكروفون المكالمة"
                    mic_button.pressed.connect(func(): VoiceInterviewSystem.set_phone_call_microphone(true))
                    actions.add_child(mic_button)
            var audio_note := Label.new()
            audio_note.text = "الصوت الخاص مستقل عن صوت المدينة واللاسلكي؛ الميكروفون مكتوم افتراضياً."
            audio_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
            audio_note.add_theme_color_override("font_color", GOLD)
            stack.add_child(audio_note)
    _button("تحديث المكالمات", func(): ApiClient.fetch_v86_phone_calls(), true)
    _button("العودة إلى الهاتف", func(): _show_phone())


func _render_blocked_friend_list(payload: Variant) -> void:
    _clear()
    _phone_header("المحظورون", "إدارة الحسابات المحظورة")
    var rows: Array = []
    if payload is Array:
        rows = payload
    elif payload is Dictionary:
        var items: Variant = payload.get("items", [])
        if items is Array:
            rows = items
    if rows.is_empty():
        var empty := Label.new()
        empty.text = "قائمة الحظر فارغة."
        empty.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
        empty.add_theme_color_override("font_color", MUTED)
        _body.add_child(empty)
    for raw in rows:
        if not raw is Dictionary: continue
        var row: Dictionary = raw
        var card := PanelContainer.new()
        card.add_theme_stylebox_override("panel", _phone_panel_style(Color("#D97757")))
        _body.add_child(card)
        var line := HBoxContainer.new()
        line.layout_direction = Control.LAYOUT_DIRECTION_RTL
        card.add_child(line)
        var label := Label.new()
        label.text = str(row.get("display_name", "لاعب محظور"))
        label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        label.add_theme_color_override("font_color", INK)
        line.add_child(label)
        var unblock := Button.new()
        unblock.text = "إلغاء الحظر"
        unblock.pressed.connect(func():
            var e := ApiClient.unblock_friend(int(row.get("account_id", 0)))
            if e != OK: _message("تعذر إلغاء الحظر: " + str(e))
        )
        line.add_child(unblock)
    _button("تحديث المحظورين", func(): ApiClient.fetch_blocked_friends(), true)
    _button("العودة إلى الأصدقاء", func(): ApiClient.fetch_friends())


func _open_friend_message(account_id: int, display_name: String) -> void:
    if account_id <= 0: return
    _clear()
    _phone_header("محادثة مع " + display_name, "رسائل خاصة بين الأصدقاء المقبولين")
    var body := _field("اكتب رسالتك")
    _button("إرسال الرسالة", func():
        var e := ApiClient.send_phone_message(account_id, body.text.strip_edges())
        _message("تعذر إرسال الرسالة: " + str(e) if e != OK else "أُرسلت الرسالة الخاصة.")
    , true)
    _button("العودة إلى الأصدقاء", func(): ApiClient.fetch_friends())


func _add_appearance_service_control(service_type: String, title_text: String, choices: Array) -> void:
    var panel := PanelContainer.new()
    panel.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    panel.add_theme_stylebox_override("panel", _phone_panel_style(GOLD))
    _body.add_child(panel)
    var stack := VBoxContainer.new()
    stack.add_theme_constant_override("separation", 8)
    panel.add_child(stack)
    var title := Label.new()
    title.text = title_text
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    title.add_theme_color_override("font_color", INK)
    stack.add_child(title)
    var select := OptionButton.new()
    select.custom_minimum_size.y = 44
    var selected_index := 0
    var current_value := str(_active_character_appearance.get(service_type, ""))
    for entry in choices:
        select.add_item(str(entry[0]))
        select.set_item_metadata(select.item_count - 1, str(entry[1]))
        if str(entry[1]) == current_value:
            selected_index = select.item_count - 1
    select.select(selected_index)
    stack.add_child(select)
    var action := Button.new()
    action.text = "تأكيد الخدمة والدفع من المحفظة"
    action.custom_minimum_size.y = 48
    action.add_theme_stylebox_override("normal", _phone_panel_style(GOLD))
    action.add_theme_color_override("font_color", INK)
    action.pressed.connect(func():
        var selected := str(select.get_item_metadata(select.selected))
        var request_error := ApiClient.purchase_appearance_service(service_type, selected)
        if request_error != OK:
            _message("تعذر طلب الخدمة: " + str(request_error))
    )
    stack.add_child(action)


func _render_character_wardrobe(payload: Dictionary) -> void:
    var catalog: Array = payload.get("catalog", [])
    var owned_rows: Array = payload.get("items", [])
    var owned := {}
    for raw in owned_rows:
        if raw is Dictionary:
            owned[str(raw.get("item_id", ""))] = true
    var appearance: Dictionary = payload.get("appearance", {})
    var current_outfit: Dictionary = appearance.get("outfit", {})
    var slot_labels := {"top":"ملابس علوية", "bottom":"ملابس سفلية", "shoes":"أحذية",
                        "hat":"قبعات", "accessory":"إكسسوارات"}
    if catalog.is_empty():
        _message("كتالوج الملابس غير متاح حالياً.")
        return
    var summary := Label.new()
    summary.text = "قطعك المملوكة: %d  •  الأسعار بعملة المدينة" % owned.size()
    summary.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    summary.add_theme_color_override("font_color", MUTED)
    _body.add_child(summary)
    for raw_item in catalog:
        if not raw_item is Dictionary:
            continue
        var item: Dictionary = raw_item
        var item_id := str(item.get("id", ""))
        var item_name := str(item.get("name", item_id))
        var slot := str(item.get("slot", ""))
        var price := int(item.get("price", 0))
        var is_owned := bool(owned.get(item_id, false))
        var card := PanelContainer.new()
        card.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        card.add_theme_stylebox_override("panel", _phone_panel_style(GOLD if is_owned else TEAL))
        _body.add_child(card)
        var row := HBoxContainer.new()
        row.layout_direction = Control.LAYOUT_DIRECTION_RTL
        row.add_theme_constant_override("separation", 10)
        card.add_child(row)
        var details := VBoxContainer.new()
        details.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        details.add_theme_constant_override("separation", 3)
        row.add_child(details)
        var title := Label.new()
        title.text = item_name
        title.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        title.add_theme_color_override("font_color", INK)
        details.add_child(title)
        var meta := Label.new()
        var visual_note := "تنويع لون/خامة" if str(item.get("visual_type", "mesh")) == "material_variant" else "نموذج ثلاثي الأبعاد"
        meta.text = "%s  •  %s  •  %s" % [str(slot_labels.get(slot, slot)), visual_note, "مملوكة" if is_owned else ("مجانية" if price == 0 else _format_currency(price))]
        meta.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        meta.add_theme_font_size_override("font_size", 12)
        meta.add_theme_color_override("font_color", GOLD if is_owned else MUTED)
        details.add_child(meta)
        var action := Button.new()
        action.custom_minimum_size = Vector2(92, 44)
        action.add_theme_stylebox_override("normal", _phone_panel_style(GOLD if is_owned else TEAL))
        action.add_theme_color_override("font_color", INK)
        if is_owned:
            action.text = "تجهيز"
            var equipped := str(current_outfit.get(slot, ""))
            action.disabled = equipped == item_id
            action.pressed.connect(func():
                var next_appearance := appearance.duplicate(true)
                var next_outfit: Dictionary = next_appearance.get("outfit", {}).duplicate(true)
                next_outfit[slot] = item_id
                next_appearance["outfit"] = next_outfit
                var save_error := ApiClient.save_wardrobe_appearance(
                    str(next_appearance.get("gender", "male")),
                    str(next_appearance.get("skin_tone", "medium")),
                    str(next_appearance.get("hair_style", "short")),
                    str(next_appearance.get("hair_color", "black")),
                    next_outfit
                )
                if save_error != OK:
                    _message("تعذر تجهيز القطعة: " + str(save_error))
            )
        else:
            action.text = "شراء"
            action.disabled = price <= 0
            action.pressed.connect(func():
                var buy_error := ApiClient.buy_character_wardrobe_item(item_id)
                if buy_error != OK:
                    _message("تعذر شراء القطعة: " + str(buy_error))
            )
        row.add_child(action)


func _on_request_finished(operation: String, success: bool, payload: Dictionary) -> void:
    _loading_active = false
    _loading_overlay.visible = false
    if operation == "health_check":
        if _server_note != null and is_instance_valid(_server_note):
            if success and str(payload.get("status", "")) == "ready":
                _server_note.text = "الخادم جاهز وقاعدة البيانات متصلة. يمكنك الآن تسجيل الدخول أو إنشاء حساب."
                _server_note.add_theme_color_override("font_color", TEAL)
            else:
                var health_detail := str(payload.get("detail", payload))
                _server_note.text = "الخادم غير جاهز: " + health_detail
                _server_note.add_theme_color_override("font_color", GOLD)
                _show_loading_message("تعذر الاتصال بخدمات المدينة.", health_detail)
        return
    if not _root.visible and _is_entered: return
    if not success:
        var error_detail := str(payload.get("detail", "حدث خطأ غير معروف."))
        if operation in ["register", "login", "profile", "appearance_save", "multiplayer_servers", "characters", "character_create", "character_select", "onboarding_progress", "onboarding_save"]:
            _awaiting_server_selection = false
            if operation == "onboarding_progress":
                _onboarding = true
                GameCore.profile["onboarding_completed"] = false
                GameCore.profile["resume_last_position"] = false
            _show_loading_message("لم تكتمل العملية. يمكنك المحاولة مجدداً.", error_detail)
            _message("تعذر إكمال الرحلة: " + error_detail)
        elif _root.visible and _is_entered:
            _message("فشل " + operation + ": " + error_detail)
        return
    match operation:
        "wardrobe_owned":
            _render_character_wardrobe(payload)
        "wardrobe_buy":
            _message("تم شراء القطعة وإضافتها إلى خزانتك.")
            ApiClient.fetch_character_wardrobe()
        "appearance_service":
            _active_character_appearance = payload.get("appearance", {}).duplicate(true)
            _gender = str(_active_character_appearance.get("gender", _gender))
            _skin = str(_active_character_appearance.get("skin_tone", _skin))
            _hair = str(_active_character_appearance.get("hair_style", _hair))
            _hair_color = str(_active_character_appearance.get("hair_color", _hair_color))
            appearance_ready.emit(_active_character_appearance.duplicate(true))
            _message("تم تنفيذ خدمة المظهر وخصم %s من محفظتك." % _format_currency(int(payload.get("price", 0))))
        "friends":
            _render_friend_list(payload)
        "blocked_friends":
            _render_blocked_friend_list(payload)
        "friend_review", "friend_remove", "friend_block":
            _message("تم تحديث قائمة العلاقات الاجتماعية.")
            ApiClient.fetch_friends()
        "friend_unblock":
            _message("تم إلغاء الحظر.")
            ApiClient.fetch_blocked_friends()
        "v86_phone_call_create":
            _message("تم إرسال طلب المكالمة. ينتظر قبول الصديق.")
            ApiClient.fetch_v86_phone_calls()
        "v86_phone_calls":
            _render_v86_phone_calls(payload)
        "v86_phone_call_decision":
            _message("تم تحديث حالة المكالمة.")
            ApiClient.fetch_v86_phone_calls()
        "v86_phone_call_end":
            VoiceInterviewSystem.leave_phone_call()
            _message("تم إنهاء المكالمة.")
            ApiClient.fetch_v86_phone_calls()
        "v86_phone_call_audio_token":
            _message("وصل تصريح الصوت الخاص؛ جارٍ الاتصال بغرفة المكالمة.")
        "register", "login":
            _message("تم التحقق من الحساب. جارٍ تحميل قائمة الخوادم…")
            _awaiting_server_selection = true
            var directory_error := ApiClient.fetch_multiplayer_servers()
            if directory_error != OK:
                _awaiting_server_selection = false
                _message("تعذر تحميل قائمة الخوادم: " + str(directory_error))
        "multiplayer_servers":
            _show_server_selection(payload.get("servers", []))
        "characters":
            _show_character_slot(payload.get("characters", []))
        "character_create":
            _onboarding = true
            _first_entry_tutorial_step = 0
            _appearance_setup_required = true
            _current_account_id = int(payload.get("account_id", 0))
            _first_entry_tutorial_key = "%d_%s" % [_current_account_id, ApiClient.selected_server_id]
            var tutorial_config := ConfigFile.new()
            tutorial_config.set_value(_first_entry_tutorial_key, "step", 0)
            tutorial_config.set_value(_first_entry_tutorial_key, "completed", false)
            tutorial_config.save("user://wise_city_onboarding.cfg")
            _message("تم إنشاء الشخصية في السيرفر. جارٍ تحميل ملفها ومظهرها…")
            var new_profile_error := ApiClient.fetch_profile()
            if new_profile_error != OK: _message("تعذر تحميل الشخصية الجديدة: " + str(new_profile_error))
        "character_select":
            _appearance_setup_required = false
            _first_entry_tutorial_step = 0
            _current_account_id = int(payload.get("account_id", 0))
            _first_entry_tutorial_key = "%d_%s" % [_current_account_id, ApiClient.selected_server_id]
            _onboarding = false # The server response below decides whether this character still needs the guide.
            _message("تم استرجاع شخصيتك في هذا السيرفر. جارٍ تحميل بياناتها…")
            var selected_profile_error := ApiClient.fetch_profile()
            if selected_profile_error != OK: _message("تعذر تحميل الشخصية: " + str(selected_profile_error))
        "profile":
            # The API returns character fields under payload.profile; normalize them
            # once so the lobby and the in-world systems read the real server values.
            var profile_data: Dictionary = payload.get("profile", {})
            _active_character_profile = profile_data.duplicate(true)
            _active_character_profile["account_id"] = int(payload.get("account_id", 0))
            _active_character_profile["server_id"] = str(payload.get("server_id", ApiClient.selected_server_id))
            _current_account_id = int(payload.get("account_id", 0))
            GameCore.profile.merge(_active_character_profile, true)
            GameCore.profile["resume_last_position"] = not _onboarding
            GameCore.profile["last_spawn"] = profile_data.get("last_position", [])
            # Load authoritative tutorial state before the appearance response opens the lobby.
            var onboarding_error := ApiClient.fetch_onboarding_progress()
            if onboarding_error != OK:
                _onboarding = true
                _message("تعذر تحميل تقدم الجولة من الخادم: " + str(onboarding_error))
            var appearance_error := ApiClient.fetch_character_appearance()
            if appearance_error != OK:
                _message("تعذر تحميل مظهر الشخصية: " + str(appearance_error))
        "v22_economy_account":
            var cash_balance := int(payload.get("cash", 0))
            var bank_balance := int(payload.get("bank", 0))
            _phone_wallet_updated = true
            _active_character_profile["cash"] = cash_balance
            _active_character_profile["bank"] = bank_balance
            GameCore.profile["cash"] = cash_balance
            GameCore.profile["bank"] = bank_balance
            if is_instance_valid(_phone_cash_label):
                _phone_cash_label.text = _format_currency(cash_balance)
            if is_instance_valid(_phone_bank_label):
                _phone_bank_label.text = _format_currency(bank_balance)
            var wallet_status := _body.find_child("WalletDataStatus", true, false) if is_instance_valid(_body) else null
            if wallet_status is Label:
                wallet_status.text = "تم التحديث من الخادم الآن  •  الأرصدة محمية ومسجلة"
                wallet_status.add_theme_color_override("font_color", TEAL)
            _message("رقم الحساب %d | النقد المحمول: %s USD | البنك: %s USD" % [_current_account_id, str(cash_balance), str(bank_balance)])
        "v22_ledger":
            var rows: Array = payload.get("items", [])
            _render_phone_ledger(rows)
            if rows.is_empty():
                _message("لا توجد حركات مالية مسجلة بعد.")
            else:
                var lines: PackedStringArray = []
                for row in rows.slice(0, mini(rows.size(), 10)):
                    if row is Dictionary:
                        var delta := int(row.get("delta", 0))
                        lines.append("%s %s | %s USD | %s" % [str(row.get("pocket", "")), "+" if delta > 0 else "", str(delta), str(row.get("memo", row.get("kind", "معاملة")))])
                _message("سجل آخر الحركات المالية:\n" + "\n".join(lines))
        "v22_transfer":
            _message("تم تأكيد التحويل من الخادم (%s USD). جارٍ تحديث المحفظة والسجل…" % str(payload.get("amount", 0)))
            ApiClient.fetch_v22_economy_account()
            ApiClient.fetch_v22_financial_ledger(10)
        "onboarding_progress":
            _first_entry_tutorial_step = clampi(int(payload.get("step", 0)), 0, 7)
            _onboarding = not bool(payload.get("completed", false))
            GameCore.profile["onboarding_completed"] = not _onboarding
            GameCore.profile["resume_last_position"] = not _onboarding
            var onboarding_cache := ConfigFile.new()
            onboarding_cache.set_value(_first_entry_tutorial_key, "step", _first_entry_tutorial_step)
            onboarding_cache.set_value(_first_entry_tutorial_key, "completed", not _onboarding)
            onboarding_cache.save("user://wise_city_onboarding.cfg")
        "onboarding_save":
            _first_entry_tutorial_step = clampi(int(payload.get("step", 0)), 0, 7)
            _onboarding = not bool(payload.get("completed", false))
            var onboarding_cache := ConfigFile.new()
            onboarding_cache.set_value(_first_entry_tutorial_key, "step", _first_entry_tutorial_step)
            onboarding_cache.set_value(_first_entry_tutorial_key, "completed", not _onboarding)
            onboarding_cache.save("user://wise_city_onboarding.cfg")
            if not _onboarding:
                GameCore.profile["resume_last_position"] = false
                GameCore.profile["onboarding_completed"] = true
                GameCore.profile["last_spawn"] = [0.0, 0.15, -1330.0]
                _enter_selected_character()
            else:
                _show_first_entry_tutorial()
        "appearance_fetch":
            var a := payload
            _gender = str(a.get("gender", "male"))
            _skin = str(a.get("skin_tone", "medium"))
            _hair = str(a.get("hair_style", "short"))
            _hair_color = str(a.get("hair_color", "black"))
            _outfit = a.get("outfit", _outfit)
            _active_character_appearance = a.duplicate(true)
            if _appearance_setup_required:
                # Only a newly created character needs the appearance creator.
                _show_character()
            else:
                # Existing characters, including interrupted tutorials, resume at the lobby.
                _show_player_lobby()
        "appearance_save":
            _appearance_setup_required = false
            _active_character_appearance = {"gender":_gender,"skin_tone":_skin,"hair_style":_hair,"hair_color":_hair_color,"outfit":_outfit.duplicate(true)}
            _active_character_profile["display_name"] = str(_active_character_profile.get("display_name", GameCore.profile.get("name", "شخصيتي")))
            _show_player_lobby()
        "wardrobe_appearance_save":
            _active_character_appearance = payload.get("appearance", {}).duplicate(true)
            appearance_ready.emit(_active_character_appearance.duplicate(true))
            _message("تم تجهيز القطعة وحفظ المظهر على الخادم.")
            ApiClient.fetch_character_wardrobe()
        "v23_training_exam":
            _show_v23_training_exam(payload)
        "v27_faction_roster":
            _show_v27_faction_roster(payload)
        "v28_license_questions":
            _show_v28_license_exam(payload)
        "v103_driving_school_state":
            var license_data: Dictionary = payload.get("license", {}) if payload.get("license", {}) is Dictionary else {}
            var session_data: Dictionary = payload.get("session", {}) if payload.get("session", {}) is Dictionary else {}
            var licence_status := str(license_data.get("status", ""))
            var licence_expiry := int(license_data.get("expires_at", 0))
            var licence_label := "لا توجد رخصة"
            match licence_status:
                "applied": licence_label = "طلب المدرسة قيد المعالجة"
                "written_passed": licence_label = "اجتاز النظري — بانتظار التدريب العملي"
                "active": licence_label = "سارية" if licence_expiry > int(Time.get_unix_time_from_system()) else "منتهية"
                "rejected": licence_label = "مرفوضة"
                "expired": licence_label = "منتهية"
            var licence_line := "رخصة السيارة: " + licence_label
            if bool(license_data.get("active", false)):
                licence_line = "رخصة السيارة: سارية حتى %s" % Time.get_datetime_string_from_unix_time(licence_expiry, true)
            var course_line := "لا توجد حصة عملية نشطة."
            if str(session_data.get("status", "")) == "active":
                course_line = "الحصة العملية: %d من %d نقاط • سيارة التدريب #%d" % [
                    int(session_data.get("completed_stages", 0)),
                    int(session_data.get("required_stages", 0)),
                    int(session_data.get("training_vehicle_id", 0))
                ]
            _message(licence_line + "\n" + course_line)
        "v103_driving_school_enroll":
            _message("تم تسجيلك في مدرسة تعليم السياقة. رقم الطلب: %d • الرسوم: %d$" % [
                int(payload.get("application_id", 0)), int(payload.get("fee", 0))
            ])
        "v103_driving_school_start":
            _message("بدأت الحصة العملية. اتبع GPS وتوقف عند كل نقطة ثم اضغط تأكيد الوصول.")
        "v103_driving_school_checkpoint":
            if bool(payload.get("completed", false)):
                _message("نجحت في جميع مراحل التدريب العملي. حصلت على رخصة قيادة سيارة سارية لمدة سنة.")
            else:
                _message("تم اعتماد نقطة التدريب: %d من %d. تابع إلى النقطة التالية على GPS." % [
                    int(payload.get("completed_stages", 0)), int(payload.get("required_stages", 0))
                ])
        "v103_driving_school_cancel":
            _message("تم إلغاء الحصة وإرجاع سيارة التدريب إلى المدرسة.")
        "v103_job_fleet_dispatch":
            _message("تم تخصيص مركبة نقل حكومية لورديتك الحالية. تبقى ملكاً للخادم ولا تظهر في مرآبك.")
        "v104_weapon_range_state":
            var permit: Dictionary = payload.get("permit", {}) if payload.get("permit", {}) is Dictionary else {}
            var range_session: Dictionary = payload.get("session", {}) if payload.get("session", {}) is Dictionary else {}
            var permit_text := "لا يوجد تصريح حمل سلاح نشط."
            if bool(permit.get("active", false)):
                permit_text = "تصريح حمل السلاح ساري حتى %s." % Time.get_datetime_string_from_unix_time(int(permit.get("expires_at", 0)), true)
            var range_text := "لا توجد دورة رماية نشطة."
            if str(range_session.get("status", "")) == "active":
                range_text = "الدورة: %d/%d • إصابات %d • نقاط %d • الهدف التالي %d" % [
                    int(range_session.get("shots_fired", 0)), int(range_session.get("shots_required", 8)),
                    int(range_session.get("hits", 0)), int(range_session.get("score", 0)),
                    int(range_session.get("next_target_index", 0))
                ]
                var active_world := get_tree().get_first_node_in_group("world_expansion")
                if is_instance_valid(active_world): active_world.call("set_weapon_range_training_active", true)
            else:
                var inactive_world := get_tree().get_first_node_in_group("world_expansion")
                if is_instance_valid(inactive_world): inactive_world.call("set_weapon_range_training_active", false)
            _message(permit_text + "\n" + range_text)
        "v104_weapon_range_enroll":
            _message("تم تسجيلك في دورة مركز الرماية. الرسوم 500$ من البنك.")
        "v104_weapon_range_start":
            var start_world := get_tree().get_first_node_in_group("world_expansion")
            if is_instance_valid(start_world): start_world.call("set_weapon_range_training_active", true)
            _message("بدأت الدورة: 8 محاولات. وجّه التصويب نحو الهدف رقم %d ثم اضغط إطلاق محاولة تدريبية." % int(payload.get("next_target_index", 0)))
        "v104_weapon_range_shot":
            var shot_world := get_tree().get_first_node_in_group("world_expansion")
            if bool(payload.get("completed", false)):
                if is_instance_valid(shot_world): shot_world.call("set_weapon_range_training_active", false)
                if bool(payload.get("passed", false)):
                    _message("اجتزت دورة الرماية! النتيجة %d نقطة من 8 محاولات. صدر تصريح حمل السلاح لمدة سنة." % int(payload.get("score", 0)))
                    ApiClient.fetch_my_licenses()
                else:
                    _message("لم تبلغ حد النجاح هذه المرة. النتيجة %d نقطة و%d إصابات. يمكنك إعادة الدورة بعد الانتظار." % [
                        int(payload.get("score", 0)), int(payload.get("hits", 0))
                    ])
            else:
                _message("المحاولة %d/%d • إصابات %d • نقاط %d • الهدف التالي %d" % [
                    int(payload.get("shots_fired", 0)), int(payload.get("shots_required", 8)),
                    int(payload.get("hits", 0)), int(payload.get("score", 0)),
                    int(payload.get("next_target_index", 0))
                ])
        "v104_weapon_range_cancel":
            var cancel_world := get_tree().get_first_node_in_group("world_expansion")
            if is_instance_valid(cancel_world): cancel_world.call("set_weapon_range_training_active", false)
            _message("تم إلغاء دورة الرماية.")
        _:
            if _root.visible and _is_entered:
                _message("نتيجة " + operation + ": " + JSON.stringify(payload))

func _open_faction_recruitment(faction_id: String) -> void:
    var recruitment_panel := get_tree().get_first_node_in_group("faction_recruitment_panel")
    if not is_instance_valid(recruitment_panel) or not recruitment_panel.has_method("open_faction_application"):
        _message("لوحة التوظيف غير جاهزة حالياً. اقترب من باب مقر الفصيل وحاول مجدداً.")
        return
    recruitment_panel.call("open_faction_application", faction_id)

func _open_faction_recruitment_board() -> void:
    var recruitment_panel := get_tree().get_first_node_in_group("faction_recruitment_panel")
    if not is_instance_valid(recruitment_panel) or not recruitment_panel.has_method("open_leadership_board"):
        _message("لوحة المقابلات غير جاهزة حالياً.")
        return
    recruitment_panel.call("open_leadership_board")
