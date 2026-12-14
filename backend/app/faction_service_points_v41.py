"""Shared server-authoritative service point ledger for the four core factions."""
from __future__ import annotations

import time
from sqlalchemy import Table, Column, Integer, String, select, func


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
        )
    metadata.create_all(engine, tables=[ledger])
    return None, ledger


def award_task_points(db, balances, ledger, account_id: int, faction_id: str, task_id: int, points: int, source: str) -> int:
    """Award once per verified source; caller owns the surrounding transaction."""
    if points <= 0:
        return 0
    existing = db.execute(select(ledger.c.id).where(ledger.c.task_id == task_id)).first()
    if existing:
        return 0
    db.execute(ledger.insert().values(
        task_id=task_id, account_id=account_id, faction_id=faction_id,
        points=points, source=source[:120], created_at=int(time.time()),
    ))
    return points


def read_service_points(db, balances, ledger, account_id: int, faction_id: str) -> int:
    value = db.execute(select(func.coalesce(func.sum(ledger.c.points), 0)).where(
        ledger.c.account_id == account_id,
        ledger.c.faction_id == faction_id,
    )).scalar_one()
    return int(value or 0)
