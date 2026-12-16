extends Node
class_name WiseArmyFactionSystem
## نظام الجيش: حالة محلية قابلة للحفظ، مع نقاط التكامل نفسها التي يستخدمها الخادم V27/V36.
signal changed(state: Dictionary)
const SAVE_PATH := "user://wise_city_army.json"
const FACTION := "army"
const RANKS := [
    {"id":"recruit","name":"مجند","min":0,"command":false},
    {"id":"private","name":"جندي","min":1,"command":false},
    {"id":"private_first_class","name":"جندي أول","min":2,"command":false},
    {"id":"specialist","name":"أخصائي","min":3,"command":false},
    {"id":"corporal","name":"عريف","min":4,"command":false},
    {"id":"sergeant","name":"رقيب","min":5,"command":false},
    {"id":"staff_sergeant","name":"رقيب أول","min":6,"command":false},
    {"id":"lieutenant","name":"ملازم","min":7,"command":false},
    {"id":"captain","name":"نقيب","min":8,"command":false},
    {"id":"major_general","name":"لواء","min":9,"command":true},
    {"id":"lieutenant_general","name":"فريق","min":10,"command":true},
    {"id":"second_deputy","name":"نائب القائد العام الثاني","min":11,"command":true},
    {"id":"first_deputy","name":"نائب القائد العام الأول","min":12,"command":true},
    {"id":"commander_in_chief","name":"القائد العام / جنرال","min":13,"command":true}

]
const UNITS := {
    "general":{"name":"القيادة العامة","min_rank":0,"uniform":"field_command","description":"إدارة عامة ومتابعة أفراد الفصيل"},
    "infantry":{"name":"المشاة","min_rank":1,"uniform":"field_green","description":"دوريات ميدانية وحراسة المحيط"},
    "training":{"name":"التدريب والتأهيل","min_rank":1,"uniform":"instructor","description":"تدريب المجندين والاختبارات"},
    "base_security":{"name":"أمن القاعدة","min_rank":1,"uniform":"security","description":"البوابات ونقاط التفتيش والحراسة"},
    "logistics":{"name":"الإمداد والتموين","min_rank":2,"uniform":"logistics","description":"المستودعات والنقل والإمداد"},
    "operations":{"name":"العمليات الخاصة","min_rank":4,"uniform":"operations","description":"التأمين والحماية والمهام عالية الخطورة"}
}
const MISSIONS := {
    "perimeter":{"title":"دورية محيط القاعدة","unit":"base_security","min_rank":1,"reward":120,"kind":"patrol"},
    "checkpoint":{"title":"تشغيل نقطة تفتيش","unit":"base_security","min_rank":1,"reward":160,"kind":"checkpoint"},
    "convoy":{"title":"تأمين قافلة إمداد","unit":"logistics","min_rank":2,"reward":240,"kind":"transport"},
    "protection":{"title":"حماية شخصية ونقل آمن","unit":"operations","min_rank":4,"reward":320,"kind":"protection"},
    "training":{"title":"جلسة تدريب عسكري","unit":"training","min_rank":1,"reward":140,"kind":"training"},
    "base_guard":{"title":"حراسة منشأة عسكرية","unit":"infantry","min_rank":1,"reward":180,"kind":"guard"}
}
const EQUIPMENT := {
    "radio":{"name":"جهاز اتصال عسكري","min_rank":0,"unit":"general","uniform":"radio"},
    "field_kit":{"name":"حقيبة ميدان","min_rank":1,"unit":"infantry","uniform":"field_kit"},
    "checkpoint_kit":{"name":"عدة نقطة تفتيش","min_rank":1,"unit":"base_security","uniform":"checkpoint"},
    "medical_kit":{"name":"حقيبة إسعاف","min_rank":1,"unit":"general","uniform":"medical"},
    "supply_crate":{"name":"صندوق إمداد","min_rank":2,"unit":"logistics","uniform":"supply"},
    "protective_gear":{"name":"معدات حماية","min_rank":4,"unit":"operations","uniform":"armor"},
    "training_kit":{"name":"عدة تدريب","min_rank":1,"unit":"training","uniform":"trainer"}
}
const VEHICLES := {
    "army_suv":{"name":"مركبة ميدانية","min_rank":2,"unit":"infantry","permit":"field_vehicle","uniform":"field_green"},
    "army_transport":{"name":"ناقلة عسكرية","min_rank":3,"unit":"logistics","permit":"logistics_transport","uniform":"logistics"},
    "army_command":{"name":"مركبة قيادة","min_rank":6,"unit":"operations","permit":"command_vehicle","uniform":"operations"},
    "army_patrol_bike":{"name":"دراجة دورية","min_rank":1,"unit":"base_security","permit":"patrol_bike","uniform":"security"}
}
var state: Dictionary = {
    "member":false,"rank":0,"unit":"general","on_duty":false,"leave_until":0,
    "uniform":"civilian","equipment":[],"vehicle_permits":[],"active_mission":"",
    "completed_missions":[],"training":{},"service_log":[],"violations":[],
    "applications":[],"last_action":""
}
func _ready() -> void: load_state()
func rank_name(index: int = -1) -> String:
    var value := int(state.rank) if index < 0 else index
    value = clampi(value, 0, RANKS.size() - 1)
    return str(RANKS[value].name)
func unit_name(id: String = "") -> String:
    return str(UNITS.get(str(state.unit if id.is_empty() else id), {"name":"غير محددة"}).name)
func has_permission(permission: String) -> bool:
    var r := int(state.rank)
    if not bool(state.member): return false
    if permission == "command": return r >= 5
    if permission == "leadership": return r >= 11
    if permission == "approve_applications" or permission == "promote" or permission == "discipline": return r >= 5
    if permission == "assign_units": return r >= 5
    if permission == "armory": return r >= 4
    if permission == "command_vehicle": return r >= 6
    if permission == "mission_operations": return r >= 4
    return true
func is_on_leave() -> bool:
    var until := int(state.leave_until)
    if until > 0 and Time.get_unix_time_from_system() >= until:
        state.leave_until = 0; state.on_duty = false; _log("انتهت الإجازة تلقائياً", "v36"); save_state()
    return int(state.leave_until) > int(Time.get_unix_time_from_system())
func apply(note: String = "") -> bool:
    if bool(state.member) or not state.applications.is_empty(): return false
    state.applications.append({"note":note,"status":"pending","created_at":Time.get_datetime_string_from_system()})
    _log("إرسال طلب انضمام", note); save_state(); return true
func review_application(index: int, approved: bool, reason: String = "") -> bool:
    if not has_permission("approve_applications") or index < 0 or index >= state.applications.size(): return false
    state.applications[index].status = "approved" if approved else "rejected"
    state.applications[index].review_reason = reason
    if approved: state.member = true; state.rank = 0; state.unit = "training"; state.uniform = "recruit"
    _log("مراجعة طلب: " + ("قبول" if approved else "رفض"), reason); save_state(); return true
func assign_unit(unit_id: String) -> bool:
    if not has_permission("assign_units") or not UNITS.has(unit_id): return false
    if int(state.rank) < int(UNITS[unit_id].min_rank): return false
    state.unit = unit_id; state.uniform = str(UNITS[unit_id].uniform); _log("تعيين وحدة", unit_id); save_state(); return true
func start_duty() -> bool:
    if not bool(state.member) or is_on_leave() or bool(state.on_duty): return false
    state.on_duty = true; _log("بدء الدوام", unit_name()); save_state(); return true
func end_duty() -> bool:
    if not bool(state.on_duty): return false
    state.on_duty = false; state.active_mission = ""; state.equipment = []; _log("إنهاء الدوام", "إرجاع العهدة"); save_state(); return true
func request_leave(seconds: int, reason: String) -> bool:
    if not bool(state.member) or state.on_duty or seconds < 60 or reason.strip_edges().length() < 5: return false
    if int(state.rank) < 11: return false
    state.leave_until = int(Time.get_unix_time_from_system()) + seconds; state.uniform = "civilian"; _log("إجازة V36", reason); save_state(); return true
func complete_training(course: String, score: int) -> bool:
    if not bool(state.member) or score < 70 or score > 100: return false
    state.training[course] = {"passed":true,"score":score,"at":Time.get_datetime_string_from_system()}; _log("اجتياز تدريب", course + ":" + str(score)); save_state(); return true
func claim_equipment(item_id: String) -> bool:
    if not bool(state.on_duty) or not EQUIPMENT.has(item_id): return false
    var item: Dictionary = EQUIPMENT[item_id]
    if int(state.rank) < int(item.min_rank) or (str(item.unit) != "general" and str(item.unit) != str(state.unit)): return false
    if item_id in state.equipment: return false
    state.equipment.append(item_id); _log("استلام معدات", item_id); save_state(); return true
func request_vehicle(vehicle_id: String) -> bool:
    if not bool(state.on_duty) or not VEHICLES.has(vehicle_id): return false
    var item: Dictionary = VEHICLES[vehicle_id]
    if int(state.rank) < int(item.min_rank) or str(item.unit) != str(state.unit): return false
    if str(item.permit) in state.vehicle_permits: return true
    state.vehicle_permits.append(item.permit); _log("تصريح مركبة", vehicle_id); save_state(); return true
func claim_mission(key: String) -> bool:
    if not bool(state.on_duty) or not MISSIONS.has(key) or not str(state.active_mission).is_empty(): return false
    var mission: Dictionary = MISSIONS[key]
    if int(state.rank) < int(mission.min_rank) or str(mission.unit) != str(state.unit): return false
    state.active_mission = key; _log("استلام مهمة", key); save_state(); return true
func complete_mission(report: String) -> int:
    if str(state.active_mission).is_empty() or report.strip_edges().length() < 8: return 0
    var key := str(state.active_mission); var mission: Dictionary = MISSIONS[key]
    state.completed_missions.append({"key":key,"report":report,"at":Time.get_datetime_string_from_system()}); state.active_mission = ""
    _log("إكمال مهمة", key + " | " + report); save_state(); return int(mission.reward)
func add_violation(title: String, severity: String, note: String) -> bool:
    if not has_permission("discipline") or title.strip_edges().is_empty(): return false
    state.violations.append({"title":title,"severity":severity,"note":note,"at":Time.get_datetime_string_from_system()}); _log("مخالفة/إجراء", title); save_state(); return true
func _log(action: String, details: String) -> void:
    state.last_action = action
    state.service_log.append({"action":action,"details":details,"at":Time.get_datetime_string_from_system()})
    if state.service_log.size() > 250: state.service_log.pop_front()
    changed.emit(state.duplicate(true))
func save_state() -> bool:
    var file := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
    if file == null: return false
    file.store_string(JSON.stringify(state, "\t")); return true
func load_state() -> bool:
    if not FileAccess.file_exists(SAVE_PATH): return false
    var file := FileAccess.open(SAVE_PATH, FileAccess.READ); if file == null: return false
    var parsed: Variant = JSON.parse_string(file.get_as_text())
    if parsed is Dictionary:
        for key in state:
            if parsed.has(key): state[key] = parsed[key]
        changed.emit(state.duplicate(true)); return true
    return false
func summary() -> String:
    var duty := "دوام فعال" if bool(state.on_duty) else ("إجازة" if is_on_leave() else "خارج الدوام")
    return "الجيش | %s | %s | الوحدة: %s | %s" % [rank_name(), duty, unit_name(), str(state.last_action)]
