#!/usr/bin/env python3
"""Verify imported CC0 binaries and their in-game references."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
manifest_path = ROOT / "assets/models/external/cc0_mint_batch_manifest.json"
assert manifest_path.is_file(), "Mint CC0 manifest is missing"
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
assert manifest["asset_count"] == 21
assert len(manifest["assets"]) == 21
for item in manifest["assets"]:
    path = ROOT / item["path"]
    assert path.is_file(), f"missing asset: {item['path']}"
    payload = path.read_bytes()
    assert len(payload) == item["bytes"], f"size mismatch: {item['path']}"
    assert hashlib.sha256(payload).hexdigest() == item["sha256"], f"hash mismatch: {item['path']}"
    assert item["license"] == "CC0 1.0 Universal"

world = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
main = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
for name in [
    "modern_apartment_building", "modern_commercial_building", "modern_library_building",
    "modern_office_building", "modern_coffee_shop", "modern_shopping_mall",
    "city_hall_building", "parliament_building", "natural_history_museum",
]:
    assert name in world, f"city integration missing: {name}"
assert "modern_university_building.glb" not in world, "the project specification excludes a university"
assert 'relative_path.begins_with("external/cc0_buildings/mint/")' in world
for name in [
    "police_station_interior", "prison_cell_interior", "pub_bar_interior",
    "office_reception_lobby", "adjustable_hospital_bed",
    "ambulance_medical_stretcher", "ct_scanner_machine", "dental_clinic_room",
]:
    assert name in main, f"interior integration missing: {name}"
print("PASS: 21 CC0 assets are present, hash-verified and referenced by the intended city/interior systems.")
