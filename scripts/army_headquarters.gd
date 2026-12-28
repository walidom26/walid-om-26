extends RefCounted
const INTERIOR_FURNITURE = preload("res://scripts/systems/faction_interior_furniture.gd")
const INTERACTION_ZONE_CATALOG = preload("res://scripts/systems/interaction_zone_catalog.gd")
const FLOOR_HEIGHT := 4.0
const OLIVE := Color(0.28,0.42,0.25)
const SAND := Color(0.58,0.53,0.39)
const DARK := Color(0.08,0.13,0.12)
const MARK := Color(0.86,0.66,0.20)
static func build(root: Node3D, offset: Vector3) -> Array[Dictionary]:
    var points: Array[Dictionary] = []
    for floor in range(3):
        var y := float(floor) * FLOOR_HEIGHT
        _part(root, "ArmyFloor_%d" % floor, offset + Vector3(0,y,0), Vector3(34,0.25,28), SAND, true)
        _part(root, "ArmyBack_%d" % floor, offset + Vector3(0,y+1.9,-13.8), Vector3(34,3.8,0.3), DARK, true)
        _part(root, "ArmyLeft_%d" % floor, offset + Vector3(-16.8,y+1.9,0), Vector3(0.3,3.8,28), DARK, true)
        _part(root, "ArmyRight_%d" % floor, offset + Vector3(16.8,y+1.9,0), Vector3(0.3,3.8,28), DARK, true)
        _part(root, "ArmyFrontL_%d" % floor, offset + Vector3(-11,y+1.9,13.8), Vector3(11,3.8,0.3), DARK, true)
        _part(root, "ArmyFrontR_%d" % floor, offset + Vector3(11,y+1.9,13.8), Vector3(11,3.8,0.3), DARK, true)
        _label(root, offset + Vector3(0,y+3.25,-13.2), ["الطابق 0 | البوابة والميادين","الطابق 1 | العمليات والمستودع","الطابق 2 | القيادة العليا"][floor], 34, Color(0.95,0.82,0.46))
        for x in [-10.0,0.0,10.0]:
            var light := OmniLight3D.new(); light.position = offset + Vector3(x,y+3.1,0); light.light_color = Color(0.85,0.74,0.42); light.light_energy = 0.55; light.omni_range = 7; light.shadow_enabled = false; root.add_child(light)
    _add_exterior_facade(root, offset)
    _label(root, offset + Vector3(-10,2.7,-10), "بوابة التفتيش والحراسة", 24, Color(0.83,0.92,0.78))
    for slot in range(5):
        var x := -11.5 + slot * 5.7
        _part(root,"ArmyParking_%d"%slot,offset+Vector3(x,0.04,-5.2),Vector3(4.2,0.06,8.4),Color(0.12,0.20,0.17),false)
        if slot < 3: _part(root,"ArmyVehicle_%d"%slot,offset+Vector3(x,0.55,-5.2),Vector3(2.2,0.8,4.4),Color(0.18,0.27,0.20),false)
    _label(root, offset+Vector3(0,2.3,-10.5), "قاعة التدريب والاختبارات", 22, Color(0.92,0.90,0.78))
    for row in range(2):
        for col in range(6): _part(root,"TrainingSeat",offset+Vector3(-6+col*2.4,0.55,-6+row*1.4),Vector3(1.2,0.8,0.8),OLIVE,false)
    _label(root, offset+Vector3(10,2.3,5.8), "ميدان التدريب البدني", 21, Color(0.92,0.90,0.78))
    for i in range(6): _part(root,"TrainingTarget",offset+Vector3(7+(i%3)*2.4,1.1,8+(i/3)*2.0),Vector3(0.8,2.0,0.18),Color(0.64,0.16,0.12),false)
    _label(root, offset+Vector3(-10,FLOOR_HEIGHT+2.7,-10.5), "مركز العمليات", 25, Color(0.80,0.91,0.95))
    for i in range(6): _desk(root,offset+Vector3(-11+(i%3)*11,FLOOR_HEIGHT,-6+(i/3)*5),Color(0.16,0.24,0.22))
    # Armory is deliberately on the ground floor beside the vehicle-ready route.
    # A real collision-backed enclosure keeps the public lobby and training area separate.
    _part(root,"ArmyArmoryBackWall",offset+Vector3(10,1.9,-10.2),Vector3(8.2,3.8,0.24),DARK,true)
    _part(root,"ArmyArmoryLeftWall",offset+Vector3(6.0,1.9,-7.1),Vector3(0.24,3.8,6.2),DARK,true)
    _part(root,"ArmyArmoryRightWall",offset+Vector3(14.0,1.9,-7.1),Vector3(0.24,3.8,6.2),DARK,true)
    _part(root,"ArmyArmoryFrontLeft",offset+Vector3(7.7,1.9,-4.0),Vector3(3.2,3.8,0.24),DARK,true)
    _part(root,"ArmyArmoryFrontRight",offset+Vector3(12.3,1.9,-4.0),Vector3(3.2,3.8,0.24),DARK,true)
    _part(root,"ArmyArmoryDoorHeader",offset+Vector3(10,3.55,-4.0),Vector3(3.2,0.28,0.3),MARK,false)
    _part(root,"ArmyArmoryDoorFrameLeft",offset+Vector3(8.35,1.9,-4.0),Vector3(0.18,3.8,0.3),MARK,false)
    _part(root,"ArmyArmoryDoorFrameRight",offset+Vector3(11.65,1.9,-4.0),Vector3(0.18,3.8,0.3),MARK,false)
    _label(root,offset+Vector3(10,3.25,-4.35),"مستودع المعدات | دخول مصرح",18,Color(0.95,0.82,0.46))
    for i in range(6):
        var locker_x := 7.5 + float(i % 3) * 2.5
        var locker_z := -8.8 + float(i / 3) * 2.0
        _part(root,"ArmyArmoryLocker_%d" % i,offset+Vector3(locker_x,1.1,locker_z),Vector3(1.7,2.0,0.5),DARK,false)
        _part(root,"ArmyArmoryLockerHandle_%d" % i,offset+Vector3(locker_x+0.72,1.1,locker_z+0.27),Vector3(0.08,0.55,0.08),MARK,false)
    _label(root, offset+Vector3(0,FLOOR_HEIGHT*2+2.7,-10.8), "مكتب قائد الجيش ونواب القيادة", 25, Color(0.95,0.82,0.46))
    for x in [-10,0,10]: _desk(root,offset+Vector3(x,FLOOR_HEIGHT*2,-4),Color(0.29,0.22,0.14))
    _label(root, offset+Vector3(0,FLOOR_HEIGHT*2+2.3,6), "غرفة الإحاطة والتصاريح", 21, Color(0.90,0.88,0.74))
    _part(root,"BriefingTable",offset+Vector3(0,FLOOR_HEIGHT*2+0.6,5),Vector3(12,1.1,2.5),Color(0.22,0.29,0.23),false)
    _marker(root,points,offset+Vector3(0,0.08,11.5),"الخروج من القاعدة","exit")
    _marker(root,points,offset+Vector3(-10,0.08,4.5),"بدء/إنهاء الدوام","duty")
    _marker(root,points,offset+Vector3(0,0.08,-8.0),"طلب الانضمام والتدريب","training")
    _marker(root,points,offset+Vector3(10,0.08,4.5),"استلام مركبة عسكرية","vehicle")
    _marker(root,points,offset+Vector3(-10,FLOOR_HEIGHT+0.08,7.0),"لوحة المهام والعمليات","missions")
    _marker(root,points,offset+Vector3(10,0.08,-3.2),"مستودع المعدات","armory")
    _marker(root,points,offset+Vector3(0,FLOOR_HEIGHT+0.08,-7.5),"سجل الخدمة والانضباط","records")
    _marker(root,points,offset+Vector3(0,FLOOR_HEIGHT*2+0.08,7.0),"مكتب القيادة والتعيينات","leadership")
    _marker(root,points,offset+Vector3(15,FLOOR_HEIGHT*2+0.08,0),"المصعد","elevator")
    INTERIOR_FURNITURE.decorate_faction(root, "army", offset)
    return points
static func _add_exterior_facade(root: Node3D, offset: Vector3) -> void:
    var trim := Color(0.12,0.20,0.15)
    var stone := Color(0.66,0.61,0.47)
    var glass := Color(0.13,0.25,0.25)
    for floor in range(3):
        var y := float(floor) * FLOOR_HEIGHT
        _part(root,"ArmyFacadeBelt_%d"%floor,offset+Vector3(0,y+3.72,13.98),Vector3(34.2,0.22,0.42),trim,false)
        for x in [-14,-7,0,7,14]:
            _part(root,"ArmyFacadePier_%d"%floor,offset+Vector3(x,y+1.9,14.0),Vector3(0.32,3.7,0.44),stone,false)
        for x in [-8,-4,0,4,8]:
            _part(root,"ArmyFrontWindow_%d"%floor,offset+Vector3(x,y+2.0,13.62),Vector3(3.0,2.35,0.07),glass,false)
            _part(root,"ArmyWindowMullion_%d"%floor,offset+Vector3(x,y+2.0,13.55),Vector3(0.08,2.4,0.08),stone,false)
    _part(root,"ArmyEntranceCanopy",offset+Vector3(0,4.05,15.0),Vector3(12,0.3,2.4),trim,false)
    for x in [-5.3,5.3]: _part(root,"ArmyEntranceColumn",offset+Vector3(x,2.0,14.7),Vector3(0.42,4.0,0.5),stone,false)
    _part(root,"ArmyRoofParapet",offset+Vector3(0,10.2,0),Vector3(34.5,0.5,28.5),trim,false)
    _part(root,"ArmySignBacking",offset+Vector3(0,8.4,14.02),Vector3(13,1.0,0.2),DARK,false)
    _label(root,offset+Vector3(0,8.25,13.86),"القيادة العامة للقوات المسلحة",27,Color(0.94,0.84,0.57))

static func _marker(root:Node3D,points:Array[Dictionary],pos:Vector3,title:String,action:String)->void:
    var faction_id := "" if action == "exit" else "army"
    var permission_key := ""
    var minimum_rank := 1
    match action:
        "vehicle":
            permission_key = "army_vehicle"; minimum_rank = 2
        "armory":
            permission_key = "army_armory"; minimum_rank = 1
        "leadership":
            permission_key = "army_command"; minimum_rank = 10
        "missions", "duty", "training", "records", "elevator":
            permission_key = "army_base"; minimum_rank = 1
    var payload := {"faction":"army","point_index":points.size()}
    INTERACTION_ZONE_CATALOG.make_custom_zone(root, "ArmyInteraction_" + action + "_" + str(points.size()), title, action, Color("#00C853"), faction_id, minimum_rank, permission_key, pos, payload, "A")
    points.append({"position":pos,"title":title,"action":action})
static func _part(root:Node3D,n:String,pos:Vector3,size:Vector3,color:Color,collision:bool)->void:
    var body:=StaticBody3D.new() if collision else Node3D.new(); body.name=n; body.position=pos
    var mi:=MeshInstance3D.new(); var mesh:=BoxMesh.new(); mesh.size=size; mi.mesh=mesh; var mat:=StandardMaterial3D.new(); mat.albedo_color=color; mat.roughness=0.46; mi.material_override=mat; body.add_child(mi)
    if collision: var shape:=CollisionShape3D.new(); var box:=BoxShape3D.new(); box.size=size; shape.shape=box; body.add_child(shape)
    root.add_child(body)
static func _label(root:Node3D,pos:Vector3,text:String,size:int,color:Color)->void:
    var l:=Label3D.new(); l.text=text; l.position=pos; l.font_size=size; l.outline_size=5; l.modulate=color; root.add_child(l)
static func _desk(root:Node3D,pos:Vector3,color:Color)->void: _part(root,"ArmyDesk",pos+Vector3(0,1,0),Vector3(3.4,1,1.2),color,false)
