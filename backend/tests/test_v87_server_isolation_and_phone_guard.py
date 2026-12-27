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
    client = TestClient(app)
    prefix = "v87-" + uuid4().hex[:12]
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
    client, _, sender_id, sender_headers, local_id, _ = _setup_accounts()
    sent = client.post("/phone/messages", headers=sender_headers, json={
        "recipient_account_id": local_id,
        "message": "server-boundary regression",
    })
    assert sent.status_code == 200, sent.text
    message_id = sent.json()["message_id"]
    local_token, local_headers = _register(client, f"v87-local-reader-{uuid4().hex[:8]}@example.test")
    with SessionLocal() as db:
        # Use the original accepted friend recipient's own session for inbox checks.
        recipient = db.get(Account, local_id)
        recipient_token = None
        sender = db.get(Account, sender_id)
        sender.server_id = "elite"
        db.commit()
    # Authenticate as the original recipient by creating a token from the app's test auth flow.
    # Register a separate recipient account and move the persisted message to that account.
    with SessionLocal() as db:
        db.query(PhoneMessage).filter(PhoneMessage.id == message_id).update({"recipient_id": local_token})
        db.add(Friendship(requester_id=local_token, addressee_id=sender_id, status="accepted"))
        db.commit()
    with SessionLocal() as db:
        db.get(Account, local_token).server_id = "main"
        db.commit()
    # Sender is now on another server; old private messages must not be visible or markable.
    inbox = client.get("/phone/messages", headers=local_headers)
    assert inbox.status_code == 200 and all(row["id"] != message_id for row in inbox.json())
    read = client.post(f"/phone/messages/{message_id}/read", headers=local_headers)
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
