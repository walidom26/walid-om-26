#!/usr/bin/env python3
"""Ensure streamed authored city props resolve to real licensed GLBs."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORLD = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")


def test_city_furniture_paths_exist_and_keep_attribution():
    furniture_root = ROOT / "assets/models/props/city_furniture"
    models = sorted(furniture_root.rglob("*.glb"))
    assert len(models) >= 10
    assert "props/city_furniture/" in WORLD
    for model in models:
        license_file = model.parent / "LICENSE.txt"
        assert license_file.is_file(), f"missing category attribution: {model.relative_to(furniture_root)}"
        license_text = license_file.read_text(encoding="utf-8")
        assert "CC BY 4.0" in license_text
        assert "vinish.dev" in license_text

def test_player_facing_world_excludes_procedural_prop_batches():
    assert "_create_generated_urban_furniture" not in WORLD
    assert "_add_generated_urban_asset" not in WORLD
    assert "assets/models/generated/urban/" not in WORLD


def test_district_far_tree_lod_does_not_use_low_poly_fallback():
    source = (ROOT / "scripts/district_builder.gd").read_text(encoding="utf-8")
    assert "low_poly_tree.glb" not in source
    assert "FILLER_TREE_PATH" not in source
    assert '_add_multimesh(_inst_root, "TreesFar", tree_lod, far, 86.0, 400.0)' in source
