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


def test_consuming_food_or_drink_applies_elapsed_decay_before_restoration():
    source = SOURCE.read_text(encoding="utf-8")
    start = source.index("def use_inventory_item(")
    end = source.index("\n\n# V13 expansion", start)
    body = source[start:end]
    decay_line = body.index("_decayed_needs(needs.hunger, needs.thirst, needs.last_update, now)")
    restore_line = body.index("needs.hunger=min(100,needs.hunger+hunger)")
    assert decay_line < restore_line
    assert "Depends(serialized_write_db_dep)" in body
