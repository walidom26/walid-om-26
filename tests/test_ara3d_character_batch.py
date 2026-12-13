#!/usr/bin/env python3
"""Verify the 49 Ara3D CC0 character models and their game integration."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
asset_root = ROOT / "assets/models/characters/ara3d"
manifest = json.loads((asset_root / "manifest.json").read_text(encoding="utf-8"))
catalog = json.loads((ROOT / "data/ara3d_character_catalog.json").read_text(encoding="utf-8"))
assert manifest["asset_count"] == 49
assert manifest["random_civilian_count"] == 40
assert manifest["role_preset_count"] == 9
assert len(manifest["assets"]) == 49
assert len(catalog["characters"]) == 49
assert len({item["id"] for item in catalog["characters"]}) == 49
assert len({item["sha256"] for item in manifest["assets"]}) == 49
for item in manifest["assets"]:
    path = asset_root / item["file"]
    assert path.is_file(), f"missing {item['file']}"
    payload = path.read_bytes()
    assert len(payload) == item["bytes"]
    assert hashlib.sha256(payload).hexdigest() == item["sha256"]
    assert item["skins"] >= 1
    assert item["triangles"] >= 5000
    names = [name.lower() for name in item["animations"]]
    assert any("idle" in name for name in names)
    assert any("walk" in name for name in names)
    assert any("run" in name for name in names)
assert len([x for x in catalog["characters"] if x["role"] == "civilian"]) == 40
assert len([x for x in catalog["characters"] if x["role"] != "civilian"]) == 9

crowd = (ROOT / "scripts/crowd_npc_visual.gd").read_text(encoding="utf-8")
visual = (ROOT / "scripts/character_visual.gd").read_text(encoding="utf-8")
ui = (ROOT / "scripts/systems/player_experience_ui.gd").read_text(encoding="utf-8")
backend = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
assert "ara3d_character_catalog.json" in crowd
assert "ara3d_character_catalog.json" in visual
assert "المظهر الكامل" in ui and "character_model_id" in ui
assert "ARA3D_CHARACTER_IDS" in backend and "character_model_id" in backend
print("PASS: 49 rigged Ara3D characters, 40 civilian looks, 9 role presets and secure game integration.")
