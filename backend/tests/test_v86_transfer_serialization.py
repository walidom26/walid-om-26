"""Concurrent wallet transfers must serialize before checking balances."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.main import Profile, SessionLocal, V22EconomyAudit, app


def _register(client: TestClient, email: str) -> tuple[int, dict[str, str]]:
    response = client.post("/auth/register", json={
        "email": email,
        "password": "WiseCity-Transfer-Test-2026!",
        "display_name": email.split("@")[0][:24],
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["account_id"], {"Authorization": f"Bearer {payload['access_token']}"}


def test_concurrent_transfers_cannot_spend_the_same_balance_twice():
    client = TestClient(app)
    sender_id, sender_headers = _register(client, "v86-sender@example.test")
    recipient_a_id, _ = _register(client, "v86-recipient-a@example.test")
    recipient_b_id, _ = _register(client, "v86-recipient-b@example.test")

    with SessionLocal() as db:
        sender = db.query(Profile).filter(Profile.account_id == sender_id).one()
        sender.bank = 100
        db.commit()

    def transfer(recipient_id: int, key: str):
        return client.post("/v22/economy/transfer", headers=sender_headers, json={
            "recipient_account_id": recipient_id,
            "amount": 80,
            "from_pocket": "bank",
            "to_pocket": "bank",
            "memo": "Concurrent test transfer",
            "idempotency_key": key,
        })

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(
            lambda args: transfer(*args),
            [(recipient_a_id, "v86-concurrent-key-a"), (recipient_b_id, "v86-concurrent-key-b")],
        ))

    assert sorted(response.status_code for response in responses) == [200, 400], [
        (response.status_code, response.text) for response in responses
    ]
    with SessionLocal() as db:
        sender = db.query(Profile).filter(Profile.account_id == sender_id).one()
        recipient_a = db.query(Profile).filter(Profile.account_id == recipient_a_id).one()
        recipient_b = db.query(Profile).filter(Profile.account_id == recipient_b_id).one()
        successful_recipient = [p for p in (recipient_a, recipient_b) if p.bank == 10080]
        untouched_recipient = [p for p in (recipient_a, recipient_b) if p.bank == 10000]
        assert sender.bank == 20
        assert len(successful_recipient) == 1
        assert len(untouched_recipient) == 1
        transfer_rows = db.query(V22EconomyAudit).filter(
            V22EconomyAudit.kind == "transfer_reference",
            V22EconomyAudit.actor_account_id == sender_id,
        ).all()
        assert len(transfer_rows) == 1

    # Replaying a successful request with the same idempotency key must not move money again.
    successful_index = next(index for index, response in enumerate(responses) if response.status_code == 200)
    recipient_id, key = [(recipient_a_id, "v86-concurrent-key-a"), (recipient_b_id, "v86-concurrent-key-b")][successful_index]
    replay = transfer(recipient_id, key)
    assert replay.status_code == 200, replay.text
    assert replay.json().get("duplicate") is True
    with SessionLocal() as db:
        sender = db.query(Profile).filter(Profile.account_id == sender_id).one()
        assert sender.bank == 20
        assert db.query(V22EconomyAudit).filter(
            V22EconomyAudit.kind == "transfer_reference",
            V22EconomyAudit.actor_account_id == sender_id,
        ).count() == 1
