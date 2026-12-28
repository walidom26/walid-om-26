from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = (ROOT / "backend" / "app" / "medical_stockroom_v1.py").read_text(encoding="utf-8")
MAIN = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
UI = (ROOT / "scripts" / "ui" / "faction_recruitment_panel.gd").read_text(encoding="utf-8")
WORLD = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")


class MedicalStockroomTests(unittest.TestCase):
    def test_server_registers_dedicated_stockroom(self):
        self.assertIn("register_medical_stockroom(app, Base, engine", MAIN)
        self.assertIn('@app.get("/medical/stockroom")', BACKEND)
        self.assertIn('@app.post("/medical/stockroom/collect/{item_id}")', BACKEND)

    def test_only_on_duty_ems_members_can_access(self):
        self.assertIn('member.faction_id != "ems"', BACKEND)
        self.assertIn('if not member.on_duty:', BACKEND)

    def test_each_medical_item_has_its_own_cooldown(self):
        self.assertIn('UniqueConstraint("account_id", "item_id", name="uq_medical_stockroom_account_item")', BACKEND)
        self.assertIn('"bandage"', BACKEND)
        self.assertIn('"painkiller"', BACKEND)
        self.assertIn('"blood_bag"', BACKEND)
        self.assertIn('"treatment_bag"', BACKEND)
        self.assertIn('ready_at = now + item["seconds"]', BACKEND)

    def test_collection_is_manual_and_accumulates_inventory(self):
        self.assertIn('stock.quantity += item["qty"]', BACKEND)
        self.assertIn('"manual_collection": True', BACKEND)
        self.assertIn('"independent_cooldowns": True', BACKEND)
        self.assertIn('claim.pressed.connect', UI)

    def test_hospital_interaction_opens_medical_stockroom(self):
        self.assertIn('"medical_store", "pharmacy":', WORLD)
        self.assertIn('open_world_medical_stockroom', WORLD)

    def test_client_has_fetch_and_individual_collect_calls(self):
        self.assertIn('func fetch_medical_stockroom() -> Error:', API)
        self.assertIn('"/medical/stockroom"', API)
        self.assertIn('func collect_medical_stockroom_item(item_id: String) -> Error:', API)

    def test_ui_shows_individual_remaining_time(self):
        self.assertIn('_render_medical_stockroom_countdowns()', UI)
        self.assertIn('_format_armory_time(remaining)', UI)
        self.assertIn('claim.text = "صرف" if remaining == 0 else _format_armory_time(remaining)', UI)


if __name__ == "__main__":
    unittest.main()
