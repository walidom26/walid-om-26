"""Regression guards for the V52 server-authoritative racing economy.

These tests are intentionally source-contract checks: the branch CI runner executes
legacy isolated backend tests, while full database/API integration still requires
the deployment test environment.
"""
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.v52_racing import next_weekly_race_start
RACING = (ROOT / "app" / "v52_racing.py").read_text(encoding="utf-8")


class V52RacingContractTests(unittest.TestCase):
    def test_race_capacity_is_hard_capped_at_one_hundred(self):
        self.assertIn('max_players: int = Field(default=100, ge=2, le=100)', RACING)
        self.assertIn('max_players: Mapped[int] = mapped_column(Integer, default=100)', RACING)
        self.assertIn('if total >= race.max_players:', RACING)

    def test_join_requires_owned_healthy_vehicle_and_active_license(self):
        self.assertIn('OwnedVehicle.id == data.vehicle_id, OwnedVehicle.owner_account_id == account.id', RACING)
        self.assertIn('not vehicle or vehicle.stored or vehicle.health <= 0', RACING)
        self.assertIn("status='active' AND expires_at>:n", RACING)
        self.assertIn('not vehicle.lease_token or vehicle.lease_until <= now', RACING)
        self.assertIn('يجب إخراج سيارة سليمة تملكها بعهدة قيادة نشطة قبل التسجيل', RACING)
        self.assertIn('تحتاج إلى رخصة قيادة سارية للمشاركة بهذا النوع من المركبات', RACING)
        self.assertIn('if vehicle_spec.get("category") != "motorcycle":', RACING)

    def test_motorcycles_do_not_require_a_car_license_but_job_fleet_is_excluded(self):
        self.assertIn('vehicle_catalog = context["vehicle_catalog"]', RACING)
        self.assertIn('if vehicle_spec.get("category") != "motorcycle":', RACING)
        self.assertIn('if vehicle.job_run_id is not None or vehicle_spec.get("job_only", False) or vehicle_spec.get("faction"):', RACING)
        self.assertIn('مركبات المهام والفصائل لا تدخل سباقات المواطنين', RACING)

    def test_motorcycles_do_not_require_a_car_license_but_job_fleet_is_excluded(self):
        self.assertIn('vehicle_catalog = context["vehicle_catalog"]', RACING)
        self.assertIn('if vehicle.job_run_id is not None or vehicle_spec.get("job_only", False) or vehicle_spec.get("faction"):', RACING)
        self.assertIn('مركبات المهام والفصائل لا تدخل سباقات المواطنين', RACING)

    def test_checkpoint_requires_an_unexpired_owned_vehicle_lease(self):
        self.assertIn('vehicle = db.get(OwnedVehicle, entry.vehicle_id)', RACING)
        self.assertIn('vehicle.health <= 0 or not vehicle.lease_token or vehicle.lease_until <= now', RACING)
        self.assertIn('انتهت عهدة قيادة سيارة السباق', RACING)

    def test_checkpoint_is_server_position_verified_and_ordered(self):
        self.assertIn('data.checkpoint_key != checkpoints[expected_index]["key"]', RACING)
        self.assertIn('state = db.get(PlayerState, account.id)', RACING)
        self.assertIn('distance > float(point.get("radius", 12.0))', RACING)
        self.assertIn('يجب تحديث موقعك المباشر قبل تسجيل نقطة السباق', RACING)

    def test_prize_ladder_matches_approved_economy(self):
        self.assertIn('limit(10).with_for_update()', RACING)
        self.assertIn('rewards = [(1, 1_000_000, 15), (2, 700_000, 10), (3, 400_000, 5), (4, 200_000, 0), (5, 100_000, 0), (6, 50_000, 0), (7, 28_000, 0), (8, 14_000, 0), (9, 7_000, 0), (10, 5_000, 0)]', RACING)
        self.assertIn('V52GoldLedger(', RACING)
        self.assertIn('WalletTransaction(', RACING)

    def test_prize_settlement_has_duplicate_protection_and_terminal_state(self):
        self.assertIn('UniqueConstraint("race_id", "account_id", name="uq_v52_race_prize")', RACING)
        self.assertIn('if existing:', RACING)
        self.assertIn('race.status = "finished"', RACING)
        self.assertIn('race.settled_at =', RACING)

    def test_race_checkpoints_and_entries_have_database_uniqueness(self):
        self.assertIn('UniqueConstraint("race_id", "account_id", name="uq_v52_race_account")', RACING)
        self.assertIn('len(set(keys)) != len(keys)', RACING)



    def test_race_economy_writes_are_serialized_for_sqlite(self):
        self.assertIn('def race_write_db_dep():', RACING)
        self.assertIn('db.get_bind().dialect.name == "sqlite"', RACING)
        self.assertIn('exec_driver_sql("BEGIN IMMEDIATE")', RACING)
        self.assertIn('db_generator = db_dep()', RACING)

    def test_capacity_and_payout_mutations_use_serialized_dependency(self):
        self.assertIn('v52_join_race(race_id: int, data: RaceJoinIn, account=Depends(current_account), db: Session = Depends(race_write_db_dep))', RACING)
        self.assertIn('v52_settle_race(race_id: int, account=Depends(admin_account), db: Session = Depends(race_write_db_dep))', RACING)
        self.assertIn('v52_race_checkpoint(race_id: int, data: CheckpointIn, account=Depends(current_account), db: Session = Depends(race_write_db_dep))', RACING)
    def test_weekly_race_start_uses_algeria_local_time_and_exact_cutoff(self):
        local = ZoneInfo("Africa/Algiers")
        before = datetime(2026, 12, 11, 19, 30, tzinfo=local).astimezone(timezone.utc)
        at_start = datetime(2026, 12, 11, 20, 0, tzinfo=local).astimezone(timezone.utc)
        after_start = datetime(2026, 12, 11, 20, 1, tzinfo=local).astimezone(timezone.utc)
        self.assertEqual(next_weekly_race_start(before).astimezone(local), datetime(2026, 12, 11, 20, 0, tzinfo=local))
        self.assertEqual(next_weekly_race_start(at_start).astimezone(local), datetime(2026, 12, 11, 20, 0, tzinfo=local))
        self.assertEqual(next_weekly_race_start(after_start).astimezone(local), datetime(2026, 12, 18, 20, 0, tzinfo=local))

    def test_weekly_race_is_server_scheduled_for_friday_at_20(self):
        self.assertIn('WEEKLY_RACE_TIMEZONE = ZoneInfo("Africa/Algiers")', RACING)
        self.assertIn('WEEKLY_RACE_HOUR = 20', RACING)
        self.assertIn('@app.get("/v52/races/schedule")', RACING)
        self.assertIn('schedule.status = "running"', RACING)
        self.assertIn('max_players=100', RACING)
        self.assertIn('def _settle_race(db: Session, race_id: int):', RACING)
        self.assertIn('انتهى التسجيل؛ يبدأ السباق الأسبوعي تلقائياً', RACING)


if __name__ == "__main__":
    unittest.main(verbosity=2)
