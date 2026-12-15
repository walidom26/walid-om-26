"""Runtime proof that the V84 SQLite dependency serializes writers."""
import os
import tempfile
import threading
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v84-lock.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-v84-sqlite-lock-secret-000000000000"

from app.main import serialized_write_db_dep  # noqa: E402

first = serialized_write_db_dep()
next(first)

acquired = threading.Event()
errors = []


def contender():
    second = serialized_write_db_dep()
    try:
        next(second)
        acquired.set()
    except BaseException as exc:  # surfaced in the main test thread below
        errors.append(exc)
    finally:
        second.close()


worker = threading.Thread(target=contender, daemon=True)
worker.start()
assert not acquired.wait(0.25), "Second writer entered while the first held BEGIN IMMEDIATE"

first.close()
assert acquired.wait(5), f"Second writer did not proceed after release: {errors!r}"
worker.join(timeout=5)
assert not worker.is_alive(), "Second writer did not finish"
assert not errors, f"Second writer failed: {errors!r}"

print("PASS: SQLite BEGIN IMMEDIATE holds the writer lock until the first session closes")
