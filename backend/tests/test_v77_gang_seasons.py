"""V77 weekly gang season ranking, timezone and prize-claim tests."""
import os
import tempfile
import time
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v77_gang_seasons.db")
os.environ["JWT_SECRET"] = "test-only-v77-gang-season-secret"

from fastapi.testclient import TestClient
from app.main import app, SessionLocal
import app.main as main_module
from sqlalchemy import text

client = TestClient(app)

def _qualify_gang_founder(account_id: int) -> None:
    """Keep legacy gang-system fixtures aligned with current lawful entry rules."""
    with SessionLocal() as db:
        profile = db.get(main_module.Profile, int(account_id))
        assert profile is not None
        profile.level = max(8, int(profile.level or 1))
        civic = main_module._v100_civic
        card_model = civic["CivicIdentityCard"]
        license_model = civic["CivicLicense"]
        display_name = str(profile.display_name or f"Test {account_id}")
        if db.get(card_model, int(account_id)) is None:
            db.add(card_model(
                account_id=int(account_id),
                card_number=f"WC-TEST-{int(account_id):08d}",
                display_name=display_name[:48],
                signature=display_name[:48],
                issued_at=1_800_000_000,
            ))
        for license_type in ("driving", "weapon"):
            existing = db.query(license_model).filter_by(
                account_id=int(account_id), license_type=license_type
            ).first()
            if existing is None:
                db.add(license_model(
                    account_id=int(account_id), license_type=license_type,
                    issued_at=1_800_000_000, training_session_id=0,
                ))
        db.commit()



def create_gang(suffix):
    response = client.post("/auth/register", json={
        "email": f"v77-{suffix}@test.invalid",
        "password": "StrongPass!123",
        "display_name": f"Gang {suffix}",
    })
    assert response.status_code == 200, response.text
    account_id = int(response.json()["account_id"])
    _qualify_gang_founder(account_id)
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    created = client.post("/v24/gangs", headers=headers, json={
        "name": f"V77 Gang {suffix}", "tag": ("W" + suffix.upper())[:8]
    })
    assert created.status_code == 200, created.text
    entered = client.post("/v73/gangs/hq/enter", headers=headers)
    assert entered.status_code == 200, entered.text
    state = client.get("/v76/gangs/security", headers=headers)
    assert state.status_code == 200, state.text
    return account_id, headers, int(state.json()["gang_id"])


def add_completed_activity(gang_id, account_id, count, influence, cash=500, completed_at=None):
    now = int(time.time())
    completion_base = int(completed_at) if completed_at is not None else now
    with SessionLocal() as db:
        for index in range(count):
            db.execute(text("""INSERT INTO v73_gang_activities
                (gang_id,account_id,activity_key,started_at,completed_at,status,
                 influence_reward,cash_reward,diamond_reward)
                VALUES(:g,:a,'resources',:s,:c,'completed',:i,:cash,1)"""),
                {"g": gang_id, "a": account_id, "s": now - 180,
                 "c": completion_base - index, "i": influence, "cash": cash})
        db.commit()


def test_weekly_season_uses_game_timezone_and_ranks_completed_activities():
    first_id, first_headers, first_gang = create_gang("one")
    second_id, second_headers, second_gang = create_gang("two")
    third_id, third_headers, third_gang = create_gang("three")
    fourth_id, fourth_headers, fourth_gang = create_gang("four")

    add_completed_activity(first_gang, first_id, 2, 110)
    add_completed_activity(second_gang, second_id, 1, 180)
    add_completed_activity(third_gang, third_id, 1, 55)
    add_completed_activity(fourth_gang, fourth_id, 1, 0)

    season = client.get("/v77/gangs/season", headers=first_headers)
    assert season.status_code == 200, season.text
    data = season.json()
    assert data["timezone"] == "game_time_UTC+01:00"
    assert data["ends_at"] - data["starts_at"] == 7 * 24 * 60 * 60
    assert "-W" in data["season_key"]
    assert data["rank"] == 1 and data["points"] == 420
    assert data["completed_activities"] == 2
    assert [row["gang_id"] for row in data["leaderboard"]] == [
        first_gang, second_gang, third_gang, fourth_gang
    ]
    assert [row["place"] for row in data["leaderboard"]] == [1, 2, 3, 4]
    assert data["claimable"] is False and data["claimed"] is False


def test_weekly_prize_claim_is_atomic_ledgered_and_single_use():
    first_id, first_headers, first_gang = create_gang("winner")
    second_id, second_headers, second_gang = create_gang("runner")
    third_id, third_headers, third_gang = create_gang("third")
    fourth_id, fourth_headers, fourth_gang = create_gang("fourth")
    active_season = client.get("/v77/gangs/season", headers=first_headers).json()
    previous_week_end = int(active_season["starts_at"]) - 100
    add_completed_activity(first_gang, first_id, 3, 100, completed_at=previous_week_end)
    add_completed_activity(second_gang, second_id, 2, 100, completed_at=previous_week_end)
    add_completed_activity(third_gang, third_id, 1, 100, completed_at=previous_week_end)
    add_completed_activity(fourth_gang, fourth_id, 1, 0, completed_at=previous_week_end)

    # Ordinary members may view the season but cannot collect leadership-only prizes.
    member = client.post("/auth/register", json={
        "email": "v77-season-ordinary-member@test.invalid",
        "password": "StrongPass!123",
        "display_name": "Season Ordinary Member",
    })
    assert member.status_code == 200, member.text
    member_id = int(member.json()["account_id"])
    member_headers = {"Authorization": "Bearer " + member.json()["access_token"]}
    with SessionLocal() as db:
        db.execute(text("""INSERT INTO v24_gang_members
            (gang_id,account_id,rank,active,joined_at)
            VALUES(:g,:a,'member',1,0)"""),
            {"g": first_gang, "a": member_id})
        db.commit()
    denied_member_claim = client.post("/v77/gangs/season/claim", headers=member_headers)
    assert denied_member_claim.status_code == 403

    claim = client.post("/v77/gangs/season/claim", headers=first_headers)
    assert claim.status_code == 200, claim.text
    assert claim.json()["place"] == 1
    assert claim.json()["season_key"] == active_season["previous_season_key"]
    assert claim.json()["reward"] == {"cash": 10000, "diamonds": 20, "influence": 500}

    with SessionLocal() as db:
        economy = db.execute(text("""SELECT cash,diamonds,influence FROM v73_gang_economy
            WHERE gang_id=:g"""), {"g": first_gang}).mappings().one()
        assert dict(economy) == {"cash": 10000, "diamonds": 20, "influence": 500}
        ledger = db.execute(text("""SELECT COUNT(*) FROM v73_gang_ledger
            WHERE gang_id=:g AND reason LIKE 'weekly_season:%'"""), {"g": first_gang}).scalar_one()
        assert ledger == 3

    duplicate = client.post("/v77/gangs/season/claim", headers=first_headers)
    assert duplicate.status_code == 409
    fourth_place = client.post("/v77/gangs/season/claim", headers=fourth_headers)
    assert fourth_place.status_code == 409
    refreshed = client.get("/v77/gangs/season", headers=first_headers)
    assert refreshed.json()["claimed"] is True
    assert refreshed.json()["claimable"] is False
    assert refreshed.json()["previous_rank"] == 1


def test_season_prize_claim_requires_active_gang_membership():
    outsider = client.post("/auth/register", json={
        "email": "v77-outsider@test.invalid",
        "password": "StrongPass!123",
        "display_name": "Outsider",
    })
    assert outsider.status_code == 200
    headers = {"Authorization": "Bearer " + outsider.json()["access_token"]}
    denied = client.post("/v77/gangs/season/claim", headers=headers)
    assert denied.status_code == 403
