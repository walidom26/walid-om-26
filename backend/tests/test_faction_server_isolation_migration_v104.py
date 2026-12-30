"""V104 migration coverage for per-server faction tasks, stock and Army operations."""
from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_sqlite_v104_preserves_legacy_stock_on_main_and_backfills_operation_server():
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE accounts (id INTEGER PRIMARY KEY, server_id VARCHAR(40) NOT NULL DEFAULT 'main');
        INSERT INTO accounts (id, server_id) VALUES (1, 'main'), (2, 'server-2');
        CREATE TABLE v23_army_operations (
            id INTEGER PRIMARY KEY,
            leader_account_id INTEGER NOT NULL,
            unit_id VARCHAR(32) NOT NULL,
            mission_id VARCHAR(48) NOT NULL,
            status VARCHAR(24) NOT NULL DEFAULT 'active',
            completed_stages INTEGER NOT NULL DEFAULT 0,
            last_stage_at INTEGER NOT NULL DEFAULT 0,
            briefing VARCHAR(1000) NOT NULL DEFAULT '',
            report TEXT NOT NULL DEFAULT '',
            review_note VARCHAR(1000) NOT NULL DEFAULT '',
            reviewed_by INTEGER,
            created_at INTEGER NOT NULL,
            submitted_at INTEGER,
            reviewed_at INTEGER
        );
        INSERT INTO v23_army_operations (id, leader_account_id, unit_id, mission_id, created_at)
            VALUES (10, 2, 'logistics', 'logistics', 1234);
        CREATE TABLE v27_faction_tasks (
            id INTEGER PRIMARY KEY,
            faction_id VARCHAR(32) NOT NULL,
            title VARCHAR(120) NOT NULL,
            description VARCHAR(500) NOT NULL,
            unit_id VARCHAR(40) NOT NULL DEFAULT 'general',
            min_rank INTEGER NOT NULL DEFAULT 1,
            status VARCHAR(16) NOT NULL DEFAULT 'open',
            assigned_account_id INTEGER,
            created_at INTEGER NOT NULL,
            claimed_at INTEGER,
            completed_at INTEGER,
            created_by INTEGER
        );
        INSERT INTO v27_faction_tasks (id,faction_id,title,description,assigned_account_id,created_at,created_by)
            VALUES (20,'police','Remote claimed task','legacy task',2,100,1),
                   (21,'police','Main open task','legacy open task',NULL,101,1);
        CREATE TABLE v23_faction_stock (
            id INTEGER PRIMARY KEY,
            faction_id VARCHAR(32) NOT NULL,
            item_id VARCHAR(48) NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(faction_id, item_id)
        );
        INSERT INTO v23_faction_stock (faction_id, item_id, quantity) VALUES ('army', 'radio', 17);
        CREATE TABLE v23_police_equipment_stock (
            id INTEGER PRIMARY KEY,
            item_id VARCHAR(48) NOT NULL UNIQUE,
            quantity INTEGER NOT NULL DEFAULT 0,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT INTO v23_police_equipment_stock (item_id, quantity) VALUES ('radio', 9);
    """)
    migration = (ROOT / "backend/migrations/V104_FACTION_SERVER_ISOLATION_SQLITE.sql").read_text(encoding="utf-8")
    connection.executescript(migration)

    operation_server = connection.execute(
        "SELECT server_id FROM v23_army_operations WHERE id=10"
    ).fetchone()
    assert operation_server == ("server-2",)
    task_servers = connection.execute("SELECT id,server_id FROM v27_faction_tasks ORDER BY id").fetchall()
    assert task_servers == [(20,"server-2"),(21,"main")]

    army_main = connection.execute(
        "SELECT quantity FROM v23_faction_stock_by_server WHERE server_id='main' AND faction_id='army' AND item_id='radio'"
    ).fetchone()
    police_main = connection.execute(
        "SELECT quantity FROM v23_police_equipment_stock_by_server WHERE server_id='main' AND item_id='radio'"
    ).fetchone()
    assert army_main == (17,)
    assert police_main == (9,)

    # A non-main server receives an independent stock row, never the old shared balance.
    connection.execute(
        "INSERT INTO v23_faction_stock_by_server (server_id, faction_id, item_id, quantity) VALUES ('server-2', 'army', 'radio', 20)"
    )
    assert connection.execute(
        "SELECT quantity FROM v23_faction_stock_by_server WHERE server_id='server-2' AND faction_id='army' AND item_id='radio'"
    ).fetchone() == (20,)
    assert connection.execute(
        "SELECT quantity FROM v23_faction_stock_by_server WHERE server_id='main' AND faction_id='army' AND item_id='radio'"
    ).fetchone() == (17,)
    connection.close()


def test_postgres_v104_and_reference_schema_declare_server_scoped_stock():
    migration = (ROOT / "backend/migrations/V104_FACTION_SERVER_ISOLATION_POSTGRES.sql").read_text(encoding="utf-8")
    schema = (ROOT / "backend/sql/schema_postgresql.sql").read_text(encoding="utf-8")
    assert "ADD COLUMN IF NOT EXISTS server_id VARCHAR(40)" in migration
    assert "ON CONFLICT (server_id, faction_id, item_id) DO NOTHING" in migration
    assert "ON CONFLICT (server_id, item_id) DO NOTHING" in migration
    assert "server_id VARCHAR(40) NOT NULL DEFAULT 'main'" in schema
    assert "v23_faction_stock_by_server" in schema
    assert "v23_police_equipment_stock_by_server" in schema
    assert "ALTER TABLE v27_faction_tasks" in migration
    assert "ix_v27_faction_tasks_server_id" in migration
    assert "UPDATE v27_faction_tasks" in migration
    assert "v27_faction_tasks" in schema
