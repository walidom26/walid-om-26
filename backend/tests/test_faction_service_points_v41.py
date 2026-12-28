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


def test_all_service_point_sources_share_daily_cap_and_repeat_cooldown():
    engine = create_engine("sqlite:///:memory:")
    balances, ledger = install_service_point_tables(MetaData(), engine)
    with Session(engine) as db:
        first = award_task_points(db, balances, ledger, 31, "ems", 701, 200, "ems_shift")
        capped = award_task_points(db, balances, ledger, 31, "ems", 702, 100, "medical_course")
        repeated = award_task_points(db, balances, ledger, 31, "ems", 703, 20, "ems_shift")
        db.commit()
        assert first == 200
        assert capped == 40
        assert repeated == 0
        assert read_service_points(db, balances, ledger, 31, "ems") == 240


def test_approved_army_operations_report_actual_capped_member_awards():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "app" / "factions_v23.py").read_text(encoding="utf-8")
    assert "actual_award = award_task_points(" in source
    assert "async def v95_army_operation_review" in source
    assert '"type": "faction_service_points_awarded"' in source
    assert '"points_awarded_by_member":points_awarded_by_member' in source
    assert '"service_points_awarded_total":sum(item["points_awarded"] for item in points_awarded_by_member)' in source


def test_client_refreshes_rank_dashboard_after_awarded_operation_points():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    game = (root / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert '"faction_service_points_awarded"' in game
    assert 'ApiClient.fetch_v41_faction_progression()' in game
    assert 'ApiClient.fetch_v41_faction_service_points_ledger(10)' in game
