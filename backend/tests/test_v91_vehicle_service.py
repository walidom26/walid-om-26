"""V91 vehicle service transaction safety contracts."""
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


def test_vehicle_service_uses_serialized_write_transaction():
    source = source_for("service_vehicle")
    assert "Depends(serialized_write_db_dep)" in source
    assert "db.get(OwnedVehicle,vehicle_id)" not in source
    assert ".with_for_update()" in source


def test_vehicle_and_wallet_are_locked_before_service_cost_is_computed():
    source = source_for("service_vehicle")
    vehicle_lock = source.index("select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update()")
    wallet_lock = source.index("select(Profile).where(Profile.account_id==account.id).with_for_update()")
    cost_calculation = source.index("cost=(1000-health)*2")
    assert vehicle_lock < wallet_lock < cost_calculation
    assert "if not profile:" in source
    assert "Player wallet not found" in source


def test_service_still_blocks_auctioned_and_garaged_vehicles():
    source = source_for("service_vehicle")
    assert "select(AuctionListing).where(AuctionListing.item_type==\"vehicle\"" in source
    assert "Cancel or settle the active vehicle auction before service" in source
    assert 'if row.stored:' in source
    assert 'Take the vehicle out of the garage first' in source


def test_service_debits_once_and_records_a_wallet_transaction():
    source = source_for("service_vehicle")
    assert "profile.cash-=cost" in source
    assert 'kind="vehicle_service"' in source
    assert "db.add(WalletTransaction" in source
    assert "db.commit()" in source


def test_zero_cost_service_returns_without_charging():
    source = source_for("service_vehicle")
    assert 'if cost<=0:' in source
    assert 'finish_vehicle_action_request(db,vehicle_id,account.id,request,response)' in source
    assert source.count("db.add(WalletTransaction") == 1


def test_partial_refuel_rounds_up_and_normalizes_out_of_range_fuel():
    source = source_for("service_vehicle")
    # The implementation first converts the persisted value, then clamps it;
    # keep the assertions aligned with that explicit two-step normalization.
    assert "raw_fuel=float(row.fuel)" in source
    assert "current_fuel=min(100.0,max(0.0,raw_fuel))" in source
    assert "row.fuel = current_fuel" in source
    assert "cost=math.ceil((100.0-current_fuel)*15)" in source
    assert "cost=int((100.0-row.fuel)*15)" not in source


def test_non_finite_or_unreadable_legacy_fuel_is_rejected_before_clamping_or_charging():
    source = source_for("service_vehicle")
    assert "except (TypeError,ValueError,OverflowError):" in source
    assert "if not math.isfinite(raw_fuel):" in source
    assert source.index("if not math.isfinite(raw_fuel):") < source.index("current_fuel = min(100.0, max(0.0, raw_fuel))")
    assert 'Stored vehicle fuel is invalid; request administrator review' in source

def test_insurance_actions_are_serialized_idempotent_and_revoke_delegated_leases():
    source = source_for("vehicle_insurance")
    assert "Depends(serialized_write_db_dep)" in source
    assert 'begin_vehicle_action_request(db,vehicle_id,account.id,data.request_id,"insurance"' in source
    assert source.count("finish_vehicle_action_request(") == 2
    vehicle_lock = source.index("select(OwnedVehicle).where(OwnedVehicle.id==vehicle_id).with_for_update()")
    lease_lock = source.index("SELECT booking_id FROM v83_gang_driver_leases")
    claim_mutation = source.index("profile.bank-=deductible")
    assert vehicle_lock < lease_lock < claim_mutation
    assert "status='revoked'" in source
    assert "status='active_driving'" in source



def test_vehicle_upgrades_are_idempotent_and_client_reuses_request_ids():
    source = source_for("upgrade_owned_vehicle")
    assert "Depends(serialized_write_db_dep)" in source
    assert 'begin_vehicle_action_request(db,vehicle_id,account.id,data.request_id,"upgrade"' in source
    assert source.count("finish_vehicle_action_request(") == 1
    assert source.index("finish_vehicle_action_request(") < source.index("db.commit()")
    client = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert '_gang_fleet_request_body("vehicle_upgrade", {"upgrade":upgrade})' in client



def test_vehicle_action_client_clears_successful_upgrade_and_insurance_request_ids():
    client = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert '_gang_fleet_request_body("vehicle_upgrade"' in client and '_gang_fleet_request_body("vehicle_insurance"' in client
    assert 'if success and _pending_gang_fleet_requests.has(_pending_operation):' in client
    assert '_pending_gang_fleet_requests.erase(_pending_operation)' in client



def test_vehicle_customization_is_idempotent_and_keeps_patch_method():
    source = source_for("customize_owned_vehicle")
    assert "Depends(serialized_write_db_dep)" in source
    assert 'begin_vehicle_action_request(db,vehicle_id,account.id,data.request_id,"customize"' in source
    assert source.count("finish_vehicle_action_request(") == 1
    assert source.index("finish_vehicle_action_request(") < source.index("db.commit()")
    client = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
    assert 'func _gang_fleet_request_body(operation: String, payload: Dictionary) -> Dictionary' in client
    assert 'if success and _pending_gang_fleet_requests.has(_pending_operation):' in client
    assert '_gang_fleet_request_body("vehicle_custom", options)' in client



def test_vehicle_service_and_spawn_actions_cache_successful_responses_for_retries():
    service=source_for("service_vehicle")
    assert 'begin_vehicle_action_request(db, vehicle_id, account.id, data.request_id, "service"' in service
    assert service.count("finish_vehicle_action_request(")==3
    assert service.index("finish_vehicle_action_request(")<service.index("db.commit()")
    spawn=source_for("spawn_owned_vehicle")
    assert 'begin_vehicle_action_request(db,vehicle_id,account.id,request_id,"spawn"' in spawn
    assert "vehicle-spawn:" in spawn and "hmac.new(" in spawn
    assert "finish_vehicle_action_request(db,vehicle_id,account.id,request,response)" in spawn


def test_vehicle_action_request_ledger_hashes_payload_and_rejects_mismatched_retries():
    helper=source_for("begin_vehicle_action_request")
    assert "hashlib.sha256(canonical.encode" in helper
    assert "ON CONFLICT(vehicle_id,actor_id,request_id) DO NOTHING" in helper
    assert "payload_hash" in helper
    assert "different data" in helper
    assert 'response["duplicate"] = True' in helper
    assert "CREATE TABLE IF NOT EXISTS vehicle_action_requests" in TEXT
