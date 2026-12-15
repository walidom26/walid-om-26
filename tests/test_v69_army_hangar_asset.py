from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMY = (ROOT / "scripts/army_headquarters.gd").read_text(encoding="utf-8")


def test_army_base_uses_licensed_hangar_asset_for_motorpool_annex():
    assert 'aircraft_hangar.glb' in ARMY
    assert 'USER_MATERIAL_FITTER.create_fitted(' in ARMY
    assert 'ArmyMotorpoolHangar_Visual' in ARMY
    assert '_add_motorpool_hangar(root, offset)' in ARMY


def test_army_hangar_is_visual_only_and_existing_motorpool_is_preserved():
    assert 'root.add_child(hangar)' in ARMY
    assert 'existing motorpool remains active' in ARMY
    assert 'ArmyParking_%d' in ARMY
