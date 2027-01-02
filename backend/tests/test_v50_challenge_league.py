"""V50 City Challenge League registration tests.

Run: PYTHONPATH=backend python -m pytest backend/tests/test_v50_challenge_league.py -q
"""
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
import pytest
from datetime import datetime

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v50_challenges.db")
os.environ["JWT_SECRET"] = "test-only-v50-challenge-secret-not-for-production"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, Account, Profile, WalletTransaction, V22EconomyAudit, SessionLocal, live_world
from app.v50_challenge_league import ChallengeEvent, ChallengeRegistration, ChallengeServerState
from app.v50_challenge_runs import ChallengeRun

client = TestClient(app)

import app.v50_challenge_league as league_module
from app.v56_weekly_race_schedule import GAME_TIMEZONE, ENTRY_FEE_CASH


def open_race_registration(monkeypatch):
    race_open = datetime(2026, 12, 15, 19, 50, tzinfo=GAME_TIMEZONE).timestamp()
    monkeypatch.setattr(league_module, 'time', SimpleNamespace(time=lambda: race_open))


def give_race_cash(email: str, amount: int = 100_000):
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == email))
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        profile.cash = amount
        db.commit()

def set_server_pose(email: str, x: float, z: float, y: float = 0.15):
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == email))
        assert account is not None
        fake_socket = live_world.by_account.get(account.id, ('', None))[1] or object()
        room = 'test-challenge-room'
        live_world.by_account[account.id] = (room, fake_socket)
        live_world.rooms.setdefault(room, {})[account.id] = {
            'ws': fake_socket,
            'state': {'x': x, 'y': y, 'z': z, 'heading': 0.0},
        }
        live_world.last_pose[account.id] = (x, y, z, __import__('time').monotonic(), 1)


def register(email: str, name: str):
    response = client.post("/auth/register", json={
        "email": email, "password": "StrongPass!123", "display_name": name
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_challenge_registration_lifecycle_and_persistence(monkeypatch):
    open_race_registration(monkeypatch)
    headers = register("league-player@test.invalid", "LeaguePlayer")
    give_race_cash("league-player@test.invalid")
    catalog = client.get("/v50/challenges", headers=headers)
    assert catalog.status_code == 200
    events = catalog.json()["events"]
    assert len(events) == 6
    assert {event["id"] for event in events} == {
        "city_sprint", "desert_drift", "precision_park",
        "rooftop_parkour", "team_relay", "stunt_arena"
    }

    joined = client.post("/v50/challenges/city_sprint/join", headers=headers)
    assert joined.status_code == 200, joined.text
    assert joined.json()["status"] == "registered"
    assert joined.json()["entry_fee"] == ENTRY_FEE_CASH
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-player@test.invalid"))
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        debit = db.scalar(select(WalletTransaction).where(WalletTransaction.account_id == account.id, WalletTransaction.kind == "race_entry"))
        assert profile.cash == 100_000 - ENTRY_FEE_CASH
        assert debit is not None and debit.amount == -ENTRY_FEE_CASH
    assert client.post("/v50/challenges/city_sprint/join", headers=headers).status_code == 409

    mine = client.get("/v50/challenges/me", headers=headers)
    assert mine.status_code == 200
    assert len(mine.json()["registrations"]) == 1
    assert mine.json()["registrations"][0]["status"] == "registered"

    left = client.post("/v50/challenges/city_sprint/leave", headers=headers)
    assert left.status_code == 200
    assert left.json()["refund"] == ENTRY_FEE_CASH
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-player@test.invalid"))
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        refund = db.scalar(select(WalletTransaction).where(WalletTransaction.account_id == account.id, WalletTransaction.kind == "race_refund"))
        assert profile.cash == 100_000
        assert refund is not None and refund.amount == ENTRY_FEE_CASH
    assert client.post("/v50/challenges/city_sprint/leave", headers=headers).status_code == 409

    # A cancelled player can register again without creating duplicate rows.
    rejoined = client.post("/v50/challenges/city_sprint/join", headers=headers)
    assert rejoined.status_code == 200
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-player@test.invalid"))
        rows = db.scalars(select(ChallengeRegistration).where(
            ChallengeRegistration.account_id == account.id,
            ChallengeRegistration.event_id == "city_sprint"
        )).all()
        state = db.get(ChallengeServerState, (account.server_id, "city_sprint"))
        assert len(rows) == 1
        assert rows[0].status == "registered"
        assert state.registered_count == 1

    race_started = datetime(2026, 12, 15, 20, 1, tzinfo=GAME_TIMEZONE).timestamp()
    monkeypatch.setattr(league_module, "time", SimpleNamespace(time=lambda: race_started))
    assert client.post("/v50/challenges/city_sprint/leave", headers=headers).status_code == 409
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-player@test.invalid"))
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        assert profile.cash == 100_000 - ENTRY_FEE_CASH


def test_city_sprint_requires_registration_window_and_sufficient_cash(monkeypatch):
    open_race_registration(monkeypatch)
    with SessionLocal() as db:
        state_before = db.get(ChallengeServerState, ("main", "city_sprint"))
        registered_before = state_before.registered_count if state_before else 0
    headers = register("league-poor@test.invalid", "PoorRunner")
    denied = client.post("/v50/challenges/city_sprint/join", headers=headers)
    assert denied.status_code == 409
    assert "30,000" in denied.text
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-poor@test.invalid"))
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        state = db.get(ChallengeServerState, (account.server_id, "city_sprint"))
        assert profile.cash == 2500
        assert state.registered_count == registered_before
        assert db.scalar(select(WalletTransaction).where(
            WalletTransaction.account_id == account.id,
            WalletTransaction.kind == "race_entry",
        )) is None

    closed_time = datetime(2026, 12, 20, 19, 50, tzinfo=GAME_TIMEZONE).timestamp()
    monkeypatch.setattr(league_module, "time", SimpleNamespace(time=lambda: closed_time))
    give_race_cash("league-poor@test.invalid", 100_000)
    closed = client.post("/v50/challenges/city_sprint/join", headers=headers)
    assert closed.status_code == 409
    assert "15 دقيقة" in closed.text


def test_challenge_admin_toggle_and_capacity(monkeypatch):
    open_race_registration(monkeypatch)
    player = register("league-player2@test.invalid", "LeaguePlayer2")
    closed = client.post("/v50/challenges/unknown_event/join", headers=player)
    assert closed.status_code == 404

    give_race_cash("league-player2@test.invalid")
    # Admin access is deliberately required to open/close the event.
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-player2@test.invalid"))
        account.role = "owner"
        db.commit()
    admin = player
    response = client.patch("/v50/admin/challenges/city_sprint/active?active=false", headers=admin)
    assert response.status_code == 200, response.text
    assert client.post("/v50/challenges/city_sprint/join", headers=player).status_code == 409
    response = client.patch("/v50/admin/challenges/city_sprint/active?active=true", headers=admin)
    assert response.status_code == 200
    assert client.post("/v50/challenges/city_sprint/join", headers=player).status_code == 200
    response = client.patch("/v50/admin/challenges/city_sprint/active?active=false", headers=admin)
    assert response.status_code == 200
    assert client.post("/v50/challenges/city_sprint/start", headers=player).status_code == 409
    response = client.patch("/v50/admin/challenges/city_sprint/active?active=true", headers=admin)
    assert response.status_code == 200


if __name__ == "__main__":
    test_challenge_registration_lifecycle_and_persistence()
    test_challenge_admin_toggle_and_capacity()
    print("V50_CHALLENGE_LEAGUE_TESTS_PASSED")


def test_challenge_run_requires_registration_and_validates_checkpoints(monkeypatch):
    import app.v50_challenge_runs as runs_module

    open_race_registration(monkeypatch)
    headers = register("league-runner@test.invalid", "Runner")
    give_race_cash("league-runner@test.invalid")
    assert client.post("/v50/challenges/city_sprint/start", headers=headers).status_code == 403
    assert client.post("/v50/challenges/city_sprint/join", headers=headers).status_code == 200

    clock = {"now": 1_796_410_800}
    monkeypatch.setattr(runs_module.time, "time", lambda: clock["now"])
    started = client.post("/v50/challenges/city_sprint/start", headers=headers)
    assert started.status_code == 200, started.text
    run_id = started.json()["run_id"]
    assert client.post("/v50/challenges/city_sprint/start", headers=headers).status_code == 409

    # Order, minimum spacing, and actual server-observed course position are required.
    assert client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                       json={"checkpoint_index": 2}, headers=headers).status_code == 409
    clock["now"] += 15
    assert client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                       json={"checkpoint_index": 1}, headers=headers).status_code == 409
    set_server_pose("league-runner@test.invalid", 0, -48)
    assert client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                       json={"checkpoint_index": 1}, headers=headers).status_code == 200
    # Let the checkpoint spacing window elapse so this specifically tests stale-session rejection.
    clock["now"] += 1
    # A cached pose from a disconnected session must not advance the next gate.
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-runner@test.invalid"))
        session = live_world.by_account.pop(account.id)
        live_world.rooms.get(session[0], {}).pop(account.id, None)
    assert client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                       json={"checkpoint_index": 2}, headers=headers).status_code == 409

    course = [(0, -48), (48, -48), (72, 0), (48, 48), (0, 72)]
    for checkpoint, (x, z) in enumerate(course[1:], start=2):
        clock["now"] += 12
        set_server_pose("league-runner@test.invalid", x, z)
        response = client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                               json={"checkpoint_index":checkpoint}, headers=headers)
        assert response.status_code == 200, response.text

    assert response.json()["status"] == "provisional"
    assert response.json()["elapsed_ms"] == 64_000
    assert response.json()["reward"] == 0
    assert response.json()["xp_awarded"] == 0
    assert response.json()["prize_status"] == "admin_review"
    # A replayed final checkpoint cannot complete or pay the same run twice.
    duplicate_finish = client.post(
        f"/v50/challenges/runs/{run_id}/checkpoint",
        json={"checkpoint_index": 5}, headers=headers,
    )
    assert duplicate_finish.status_code == 409
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-runner@test.invalid"))
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        assert profile.cash == 100_000 - ENTRY_FEE_CASH
        assert profile.xp == 0
        prize_rows = db.scalars(select(V22EconomyAudit).where(
            V22EconomyAudit.account_id == account.id,
            V22EconomyAudit.kind == "challenge_prize",
        )).all()
        assert len(prize_rows) == 0
    board = client.get("/v50/challenges/city_sprint/leaderboard", headers=headers)
    assert board.status_code == 200
    assert board.json()["results"][0]["player"] == "Runner"
    assert "الجمعة" in board.json()["notice"]


def test_challenge_run_is_private_and_too_fast_attempt_is_invalid(monkeypatch):
    import app.v50_challenge_runs as runs_module

    player = register("league-runner2@test.invalid", "RunnerTwo")
    other = register("league-runner3@test.invalid", "Other")
    client.post("/v50/challenges/desert_drift/join", headers=player)
    clock = {"now": 20_000}
    monkeypatch.setattr(runs_module.time, "time", lambda: clock["now"])
    started = client.post("/v50/challenges/desert_drift/start", headers=player)
    run_id = started.json()["run_id"]
    assert client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                       json={"checkpoint_index": 1}, headers=other).status_code == 403
    course = [(335, 270), (424, 218), (470, 300), (393, 354), (350, 325)]
    for checkpoint, (x, z) in enumerate(course, start=1):
        clock["now"] += 3
        set_server_pose("league-runner2@test.invalid", x, z)
        response = client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                               json={"checkpoint_index": checkpoint}, headers=player)
    assert response.status_code == 422
    assert client.get("/v50/challenges/desert_drift/leaderboard", headers=player).json()["results"] == []


def test_abandoned_challenge_run_expires_and_can_restart(monkeypatch):
    import app.v50_challenge_runs as runs_module

    headers = register("league-expiry@test.invalid", "ExpiryRunner")
    assert client.post("/v50/challenges/desert_drift/join", headers=headers).status_code == 200
    clock = {"now": 30_000}
    monkeypatch.setattr(runs_module.time, "time", lambda: clock["now"])

    first = client.post("/v50/challenges/desert_drift/start", headers=headers)
    assert first.status_code == 200
    first_id = first.json()["run_id"]
    assert client.post("/v50/challenges/desert_drift/start", headers=headers).status_code == 409

    clock["now"] += 601
    second = client.post("/v50/challenges/desert_drift/start", headers=headers)
    assert second.status_code == 200, second.text
    second_id = second.json()["run_id"]
    with SessionLocal() as db:
        assert db.get(ChallengeRun, first_id).status == "expired"
        assert db.get(ChallengeRun, second_id).status == "running"

    clock["now"] += 601
    expired = client.post(f"/v50/challenges/runs/{second_id}/checkpoint",
                          json={"checkpoint_index": 1}, headers=headers)
    assert expired.status_code == 410
    with SessionLocal() as db:
        assert db.get(ChallengeRun, second_id).status == "expired"


def test_cancelling_registration_invalidates_active_run(monkeypatch):
    import app.v50_challenge_runs as runs_module

    headers = register("league-cancel-run@test.invalid", "CancelRunner")
    assert client.post("/v50/challenges/desert_drift/join", headers=headers).status_code == 200
    clock = {"now": 40_000}
    monkeypatch.setattr(runs_module.time, "time", lambda: clock["now"])
    started = client.post("/v50/challenges/desert_drift/start", headers=headers)
    assert started.status_code == 200
    run_id = started.json()["run_id"]
    assert client.post("/v50/challenges/desert_drift/leave", headers=headers).status_code == 200
    clock["now"] += 3
    rejected = client.post(f"/v50/challenges/runs/{run_id}/checkpoint",
                           json={"checkpoint_index": 1}, headers=headers)
    assert rejected.status_code == 403
    with SessionLocal() as db:
        assert db.get(ChallengeRun, run_id).status == "invalid"


def test_challenge_prizes_stop_after_three_paid_runs_per_utc_day(monkeypatch):
    import app.v50_challenge_runs as runs_module

    headers = register("league-prize-cap@test.invalid", "PrizeCap")
    assert client.post("/v50/challenges/desert_drift/join", headers=headers).status_code == 200
    clock = {"now": 50_000}
    monkeypatch.setattr(runs_module.time, "time", lambda: clock["now"])
    course = [(335, 270), (424, 218), (470, 300), (393, 354), (350, 325)]
    rewards = []
    for attempt in range(4):
        started = client.post("/v50/challenges/desert_drift/start", headers=headers)
        assert started.status_code == 200, started.text
        run_id = started.json()["run_id"]
        for checkpoint, (x, z) in enumerate(course, start=1):
            clock["now"] += 12
            set_server_pose("league-prize-cap@test.invalid", x, z)
            response = client.post(
                f"/v50/challenges/runs/{run_id}/checkpoint",
                json={"checkpoint_index": checkpoint}, headers=headers,
            )
            assert response.status_code == 200, response.text
        rewards.append(response.json()["reward"])
        assert response.json()["prize_status"] == ("paid" if attempt < 3 else "daily_limit")
    assert rewards == [220, 220, 220, 0]
    with SessionLocal() as db:
        account = db.scalar(select(Account).where(Account.email == "league-prize-cap@test.invalid"))
        profile = db.scalar(select(Profile).where(Profile.account_id == account.id))
        assert profile.cash == 3160
        prize_rows = db.scalars(select(V22EconomyAudit).where(
            V22EconomyAudit.account_id == account.id,
            V22EconomyAudit.kind == "challenge_prize",
        )).all()
        assert len(prize_rows) == 3


def test_challenge_catalog_capacity_controls_and_leaderboards_are_server_scoped():
    local = register("league-local-isolation@test.invalid", "LocalLeague")
    remote = register("league-remote-isolation@test.invalid", "RemoteLeague")
    with SessionLocal() as db:
        local_account = db.scalar(select(Account).where(Account.email == "league-local-isolation@test.invalid"))
        local_account.server_id = "league-isolation-local"
        remote_account = db.scalar(select(Account).where(Account.email == "league-remote-isolation@test.invalid"))
        remote_account.server_id = "league-isolation-remote"
        remote_account.role = "owner"
        db.commit()

    local_catalog = client.get("/v50/challenges", headers=local)
    remote_catalog = client.get("/v50/challenges", headers=remote)
    assert local_catalog.status_code == 200 and remote_catalog.status_code == 200
    local_event = next(row for row in local_catalog.json()["events"] if row["id"] == "desert_drift")
    remote_event = next(row for row in remote_catalog.json()["events"] if row["id"] == "desert_drift")
    assert local_event["registered"] == 0 and remote_event["registered"] == 0

    closed_remote = client.patch(
        "/v50/admin/challenges/desert_drift/active?active=false", headers=remote
    )
    assert closed_remote.status_code == 200, closed_remote.text
    remote_catalog = client.get("/v50/challenges", headers=remote)
    local_catalog = client.get("/v50/challenges", headers=local)
    assert next(x for x in remote_catalog.json()["events"] if x["id"] == "desert_drift")["active"] is False
    assert next(x for x in local_catalog.json()["events"] if x["id"] == "desert_drift")["active"] is True
    assert client.post("/v50/challenges/desert_drift/join", headers=remote).status_code == 409
    assert client.post("/v50/challenges/desert_drift/join", headers=local).status_code == 200

    with SessionLocal() as db:
        db.add(ChallengeRun(account_id=remote_account.id, event_id="desert_drift",
                            player_name="RemoteLeague", status="completed",
                            started_at=100, finished_at=200, elapsed_ms=100000))
        db.commit()
    local_board = client.get("/v50/challenges/desert_drift/leaderboard", headers=local)
    remote_board = client.get("/v50/challenges/desert_drift/leaderboard", headers=remote)
    assert local_board.status_code == 200 and local_board.json()["results"] == []
    assert remote_board.status_code == 200 and remote_board.json()["results"][0]["player"] == "RemoteLeague"
