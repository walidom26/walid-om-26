"""V83 structural regression checks for target-scoped guard event serialization."""
import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "app" / "main.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))


def test_guard_event_recorder_locks_target_profile_before_counting():
    recorder = next(
        node for node in TREE.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_guard_record_discipline_event"
    )
    body = recorder.body
    lock_index = next(
        (i for i, statement in enumerate(body)
         if any(
             isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)
             and node.func.attr == "with_for_update"
             for node in ast.walk(statement)
         )),
        -1,
    )
    count_indices = [
        i for i, statement in enumerate(body)
        if any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "count"
            for node in ast.walk(statement)
        )
    ]
    assert lock_index >= 0, "Guard event recorder must lock the target profile"
    assert count_indices and all(i > lock_index for i in count_indices), (
        "Rolling jail/fine counters must be read only after acquiring the "
        "target profile lock"
    )


def test_guard_event_lock_is_account_scoped():
    recorder = next(
        node for node in TREE.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_guard_record_discipline_event"
    )
    lock_queries = [
        node for node in ast.walk(recorder)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "with_for_update"
    ]
    assert lock_queries, "Target profile lock must use row-level locking"
    lock_query = ast.unparse(lock_queries[0])
    assert "Profile.account_id == account_id" in lock_query, (
        "Lock must be scoped to the affected account profile"
    )



def test_guard_discipline_endpoints_use_sqlite_write_serialization():
    endpoints = {
        node.name: node
        for node in TREE.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    for endpoint_name in ("police_custody", "issue_traffic_fine"):
        source = ast.unparse(endpoints[endpoint_name])
        assert "Depends(serialized_write_db_dep)" in source, (
            f"{endpoint_name} must acquire SQLite's writer lock before reading "
            "or changing discipline counters"
        )
