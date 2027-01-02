"""EMS medical sales contract: rank gates, live proximity, consent and atomic settlement."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
SALES = (ROOT / "backend/app/quick_actions_v71.py").read_text(encoding="utf-8")
API = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
UI = (ROOT / "scripts/systems/ems_hospital.gd").read_text(encoding="utf-8")


def test_sales_catalog_matches_the_mobile_inventory_and_rank_progression():
    assert 'item_id: str = Field(pattern="^(blood_bag|bandage|medical_kit|painkiller|medicine|pills|treatment_bag)$")' in SALES
    assert '"blood_bag": 450' in SALES
    assert '"medical_kit": 250' in SALES
    assert '"treatment_bag": 350' in SALES
    assert 'minimum_rank = 0 if data.item_id == "blood_bag" else 4' in SALES
    assert 'public_rank = max(0, int(member.rank or 1) - 1)' in SALES
    assert 'public_rank >= 4' in UI
    assert 'sale_item_select.add_item("كيس دم • $450")' in UI


def test_sales_require_ems_duty_and_server_verified_nearby_players():
    assert 'member = _official_member(account, db, "ems")' in SALES
    assert 'actor_account.server_id != target_account.server_id' in SALES
    assert 'now_mono - float(actor_pose[3]) > 8.0' in SALES
    assert 'now_mono - float(target_pose[3]) > 8.0' in SALES
    assert 'target_session[0] != actor_session[0]' in SALES
    assert 'distance > radius' in SALES
    assert '@app.get("/rp/medical-sales/nearby")' in SALES
    assert 'if distance <= 6.0' in SALES


def test_sale_is_buyer_accepted_and_cash_inventory_settle_together():
    assert '@app.post("/rp/medical-sales/{sale_id}/respond")' in SALES
    assert 'if not data.accepted:' in SALES
    assert 'seller_stock.quantity -= row.quantity' in SALES
    assert 'buyer_stock.quantity += row.quantity' in SALES
    assert 'buyer_profile.cash -= total' in SALES
    assert 'seller_profile.cash += total' in SALES
    assert 'WalletTransaction(account_id=account.id' in SALES
    assert 'WalletTransaction(account_id=row.seller_id' in SALES
    assert 'row.status = "accepted"' in SALES
    assert 'db.commit()' in SALES


def test_godot_client_and_ui_use_the_real_rp_routes_and_catalog():
    assert '"/rp/medical-sales"' in API
    assert '"/rp/medical-sales/nearby"' in API
    assert 'not ["blood_bag","bandage","medical_kit","painkiller","medicine","pills","treatment_bag"].has(item_id)' in API
    assert 'func fetch_nearby_ems_medical_buyers() -> Error:' in API
    assert 'ApiClient.sell_ems_medical_item(target_id, item_id' in UI
    assert 'operation == "ems_medical_sale"' in UI
    assert 'sale_target_select = OptionButton.new()' in UI
