from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FURNITURE = (ROOT / "scripts/systems/faction_interior_furniture.gd").read_text(encoding="utf-8")
ASSET_ROOT = ROOT / "assets/models/user_pack/vinish_interior_furniture"


def test_every_official_faction_has_five_authored_furniture_assets():
    for faction in ("police", "army", "republican_guard"):
        assert f'"{faction}": [' in FURNITURE
    assert FURNITURE.count('"model":') == 15


def test_all_referenced_furniture_models_exist():
    import re
    entries = re.findall(r'"model":"([^"]+)","category":"([^"]+)"', FURNITURE)
    assert len(entries) == 15
    for model, category in entries:
        assert (ASSET_ROOT / category / f"{model}.glb").is_file(), f"Missing {category}/{model}.glb"


def test_faction_furniture_remains_decorative_not_authoritative():
    assert "Furniture is decorative" in FURNITURE
    assert "server-authoritative" in FURNITURE
    assert "static func decorate_faction" in FURNITURE
    assert "static func get_layout_count" in FURNITURE

def test_faction_furniture_models_are_unique_across_headquarters():
    import re
    entries = re.findall(r'"model":"([^"]+)","category":"([^"]+)"', FURNITURE)
    model_ids = [model for model, _category in entries]
    assert len(model_ids) == 15
    assert len(set(model_ids)) == 15
