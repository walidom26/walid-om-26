import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v86_phone_calls.db")
os.environ["JWT_SECRET"] = "test-only-v86-private-phone-call-secret"

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app, SessionLocal, live_world, _AUTH_HITS, _AUTH_LOCK

client = TestClient(app)


def register(email, name):
    # This file exercises call authorization, not the separate per-IP signup limiter.
    # Reset only the test client's registration bucket so multiple isolated accounts
    # can be created in one test process without weakening production rate limits.
    with _AUTH_LOCK:
        _AUTH_HITS.pop(("/auth/register", "testclient"), None)
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["account_id"], {"Authorization": "Bearer " + payload["access_token"]}


def accepted_friends(suffix):
    first_id, first = register(f"v86-a-{suffix}@test.invalid", "V86 caller")
    second_id, second = register(f"v86-b-{suffix}@test.invalid", "V86 recipient")
    requested = client.post("/friends/request", headers=first, json={"account_id": second_id})
    assert requested.status_code == 200, requested.text
    with SessionLocal() as db:
        request_id = db.execute(text("""SELECT id FROM friendships
            WHERE requester_id=:a AND addressee_id=:b"""),
            {"a": first_id, "b": second_id}).scalar_one()
    reviewed = client.patch(f"/friends/{request_id}", headers=second,
                            json={"decision": "accept"})
    assert reviewed.status_code == 200, reviewed.text
    return first_id, first, second_id, second


def test_only_accepted_online_same_server_friend_can_be_invited(monkeypatch):
    first_id, first, second_id, second = accepted_friends("eligible")
    monkeypatch.setattr(live_world, "is_online", lambda account_id: account_id == second_id)
    response = client.post("/v86/phone-calls", headers=first,
                           json={"recipient_account_id": second_id})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "ringing"
    assert payload["direction"] == "outgoing"
    assert payload["peer_account_id"] == second_id
    assert payload["expires_at"] - payload["created_at"] == 45


def test_call_history_includes_the_friend_display_name(monkeypatch):
    first_id, first, second_id, second = accepted_friends("display-name")
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)
    created = client.post("/v86/phone-calls", headers=first,
                          json={"recipient_account_id": second_id})
    assert created.status_code == 200, created.text
    assert created.json()["peer_display_name"] == "V86 recipient"
    history = client.get("/v86/phone-calls", headers=second)
    assert history.status_code == 200, history.text
    assert history.json()["calls"][0]["peer_display_name"] == "V86 caller"


def test_non_friend_and_offline_friend_are_rejected(monkeypatch):
    first_id, first = register("v86-caller-nofriend@test.invalid", "Caller")
    peer_id, _ = register("v86-peer-nofriend@test.invalid", "Not a friend")
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)
    denied = client.post("/v86/phone-calls", headers=first, json={"recipient_account_id": peer_id})
    assert denied.status_code == 403
    _, friend_headers, online_id, _ = accepted_friends("offline")
    monkeypatch.setattr(live_world, "is_online", lambda account_id: False)
    offline = client.post("/v86/phone-calls", headers=friend_headers,
                          json={"recipient_account_id": online_id})
    assert offline.status_code == 409


def test_only_invited_friend_can_accept_and_both_participants_can_end(monkeypatch):
    first_id, first, second_id, second = accepted_friends("lifecycle")
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)
    created = client.post("/v86/phone-calls", headers=first,
                          json={"recipient_account_id": second_id})
    assert created.status_code == 200, created.text
    call_id = created.json()["call_id"]
    caller_accept = client.post(f"/v86/phone-calls/{call_id}/decision", headers=first,
                                json={"decision": "accept"})
    assert caller_accept.status_code == 409
    accepted = client.post(f"/v86/phone-calls/{call_id}/decision", headers=second,
                           json={"decision": "accept"})
    assert accepted.status_code == 200 and accepted.json()["status"] == "accepted"
    ended = client.post(f"/v86/phone-calls/{call_id}/end", headers=first)
    assert ended.status_code == 200 and ended.json()["status"] == "ended"
    calls = client.get("/v86/phone-calls", headers=second)
    assert calls.status_code == 200
    assert calls.json()["calls"][0]["status"] == "ended"


def test_busy_participant_cannot_receive_parallel_call(monkeypatch):
    first_id, first, second_id, _ = accepted_friends("busy-one")
    _, third, fourth_id, _ = accepted_friends("busy-two")
    # First pair call is ringing; trying to ring either participant again is rejected.
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)
    opened = client.post("/v86/phone-calls", headers=first,
                         json={"recipient_account_id": second_id})
    assert opened.status_code == 200
    parallel = client.post("/v86/phone-calls", headers=third,
                           json={"recipient_account_id": fourth_id})
    assert parallel.status_code == 200
    # The first caller cannot start another call while its previous invitation is active.
    _, _other_caller_headers, other_id, other_headers = accepted_friends("busy-third")
    requested = client.post("/friends/request", headers=first,
                            json={"account_id": other_id})
    assert requested.status_code == 200, requested.text
    with SessionLocal() as db:
        request_id = db.execute(text("""SELECT id FROM friendships
            WHERE requester_id=:a AND addressee_id=:b"""),
            {"a": first_id, "b": other_id}).scalar_one()
    reviewed = client.patch(f"/friends/{request_id}", headers=other_headers,
                            json={"decision": "accept"})
    assert reviewed.status_code == 200, reviewed.text
    duplicate = client.post("/v86/phone-calls", headers=first,
                            json={"recipient_account_id": other_id})
    assert duplicate.status_code == 409


def test_call_audio_token_is_denied_until_invitation_is_accepted(monkeypatch):
    _, first, second_id, _ = accepted_friends("token")
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)
    created = client.post("/v86/phone-calls", headers=first,
                          json={"recipient_account_id": second_id})
    assert created.status_code == 200
    call_id = created.json()["call_id"]
    denied = client.post(f"/v86/phone-calls/{call_id}/audio-token", headers=first)
    assert denied.status_code == 409



def test_expired_call_does_not_keep_other_participant_busy(monkeypatch):
    import app.v86_phone_calls as phone_calls

    first_id, first, second_id, second = accepted_friends("stale-ring")
    third_id, third, fourth_id, _ = accepted_friends("stale-ring-other")
    request = client.post("/friends/request", headers=third,
                          json={"account_id": second_id})
    assert request.status_code == 200, request.text
    with SessionLocal() as db:
        request_id = db.execute(text("""SELECT id FROM friendships
            WHERE requester_id=:a AND addressee_id=:b"""),
            {"a": third_id, "b": second_id}).scalar_one()
    accepted = client.patch(f"/friends/{request_id}", headers=second,
                            json={"decision": "accept"})
    assert accepted.status_code == 200, accepted.text

    clock = {"now": int(time.time())}
    monkeypatch.setattr(phone_calls.time, "time", lambda: clock["now"])
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)

    stale = client.post("/v86/phone-calls", headers=first,
                        json={"recipient_account_id": second_id})
    assert stale.status_code == 200, stale.text
    clock["now"] += 46

    # The second participant never queried their call list. A different friend
    # must still be able to call them after the original ring expires.
    replacement = client.post("/v86/phone-calls", headers=third,
                              json={"recipient_account_id": second_id})
    assert replacement.status_code == 200, replacement.text
    assert replacement.json()["status"] == "ringing"



def test_invitation_cannot_be_accepted_after_caller_disconnects(monkeypatch):
    _, first, second_id, second = accepted_friends("caller-disconnect")
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)
    created = client.post("/v86/phone-calls", headers=first,
                          json={"recipient_account_id": second_id})
    assert created.status_code == 200, created.text
    call_id = created.json()["call_id"]

    monkeypatch.setattr(live_world, "is_online", lambda account_id: False)
    answered = client.post(f"/v86/phone-calls/{call_id}/decision", headers=second,
                           json={"decision": "accept"})
    assert answered.status_code == 409
    history = client.get("/v86/phone-calls", headers=second)
    assert history.status_code == 200
    assert history.json()["calls"][0]["status"] == "missed"



def test_friend_on_another_character_server_cannot_be_called(monkeypatch):
    _, caller, peer_id, _ = accepted_friends("cross-server")
    with SessionLocal() as db:
        db.execute(text("UPDATE accounts SET server_id='future-closed' WHERE id=:id"),
                   {"id": peer_id})
        db.commit()
    monkeypatch.setattr(live_world, "is_online", lambda account_id: True)
    response = client.post("/v86/phone-calls", headers=caller,
                           json={"recipient_account_id": peer_id})
    assert response.status_code == 404
