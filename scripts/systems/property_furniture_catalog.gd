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
    "CABINET_MINIBAR": {"id":"CABINET_MINIBAR","name":"خزانة ميني بار فندقية","category":"storage","scene":"res://assets/models/user_pack/hotel_interior/خزانة ميني بار/minibar-cabinet.glb","price":15500,"room":"kitchen","scale":1.0},
    "LAMP_DESK": {"id":"LAMP_DESK","name":"مصباح مكتب","category":"lighting","scene":"res://assets/models/external/polyhaven/desk_lamp_arm_01/desk_lamp_arm_01_2k.gltf","price":3200,"room":"office","scale":1.0},
    "LAMP_CEILING": {"id":"LAMP_CEILING","name":"مصباح سقفي حديث","category":"lighting","scene":"res://assets/models/external/polyhaven/modern_ceiling_lamp_01/modern_ceiling_lamp_01_2k.gltf","price":5600,"room":"living_room","scale":1.0},
    "BED_KING": {"id":"BED_KING","name":"سرير كينج فندقي","category":"beds","scene":"res://assets/models/user_pack/hotel_interior/سرير كينج في الفندق/hotel-king-bed.glb","price":32000,"room":"bedroom","scale":1.0},
    "BED_HOSPITAL": {"id":"BED_HOSPITAL","name":"سرير طبي","category":"beds","scene":"res://assets/models/generated/interiors/hospital_patient_bed.glb","price":28500,"room":"bedroom","scale":1.0},
    "SOFA_POLYHAVEN_01": {"id":"SOFA_POLYHAVEN_01","name":"أريكة كلاسيكية فاخرة","category":"sofas","scene":"res://assets/models/external/polyhaven/Sofa_01/Sofa_01_2k.gltf","price":20500,"room":"living_room","scale":1.0},
    "SOFA_POLYHAVEN_02": {"id":"SOFA_POLYHAVEN_02","name":"أريكة عصرية مزدوجة","category":"sofas","scene":"res://assets/models/external/polyhaven/sofa_02/sofa_02_2k.gltf","price":21500,"room":"living_room","scale":1.0},
    "SOFA_CHINESE": {"id":"SOFA_CHINESE","name":"أريكة شرقية فاخرة","category":"sofas","scene":"res://assets/models/external/polyhaven/chinese_sofa/chinese_sofa_2k.gltf","price":24500,"room":"living_room","scale":1.0},
    "SOFA_PAINTED_WOODEN": {"id":"SOFA_PAINTED_WOODEN","name":"أريكة خشبية مطلية","category":"sofas","scene":"res://assets/models/external/polyhaven/painted_wooden_sofa/painted_wooden_sofa_2k.gltf","price":19800,"room":"living_room","scale":1.0},
    "ARMCHAIR_POLYHAVEN": {"id":"ARMCHAIR_POLYHAVEN","name":"كرسي بذراعين فاخر","category":"chairs","scene":"res://assets/models/external/polyhaven/ArmChair_01/ArmChair_01_2k.gltf","price":10800,"room":"living_room","scale":1.0},
    "CHAIR_BAR_ROUND": {"id":"CHAIR_BAR_ROUND","name":"كرسي بار دائري","category":"chairs","scene":"res://assets/models/external/polyhaven/bar_chair_round_01/bar_chair_round_01_2k.gltf","price":4900,"room":"kitchen","scale":1.0},
    "TABLE_WOODEN_03": {"id":"TABLE_WOODEN_03","name":"طاولة طعام خشبية عريضة","category":"tables","scene":"res://assets/models/external/polyhaven/WoodenTable_03/WoodenTable_03_2k.gltf","price":13800,"room":"dining_room","scale":1.0},
    "TABLE_INDUSTRIAL": {"id":"TABLE_INDUSTRIAL","name":"طاولة قهوة صناعية","category":"tables","scene":"res://assets/models/external/polyhaven/industrial_coffee_table/industrial_coffee_table_2k.gltf","price":8400,"room":"living_room","scale":1.0},
    "TABLE_SIDE_TALL": {"id":"TABLE_SIDE_TALL","name":"طاولة جانبية طويلة","category":"tables","scene":"res://assets/models/external/polyhaven/side_table_tall_01/side_table_tall_01_2k.gltf","price":5200,"room":"bedroom","scale":1.0},
    "CABINET_GOTHIC": {"id":"CABINET_GOTHIC","name":"خزانة كلاسيكية منحوتة","category":"storage","scene":"res://assets/models/external/polyhaven/GothicCabinet_01/GothicCabinet_01_2k.gltf","price":18500,"room":"bedroom","scale":1.0},
    "CABINET_CHINESE": {"id":"CABINET_CHINESE","name":"خزانة شرقية مزخرفة","category":"storage","scene":"res://assets/models/external/polyhaven/chinese_cabinet/chinese_cabinet_2k.gltf","price":17200,"room":"living_room","scale":1.0},
    "CABINET_PAINTED": {"id":"CABINET_PAINTED","name":"خزانة خشبية مطلية","category":"storage","scene":"res://assets/models/external/polyhaven/painted_wooden_cabinet/painted_wooden_cabinet_2k.gltf","price":14300,"room":"bedroom","scale":1.0},
    "LAMP_CHANDELIER_01": {"id":"LAMP_CHANDELIER_01","name":"ثريا فاخرة كلاسيكية","category":"lighting","scene":"res://assets/models/external/polyhaven/Chandelier_01/Chandelier_01_2k.gltf","price":12800,"room":"living_room","scale":1.0},
    "LAMP_CHANDELIER_02": {"id":"LAMP_CHANDELIER_02","name":"ثريا كريستالية حديثة","category":"lighting","scene":"res://assets/models/external/polyhaven/Chandelier_02/Chandelier_02_2k.gltf","price":15600,"room":"dining_room","scale":1.0},
    "LAMP_CHANDELIER_03": {"id":"LAMP_CHANDELIER_03","name":"ثريا سقفية ملكية","category":"lighting","scene":"res://assets/models/external/polyhaven/Chandelier_03/Chandelier_03_2k.gltf","price":18900,"room":"living_room","scale":1.0},
    "LAMP_WALL_INDUSTRIAL": {"id":"LAMP_WALL_INDUSTRIAL","name":"مصباح جداري صناعي","category":"lighting","scene":"res://assets/models/external/polyhaven/industrial_wall_lamp/industrial_wall_lamp_2k.gltf","price":4400,"room":"office","scale":1.0},
    "LAMP_HANGING": {"id":"LAMP_HANGING","name":"مصباح معلق أنيق","category":"lighting","scene":"res://assets/models/external/polyhaven/hanging_industrial_lamp/hanging_industrial_lamp_2k.gltf","price":6300,"room":"kitchen","scale":1.0},
    "PLANT_NETTLE": {"id":"PLANT_NETTLE","name":"نبتة داخلية خضراء","category":"decoration","scene":"res://assets/models/external/polyhaven/nettle_plant/nettle_plant_2k.gltf","price":2600,"room":"living_room","scale":1.0},
    "PLANT_PERIWINKLE": {"id":"PLANT_PERIWINKLE","name":"نبتة زينة مزهرة","category":"decoration","scene":"res://assets/models/external/polyhaven/periwinkle_plant/periwinkle_plant_2k.gltf","price":3100,"room":"balcony","scale":1.0},
    "TV_POLYHAVEN_02": {"id":"TV_POLYHAVEN_02","name":"شاشة تلفاز كبيرة","category":"electronics","scene":"res://assets/models/external/polyhaven/television_02/television_02_2k.gltf","price":22500,"room":"living_room","scale":1.0},
    "TV_CONSOLE_LUXURY": {"id":"TV_CONSOLE_LUXURY","name":"وحدة تلفاز خشبية فاخرة","category":"storage","scene":"res://assets/models/user_pack/hotel_interior/وحدة تلفزيون/tv-console.glb","price":16500,"room":"living_room","scale":1.0},
    "BOOKCASE_OFFICE": {"id":"BOOKCASE_OFFICE","name":"مكتبة مكتب تنفيذية","category":"storage","scene":"res://assets/models/generated/interiors/office_bookcase.glb","price":14200,"room":"office","scale":1.0},
    "MONITOR_DESKTOP": {"id":"MONITOR_DESKTOP","name":"شاشة حاسوب مكتبية","category":"electronics","scene":"res://assets/models/generated/interiors/desktop_monitor.glb","price":9200,"room":"office","scale":1.0},
    "CLOCK_WALL_INTERIOR": {"id":"CLOCK_WALL_INTERIOR","name":"ساعة حائط أنيقة","category":"decoration","scene":"res://assets/models/generated/interiors/interior_wall_clock.glb","price":3800,"room":"living_room","scale":1.0},
    "PICTURE_FRAME_FANCY_01": {"id":"PICTURE_FRAME_FANCY_01","name":"لوحة جدارية بإطار فاخر","category":"decoration","scene":"res://assets/models/external/polyhaven/fancy_picture_frame_01/fancy_picture_frame_01_2k.gltf","price":4200,"room":"living_room","scale":1.0},
    "PICTURE_FRAME_FANCY_02": {"id":"PICTURE_FRAME_FANCY_02","name":"لوحة فنية بإطار مزخرف","category":"decoration","scene":"res://assets/models/external/polyhaven/fancy_picture_frame_02/fancy_picture_frame_02_2k.gltf","price":4600,"room":"office","scale":1.0},
    "NIGHTSTAND_CLASSIC": {"id":"NIGHTSTAND_CLASSIC","name":"طاولة سرير كلاسيكية","category":"storage","scene":"res://assets/models/external/polyhaven/ClassicNightstand_01/ClassicNightstand_01_2k.gltf","price":5900,"room":"bedroom","scale":1.0,"footprint":Vector2(0.65, 0.55)},
    "COMMODE_GOTHIC": {"id":"COMMODE_GOTHIC","name":"خزانة أدراج قوطية","category":"storage","scene":"res://assets/models/external/polyhaven/GothicCommode_01/GothicCommode_01_2k.gltf","price":11900,"room":"bedroom","scale":1.0,"footprint":Vector2(1.25, 0.65)},
    "OTTOMAN_LUXURY": {"id":"OTTOMAN_LUXURY","name":"مقعد عثماني فاخر","category":"chairs","scene":"res://assets/models/external/polyhaven/Ottoman_01/Ottoman_01_2k.gltf","price":6400,"room":"living_room","scale":1.0,"footprint":Vector2(0.85, 0.85)},
    "LANTERN_CHANDELIER": {"id":"LANTERN_CHANDELIER","name":"ثريا فوانيس زخرفية","category":"lighting","scene":"res://assets/models/external/polyhaven/lantern_chandelier_01/lantern_chandelier_01_2k.gltf","price":9800,"room":"dining_room","scale":1.0,"footprint":Vector2(0.75, 0.75)},
    "PICTURE_HANGING": {"id":"PICTURE_HANGING","name":"لوحة حائط معلقة","category":"decoration","scene":"res://assets/models/external/polyhaven/hanging_picture_frame_02/hanging_picture_frame_02_2k.gltf","price":3900,"room":"bedroom","scale":1.0,"footprint":Vector2(0.8, 0.12)},
    "LAPTOP_CLASSIC": {"id":"LAPTOP_CLASSIC","name":"حاسوب محمول أنيق","category":"electronics","scene":"res://assets/models/external/polyhaven/classic_laptop/classic_laptop_2k.gltf","price":19500,"room":"office","scale":1.0,"footprint":Vector2(0.38, 0.28)},
    "COFFEE_CART": {"id":"COFFEE_CART","name":"عربة قهوة منزلية","category":"storage","scene":"res://assets/models/external/polyhaven/CoffeeCart_01/CoffeeCart_01_2k.gltf","price":8700,"room":"kitchen","scale":1.0,"footprint":Vector2(0.85, 0.55)},
    "TEA_SET": {"id":"TEA_SET","name":"طقم شاي فاخر","category":"decoration","scene":"res://assets/models/external/polyhaven/tea_set_01/tea_set_01_2k.gltf","price":2500,"room":"dining_room","scale":1.0,"footprint":Vector2(0.35, 0.28)},
    "CHAIR_MID_CENTURY": {"id":"CHAIR_MID_CENTURY","name":"كرسي استرخاء منتصف القرن","category":"chairs","scene":"res://assets/models/external/polyhaven/mid_century_lounge_chair/mid_century_lounge_chair_2k.gltf","price":9900,"room":"living_room","scale":1.0,"footprint":Vector2(0.95, 0.95)},
    "CABINET_VINTAGE": {"id":"CABINET_VINTAGE","name":"خزانة خشبية عتيقة","category":"storage","scene":"res://assets/models/external/polyhaven/vintage_cabinet_01/vintage_cabinet_01_2k.gltf","price":15100,"room":"office","scale":1.0,"footprint":Vector2(1.15, 0.65)}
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
