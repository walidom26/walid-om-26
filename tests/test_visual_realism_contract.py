"""V98 premium-realism contracts for the live WISE CITY RP world."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORLD = (ROOT / "scripts" / "world_expansion.gd").read_text(encoding="utf-8")
MANIFEST = json.loads(
    (ROOT / "assets/models/external/cc0_mint/asset_manifest.json").read_text(encoding="utf-8")
)
REALISM_DOC = ROOT / "docs" / "REALISM_STANDARD_V98_AR.md"


def test_live_city_uses_checksum_manifested_premium_architecture():
    used = set(re.findall(r'external/cc0_mint/buildings/([a-z0-9-]+)\.glb', WORLD))
    manifested = {
        Path(row["path"]).stem
        for row in MANIFEST["assets"]
        if row.get("category") == "buildings"
    }
    assert used
    assert used <= manifested
    assert {
        "large-city-hospital",
        "police-station-building",
        "airport-terminal-building",
        "neoclassical-bank-building",
        "modern-office-skyscraper",
    } <= used


def test_district_exterior_pool_has_no_duplicate_paths():
    start = WORLD.index("var tower_assets := [")
    end = WORLD.index("\n\t]", start)
    pool = WORLD[start:end]
    paths = re.findall(r'"([^"]+\.glb)"', pool)
    assert len(paths) == 20
    assert len(paths) == len(set(paths))
    assert "used_asset_paths" in WORLD
    assert "not used_asset_paths.has(candidate_path)" in WORLD


def test_every_live_neighborhood_building_asset_is_a_hydrated_glb():
    start = WORLD.index("var tower_assets := [")
    end = WORLD.index("\n\t]", start)
    pool = WORLD[start:end]
    paths = re.findall(r'"([^"]+\.glb)"', pool)
    assert len(paths) == 20
    for relative_path in paths:
        asset = ROOT / "assets" / "models" / relative_path
        assert asset.is_file(), relative_path
        payload = asset.read_bytes()
        assert len(payload) > 1_000_000, f"unhydrated or tiny model: {relative_path}"
        assert payload.startswith(b"glTF"), f"invalid GLB payload: {relative_path}"
        version = int.from_bytes(payload[4:8], "little")
        declared_length = int.from_bytes(payload[8:12], "little")
        assert version == 2, relative_path
        assert declared_length == len(payload), relative_path



def test_premium_architecture_is_fitted_with_real_scale_and_collision():
    assert "USER_MATERIAL_FITTER.create_fitted(path, position, target_size, yaw)" in WORLD
    assert "MINT_BUILDING_BASE_BOUNDS" in WORLD
    assert 'anchor.set_meta("asset_license", "CC0-1.0")' in WORLD
    assert 'anchor.set_meta("asset_quality_tier", "premium_realistic_architecture")' in WORLD
    assert 'blocker.name = "PremiumBuildingCollision"' in WORLD
    assert 'anchor.add_to_group("wise_city_premium_architecture")' in WORLD
    assert "visibility_range_end = 2200.0" in WORLD
    assert "VISIBILITY_RANGE_FADE_SELF" in WORLD
    assert "external/mint_vehicle_towers/glass_towers_and_premium_buildings/" in WORLD
    assert "var is_building_asset := (" in WORLD
    assert 'anchor.set_meta("asset_license", "CC0-1.0")' in WORLD
    assert 'anchor.add_to_group("wise_city_premium_architecture")' in WORLD
    assert 'blocker.name = "CityBuildingCollision"' in WORLD


def test_city_ground_uses_pbr_asphalt_paving_grass_and_sand_maps():
    assert '_surface_material("Asphalt012"' in WORLD
    assert '_surface_material("Concrete034"' in WORLD
    assert '_surface_material("PavingStones138"' in WORLD
    assert '_surface_material("Grass004"' in WORLD
    for suffix in ("Color.jpg", "NormalGL.jpg", "Roughness.jpg"):
        assert (ROOT / "assets/models/submitted_materials/expanded_kenney_buildings/fps-buildings-env-kit-main/environment/ground-textures/ambientcg/Ground037_2K-JPG" / f"Ground037_2K-JPG_{suffix}").is_file()
    assert "Ground037_2K-JPG_Color.jpg" in WORLD


def test_low_poly_tree_placeholders_are_not_in_the_live_world():
    assert 'models/nature/palm_tall.glb' in WORLD
    assert "low_poly_tree.glb" not in WORLD
    assert "_make_sphere_mesh" not in WORLD
    assert "_tree_crowns" not in WORLD
    assert "_tree_trunks" not in WORLD
    assert "TreeCrowns" not in WORLD
    assert "TreeTrunks" not in WORLD


def test_replacement_models_are_downloaded_by_the_android_ci_asset_intake():
    workflow = (ROOT / ".github" / "workflows" / "android-build.yml").read_text(encoding="utf-8")
    fetcher = ROOT / "tools" / "fetch_cc0_city_assets.py"
    assert fetcher.is_file()
    assert "python tools/fetch_cc0_city_assets.py" in workflow
    assert "python tools/fetch_premium_world_assets.py" in workflow
    assert REALISM_DOC.is_file()



if __name__ == "__main__":
    test_live_city_uses_checksum_manifested_premium_architecture()
    test_district_exterior_pool_has_no_duplicate_paths()
    test_every_live_neighborhood_building_asset_is_a_hydrated_glb()
    test_premium_architecture_is_fitted_with_real_scale_and_collision()
    test_city_ground_uses_pbr_asphalt_paving_grass_and_sand_maps()
    test_low_poly_tree_placeholders_are_not_in_the_live_world()
    test_replacement_models_are_downloaded_by_the_android_ci_asset_intake()
    print("V98_VISUAL_REALISM_CONTRACTS_PASSED checks=6")
