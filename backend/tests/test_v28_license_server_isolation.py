"""Real SQLite upgrade tests for legacy and partially migrated licence ownership."""
from sqlalchemy import create_engine, inspect, text

from app.v28_civic import _upgrade_license_server_scope


def _database(existing_server_column: bool):
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE accounts (
                id INTEGER PRIMARY KEY,
                server_id VARCHAR(40) NOT NULL
            )
        """))
        conn.execute(text("""
            INSERT INTO accounts(id, server_id) VALUES
            (1, 'main'), (2, 'roleplay-2')
        """))
        server_column = ", server_id VARCHAR(32) NOT NULL DEFAULT 'main'" if existing_server_column else ""
        conn.execute(text(f"""
            CREATE TABLE v28_license_applications (
                id INTEGER PRIMARY KEY,
                account_id INTEGER NOT NULL{server_column},
                license_type VARCHAR(20) NOT NULL
            )
        """))
        if existing_server_column:
            conn.execute(text("""
                INSERT INTO v28_license_applications(id, account_id, server_id, license_type)
                VALUES (1, 1, 'main', 'car'), (2, 2, 'main', 'car')
            """))
        else:
            conn.execute(text("""
                INSERT INTO v28_license_applications(id, account_id, license_type)
                VALUES (1, 1, 'car'), (2, 2, 'car')
            """))
    return engine


def _assert_upgraded(engine):
    _upgrade_license_server_scope(engine)
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id, server_id FROM v28_license_applications ORDER BY id
        """)).all()
        assert rows == [(1, "main"), (2, "roleplay-2")]
    indexes = {index["name"] for index in inspect(engine).get_indexes("v28_license_applications")}
    assert "ix_v28_license_server_owner" in indexes
    _upgrade_license_server_scope(engine)
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id, server_id FROM v28_license_applications ORDER BY id
        """)).all()
        assert rows == [(1, "main"), (2, "roleplay-2")]


def test_v28_upgrade_adds_missing_server_id_and_preserves_main_history():
    engine = _database(existing_server_column=False)
    try:
        _assert_upgraded(engine)
    finally:
        engine.dispose()


def test_v28_upgrade_backfills_existing_v285_server_id_and_adds_server_index():
    engine = _database(existing_server_column=True)
    try:
        _assert_upgraded(engine)
    finally:
        engine.dispose()
