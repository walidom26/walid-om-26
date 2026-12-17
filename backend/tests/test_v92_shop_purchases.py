"""V92 shop purchase concurrency and wallet consistency contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "main.py"
TEXT = SOURCE.read_text(encoding="utf-8")


def source_for(name: str) -> str:
    start = TEXT.index(f"def {name}(")
    next_route = TEXT.find("\n@app.", start)
    return TEXT[start: next_route if next_route >= 0 else len(TEXT)]


def test_shop_purchase_uses_serialized_write_transaction():
    source = source_for("shop_buy")
    assert "Depends(serialized_write_db_dep)" in source


def test_wallet_is_locked_and_checked_before_inventory_changes():
    source = source_for("shop_buy")
    wallet_lock = source.index("select(Profile).where(Profile.account_id == account.id).with_for_update()")
    balance_check = source.index("if profile.cash < price:")
    item_lookup = source.index("select(PlayerItem)")
    assert wallet_lock < balance_check < item_lookup
    assert 'raise HTTPException(404, "Player wallet not found")' in source


def test_existing_inventory_stack_is_locked_before_increment():
    source = source_for("shop_buy")
    assert ".with_for_update()" in source
    assert "item.quantity += 1" in source
    assert "PlayerItem(account_id=account.id, item_id=data.item_id, quantity=0)" in source


def test_purchase_debit_and_inventory_grant_share_one_commit():
    source = source_for("shop_buy")
    assert "profile.cash -= price" in source
    assert 'kind="shop_purchase"' in source
    assert "db.add(WalletTransaction" in source
    assert source.count("db.commit()") == 1


def test_invalid_item_and_insufficient_funds_do_not_reach_grant():
    source = source_for("shop_buy")
    assert 'if data.item_id not in ITEM_CATALOG:' in source
    assert 'raise HTTPException(404, "Item not found")' in source
    assert 'raise HTTPException(400, "Insufficient cash")' in source
    assert source.index("if profile.cash < price:") < source.index("item.quantity += 1")
