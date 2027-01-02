"""V103 practical driving-school and transport-job fleet regression checks."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
backend_main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
school = (ROOT / "backend/app/v103_driving_school.py").read_text(encoding="utf-8")
api = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
vehicle_data = json.loads((ROOT / "data/vehicles_catalog.json").read_text(encoding="utf-8"))
venue_data = json.loads((ROOT / "data/city_venues_catalog.json").read_text(encoding="utf-8"))

for route in (
    "/rp/driving-school/state",
    "/rp/driving-school/enroll",
    "/rp/driving-school/start",
    "/rp/driving-school/checkpoint",
    "/rp/driving-school/cancel",
    "/rp/job-fleet/dispatch",
):
    assert route in school, route

assert "DRIVING_ROUTE = [" in school
assert "vehicle.world_x" in school and "vehicle.world_z" in school
assert 'float(vehicle.world_x)' in school and 'float(vehicle.world_z)' in school
assert 'float(checkpoint["max_speed"])' in school
assert "vehicle_state_age = now - int(vehicle.last_state_at or 0)" in school
assert "vehicle_state_age > 10" in school
assert "حالة سيارة التدريب قديمة" in school
assert "min_seconds" in school
assert "license_type='car'" in school
assert "'bus_driver', 'trucker'" in school or '("bus_driver", "trucker")' in school
assert "JobRun.job_id == job_id" in school and 'JobRun.status == "active"' in school
assert '"driving_school"' in school and '"job_fleet"' in school

for action in (
    "fetch_driving_school_state", "enroll_driving_school", "start_driving_school",
    "complete_driving_school_checkpoint", "cancel_driving_school", "dispatch_job_fleet_vehicle",
):
    assert f"func {action}" in api, action
assert "driving_school_waypoint_changed" in api
assert "set_gps_destination_world" in main
assert "_on_driving_school_waypoint_changed" in main
assert "driving_school" in ui.lower()
assert "func open_driving_school_terminal" in ui and '_open_phone_app("civic")' in ui
assert 'if role == "Driving School":' in main and 'open_driving_school_terminal' in main
assert "v103_job_fleet_dispatch" in main and "spawn_owned_vehicle(fleet_vehicle_id)" in main
assert "fleet_vehicles_returned" in backend_main
assert "completed_fleet_ids.has(active_server_vehicle_id)" in main
assert "abandoned_fleet_ids.has(active_server_vehicle_id)" in main
assert "_store_local_vehicle_after_server_return" in main

spawn = backend_main.split("def spawn_owned_vehicle(", 1)[1].split("\n@app.post", 1)[0]
assert 'row.model_id in {"city_bus", "cargo_truck"} and not is_job_fleet_vehicle' in spawn
assert '_require_vehicle_driving_authority(db, row, account, now)' in spawn
assert backend_main.count('_require_vehicle_driving_authority(db, row, account, now)') >= 3
assert 'def _has_current_car_license(' in backend_main
assert 'def _require_vehicle_driving_authority(' in backend_main
assert 'category == "motorcycle"' in backend_main
assert "expires_at>:now" in backend_main
assert "رخصة سياقة سيارة سارية مطلوبة للسيارات المدنية" in backend_main
assert '"motorcycle_license_required": False' in school
assert '"car_license_required": True' in school
assert '"car_driving_course_optional": False' in school
assert "measured_speed=distance/float(elapsed)" in backend_main
assert "authoritative_speed=max(float(data.speed),measured_speed)" in backend_main
assert "Measured vehicle speed exceeds the server vehicle limit" in backend_main
assert 'استلام الحافلة أو الشاحنة مسموح من مستودع الوظيفة فقط' in spawn
assert "depot_distance > 45.0" in spawn

for model_id in ("city_bus", "cargo_truck"):
    item = next(v for v in vehicle_data["models"] if v["id"] == model_id)
    assert item["price"] == 0 and item["access"] == "job_only"
commercial = next(v for v in venue_data["venues"] if v["id"] == "commercial_dealership")
assert commercial["models"] == ["delivery_van"]
assert not ({"city_bus", "cargo_truck"} & set(commercial["models"]))
assert "_create_driving_school_campus()" in world
assert "modern_school_building.glb" in world
assert 'extras_json.like(\'%job_fleet%\')' in backend_main
assert 'Job and training vehicles cannot be auctioned' in backend_main
showroom = main.split("func _showroom_models_for_role(role: String) -> Array[String]:", 1)[1].split("\n\nfunc _showroom_model_label", 1)[0]
assert '"Standard Dealership":\n            return ["compact_sedan","economy_hatch","family_sedan","family_suv","pickup","offroad_4x4","electric_sedan","taxi_sedan"]' in showroom
assert '"Commercial Dealership":\n            return ["delivery_van"]' in showroom
assert '"city_bus"' not in showroom and '"cargo_truck"' not in showroom
assert '"commercial": [v for v in civilian if v["category"] == "delivery"]' in backend_main
assert "from app.v28_civic import register_v28" in backend_main
assert "register_v28(" in backend_main
assert "from app.v103_driving_school import register_v103" in backend_main
assert "register_v103(" in backend_main
assert "CREATE TABLE IF NOT EXISTS v103_job_fleet_sessions" in school
assert "job_run_id INTEGER NOT NULL REFERENCES job_runs(id)" in school
assert "INSERT INTO v103_job_fleet_sessions" in school
assert "already_dispatched" in school
assert "vehicle_is_out" in school
assert 'bool(payload.get("vehicle_is_out", false))' in main
assert "لا يمكن ترقية مركبة التدريب أو مركبة الوردية" in backend_main
assert "مركبات التدريب والنقل الحكومي لا تخضع لخدمات المركبات الشخصية" in backend_main
assert "def _is_temporary_vehicle(vehicle: OwnedVehicle) -> bool:" in backend_main
assert "مركبات التدريب والنقل الحكومي لا تسجل باسم المواطن" in (ROOT / "backend/app/v28_civic.py").read_text(encoding="utf-8")
assert "def _active_job_fleet_session" in backend_main
assert "def _close_job_fleet_session" in backend_main

# Heavy transport vehicles are never civilian-owned or sold, and the client
# cannot enter them without an active bus/trucker shift.
catalog = backend_main.split("def vehicle_catalog():", 1)[1].split('@app.get("/vehicles/showrooms")', 1)[0]
showrooms = backend_main.split("def vehicle_showrooms():", 1)[1].split('@app.post("/vehicles/buy")', 1)[0]
buy = backend_main.split("def buy_vehicle(", 1)[1].split('@app.get("/properties/catalog")', 1)[0]
assert '"city_bus", "cargo_truck"' in catalog
assert 'value.get("category") not in {"bus", "truck"}' in catalog
assert 'key not in {"city_bus", "cargo_truck"}' in catalog
assert '"city_bus", "cargo_truck"' in showrooms
assert 'value.get("category") not in {"bus", "truck"}' in showrooms
assert 'data.item_id in {"city_bus", "cargo_truck"}' in buy
assert 'item.get("category") in {"bus", "truck"}' in buy
assert "لا يمكن شراؤها أو تسجيلها باسم المواطن" in buy

civilian_vehicle_models = main.split("var models := [", 1)[1].split("\n    ]", 1)[0]
assert '"city_bus"' not in civilian_vehicle_models
assert '"cargo_truck"' not in civilian_vehicle_models
assert 'vehicle.set_meta("vehicle_model_id", "compact_sedan")' in main
assert 'vehicle.set_meta("vehicle_model_id", model_id)' in main
entry = main.split("func _toggle_vehicle() -> void:", 1)[1].split("\nfunc ", 1)[0]
assert 'candidate_model_id in ["city_bus", "cargo_truck"]' in entry
assert "ApiClient.active_v22_job_run_id <= 0" in entry
assert "مخصصة لورديات العمل فقط" in entry
assert "vehicle_distance > 35.0" in backend_main
assert "استلم مركبة الوردية الحكومية من المستودع قبل تنفيذ مراحل النقل" in backend_main
assert '_close_job_fleet_session(db, run.id, "completed"' in backend_main
assert '_close_job_fleet_session(db, run.id, "cancelled"' in backend_main
documents = (ROOT / "backend/app/documents_v29.py").read_text(encoding="utf-8")
assert 'not_like(\'%"job_fleet"%\')' in documents
assert 'not_like(\'%"driving_school"%\')' in documents
assert '("city_bus", "cargo_truck")' in documents
civic = (ROOT / "backend/app/v28_civic.py").read_text(encoding="utf-8")
assert "يجب اجتياز التدريب العملي في مدرسة تعليم السياقة" in civic
assert 'licence_days = 365 if row["license_type"] == "car" else 30' in civic
assert "fleet_vehicles_returned" in backend_main
print("PASS: V103 practical driving school, optional driving-school qualification, unrestricted civilian car driving and job-only bus/truck fleet")



def test_v103_driving_school_and_transport_depot_use_fresh_live_world_pose():
    backend = (ROOT / "backend/app/v103_driving_school.py").read_text(encoding="utf-8")
    main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    signature = backend.split("def register_v103(", 1)[1].split("):", 1)[0]
    assert "live_world" in signature
    assert "def live_position(account):" in backend
    assert "live_world.by_account.get(account_id)" in backend
    assert "live_world.last_pose.get(account_id)" in backend
    assert "time.monotonic() - float(last_pose[3])" in backend
    assert "live_x, live_y, live_z = live_position(account)" in backend
    assert "player_state = db.get(PlayerState, account.id)" not in backend
    assert "VEHICLE_CATALOG, live_world)" in main


def test_v104_weapon_range_requires_fresh_live_world_pose_for_enrolment_and_shots():
    service = (ROOT / "backend/app/v104_weapon_range.py").read_text(encoding="utf-8")
    main = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    signature = service.split("def register_v104(", 1)[1].split("):", 1)[0]
    assert "live_world" in signature
    assert "live_world.by_account.get(account_id)" in service
    assert "live_world.last_pose.get(account_id)" in service
    assert "time.monotonic() - float(last_pose[3])" in service
    assert "player = db.get(PlayerState, account.id)" not in service
    assert "PlayerState, PlayerLicense, Profile, WalletTransaction, live_world)" in main



def test_job_fleet_and_training_vehicle_spawn_use_the_current_live_pose():
    backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    spawn = backend.split('@app.post("/vehicles/{vehicle_id}/spawn")', 1)[1].split(
        '@app.post("/vehicles/{vehicle_id}/state")', 1
    )[0]
    assert "_rp_live_world_position(account.id)" in spawn
    assert "live_world.by_account.get(account.id)" in spawn
    assert "live_world.last_pose.get(account.id)" in spawn
    assert "depot_distance = math.hypot(float(live_spawn_position[0]) - depot[0]" in spawn
    assert "school_distance = math.hypot(float(live_spawn_position[0]) - 320.0" in spawn
    assert "spawn_x, spawn_y, spawn_z = live_spawn_position" in spawn
    assert "Vehicle spawn point is too far from your current position" in spawn
    assert "player_state = db.get(PlayerState, account.id)" not in spawn
