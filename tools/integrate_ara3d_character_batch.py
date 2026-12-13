#!/usr/bin/env python3
"""Integrate the generated Ara3D character library into WISE CITY RP."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected one exact integration anchor, found {count}")
    return text.replace(old, new, 1)

def write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")

CROWD_SCRIPT = r'''extends Node3D
## Crowd visual library: existing Vinish civilians plus rigged Ara3D CC0 characters.

const VINISH_MODEL_ROOT := "res://assets/models/user_pack/vinish_casual_people/"
const VINISH_MODEL_IDS := [
    "man-in-hoodie", "woman-in-summer-dress", "man-in-shorts-and-cap",
    "woman-in-denim-jacket", "man-in-flannel-shirt", "woman-in-oversized-sweater",
    "older-man-in-cardigan", "woman-in-puffer-jacket", "man-with-backpack",
    "woman-in-dungarees", "man-in-polo-shirt", "woman-in-tracksuit"
]
const ARA3D_MODEL_ROOT := "res://assets/models/characters/ara3d/"
const ARA3D_CATALOG_PATH := "res://data/ara3d_character_catalog.json"

var _model_ids: Array[String] = []
var _model_paths: Array[String] = []
var _variant := -1
var _model: Node3D
var _animation_player: AnimationPlayer
var _active_clip := ""

func _ensure_model_catalog() -> void:
    if not _model_ids.is_empty():
        return
    for ident in VINISH_MODEL_IDS:
        _model_ids.append(ident)
        _model_paths.append(VINISH_MODEL_ROOT + ident + ".glb")
    var file := FileAccess.open(ARA3D_CATALOG_PATH, FileAccess.READ)
    if file == null:
        return
    var parsed = JSON.parse_string(file.get_as_text())
    if typeof(parsed) != TYPE_DICTIONARY:
        return
    for entry in parsed.get("characters", []):
        var ident := str(entry.get("id", "")).strip_edges()
        var file_name := str(entry.get("file", ident + ".glb"))
        var path := ARA3D_MODEL_ROOT + file_name
        if not ident.is_empty() and ResourceLoader.exists(path):
            _model_ids.append(ident)
            _model_paths.append(path)

func _ready() -> void:
    _ensure_model_catalog()
    if _variant < 0:
        _variant = 0
    _load_model()

func get_model_count() -> int:
    _ensure_model_catalog()
    return _model_ids.size()

func get_ara3d_model_start_index() -> int:
    return VINISH_MODEL_IDS.size()

func get_ara3d_model_count() -> int:
    _ensure_model_catalog()
    return maxi(0, _model_ids.size() - VINISH_MODEL_IDS.size())

func set_variant(value: int) -> void:
    _ensure_model_catalog()
    if _model_ids.is_empty():
        return
    var next_variant := posmod(value, _model_ids.size())
    if _variant == next_variant and is_instance_valid(_model):
        return
    _variant = next_variant
    if is_inside_tree():
        _load_model()

func set_motion(speed: float, grounded: bool = true) -> void:
    if not is_instance_valid(_animation_player):
        return
    var clip := "Idle"
    if grounded and speed > 2.15:
        clip = "Run"
    elif grounded and speed > 0.08:
        clip = "Walk"
    _play_clip(clip)

func set_animation_state(state: String) -> void:
    var normalized := state.strip_edges().to_lower()
    match normalized:
        "run": _play_clip("Run")
        "walk": _play_clip("Walk")
        _: _play_clip("Idle")

func get_model_id() -> String:
    _ensure_model_catalog()
    if _variant < 0 or _variant >= _model_ids.size():
        return ""
    return _model_ids[_variant]

func _load_model() -> void:
    _ensure_model_catalog()
    if is_instance_valid(_model):
        _model.queue_free()
    _model = null
    _animation_player = null
    _active_clip = ""
    if _variant < 0 or _variant >= _model_paths.size():
        return
    var model_path: String = _model_paths[_variant]
    var packed := load(model_path) as PackedScene
    if packed == null:
        push_warning("[CrowdNpcVisual] Could not load civilian model: " + model_path)
        return
    _model = packed.instantiate() as Node3D
    if _model == null:
        push_warning("[CrowdNpcVisual] GLB did not instantiate as Node3D: " + model_path)
        return
    _model.name = "Crowd_" + _model_ids[_variant].replace("-", "_")
    # Both source libraries use +Z forward; the pedestrian controller faces Godot's -Z.
    _model.rotation.y = PI
    add_child(_model)
    _animation_player = _model.find_child("AnimationPlayer", true, false) as AnimationPlayer
    if _animation_player == null:
        push_warning("[CrowdNpcVisual] No AnimationPlayer found in: " + model_path)
        return
    _play_clip("Idle")

func _play_clip(requested: String) -> void:
    if not is_instance_valid(_animation_player):
        return
    var resolved := ""
    for clip_name in _animation_player.get_animation_list():
        if str(clip_name).to_lower().contains(requested.to_lower()):
            resolved = str(clip_name)
            break
    if resolved.is_empty() or resolved == _active_clip:
        return
    _active_clip = resolved
    _animation_player.play(resolved)
'''

def patch_crowd() -> None:
    write(ROOT / "scripts/crowd_npc_visual.gd", CROWD_SCRIPT)

def patch_main() -> None:
    path = ROOT / "scripts/main.gd"
    text = path.read_text(encoding="utf-8")
    text = replace_once(
        text,
        '        visual.call("set_variant", i)\n',
        '        var ara3d_start := int(visual.call("get_ara3d_model_start_index"))\n        var ara3d_count := int(visual.call("get_ara3d_model_count"))\n        var crowd_variant := i\n        if ara3d_count > 0:\n            crowd_variant = ara3d_start + wrapi(i * 5, 0, ara3d_count)\n        visual.call("set_variant", crowd_variant)\n',
        "crowd model variant selection",
    )
    text = replace_once(
        text,
        '        pedestrian.configure(typed_route, 1.25 + float(i % 3) * 0.3, i)\n',
        '        pedestrian.configure(typed_route, 1.25 + float(i % 3) * 0.3, crowd_variant)\n',
        "pedestrian configure variant",
    )
    write(path, text)

def patch_character_visual() -> None:
    path = ROOT / "scripts/character_visual.gd"
    text = path.read_text(encoding="utf-8")
    text = replace_once(
        text,
        'const SUBMITTED_CHARACTER_ROOT := "res://assets/models/submitted_materials/source_archive/222"\n',
        'const SUBMITTED_CHARACTER_ROOT := "res://assets/models/submitted_materials/source_archive/222"\nconst ARA3D_CHARACTER_ROOT := "res://assets/models/characters/ara3d/"\nconst ARA3D_CHARACTER_CATALOG := "res://data/ara3d_character_catalog.json"\n',
        "Ara3D model roots",
    )
    helper = '''func _ara3d_model_path(model_id: String) -> String:
    if model_id.is_empty():
        return ""
    var file := FileAccess.open(ARA3D_CHARACTER_CATALOG, FileAccess.READ)
    if file == null:
        return ""
    var parsed = JSON.parse_string(file.get_as_text())
    if typeof(parsed) != TYPE_DICTIONARY:
        return ""
    for entry in parsed.get("characters", []):
        if str(entry.get("id", "")) == model_id:
            var path := ARA3D_CHARACTER_ROOT + str(entry.get("file", model_id + ".glb"))
            return path if ResourceLoader.exists(path) else ""
    return ""

'''
    text = replace_once(text, "func use_supplied_role_model(data: Dictionary) -> void:\n", helper + "func use_supplied_role_model(data: Dictionary) -> void:\n", "Ara3D character path resolver")
    start = text.index("func use_supplied_role_model(data: Dictionary) -> void:")
    end = text.index("func _set_external_character_model", start)
    new_func = '''func use_supplied_role_model(data: Dictionary) -> void:
    var gender_value := str(data.get("gender", data.get("sex", data.get("gender_id", "male")))).strip_edges().to_lower()
    var female := gender_value in ["female", "f", "woman", "أنثى", "انثى", "امرأة"]
    var faction := FACTION_UNIFORM_REGISTRY.normalize_faction(str(data.get("faction_id", data.get("faction", "civilian"))))
    var on_duty := bool(data.get("on_duty", data.get("faction_on_duty", data.get("police_on_duty", false))))
    var on_leave := bool(data.get("on_leave", data.get("faction_on_leave", data.get("police_on_leave", false))))
    var target_path := SUBMITTED_CIVILIAN_FEMALE if female else SUBMITTED_CIVILIAN_MALE
    if on_duty and not on_leave:
        match faction:
            "police": target_path = GENERATED_POLICE_MODEL_PATH
            "army", "republican_guard": target_path = SUBMITTED_ARMY_MODEL
            "ems": target_path = SUBMITTED_NURSE_MODEL if female else SUBMITTED_DOCTOR_MODEL
    var requested_path := str(data.get("character_model_path", "")).strip_edges()
    if requested_path.begins_with(SUBMITTED_CHARACTER_ROOT + "/") and requested_path.ends_with(".glb"):
        target_path = requested_path
    var outfit_data = data.get("outfit", {})
    if typeof(outfit_data) == TYPE_DICTIONARY and not (on_duty and not on_leave):
        var ara3d_path := _ara3d_model_path(str(outfit_data.get("character_model_id", "")).strip_edges())
        if not ara3d_path.is_empty():
            target_path = ara3d_path
    _set_external_character_model(target_path, faction == "police" and on_duty and not on_leave)

'''
    text = text[:start] + new_func + text[end:]
    text = replace_once(
        text,
        'if not model_path.begins_with(SUBMITTED_CHARACTER_ROOT):\n                _build_external_cosmetics()',
        'if not model_path.begins_with(SUBMITTED_CHARACTER_ROOT) and not model_path.begins_with(ARA3D_CHARACTER_ROOT):\n                _build_external_cosmetics()',
        "skip modular cosmetics on Ara3D default model",
    )
    text = replace_once(
        text,
        'if not target_path.begins_with(SUBMITTED_CHARACTER_ROOT):\n                _build_external_cosmetics()',
        'if not target_path.begins_with(SUBMITTED_CHARACTER_ROOT) and not target_path.begins_with(ARA3D_CHARACTER_ROOT):\n                _build_external_cosmetics()',
        "skip modular cosmetics on Ara3D selected model",
    )
    text = replace_once(
        text,
        '        scale = body_scale * EXTERNAL_MODEL_GAME_HEIGHT_SCALE\n',
        '        var model_height_scale := 1.0 if current_external_model_path.begins_with(ARA3D_CHARACTER_ROOT) else EXTERNAL_MODEL_GAME_HEIGHT_SCALE\n        scale = body_scale * model_height_scale\n',
        "Ara3D real-world human scale",
    )
    write(path, text)

def patch_player_ui() -> None:
    path = ROOT / "scripts/systems/player_experience_ui.gd"
    text = path.read_text(encoding="utf-8")
    start = text.index("func _show_character() -> void:")
    end = text.index("func _option(", start)
    new_show = '''func _show_character() -> void:
    _clear()
    _appearance_controls.clear()
    _title("إنشاء الشخصية", "اختر مظهراً كاملاً جاهزاً أو خصّص تفاصيل الشخصية بنفسك.")
    var gender_select := OptionButton.new()
    gender_select.add_item("ذكر")
    gender_select.set_item_metadata(0, "male")
    gender_select.add_item("أنثى")
    gender_select.set_item_metadata(1, "female")
    gender_select.custom_minimum_size.y = 48
    gender_select.item_selected.connect(func(i: int): _gender = str(gender_select.get_item_metadata(i)))
    _body.add_child(gender_select)
    _appearance_controls["gender"] = gender_select
    var preset_options := _ara3d_character_options()
    var selected_preset := str(_outfit.get("character_model_id", "custom"))
    var preset_found := false
    for option in preset_options:
        if str(option[1]) == selected_preset:
            preset_found = true
            break
    if not preset_found:
        _outfit.erase("character_model_id")
        selected_preset = "custom"
    var model_select := _option("المظهر الكامل", preset_options, selected_preset)
    model_select.item_selected.connect(func(i: int):
        var model_id := str(model_select.get_item_metadata(i))
        if model_id == "custom":
            _outfit.erase("character_model_id")
        else:
            _outfit["character_model_id"] = model_id
        _set_preset_controls_disabled(model_id != "custom")
    )
    var preset_hint := Label.new()
    preset_hint.text = "المظهر الجاهز يبدّل الشخصية والملابس دفعة واحدة؛ اختر المظهر القابل للتخصيص لتعديل التفاصيل منفردة."
    preset_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    preset_hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    preset_hint.add_theme_color_override("font_color", MUTED)
    _body.add_child(preset_hint)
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
    _option_outfit("الملابس العلوية", "top", [["سترة حضرية","street_jacket"],["قميص","shirt"],["هودي","hoodie"],["سترة بدون أكمام","vest"]])
    _option_outfit("البنطال", "bottom", [["جينز","denim"],["عملي","cargo"],["رسمي","formal"]])
    _option_outfit("الأحذية", "shoes", [["رياضية","sneakers"],["جلدية","leather"],["عملية","boots"]])
    _option_outfit("القبعة", "hat", [["بدون","none"],["قبعة","cap"],["صوفية","beanie"]])
    _option_outfit("الإكسسوار", "accessory", [["بدون","none"],["نظارات","glasses"],["ساعة","watch"]])
    _set_preset_controls_disabled(selected_preset != "custom")
    _button("حفظ الشخصية والدخول إلى المدينة", func():
        var err := ApiClient.save_character_appearance(_gender, _skin, _hair, _hair_color, _outfit.duplicate(true))
        if err != OK: _message("تعذر حفظ المظهر: " + str(err))
    , true)
    _status_line()

func _ara3d_character_options() -> Array:
    var options: Array = [["المظهر القابل للتخصيص", "custom"]]
    var file := FileAccess.open("res://data/ara3d_character_catalog.json", FileAccess.READ)
    if file == null:
        return options
    var parsed = JSON.parse_string(file.get_as_text())
    if typeof(parsed) != TYPE_DICTIONARY:
        return options
    for entry in parsed.get("characters", []):
        var ident := str(entry.get("id", "")).strip_edges()
        var file_name := str(entry.get("file", ident + ".glb"))
        if not ident.is_empty() and ResourceLoader.exists("res://assets/models/characters/ara3d/" + file_name):
            options.append([str(entry.get("label_ar", ident)), ident])
    return options

func _set_preset_controls_disabled(disabled: bool) -> void:
    for control in _appearance_controls.values():
        var option := control as OptionButton
        if option != null:
            option.disabled = disabled

'''
    text = text[:start] + new_show + text[end:]
    old = '''func _option_outfit(title: String, slot: String, choices: Array) -> void:
    var select := _option(title, choices, str(_outfit.get(slot, "none")))
    select.item_selected.connect(func(i: int): _outfit[slot] = str(select.get_item_metadata(i)))
'''
    new = '''func _option_outfit(title: String, slot: String, choices: Array) -> OptionButton:
    var select := _option(title, choices, str(_outfit.get(slot, "none")))
    _appearance_controls[slot] = select
    select.item_selected.connect(func(i: int): _outfit[slot] = str(select.get_item_metadata(i)))
    return select
'''
    text = replace_once(text, old, new, "outfit controls registry")
    write(path, text)

def patch_backend() -> None:
    path = ROOT / "backend/app/main.py"
    text = path.read_text(encoding="utf-8")
    anchor = '@app.put("/character/appearance")\n'
    helper = '''def _load_ara3d_character_ids() -> set[str]:
    catalog_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "ara3d_character_catalog.json"))
    try:
        with open(catalog_path, "r", encoding="utf-8") as handle:
            catalog = json.load(handle)
        return {str(item.get("id", "")) for item in catalog.get("characters", []) if str(item.get("id", ""))}
    except (OSError, ValueError, TypeError):
        return set()

ARA3D_CHARACTER_IDS = _load_ara3d_character_ids()

'''
    text = replace_once(text, anchor, helper + anchor, "backend Ara3D catalog whitelist")
    text = replace_once(
        text,
        '    allowed_slots={"top","bottom","shoes","accessory","hat","body_type","age_group"}\n',
        '    allowed_slots={"top","bottom","shoes","accessory","hat","body_type","age_group","character_model_id"}\n    model_id = str(data.outfit.get("character_model_id", "")).strip()\n    if model_id and model_id not in ARA3D_CHARACTER_IDS: raise HTTPException(400, "Unknown character preset")\n',
        "backend allowed character preset",
    )
    write(path, text)

def patch_android_ci() -> None:
    path = ROOT / ".github/workflows/android-build.yml"
    text = path.read_text(encoding="utf-8")
    text = replace_once(
        text,
        "          python tests/test_mint_cc0_asset_integration.py\n",
        "          python tests/test_mint_cc0_asset_integration.py\n          python tests/test_ara3d_character_batch.py\n",
        "Ara3D character asset CI test",
    )
    write(path, text)

def main() -> None:
    patch_crowd()
    patch_main()
    patch_character_visual()
    patch_player_ui()
    patch_backend()
    patch_android_ci()
    print("Integrated Ara3D 49-model library into crowd, character creation, player visuals and backend validation.")

if __name__ == "__main__":
    main()
