extends CanvasLayer
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")

var window: Window
var content_column: VBoxContainer
var game_root: Node
var legacy_army_button: Button
var status_label: Label
var rows: VBoxContainer
var collect_all_button: Button
var refresh_button: Button
var clock: Timer
var snapshot: Dictionary = {}
var expected_faction := ""
var membership: Dictionary = {}
var request_pending := false

func _ready() -> void:
    layer = 46
    game_root = get_parent()
    clock = Timer.new()
    clock.wait_time = 1.0
    clock.timeout.connect(_render_countdowns)
    add_child(clock)
    clock.start()

func open_for_faction(faction_id: String) -> void:
    expected_faction = faction_id.strip_edges().to_lower()
    if expected_faction not in ["police", "army", "republican_guard"]:
        return
    if ApiClient.access_token.is_empty():
        _notice("سجّل الدخول أولاً. مستودع العتاد مخصص لأعضاء الفصيل المناوبين.")
        return
    _ensure_window()
    if is_instance_valid(content_column):
        UI_THEME.apply(content_column, expected_faction, true)
    if is_instance_valid(legacy_army_button):
        legacy_army_button.visible = expected_faction == "army"
    status_label.text = "جارٍ التحقق من العضوية وحالة الخدمة..."
    collect_all_button.disabled = true
    var err: Error = ApiClient.fetch_faction_membership()
    if err != OK:
        status_label.text = "تعذر التحقق من العضوية: " + error_string(err)

func _ensure_window() -> void:
    if is_instance_valid(window):
        window.popup_centered()
        return
    window = Window.new()
    window.title = "WISE CITY RP | مستودع عهدة الفصيل"
    window.size = Vector2i(600, 620)
    window.min_size = Vector2i(360, 420)
    window.unresizable = false
    add_child(window)
    var scroll := ScrollContainer.new()
    scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    window.add_child(scroll)
    content_column = VBoxContainer.new()
    var column := content_column
    column.add_theme_constant_override("separation", 9)
    column.layout_direction = Control.LAYOUT_DIRECTION_RTL
    column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(column)
    var title := Label.new()
    title.text = "مستودع العتاد الرسمي • عهدة مرتبطة بعضويتك"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    column.add_child(title)
    status_label = Label.new()
    status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(status_label)
    collect_all_button = Button.new()
    collect_all_button.text = "جمع كل الذخيرة والعتاد الجاهز"
    collect_all_button.custom_minimum_size.y = 48
    collect_all_button.pressed.connect(_collect_all)
    column.add_child(collect_all_button)
    refresh_button = Button.new()
    refresh_button.text = "تحديث المخزون"
    refresh_button.pressed.connect(_refresh)
    column.add_child(refresh_button)
    legacy_army_button = Button.new()
    legacy_army_button.text = "فتح مستودع الجيش المتقدم والتجهيز"
    legacy_army_button.visible = expected_faction == "army"
    legacy_army_button.pressed.connect(_open_army_legacy)
    column.add_child(legacy_army_button)
    rows = VBoxContainer.new()
    rows.add_theme_constant_override("separation", 6)
    column.add_child(rows)
    var note := Label.new()
    note.text = "الأسلحة تُستلم مرة واحدة لكل عضوية. الذخيرة والدروع تتراكم، ولكل صنف مؤقت مستقل. تنتهي عهدة الفصيل عند مغادرة العضوية ولا تتأثر مشترياتك الشخصية."
    note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(note)
    window.close_requested.connect(func(): window.hide())
    UI_THEME.apply(column, expected_faction, true)
    window.popup_centered()

func _notice(message: String) -> void:
    _ensure_window()
    status_label.text = message

func _open_army_legacy() -> void:
    if is_instance_valid(game_root) and game_root.has_method("_show_army_armory_window"):
        game_root.call("_show_army_armory_window")
    else:
        status_label.text = "مستودع الجيش المتقدم غير متاح في هذه الجلسة."

func _refresh() -> void:
    if ApiClient.access_token.is_empty():
        return
    var err: Error = ApiClient.fetch_faction_armory()
    if err != OK:
        status_label.text = "تعذر تحديث المخزون: " + error_string(err)

func _collect_all() -> void:
    if request_pending or not bool(membership.get("on_duty", false)):
        status_label.text = "يجب أن تكون على رأس الخدمة قبل جمع العتاد."
        return
    request_pending = true
    collect_all_button.disabled = true
    collect_all_button.text = "جارٍ جمع العتاد..."
    var err: Error = ApiClient.collect_all_faction_armory()
    if err != OK:
        request_pending = false
        _render_countdowns()
        status_label.text = "تعذر إرسال طلب الجمع: " + error_string(err)

func handle_api_result(operation: String, success: bool, payload: Dictionary) -> void:
    if operation == "faction_membership":
        membership = payload
        if not bool(payload.get("member", false)) or str(payload.get("faction", "")).to_lower() != expected_faction:
            status_label.text = "رفض الوصول: هذا المستودع مخصص لأعضاء " + _faction_name(expected_faction) + " فقط."
            collect_all_button.disabled = true
            return
        if not bool(payload.get("on_duty", false)):
            status_label.text = "عضويتك صحيحة، لكن يجب تفعيل حالة الخدمة قبل استلام العتاد."
            collect_all_button.disabled = true
            return
        status_label.text = "تم التحقق من العضوية والدوام. يتم تحميل عهدتك..."
        _refresh()
        return
    if operation not in ["faction_armory", "faction_armory_collect_all"]:
        return
    if operation == "faction_armory_collect_all":
        request_pending = false
    if not success:
        status_label.text = str(payload.get("detail", "تعذر تنفيذ طلب المستودع."))
        _refresh()
        _render_countdowns()
        return
    snapshot = payload.get("inventory", payload) if payload.get("inventory", payload) is Dictionary else payload
    if operation == "faction_armory_collect_all":
        var weapons: Array = payload.get("granted_weapons", [])
        var supplies: Array = payload.get("granted_supplies", [])
        var skipped: Array = payload.get("cooling_down", [])
        status_label.text = "تم الجمع بنجاح • أسلحة جديدة: %d • أصناف تموين: %d • أصناف بوقت انتظار: %d" % [weapons.size(), supplies.size(), skipped.size()]
    else:
        status_label.text = "تم تحميل عهدة الفصيل من الخادم."
    _render_rows()

func _render_rows() -> void:
    if not is_instance_valid(rows):
        return
    for child in rows.get_children():
        child.queue_free()
    var assets: Dictionary = {}
    for value in snapshot.get("assets", []):
        if value is Dictionary:
            assets[str(value.get("item_id", ""))] = value
    var supplies: Array = snapshot.get("supplies", [])
    for value in supplies:
        if not value is Dictionary:
            continue
        var item: Dictionary = value
        if not bool(item.get("unlocked", false)):
            continue
        var item_id := str(item.get("item_id", ""))
        var asset: Dictionary = assets.get(item_id, {})
        var card := PanelContainer.new()
        var label := Label.new()
        label.name = "ItemStatus"
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        var held := int(asset.get("quantity", 0))
        var armor := int(asset.get("armor_percent", 0))
        label.text = "%s • في العهدة: %d%s" % [_item_name(item_id), held, " • حماية %d%%" % armor if armor > 0 else ""]
        card.add_child(label)
        rows.add_child(card)
    for value in snapshot.get("weapon_unlocks", []):
        if not value is Dictionary:
            continue
        var item: Dictionary = value
        if not bool(item.get("unlocked", false)):
            continue
        var item_id := str(item.get("item_id", ""))
        var owned := bool(item.get("owned", false))
        var card := PanelContainer.new()
        var label := Label.new()
        label.text = "%s • %s" % [_item_name(item_id), "مستلم ضمن العهدة" if owned else "متاح للاستلام مرة واحدة"]
        label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
        card.add_child(label)
        rows.add_child(card)
    _render_countdowns()

func _render_countdowns() -> void:
    if not is_instance_valid(rows):
        return
    var now := int(Time.get_unix_time_from_system())
    var assets: Dictionary = {}
    for value in snapshot.get("assets", []):
        if value is Dictionary:
            assets[str(value.get("item_id", ""))] = value
    for child in rows.get_children():
        if child is PanelContainer and child.get_child_count() > 0:
            var label := child.get_child(0) as Label
            var item_id := ""
            for value in snapshot.get("supplies", []):
                if value is Dictionary and label.text.begins_with(_item_name(str(value.get("item_id", "")))):
                    item_id = str(value.get("item_id", ""))
                    break
            if item_id.is_empty():
                continue
            var ready_at := 0
            for value in snapshot.get("supplies", []):
                if value is Dictionary and str(value.get("item_id", "")) == item_id:
                    ready_at = int(value.get("ready_at", 0))
                    break
            var remaining := maxi(0, ready_at - now)
            var asset: Dictionary = assets.get(item_id, {})
            var held := int(asset.get("quantity", 0))
            label.text = "%s • في العهدة: %d • %s" % [_item_name(item_id), held, "جاهز للجمع" if remaining == 0 else "الانتظار %s" % _format_time(remaining)]
    if is_instance_valid(collect_all_button):
        collect_all_button.disabled = request_pending or not bool(membership.get("on_duty", false))
        collect_all_button.text = "جارٍ جمع العتاد..." if request_pending else "جمع كل الذخيرة والعتاد الجاهز"

func _format_time(seconds: int) -> String:
    return "%02d:%02d" % [int(seconds / 60), seconds % 60]

func _item_name(item_id: String) -> String:
    return {
        "taser_cartridges":"طلقات الصاعق ×6", "pistol_ammo":"ذخيرة المسدس ×45",
        "armor_light_20":"درع خفيف 20%", "smg_ammo":"ذخيرة SMG ×90",
        "m4_ammo":"ذخيرة M4 ×90", "armor_medium_50":"درع متوسط 50%",
        "armor_heavy_100":"درع ثقيل 100%", "akm_ammo":"ذخيرة AKM ×90",
        "taser":"Taser", "pistol_standard":"مسدس", "smg_advanced":"SMG",
        "m4":"M4", "akm":"AKM"
    }.get(item_id, item_id)

func _faction_name(faction_id: String) -> String:
    return {"police":"الشرطة", "army":"الجيش", "republican_guard":"الحرس الجمهوري"}.get(faction_id, faction_id)
