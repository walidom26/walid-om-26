"""Shared backend test isolation settings."""
import pytest


@pytest.fixture(autouse=True)
def reset_auth_attempts():
    try:
        from app.main import _AUTH_HITS, _AUTH_LOCK
    except Exception:
        yield
        return
    with _AUTH_LOCK:
        _AUTH_HITS.clear()
    yield
    with _AUTH_LOCK:
        _AUTH_HITS.clear()
