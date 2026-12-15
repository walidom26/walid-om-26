from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")


def test_hospital_exterior_uses_the_licensed_glb_visual():
    assert 'buildings/hospital_building.glb' in MAIN
    assert 'USER_MATERIAL_FITTER.create_fitted(' in MAIN
    assert 'WiseCityHospital_RealisticExterior' in MAIN


def test_hospital_collision_shell_remains_separate_from_visual():
    assert '_box_collision_only("Hospital_MainTower"' in MAIN
    assert 'Hospital exterior GLB unavailable' in MAIN


def test_hospital_visual_does_not_replace_gameplay_collision():
    start = MAIN.index('func _build_hospital_exterior()')
    end = MAIN.index('\nfunc _tree(', start)
    exterior = MAIN[start:end]
    assert 'create_fitted(' in exterior
    assert '_box_collision_only("Hospital_MainTower"' in exterior
    assert '_box_collision_only("Hospital_EmergencyWing"' in exterior
