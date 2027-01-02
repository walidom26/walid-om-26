
"""V94 auction escrow and ownership-transfer integrity contracts."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "main.py"
TEXT = SOURCE.read_text(encoding="utf-8")
TREE = ast.parse(TEXT)


def function(name: str) -> ast.FunctionDef:
    found = [node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1, f"Expected exactly one {name} definition"
    return found[0]


def source_for(name: str) -> str:
    start = TEXT.index(f"def {name}(")
    next_route = TEXT.find("\n@app.", start)
    return TEXT[start: next_route if next_route >= 0 else len(TEXT)]


def test_auction_profile_locks_use_a_stable_sorted_account_order():
    source = TEXT[TEXT.index("def _lock_auction_profiles("):TEXT.index('@app.post("/auction/listings")')]
    assert "sorted({int(account_id)" in source
    assert "Profile.account_id.in_(ids)" in source
    assert ".order_by(Profile.account_id.asc())" in source
    assert ".with_for_update()" in source


def test_bid_refunds_old_bidder_and_debits_new_bidder_in_one_locked_transaction():
    source = source_for("auction_bid")
    assert "Depends(serialized_write_db_dep)" in source
    assert "row.highest_bidder_id==account.id" in source
    assert "_lock_auction_profiles(db,[account.id,old_bidder_id])" in source
    assert "if old_bidder_id and not old:" in source
    assert "bidder.bank-=data.amount" in source
    assert "old.bank+=old_bid" in source
    assert 'kind="auction_escrow"' in source
    assert 'kind="auction_refund"' in source
    assert source.count("db.commit()") == 1


def test_buy_now_locks_all_affected_wallets_and_transfers_item_and_escrow_atomically():
    source = source_for("auction_buy_now")
    assert "Depends(serialized_write_db_dep)" in source
    assert "_lock_auction_profiles(db,[account.id,row.seller_id,row.highest_bidder_id])" in source
    assert "if row.highest_bidder_id and not previous:" in source
    assert "previous.bank+=row.highest_bid" in source
    assert "buyer.bank-=row.buy_now_price" in source
    assert "seller.bank+=row.buy_now_price" in source
    assert "auction_vehicle.owner_account_id=account.id" in source
    assert "property_row.owner_account_id=account.id" in source
    assert 'row.status="sold"' in source
    assert source.count("db.commit()") == 1


def test_cancel_refunds_highest_bidder_and_releases_vehicle_in_same_transaction():
    source = source_for("cancel_auction")
    assert "Depends(serialized_write_db_dep)" in source
    assert "_lock_auction_profiles(db,[row.highest_bidder_id])" in source
    assert "if row.highest_bidder_id and not bidder:" in source
    assert "bidder.bank+=row.highest_bid" in source
    assert "vehicle.stored=True" in source
    assert 'row.status="cancelled"' in source
    assert source.count("db.commit()") == 1


def test_listing_creation_serializes_item_reservation_for_vehicles_and_properties():
    source = source_for("auction_create")
    assert "Depends(serialized_write_db_dep)" in source
    assert "select(OwnedVehicle).where(OwnedVehicle.id==data.item_id).with_for_update()" in source
    assert "select(OwnedProperty).where(OwnedProperty.id==data.item_id).with_for_update()" in source
    assert 'item_type=="property"' in source
    assert '"Property already has an active auction"' in source


def test_expired_auction_settlement_locks_one_listing_at_a_time_and_preserves_unpayable_escrow():
    source = source_for("settle_expired_auctions")
    assert "Depends(serialized_write_db_dep)" in source
    assert ".order_by(AuctionListing.id.asc())" in source
    assert "for listing_id in listing_ids:" in source
    assert "select(AuctionListing).where(AuctionListing.id==listing_id).with_for_update()" in source
    assert "_lock_auction_profiles(db,[row.seller_id,row.highest_bidder_id])" in source
    assert 'if not buyer:' in source
    assert '"review_required"' in source
    assert "buyer.bank+=row.highest_bid" in source
    assert 'kind="auction_refund"' in source
    assert 'row.status="sold"' in source
    assert 'row.status="cancelled"' in source


def test_wallet_and_listing_mutations_keep_ledger_entries():
    bid = source_for("auction_bid")
    buy = source_for("auction_buy_now")
    cancel = source_for("cancel_auction")
    assert "db.add(WalletTransaction" in bid
    assert "db.add(WalletTransaction" in buy
    assert "db.add(WalletTransaction" in cancel

def test_malformed_legacy_escrow_is_rejected_before_any_wallet_transfer():
    helper_start = TEXT.index("def _auction_escrow_integrity_error(")
    helper_end = TEXT.index('@app.post("/auction/listings")', helper_start)
    helper = TEXT[helper_start:helper_end]
    assert "highest_bid < 0" in helper
    assert "highest_bidder_id is None and highest_bid != 0" in helper
    assert "highest_bid < start_price" in helper
    assert "buy_now_price < start_price" in helper

    for name in ("auction_bid", "auction_buy_now", "cancel_auction"):
        source = source_for(name)
        assert "_auction_escrow_integrity_error(row)" in source
        assert source.index("_auction_escrow_integrity_error(row)") < source.index("_lock_auction_profiles")

    settlement = source_for("settle_expired_auctions")
    assert "_auction_escrow_integrity_error(row)" in settlement
    assert 'row.status="review_required"' in settlement
    assert settlement.index("_auction_escrow_integrity_error(row)") < settlement.index("_lock_auction_profiles")


def test_auction_board_is_authenticated_server_scoped_and_hides_seller_ids():
    source = source_for("auction_list")
    assert "account:Account=Depends(current_account)" in source
    assert "Account.server_id==account.server_id" in source
    assert '"seller_name":' in source
    assert '"seller_id":' not in source


def test_auction_bid_and_buy_now_reject_other_server_participants():
    for name in ("auction_bid", "auction_buy_now"):
        source = source_for(name)
        assert "seller_account=db.get(Account,row.seller_id)" in source
        assert "seller_account.server_id!=account.server_id" in source
        assert "highest_account.server_id!=account.server_id" in source


def test_expired_auction_settlement_refunds_cross_server_escrow():
    source = source_for("settle_expired_auctions")
    assert "seller_account=db.get(Account,row.seller_id)" in source
    assert "buyer_account=db.get(Account,row.highest_bidder_id)" in source
    assert "seller_account.server_id!=buyer_account.server_id" in source
    assert 'kind="auction_refund"' in source


def test_auction_board_api_request_uses_character_authentication():
    api = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert 'return _send("auction_list", "/auction/listings", HTTPClient.METHOD_GET, {}, true)' in api

def test_vehicle_auction_creation_rejects_impounds_and_active_driving_leases():
    source = source_for("auction_create")
    assert "item.lease_token or item.lease_until>now" in source
    assert "VehicleImpound.vehicle_id==item.id" in source
    assert "if impound:" in source
    assert source.index("if impound:") < source.index("item.stored=False")
    assert source.index("item.lease_token or item.lease_until>now") < source.index("item.stored=False")
