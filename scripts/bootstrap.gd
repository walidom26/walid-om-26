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
    _detail.text = "يتم فحص ملفات التشغيل."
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
    _retry.pressed.connect(_start_delivery)
    column.add_child(_retry)

func _start_delivery() -> void:
    if _busy or _launched:
        return
    _busy = true
    _retry.visible = false
    _progress.value = 0

    var manifest_url := str(ProjectSettings.get_setting("wise_city/content_manifest_url", "")).strip_edges()
    if not manifest_url.begins_with("https://"):
        _detail.text = "لا توجد حزمة خارجية مهيأة لهذا الإصدار؛ سيتم تشغيل ملفات الإصدار المضمنة."
        _launch_game()
        return

    _status.text = "جارٍ التحقق من ملفات اللعبة"
    _detail.text = "الاتصال بمصدر التحديثات الآمن."
    if not await ContentPackages.load_manifest():
        _fail("تعذر تحميل قائمة الحزم أو التحقق من بنيتها. تحقق من مصدر التحديثات.")
        return

    var package_ids: Array = ContentPackages.packages.keys()
    for index in range(package_ids.size()):
        var package_id := str(package_ids[index])
        var package: Dictionary = ContentPackages.packages[package_id]
        var installed_path := str(package["path"])
        var expected_hash := str(package["sha256"])
        _status.text = "تجهيز ملفات المدينة %d/%d" % [index + 1, package_ids.size()]
        _detail.text = "التحقق من الحزمة: %s" % package_id
        if FileAccess.file_exists(installed_path) and ContentPackages.mount_verified_package(installed_path, expected_hash):
            continue
        if not await ContentPackages.download_package(package_id):
            _fail("لم تكتمل الحزمة %s. يمكنك إعادة المحاولة دون فقدان الجزء المحمّل." % package_id)
            return

    ContentPackages.delivery_complete = true
    _busy = false
    _launch_game()

func _on_download_progress(package_id: String, received: int, total: int) -> void:
    var percent := 100.0 * float(received) / maxf(1.0, float(total))
    _progress.value = percent
    _detail.text = "%s — %d%%" % [package_id, int(round(percent))]

func _on_download_failed(package_id: String, reason: String) -> void:
    _fail("%s: %s" % [package_id, reason])

func _fail(message: String) -> void:
    _busy = false
    _status.text = "تعذر تجهيز ملفات اللعبة"
    _detail.text = message
    _retry.visible = true

func _launch_game() -> void:
    if _launched:
        return
    _launched = true
    _busy = false
    var error := get_tree().change_scene_to_file("res://scenes/main.tscn")
    if error != OK:
        _launched = false
        _fail("تعذر فتح عالم المدينة. رمز الخطأ: %d" % error)
