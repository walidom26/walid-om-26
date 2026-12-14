#!/usr/bin/env python3
"""Wire the imported Mint CC0 batch into city variety and faction interiors.

The patch is deliberately fail-closed: it requires each expected source fragment
exactly once, so repository drift cannot silently produce a partial integration.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source match, found {count}")
    return text.replace(old, new, 1)

def patch_world() -> None:
    path = ROOT / "scripts/world_expansion.gd"
    text = path.read_text(encoding="utf-8")
    text = replace_once(
        text,
        '\t\t"external/cc0_buildings/baseball_stadium.glb"\n\t]',
        '\t\t"external/cc0_buildings/baseball_stadium.glb",\n'
        '\t\t"external/cc0_buildings/mint/modern_apartment_building.glb",\n'
        '\t\t"external/cc0_buildings/mint/modern_commercial_building.glb",\n'
        '\t\t"external/cc0_buildings/mint/modern_library_building.glb",\n'
        '\t\t"external/cc0_buildings/mint/modern_university_building.glb",\n'
        '\t\t"external/cc0_buildings/mint/modern_office_building.glb",\n'
        '\t\t"external/cc0_buildings/mint/modern_coffee_shop.glb",\n'
        '\t\t"external/cc0_buildings/mint/modern_shopping_mall.glb"\n\t]',
        "city building variety",
    )
    text = replace_once(
        text,
        '\tanchor.scale = Vector3.ONE * scale_value',
        '\tvar asset_scale := scale_value\n'
        '\tif relative_path.begins_with("external/cc0_buildings/mint/"):\n'
        '\t\tasset_scale *= 10.0\n'
        '\tanchor.scale = Vector3.ONE * asset_scale',
        "normalized Mint building scale",
    )
    text = replace_once(
        text,
        '"id": "city_car_market", "asset": "external/cc0_buildings/shopping_mall_building.glb"',
        '"id": "city_car_market", "asset": "external/cc0_buildings/mint/modern_shopping_mall.glb"',
        "modern car market exterior",
    )
    text = replace_once(
        text,
        '"id": "standard_dealership", "asset": "external/cc0_buildings/downtown_storefront_row.glb"',
        '"id": "standard_dealership", "asset": "external/cc0_buildings/mint/modern_commercial_building.glb"',
        "standard dealership exterior",
    )
    text = replace_once(
        text,
        '"id": "restaurant_row", "asset": "external/cc0_buildings/restaurant_building.glb", "position": Vector3(150,0,-100), "scale": 0.58',
        '"id": "restaurant_row", "asset": "external/cc0_buildings/mint/modern_coffee_shop.glb", "position": Vector3(150,0,-100), "scale": 0.34',
        "coffee shop exterior",
    )
    civic = '\t\t{"id":"ems_clinic","name":"عيادة الإسعاف","role":"EMS","asset":"external/cc0_buildings/hospital_building.glb","position":Vector3(180,0,-1362),"scale":0.46}\n\t]'
    civic_new = '\t\t{"id":"ems_clinic","name":"عيادة الإسعاف","role":"EMS","asset":"external/cc0_buildings/hospital_building.glb","position":Vector3(180,0,-1362),"scale":0.46},\n' \
        '\t\t{"id":"city_hall_annex","name":"مبنى البلدية","role":"Government","asset":"external/cc0_buildings/mint/city_hall_building.glb","position":Vector3(500,0,-800),"scale":0.72},\n' \
        '\t\t{"id":"parliament","name":"مبنى البرلمان","role":"Government","asset":"external/cc0_buildings/mint/parliament_building.glb","position":Vector3(900,0,-800),"scale":0.72},\n' \
        '\t\t{"id":"natural_history_museum","name":"متحف التاريخ الطبيعي","role":"Museum","asset":"external/cc0_buildings/mint/natural_history_museum.glb","position":Vector3(1300,0,-800),"scale":0.72}\n\t]'
    text = replace_once(text, civic, civic_new, "civic landmark batch")
    path.write_text(text, encoding="utf-8")

def patch_main() -> None:
    path = ROOT / "scripts/main.gd"
    text = path.read_text(encoding="utf-8")
    helper_anchor = '\n\nfunc _add_vinish_furniture(relative_path: String, pos: Vector3, yaw: float = 0.0,'
    helper = '''

func _add_fitted_mint_asset(category: String, asset_name: String, pos: Vector3,
        target_size: Vector3, yaw: float = 0.0) -> Node3D:
    var path := "res://assets/models/external/cc0_" + category + "/mint/" + asset_name + ".glb"
    if not ResourceLoader.exists(path):
        push_warning("[MintCC0] Missing imported asset: " + path)
        return null
    var instance: Node3D = USER_MATERIAL_FITTER.create_fitted(path, pos, target_size, yaw)
    if is_instance_valid(instance) and is_instance_valid(interior_root):
        instance.set_meta("asset_license", "CC0 1.0 Universal")
        instance.set_meta("asset_source", "Mint")
        interior_root.add_child(instance)
        if category == "medical" or asset_name == "prison_cell_interior":
            var blocker := StaticBody3D.new()
            blocker.name = "MintMedicalCollision_" + asset_name
            blocker.position = pos
            blocker.rotation.y = yaw
            var collision := CollisionShape3D.new()
            var shape := BoxShape3D.new()
            shape.size = target_size
            collision.shape = shape
            blocker.add_child(collision)
            interior_root.add_child(blocker)
    return instance
'''
    text = replace_once(text, helper_anchor, helper + helper_anchor, "Mint fitted asset helper")
    text = replace_once(
        text,
        '        police_hq_points = POLICE_HEADQUARTERS.build(interior_root, offset)\n',
        '        police_hq_points = POLICE_HEADQUARTERS.build(interior_root, offset)\n'
        '        _add_fitted_mint_asset("interiors", "police_station_interior", offset + Vector3(-10.0, 0.05, -5.0), Vector3(5.73, 2.523, 5.1))\n',
        "police station interior",
    )
    text = replace_once(
        text,
        '        guard_points = GUARD_FACILITIES.build_headquarters(interior_root, offset)\n',
        '        guard_points = GUARD_FACILITIES.build_headquarters(interior_root, offset)\n'
        '        _add_fitted_mint_asset("interiors", "prison_cell_interior", offset + Vector3(-11.0, 0.05, -4.5), Vector3(1.86, 1.74, 2.46))\n'
        '        _add_fitted_mint_asset("interiors", "prison_cell_interior", offset + Vector3(11.0, 0.05, -4.5), Vector3(3.8, 2.8, 4.0))\n',
        "republican guard prison cells",
    )
    text = replace_once(
        text,
        '        _interior_box("Hospital_AmbulanceBayMarking",o+Vector3(bay_x,-4.985,-7.0),Vector3(0.12,0.025,8.0),Color(0.92,0.91,0.76))\n',
        '        _interior_box("Hospital_AmbulanceBayMarking",o+Vector3(bay_x,-4.985,-7.0),Vector3(0.12,0.025,8.0),Color(0.92,0.91,0.76))\n'
        '    _add_fitted_mint_asset("medical", "ambulance_medical_stretcher", o + Vector3(-10.0, -5.0, 5.0), Vector3(1.21, 1.55, 1.9))\n',
        "hospital ambulance stretcher",
    )
    text = replace_once(
        text,
        '        _interior_box("Hospital_ExamBed",o+Vector3(x,0.42,-0.25),Vector3(2.3,0.48,3.4),Color(0.84,0.91,0.92))\n'
        '        _interior_box("Hospital_ExamPillow",o+Vector3(x,0.72,-1.25),Vector3(1.25,0.18,0.7),white)\n',
        '        _add_fitted_mint_asset("medical", "adjustable_hospital_bed", o + Vector3(x,0.0,-0.25), Vector3(0.93,1.09,1.88))\n',
        "hospital examination beds",
    )
    text = replace_once(
        text,
        '    _interior_box("Hospital_ORFloor",o+Vector3(10.2,0.015,7.4),Vector3(10.7,0.06,10.8),Color(0.20,0.39,0.38))\n',
        '    _interior_box("Hospital_RadiologyFloor",o+Vector3(10.2,0.015,7.4),Vector3(10.7,0.06,10.8),Color(0.20,0.39,0.38))\n',
        "hospital radiology room label",
    )
    text = replace_once(
        text,
        '    _interior_box("Hospital_ORMonitor",o+Vector3(13.6,1.55,6),Vector3(0.65,1.2,0.25),blue)\n',
        '    _interior_box("Hospital_RadiologyMonitor",o+Vector3(13.6,1.55,6),Vector3(0.65,1.2,0.25),blue)\n',
        "hospital radiology monitor",
    )
    text = replace_once(
        text,
        '    _interior_box("Hospital_OperatingTable",o+Vector3(10.2,0.72,7.2),Vector3(2.7,0.55,4.2),Color(0.85,0.88,0.86))\n'
        '    _interior_box("Hospital_SurgicalLamp",o+Vector3(10.2,3.35,7.2),Vector3(3.2,0.25,1.4),Color(0.91,0.89,0.70))\n',
        '    _add_fitted_mint_asset("medical", "ct_scanner_machine", o + Vector3(10.2,0.0,7.2), Vector3(1.88,1.75,1.61))\n',
        "hospital radiology scanner",
    )
    text = replace_once(
        text,
        '        _interior_box("Hospital_WardBed",o+Vector3(-10.5,0.42,z),Vector3(2.25,0.48,3.3),Color(0.83,0.89,0.91))\n',
        '        _add_fitted_mint_asset("medical", "adjustable_hospital_bed", o + Vector3(-10.5,0.0,z), Vector3(0.93,1.09,1.88))\n',
        "hospital ward beds",
    )
    text = replace_once(
        text,
        '        _interior_box("LoungeBarCounter", offset + Vector3(0,0.72,-5.0), Vector3(9.0,1.4,1.4), Color(0.20,0.12,0.09))\n'
        '        _interior_box("LoungeBackBar", offset + Vector3(0,2.3,-8.5), Vector3(8.0,2.4,0.35), Color(0.25,0.16,0.10))\n',
        '        _add_fitted_mint_asset("interiors", "pub_bar_interior", offset + Vector3(0,0,-5.0), Vector3(7.64,2.968,4.36))\n',
        "bar interior model",
    )
    text = replace_once(
        text,
        '        for x in [-4.0,0.0,4.0]:\n'
        '            _add_vinish_furniture("chairs/counter-stool", offset + Vector3(x,0,-2.7), PI, Vector3(0.58,0.92,0.58))\n',
        '',
        "remove duplicate bar counter stools",
    )
    text = replace_once(
        text,
        '        _interior_box("CityHallCounter", offset + Vector3(0,0.65,-3.0), Vector3(8.0,1.2,1.0), Color(0.38,0.34,0.27))\n'
        '        for x in [-5.5,5.5]:\n'
        '            _interior_box("GovernmentOfficeDesk", offset + Vector3(x,0.55,1.0), Vector3(2.8,1.0,1.2), Color(0.30,0.23,0.16))\n',
        '        _add_fitted_mint_asset("interiors", "office_reception_lobby", offset + Vector3(0,0,-3.0), Vector3(4.76,3.126,3.64))\n',
        "government reception interior",
    )
    text = replace_once(
        text,
        '            _interior_box("EMSMonitor", offset + Vector3(x,1.35,-1.0), Vector3(0.8,1.0,0.25), Color(0.12,0.35,0.36))\n',
        '            _interior_box("EMSMonitor", offset + Vector3(x,1.35,-1.0), Vector3(0.8,1.0,0.25), Color(0.12,0.35,0.36))\n'
        '        _add_fitted_mint_asset("interiors", "dental_clinic_room", offset + Vector3(9.0,0.0,1.5), Vector3(3.8,4.4,4.75))\n',
        "EMS dental clinic equipment",
    )
    path.write_text(text, encoding="utf-8")

def patch_ci() -> None:
    path = ROOT / ".github/workflows/android-build.yml"
    text = path.read_text(encoding="utf-8")
    text = replace_once(
        text,
        "          python tests/test_vehicle_lifestyle_ui.py\n",
        "          python tests/test_vehicle_lifestyle_ui.py\n          python tests/test_mint_cc0_asset_integration.py\n",
        "CC0 asset integration CI test",
    )
    path.write_text(text, encoding="utf-8")

def main() -> None:
    patch_world()
    patch_main()
    # The import workflow token cannot modify GitHub Actions workflows.
    # The dedicated workflow already runs the integration test, so keep this
    # asset commit limited to runtime code, license evidence and verified GLBs.
    print("Integrated 7 CC0 building variants and CC0 police, guard, hospital, bar, government and EMS interior assets.")

if __name__ == "__main__":
    main()
