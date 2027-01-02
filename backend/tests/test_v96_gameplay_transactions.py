"""V96 gameplay transaction and server-isolation regression contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "backend" / "app" / "main.py"
V65_SOURCE = ROOT / "backend" / "app" / "faction_recruitment_v65.py"
TEXT = SOURCE.read_text(encoding="utf-8")
V65_TEXT = V65_SOURCE.read_text(encoding="utf-8")


def source_for(name: str) -> str:
    marker = f"def {name}("
    start = TEXT.index(marker)
    next_route = TEXT.find("\n@app.", start)
    return TEXT[start: next_route if next_route >= 0 else len(TEXT)]


def test_job_start_and_completion_are_serialized_and_reward_once():
    start = source_for("start_job")
    complete = source_for("complete_job")
    assert "Depends(serialized_write_db_dep)" in start
    assert "select(Account).where(Account.id == account.id).with_for_update()" in start
    assert "select(Profile).where(Profile.account_id == account.id).with_for_update()" in start
    assert '.where(JobRun.account_id == account.id, JobRun.status == "active").with_for_update()' in start
    assert "Depends(serialized_write_db_dep)" in complete
    assert "JobRun.id == data.run_id, JobRun.account_id == account.id" in complete
    assert ".with_for_update()" in complete
    assert "Profile.account_id == account.id).with_for_update()" in complete
    assert 'kind="job_reward"' in complete


def test_vehicle_property_and_shop_purchases_lock_wallets_and_inventory():
    vehicle = source_for("buy_vehicle")
    prop = source_for("buy_property")
    shop = source_for("shop_buy")
    for source in (vehicle, prop, shop):
        assert "Depends(serialized_write_db_dep)" in source
        assert "select(Account).where(Account.id == account.id).with_for_update()" in source
    assert "Profile.account_id == account.id).with_for_update()" in vehicle
    assert "Profile.account_id == account.id).with_for_update()" in prop
    assert "Profile.account_id == account.id).with_for_update()" in shop
    assert "PlayerItem.item_id == data.item_id).with_for_update()" in shop
    assert 'kind="vehicle_purchase"' in vehicle
    assert 'kind="property_purchase"' in prop
    assert 'kind="shop_purchase"' in shop


def test_property_ownership_is_scoped_to_the_active_game_server():
    source = source_for("buy_property")
    assert "join(Account, Account.id == OwnedProperty.owner_account_id)" in source
    assert "Account.server_id == account.server_id" in source
    assert 'pg_advisory_xact_lock(hashtext(:lock_key))' in source
    assert "wise_city_property:" in source
    assert "Property already owned on this server" in source


def test_legacy_faction_application_bypasses_are_retired_and_v65_writes_are_locked():
    apply = source_for("faction_apply")
    review = source_for("review_faction_application")
    sign = V65_TEXT[V65_TEXT.index("def recruitment_sign("):V65_TEXT.index("@app.get(\"/factions/recruitment/me\")")]
    interview_result = V65_TEXT[V65_TEXT.index("def recruitment_interview_result("):]
    assert "Depends(serialized_write_db_dep)" in apply
    assert "raise HTTPException(410" in apply
    assert "/factions/recruitment/sign" in apply
    assert "Depends(serialized_write_db_dep)" in review
    assert "FactionApplication.id == application_id" in review
    assert "Account.server_id == actor.server_id" in review
    assert ".with_for_update()" in review
    assert "raise HTTPException(410" in review
    assert "db=Depends(write_db_dep)" in sign
    assert "select(Account).where(Account.id == account.id).with_for_update()" in sign
    assert "FactionRecruitment.account_id == account.id).with_for_update()" in sign
    assert "db=Depends(write_db_dep)" in interview_result
    assert "_recruitment_on_server(db, data.recruitment_id, account.server_id, lock=True)" in interview_result
    recruitment_lookup = V65_TEXT[V65_TEXT.index("def _recruitment_on_server"):V65_TEXT.index("def _world_position")]
    assert "FactionRecruitment.id == recruitment_id" in recruitment_lookup
    assert "Account.server_id == server_id" in recruitment_lookup
    assert "if lock:" in recruitment_lookup
    assert "query = query.with_for_update()" in recruitment_lookup


def test_dispatch_claims_are_locked_and_calls_never_cross_servers():
    listing = source_for("dispatch_calls")
    update = source_for("update_dispatch")
    create = source_for("create_dispatch")
    assert "join(Account, Account.id==DispatchCall.caller_id)" in listing
    assert "Account.server_id==account.server_id" in listing
    assert "Depends(serialized_write_db_dep)" in create
    assert "Depends(serialized_write_db_dep)" in update
    assert "DispatchCall.id==call_id).with_for_update()" in update
    assert "Account.server_id==account.server_id" in update
    assert "Call not found on this server" in update


def test_chat_private_recipients_and_history_are_server_scoped():
    send = source_for("send_chat_message")
    read = source_for("get_chat_messages")
    assert "Depends(serialized_write_db_dep)" in send
    assert "Account.server_id == account.server_id" in send
    assert "Private recipient not found on this game server" in send
    assert "FactionMembership, account.id" in send
    assert "v24_gang_members m JOIN accounts a ON a.id=m.account_id" in send
    assert "a.server_id=:sid" in send
    assert "server_account_ids = select(Account.id).where(Account.server_id == account.server_id)" in read
    assert "ChatMessage.sender_account_id.in_(server_account_ids)" in read
    assert "ChatMessage.recipient_account_id.in_(server_account_ids)" in read
    assert "Account.server_id == account.server_id" in read
    assert "FactionMembership.faction_id == membership.faction_id" in read
    assert "gang_account_ids" in read
    assert "ChatMessage.channel == \"gang\"" in read


def test_court_cases_evidence_and_verdicts_are_server_scoped_and_locked():
    filing = source_for("file_case")
    evidence = source_for("add_evidence")
    verdict = source_for("decide_case")
    listing = source_for("court_cases")
    assert "Depends(serialized_write_db_dep)" in filing
    assert "Account.server_id==account.server_id" in filing
    assert "Depends(serialized_write_db_dep)" in evidence
    assert "CourtCase.defendant_id).where(CourtCase.id==case_id,Account.server_id==account.server_id).with_for_update()" in evidence
    assert "Depends(serialized_write_db_dep)" in verdict
    assert "Account.server_id==actor.server_id).with_for_update()" in verdict
    assert "Profile.account_id==row.defendant_id).with_for_update()" in verdict
    assert "server_account_ids=select(Account.id).where(Account.server_id==account.server_id)" in listing
    assert "CourtCase.defendant_id.in_(server_account_ids)" in listing


def test_job_accept_and_cancel_are_serialized():
    accept = source_for("accept_job")
    abandon = source_for("abandon_job")
    assert "Depends(serialized_write_db_dep)" in accept
    assert "select(Account).where(Account.id == account.id).with_for_update()" in accept
    assert "Profile.account_id == account.id).with_for_update()" in accept
    assert "Depends(serialized_write_db_dep)" in abandon
    assert "select(Account).where(Account.id == account.id).with_for_update()" in abandon
    assert "JobRun.id == data.run_id, JobRun.account_id == account.id" in abandon
    assert ".with_for_update()" in abandon


def test_support_ticket_updates_keep_audit_atomic_and_server_local():
    create = source_for("create_ticket")
    listing = source_for("admin_tickets")
    update = source_for("update_ticket")
    messages = source_for("ticket_messages")
    reply = source_for("reply_ticket")
    assert "Depends(serialized_write_db_dep)" in create
    assert "Account.server_id == actor.server_id" in listing
    assert "Depends(serialized_write_db_dep)" in update
    assert "SupportTicket.id == ticket_id, Account.server_id == actor.server_id).with_for_update()" in update
    assert update.count("db.commit()") == 1
    assert "db.add(AdminAudit(" in update
    assert "Account.server_id == account.server_id" in messages
    assert "Depends(serialized_write_db_dep)" in reply
    assert "Account.server_id==account.server_id).with_for_update()" in reply


def test_friendship_requests_are_pair_locked_and_server_scoped():
    request = source_for("friend_request")
    review = source_for("friend_review")
    assert "Depends(serialized_write_db_dep)" in request
    assert "Account.server_id == account.server_id" in request
    assert "wise_city_friend:" in request
    assert "pg_advisory_xact_lock(hashtext(:lock_key))" in request
    assert ".with_for_update()" in request
    assert "Depends(serialized_write_db_dep)" in review
    assert "Friendship.requester_id).where(Friendship.id==request_id,Account.server_id == account.server_id).with_for_update()" in review
    listing = source_for("friends")
    assert "server_account_ids = select(Account.id).where(Account.server_id == account.server_id)" in listing
    assert "Friendship.addressee_id.in_(server_account_ids)" in listing
    assert "Friendship.requester_id.in_(server_account_ids)" in listing


def test_player_reports_and_licenses_are_locked_and_server_scoped():
    create_report = source_for("create_player_report")
    review_report = source_for("review_player_report")
    request_license = source_for("request_license")
    review_license = source_for("review_license")
    assert "Depends(serialized_write_db_dep)" in create_report
    assert "Account.server_id==account.server_id" in create_report
    assert "Depends(serialized_write_db_dep)" in review_report
    assert "Account.server_id==actor.server_id).with_for_update()" in review_report
    assert "Depends(serialized_write_db_dep)" in request_license
    assert 'PlayerLicense.status.in_(["pending","approved"])).with_for_update()' in request_license
    assert "Depends(serialized_write_db_dep)" in review_license
    assert "Account.server_id==actor.server_id).with_for_update()" in review_license
    assert review_license.count("db.commit()") == 1
    assert "db.add(AdminAudit(" in review_license


def test_daily_rewards_inventory_consumption_and_survival_updates_lock_state():
    reward = source_for("claim_daily_reward")
    consume = source_for("use_inventory_item")
    needs = source_for("update_needs")
    assert "Depends(serialized_write_db_dep)" in reward
    assert "DailyClaim.account_id==account.id).with_for_update()" in reward
    assert "Profile.account_id==account.id).with_for_update()" in reward
    assert 'kind="daily_reward"' in reward
    assert "Depends(serialized_write_db_dep)" in consume
    assert "select(Account).where(Account.id==account.id).with_for_update()" in consume
    assert "PlayerItem.item_id==data.item_id).with_for_update()" in consume
    assert "PlayerNeeds.account_id==account.id).with_for_update()" in consume
    assert "Depends(serialized_write_db_dep)" in needs
    assert "select(Account.id).where(Account.id == account.id).with_for_update()" in needs
    assert "PlayerNeeds.account_id == account.id).with_for_update()" in needs


def test_global_registration_and_character_slots_are_serialized():
    register = source_for("register")
    character = source_for("create_character")
    assert "Depends(serialized_write_db_dep)" in register
    assert "wise_city_email:" in register
    assert "pg_advisory_xact_lock(hashtext(:lock_key))" in register
    assert "Depends(serialized_write_db_dep)" in character
    assert "select(UserAccount).where(UserAccount.id == user.id).with_for_update()" in character
    assert "wise_city_character_name:" in character
    assert "pg_advisory_xact_lock(hashtext(:lock_key))" in character
    assert "A character already exists on this server" in character
    assert "Character name is already used on this server" in character


def test_gang_territory_control_and_catalog_seed_are_serialized():
    capture = source_for("capture_gang_territory")
    update = source_for("update_territory")
    listing = source_for("list_territories")
    assert "Depends(serialized_write_db_dep)" in capture
    assert "select(Account).where(Account.id == account.id).with_for_update()" in capture
    assert "GangTerritory.territory_key == territory_key).with_for_update()" in capture
    assert "Depends(serialized_write_db_dep)" in update
    assert "GangTerritory.id==territory_id).with_for_update()" in update
    assert "db.add(AdminAudit(" in update
    assert update.count("db.commit()") == 1
    assert "Depends(serialized_write_db_dep)" in listing
    assert "wise_city_territory_catalog_seed" in listing
    assert listing.count("GangTerritory.id).with_for_update()") == 2


def test_achievement_claims_lock_character_wallet_and_claim_state():
    source = source_for("progression_claim")
    assert "Depends(serialized_write_db_dep)" in source
    assert "select(Account).where(Account.id == account.id).with_for_update()" in source
    assert "Achievement.achievement_key == achievement_key).with_for_update()" in source
    assert "Profile.account_id == account.id).with_for_update()" in source
    assert 'kind="achievement"' in source
