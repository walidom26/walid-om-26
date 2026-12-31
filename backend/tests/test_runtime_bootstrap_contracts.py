"""Static regression contracts for startup-critical shared gameplay modules."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"


def _source(name: str) -> str:
    return (APP / name).read_text(encoding="utf-8")


def test_v26_social_visit_route_is_valid_python_and_commits_only_after_validation():
    source = _source("v26_world.py")
    ast.parse(source)
    start = source.index("def visit(")
    end = source.index('@router.get("/social/visits")', start)
    route = source[start:end]
    assert "if data.ends_at <= data.starts_at or data.starts_at < now():" in route
    assert "raise HTTPException(400" in route
    assert "db.execute(" in route
    assert "db.commit()" in route
    assert route.index("raise HTTPException(400") < route.index("db.execute(")


def test_v50_active_run_partial_unique_index_is_declared_and_created_once():
    source = _source("v50_challenge_runs.py")
    ast.parse(source)
    assert source.count('ACTIVE_RUN_INDEX_NAME = "uq_v50_challenge_runs_one_active_per_account"') == 1
    normalized_source = " ".join(source.split())
    assert "Index( ACTIVE_RUN_INDEX_NAME," in normalized_source
    assert "index.name == ACTIVE_RUN_INDEX_NAME" in source
    register_start = source.index("def register_v50_runs(")
    register = source[register_start:]
    assert "ChallengeRunBase.metadata.create_all(engine)" in register
    assert "active_run_index = next(" in register
    assert "active_run_index.create(engine, checkfirst=True)" in register
    assert 'Index("uq_v50_challenge_runs_one_active_per_account"' not in register


def test_v65_interview_result_uses_server_scoped_locked_recruitment_helper():
    source = _source("faction_recruitment_v65.py")
    ast.parse(source)
    start = source.index("def _recruitment_on_server")
    end = source.index("def _world_position", start)
    helper = source[start:end]
    interview_start = source.index("def recruitment_interview_result(")
    interview = source[interview_start:]
    assert "Account.server_id == server_id" in helper
    assert "query = query.with_for_update()" in helper
    assert "_recruitment_on_server(db, data.recruitment_id, account.server_id, lock=True)" in interview
