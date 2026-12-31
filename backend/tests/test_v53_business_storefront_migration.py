"""Upgrade the original one-business-per-type SQLite schema without losing employees."""
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.v53_player_businesses import _migrate_v53_business_schema


def test_legacy_sqlite_schema_allows_multiple_owners_and_preserves_staff_rows():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.exec_driver_sql("CREATE TABLE accounts (id INTEGER PRIMARY KEY, server_id VARCHAR(32) NOT NULL)")
        connection.exec_driver_sql("INSERT INTO accounts(id, server_id) VALUES (1, 'main'), (2, 'other')")
        connection.exec_driver_sql("""
            CREATE TABLE v53_player_businesses (
                id INTEGER PRIMARY KEY,
                business_key VARCHAR(32) NOT NULL UNIQUE,
                owner_account_id INTEGER NOT NULL,
                name_ar VARCHAR(80) NOT NULL,
                balance INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                FOREIGN KEY(owner_account_id) REFERENCES accounts(id)
            )
        """)
        connection.exec_driver_sql("""
            CREATE TABLE v53_business_employees (
                id INTEGER PRIMARY KEY,
                business_id INTEGER NOT NULL,
                employee_account_id INTEGER NOT NULL,
                status VARCHAR(16) NOT NULL,
                FOREIGN KEY(business_id) REFERENCES v53_player_businesses(id)
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO v53_player_businesses
                (id, business_key, owner_account_id, name_ar, balance, created_at)
            VALUES (1, 'corner_cafe', 1, 'مقهى قديم', 250, '2026-12-01 00:00:00')
        """)
        connection.exec_driver_sql("""
            INSERT INTO v53_business_employees
                (id, business_id, employee_account_id, status)
            VALUES (1, 1, 2, 'active')
        """)

    _migrate_v53_business_schema(engine)

    unique_sets = {
        tuple(sorted(item.get("column_names") or []))
        for item in inspect(engine).get_unique_constraints("v53_player_businesses")
    }
    assert ("business_key",) not in unique_sets
    assert ("location_key",) not in unique_sets
    assert ("business_key", "owner_account_id") in unique_sets
    assert ("location_key", "server_id") in unique_sets or (
        ("location_key", "server_id")
        in {tuple(sorted(item.get("column_names") or [])) for item in inspect(engine).get_indexes("v53_player_businesses")}
    )

    with engine.begin() as connection:
        server = connection.execute(text(
            "SELECT server_id FROM v53_player_businesses WHERE id = 1"
        )).scalar_one()
        assert server == "main"
        # Give the legacy row a concrete plot before checking composite uniqueness.
        connection.execute(text(
            "UPDATE v53_player_businesses SET location_key = 'cafe_01' WHERE id = 1"
        ))
        # The same plot may be independently owned once per server shard.
        connection.execute(text("""
            INSERT INTO v53_player_businesses
                (id, business_key, owner_account_id, server_id, name_ar, location_key, balance, created_at)
            VALUES (2, 'corner_cafe', 2, 'other', 'مقهى الشارد الثاني', 'cafe_01', 0, '2026-12-02 00:00:00')
        """))
        employee_count = connection.execute(text(
            "SELECT COUNT(*) FROM v53_business_employees WHERE business_id = 1"
        )).scalar_one()
        assert employee_count == 1
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []

    try:
        with engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO v53_player_businesses
                    (id, business_key, owner_account_id, server_id, name_ar, location_key, balance, created_at)
                VALUES (3, 'market_store', 1, 'main', 'متجر مكرر', 'cafe_01', 0, '2026-12-03 00:00:00')
            """))
    except IntegrityError:
        pass
    else:
        raise AssertionError("The same storefront must remain unique within one server shard")
    engine.dispose()


def test_sqlite_migration_backfills_blank_existing_server_ids_from_business_owners():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        connection.exec_driver_sql(
            "CREATE TABLE accounts (id INTEGER PRIMARY KEY, server_id VARCHAR(32) NOT NULL)"
        )
        connection.exec_driver_sql(
            "INSERT INTO accounts(id, server_id) VALUES (1, 'main'), (2, 'other')"
        )
        connection.exec_driver_sql("""
            CREATE TABLE v53_player_businesses (
                id INTEGER PRIMARY KEY,
                business_key VARCHAR(32) NOT NULL,
                owner_account_id INTEGER NOT NULL,
                server_id VARCHAR(32),
                name_ar VARCHAR(80) NOT NULL,
                location_key VARCHAR(48),
                balance INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                UNIQUE(business_key),
                FOREIGN KEY(owner_account_id) REFERENCES accounts(id)
            )
        """)
        connection.exec_driver_sql("""
            INSERT INTO v53_player_businesses
                (id, business_key, owner_account_id, server_id, name_ar, location_key, balance, created_at)
            VALUES
                (1, 'corner_cafe', 1, '', 'مقهى الشارد الرئيسي', 'cafe_01', 100, '2026-12-01 00:00:00'),
                (2, 'auto_detail', 2, '   ', 'مركز العناية بالشارد الثاني', 'detail_01', 200, '2026-12-02 00:00:00')
        """)

    _migrate_v53_business_schema(engine)

    with engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT id, server_id FROM v53_player_businesses ORDER BY id"
        )).all()
        assert rows == [(1, "main"), (2, "other")]
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    engine.dispose()
