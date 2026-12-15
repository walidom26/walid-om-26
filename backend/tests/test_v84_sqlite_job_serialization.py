"""V84 regression checks for SQLite write-serialized civilian job completion."""
import ast
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "app" / "main.py"
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))


def named_function(name: str):
    matches = [
        node for node in TREE.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    assert len(matches) == 1, f"Expected one {name} definition"
    return matches[0]


def test_serialized_write_dependency_acquires_sqlite_immediate_lock():
    dependency = named_function("serialized_write_db_dep")
    source = ast.unparse(dependency)
    assert "dialect.name" in source and "sqlite" in source
    assert "exec_driver_sql" in source and "BEGIN IMMEDIATE" in source


def test_every_job_run_transition_uses_serialized_write_dependency():
    for endpoint_name in (
        "v22_start_job",
        "v22_job_progress",
        "v22_complete_job",
        "v22_abandon_job",
    ):
        source = ast.unparse(named_function(endpoint_name))
        assert "Depends(serialized_write_db_dep)" in source, (
            f"{endpoint_name} must serialize its SQLite transaction"
        )
        if endpoint_name != "v22_start_job":
            assert source.index("Depends(serialized_write_db_dep)") < source.index(
                "select(JobRun)"
            ), f"{endpoint_name} must lock before reading the run"
