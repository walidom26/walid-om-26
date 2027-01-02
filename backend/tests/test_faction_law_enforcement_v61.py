"""V61 static contract checks for police and Republican Guard custody workflows."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
API = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
GUARD = (ROOT / "scripts" / "republican_guard_facilities.gd").read_text(encoding="utf-8")
V23 = (ROOT / "backend" / "app" / "factions_v23.py").read_text(encoding="utf-8")
RECRUITMENT = (ROOT / "backend" / "app" / "faction_recruitment_v65.py").read_text(encoding="utf-8")


class FactionLawEnforcementV61Tests(unittest.TestCase):
    def test_police_and_guard_have_separate_server_detention_capabilities(self):
        self.assertIn('"police.detain":3', BACKEND)
        self.assertIn('"guard.detain":5', BACKEND)
        self.assertIn('member.faction_id == "police"', BACKEND)
        self.assertIn('member.faction_id == "republican_guard"', BACKEND)

    def test_guard_detention_capability_survives_v23_threshold_installation(self):
        guard_definition = V23[V23.index('"republican_guard": {'):V23.index('"ems": {')]
        self.assertIn('"guard.detain": 5', guard_definition)
        self.assertIn('thresholds = {fid: definition["caps"] for fid, definition in definitions.items()}', V23)

    def test_handcuff_and_release_require_authorized_on_duty_actor(self):
        self.assertIn('@app.post("/police/restraints")', BACKEND)
        self.assertIn('_require_law_enforcement(actor, db, minimum_public_rank=1)', BACKEND)
        self.assertIn('data.action == "cuff"', BACKEND)
        self.assertIn('active.active = False', BACKEND)
        self.assertIn('action_key="custody." + data.action', BACKEND)
        self.assertIn("def refresh_socket_restraint(", BACKEND)
        self.assertIn('"reason":"restrained"', BACKEND)
        self.assertIn("Punishment.expires_at > now", BACKEND)

    def test_wanted_list_and_updates_are_server_authoritative(self):
        self.assertIn('@app.get("/police/wanted")', BACKEND)
        self.assertIn('@app.post("/police/wanted")', BACKEND)
        self.assertIn('profile.wanted = data.level', BACKEND)
        self.assertIn('GUARD_SERIOUS_WANTED_LEVEL = 3', BACKEND)

    def test_guard_has_exactly_two_physical_holding_cells(self):
        self.assertIn('POLICE_JAIL_CAPACITY = 20', BACKEND)
        self.assertIn('GUARD_CIVILIAN_JAIL_CAPACITY = 1', BACKEND)
        self.assertIn('GUARD_GOVERNMENT_JAIL_CAPACITY = 1', BACKEND)
        self.assertIn('GUARD_TOTAL_JAIL_CAPACITY = GUARD_CIVILIAN_JAIL_CAPACITY + GUARD_GOVERNMENT_JAIL_CAPACITY', BACKEND)
        self.assertIn('wing_name + "CustodyCellBenchLeft"', GUARD)
        self.assertIn('wing_name + "CustodyCellBenchRight"', GUARD)
        self.assertNotIn('wing_name + "CustodyCellBench"', GUARD)
        self.assertIn('facility = "guard_civilian"', BACKEND)
        self.assertIn('facility = "guard_government"', BACKEND)
        self.assertIn('Faction personnel must be transferred to the government prison', BACKEND)
        self.assertIn('Civilians must be transferred to the civilian prison', BACKEND)
        self.assertIn("target_membership = db.get(FactionMembership, target.id)", BACKEND)

    def test_custody_requires_handcuffs_and_records_duration(self):
        self.assertIn('@app.post("/police/custody")', BACKEND)
        self.assertIn('_require_law_enforcement(actor, db, minimum_public_rank=2)', BACKEND)
        self.assertIn('Target must be handcuffed before custody transfer', BACKEND)
        self.assertIn('profile.jail_until = now + seconds', BACKEND)
        self.assertIn('action="jail"', BACKEND)
        self.assertIn('reason=f"facility={facility}; {data.reason}"', BACKEND)

    def test_arrest_routes_to_distinct_ground_floor_prisons(self):
        self.assertIn('GUARD_CIVILIAN_CUSTODY_POSITION = {"x": -11.0, "y": -149.75, "z": -9.8', BACKEND)
        self.assertIn('GUARD_GOVERNMENT_CUSTODY_POSITION = {"x": 11.0, "y": -149.75, "z": -9.8', BACKEND)
        self.assertIn("def custody_position_for_account(", BACKEND)
        self.assertIn('"guard_civilian": GUARD_CIVILIAN_CUSTODY_POSITION', BACKEND)
        self.assertIn('"guard_government": GUARD_GOVERNMENT_CUSTODY_POSITION', BACKEND)
        self.assertIn('await live_world.notify_account(target.id, {"type":"admin_teleport"', BACKEND)
        self.assertIn('"type":"custody_notice"', BACKEND)
        self.assertIn('"source_faction":member.faction_id', BACKEND)
        self.assertIn('signal custody_notice(source_faction: String, reason: String, duration_seconds: int, facility: String)', API)
        self.assertIn('elif kind == "custody_notice":', API)
        main = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
        self.assertIn('ApiClient.custody_notice.connect(_on_custody_notice)', main)
        self.assertIn('show_system_notice", source, title, reason, duration_seconds', main)

    def test_guard_headquarters_exposes_two_ground_floor_prison_entries(self):
        self.assertIn('"إدارة السجن المدني","civilian_prison"', GUARD)
        self.assertIn('"إدارة السجن الحكومي","government_prison"', GUARD)
        main = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
        self.assertIn('"civilian_prison": _show_guard_custody_window("civilian")', main)
        self.assertIn('"government_prison": _show_guard_custody_window("government")', main)
        self.assertIn("ApiClient.transfer_player_to_custody", main)
        api = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
        self.assertIn('kind in ["restraint_update", "input_rejected"]', api)
        self.assertIn("world_protocol_notice.connect(_on_world_protocol_notice)", main)
        self.assertIn("تم تقييد شخصيتك بالأصفاد", main)


    def test_police_targets_are_scoped_to_the_actor_game_server(self):
        self.assertIn("def _target_profile(db: Session, target_id: int, server_id: Optional[str] = None)", BACKEND)
        self.assertIn("account_query = account_query.where(Account.server_id == server_id)", BACKEND)
        self.assertEqual(BACKEND.count("target, profile = _target_profile(db, data.target_account_id, actor.server_id)"), 3)

    def test_guard_custody_and_fines_are_exactly_double_police(self):
        self.assertIn("GUARD_PUNISHMENT_MULTIPLIER = 2", BACKEND)
        self.assertIn("GUARD_CUSTODY_OPTIONS_MINUTES = tuple(value * GUARD_PUNISHMENT_MULTIPLIER for value in POLICE_CUSTODY_OPTIONS_MINUTES)", BACKEND)
        self.assertIn("data.duration_minutes not in GUARD_CUSTODY_OPTIONS_MINUTES", BACKEND)
        self.assertIn("assessed_amount = data.amount * (GUARD_PUNISHMENT_MULTIPLIER if action_faction == \"republican_guard\" else 1)", BACKEND)
        self.assertIn('"multiplier": GUARD_PUNISHMENT_MULTIPLIER', BACKEND)
        main = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
        self.assertIn('duration.add_item("10 دقائق", 10)', main)
        self.assertIn('duration.add_item("20 دقيقة", 20)', main)
        self.assertIn('duration.add_item("40 دقيقة", 40)', main)
        self.assertIn("10 أو 20 أو 40 دقيقة", main)

    def test_guard_rank_two_can_issue_audited_fines_without_detention_capability(self):
        self.assertIn('member.faction_id == "republican_guard"', BACKEND)
        self.assertIn('int(member.rank or 0) < 3', BACKEND)
        self.assertIn('action_key="discipline.issue_fine"', BACKEND)
        self.assertIn('issued_by_faction', BACKEND)
        main = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
        self.assertIn('ApiClient.issue_v23_police_fine', main)
        self.assertIn('"v23_police_fine": _online_feedback', main)

    def test_guard_discipline_auto_ban_thresholds_idempotency_and_monthly_archive(self):
        self.assertIn('week_count > 5', BACKEND)
        self.assertIn('day_count > 5', BACKEND)
        self.assertIn('now + 10 * 3600', BACKEND)
        self.assertIn('event_type == "guard_jail"', BACKEND)
        self.assertIn('event_type == "guard_fine"', BACKEND)
        self.assertIn('with db.begin_nested():', BACKEND)
        self.assertIn('"duplicate": duplicate', BACKEND)
        self.assertIn('month_key=_guard_month_key(now)', BACKEND)
        self.assertIn('@app.get("/republican-guard/discipline/{target_account_id}")', BACKEND)

    def test_faction_recruitment_requires_level_10_contract_documents_and_hq_checkpoint(self):
        self.assertIn('@app.post("/factions/recruitment/sign")', RECRUITMENT)
        self.assertIn('int(profile.level or 1) < 10', RECRUITMENT)
        self.assertIn('_require_civic_eligibility', RECRUITMENT)
        self.assertIn('contract_accepted', RECRUITMENT)
        self.assertIn('_near(account.id, TOURS[faction_id]', RECRUITMENT)
        self.assertIn('GuardPermanentExclusion, account.id', RECRUITMENT)
        self.assertIn('"trainee"', RECRUITMENT)
        self.assertIn('"trainee_ready"', RECRUITMENT)
        self.assertIn('"invite_pending"', RECRUITMENT)
        self.assertIn('Legacy direct faction applications are retired', BACKEND)
        self.assertIn('Legacy direct faction approval is retired', BACKEND)

    def test_guard_dismissal_is_permanent_and_blocks_reapplication(self):
        self.assertIn('@app.post("/republican-guard/members/{target_account_id}/dismiss")', BACKEND)
        self.assertIn('GuardPermanentExclusion(account_id=target_account_id', BACKEND)
        self.assertIn('Republican Guard permanent dismissal: re-entry is prohibited', BACKEND)
        self.assertIn('db.delete(target)', BACKEND)
        self.assertIn('db.get(GuardPermanentExclusion, account.id)', RECRUITMENT)
        self.assertIn('invite.faction_id == "republican_guard" and db.get(GuardPermanentExclusion, account.id)', RECRUITMENT)
        self.assertIn('if active_ban:', BACKEND)
        self.assertIn('or_(Punishment.expires_at == 0, Punishment.expires_at > now)', BACKEND)

    def test_army_police_resignation_preserves_rank_five_career(self):
        self.assertIn('@app.post("/factions/resign")', BACKEND)
        self.assertIn('old_faction = member.faction_id', BACKEND)
        self.assertIn('highest_rank=member.rank', BACKEND)
        api = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
        self.assertIn('func resign_from_army_or_police()', api)

    def test_guard_profile_and_dismissal_are_wired_to_godot(self):
        api = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
        main = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")
        self.assertIn('func fetch_guard_discipline_profile(', api)
        self.assertIn('func dismiss_guard_member(', api)
        self.assertIn('guard_discipline_profile": _show_guard_discipline_profile', main)
        self.assertIn('ApiClient.fetch_guard_discipline_profile', main)
        self.assertIn('ApiClient.dismiss_guard_member', main)

    def test_custody_status_and_client_methods_exist(self):
        self.assertIn('@app.get("/police/custody/status")', BACKEND)
        self.assertIn('func police_set_restraint(', API)
        self.assertIn('func fetch_police_wanted()', API)
        self.assertIn('func update_police_wanted(', API)
        self.assertIn('func transfer_player_to_custody(', API)
        self.assertIn('func fetch_custody_status()', API)

    def test_expired_cuffs_are_audited_even_when_a_newer_restraint_is_active(self):
        refresh = BACKEND[BACKEND.index("def refresh_socket_restraint("):BACKEND.index("def custody_position_for_account(")]
        self.assertLess(refresh.index('Punishment.expires_at <= now'), refresh.index('Punishment.expires_at > now'))
        self.assertIn('action="cuff_expired"', refresh)
        self.assertIn('actor_account_id=item.actor_account_id', refresh)
        custody = BACKEND[BACKEND.index('@app.post("/police/custody")'):BACKEND.index('@app.get("/police/custody/status")')]
        self.assertIn('if profile.jail_until > now or active_custody:', custody)
        self.assertIn('Account.server_id == actor.server_id', custody)


if __name__ == "__main__":
    unittest.main()
