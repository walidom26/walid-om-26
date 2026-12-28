
"""V71 quick-action authorization and transaction contract tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = (ROOT / "backend" / "app" / "quick_actions_v71.py").read_text(encoding="utf-8")
MAIN = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
MENU = (ROOT / "scripts" / "systems" / "quick_action_menu.gd").read_text(encoding="utf-8")
CLIENT = (ROOT / "scripts" / "systems" / "api_client.gd").read_text(encoding="utf-8")
GAME = (ROOT / "scripts" / "main.gd").read_text(encoding="utf-8")


def test_document_requests_are_consent_gated_and_limited_to_official_factions():
    assert '@app.post("/rp/documents/request")' in BACKEND
    assert '@app.post("/rp/documents/{request_id}/respond")' in BACKEND
    assert 'member.faction_id not in {"army", "police", "republican_guard"}' in BACKEND
    assert 'row.status = "accepted" if data.accepted else "declined"' in BACKEND
    assert 'if data.accepted:' in BACKEND
    assert 'RPDocumentRequest.requester_id == account.id' in BACKEND
    assert 'row.status = "delivered"' in BACKEND
    assert 'profile.email' not in BACKEND
    assert 'class DocumentRequestIn(TargetIn)' in BACKEND
    assert 'document_type: str = Field(pattern="^(identity|driving_license|weapon_permit)$")' in BACKEND
    assert 'class RPDocumentSelection(Base)' in BACKEND
    assert 'player_licenses WHERE account_id=:aid' in BACKEND
    assert 'documents["weapon_permit"]' in BACKEND


def test_faction_invite_acceptance_requires_v65_recruitment_and_never_creates_membership():
    assert '@app.post("/rp/faction-invites")' in BACKEND
    assert '@app.post("/rp/faction-invites/{invite_id}/respond")' in BACKEND
    assert 'if senior and int(member.rank or 0) < 11:' in BACKEND
    response_start = BACKEND.index('async def rp_faction_invite_respond')
    response = BACKEND[response_start:BACKEND.index('@app.post("/rp/gang-invites")', response_start)]
    assert 'row.status = "accepted" if data.accepted else "declined"' in response
    assert 'requires_recruitment' in response
    assert 'sign_at_recruitment_desk_and_complete_voice_interview' in response
    assert 'FactionMembership(' not in response
    assert 'passed_voice_interview' not in response
    assert '"invite_faction", 11' in MENU


def test_medical_sales_are_two_party_and_settle_inventory_and_cash():
    assert '@app.post("/rp/medical-sales")' in BACKEND
    assert '@app.post("/rp/medical-sales/{sale_id}/respond")' in BACKEND
    assert 'seller_stock.quantity -= row.quantity' in BACKEND
    assert 'buyer_stock.quantity += row.quantity' in BACKEND
    assert 'buyer_profile.cash -= total' in BACKEND
    assert 'seller_profile.cash += total' in BACKEND
    assert 'if row.status != "pending" or row.expires_at <= now:' in BACKEND
    assert 'member = _official_member(account, db, "ems")' in BACKEND
    assert '"blood_bag": 350' in BACKEND
    assert 'blood_bag' in CLIENT
    assert '"medical_sell_blood"' in GAME
    assert '"🩸", "عرض كيس دم", "medical_sell_blood"' in MENU
    assert 'patient.health = 10' in MAIN
    assert '"blood_bag":90' in MAIN
    assert 'blood_bag' in BACKEND
    assert '"blood_bag": 350' in BACKEND
    assert 'func fetch_rp_pending_medical_sales() -> Error:' in CLIENT
    assert 'func respond_rp_medical_sale(sale_id: int, accepted: bool) -> Error:' in CLIENT
    assert '"كيس دم" if item_id == "blood_bag"' in GAME


def test_guard_permanent_exclusion_and_medical_items_remain_authoritative():
    assert 'db.get(GuardPermanentExclusion, account.id)' in BACKEND
    assert 'medical_effects={"medkit":40,"medical_kit":40,"bandage":15,"medicine":25,"pills":10,"painkiller":10,"blood_bag":90}' in MAIN
    assert 'if medical.is_down:' in MAIN
    assert 'raise HTTPException(409,"EMS revival is required before using medicine")' in MAIN
    assert 'medical.health=min(100,medical.health+medical_effects[data.item_id])' in MAIN


def test_quick_actions_use_existing_server_fine_and_custody_contracts():
    assert 'ApiClient.issue_v23_police_fine(target_id' in GAME
    assert 'ApiClient.transfer_player_to_custody(target_id' in GAME
    assert 'POLICE_CUSTODY_OPTIONS_MINUTES = (5, 10, 20)' in MAIN
    assert 'GUARD_CUSTODY_OPTIONS_MINUTES = tuple(value * GUARD_PUNISHMENT_MULTIPLIER for value in POLICE_CUSTODY_OPTIONS_MINUTES)' in MAIN
    assert 'data.duration_minutes not in POLICE_CUSTODY_OPTIONS_MINUTES' in MAIN
    assert 'data.duration_minutes not in GUARD_CUSTODY_OPTIONS_MINUTES' in MAIN
    assert 'func create_rp_medical_sale' in CLIENT
    assert 'func request_rp_documents' in CLIENT


def test_gang_actions_are_server_authoritative_and_rank_mapped():
    assert '@app.get("/rp/gang-profile")' in BACKEND
    assert '"member": 10, "officer": 11, "deputy": 12, "leader": 13' in BACKEND
    assert '@app.post("/rp/gang-invites")' in BACKEND
    assert '@app.post("/rp/gang-invites/{invite_id}/respond")' in BACKEND
    assert '_nearby(account.id, target.id, db=db)' in BACKEND
    assert '@app.post("/rp/gang-threat")' in BACKEND
    assert '"duration_seconds": 4' in BACKEND
    assert 'await live_world.notify_account(target.id' in BACKEND
    assert 'func invite_rp_gang' in CLIENT
    assert 'func respond_rp_gang_invite' in CLIENT
    assert 'func threaten_rp_player' in CLIENT
    assert 'pending_document_type' in GAME
    assert 'func _show_gang_threat_overlay' in GAME
    assert 'tween.tween_interval(3.6)' in GAME


def test_law_enforcement_rank_thresholds_match_quick_action_rules():
    assert 'minimum_public_rank=1' in MAIN
    assert 'minimum_public_rank=2' in MAIN
    assert 'type":"rp_fine_notice"' in MAIN
    assert 'type":"chat_message"' in MAIN
    fine_route = MAIN[MAIN.index('@app.post("/police/fines")'):MAIN.index('@app.get("/police/fines")')]
    assert '_require_nearby_live_target(actor.id, target.id)' in fine_route
    assert 'ApiClient.request_rp_documents(target_id, pending_document_type)' in GAME
    assert 'ApiClient.threaten_rp_player(target_id)' in GAME


def test_legacy_gang_invites_do_not_grant_member_rank_invite_authority():
    invite_start = BACKEND.index("async def rp_gang_invite")
    invite_end = BACKEND.index('@app.get("/rp/gang-invites/pending")', invite_start)
    invite_route = BACKEND[invite_start:invite_end]
    assert 'if gang_rank not in {11, 12, 13}:' in invite_route
    respond_start = BACKEND.index("async def rp_gang_invite_respond")
    respond_end = BACKEND.index('@app.get("/rp/gang-profile")', respond_start)
    respond_route = BACKEND[respond_start:respond_end]
    assert 'str(inviter["rank"]) not in {"officer", "deputy", "leader"}' in respond_route
    assert 'str(inviter["rank"]) not in {"member", "officer", "deputy", "leader"}' not in respond_route


def test_quick_actions_reject_cross_server_targets_even_when_room_ids_match():
    assert "def _nearby(actor_id: int, target_id: int, radius: float = 12.0, db=None):" in BACKEND
    assert "actor_account = db.get(Account, actor_id)" in BACKEND
    assert "target_account = db.get(Account, target_id)" in BACKEND
    assert "if actor_account.server_id != target_account.server_id:" in BACKEND
    assert "يجب أن يكون اللاعبان على نفس خادم اللعب" in BACKEND
    assert "_nearby(account.id, target.id, db=db)" in BACKEND
    assert "_nearby(row.seller_id, account.id, db=db)" in BACKEND


def test_ems_proximity_rejects_cross_server_accounts_before_room_distance():
    factions = (ROOT / "backend" / "app" / "factions_v23.py").read_text(encoding="utf-8")
    assert "def require_nearby_player(actor_id, target_id, radius=12.0, db=None):" in factions
    assert "actor_account = db.get(Account, actor_id)" in factions
    assert "target_account = db.get(Account, target_id)" in factions
    assert "if actor_account.server_id != target_account.server_id:" in factions
    assert factions.count("require_nearby_player(account.id, data.target_account_id, 12.0, db=db)") == 2

def test_medical_death_state_and_hospital_respawn_are_server_authoritative():
    assert '@app.get("/medical/state")' in MAIN
    assert '@app.post("/medical/respawn")' in MAIN
    respawn = MAIN[MAIN.index('def respawn_from_hospital'):MAIN.index('class RpMedicalCareIn')]
    assert 'with_for_update()' in respawn
    assert 'if not state or not state.is_down or int(state.health) > 0:' in respawn
    assert 'state.health = 1' in respawn
    assert 'state.is_down = False' in respawn
    assert 'profile.last_x, profile.last_y, profile.last_z = spawn' in respawn
    assert 'func fetch_medical_state() -> Error:' in CLIENT
    assert 'func request_medical_respawn() -> Error:' in CLIENT
    assert 'func _show_death_choice() -> void:' in GAME
    assert 'انتظار المسعف' in GAME
    assert 'إنهاء الانتظار والعودة إلى المستشفى' in GAME
    assert 'ApiClient.request_medical_respawn()' in GAME

def test_death_wait_overlay_uses_canvas_and_closes_after_authoritative_ems_revive():
    assert 'death_choice_layer = CanvasLayer.new()' in GAME
    assert 'awaiting_ems_revive = true' in GAME
    assert 'elif awaiting_ems_revive and int(payload.get("health", 0)) > 0:' in GAME
    assert 'ApiClient.fetch_medical_state() == OK' in GAME
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    assert '_request_ranked_field_treatment("revive", 6' in ems


def test_hospital_respawn_recovery_is_server_timed_and_survives_reconnects():
    medical_model = MAIN[MAIN.index("class MedicalState(Base):"):MAIN.index("class TrafficFine(Base):")]
    assert "respawn_started_at: Mapped[Optional[datetime]]" in medical_model
    assert 'ALTER TABLE medical_states ADD COLUMN respawn_started_at TIMESTAMP WITH TIME ZONE NULL' in MAIN
    state_route = MAIN[MAIN.index('@app.get("/medical/state")'):MAIN.index('@app.post("/medical/respawn")')]
    assert "Depends(serialized_write_db_dep)" in state_route
    assert "with_for_update()" in state_route
    assert "elapsed * 99 / 60.0" in state_route
    assert "state.health = health" in state_route
    assert "state.respawn_started_at = None" in state_route
    respawn = MAIN[MAIN.index('def respawn_from_hospital'):MAIN.index('class RpMedicalCareIn')]
    assert "state.respawn_started_at = datetime.now(timezone.utc)" in respawn
    revive = MAIN[MAIN.index('elif data.treatment == "revive"'):MAIN.index('if supply_item is not None:', MAIN.index('elif data.treatment == "revive"'))]
    assert "patient.respawn_started_at = None" in revive
    hospital = MAIN[MAIN.index('if data.treatment == "hospital_treatment":', MAIN.index('def rp_treat_emergency_patient')):MAIN.index('elif data.treatment == "medical_kit":')]
    assert "patient.respawn_started_at = None" in hospital


def test_ems_medical_kit_inventory_item_can_be_consumed_by_its_owner():
    use_route = MAIN[MAIN.index('@app.post("/inventory/use")'):MAIN.index('class LicenseRequestIn')]
    assert '"medical_kit":40' in use_route
    assert 'if medical.is_down:' in use_route
    assert 'medical.health=min(100,medical.health+medical_effects[data.item_id])' in use_route


def test_ems_rank_gates_match_the_requested_public_rank_ladder():
    assert '"ems": ("ems", 6)' in MAIN
    responder = MAIN[MAIN.index('def _rp_emergency_responder'):MAIN.index('def _rp_player_position')]
    assert 'minimum_rank: int | None = None' in responder
    assert '_rp_emergency_responder(account, db, "ems", minimum_rank=3)' in MAIN
    assert 'if data.treatment == "revive" and member.rank < 6:' in MAIN
    assert '("bandage", 3)' in MAIN and '("medical_kit", 3)' in MAIN
    assert '("treatment_bag", 5)' in MAIN and '("blood_bag", 6)' in MAIN
    sales = (ROOT / "backend" / "app" / "quick_actions_v71.py").read_text(encoding="utf-8")
    assert 'int(member.rank or 0) not in (1, 2)' in sales
    assert 'int(member.rank or 0) < 5' in sales
    stock = (ROOT / "backend" / "app" / "medical_stockroom_v1.py").read_text(encoding="utf-8")
    assert '{"id": "blood_bag", "qty": 1, "seconds": 900, "rank": 1' in stock
    assert '{"id": "bandage", "qty": 5, "seconds": 240, "rank": 3' in stock
    assert '{"id": "medicine", "qty": 2, "seconds": 420, "rank": 5' in stock
    assert '{"id": "pills", "qty": 2, "seconds": 480, "rank": 5' in stock
    menu = (ROOT / "scripts" / "systems" / "quick_action_menu.gd").read_text(encoding="utf-8")
    assert '["✚", "العلاج", "medical_treat", 2]' in menu
    assert '["🚨", "بلاغات الإسعاف", "dispatch", 5]' in menu
    assert 'if action_key == "medical_sell_blood" and rank > 1:' in menu
    assert '"medical_sell_painkiller"' in menu
    assert '"medical_sell_painkiller"' in GAME
    assert 'painkiller' in CLIENT
    ems_ui = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    assert 'if RANKS.find(current_rank) < 2:' in ems_ui
    assert 'if RANKS.find(current_rank) < 5:' in ems_ui


def test_official_faction_progression_has_balanced_thresholds_and_manual_promotion():
    progression = (ROOT / "backend" / "app" / "faction_progression_v41.py").read_text(encoding="utf-8")
    assert '"police": [0, 120, 300, 550, 850, 1200, 1600, 2100, 2700, 3400, 4200, 5100, 6100, 7300]' in progression
    assert 'configured_thresholds = os.getenv("FACTION_RANK_POINT_THRESHOLDS")' in progression
    assert '"promotion_policy": "manual_command_approval"' in progression
    assert '"promotion_waiting_for_leadership": promotion_eligible' in progression
    assert '"member_count_online": int(member_count_online)' in progression


def test_ems_rank_catalog_and_service_points_are_consistent():
    ems = (ROOT / "scripts" / "systems" / "ems_hospital.gd").read_text(encoding="utf-8")
    assert 'const RANKS := ["ممرض", "مسعف", "مسعف أول", "فني طبي", "طبيب متدرب"' in ems
    assert '_request_ranked_field_treatment("stabilize", 5' in ems
    assert '_request_ranked_field_treatment("revive", 6' in ems
