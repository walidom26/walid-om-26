from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_heavy_civilian_vehicles_are_not_offered_or_purchasable():
    backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    assert 'key not in {"city_bus", "cargo_truck"}' in backend
    assert 'item.get("category") in {"bus", "truck"}' in backend
    assert "مخصصة لورديات العمل فقط" in backend


def test_heavy_vehicles_require_an_active_server_job_to_enter():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    assert '["city_bus", "cargo_truck"]' in main
    assert "ApiClient.active_v22_job_run_id <= 0" in main
    assert 'vehicle.set_meta("vehicle_model_id", model_id)' in main


def test_civilian_showroom_does_not_list_bus_or_cargo_truck():
    main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
    models_block = main.split('var models := [', 1)[1].split('\n    ]', 1)[0]
    assert '"city_bus"' not in models_block
    assert '"cargo_truck"' not in models_block



def test_civilian_cars_require_a_valid_car_licence_but_motorcycles_do_not():
    backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
    school = (ROOT / "backend/app/v103_driving_school.py").read_text(encoding="utf-8")
    assert "def _has_current_car_license(" in backend
    assert "def _require_vehicle_driving_authority(" in backend
    assert 'category == "motorcycle"' in backend
    assert "status='active' AND expires_at>:now" in backend
    assert "رخصة سياقة سيارة سارية مطلوبة للسيارات المدنية" in backend
    assert '"car_license_required": True' in school
    assert '"motorcycle_license_required": False' in school
