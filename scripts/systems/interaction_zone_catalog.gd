extends RefCounted
class_name InteractionZoneCatalog

const FACTION_DATA_SCRIPT = preload("res://scripts/factions/faction_data.gd")
## Data templates for consistent colors, labels and local permission hints.

const CATEGORIES := {
    "police": {"color":"#0088FF","faction":"police","actions":[
        {"id":"police_hq_entry","title":"مركز الشرطة","action":"police_hq","permission":"police_hq","rank":1},
        {"id":"police_elevator","title":"مصعد مركز الشرطة","action":"police_elevator","permission":"police_hq","rank":1},
        {"id":"police_vehicle","title":"مرآب الشرطة","action":"police_vehicle","permission":"police_vehicle","rank":2},
        {"id":"police_armory","title":"تجهيز الشرطة","action":"police_armory","permission":"police_armory","rank":3},
        {"id":"police_custody","title":"مكتب الاحتجاز","action":"police_custody","permission":"police_custody","rank":4}
    ]},
    "guard": {"color":"#2B303A","faction":"republican_guard","actions":[
        {"id":"guard_gate","title":"بوابة الحرس الجمهوري","action":"guard_gate","permission":"guard_site","rank":0},
        {"id":"guard_vehicle","title":"مرآب الحرس","action":"guard_vehicle","permission":"guard_vehicle","rank":3},
        {"id":"guard_armory","title":"مستودع الحرس","action":"guard_armory","permission":"guard_armory","rank":4},
        {"id":"guard_checkpoint","title":"نقطة التفتيش","action":"guard_checkpoint","permission":"guard_checkpoint","rank":2}
    ]},
    "army": {"color":"#00C853","faction":"army","actions":[
        {"id":"army_gate","title":"بوابة القاعدة العسكرية","action":"army_gate","permission":"army_base","rank":0},
        {"id":"army_vehicle","title":"مرآب الجيش","action":"army_vehicle","permission":"army_vehicle","rank":2},
        {"id":"army_armory","title":"مخزن عتاد الجيش","action":"army_armory","permission":"army_armory","rank":3},
        {"id":"weapon_shop","title":"متجر الأسلحة والذخيرة","action":"weapon_shop","permission":"","rank":1}
    ]},
    "ems": {"color":"#FF1744","faction":"ems","actions":[
        {"id":"ems_duty","title":"تسجيل مناوبة الإسعاف","action":"ems_duty","permission":"ems_duty","rank":0},
        {"id":"ems_ambulance","title":"مرآب الإسعاف","action":"ems_ambulance","permission":"ems_ambulance","rank":2},
        {"id":"ems_treatment","title":"نقطة العلاج","action":"ems_treatment","permission":"ems_treatment","rank":1},
        {"id":"appearance_clinic","title":"عيادة التجميل","action":"appearance_clinic","permission":"","rank":1}
    ]},
    "gang": {"color":"#FF6D00","faction":"gang","actions":[
        {"id":"gang_hq","title":"مقر العصابة","action":"gang_hq","permission":"gang_hq","rank":1},
        {"id":"gang_garage","title":"مرآب العصابة","action":"gang_garage","permission":"gang_garage","rank":2},
        {"id":"gang_turf","title":"منطقة السيطرة","action":"gang_turf","permission":"gang_turf","rank":3},
        {"id":"gang_vault","title":"خزنة العصابة","action":"gang_vault","permission":"gang_hq","rank":1}
    ]},
    "commerce": {"color":"#FFD600","faction":"","actions":[
        {"id":"bar_stage","title":"المسرح والمايك","action":"bar_stage","permission":"","rank":1},
        {"id":"vehicle_market","title":"معرض السيارات","action":"vehicle_market","permission":"","rank":1},
        {"id":"auction","title":"المزاد","action":"auction","permission":"","rank":1},
        {"id":"player_trade","title":"التبادل الآمن","action":"player_trade","permission":"","rank":1},
        {"id":"barber_shop","title":"صالون الحلاقة","action":"barber_shop","permission":"","rank":1}
    ]}
}

static func make_zone(parent: Node, zone_id: String, category: String, action_index: int, world_position: Vector3) -> Area3D:
    if not CATEGORIES.has(category):
        push_warning("Unknown interaction zone category: " + category)
        return null
    var actions: Array = CATEGORIES[category]["actions"]
    if action_index < 0 or action_index >= actions.size():
        push_warning("Invalid interaction action index for category: " + category)
        return null
    var action: Dictionary = actions[action_index]
    var zone := load("res://scenes/zones/InteractionZone.tscn").instantiate() as Area3D
    zone.name = zone_id
    zone.set("zone_id", StringName(zone_id))
    zone.set("zone_title", str(action["title"]))
    zone.set("action_key", StringName(str(action["action"])))
    zone.set("required_faction", str(CATEGORIES[category]["faction"]))
    zone.set("minimum_rank", int(action["rank"]))
    zone.set("permission_key", str(action["permission"]))
    zone.set("zone_color", Color(str(CATEGORIES[category]["color"])))
    zone.set("icon_text", _icon_for(category))
    parent.add_child(zone)
    zone.global_position = world_position
    return zone

static func _icon_for(category: String) -> String:
    match category:
        "police": return "P"
        "guard": return "G"
        "army": return "A"
        "ems": return "+"
        "gang": return "!"
        "commerce": return "$"
        _: return "E"


static func make_custom_zone(parent: Node, zone_id: String, title: String, action: String, color: Color, faction_id: String, minimum_rank: int, permission_key: String, world_position: Vector3, payload: Dictionary = {}, icon: String = "E") -> Area3D:
    var zone := load("res://scenes/zones/InteractionZone.tscn").instantiate() as Area3D
    zone.name = zone_id
    zone.set("zone_id", StringName(zone_id))
    zone.set("zone_title", title)
    zone.set("action_key", StringName(action))
    zone.set("required_faction", faction_id)
    zone.set("minimum_rank", clampi(minimum_rank, 0, FACTION_DATA_SCRIPT.MAX_RANK))
    zone.set("permission_key", permission_key)
    zone.set("activation_payload", payload.duplicate(true))
    zone.set("zone_color", color)
    zone.set("icon_text", icon)
    parent.add_child(zone)
    zone.global_position = world_position
    return zone
