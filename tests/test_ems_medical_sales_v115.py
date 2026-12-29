"""EMS medical sales must be rank-gated, nearby, server-scoped and atomic."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
UI = (ROOT / "scripts/systems/ems_hospital.gd").read_text(encoding="utf-8")


def test_medical_sales_endpoint_enforces_ems_membership_duty_and_rank():
    assert '@app.post("/ems/medical-sales")' in MAIN
    assert 'member.faction_id != "ems" or not member.on_duty' in MAIN
    assert '"blood_bag": {"price": 450, "min_rank": 1' in MAIN
    assert '"medicine": {"price": 160, "min_rank": 5' in MAIN
    assert '"painkiller": {"price": 90, "min_rank": 5' in MAIN


def test_medical_sales_require_same_server_fresh_positions_and_close_handoff():
    assert 'buyer.server_id != seller.server_id' in MAIN
    assert 'updated_at' in MAIN
    assert 'total_seconds() > 10.0' in MAIN
    assert 'if distance > 6.0' in MAIN


def test_medical_sale_moves_inventory_and_cash_in_one_database_transaction():
    assert 'stock.quantity -= data.quantity' in MAIN
    assert 'buyer_stock.quantity += data.quantity' in MAIN
    assert 'buyer_profile.cash -= total' in MAIN
    assert 'seller_profile.cash += total' in MAIN
    assert 'db.add(WalletTransaction(account_id=buyer.id' in MAIN
    assert 'db.add(WalletTransaction(account_id=seller.id' in MAIN
    assert 'db.commit()' in MAIN


def test_ems_ui_exposes_blood_bag_early_and_medicine_from_public_rank_four():
    assert 'sale_item_select.add_item("كيس دم")' in UI
    assert 'if public_rank >= 4:' in UI
    assert 'ApiClient.sell_ems_medical_item(target_id, item_id' in UI
    assert 'operation == "ems_medical_sale"' in UI
    assert 'func sell_ems_medical_item(' in API
    assert '"/ems/medical-sales"' in API
