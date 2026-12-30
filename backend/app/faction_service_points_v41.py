"""Shared server-authoritative service point ledger for the four core factions."""
from __future__ import annotations

import time
from sqlalchemy import Table, Column, Integer, String, select, func, inspect, text


def install_service_point_tables(metadata, engine):
    # The ledger is the source of truth. Deriving the balance from immutable
    # awards avoids lost updates when two different tasks finish concurrently.
    ledger = metadata.tables.get("v41_faction_service_point_ledger")
    if ledger is None:
        ledger = Table(
            "v41_faction_service_point_ledger", metadata,
            Column("id", Integer, primary_key=True),
            Column("task_id", Integer, nullable=False, unique=True),
            Column("account_id", Integer, nullable=False, index=True),
            Column("faction_id", String(32), nullable=False, index=True),
            Column("points", Integer, nullable=False),
            Column("source", String(120), nullable=False),
            Column("created_at", Integer, nullable=False),
            Column("rank_number", Integer, nullable=False, server_default="-1"),
        )
    metadata.create_all(engine, tables=[ledger])
    columns = {column["name"] for column in inspect(engine).get_columns("v41_faction_service_point_ledger")}
    if "rank_number" not in columns:
        with engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE v41_faction_service_point_ledger ADD COLUMN rank_number INTEGER NOT NULL DEFAULT -1")
    return None, ledger


def award_task_points(db, balances, ledger, account_id: int, faction_id: str, task_id: int, points: int, source: str, rank_number: int = -1) -> int:
    """Award once per verified source; caller owns the surrounding transaction."""
    if points <= 0:
        return 0
    # The unique task_id constraint is the final idempotency authority. A
    # read-then-insert sequence can race when two workers finish the same task;
    # conflict-safe INSERT ... RETURNING makes the award atomic on SQLite and
    # PostgreSQL and keeps duplicate requests from surfacing as HTTP 500 errors.
    inserted_id = db.execute(text("""INSERT INTO v41_faction_service_point_ledger
        (task_id,account_id,faction_id,points,source,created_at,rank_number)
        VALUES(:task,:account,:faction,:points,:source,:created,:rank)
        ON CONFLICT(task_id) DO NOTHING RETURNING id"""), {
        "task": task_id,
        "account": account_id,
        "faction": faction_id,
        "points": points,
        "source": source[:120],
        "created": int(time.time()),
        "rank": max(-1, min(13, int(rank_number))),
    }).scalar_one_or_none()
    return points if inserted_id is not None else 0


def read_service_points(db, balances, ledger, account_id: int, faction_id: str) -> int:
    value = db.execute(select(func.coalesce(func.sum(ledger.c.points), 0)).where(
        ledger.c.account_id == account_id,
        ledger.c.faction_id == faction_id,
    )).scalar_one()
    return int(value or 0)
