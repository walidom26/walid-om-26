"""Server-isolation and private-phone write-serialization regressions."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.main import Account, PhoneMessage, Profile, SessionLocal, V22EconomyAudit, WalletTransaction, app


def _register(client: TestClient, email: str) -> tuple[int, dict[str, str]]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "WiseCity-ServerGuard-2026!",
        "display_name": email.split("@")[0][:24],
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["account_id"], {"Authorization": f"Bearer {payload['access_token']}"}


def test_cross_server_money_and_phone_writes_are_rejected_and_message_rate_is_atomic():
    client = TestClient(app)
    sender_id, sender_headers = _register(client, "v87-sender@example.test")
    local_recipient_id, _ = _register(client, "v87-local@example.test")
    remote_recipient_id, _ = _register(client, "v87-remote@example.test")

    with SessionLocal() as db:
        remote = db.get(Account, remote_recipient_id)
        assert remote is not None
        remote.server_id = "elite"
        db.commit()

    cross_server_v22 = client.post("/v22/economy/transfer", headers=sender_headers, json={
        "recipient_account_id": remote_recipient_id,
        "amount": 75,
        "from_pocket": "bank",
        "to_pocket": "bank",
        "memo": "must not cross servers",
        "idempotency_key": "v87-cross-server-v22",
    })
    assert cross_server_v22.status_code == 404, cross_server_v22.text

    cross_server_legacy = client.post("/wallet/transfer", headers=sender_headers, json={
        "recipient_email": "v87-remote@example.test",
        "amount": 75,
        "reason": "must not cross servers",
    })
    assert cross_server_legacy.status_code == 404, cross_server_legacy.text

    cross_server_message = client.post("/phone/messages", headers=sender_headers, json={
        "recipient_account_id": remote_recipient_id,
        "message": "this must stay in the sender's server",
    })
    assert cross_server_message.status_code == 404, cross_server_message.text

    blank_message = client.post("/phone/messages", headers=sender_headers, json={
        "recipient_account_id": local_recipient_id,
        "message": "   \n  \t  ",
    })
    assert blank_message.status_code == 400, blank_message.text

    def send_message(text: str):
        return client.post("/phone/messages", headers=sender_headers, json={
            "recipient_account_id": local_recipient_id,
            "message": text,
        })

    with ThreadPoolExecutor(max_workers=2) as pool:
        message_responses = list(pool.map(send_message, ["Hello from A", "Hello from B"]))
    assert sorted(response.status_code for response in message_responses) == [200, 429], [
        (response.status_code, response.text) for response in message_responses
    ]

    with SessionLocal() as db:
        sender = db.query(Profile).filter(Profile.account_id == sender_id).one()
        local_recipient = db.query(Profile).filter(Profile.account_id == local_recipient_id).one()
        remote_recipient = db.query(Profile).filter(Profile.account_id == remote_recipient_id).one()
        assert sender.bank == 10000
        assert local_recipient.bank == 10000
        assert remote_recipient.bank == 10000
        assert db.query(V22EconomyAudit).filter(
            V22EconomyAudit.kind == "transfer_reference",
            V22EconomyAudit.actor_account_id == sender_id,
        ).count() == 0
        assert db.query(WalletTransaction).filter(WalletTransaction.account_id == sender_id).count() == 0
        assert db.query(PhoneMessage).filter(PhoneMessage.sender_id == sender_id).count() == 1
        saved = db.query(PhoneMessage).filter(PhoneMessage.sender_id == sender_id).one()
        assert saved.body in {"Hello from A", "Hello from B"}
