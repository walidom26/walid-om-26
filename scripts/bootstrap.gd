extends Control
## Lightweight first scene. It intentionally has no city-scene preloads.
## If a content manifest is configured, all packages are verified and mounted
## before the heavyweight city scene is instantiated.

var _status: Label
var _detail: Label
var _progress: ProgressBar
var _retry: Button
var _busy := false
var _launched := false
var _downloaded_any := false
var _restart_required := false
var _completed_bytes := 0
var _total_bytes := 0
var _download_started_msec := 0

func _ready() -> void:
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    _build_boot_ui()
    ContentPackages.download_progress.connect(_on_download_progress)
    ContentPackages.download_failed.connect(_on_download_failed)
    call_deferred("_start_delivery")

func _build_boot_ui() -> void:
    var background := ColorRect.new()
    background.color = Color(0.018, 0.035, 0.055, 1.0)
    background.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    add_child(background)

    var brand := TextureRect.new()
    brand.name = "WiseCityBootBrand"
    brand.texture = load("res://assets/ui/wise_city_splash.svg") as Texture2D
    brand.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    brand.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    brand.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
    brand.modulate = Color(0.72, 0.78, 0.84, 0.48)
    brand.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(brand)

    var center := CenterContainer.new()
    center.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    add_child(center)

    var column := VBoxContainer.new()
    column.custom_minimum_size = Vector2(320, 0)
    column.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
    column.add_theme_constant_override("separation", 12)
    center.add_child(column)

    var logo := TextureRect.new()
    logo.name = "WiseCityBootLogo"
    logo.texture = load("res://assets/ui/wise_city_splash.svg") as Texture2D
    logo.custom_minimum_size = Vector2(320, 180)
    logo.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
    logo.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    logo.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    logo.mouse_filter = Control.MOUSE_FILTER_IGNORE
    column.add_child(logo)

    _status = Label.new()
    _status.text = "جارٍ تجهيز المدينة"
    _status.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _status.add_theme_font_size_override("font_size", 20)
    column.add_child(_status)

    _detail = Label.new()
    _detail.text = "سيتم تنزيل ملفات المدينة داخل التطبيق، مع حفظ التقدم واستكماله عند انقطاع الاتصال."
    _detail.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _detail.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(_detail)

    _progress = ProgressBar.new()
    _progress.custom_minimum_size = Vector2(0, 14)
    _progress.min_value = 0
    _progress.max_value = 100
    _progress.value = 0
    column.add_child(_progress)

    _retry = Button.new()
    _retry.text = "إعادة المحاولة"
    _retry.visible = false
    _retry.pressed.connect(_on_primary_button_pressed)
    column.add_child(_retry)

func _start_delivery() -> void:
    if _busy or _launched:
        return
    _busy = true
    _retry.visible = false
    _progress.value = 0

    _completed_bytes = 0
    _total_bytes = 0
    _downloaded_any = false
    _restart_required = false
    _download_started_msec = Time.get_ticks_msec()
    if not ContentPackages.manifest_url.begins_with("https://"):
        ContentPackages.configure_manifest_url(ContentPackages.DEFAULT_MANIFEST_URL)
    _status.text = "مرحباً بك في WISE CITY RP"
    _detail.text = "جارٍ الاتصال بمصدر ملفات اللعبة الآمن..."
    if not await ContentPackages.load_manifest():
        _fail("تعذر تحميل قائمة الحزم أو التحقق من بنيتها. تحقق من مصدر التحديثات.")
        return

    var package_ids: Array = ContentPackages.packages.keys()
    package_ids.sort()
    for package_value in ContentPackages.packages.values():
        _total_bytes += int(package_value.get("size", 0))
    for index in range(package_ids.size()):
        var package_id := str(package_ids[index])
        var package: Dictionary = ContentPackages.packages[package_id]
        var installed_path := str(package["path"])
        var expected_hash := str(package["sha256"])
        _status.text = "تجهيز ملفات المدينة %d/%d" % [index + 1, package_ids.size()]
        _detail.text = "التحقق من الحزمة: %s" % package_id
        if FileAccess.file_exists(installed_path) and ContentPackages.mount_verified_package(installed_path, expected_hash):
            _completed_bytes += int(package.get("size", 0))
            continue
        if not await ContentPackages.download_package(package_id):
            _fail("لم تكتمل الحزمة %s. يمكنك إعادة المحاولة دون فقدان الجزء المحمّل." % package_id)
            return
        _completed_bytes += int(package.get("size", 0))
        _downloaded_any = true

    ContentPackages.delivery_complete = true
    _busy = false
    if _downloaded_any:
        _require_restart()
        return
    _launch_game()

func _on_download_progress(package_id: String, received: int, total: int) -> void:
    var current_total := mini(_completed_bytes + received, _total_bytes)
    var percent := 100.0 * float(current_total) / maxf(1.0, float(_total_bytes))
    var elapsed := maxf(0.001, float(Time.get_ticks_msec() - _download_started_msec) / 1000.0)
    var speed := float(current_total) / elapsed
    var remaining := maxf(0.0, float(_total_bytes - current_total))
    var eta := remaining / maxf(1.0, speed)
    _progress.value = percent
    _status.text = "تنزيل عالم المدينة — %d%%" % int(round(percent))
    _detail.text = "%s\n%s من %s\nالسرعة: %s/ث\nالوقت المتبقي تقريباً: %s\nسيُستأنف التنزيل من آخر نقطة بعد انقطاع الاتصال." % [
        package_id,
        _format_bytes(current_total),
        _format_bytes(_total_bytes),
        _format_bytes(int(speed)),
        _format_duration(eta)
    ]

func _format_bytes(value: int) -> String:
    if value >= 1024 * 1024 * 1024:
        return "%.2f GB" % (float(value) / 1073741824.0)
    if value >= 1024 * 1024:
        return "%.1f MB" % (float(value) / 1048576.0)
    return "%.1f KB" % (float(value) / 1024.0)

func _format_duration(seconds: float) -> String:
    var total_seconds := int(ceil(seconds))
    if total_seconds >= 3600:
        return "%d س %02d د" % [total_seconds / 3600, (total_seconds % 3600) / 60]
    if total_seconds >= 60:
        return "%d د %02d ث" % [total_seconds / 60, total_seconds % 60]
    return "%d ث" % total_seconds

func _on_download_failed(package_id: String, reason: String) -> void:
    _fail("%s: %s" % [package_id, reason])

func _fail(message: String) -> void:
    _busy = false
    _restart_required = false
    _retry.text = "إعادة المحاولة"
    _status.text = "تعذر تجهيز ملفات اللعبة"
    _detail.text = message + "\nيمكنك إعادة المحاولة؛ الأجزاء المكتملة ستبقى محفوظة."
    _retry.visible = true

func _require_restart() -> void:
    _restart_required = true
    _status.text = "اكتمل تنزيل ملفات المدينة بنجاح"
    _detail.text = "تم التحقق من جميع الملفات وحفظها. أغلق اللعبة الآن ثم أعد فتحها لإكمال التثبيت والدخول إلى حسابك."
    _progress.value = 100.0
    _retry.text = "إغلاق اللعبة الآن"
    _retry.visible = true

func _on_primary_button_pressed() -> void:
    if _restart_required:
        get_tree().quit()
        return
    _start_delivery()

func _launch_game() -> void:
    if _launched:
        return
    _launched = true
    _busy = false
    var error := get_tree().change_scene_to_file("res://scenes/main.tscn")
    if error != OK:
        _launched = false
        _fail("تعذر فتح عالم المدينة. رمز الخطأ: %d" % error)
