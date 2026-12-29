"""Shared server-authoritative service point ledger for the four core factions."""
from __future__ import annotations

import time
from sqlalchemy import Table, Column, Integer, String, select, func, inspect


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
    existing = db.execute(select(ledger.c.id).where(ledger.c.task_id == task_id)).first()
    if existing:
        return 0
    db.execute(ledger.insert().values(
        task_id=task_id, account_id=account_id, faction_id=faction_id,
        points=points, source=source[:120], created_at=int(time.time()),
        rank_number=max(-1, min(13, int(rank_number))),
    ))
    return points


def read_service_points(db, balances, ledger, account_id: int, faction_id: str) -> int:
    value = db.execute(select(func.coalesce(func.sum(ledger.c.points), 0)).where(
        ledger.c.account_id == account_id,
        ledger.c.faction_id == faction_id,
    )).scalar_one()
    return int(value or 0)
