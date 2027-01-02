"""V94 atomic fine payment and vehicle impound release contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def source_for(name: str) -> str:
    start = TEXT.index(f"def {name}(")
    next_route = TEXT.find("\n@app.", start)
    return TEXT[start: next_route if next_route >= 0 else len(TEXT)]


def test_fine_payment_serializes_and_locks_fine_and_wallet():
    source = source_for("pay_fine")
    assert "Depends(serialized_write_db_dep)" in source
    assert "TrafficFine.id == fine_id, TrafficFine.account_id == account.id" in source
    assert "Profile.account_id == account.id).with_for_update()" in source
    assert "if fine.paid:" in source
    assert 'raise HTTPException(409, "Fine already paid")' in source


def test_fine_payment_debit_and_paid_flag_share_one_ledger_commit():
    source = source_for("pay_fine")
    assert "if fine.amount <= 0:" in source
    assert "Fine amount is invalid; request administrator review" in source
    assert "profile.cash -= fine.amount" in source
    assert "fine.paid = True" in source
    assert 'kind="traffic_fine"' in source
    assert source.count("db.commit()") == 1


def test_impound_release_locks_owned_record_wallet_and_vehicle():
    source = source_for("release_impounded_vehicle")
    assert "Depends(serialized_write_db_dep)" in source
    assert "VehicleImpound.id == impound_id" in source
    assert "VehicleImpound.owner_account_id == account.id" in source
    assert "OwnedVehicle.server_id == account.server_id" in source
    assert ").with_for_update()" in source
    assert "Profile.account_id == account.id).with_for_update()" in source
    assert "OwnedVehicle.id == row.vehicle_id).with_for_update()" in source


def test_impound_release_never_charges_if_vehicle_record_is_missing():
    source = source_for("release_impounded_vehicle")
    assert "if not vehicle or vehicle.server_id != account.server_id or vehicle.owner_account_id != account.id:" in source
    assert source.index("if not vehicle or vehicle.server_id != account.server_id or vehicle.owner_account_id != account.id:") < source.index("profile.cash -= row.fee")


def test_impound_release_invalidates_any_stale_vehicle_lease():
    source = source_for("release_impounded_vehicle")
    assert "if row.fee < 0:" in source
    assert "Impound fee is invalid; request administrator review" in source
    assert "vehicle.stored = True" in source
    assert "vehicle.locked = True" in source
    assert "vehicle.lease_token = None" in source
    assert "vehicle.lease_until = 0" in source
    assert "vehicle.last_state_at = 0" in source


def test_both_payments_record_one_wallet_transaction():
    assert source_for("pay_fine").count("db.add(WalletTransaction") == 1
    assert source_for("release_impounded_vehicle").count("db.add(WalletTransaction") == 1

def test_invalid_legacy_amounts_are_rejected_before_wallet_access_or_debit():
    fine = source_for("pay_fine")
    assert fine.index("if fine.amount <= 0:") < fine.index("select(Profile)")
    assert fine.index("if fine.amount <= 0:") < fine.index("profile.cash -= fine.amount")

    release = source_for("release_impounded_vehicle")
    assert release.index("if row.fee < 0:") < release.index("select(Profile)")
    assert release.index("if row.fee < 0:") < release.index("profile.cash -= row.fee")


def test_reimpound_reopens_released_unique_vehicle_record_without_duplicate_insert():
    source = source_for("impound_vehicle")
    assert "Depends(serialized_write_db_dep)" in source
    assert "OwnedVehicle.id == data.vehicle_id" in source
    assert "OwnedVehicle.server_id == actor.server_id" in source
    assert "Account.server_id == actor.server_id" in source
    assert "join(Account, Account.id == OwnedVehicle.owner_account_id)" in source
    assert ").with_for_update()" in source
    assert "VehicleImpound.vehicle_id == vehicle.id).with_for_update()" in source
    assert "if existing and not existing.released:" in source
    assert "row = existing" in source
    assert "row.released = False" in source
    assert source.count("db.add(row)") == 1
    assert "row.created_at = datetime.now(timezone.utc)" in source
