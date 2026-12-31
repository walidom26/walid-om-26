
"""V93 business ownership and passive-income transaction integrity contracts."""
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


def test_business_purchase_serializes_wallet_and_uses_unique_key_conflict_safely():
    source = source_for("business_buy")
    assert "Depends(serialized_write_db_dep)" in source
    assert "select(Profile).where(Profile.account_id==account.id).with_for_update()" in source
    assert "BusinessOwnership.server_id==account.server_id" in source
    assert "BusinessOwnership.business_key==data.business_id" in source
    assert "except IntegrityError:" in source
    assert "db.rollback()" in source
    assert 'raise HTTPException(409,"Business already owned")' in source


def test_purchase_sets_income_clock_and_commits_debit_and_ownership_together():
    source = source_for("business_buy")
    assert "last_collect=now" in source
    assert "profile.bank-=price" in source
    assert "db.add(row)" in source
    assert 'kind="business_purchase"' in source
    assert source.count("db.commit()") == 1


def test_income_accrual_uses_whole_hours_and_preserves_remainder():
    node = function("_business_accrual_hours")
    namespace = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec"), namespace)
    accrue = namespace["_business_accrual_hours"]
    assert accrue(1000, 4599) == (0, 1000)
    assert accrue(1000, 4600) == (1, 4600)
    assert accrue(1000, 8200) == (2, 8200)
    assert accrue(0, 8200) == (0, 8200)
    assert accrue(5000, 4000) == (0, 5000)


def test_collection_locks_business_rows_and_credits_only_completed_hours():
    source = source_for("collect_business_income")
    assert "Depends(serialized_write_db_dep)" in source
    assert ".with_for_update()" in source
    assert "_business_accrual_hours(row.last_collect, now)" in source
    assert "row.balance+=earned" in source
    assert "row.last_collect=next_collect" in source


def test_withdrawal_locks_wallet_and_all_business_rows_before_zeroing_balances():
    source = source_for("withdraw_business_income")
    wallet_lock = source.index("select(Profile).where(Profile.account_id==account.id).with_for_update()")
    business_lock = source.index("select(BusinessOwnership).where(")
    assert "BusinessOwnership.owner_id==account.id" in source
    assert "BusinessOwnership.server_id==account.server_id" in source
    assert ").with_for_update()).all()" in source
    zero = source.index("row.balance=0")
    credit = source.index("profile.bank+=total")
    assert "Depends(serialized_write_db_dep)" in source
    assert wallet_lock < business_lock < zero < credit
    assert 'kind="business_income"' in source
    assert source.count("db.commit()") == 1


def test_missing_wallet_and_empty_income_fail_without_credit():
    buy = source_for("business_buy")
    withdraw = source_for("withdraw_business_income")
    assert 'raise HTTPException(404,"Player wallet not found")' in buy
    assert 'raise HTTPException(404,"Player wallet not found")' in withdraw
    assert 'raise HTTPException(400,"No business balance available")' in withdraw

def test_business_staff_and_invoice_counterparties_are_server_scoped():
    hire = source_for("v22_hire")
    assert "employee=db.get(Account,data.account_id)" in hire
    assert "employee.server_id!=account.server_id" in hire
    payroll = source_for("v22_payroll")
    assert "employee_account=db.get(Account,employee.account_id)" in payroll
    assert "employee_account.server_id!=account.server_id" in payroll
    assert "Business payroll contains an employee from another server" in payroll
    invoice = source_for("v22_create_invoice")
    assert "payer_account=db.get(Account,data.payer_id)" in invoice
    assert "payer_account.server_id!=account.server_id" in invoice
    payment = source_for("v22_pay_invoice")
    assert "issuer_account=db.get(Account,row.issuer_id)" in payment
    assert "issuer_account.server_id!=account.server_id" in payment


def test_legacy_business_without_income_clock_is_initialized_without_retroactive_payout():
    node = function("_business_accrual_hours")
    namespace = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), "exec"), namespace)
    accrue = namespace["_business_accrual_hours"]
    assert accrue(0, 8200) == (0, 8200)
    assert accrue(-1, 8200) == (0, 8200)
    assert accrue(8200, 8200) == (0, 8200)
    assert accrue(8200, 11800) == (1, 11800)