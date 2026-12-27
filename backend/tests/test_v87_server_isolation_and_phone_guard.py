"""Server-isolation and private-phone write-serialization regressions."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import Account, Friendship, PhoneMessage, Profile, SessionLocal, V22EconomyAudit, WalletTransaction, app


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
        "message": "   \\n  \\t  ",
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
        AdminAudit, FactionApplication, FactionMembership, PlayerLicense, Punishment,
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
