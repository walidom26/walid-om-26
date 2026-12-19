#!/usr/bin/env python3
"""Unit tests for the asset payload/LFS audit."""
import binascii
import struct
import tempfile
import unittest
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.asset_readiness_audit import CATEGORY_PATHS, audit_exit_code, build_report, is_lfs_pointer, is_tiny_png_swatch, validate_payload
from tools.fetch_premium_world_assets import ALLOWED_HOSTS, ENVIRONMENTS, MODELS, TEXTURES, validate_glb, validate_inventory, validate_jpeg


def png_chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", binascii.crc32(body) & 0xFFFFFFFF)


def make_png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )
    scanlines = b"".join(b"\x00" + bytes((120, 120, 120, 255)) * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(scanlines))
        + chunk(b"IEND", b"")
    )


class AssetReadinessAuditTests(unittest.TestCase):
    def test_detects_git_lfs_pointer(self):
        pointer = (
            b"version https://git-lfs.github.com/spec/v1"
            + bytes([10])
            + b"oid sha256:abc"
            + bytes([10])
            + b"size 1000"
            + bytes([10])
        )
        self.assertTrue(is_lfs_pointer(pointer))
        self.assertIn("Git LFS pointer", validate_payload(Path("model.glb"), pointer))

    def test_accepts_well_formed_glb_container(self):
        payload = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
        self.assertIsNone(validate_payload(Path("model.glb"), payload))

    def test_rejects_invalid_glb_header(self):
        self.assertIn("invalid GLB", validate_payload(Path("model.glb"), bytes(128)))

    def test_rejects_glb_with_trailing_bytes_after_declared_container(self):
        payload = b"glTF" + struct.pack("<II", 2, 127) + bytes(116)
        self.assertIn("declared length", validate_payload(Path("model.glb"), payload))

    def test_rejects_glb_declaring_more_bytes_than_available(self):
        payload = b"glTF" + struct.pack("<II", 2, 129) + bytes(116)
        self.assertIn("declared length", validate_payload(Path("model.glb"), payload))

    def test_accepts_compact_png_texture_with_valid_signature(self):
        tiny_png = (
            bytes.fromhex("89504e470d0a1a0a")
            + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
            + png_chunk(b"IDAT", zlib.compress(bytes.fromhex("0000")))
            + png_chunk(b"IEND", b"")
        )
        self.assertLessEqual(len(tiny_png), 100)
        self.assertIsNone(validate_payload(Path("tile.png"), tiny_png))

    def test_validates_tiff_openexr_and_radiance_hdr_signatures(self):
        self.assertIsNone(validate_payload(Path("surface.tif"), b"II*\x00" + bytes(120)))
        self.assertIsNone(validate_payload(Path("sky.exr"), b"\x76\x2f\x31\x01" + bytes(120)))
        self.assertIsNone(validate_payload(Path("sky.hdr"), b"#?RADIANCE\n" + bytes(120)))
        self.assertIn("invalid TIFF", validate_payload(Path("surface.tif"), bytes(128)))
        self.assertIn("invalid OpenEXR", validate_payload(Path("sky.exr"), bytes(128)))
        self.assertIn("invalid Radiance HDR", validate_payload(Path("sky.hdr"), bytes(128)))

    def test_report_counts_new_external_intake_categories_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            glb = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
            category_files = {
                "mint_cc0_architecture_and_interiors": "building.glb",
                "additional_vehicle_models": "vehicle.glb",
                "premium_building_models": "tower.glb",
                "world_detail_models": "tree.glb",
                "polyhaven_models": "prop.glb",
                "cc0_animation_pack": "walk.glb",
            }
            for category, filename in category_files.items():
                folder = root / CATEGORY_PATHS[category][0]
                folder.mkdir(parents=True, exist_ok=True)
                (folder / filename).write_bytes(glb)
            texture_folder = root / CATEGORY_PATHS["external_pbr_texture_maps"][0]
            texture_folder.mkdir(parents=True, exist_ok=True)
            (texture_folder / "asphalt.png").write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(120))
            environment_folder = root / CATEGORY_PATHS["environment_surface_and_sky_maps"][0]
            environment_folder.mkdir(parents=True, exist_ok=True)
            (environment_folder / "sky.hdr").write_bytes(b"#?RADIANCE\n" + bytes(120))

            report = build_report(root)

            for category in category_files:
                self.assertEqual(report["categories"][category]["file_count"], 1)
            self.assertEqual(report["categories"]["external_pbr_texture_maps"]["file_count"], 1)
            self.assertEqual(report["categories"]["environment_surface_and_sky_maps"]["file_count"], 1)
            self.assertFalse(report["production_ready"])

    def test_present_and_valid_files_do_not_certify_production_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
            for rel_paths in CATEGORY_PATHS.values():
                for rel in rel_paths:
                    folder = root / rel
                    folder.mkdir(parents=True, exist_ok=True)
                    (folder / "audit_probe.glb").write_bytes(payload)

            report = build_report(root)

            self.assertEqual(report["missing_categories"], [])
            self.assertEqual(report["invalid_or_unhydrated_count"], 0)
            self.assertTrue(report["asset_integrity_passed"])
            self.assertFalse(report["production_ready"])
            self.assertIn("visual_quality_review", report["production_blockers"])
            self.assertIn("android_device_performance_and_installation_tests", report["production_blockers"])

    def test_missing_required_asset_categories_fail_ci(self):
        self.assertEqual(
            audit_exit_code({"invalid_or_unhydrated_count": 0, "missing_categories": []}),
            0,
        )
        self.assertEqual(
            audit_exit_code({"invalid_or_unhydrated_count": 0, "missing_categories": ["premium_building_models"]}),
            1,
        )
        self.assertEqual(
            audit_exit_code({"invalid_or_unhydrated_count": 1, "missing_categories": []}),
            1,
        )

    def test_report_exposes_missing_clothing_and_animation_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vehicle_dir = root / "assets/models/vehicles"
            vehicle_dir.mkdir(parents=True)
            (vehicle_dir / "test.glb").write_bytes(
                b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
            )
            report = build_report(root)
            self.assertEqual(report["asset_file_count"], 1)
            self.assertEqual(report["total_asset_bytes"], 128)
            self.assertEqual(report["extension_summary"][".glb"]["file_count"], 1)
            self.assertEqual(report["extension_summary"][".glb"]["size_bytes"], 128)
            self.assertEqual(report["invalid_or_unhydrated_count"], 0)
            self.assertIn("clothing", report["missing_categories"])
            self.assertIn("role_npc_models", report["missing_categories"])
            self.assertIn("animations", report["missing_categories"])
            self.assertFalse(report["production_ready"])


    def test_classifies_valid_one_pixel_png_as_palette_swatch_not_broken_asset(self):
        png = make_png(1, 1)
        self.assertTrue(is_tiny_png_swatch(Path("tile.png"), png))
        self.assertIsNone(validate_payload(Path("tile.png"), png))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "assets/models/props/tile.png"
            target.parent.mkdir(parents=True)
            target.write_bytes(png)
            report = build_report(root)
            self.assertEqual(report["invalid_or_unhydrated_count"], 0)
            self.assertEqual(report["tiny_texture_swatch_count"], 1)
            self.assertEqual(report["tiny_texture_swatches"][0]["width"], 1)
            self.assertEqual(report["tiny_texture_swatches"][0]["height"], 1)

    def test_does_not_allow_small_non_png_files_as_palette_swatches(self):
        self.assertIn("suspiciously small", validate_payload(Path("small.jpg"), b"\xff\xd8" + bytes(20)))

    def test_classifies_valid_16px_tile_as_auxiliary_not_production_pbr(self):
        png = make_png(16, 16)
        self.assertLessEqual(len(png), 100)
        self.assertTrue(is_tiny_png_swatch(Path("tile16.png"), png))
        self.assertIsNone(validate_payload(Path("tile16.png"), png))

    def test_rejects_corrupt_tiny_png_even_if_dimensions_look_small(self):
        png = bytearray(make_png(1, 1))
        png[-5] ^= 0x01
        self.assertFalse(is_tiny_png_swatch(Path("broken.png"), bytes(png)))
        self.assertIn("suspiciously small", validate_payload(Path("broken.png"), bytes(png)))



    def test_real_submitted_mechanic_and_faction_paths_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            faction_root = (
                "assets/models/submitted_materials/source_archive/"
                "شخصيات و الزي الرسمي  الفصائل"
            )
            mechanic_dir = root / faction_root / "مكانيكي" / "ذكر"
            guard_dir = root / faction_root / "الحرس الجمهوري" / "0.1" / "ذكر"
            mechanic_dir.mkdir(parents=True)
            guard_dir.mkdir(parents=True)
            valid_glb = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
            (mechanic_dir / "character.fbx").write_bytes(b"Kaydara FBX Binary  " + bytes(16))
            (guard_dir / "guard.glb").write_bytes(valid_glb)

            report = build_report(root)
            self.assertEqual(report["categories"]["job_npc_models"]["file_count"], 1)
            self.assertEqual(report["categories"]["faction_uniform_models"]["file_count"], 1)


    def test_vinish_role_and_hospital_categories_are_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid_glb = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
            for category, filename in (
                ("job_npc_models", "worker.glb"),
                ("faction_uniform_models", "soldier.glb"),
                ("hospital_equipment", "bed.glb"),
            ):
                folder = root / CATEGORY_PATHS[category][0]
                folder.mkdir(parents=True, exist_ok=True)
                (folder / filename).write_bytes(valid_glb)
            report = build_report(root)
            for category in ("job_npc_models", "faction_uniform_models", "hospital_equipment"):
                self.assertEqual(report["categories"][category]["file_count"], 1)


    def test_premium_world_intake_covers_all_five_missing_categories(self):
        expected = {
            "additional_vehicle_models",
            "premium_building_models",
            "world_detail_models",
        }
        self.assertEqual({item["category"] for item in MODELS}, expected)
        self.assertEqual(len(MODELS), 7)
        self.assertEqual({category: sum(item["category"] == category for item in MODELS) for category in expected}, {
            "additional_vehicle_models": 3, "premium_building_models": 2, "world_detail_models": 2
        })
        self.assertEqual(len({item["source_key"] for item in MODELS}), len(MODELS))
        for item in MODELS:
            self.assertEqual(item["license"], "CC0-1.0")
            self.assertEqual(item["url"].rsplit("/", 1)[-1], item["source_key"])
            self.assertIn("cdn.mint.gg", item["url"])
            self.assertTrue(item["path"].endswith(".glb"))
            self.assertGreater(item["triangles"], 18000)
        self.assertEqual(len(TEXTURES), 12)
        self.assertTrue(all("dl.polyhaven.org" in url for _, url, _ in TEXTURES))
        self.assertEqual({item_id.rsplit("_", 1)[-1] for item_id, _, _ in TEXTURES}, {"2k"})
        self.assertEqual({source_page.rsplit("/", 1)[-1] for _, _, source_page in TEXTURES}, {"asphalt_01", "concrete_tile_facade", "pavement_02"})
        self.assertEqual(len(ENVIRONMENTS), 2)
        self.assertTrue(all("dl.polyhaven.org" in item["url"] for item in ENVIRONMENTS))
        self.assertTrue(all(item["license"] == "CC0-1.0" and item["url"].endswith(".exr") for item in ENVIRONMENTS))
        self.assertEqual(ALLOWED_HOSTS, {"cdn.mint.gg", "dl.polyhaven.org"})

    def test_premium_world_inventory_is_complete_before_download(self):
        validate_inventory()

    def test_premium_world_intake_validates_glb_and_real_2k_jpeg_frame(self):
        glb = b"glTF" + struct.pack("<II", 2, 128) + bytes(116)
        validate_glb(glb, 128)
        jpeg = (
            bytes.fromhex("ffd8ffc0")
            + (17).to_bytes(2, "big")
            + bytes([8])
            + (2048).to_bytes(2, "big")
            + (2048).to_bytes(2, "big")
            + bytes([3])
            + bytes(9)
            + bytes(1024)
            + bytes.fromhex("ffd9")
        )
        self.assertEqual(validate_jpeg(jpeg), (2048, 2048))
        with self.assertRaises(ValueError):
            validate_jpeg(bytes.fromhex("ffd8") + bytes(1022) + bytes.fromhex("ffd9"))


    def test_city_world_generator_uses_premium_pbr_materials_with_safe_fallbacks(self):
        world_source = (ROOT / "scripts/world_expansion.gd").read_text(encoding="utf-8")
        for material_name in ("asphalt_01", "concrete_tile_facade", "pavement_02"):
            self.assertIn(f"res://assets/materials/external/polyhaven/{material_name}.tres", world_source)
        self.assertIn("func _load_pbr_material_or_fallback", world_source)
        self.assertIn("if not ResourceLoader.exists(resource_path):", world_source)
        self.assertIn("return fallback", world_source)

    def test_godot_pbr_material_resources_bind_all_four_2k_maps(self):
        material_root = ROOT / "assets/materials/external/polyhaven"
        expected = {
            "asphalt_01": "asphalt_01",
            "concrete_tile_facade": "concrete_tile_facade",
            "pavement_02": "pavement_02",
        }
        for material_name, texture_prefix in expected.items():
            resource = (material_root / f"{material_name}.tres").read_text(encoding="utf-8")
            self.assertIn('type="StandardMaterial3D"', resource)
            for suffix in ("diff_2k", "nor_gl_2k", "rough_2k", "ao_2k"):
                self.assertIn(f"{texture_prefix}_{suffix}.jpg", resource)
            for property_name in ("albedo_texture", "roughness_texture", "normal_enabled", "normal_texture", "ao_enabled", "ao_texture"):
                self.assertIn(property_name, resource)


if __name__ == "__main__":
    unittest.main()
