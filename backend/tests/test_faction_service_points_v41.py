"""V41 shared service point ledger tests."""
from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import Session

from app.faction_service_points_v41 import (
    award_task_points,
    install_service_point_tables,
    read_service_points,
)


def test_task_awards_are_idempotent_and_faction_scoped():
    engine = create_engine("sqlite:///:memory:")
    balances, ledger = install_service_point_tables(MetaData(), engine)
    with Session(engine) as db:
        first = award_task_points(db, balances, ledger, 17, "army", 501, 25, "training")
        duplicate = award_task_points(db, balances, ledger, 17, "army", 501, 25, "training")
        other_faction = award_task_points(db, balances, ledger, 17, "ems", 502, 30, "triage")
        db.commit()

        assert first == 25
        assert duplicate == 0
        assert other_faction == 30
        assert read_service_points(db, balances, ledger, 17, "army") == 25
        assert read_service_points(db, balances, ledger, 17, "ems") == 30
        assert read_service_points(db, balances, ledger, 18, "army") == 0


def test_non_positive_awards_do_not_create_balances_or_ledger_rows():
    engine = create_engine("sqlite:///:memory:")
    balances, ledger = install_service_point_tables(MetaData(), engine)
    with Session(engine) as db:
        assert award_task_points(db, balances, ledger, 8, "police", 900, 0, "invalid") == 0
        db.commit()
        assert read_service_points(db, balances, ledger, 8, "police") == 0
        assert db.query(ledger).count() == 0
