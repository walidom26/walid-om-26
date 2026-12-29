"""V99 faction finance integrity and permission contracts."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "v99_faction_finance.py"
TEXT = SOURCE.read_text(encoding="utf-8")
MAIN = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
TREE = ast.parse(TEXT)


def function(name):
    found = [node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1
    return found[0]


def test_finance_is_server_scoped_and_starts_with_no_free_faction_balance():
    assert 'Column("server_id", String(40), nullable=False)' in TEXT
    assert 'balance=0, updated_at=now' in TEXT
    assert 'UniqueConstraint("server_id", "faction_id"' in TEXT
    assert 'CORE_FACTIONS = {"police", "army", "republican_guard", "ems"}' in TEXT


def test_procurement_requires_duty_and_idempotency_key():
    assert 'idempotency_key: str = Field(min_length=16, max_length=96)' in TEXT
    assert 'member_context(account, db, duty=True, minimum_rank=2)' in TEXT
    assert 'requests.c.idempotency_key == data.idempotency_key' in TEXT
    assert '"replayed": True' in TEXT


def test_purchase_approval_is_separated_from_requester_and_requires_rank_nine():
    start = TEXT.index("def v99_procurement_decide(")
    end = TEXT.index('\n    @app.post("/v99/factions/stock/issue")', start)
    source = TEXT[start:end]
    assert "duty=True, minimum_rank=9" in source
    assert 'row["requester_id"] == account.id' in source
    assert "لا يمكن اعتماد طلب الشراء الذي أنشأته" in source
    assert "row[\"status\"] != \"pending\"" in source
    assert "balance >= row[\"total_price\"]" in source
    assert 'f"procurement:{request_id}:approve"' in source


def test_stock_issue_enforces_rank_caps_and_available_quantity():
    start = TEXT.index("def v99_stock_issue(")
    end = TEXT.index('\n    @app.post("/v99/admin/factions/treasury/fund")', start)
    source = TEXT[start:end]
    assert "duty=True" in source
    assert 'public_rank = int(member.rank) - 1' in source
    assert 'data.quantity > int(item["max_issue"])' in source
    assert 'int(stock["quantity"]) < data.quantity' in source
    assert "stock_issued" in source


def test_only_admin_can_fund_and_references_are_unique():
    start = TEXT.index("def v99_treasury_fund(")
    source = TEXT[start:]
    assert "account.role not in ADMIN_ROLES" in source
    assert "admin-fund:" in source
    assert "مرجع التمويل مستخدم مسبقاً" in source


def test_every_mutating_route_uses_serialized_write_dependency():
    for route in ("v99_procurement_create", "v99_procurement_decide", "v99_stock_issue", "v99_treasury_fund"):
        start = TEXT.index(f"def {route}(")
        next_route = TEXT.find("\n    @app.", start + 1)
        source = TEXT[start:next_route if next_route >= 0 else len(TEXT)]
        assert "Depends(write_db_dep)" in source


def test_finance_module_compiles_as_python_source():
    compile(TEXT, str(SOURCE), "exec")


def test_stock_issue_replay_rejects_changed_payload():
    start = TEXT.index("def v99_stock_issue(")
    end = TEXT.index('\n    @app.post("/v99/admin/factions/treasury/fund")', start)
    source = TEXT[start:end]
    assert "previous_issue.item_key != data.item_key" in source
    assert "int(previous_issue.quantity) != data.quantity" in source
    assert "مفتاح الصرف مستخدم مع بيانات مختلفة" in source


def test_overview_does_not_mutate_or_create_treasury_on_read():
    start = TEXT.index("def v99_finance_overview(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert "select(treasury.c.balance)" in source
    assert 'balance = int(treasury_row.balance) if treasury_row else 0' in source
    assert "get_treasury(" not in source
    assert "db.commit()" not in source


def test_procurement_list_limits_low_rank_members_to_their_own_requests():
    start = TEXT.index("def v99_procurement_list(")
    end = TEXT.index('\n    @app.post("/v99/factions/procurement")', start)
    source = TEXT[start:end]
    assert "member_context(account, db)" in source
    assert "int(member.rank) - 1 < 7" in source
    assert "requests.c.requester_id == account.id" in source
    assert '"can_decide": bool(member.on_duty and int(member.rank) - 1 >= 9)' in source


def test_overview_exposes_server_authoritative_action_permissions():
    start = TEXT.index("def v99_finance_overview(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert '"can_request": bool(member.on_duty and int(member.rank) - 1 >= 2)' in source
    assert '"can_issue": bool(member.on_duty)' in source


def test_write_routes_lock_actor_before_membership_and_idempotency_checks():
    for route in ("v99_procurement_create", "v99_procurement_decide", "v99_stock_issue", "v99_treasury_fund"):
        start = TEXT.index(f"def {route}(")
        next_route = TEXT.find('\n    @app.', start + 1)
        source = TEXT[start:next_route if next_route >= 0 else len(TEXT)]
        assert "lock_actor(db, account)" in source
    assert "Account.id == account.id).with_for_update()" in TEXT


def test_stock_issue_delivers_player_inventory_in_same_transaction():
    assert 'PlayerItem = ns["PlayerItem"]' in TEXT
    start = TEXT.index("def v99_stock_issue(")
    end = TEXT.index('\n    @app.post("/v99/admin/factions/treasury/fund")', start)
    source = TEXT[start:end]
    assert "PlayerItem.account_id == account.id" in source
    assert "PlayerItem.item_id == data.item_key" in source
    assert "player_item.quantity += data.quantity" in source
    assert 'item_id=data.item_key' in source
    assert 'db.commit()' in source


def test_finance_overview_reports_server_scoped_payroll_expense_for_last_30_days():
    assert 'WalletTransaction = ns["WalletTransaction"]' in TEXT
    start = TEXT.index("def v99_finance_overview(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert "payroll_since = datetime.fromtimestamp(time.time() - 30 * 86400, timezone.utc)" in source
    assert "WalletTransaction.kind == \"faction_salary\"" in source
    assert "Account.server_id == account.server_id" in source
    assert "WalletTransaction.reason.like(f\"{member.faction_id}:rank_%\")" in source
    assert '"payroll_expense_30d": int(payroll_row[0] or 0)' in source
    assert '"payroll_payments_30d": int(payroll_row[1] or 0)' in source


def test_business_supply_contract_uses_escrow_and_independent_delivery_confirmation():
    assert "v99_business_faction_contracts" in TEXT
    assert "uq_v99_business_contract_idempotency" in TEXT
    assert 'models = getattr(app.state, "v53_business_models", None)' in TEXT
    assert 'app.state.v53_business_models' in (ROOT / "backend/app/v53_player_businesses.py").read_text(encoding="utf-8")
    offer = TEXT[TEXT.index("def v99_business_contract_offer("):TEXT.index('\n    @app.get("/v99/factions/business-contracts")')]
    decide = TEXT[TEXT.index("def v99_business_contract_decide("):TEXT.index('\n    @app.post("/v99/business-contracts/{contract_id}/deliver")')]
    deliver = TEXT[TEXT.index("def v99_business_contract_deliver("):TEXT.index('\n    @app.post("/v99/factions/business-contracts/{contract_id}/confirm")')]
    confirm = TEXT[TEXT.index("def v99_business_contract_confirm("):]
    assert "data.faction_id" in offer and "data.idempotency_key" in offer
    assert 'status="pending"' in offer
    assert "minimum_rank=9" in decide and "duty=True" in decide
    assert 'treasury.c.balance - row["amount"]' in decide
    assert 'status="approved"' in decide and '"contract_escrow"' in decide
    assert 'row["business_owner_id"] == account.id' in deliver
    assert 'status="delivered"' in deliver
    assert 'row["approver_id"] == account.id' in confirm
    assert 'status="paid"' in confirm and 'business.balance += int(row["amount"])' in confirm
    assert "BusinessLedger(" in confirm and "db.commit()" in confirm



def test_business_contract_offer_retry_replays_same_contract_and_rejects_changed_payload():
    start = TEXT.index("def v99_business_contract_offer(")
    end = TEXT.index('\n    @app.get("/v99/business-contracts/mine")', start)
    source = TEXT[start:end]
    assert 'previous = db.execute(select(contracts)' in source
    assert 'contracts.c.idempotency_key == data.idempotency_key' in source
    assert 'str(previous["title"]) == data.title.strip()' in source
    assert 'str(previous["details"]) == data.details.strip()' in source
    assert '"replayed": True' in source
    assert 'مفتاح العرض مستخدم مع بيانات مختلفة' in source


def test_business_contract_mutations_are_serialized_and_actor_locked():
    for route in (
        "v99_business_contract_offer", "v99_business_contract_decide",
        "v99_business_contract_deliver", "v99_business_contract_confirm",
    ):
        start = TEXT.index(f"def {route}(")
        next_route = TEXT.find("\n    @app.", start + 1)
        source = TEXT[start:next_route if next_route >= 0 else len(TEXT)]
        assert "Depends(write_db_dep)" in source
        assert "lock_actor(db, account)" in source


def test_faction_fleet_expenses_are_server_priced_audited_and_idempotent():
    start = TEXT.index("def v99_faction_fleet_expense(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert "member_context(account, db, duty=True)" in source
    assert "FactionVehicleLease.account_id == account.id" in source
    assert "FactionVehicleLease.faction_id == member.faction_id" in source
    assert "FactionVehicleLease.expires_at > now" in source
    assert 'action_rates = {' in source
    assert "data.amount" not in source and "data.price" not in source
    assert "treasury.c.balance >= amount" in source
    assert 'f"fleet-expense:' in source
    assert 'f"fleet_{data.action}"' in source
    assert "lock_actor(db, account)" in source
    assert "db.commit()" in source


def test_finance_overview_reports_fleet_operating_expenses_without_mutating_treasury():
    start = TEXT.index("def v99_finance_overview(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert '"fleet_expense_30d": abs(int(fleet_row[0] or 0))' in source
    assert '"fleet_service_events_30d": int(fleet_row[1] or 0)' in source
    assert 'ledger.c.event_key.in_(("fleet_refuel", "fleet_repair"))' in source
    assert "db.commit()" not in source


def test_fleet_expense_retry_is_safe_after_vehicle_return_or_lease_expiry():
    start = TEXT.index("def v99_faction_fleet_expense(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert "FactionVehicleLease.account_id == account.id" in source
    assert "FactionVehicleLease.faction_id == member.faction_id" in source
    assert "if previous:" in source
    assert source.index("if previous:") < source.index("if not lease.active or int(lease.expires_at) <= now:")
    assert '"replayed": True' in source


def test_faction_vehicle_dispatch_and_return_use_serialized_account_lock():
    dispatch_start = MAIN.index("def dispatch_faction_vehicle(")
    dispatch_end = MAIN.index('\n@app.post("/factions/garage/return")', dispatch_start)
    dispatch = MAIN[dispatch_start:dispatch_end]
    assert "Depends(serialized_write_db_dep)" in dispatch
    assert "select(Account).where(Account.id==account.id).with_for_update()" in dispatch
    return_start = MAIN.index("def return_faction_vehicle(")
    return_end = MAIN.index('\n@app.post("/inventory/use")', return_start)
    returned = MAIN[return_start:return_end]
    assert "Depends(serialized_write_db_dep)" in returned
    assert "FactionVehicleLease.account_id==account.id" in returned
    assert '"replayed":True' in returned
    assert "vehicle.return" in returned


def test_fleet_history_is_server_scoped_rank_limited_and_read_only():
    start = TEXT.index("def v99_faction_fleet_history(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert 'member_context(account, db)' in source
    assert 'Account.server_id == account.server_id' in source
    assert 'int(member.rank) - 1 < 9' in source
    assert 'FactionActionLog.account_id == account.id' in source
    assert 'ledger.c.actor_id == account.id' in source
    assert '"scope": "faction" if int(member.rank) - 1 >= 9 else "personal"' in source
    assert 'db.commit()' not in source
    assert 'vehicle.dispatch' in source and 'vehicle.return' in source
    assert 'fleet_refuel' in source and 'fleet_repair' in source


def test_fleet_inspection_and_return_retry_same_payload_without_duplicate_rows():
    source = (ROOT / "backend" / "app" / "v57_faction_fleet.py").read_text(encoding="utf-8")
    return_start = source.index('def v57_return_fleet(')
    history_start = source.index('@app.get("/v57/fleet/history")', return_start)
    returned = source[return_start:history_start]
    assert "existing_return = db.scalar(select(FleetReturn)" in returned
    assert '"replayed": True' in returned
    assert "different inspection data" in returned
    inspect_start = source.index('def v57_inspect_fleet(')
    inspect = source[inspect_start:]
    assert "existing = db.scalar(select(FleetInspection)" in inspect
    assert '"replayed": True' in inspect
    assert "FactionMembership.account_id == account.id" in returned
    assert "FactionMembership.account_id == account.id" in inspect


def test_v99_fleet_register_includes_v57_inspection_and_return_events():
    start = TEXT.index("def v99_faction_fleet_history(")
    end = TEXT.index('\n    @app.get("/v99/factions/finance/ledger")', start)
    source = TEXT[start:end]
    assert '"fleet.return"' in source
    assert '"fleet.checkout_inspection"' in source
