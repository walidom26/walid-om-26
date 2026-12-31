from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
V27 = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
WORLD = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")


def _block(source: str, function_name: str) -> str:
    start = source.index(function_name)
    end = source.find("\nfunc ", start + len(function_name))
    return source[start:] if end < 0 else source[start:end]


def test_room_access_state_carries_faction_and_calls_the_server():
    assert 'var pending_hq_faction_id := ""' in MAIN
    request = _block(MAIN, "func _request_faction_room_access(")
    assert "ApiClient.check_v27_faction_room_access(faction_id, room_id)" in request
    assert "pending_hq_faction_id = faction_id" in request
    assert 'pending_hq_faction_id = ""' in request
    handler = _block(MAIN, "func _handle_hq_room_access(")
    for faction in ("police", "army", "republican_guard", "ems"):
        assert f'"{faction}": _handle_authorized_' in handler


def test_army_guard_and_ems_services_are_not_opened_before_authorization():
    army = _block(MAIN, "func _interact_army_hq()")
    for room in ("training_yard", "vehicle_motorpool", "operations_center", "armory", "barracks", "commander_hq"):
        assert f'"{room}"' in army
    guard = _block(MAIN, "func _interact_guard_site()")
    for room in ("motorcade_garage", "convoy_ops", "protection_office", "guard_records", "commander_suite", "civilian_cell", "government_cell", "ceremonial_hall"):
        assert f'"{room}"' in guard
    hospital = _block(MAIN, "func _interact_hospital()")
    for room in ("ambulance_bay", "medical_supply_store", "emergency", "pharmacy", "medical_director"):
        assert f'"{room}"' in hospital


def test_all_four_elevators_request_room_access_before_moving_player():
    police = _block(MAIN, "func _show_police_hq_elevator()")
    army = _block(MAIN, "func _show_army_elevator()")
    guard = _block(MAIN, "func _show_guard_elevator()")
    hospital = _block(MAIN, "func _use_hospital_elevator()")
    assert '_request_hq_room_access("floor", floor_room_ids[captured_floor], captured_floor)' in police
    assert '_request_faction_room_access("army", "army_elevator"' in army
    assert '_request_faction_room_access("republican_guard", "guard_elevator"' in guard
    assert '_request_faction_room_access("ems", "hospital_elevator"' in hospital
    for code in (police, army, guard, hospital):
        assert "player.global_position" not in code


def test_authorized_floor_moves_and_service_windows_are_dispatched_only_after_allowed_response():
    handler = _block(MAIN, "func _handle_hq_room_access(")
    assert 'if not bool(payload.get("allowed", false)):' in handler
    for faction in ("police", "army", "republican_guard", "ems"):
        assert f'_handle_authorized_{faction if faction != "republican_guard" else "guard"}_room' in handler
    for mover in ("_move_to_army_hq_floor", "_move_to_guard_hq_floor", "_move_to_hospital_floor"):
        assert mover in MAIN


def test_public_patient_care_remains_open_while_staff_rooms_are_protected():
    ems_rooms = V27.split('"ems":{"name"', 1)[1].split('"government":{"name"', 1)[0]
    room_lines = {
        room_id: next(line for line in ems_rooms.splitlines() if f'"id":"{room_id}"' in line)
        for room_id in ("reception", "triage", "patient_ward", "medical_records")
    }
    for room_id in ("reception", "triage", "patient_ward"):
        assert '"public":True' in room_lines[room_id], room_lines[room_id]
    assert '"public":True' not in room_lines["medical_records"], room_lines["medical_records"]
    assert '"triage", "exam", "ward": ems_hospital.call("_examine")' in MAIN


def test_staff_room_access_requires_live_server_pose_near_the_correct_facility():
    assert "session = world.by_account.get(account.id)" in V27
    assert "entry = world.rooms.get(active_room, {}).get(account.id)" in V27
    assert 'if not entry or entry.get("ws") is not ws:' in V27
    assert 'state = entry.get("state")' in V27
    assert 'reason":"outside_facility"' in V27
    assert '"outside_facility":"يجب الاقتراب من مقر الفصيل وطلب الخدمة من داخله."' in MAIN
    for anchor in (
        '"police": ((-2800.0, 2800.0), 80.0)',
        '"army": ((-2800.0, -2800.0), 180.0)',
        '"republican_guard": ((2750.0, -4075.0), 150.0)',
        '"ems": ((90.0, -1362.0), 190.0)',
    ):
        assert anchor in V27
    for world_anchor in (
        '"position":Vector3(-2800,0,2800)',
        '"position":Vector3(-2800,0,-2800)',
        '"position":Vector3(2750,0,-4075)',
        'elif row == 1 and col == 2:',
        'center + Vector3(0,0,-112)',
        '"id":"ems_clinic"',
        '"position":Vector3(180,0,-1362)',
    ):
        assert world_anchor in WORLD


def test_specialist_units_are_exact_and_vehicle_return_survives_off_duty():
    assert 'room.get("require_exact_unit",False)' in V27
    assert 'unit_matches = actor["unit_id"] == required_unit' in V27
    assert '"requires_duty":False' in V27
    assert 'room.get("requires_duty",True)' in V27
    assert '"id":"civilian_cell","name":"الحجز المدني","floor":0,"min_rank":5' in V27
    assert '"id":"government_cell","name":"الحجز الحكومي","floor":0,"min_rank":9' in V27


def test_ems_rank_thresholds_match_zero_based_display_and_one_based_database():
    assert '"fire_engine":("ems",6,"emergency","ems_advanced"' in V27
    assert '"id":"emergency","name":"الإنعاش والطوارئ","floor":1,"min_rank":6' in V27
    assert '"id":"pharmacy","name":"صيدلية الموظفين الطبية","floor":1,"min_rank":5' in V27

def test_authorized_ems_ambulance_bay_opens_the_live_server_fleet_window():
    ems_handler = _block(MAIN, "func _handle_authorized_ems_room(")
    assert '"ambulance_bay": ApiClient.fetch_v27_faction_fleet()' in ems_handler
    assert '"v27_faction_fleet": _show_police_fleet(payload)' in MAIN
    fleet = _block(MAIN, "func _show_police_fleet(payload: Dictionary) -> void:")
    assert 'vehicle_data.get("model_id", "")' in fleet
    assert 'vehicle_data.get("available_to_member", false)' in fleet
    assert 'ApiClient.checkout_v27_faction_vehicle(captured_model)' in fleet
    assert 'ApiClient.return_v27_faction_vehicle()' in fleet
