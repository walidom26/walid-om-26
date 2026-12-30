"""Concurrency-safe idempotency regression for V41 faction service points."""
from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import Session

from app.faction_service_points_v41 import (
    award_task_points,
    install_service_point_tables,
    read_service_points,
)


def test_same_task_cannot_be_paid_twice_even_when_retried_for_another_account():
    engine = create_engine("sqlite:///:memory:")
    balances, ledger = install_service_point_tables(MetaData(), engine)
    with Session(engine) as db:
        first = award_task_points(db, balances, ledger, 41, "police", 88001, 40, "verified_patrol")
        duplicate = award_task_points(db, balances, ledger, 42, "police", 88001, 40, "replayed_request")
        db.commit()

        assert first == 40
        assert duplicate == 0
        assert read_service_points(db, balances, ledger, 41, "police") == 40
        assert read_service_points(db, balances, ledger, 42, "police") == 0
        rows = db.execute(ledger.select().where(ledger.c.task_id == 88001)).mappings().all()
        assert len(rows) == 1
        assert rows[0]["account_id"] == 41
        assert rows[0]["source"] == "verified_patrol"
