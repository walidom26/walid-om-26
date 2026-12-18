extends RefCounted
class_name WisePropertyFurnitureCatalog
## Verified in-repository furniture assets. Prices are game-economy values (WC$).

const ROOT := "res://assets/models/user_pack/vinish_interior_furniture/"
const ITEMS := {
    "SOFA_TUFTED_LEATHER": {"id":"SOFA_TUFTED_LEATHER","name":"أريكة جلدية فاخرة","category":"sofas","scene":ROOT+"sofas/tufted-leather-sofa.glb","price":18500,"room":"living_room","scale":1.0},
    "SOFA_CURVED_VELVET": {"id":"SOFA_CURVED_VELVET","name":"أريكة مخملية منحنية","category":"sofas","scene":ROOT+"sofas/curved-velvet-sofa.glb","price":22000,"room":"living_room","scale":1.0},
    "SOFA_CORNER": {"id":"SOFA_CORNER","name":"أريكة زاوية عصرية","category":"sofas","scene":ROOT+"sofas/corner-sofa.glb","price":24500,"room":"living_room","scale":1.0},
    "SOFA_MODULAR": {"id":"SOFA_MODULAR","name":"أريكة معيارية واسعة","category":"sofas","scene":ROOT+"sofas/modular-sofa.glb","price":28000,"room":"living_room","scale":1.0},
    "SOFA_RECLINER": {"id":"SOFA_RECLINER","name":"أريكة استرخاء","category":"sofas","scene":ROOT+"sofas/recliner-sofa.glb","price":16500,"room":"living_room","scale":1.0},
    "SOFA_TWO_SEAT": {"id":"SOFA_TWO_SEAT","name":"أريكة مقعدين","category":"sofas","scene":ROOT+"sofas/two-seat-sofa.glb","price":12500,"room":"living_room","scale":1.0},
    "SOFA_MID_CENTURY": {"id":"SOFA_MID_CENTURY","name":"أريكة منتصف القرن","category":"sofas","scene":ROOT+"sofas/mid-century-sofa.glb","price":17500,"room":"living_room","scale":1.0},
    "SOFA_CAMELBACK": {"id":"SOFA_CAMELBACK","name":"أريكة كلاسيكية","category":"sofas","scene":ROOT+"sofas/camelback-sofa.glb","price":19500,"room":"living_room","scale":1.0},
    "SOFA_CHAISE": {"id":"SOFA_CHAISE","name":"كرسي استرخاء طويل","category":"sofas","scene":ROOT+"sofas/chaise-longue.glb","price":14500,"room":"bedroom","scale":1.0},
    "SOFA_BED": {"id":"SOFA_BED","name":"أريكة تتحول إلى سرير","category":"sofas","scene":ROOT+"sofas/sofa-bed.glb","price":21000,"room":"bedroom","scale":1.0},
    "CHAIR_GAMING": {"id":"CHAIR_GAMING","name":"كرسي ألعاب احترافي","category":"chairs","scene":ROOT+"chairs/gaming-chair.glb","price":8500,"room":"office","scale":1.0},
    "CHAIR_DIRECTOR": {"id":"CHAIR_DIRECTOR","name":"كرسي مدير تنفيذي","category":"chairs","scene":ROOT+"chairs/director-chair.glb","price":9200,"room":"office","scale":1.0},
    "CHAIR_WINGBACK": {"id":"CHAIR_WINGBACK","name":"كرسي جناحي فاخر","category":"chairs","scene":ROOT+"chairs/wingback-chair.glb","price":11200,"room":"living_room","scale":1.0},
    "CHAIR_PAPASAN": {"id":"CHAIR_PAPASAN","name":"كرسي باباسان","category":"chairs","scene":ROOT+"chairs/papasan-chair.glb","price":7800,"room":"living_room","scale":1.0},
    "CHAIR_BENTWOOD": {"id":"CHAIR_BENTWOOD","name":"كرسي خشبي منحني","category":"chairs","scene":ROOT+"chairs/bentwood-chair.glb","price":4200,"room":"dining_room","scale":1.0},
    "CHAIR_WINDSOR": {"id":"CHAIR_WINDSOR","name":"كرسي وندسور","category":"chairs","scene":ROOT+"chairs/windsor-chair.glb","price":5100,"room":"dining_room","scale":1.0},
    "TABLE_COFFEE": {"id":"TABLE_COFFEE","name":"طاولة قهوة","category":"tables","scene":"res://assets/models/external/polyhaven/CoffeeTable_01/CoffeeTable_01_2k.gltf","price":7200,"room":"living_room","scale":1.0},
    "TABLE_WOODEN": {"id":"TABLE_WOODEN","name":"طاولة طعام خشبية","category":"tables","scene":"res://assets/models/external/polyhaven/WoodenTable_01/WoodenTable_01_2k.gltf","price":11500,"room":"dining_room","scale":1.0},
    "TABLE_SIDE": {"id":"TABLE_SIDE","name":"طاولة جانبية","category":"tables","scene":"res://assets/models/external/polyhaven/side_table_01/side_table_01_2k.gltf","price":3900,"room":"bedroom","scale":1.0},
    "TABLE_EXECUTIVE": {"id":"TABLE_EXECUTIVE","name":"مكتب تنفيذي","category":"desks","scene":"res://assets/models/external/polyhaven/metal_office_desk/metal_office_desk_2k.gltf","price":16500,"room":"office","scale":1.0},
    "DESK_SCHOOL": {"id":"DESK_SCHOOL","name":"مكتب دراسة","category":"desks","scene":"res://assets/models/external/polyhaven/SchoolDesk_01/SchoolDesk_01_2k.gltf","price":6800,"room":"office","scale":1.0},
    "CABINET_MODERN": {"id":"CABINET_MODERN","name":"خزانة عصرية","category":"storage","scene":"res://assets/models/external/polyhaven/modern_wooden_cabinet/modern_wooden_cabinet_2k.gltf","price":13200,"room":"bedroom","scale":1.0},
    "CABINET_DRAWER": {"id":"CABINET_DRAWER","name":"خزانة أدراج","category":"storage","scene":"res://assets/models/external/polyhaven/drawer_cabinet/drawer_cabinet_2k.gltf","price":9400,"room":"office","scale":1.0},
    "CABINET_MINIBAR": {"id":"CABINET_MINIBAR","name":"خزانة ميني بار فندقية","category":"storage","scene":"res://assets/models/user_pack/hotel_interior/minibar-cabinet.glb","price":15500,"room":"kitchen","scale":1.0},
    "LAMP_DESK": {"id":"LAMP_DESK","name":"مصباح مكتب","category":"lighting","scene":"res://assets/models/external/polyhaven/desk_lamp_arm_01/desk_lamp_arm_01_2k.gltf","price":3200,"room":"office","scale":1.0},
    "LAMP_CEILING": {"id":"LAMP_CEILING","name":"مصباح سقفي حديث","category":"lighting","scene":"res://assets/models/external/polyhaven/modern_ceiling_lamp_01/modern_ceiling_lamp_01_2k.gltf","price":5600,"room":"living_room","scale":1.0},
    "BED_KING": {"id":"BED_KING","name":"سرير كينج فندقي","category":"beds","scene":"res://assets/models/user_pack/hotel_interior/hotel-king-bed.glb","price":32000,"room":"bedroom","scale":1.0},
    "BED_HOSPITAL": {"id":"BED_HOSPITAL","name":"سرير طبي","category":"beds","scene":"res://assets/models/generated/interiors/hospital_patient_bed.glb","price":28500,"room":"bedroom","scale":1.0}
}

static func get_catalog() -> Array[Dictionary]:
    var result: Array[Dictionary] = []
    for entry in ITEMS.values():
        result.append(entry.duplicate(true))
    result.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return str(a.get("category","")) < str(b.get("category","")))
    return result

static func get_entry(item_id: String) -> Dictionary:
    return (ITEMS.get(item_id, {}) as Dictionary).duplicate(true)

static func has_item(item_id: String) -> bool:
    return ITEMS.has(item_id)
