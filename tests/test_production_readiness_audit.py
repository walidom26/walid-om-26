import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ProductionAuditTests(unittest.TestCase):
    def test_audit_is_current_honest_and_reproducible(self):
        subprocess.run(
            [sys.executable, str(ROOT / "tools/production_readiness_audit.py")],
            check=True,
        )
        project = (ROOT / "project.godot").read_text(encoding="utf-8")
        version = "V63" if "WISE CITY RP V63" in project else None
        self.assertIsNotNone(version, "audit must track the current project release")
        report_path = ROOT / f"docs/PRODUCTION_READINESS_AUDIT_{version}_AR.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))

        self.assertEqual(report["base_version"], version)
        self.assertEqual(report["release_decision"], "NOT_PRODUCTION_READY")
        self.assertGreaterEqual(report["summary"]["vehicle_model_count"], 25)
        self.assertGreaterEqual(report["summary"]["character_model_count"], 2)
        self.assertGreaterEqual(report["summary"]["building_model_count"], 5)
        self.assertGreater(report["summary"]["interior_model_count"], 0)
        self.assertGreaterEqual(report["summary"]["animation_model_count"], 12)
        self.assertGreaterEqual(report["summary"]["audio_asset_count"], 4)
        self.assertGreaterEqual(report["summary"]["curated_models_missing_import_sidecars"], 0)
        self.assertEqual(report["import_readiness"]["missing_import_sidecar_count"], report["summary"]["curated_models_missing_import_sidecars"])
        self.assertGreaterEqual(report["summary"]["clothing_model_count"], 14)
        self.assertEqual(report["economy"]["canonical_currency"], "USD")
        self.assertEqual(report["economy"]["gold_wallet"], "IMPLEMENTED")
        self.assertTrue((ROOT / "backend/app/v57_economy_and_race_prizes.py").is_file())
        self.assertIn("GoldWallet", (ROOT / "backend/app/v57_economy_and_race_prizes.py").read_text(encoding="utf-8"))
        self.assertEqual(report["verified_tests"]["economy_currency_consistency"], "PASS")
        self.assertTrue(any("ترخيص" in item for item in report["production_blockers"]))
        self.assertEqual(
            report["verified_tests"]["godot_import_and_runtime"],
            "NOT RUN in this audit",
        )


if __name__ == "__main__":
    unittest.main()
