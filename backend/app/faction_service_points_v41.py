"""Shared server-authoritative service point ledger for the four core factions."""
from __future__ import annotations

import time
from sqlalchemy import Table, Column, Integer, String, UniqueConstraint, select, update


def install_service_point_tables(metadata, engine):
    balances = metadata.tables.get("v41_faction_service_points")
    if balances is None:
        balances = Table(
            "v41_faction_service_points", metadata,
            Column("account_id", Integer, primary_key=True),
            Column("faction_id", String(32), primary_key=True),
            Column("points", Integer, nullable=False, default=0),
            Column("updated_at", Integer, nullable=False, default=0),
        )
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
            UniqueConstraint("task_id", name="uq_v41_service_point_task"),
        )
    metadata.create_all(engine, tables=[balances, ledger])
    return balances, ledger


def award_task_points(db, balances, ledger, account_id: int, faction_id: str, task_id: int, points: int, source: str) -> int:
    """Award once per completed task; caller owns the surrounding transaction."""
    if points <= 0:
        return 0
    existing = db.execute(select(ledger.c.id).where(ledger.c.task_id == task_id)).first()
    if existing:
        return 0
    now = int(time.time())
    row = db.execute(
        select(balances).where(
            balances.c.account_id == account_id,
            balances.c.faction_id == faction_id,
        ).with_for_update()
    ).mappings().first()
    if row is None:
        db.execute(balances.insert().values(
            account_id=account_id, faction_id=faction_id, points=points, updated_at=now
        ))
    else:
        db.execute(update(balances).where(
            balances.c.account_id == account_id,
            balances.c.faction_id == faction_id,
        ).values(points=int(row["points"]) + points, updated_at=now))
    db.execute(ledger.insert().values(
        task_id=task_id, account_id=account_id, faction_id=faction_id,
        points=points, source=source[:120], created_at=now,
    ))
    return points


def read_service_points(db, balances, account_id: int, faction_id: str) -> int:
    value = db.execute(select(balances.c.points).where(
        balances.c.account_id == account_id,
        balances.c.faction_id == faction_id,
    )).scalar_one_or_none()
    return int(value or 0)
