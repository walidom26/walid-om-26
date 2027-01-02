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
from app.vehicle_rules import vehicle_class
import json
RACING = (ROOT / "app" / "v52_racing.py").read_text(encoding="utf-8")
MAIN = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
RACING_UI = (ROOT.parent / "scripts" / "systems" / "racing_dashboard.gd").read_text(encoding="utf-8")
VEHICLE_CATALOG = json.loads((ROOT.parent / "data" / "vehicles_catalog.json").read_text(encoding="utf-8"))
VEHICLES_BY_ID = {item["id"]: item for item in VEHICLE_CATALOG["models"]}


class V52RacingContractTests(unittest.TestCase):
    def test_race_capacity_is_hard_capped_at_one_hundred(self):
        self.assertIn('max_players: int = Field(default=100, ge=2, le=100)', RACING)
        self.assertIn('max_players: Mapped[int] = mapped_column(Integer, default=100)', RACING)
        self.assertIn('if total >= race.max_players:', RACING)

    def test_join_requires_owned_healthy_vehicle_and_active_license(self):
        self.assertIn('OwnedVehicle.id == data.vehicle_id, OwnedVehicle.owner_account_id == account.id', RACING)
        self.assertIn('not vehicle or vehicle.stored or vehicle.health <= 0', RACING)
        self.assertIn("status='active' AND expires_at>:n", RACING)
        self.assertIn('server_id=:server', RACING)
        self.assertIn('not vehicle.lease_token or vehicle.lease_until <= now', RACING)
        self.assertIn('vehicle_category != "motorcycle"', RACING)
        self.assertIn('\'"job_fleet"\' in vehicle_extras', RACING)
        self.assertIn('تحتاج إلى رخصة قيادة سيارة سارية للمشاركة بهذا النوع من المركبات', RACING)

    def test_race_vehicle_classes_keep_motorcycles_and_job_fleet_separate(self):
        self.assertIn('vehicle_catalog = context["vehicle_catalog"]', RACING)
        self.assertIn("vehicle_category = vehicle_class(vehicle_spec)", RACING)
        self.assertIn("category = vehicle_class(spec)", MAIN)
        self.assertIn('vehicle_category in {"bus", "truck"}', RACING)
        self.assertIn('\'"driving_school"\' in vehicle_extras', RACING)

    def test_real_vehicle_catalog_classes_enforce_motorcycle_and_job_only_categories(self):
        self.assertEqual(vehicle_class(VEHICLES_BY_ID["sport_motorcycle"]), "motorcycle")
        self.assertEqual(vehicle_class(VEHICLES_BY_ID["city_bus"]), "bus")
        self.assertEqual(vehicle_class(VEHICLES_BY_ID["cargo_truck"]), "truck")
        self.assertEqual(vehicle_class(VEHICLES_BY_ID["compact_sedan"]), "family")
        self.assertIn('if category == "motorcycle":', MAIN)
        self.assertIn('category in {"bus", "truck"}', MAIN)
        self.assertIn('vehicle_category in {"bus", "truck"}', RACING)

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
        self.assertIn('rewards = [(1, 800_000, 30), (2, 500_000, 20), (3, 300_000, 10), (4, 180_000, 5), (5, 120_000, 0), (6, 90_000, 0), (7, 65_000, 0), (8, 45_000, 0), (9, 30_000, 0), (10, 20_000, 0)]', RACING)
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
        self.assertEqual(next_weekly_race_start(after_start).astimezone(local), datetime(2026, 12, 15, 20, 0, tzinfo=local))

    def test_weekly_race_schedule_includes_tuesday_and_friday_at_20(self):
        local = ZoneInfo("Africa/Algiers")
        before_tuesday = datetime(2026, 12, 8, 19, 30, tzinfo=local).astimezone(timezone.utc)
        at_tuesday = datetime(2026, 12, 8, 20, 0, tzinfo=local).astimezone(timezone.utc)
        after_tuesday = datetime(2026, 12, 8, 20, 1, tzinfo=local).astimezone(timezone.utc)
        self.assertEqual(next_weekly_race_start(before_tuesday).astimezone(local), datetime(2026, 12, 8, 20, 0, tzinfo=local))
        self.assertEqual(next_weekly_race_start(at_tuesday).astimezone(local), datetime(2026, 12, 8, 20, 0, tzinfo=local))
        self.assertEqual(next_weekly_race_start(after_tuesday).astimezone(local), datetime(2026, 12, 11, 20, 0, tzinfo=local))
        self.assertIn('WEEKLY_RACE_WEEKDAYS = (1, 4)', RACING)
        self.assertIn('week_key = scheduled_local.strftime("%Y%m%d")', RACING)
        self.assertIn('local_day_start = scheduled_local.replace(hour=0, minute=0, second=0, microsecond=0)', RACING)
        self.assertIn('existing_legacy.week_key = week_key', RACING)
        self.assertIn('weekday": "Tuesday" if scheduled_local.weekday() == 1 else "Friday"', RACING)
        self.assertIn('@app.get("/v52/races/schedule")', RACING)
        self.assertIn('schedule.status = "running"', RACING)
        self.assertIn('max_players=100', RACING)
        self.assertIn('def _settle_race(db: Session, race_id: int):', RACING)
        self.assertIn('انتهى التسجيل؛ يبدأ السباق الأسبوعي تلقائياً', RACING)

    def test_racing_dashboard_matches_server_schedule_fees_and_prize_ladder(self):
        self.assertIn("الثلاثاء والجمعة 20:00", RACING_UI)
        self.assertIn("رسم الدخول 30,000$", RACING_UI)
        self.assertIn("800,000$ + 30 ذهب", RACING_UI)
        self.assertIn("500,000$ + 20", RACING_UI)
        self.assertIn("300,000$ + 10", RACING_UI)
        self.assertIn('var weekday_label := "الثلاثاء" if str(schedule.get("weekday", "")) == "Tuesday" else "الجمعة"', RACING_UI)
        self.assertIn('str(race.get("entry_fee", 30000))', RACING_UI)
        self.assertNotIn("سباق الجمعة الأسبوعي", RACING_UI)
        self.assertNotIn("1,000,000$ + 15 ذهب", RACING_UI)
        self.assertIn('var training_lease: bool = extras is Array and extras.has("driving_school")', RACING_UI)
        self.assertIn('var is_civilian_vehicle: bool = not bool(item.get("job_vehicle", false)) and not training_lease', RACING_UI)
        self.assertIn('payload.get("detail", "لم يستوفِ طلبك شروط السباق أو رصيد المشاركة.")', RACING_UI)

    def test_duplicate_join_is_idempotent_and_never_charges_twice(self):
        duplicate_branch = RACING.split("if existing:", 1)[1].split("total = len(", 1)[0]
        self.assertIn('"already_joined": True', duplicate_branch)
        self.assertIn('"entry_fee_paid": 0', duplicate_branch)
        self.assertIn('bool(join_result.get("already_joined", false))', RACING_UI)
        self.assertIn("لم يُخصم أي رسم إضافي", RACING_UI)

    def test_entry_fee_is_atomic_and_reported_to_players(self):
        self.assertIn('WEEKLY_RACE_ENTRY_FEE = 30_000', RACING)
        self.assertIn('entry_fee: Mapped[int] = mapped_column(Integer, default=WEEKLY_RACE_ENTRY_FEE, nullable=False)', RACING)
        self.assertIn('profile.cash = int(profile.cash) - entry_fee', RACING)
        self.assertIn('kind="race_entry"', RACING)
        self.assertIn('if int(profile.cash) < entry_fee:', RACING)
        self.assertIn('"entry_fee_paid": entry_fee', RACING)
        self.assertIn('ALTER TABLE v52_races ADD COLUMN entry_fee INTEGER NOT NULL DEFAULT 30000', RACING)

if __name__ == "__main__":
    unittest.main(verbosity=2)
