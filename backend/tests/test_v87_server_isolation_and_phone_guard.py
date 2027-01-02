"""Server-isolation and private-phone write-serialization regressions."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import time
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import Account, AuctionListing, FactionActionLog, FactionMembership, Friendship, OwnedProperty, PhoneMessage, Profile, PropertyAccess, Punishment, SessionLocal, V22EconomyAudit, WalletTransaction, app


def _register(client: TestClient, email: str) -> tuple[int, dict[str, str]]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "WiseCity-ServerGuard-2026!",
        "display_name": email.split("@")[0][:24],
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["account_id"], {"Authorization": f"Bearer {payload['access_token']}"}


def _setup_accounts():
    prefix = "v87-" + uuid4().hex[:12]
    client = TestClient(app, client=(prefix, 50000))
    sender_id, sender_headers = _register(client, f"{prefix}-sender@example.test")
    local_id, _ = _register(client, f"{prefix}-local@example.test")
    remote_id, _ = _register(client, f"{prefix}-remote@example.test")
    with SessionLocal() as db:
        remote = db.get(Account, remote_id)
        assert remote is not None
        remote.server_id = "elite"
        db.add(Friendship(requester_id=sender_id, addressee_id=local_id, status="accepted"))
        db.commit()
    return client, prefix, sender_id, sender_headers, local_id, remote_id


def test_cross_server_wallet_and_v22_transfers_are_rejected_without_changes():
    client, prefix, sender_id, headers, local_id, remote_id = _setup_accounts()
    assert local_id != remote_id

    v22 = client.post("/v22/economy/transfer", headers=headers, json={
        "recipient_account_id": remote_id,
        "amount": 75,
        "from_pocket": "bank",
        "to_pocket": "bank",
        "memo": "must not cross servers",
        "idempotency_key": f"{prefix}-cross-server-v22",
    })
    assert v22.status_code == 404, v22.text

    legacy = client.post("/wallet/transfer", headers=headers, json={
        "recipient_email": f"{prefix}-remote@example.test",
        "amount": 75,
        "reason": "must not cross servers",
    })
    assert legacy.status_code == 404, legacy.text

    with SessionLocal() as db:
        sender = db.query(Profile).filter(Profile.account_id == sender_id).one()
        local = db.query(Profile).filter(Profile.account_id == local_id).one()
        remote = db.query(Profile).filter(Profile.account_id == remote_id).one()
        assert (sender.bank, local.bank, remote.bank) == (10000, 10000, 10000)
        assert db.query(V22EconomyAudit).filter(
            V22EconomyAudit.kind == "transfer_reference",
            V22EconomyAudit.actor_account_id == sender_id,
        ).count() == 0
        assert db.query(WalletTransaction).filter(WalletTransaction.account_id == sender_id).count() == 0


def test_phone_messages_cannot_cross_servers():
    client, _, _, headers, _, remote_id = _setup_accounts()
    response = client.post("/phone/messages", headers=headers, json={
        "recipient_account_id": remote_id,
        "message": "this must stay in the sender's server",
    })
    assert response.status_code == 404, response.text


def test_phone_history_and_read_are_hidden_after_sender_moves_servers():
    client, _, sender_id, sender_headers, _, _ = _setup_accounts()
    reader_id, reader_headers = _register(client, f"v87-phone-reader-{uuid4().hex[:8]}@example.test")
    with SessionLocal() as db:
        db.add(Friendship(requester_id=sender_id, addressee_id=reader_id, status="accepted"))
        db.commit()

    sent = client.post("/phone/messages", headers=sender_headers, json={
        "recipient_account_id": reader_id,
        "message": "server-boundary regression",
    })
    assert sent.status_code == 200, sent.text
    message_id = sent.json()["message_id"]

    # Move the sender after delivery. The recipient must no longer see or mark
    # the old cross-server conversation as read.
    with SessionLocal() as db:
        sender = db.get(Account, sender_id)
        assert sender is not None
        sender.server_id = "elite"
        db.commit()

    inbox = client.get("/phone/messages", headers=reader_headers)
    assert inbox.status_code == 200, inbox.text
    assert all(row["id"] != message_id for row in inbox.json())

    read = client.post(f"/phone/messages/{message_id}/read", headers=reader_headers)
    assert read.status_code == 404, read.text

def test_friendship_cannot_be_removed_across_server_boundary():
    client, _, sender_id, sender_headers, local_id, _ = _setup_accounts()
    with SessionLocal() as db:
        relationship = db.query(Friendship).filter(
            Friendship.requester_id == sender_id,
            Friendship.addressee_id == local_id,
        ).one()
        relationship_id = relationship.id
        db.get(Account, local_id).server_id = "elite"
        db.commit()
    response = client.delete(f"/friends/{relationship_id}", headers=sender_headers)
    assert response.status_code == 404, response.text
    with SessionLocal() as db:
        assert db.get(Friendship, relationship_id) is not None


def test_whitespace_only_phone_message_is_rejected_and_not_saved():
    client, _, sender_id, headers, local_id, _ = _setup_accounts()
    response = client.post("/phone/messages", headers=headers, json={
        "recipient_account_id": local_id,
        "message": "   \n  \t  ",
    })
    assert response.status_code == 400, response.text
    with SessionLocal() as db:
        assert db.query(PhoneMessage).filter(PhoneMessage.sender_id == sender_id).count() == 0


def test_concurrent_phone_messages_allow_only_one_within_cooldown():
    client, _, sender_id, headers, local_id, _ = _setup_accounts()

    def send_message(text: str):
        return client.post("/phone/messages", headers=headers, json={
            "recipient_account_id": local_id,
            "message": text,
        })

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(send_message, ["Hello from A", "Hello from B"]))
    assert sorted(response.status_code for response in responses) == [200, 429], [
        (response.status_code, response.text) for response in responses
    ]
    with SessionLocal() as db:
        saved = db.query(PhoneMessage).filter(PhoneMessage.sender_id == sender_id).all()
        assert len(saved) == 1
        assert saved[0].body in {"Hello from A", "Hello from B"}



def test_whitespace_only_private_chat_message_is_rejected():
    client, _, _, headers, local_id, _ = _setup_accounts()
    response = client.post("/chat/messages", headers=headers, json={
        "channel": "private",
        "recipient_account_id": local_id,
        "message": "   \n  \t  ",
    })
    assert response.status_code == 400, response.text
    assert response.json()["detail"] == "Message cannot be empty"


def test_admin_player_directory_detail_and_teleport_are_server_scoped():
    prefix = "v87-admin-" + uuid4().hex[:10]
    client = TestClient(app, client=(prefix, 50000))
    admin_id, admin_headers = _register(client, f"{prefix}-admin@example.test")
    local_id, _ = _register(client, f"{prefix}-local@example.test")
    remote_id, _ = _register(client, f"{prefix}-remote@example.test")
    with SessionLocal() as db:
        admin = db.get(Account, admin_id)
        remote = db.get(Account, remote_id)
        assert admin is not None and remote is not None
        admin.role = "administrator"
        remote.server_id = "elite"
        db.commit()

    listing = client.get("/admin/players?limit=100", headers=admin_headers)
    assert listing.status_code == 200, listing.text
    listed_ids = {row["account_id"] for row in listing.json()}
    assert admin_id in listed_ids and local_id in listed_ids
    assert remote_id not in listed_ids

    detail = client.get(f"/admin/players/{remote_id}", headers=admin_headers)
    assert detail.status_code == 404, detail.text

    teleport = client.post("/admin/players/teleport", headers=admin_headers, json={
        "target_account_id": remote_id,
        "x": 120.0,
        "y": 0.0,
        "z": 240.0,
    })
    assert teleport.status_code == 404, teleport.text
    with SessionLocal() as db:
        from app.main import AdminAudit, PlayerState
        assert db.get(PlayerState, remote_id) is None
        assert db.query(AdminAudit).filter(
            AdminAudit.actor_account_id == admin_id,
            AdminAudit.target_account_id == remote_id,
            AdminAudit.action == "teleport",
        ).count() == 0


def test_admin_moderation_faction_and_records_are_server_scoped():
    from app.main import (
        AdminAudit, FactionActionLog, FactionApplication, FactionMembership,
        PlayerLicense, Punishment,
    )

    prefix = "v87-staff-" + uuid4().hex[:10]
    client = TestClient(app, client=(prefix, 50000))
    admin_id, admin_headers = _register(client, f"{prefix}-admin@example.test")
    remote_id, _ = _register(client, f"{prefix}-remote@example.test")
    with SessionLocal() as db:
        admin = db.get(Account, admin_id)
        remote = db.get(Account, remote_id)
        assert admin is not None and remote is not None
        admin.role = "administrator"
        remote.server_id = "elite"
        db.add(FactionMembership(account_id=remote_id, faction_id="police", rank=6))
        application = FactionApplication(account_id=remote_id, faction_id="ems", note="remote application")
        db.add(application)
        db.add(PlayerLicense(account_id=remote_id, license_type="driver"))
        db.add(AdminAudit(
            actor_account_id=remote_id,
            target_account_id=remote_id,
            action="remote_only",
            reason="must not leak",
        ))
        db.commit()
        application_id = application.id

    action = client.post("/admin/actions", headers=admin_headers, json={
        "target_account_id": remote_id,
        "action": "warn",
        "reason": "cross-server action must fail",
        "duration_seconds": 0,
    })
    assert action.status_code == 404, action.text

    members = client.get("/admin/factions/members?faction_id=police", headers=admin_headers)
    assert members.status_code == 200, members.text
    assert all(row["account_id"] != remote_id for row in members.json()["members"])

    applications = client.get("/admin/faction-applications", headers=admin_headers)
    assert applications.status_code == 200, applications.text
    assert all(row["account_id"] != remote_id for row in applications.json())
    review = client.patch(f"/admin/faction-applications/{application_id}", headers=admin_headers, json={
        "status": "approved",
    })
    assert review.status_code == 404, review.text

    licenses = client.get("/admin/licenses", headers=admin_headers)
    assert licenses.status_code == 200, licenses.text
    assert all(row["account_id"] != remote_id for row in licenses.json())

    audit = client.get("/admin/audit", headers=admin_headers)
    assert audit.status_code == 200, audit.text
    assert all(row["action"] != "remote_only" for row in audit.json())

    with SessionLocal() as db:
        assert db.query(Punishment).filter(
            Punishment.target_account_id == remote_id,
            Punishment.action == "warn",
        ).count() == 0


def test_v24_crime_reports_offenses_and_confiscations_are_server_scoped():
    prefix = "v87-crime-" + uuid4().hex[:10]
    client = TestClient(app, client=(prefix, 50000))
    admin_id, admin_headers = _register(client, f"{prefix}-admin@example.test")
    local_id, local_headers = _register(client, f"{prefix}-local@example.test")
    remote_id, _ = _register(client, f"{prefix}-remote@example.test")
    with SessionLocal() as db:
        db.get(Account, admin_id).role = "administrator"
        db.get(Account, remote_id).server_id = "elite"
        db.commit()

    report = client.post("/v24/crime/reports", headers=local_headers, json={
        "target_id": remote_id, "description": "بلاغ خارج السيرفر يجب رفضه",
    })
    offense = client.post("/v24/crime/offenses", headers=admin_headers, json={
        "target_id": remote_id, "category": "rp", "description": "مخالفة اختبار",
        "fine": 100,
    })
    confiscation = client.post("/v24/crime/confiscate", headers=admin_headers, json={
        "target_id": remote_id, "item_id": "radio", "quantity": 1,
        "reason": "مصادرة اختبار",
    })
    assert report.status_code == 404, report.text
    assert offense.status_code == 404, offense.text
    assert confiscation.status_code == 404, confiscation.text
    court_role = client.post("/v24/court/roles", headers=admin_headers, json={
        "account_id": remote_id, "role": "judge", "license_no": "REMOTE-JUDGE",
    })
    court_case = client.post("/v24/court/cases", headers=admin_headers, json={
        "defendant_id": remote_id, "charge": "cross-server charge",
        "details": "must be rejected across servers",
    })
    assert court_role.status_code == 404, court_role.text
    assert court_case.status_code == 404, court_case.text
    with SessionLocal() as db:
        assert db.execute(text("SELECT COUNT(*) FROM v24_reports WHERE reporter_id=:a"),
            {"a": local_id}).scalar_one() == 0
        assert db.execute(text("SELECT COUNT(*) FROM v24_offenses WHERE account_id=:a"),
            {"a": remote_id}).scalar_one() == 0
        assert db.execute(text("SELECT COUNT(*) FROM v24_confiscations WHERE account_id=:a"),
            {"a": remote_id}).scalar_one() == 0
        assert db.execute(text("SELECT COUNT(*) FROM court_cases WHERE defendant_id=:a"),
            {"a": remote_id}).scalar_one() == 0
        assert db.execute(text("SELECT COUNT(*) FROM v24_court_roles WHERE account_id=:a"),
            {"a": remote_id}).scalar_one() == 0


def test_v25_admin_players_actions_economy_and_reports_are_server_scoped():
    prefix = "v87-v25-" + uuid4().hex[:10]
    client = TestClient(app, client=(prefix, 50000))
    admin_id, admin_headers = _register(client, f"{prefix}-admin@example.test")
    local_id, local_headers = _register(client, f"{prefix}-local@example.test")
    remote_id, _ = _register(client, f"{prefix}-remote@example.test")
    with SessionLocal() as db:
        db.get(Account, admin_id).role = "senior_admin"
        db.get(Account, remote_id).server_id = "elite"
        db.commit()

    players = client.get("/v25/admin/players", headers=admin_headers)
    assert players.status_code == 200, players.text
    assert all(row["id"] != remote_id for row in players.json())
    detail = client.get(f"/v25/admin/players/{remote_id}", headers=admin_headers)
    assert detail.status_code == 404, detail.text
    action = client.post(f"/v25/admin/players/{remote_id}/action", headers=admin_headers, json={
        "action": "warn", "reason": "cross-server moderation must fail",
    })
    assert action.status_code == 404, action.text
    economy = client.post("/v25/admin/economy/adjust", headers=admin_headers, json={
        "target_id": remote_id, "amount": 1000, "reason": "cross-server economy must fail",
    })
    assert economy.status_code == 404, economy.text
    report = client.post("/v25/reports", headers=local_headers, json={
        "target_id": remote_id, "category": "player", "description": "remote target",
    })
    assert report.status_code == 404, report.text
    with SessionLocal() as db:
        assert db.query(Punishment).filter(
            Punishment.target_account_id == remote_id, Punishment.action == "warn"
        ).count() == 0
        assert db.query(Profile).filter(Profile.account_id == remote_id).one().bank == 10000


def test_main_faction_authority_and_guard_discipline_are_server_scoped():
    prefix = "v87-guard-" + uuid4().hex[:10]
    client = TestClient(app, client=(prefix, 50000))
    actor_id, actor_headers = _register(client, f"{prefix}-commander@example.test")
    remote_id, _ = _register(client, f"{prefix}-remote@example.test")
    with SessionLocal() as db:
        db.get(Account, remote_id).server_id = "elite"
        db.add(FactionMembership(account_id=actor_id, faction_id="republican_guard",
                                 rank=14, on_duty=True))
        db.add(FactionMembership(account_id=remote_id, faction_id="republican_guard",
                                 rank=2, on_duty=True))
        db.add(FactionActionLog(account_id=remote_id, faction_id="republican_guard",
                                action_key="remote.secret", details="must not leak"))
        db.commit()

    authorize = client.post("/factions/authorize", headers=actor_headers, json={
        "action_key": "guard.command", "target_account_id": remote_id,
        "details": "cross-server command must fail",
    })
    dismiss = client.post(
        f"/republican-guard/members/{remote_id}/dismiss",
        headers=actor_headers, params={"reason": "cross-server dismissal must fail"},
    )
    permit = client.post("/republican-guard/vehicle-permits", headers=actor_headers, json={
        "account_id": remote_id, "vehicle_class": "light", "duration_hours": 24,
    })
    discipline = client.get(
        f"/republican-guard/discipline/{remote_id}", headers=actor_headers
    )
    action_log = client.get("/factions/actions/log", headers=actor_headers)
    assert authorize.status_code == 404, authorize.text
    assert dismiss.status_code == 404, dismiss.text
    assert permit.status_code == 404, permit.text
    assert discipline.status_code == 404, discipline.text
    assert action_log.status_code == 200, action_log.text
    assert all(row["action_key"] != "remote.secret" for row in action_log.json())
    with SessionLocal() as db:
        assert db.query(FactionMembership).filter(
            FactionMembership.account_id == remote_id,
            FactionMembership.faction_id == "republican_guard",
        ).count() == 1


def test_main_faction_rank_and_property_access_are_server_scoped():
    prefix = "v87-rank-property-" + uuid4().hex[:10]
    client = TestClient(app, client=(prefix, 50000))
    admin_id, admin_headers = _register(client, f"{prefix}-admin@example.test")
    remote_id, _ = _register(client, f"{prefix}-remote@example.test")
    with SessionLocal() as db:
        db.get(Account, admin_id).role = "administrator"
        db.get(Account, remote_id).server_id = "elite"
        db.add(FactionMembership(account_id=remote_id, faction_id="police", rank=2))
        prop = OwnedProperty(owner_account_id=admin_id, property_key=f"{prefix}-home",
                             display_name="Local Home")
        db.add(prop)
        db.flush()
        db.add(PropertyAccess(property_id=prop.id, account_id=remote_id, access_level="guest"))
        db.commit()
        property_id = prop.id

    rank = client.patch("/admin/factions/rank", headers=admin_headers, json={
        "account_id": remote_id, "rank": 3,
    })
    grant = client.post(f"/properties/{property_id}/access", headers=admin_headers, json={
        "account_id": remote_id, "access_level": "guest",
    })
    listing = client.get(f"/properties/{property_id}/access", headers=admin_headers)
    revoke = client.delete(f"/properties/{property_id}/access/{remote_id}", headers=admin_headers)
    assert rank.status_code == 404, rank.text
    assert grant.status_code == 400, grant.text
    assert listing.status_code == 200 and listing.json() == [], listing.text
    assert revoke.status_code == 404, revoke.text
    with SessionLocal() as db:
        assert db.get(FactionMembership, remote_id).rank == 2
        assert db.query(PropertyAccess).filter(
            PropertyAccess.property_id == property_id,
            PropertyAccess.account_id == remote_id,
        ).count() == 1


def test_admin_auction_settlement_only_processes_local_server_listings():
    prefix = "v87-auction-" + uuid4().hex[:10]
    client = TestClient(app, client=(prefix, 50000))
    admin_id, admin_headers = _register(client, f"{prefix}-admin@example.test")
    seller_id, _ = _register(client, f"{prefix}-remote-seller@example.test")
    with SessionLocal() as db:
        db.get(Account, admin_id).role = "owner"
        db.get(Account, seller_id).server_id = "elite"
        prop = OwnedProperty(owner_account_id=seller_id, property_key=f"{prefix}-property",
                             display_name="Remote Auction Home")
        db.add(prop)
        db.flush()
        listing = AuctionListing(seller_id=seller_id, item_type="property",
            item_ref=str(prop.id), title="Remote server property",
            start_price=1000, highest_bid=0, buy_now_price=0,
            ends_at=int(time.time())-60, status="open")
        db.add(listing)
        db.commit()
        listing_id = listing.id

    settled = client.post("/auction/settle-expired", headers=admin_headers)
    assert settled.status_code == 200, settled.text
    assert all(row["listing_id"] != listing_id for row in settled.json()["settled"])
    with SessionLocal() as db:
        assert db.get(AuctionListing, listing_id).status == "open"
