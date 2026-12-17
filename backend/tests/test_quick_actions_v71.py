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


def test_direct_faction_invites_require_public_rank_ten_or_higher_and_acceptance():
    assert '@app.post("/rp/faction-invites")' in BACKEND
    assert '@app.post("/rp/faction-invites/{invite_id}/respond")' in BACKEND
    assert 'if senior and int(member.rank or 0) < 11:' in BACKEND
    assert 'row.status = "accepted" if data.accepted else "declined"' in BACKEND
    assert 'FactionMembership(account_id=account.id, faction_id=row.faction_id, rank=1, on_duty=False)' in BACKEND
    assert 'rank < 11' in MENU


def test_medical_sales_are_two_party_and_settle_inventory_and_cash():
    assert '@app.post("/rp/medical-sales")' in BACKEND
    assert '@app.post("/rp/medical-sales/{sale_id}/respond")' in BACKEND
    assert 'seller_stock.quantity -= row.quantity' in BACKEND
    assert 'buyer_stock.quantity += row.quantity' in BACKEND
    assert 'buyer_profile.cash -= total' in BACKEND
    assert 'seller_profile.cash += total' in BACKEND
    assert 'if row.status != "pending" or row.expires_at <= now:' in BACKEND
    assert 'member = _official_member(account, db, "ems")' in BACKEND


def test_guard_permanent_exclusion_and_medical_items_remain_authoritative():
    assert 'db.get(GuardPermanentExclusion, account.id)' in BACKEND
    assert 'medical_effects={"medkit":40,"bandage":15,"medicine":25,"pills":10}' in MAIN
    assert 'if medical.is_down: raise HTTPException(409' in MAIN
    assert 'medical.health=min(100,medical.health+medical_effects[data.item_id])' in MAIN


def test_quick_actions_use_existing_server_fine_and_custody_contracts():
    assert 'ApiClient.issue_v23_police_fine(target_id' in GAME
    assert 'ApiClient.transfer_player_to_custody(target_id' in GAME
    assert 'data.duration_minutes not in {10, 20, 40}' in MAIN
    assert 'data.duration_minutes not in {5, 10, 20}' in MAIN
    assert 'func create_rp_medical_sale' in CLIENT
    assert 'func request_rp_documents' in CLIENT
