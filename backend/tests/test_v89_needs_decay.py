
"""V89 deterministic tests for shared server-side hunger/thirst decay."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "main.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))

helpers = [
    node for node in TREE.body
    if isinstance(node, ast.FunctionDef) and node.name == "_decayed_needs"
]
assert len(helpers) == 1, "Expected one shared _decayed_needs helper"
namespace = {}
module = ast.Module(body=helpers, type_ignores=[])
exec(compile(module, str(SOURCE), "exec"), namespace)
decayed_needs = namespace["_decayed_needs"]


def test_decay_is_consistent_for_one_hour_offline():
    assert decayed_needs(80, 90, 1000, 4600) == (76, 82)


def test_decay_never_increases_needs_when_server_clock_moves_backwards():
    assert decayed_needs(45, 30, 5000, 4000) == (45, 30)


def test_decay_is_capped_at_zero_for_long_absence():
    assert decayed_needs(40, 60, 0, 200 * 3600) == (0, 0)


def _function_source(source: str, function_name: str) -> str:
    tree = ast.parse(source)
    matches = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == function_name
    ]
    assert len(matches) == 1, f"Expected exactly one {function_name} function"
    return ast.get_source_segment(source, matches[0]) or ""


def test_needs_status_read_does_not_create_rows_or_mutate_player_state():
    source = SOURCE.read_text(encoding="utf-8")
    body = _function_source(source, "get_needs")
    compact = "".join(body.split())
    assert 'return{"hunger":100,"thirst":100}' in compact
    assert "db.add(" not in body
    assert "db.commit(" not in body


def test_needs_update_uses_the_same_decay_rule_before_applying_adjustments():
    source = SOURCE.read_text(encoding="utf-8")
    start = source.index("def update_needs(")
    end = source.index("\n@app.get(\"/needs\")", start)
    body = source[start:end]
    decay_line = body.index("_decayed_needs(row.hunger, row.thirst, row.last_update, now)")
    adjustment_line = body.index("row.hunger=max(0,min(100,row.hunger+data.hunger_delta))")
    assert decay_line < adjustment_line
    assert "Depends(serialized_write_db_dep)" in body
    assert "select(Account.id).where(Account.id == account.id).with_for_update()" in body
    assert "select(PlayerNeeds).where(PlayerNeeds.account_id == account.id).with_for_update()" in body


def test_consuming_food_or_drink_applies_elapsed_decay_before_restoration():
    source = SOURCE.read_text(encoding="utf-8")
    body = _function_source(source, "use_inventory_item")
    decay_line = body.index("_decayed_needs(needs.hunger,needs.thirst,needs.last_update,now)")
    restore_line = body.index("needs.hunger=min(100,needs.hunger+hunger)")
    assert decay_line < restore_line
    assert "Depends(serialized_write_db_dep)" in body