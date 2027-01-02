"""Contracts for rank-gated EMS stockroom and live client cooldowns."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
STOCK = (ROOT / "backend/app/medical_stockroom_v1.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
PANEL = (ROOT / "scripts/ui/medical_stockroom_panel.gd").read_text(encoding="utf-8")
WORLD = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")
EMS_UI = (ROOT / "scripts/systems/ems_hospital.gd").read_text(encoding="utf-8")


def test_stockroom_is_registered_and_exposes_server_inventory_and_claim_routes():
    assert "register_medical_stockroom(" in MAIN
    assert '@app.get("/medical/stockroom")' in STOCK
    assert '@app.post("/medical/stockroom/collect/{item_id}")' in STOCK


def test_only_on_duty_ems_can_claim_and_each_item_has_its_own_cooldown():
    assert 'member.faction_id != "ems"' in STOCK
    assert "if not member.on_duty:" in STOCK
    assert 'UniqueConstraint("account_id", "item_id", name="uq_medical_stockroom_account_item")' in STOCK
    assert 'ready_at = now + item["seconds"]' in STOCK


def test_ems_rank_unlocks_match_the_requested_progression():
    assert '"blood_bag", "qty": 1, "seconds": 900, "rank": 1' in STOCK
    assert '"bandage", "qty": 5' in STOCK
    assert '"painkiller", "qty": 3' in STOCK
    assert '"treatment_bag", "qty": 1' in STOCK
    assert '"required_rank": item["rank"]' in STOCK


def test_stockroom_has_api_calls_and_world_hospital_interaction():
    assert 'func fetch_medical_stockroom() -> Error:' in API
    assert '"/medical/stockroom"' in API
    assert 'func collect_medical_stockroom_item(item_id: String) -> Error:' in API
    assert 'ApiClient.call("open_stockroom")' not in WORLD
    assert 'medical_stockroom_panel.call("open_stockroom")' in WORLD
    assert 'medical_stockroom_panel.call("handle_api_result"' in WORLD


def test_ui_shows_inventory_and_individual_server_cooldowns():
    assert "cooldown_remaining" in PANEL
    assert "inventory_quantity" in PANEL
    assert "ApiClient.collect_medical_stockroom_item(item_id)" in PANEL
    assert "_render_countdowns()" in PANEL


def test_ems_progression_gates_match_public_ranks_zero_through_thirteen():
    assert '"ems.blood_sales":1' in MAIN
    assert '"ems.treat":3' in MAIN
    assert '"ems.pharmacy_sales":5' in MAIN
    assert '"ems.dispatch":6' in MAIN
    assert '"ems.revive":6' in MAIN
    caps = (ROOT / "backend/app/factions_v23.py").read_text(encoding="utf-8")
    assert '"ems.blood_sales": 1' in caps
    assert '"ems.treat": 3' in caps
    assert '"ems.pharmacy_sales": 5' in caps
    assert '"ems.dispatch": 6' in caps
    assert '"ems.transport": 6' in caps
    assert '"ems.revive": 6' in caps
    assert '"ems.manage": 11' in caps
    assert '"ems": ("ems", 6)' in MAIN
    assert 'RANKS.find(current_rank) < 2' in EMS_UI
    assert 'RANKS.find(current_rank) < 5' in EMS_UI
    assert 'const RANKS := ["ممرض", "مسعف", "مسعف أول", "فني طبي"' in EMS_UI


def test_ems_client_never_mints_local_pay_or_promotions_for_server_missions():
    assert "never mint local cash or promotions" in EMS_UI
    assert "650 + patient_hp * 3" not in EMS_UI
    assert "ترقية آلية حسب الخبرة والمهام" not in EMS_UI


def test_ems_hospital_console_uses_server_career_and_no_local_payroll_or_staff_promotions():
    assert "ApiClient.fetch_v41_faction_career(12)" in EMS_UI
    assert 'payload.get("salary_per_30_minutes", 0)' in EMS_UI
    assert 'payload.get("xp_per_30_minutes", 0)' in EMS_UI
    assert "_open_authoritative_faction_panel" in EMS_UI
    assert "wages += pay" not in EMS_UI
    assert 'e["rank"] = career_rank' not in EMS_UI
