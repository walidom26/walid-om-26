extends Resource
class_name FactionData
## Shared faction identifiers and rank-gated action policy. Server remains authoritative.

const FACTIONS := {
    "civilian": {"name":"مواطن","color":"#AAB2BD"},
    "police": {"name":"الشرطة","color":"#0088FF"},
    "republican_guard": {"name":"الحرس الجمهوري","color":"#2B303A"},
    "army": {"name":"الجيش","color":"#00C853"},
    "ems": {"name":"الطب والإسعاف","color":"#FF1744"},
    "gang": {"name":"العصابات","color":"#FF6D00"}
}
const MAX_RANK := 13
const PERMISSION_MIN_RANK := {
    "police_hq": 1, "police_vehicle": 2, "police_armory": 3, "police_custody": 4,
    "guard_site": 0, "guard_vehicle": 3, "guard_armory": 4, "guard_checkpoint": 2,
    "army_base": 0, "army_vehicle": 2, "army_armory": 3,
    "ems_duty": 0, "ems_ambulance": 2, "ems_treatment": 1,
    "gang_hq": 1, "gang_garage": 2, "gang_turf": 3
}

static func faction_name(faction_id: String) -> String:
    var data: Dictionary = FACTIONS.get(faction_id, FACTIONS["civilian"])
    return str(data.get("name", "مواطن"))

static func minimum_rank(permission_key: String) -> int:
    return int(PERMISSION_MIN_RANK.get(permission_key, 0))
