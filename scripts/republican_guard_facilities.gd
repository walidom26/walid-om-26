extends RefCounted
const INTERIOR_FURNITURE = preload("res://scripts/systems/faction_interior_furniture.gd")
const INTERACTION_ZONE_CATALOG = preload("res://scripts/systems/interaction_zone_catalog.gd")
## هندسة مرافق الحرس فقط؛ لا تمنح صلاحية. كل الأبواب والخدمات الحساسة تتحقق من الخادم.
const GOLD := Color(0.82, 0.63, 0.20)
const GUARD := Color(0.16, 0.22, 0.19)
const MARBLE := Color(0.68, 0.67, 0.61)
const RED := Color(0.40, 0.12, 0.12)
const FLOOR_HEIGHT := 4.2
static func build_headquarters(root: Node3D, offset: Vector3) -> Array[Dictionary]:
    var points: Array[Dictionary] = []
    for floor in range(3):
        var y := float(floor) * FLOOR_HEIGHT
        _box(root, "GuardFloor_%d" % floor, offset + Vector3(0,y,0), Vector3(36,0.25,30), MARBLE, true)
        _box(root, "GuardBack_%d" % floor, offset + Vector3(0,y+2.0,-14.8), Vector3(36,4,0.3), GUARD, true)
        _box(root, "GuardLeft_%d" % floor, offset + Vector3(-17.8,y+2.0,0), Vector3(0.3,4,30), GUARD, true)
        _box(root, "GuardRight_%d" % floor, offset + Vector3(17.8,y+2.0,0), Vector3(0.3,4,30), GUARD, true)
        _label(root, offset + Vector3(0,y+3.35,-14.15), ["الطابق 0 | البوابة والمرآب والتفتيش","الطابق 1 | القيادة والعمليات والوحدات","الطابق 2 | المراسم والقيادة العليا"][floor], 32, Color(0.98,0.84,0.48))
    _add_headquarters_facade(root, offset)
    _add_separate_custody_wings(root, offset)
    # Ground-floor secured armory suite, separated from public circulation.
    _box(root,"GuardArmoryRearWall",offset+Vector3(10.4,1.75,10.7),Vector3(11.0,3.5,0.24),GUARD,true)
    _box(root,"GuardArmoryLeftWall",offset+Vector3(4.95,1.75,8.0),Vector3(0.24,3.5,5.4),GUARD,true)
    _box(root,"GuardArmoryRightWall",offset+Vector3(15.85,1.75,8.0),Vector3(0.24,3.5,5.4),GUARD,true)
    # Front partition leaves a clear, marked doorway; authorization is enforced by the server interaction.
    _box(root,"GuardArmoryFrontLeftWall",offset+Vector3(6.45,1.75,5.3),Vector3(3.0,3.5,0.24),GUARD,true)
    _box(root,"GuardArmoryFrontRightWall",offset+Vector3(14.35,1.75,5.3),Vector3(3.0,3.5,0.24),GUARD,true)
    _box(root,"GuardArmoryDoorHeader",offset+Vector3(10.4,3.25,5.3),Vector3(4.8,0.45,0.24),GOLD,false)
    _box(root,"GuardArmoryDoorFrameLeft",offset+Vector3(8.05,1.55,5.3),Vector3(0.18,3.0,0.28),GOLD,false)
    _box(root,"GuardArmoryDoorFrameRight",offset+Vector3(12.75,1.55,5.3),Vector3(0.18,3.0,0.28),GOLD,false)
    _label(root,offset+Vector3(10.4,2.65,5.05),"مستودع عتاد الحرس | دخول مصرح",17,Color(0.98,0.84,0.48))
    for i in range(5): _box(root,"GuardArmoryLocker_%02d"%i,offset+Vector3(6.3+float(i)*2.0,1.05,9.2),Vector3(1.25,2.1,0.62),Color(0.08,0.13,0.12),false)
    for i in range(5): _box(root,"GuardArmoryLockerHandle_%02d"%i,offset+Vector3(6.3+float(i)*2.0,1.05,8.86),Vector3(0.10,0.30,0.06),GOLD,false)
    _label(root, offset + Vector3(-11,2.7,-11), "بوابة الحرس ونقاط التفتيش", 23, Color(0.88,0.92,0.82))
    for slot in range(5):
        var x := -12.0 + slot * 6.0
        _box(root,"GuardMotorpool_%d"%slot,offset+Vector3(x,0.04,-1.5),Vector3(4.5,0.06,5.0),Color(0.10,0.15,0.13),false)
        if slot < 3: _box(root,"GuardVehicle_%d"%slot,offset+Vector3(x,0.65,-5),Vector3(2.4,0.9,4.6),Color(0.20,0.25,0.22),false)
    _label(root, offset+Vector3(0,2.55,7.5), "قاعة المراسم وتدريب الحماية", 22, Color(0.90,0.88,0.76))
    _label(root, offset+Vector3(-11,2.7,-11.2), "السجن المدني | الحرس الجمهوري", 20, Color(0.94,0.88,0.72))
    _label(root, offset+Vector3(11,2.7,-11.2), "السجن الحكومي | الحرس الجمهوري", 20, Color(0.94,0.88,0.72))
    for i in range(8): _box(root,"GuardCeremonySeat",offset+Vector3(-8+(i%4)*5.2,0.55,8+(i/4)*1.6),Vector3(1.6,0.8,0.8),RED,false)
    _desk(root,offset+Vector3(-11,FLOOR_HEIGHT,-5),Color(0.17,0.22,0.20))
    _desk(root,offset+Vector3(0,FLOOR_HEIGHT,-5),Color(0.17,0.22,0.20))
    _desk(root,offset+Vector3(11,FLOOR_HEIGHT,-5),Color(0.17,0.22,0.20))
    _label(root,offset+Vector3(0,FLOOR_HEIGHT+2.7,-11.5),"غرفة عمليات المواكب والحماية",25,Color(0.82,0.92,0.95))
    for i in range(6): _box(root,"GuardOpsDesk",offset+Vector3(-10+(i%3)*10,FLOOR_HEIGHT,-1+(i/3)*5),Vector3(3.5,1,1.2),GUARD,false)
    _label(root,offset+Vector3(10,FLOOR_HEIGHT+2.5,7),"مكاتب الوحدات والتصاريح",21,Color(0.90,0.87,0.72))
    _label(root,offset+Vector3(0,FLOOR_HEIGHT*2+2.8,-11.4),"قيادة الحرس الجمهوري",27,Color(0.98,0.84,0.48))
    for x in [-10,0,10]: _desk(root,offset+Vector3(x,FLOOR_HEIGHT*2,-4),Color(0.28,0.20,0.12))
    _label(root,offset+Vector3(0,FLOOR_HEIGHT*2+2.3,7),"قاعة الاجتماعات الرسمية",21,Color(0.90,0.87,0.72))
    _box(root,"GuardCouncilTable",offset+Vector3(0,FLOOR_HEIGHT*2+0.6,6),Vector3(13,1.1,2.6),Color(0.25,0.20,0.14),false)
    _marker(root,points,offset+Vector3(0,0.08,11.8),"الخروج من المقر","exit")
    _marker(root,points,offset+Vector3(-10,0.08,4.6),"بوابة الدخول والتحقق","access")
    _marker(root,points,offset+Vector3(0,0.08,-8),"الدوام والتدريب","duty_training")
    _marker(root,points,offset+Vector3(10,0.08,-1.5),"مرآب المواكب","vehicles")
    _marker(root,points,offset+Vector3(-12.7,0.08,-5.6),"إدارة السجن المدني","civilian_prison")
    _marker(root,points,offset+Vector3(5.7,0.08,-5.6),"إدارة السجن الحكومي","government_prison")
    _marker(root,points,offset+Vector3(-10,FLOOR_HEIGHT+0.08,7),"عمليات الحماية","missions")
    _marker(root,points,offset+Vector3(10,FLOOR_HEIGHT+0.08,7),"تصاريح المناطق الحساسة","permits")
    _marker(root,points,offset+Vector3(10.4,0.08,4.3),"مستودع عتاد الحرس الجمهوري","armory")
    _marker(root,points,offset+Vector3(0,FLOOR_HEIGHT+0.08,-7.5),"السجل والانضباط","records")
    _marker(root,points,offset+Vector3(0,FLOOR_HEIGHT*2+0.08,7),"القيادة والتعيينات","command")
    _marker(root,points,offset+Vector3(16,FLOOR_HEIGHT*2+0.08,0),"المصعد","elevator")
    INTERIOR_FURNITURE.decorate_faction(root, "republican_guard", offset)
    return points
static func _add_separate_custody_wings(root: Node3D, offset: Vector3) -> void:
    # Exactly two physical holding cells on the ground floor: one civilian and one government.
    for wing in range(2):
        var center_x := -9.2 if wing == 0 else 9.2
        var wing_color := Color(0.34,0.39,0.38) if wing == 0 else Color(0.34,0.36,0.43)
        var wing_name := "Civilian" if wing == 0 else "Government"
        _box(root, wing_name + "CustodyFloor", offset + Vector3(center_x,0.16,-10.5), Vector3(12.4,0.16,7.0), wing_color, true)
        _box(root, wing_name + "CustodyRearWall", offset + Vector3(center_x,1.8,-13.9), Vector3(12.4,3.6,0.28), GUARD, true)
        _box(root, wing_name + "CustodyOuterWall", offset + Vector3(center_x + (6.1 if wing == 0 else -6.1),1.8,-10.5), Vector3(0.28,3.6,7.0), GUARD, true)
        _box(root, wing_name + "CustodyDivider", offset + Vector3(center_x,1.8,-10.5), Vector3(0.20,3.6,6.8), GUARD, true)
        _box(root, wing_name + "CustodyFrontLintel", offset + Vector3(center_x,3.35,-7.0), Vector3(12.2,0.5,0.25), GOLD, true)
        var front_bar_count := 0
        for bar_index in range(17):
            var bar_x := center_x - 5.8 + float(bar_index) * 0.72
            # Keep two deliberate gate openings; every other bar is a real collider.
            if bar_index != 3 and bar_index != 12:
                var bar_name := wing_name + "CustodyFrontBar_%02d" % bar_index
                _box(
                    root,
                    bar_name,
                    offset + Vector3(bar_x, 1.65, -7.0),
                    Vector3(0.11, 3.0, 0.11),
                    GOLD,
                    true
                )
                front_bar_count += 1
        if front_bar_count != 15:
            push_error("[GuardFacilities] %s custody frontage expected 15 bars, built %d" % [wing_name, front_bar_count])
        _box(root, wing_name + "CustodyCellBenchLeft", offset + Vector3(center_x - 3.2,0.65,-12.8), Vector3(1.8,0.7,0.9), Color(0.22,0.25,0.25), false)
        _box(root, wing_name + "CustodyCellBenchRight", offset + Vector3(center_x + 3.2,0.65,-12.8), Vector3(1.8,0.7,0.9), Color(0.22,0.25,0.25), false)
        _label(root, offset + Vector3(center_x,2.7,-13.2), "حجز مدني" if wing == 0 else "حجز حكومي", 18, Color(0.96,0.88,0.67))


static func _add_headquarters_facade(root: Node3D, offset: Vector3) -> void:
    var trim := Color(0.10,0.15,0.13)
    var gold := Color(0.72,0.55,0.23)
    var glass := Color(0.12,0.22,0.21)
    for floor in range(3):
        var y := float(floor) * FLOOR_HEIGHT
        _box(root,"GuardFacadeBelt_%d"%floor,offset+Vector3(0,y+3.88,14.96),Vector3(36.3,0.2,0.4),trim,false)
        for x in [-15,-9,-3,3,9,15]:
            _box(root,"GuardFacadePier_%d"%floor,offset+Vector3(x,y+2.0,15.0),Vector3(0.3,3.8,0.42),gold,false)
        for x in [-12,-6,0,6,12]:
            _box(root,"GuardWindow_%d"%floor,offset+Vector3(x,y+2.0,14.58),Vector3(3.4,2.45,0.06),glass,false)
    _box(root,"GuardEntranceCanopy",offset+Vector3(0,4.15,16.0),Vector3(13,0.35,2.5),trim,false)
    for x in [-5.7,5.7]: _box(root,"GuardEntranceColumn",offset+Vector3(x,2.0,15.6),Vector3(0.5,4.0,0.55),gold,false)
    _box(root,"GuardRoofCoping",offset+Vector3(0,10.25,0),Vector3(36.5,0.55,30.5),trim,false)
    _box(root,"GuardSignBacking",offset+Vector3(0,8.65,14.98),Vector3(14,1.0,0.22),GUARD,false)
    _label(root,offset+Vector3(0,8.5,14.82),"القيادة العامة للحرس الجمهوري",27,Color(0.98,0.84,0.48))

static func build_palace(root: Node3D, offset: Vector3) -> Array[Dictionary]:
    var points: Array[Dictionary] = []
    _box(root,"PalaceGround",offset+Vector3(0,-0.1,0),Vector3(42,0.25,34),MARBLE,true)
    for side in [-1,1]: _box(root,"PalaceWing",offset+Vector3(side*19,3,0),Vector3(4,6,34),Color(0.72,0.67,0.55),true)
    _box(root,"PalaceBack",offset+Vector3(0,3,-16),Vector3(34,6,0.35),Color(0.55,0.48,0.37),true)
    _label(root,offset+Vector3(0,4.8,-15.5),"القصر السيادي | المنطقة المحمية",40,Color(0.98,0.84,0.48))
    _box(root,"CeremonyHall",offset+Vector3(0,0.8,-5),Vector3(16,1.4,6),Color(0.42,0.10,0.10),false)
    _label(root,offset+Vector3(0,3.0,-5),"قاعة الاستقبال والمراسم الرسمية",25,Color(0.96,0.90,0.73))
    _box(root,"OfficialOffice",offset+Vector3(-10,0.7,7),Vector3(7,1.2,5),Color(0.25,0.20,0.14),false)
    _box(root,"SecureMeeting",offset+Vector3(10,0.7,7),Vector3(7,1.2,5),Color(0.20,0.25,0.22),false)
    for x in [-15,-10,-5,0,5,10,15]: _box(root,"PalaceGuardPost",offset+Vector3(x,1.2,12),Vector3(1.3,2.4,1.3),GUARD,false)
    _label(root,offset+Vector3(0,3.1,11.2),"نقاط حراسة البوابة الداخلية",22,Color(0.88,0.92,0.82))
    _marker(root,points,offset+Vector3(0,0.08,15),"الخروج من القصر","exit")
    _marker(root,points,offset+Vector3(-12,0.08,7),"تصريح القصر","palace_permit")
    _marker(root,points,offset+Vector3(0,0.08,-5),"قاعة المراسم","ceremony")
    _marker(root,points,offset+Vector3(12,0.08,7),"حراسة الشخصية الرسمية","protect_person")
    return points
static func _marker(root:Node3D,points:Array[Dictionary],pos:Vector3,title:String,action:String)->void:
    var faction_id := "" if action == "exit" else "republican_guard"
    var permission_key := "guard_site"
    var minimum_rank := 0
    match action:
        "access", "palace_permit":
            permission_key = "guard_checkpoint"; minimum_rank = 2
        "armory":
            permission_key = "guard_site"; minimum_rank = 1
        "vehicles":
            permission_key = "guard_vehicle"; minimum_rank = 3
        "missions":
            permission_key = "guard_site"; minimum_rank = 3
        "records":
            permission_key = "guard_site"; minimum_rank = 5
        "permits":
            permission_key = "guard_checkpoint"; minimum_rank = 4
        "civilian_prison", "government_prison":
            permission_key = "guard_custody"; minimum_rank = 4
        "command":
            permission_key = "guard_command"; minimum_rank = 10
    var payload := {"faction":"republican_guard","point_index":points.size()}
    INTERACTION_ZONE_CATALOG.make_custom_zone(root, "GuardInteraction_" + action + "_" + str(points.size()), title, action, Color("#2B303A"), faction_id, minimum_rank, permission_key, pos, payload, "G")
    points.append({"position":pos,"title":title,"action":action})
static func _box(root:Node3D,n:String,pos:Vector3,size:Vector3,color:Color,collision:bool)->void:
    var body:=StaticBody3D.new() if collision else Node3D.new(); body.name=n; body.position=pos
    var mi:=MeshInstance3D.new(); var mesh:=BoxMesh.new(); mesh.size=size; mi.mesh=mesh; var mat:=StandardMaterial3D.new(); mat.albedo_color=color; mat.roughness=0.44; mi.material_override=mat; body.add_child(mi)
    if collision:
        var collision_shape := CollisionShape3D.new()
        var box := BoxShape3D.new()
        box.size = size
        collision_shape.shape = box
        body.add_child(collision_shape)
    root.add_child(body)
static func _label(root:Node3D,pos:Vector3,text:String,size:int,color:Color)->void:
    var label:=Label3D.new(); label.text=text; label.position=pos; label.font_size=size; label.outline_size=5; label.modulate=color; root.add_child(label)
static func _desk(root:Node3D,pos:Vector3,color:Color)->void: _box(root,"GuardDesk",pos+Vector3(0,1,0),Vector3(3.4,1,1.2),color,false)
