"""Cross-system regression contracts for WISE CITY RP's active authority modules.

These checks deliberately inspect the live source contracts. API behavior remains
covered by the dedicated V73/V79/V80/V81/V84/V85 and V41 test modules.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"


def read(name: str) -> str:
    return (APP / name).read_text(encoding="utf-8")


def main_source() -> str:
    return read("main.py")


def test_gang_capacity_is_enforced_on_both_invite_and_accept_paths():
    source = read("v80_gang_membership.py")
    assert "def active_member_count(db, gang_id, server_id)" in source
    assert "SELECT COUNT(*) AS total FROM v24_gang_members" in source
    assert 'if active_member_count(db, gang["gang_id"], account.server_id) >= 25:' in source
    assert 'if member_count >= 25:' in source
    assert "Gang is full (maximum 25 active members)" in source
    assert "SELECT id FROM v24_gangs WHERE id=:gang FOR UPDATE" in source


def test_gang_invites_are_unique_expiring_and_server_scoped():
    source = read("v80_gang_membership.py")
    assert "uq_v80_pending_gang_invite" in source
    assert "ON v24_gang_invites(gang_id,invitee_id) WHERE status='pending'" in source
    assert "expires_at>:now" in source
    assert "gang_owner.server_id=:server" in source
    assert "Invitation was already processed" in source


def test_membership_removal_invalidates_generation_and_hq_access():
    source = read("v80_gang_membership.py")
    assert "membership_generation=membership_generation+1" in source
    assert 'revoke_hq_sessions(db, int(actor["gang_id"]), int(data.account_id), "membership_removed")' in source
    assert "DELETE FROM v73_gang_rank_assignments" in source
    assert "three_active_warnings" in source


def test_rank_authority_prevents_self_promotion_and_deputy_escalation():
    source = read("v80_gang_membership.py")
    assert "You cannot change your own rank" in source
    assert "Only the gang leader can appoint a deputy" in source
    assert "Leadership transfer must use a dedicated transfer process" in source
    assert "Your rank cannot manage this member" in source


def test_legacy_gang_mutations_fail_closed_instead_of_bypassing_new_authority():
    source = read("v24_systems.py")
    for marker in (
        "Use the V80 gang invitation endpoint",
        "Use V73 vault deposits; V79 governs all gang treasury withdrawals.",
        "Use verified V73 gang activities",
        "Use V77 diplomacy and V78 verified war scoring",
    ):
        assert marker in source


def test_treasury_approval_is_leadership_only_and_cannot_self_approve():
    source = read("v79_gang_treasury.py")
    assert "Only the gang leader or deputy can approve treasury requests" in source
    assert "A requester cannot approve their own withdrawal" in source
    assert "status='processing' WHERE id=:id AND gang_id=:gang AND status='pending'" in source
    assert "cash=cash-:amount" in source
    assert "cash>=:amount" in source


def test_treasury_payout_has_auditable_wallet_and_gang_ledger_entries():
    source = read("v79_gang_treasury.py")
    assert "approved_treasury_withdrawal" in source
    assert "gang_treasury_withdrawal" in source
    assert "decided_by" in source
    assert "decided_at" in source
    assert "status='rejected'" in source
    assert "status='cancelled'" in source


def test_gang_storage_uses_location_stock_and_custody_records():
    source = read("v81_gang_assets.py")
    for marker in (
        "v81_storage_balances",
        "v81_asset_movements",
        "v81_storage_custody",
        "custody_reclaimed",
        "issued_to_member",
        "returned_by_member",
    ):
        assert marker in source


def test_gang_fleet_requires_owner_consent_and_safe_vehicle_state():
    source = read("v81_gang_assets.py")
    assert "legal_owner_id" in source
    assert "owner_account_id,v.stored" in source
    assert "stored" in source
    assert "lease_until" in source
    assert "fleet_contribution" in source


def test_private_hq_allocation_is_unique_and_has_exact_capacity():
    source = read("v73_gang_headquarters.py")
    assert "HQ_COUNT = 6" in source
    assert "ROOMS_PER_HQ = 6" in source
    assert "UNIQUE(hq_no, room_no)" in source
    assert "All 36 private gang rooms are assigned" in source
    assert "ON CONFLICT DO NOTHING RETURNING hq_no,room_no" in source


def test_activity_rewards_require_fresh_position_ordered_objectives_and_single_claim():
    source = read("v73_gang_headquarters.py")
    assert "ACTIVITY_POSITION_MAX_AGE_SECONDS = 15" in source
    assert "ACTIVITY_FIRST_OBJECTIVE_MIN_SECONDS = 8" in source
    assert "ACTIVITY_MAX_TRAVEL_SPEED_MPS = 9.0" in source
    assert "ACTIVITY_OBJECTIVE_INTERACTION_SECONDS = 4" in source
    assert "UNIQUE(activity_id, objective_key)" in source
    assert "reward_claimed" in source


def test_facility_access_is_owner_consented_and_logged():
    source = read("v84_gang_facilities.py")
    assert "status='pending'" in source
    assert "status='active'" in source
    assert "owner_still_valid" in source
    assert "v84_facility_access_log" in source
    assert "status='suspended'" in source
    assert "status='retired'" in source


def test_hq_sessions_expire_revoke_and_bind_to_membership_generation():
    source = read("v85_gang_hq_sessions.py")
    assert "membership_generation" in source
    assert "expires_at" in source
    assert "status='active'" in source
    assert "membership_revoked" in source
    assert "session_expired" in source
    assert "token_hash" in source


def test_faction_progression_is_fourteen_ranked_and_server_scoped():
    source = read("faction_progression_v41.py")
    assert '"police": [' in source
    assert '"army": [' in source
    assert '"republican_guard": [' in source
    assert '"ems": [' in source
    assert "Account.server_id == account.server_id" in source
    assert "per_page: int = Query(default=25, ge=1, le=50)" in source
    assert "rank_thresholds_for_faction" in source


def test_faction_service_points_are_ledger_backed_and_idempotent():
    source = read("faction_service_points_v41.py")
    assert 'Column("task_id", Integer, nullable=False, unique=True)' in source
    assert "ON CONFLICT(task_id) DO NOTHING RETURNING id" in source
    assert "inserted_id is not None else 0" in source
    assert "return 0" in source
    assert "func.sum(ledger.c.points)" in source


def test_active_authority_modules_are_registered_in_the_application():
    source = main_source()
    for marker in (
        "register_v24(app",
        "register_v80_gang_membership(app",
        "register_v81_gang_assets(app",
        "register_v79_gang_treasury(app",
        "register_v73_gang_hq(app",
        "register_v84_property_gang_facilities(app",
        "register_v85_gang_hq_sessions(app",
        "register_v41(app",
    ):
        assert marker in source
