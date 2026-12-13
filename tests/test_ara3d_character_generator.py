#!/usr/bin/env python3
"""Static checks for the Ara3D generator before the binary batch is downloaded."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
catalog = json.loads((ROOT / "data/ara3d_character_catalog.json").read_text(encoding="utf-8"))
characters = catalog["characters"]
assert len(characters) == 49
assert len({item["id"] for item in characters}) == 49
assert len([item for item in characters if item["role"] == "civilian"]) == 40
assert len([item for item in characters if item["role"] != "civilian"]) == 9
assert all(item["file"] == item["id"] + ".glb" for item in characters)
assert all(item.get("label_ar") for item in characters)
presets = {item["preset"] for item in characters if item["role"] != "civilian"}
assert {"The Police Officer (USA)", "The Motorcycle Cop", "The Soldier", "The Army Medic", "The Doctor", "The Nurse", "The Paramedic", "The Security Guard"} <= presets
generator = (ROOT / "tools/generate_ara3d_character_batch.py").read_text(encoding="utf-8")
integration = (ROOT / "tools/integrate_ara3d_character_batch.py").read_text(encoding="utf-8")
workflow = (ROOT / ".github/workflows/import-mint-cc0-assets.yml").read_text(encoding="utf-8")
assert "CIVILIAN_COUNT = 40" in generator and "ROLE_PRESETS" in generator
assert "player_experience_ui.gd" in integration and "backend/app/main.py" in integration
assert "crowd_npc_visual.gd" in integration and "character_visual.gd" in integration
assert "ara3d@0.28.0" in workflow and "--random 1-40" in workflow
assert "--detail medium" in workflow and "--animations idle,walk,run" in workflow
print("PASS: 49 curated Ara3D character IDs, 40 civilian looks and 9 role presets.")
