extends CanvasLayer
const UI_THEME := preload("res://scripts/ui/wise_city_ui_theme.gd")
## Debug-only QA controls. These values affect local prompts only; the server still decides all actions.

var _panel: PanelContainer
var _faction_select: OptionButton
var _rank_select: OptionButton
var _status: Label

func _ready() -> void:
    if not OS.is_debug_build():
        queue_free()
        return
    _build_ui()
    UI_THEME.apply(self, "", true)

func _build_ui() -> void:
    var toggle := Button.new()
    toggle.text = "اختبار الفصائل"
    toggle.position = Vector2(18, 320)
    toggle.custom_minimum_size = Vector2(170, 42)
    toggle.pressed.connect(_toggle_panel)
    add_child(toggle)

    _panel = PanelContainer.new()
    _panel.position = Vector2(18, 368)
    _panel.custom_minimum_size = Vector2(270, 220)
    _panel.visible = false
    add_child(_panel)
    var column := VBoxContainer.new()
    _panel.add_child(column)
    var title := Label.new()
    title.text = "ملف اختبار الصلاحيات • نسخة التطوير"
    title.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    column.add_child(title)
    _faction_select = OptionButton.new()
    var factions := [["مواطن","civilian"],["الشرطة","police"],["الحرس الجمهوري","republican_guard"],["الجيش","army"],["الطب والإسعاف","ems"],["العصابات","gang"]]
    for item in factions:
        _faction_select.add_item(str(item[0]))
        _faction_select.set_item_metadata(_faction_select.item_count - 1, str(item[1]))
    column.add_child(_faction_select)
    _rank_select = OptionButton.new()
    for rank in range(0, 14):
        _rank_select.add_item("الرتبة %d" % rank, rank)
    _rank_select.select(13)
    column.add_child(_rank_select)
    var apply_button := Button.new()
    apply_button.text = "تطبيق الفصيل والرتبة"
    apply_button.pressed.connect(_apply_selection)
    column.add_child(apply_button)
    _status = Label.new()
    _status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    _status.text = "تغيير محلي لا يمنح صلاحيات على الخادم."
    column.add_child(_status)

func _toggle_panel() -> void:
    _panel.visible = not _panel.visible

func _apply_selection() -> void:
    var faction := str(_faction_select.get_item_metadata(_faction_select.selected))
    var rank := _rank_select.get_selected_id()
    if not PermissionManager.debug_override_active:
        var test_profile := load("res://resources/dev_test_player_data.tres") as PlayerData
        if test_profile == null or not PermissionManager.apply_debug_profile(test_profile):
            _status.text = "تعذر تحميل ملف الاختبار المحلي."
            return
    if not PermissionManager.set_debug_faction_rank(faction, rank):
        _status.text = "تعذر التبديل: ملف الاختبار غير مفعّل."
        return
    _status.text = "تم ضبط العرض التجريبي: %s • الرتبة %d. الخادم لا يزال يتحقق من العضوية الحقيقية." % [FactionData.faction_name(faction), rank]
