"""End-to-end API lifecycle smoke test for all four faction recruitment paths.

Run from the repository root:
    python backend/tests/faction_recruitment_v65_test.py

This validates server workflow and signed LiveKit room-token issuance. It does not
pretend to validate actual microphone/media transport; that needs the native Godot
LiveKit client and a reachable LiveKit deployment.
"""
import os
import tempfile
import uuid
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "faction_recruitment.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-faction-secret-000000000000000000"
os.environ["LIVEKIT_PUBLIC_URL"] = "ws://127.0.0.1:7880"
os.environ["LIVEKIT_API_KEY"] = "test_livekit_key"
os.environ["LIVEKIT_API_SECRET"] = "test_livekit_secret_000000000000000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from app.main import app, SessionLocal, Account, FactionMembership, Profile, live_world, hash_password, make_token
from app.faction_recruitment_v65 import FACTIONS, TOURS

client = TestClient(app)


def register(label: str):
    email = f"{label}-{uuid.uuid4().hex[:10]}@test.invalid"
    with SessionLocal() as db:
        account = Account(email=email, password_hash=hash_password("RecruitmentTest!123"))
        db.add(account)
        db.flush()
        db.add(Profile(account_id=account.id, display_name=label[:24]))
        db.commit()
        account_id = int(account.id)
    return account_id, make_token(account_id)


def set_position(account_id: int, position: dict):
    room = f"faction-test-{account_id}"
    ws = object()
    live_world.by_account[account_id] = (room, ws)
    live_world.rooms.setdefault(room, {})[account_id] = {
        "ws": ws, "state": {"x": position["x"], "y": position["y"], "z": position["z"]}
    }


def auth(token: str):
    return {"Authorization": "Bearer " + token}


def run_faction_lifecycle(faction_id: str):
    candidate_id, candidate_token = register("Candidate")
    leader_id, leader_token = register("Leader")
    interviewer_id, interviewer_token = leader_id, leader_token
    outsider_id, outsider_token = register("Junior")
    high_rank_id, high_rank_token = register("Senior")
    deputy_id, deputy_token = register("Deputy")

    with SessionLocal() as db:
        db.add(FactionMembership(account_id=leader_id, faction_id=faction_id, rank=14, on_duty=True))
            db.add(FactionMembership(account_id=outsider_id, faction_id=faction_id, rank=11, on_duty=True))
        db.add(FactionMembership(account_id=high_rank_id, faction_id=faction_id, rank=15, on_duty=True))
        db.add(FactionMembership(account_id=deputy_id, faction_id=faction_id, rank=13, on_duty=True))
        db.commit()

    reception_id = "reception" if faction_id in ("police", "ems") else "gate"
    set_position(candidate_id, TOURS[faction_id][reception_id])
    other_faction = next(item for item in sorted(FACTIONS) if item != faction_id)
    wrong_hq = client.post("/factions/recruitment/sign", headers=auth(candidate_token),
                           json={"faction_id": other_faction})
    assert wrong_hq.status_code == 409, "a player cannot sign another faction's application from this HQ"
    signed = client.post("/factions/recruitment/sign", headers=auth(candidate_token),
                         json={"faction_id": faction_id})
    assert signed.status_code == 200, signed.text
    recruitment_id = int(signed.json()["id"])
    assert signed.json()["status"] == "ready_for_interview"

    interview_point = TOURS[faction_id].get("interview",
        TOURS[faction_id].get("operations", TOURS[faction_id][reception_id]))
    set_position(candidate_id, interview_point)
    set_position(leader_id, interview_point)
    started = client.post("/factions/recruitment/interview/start",
        headers=auth(leader_token), json={"recruitment_id": recruitment_id})
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "interviewing"

    candidate_voice = client.post("/factions/recruitment/voice-token",
        headers=auth(candidate_token), json={"recruitment_id": recruitment_id})
    interviewer_voice = client.post("/factions/recruitment/voice-token",
        headers=auth(leader_token), json={"recruitment_id": recruitment_id})
    assert candidate_voice.status_code == 200, candidate_voice.text
    assert interviewer_voice.status_code == 200, interviewer_voice.text
    assert candidate_voice.json()["room"] == interviewer_voice.json()["room"]
    assert candidate_voice.json()["recruitment_id"] == recruitment_id
    assert interviewer_voice.json()["recruitment_id"] == recruitment_id

    # Avoid a wall-clock sleep in this test; both distinct participants already requested room tokens.
    with SessionLocal() as db:
        db.execute(text("UPDATE v65_faction_recruitment SET voice_token_issued_at = voice_token_issued_at - 30 WHERE id = :id"),
                   {"id": recruitment_id})
        db.commit()

    denied_interview = client.post("/factions/recruitment/interview/start",
        headers=auth(outsider_token), json={"recruitment_id": recruitment_id})
    assert denied_interview.status_code == 403, "ordinary members cannot interview"

    passed = client.post("/factions/recruitment/interview/result",
        headers=auth(leader_token),
        json={"recruitment_id": recruitment_id, "passed": True, "note": "مقابلة صوتية ناجحة"})
    assert passed.status_code == 200, passed.text
    assert passed.json()["status"] == "joined"
    assert passed.json()["rank"] == 1
    assert "faction.radio" in accepted.json()["permissions"] or "rank_1_tasks" in accepted.json()["permissions"]

    with SessionLocal() as db:
        membership = db.get(FactionMembership, candidate_id)
        profile = db.scalar(select(Profile).where(Profile.account_id == candidate_id))
        assert membership and membership.faction_id == faction_id and membership.rank == 1
        assert profile and profile.faction == faction_id

    for account_id in (candidate_id, leader_id, outsider_id, high_rank_id, deputy_id):
        session = live_world.by_account.pop(account_id, None)
        if session:
            room, _ws = session
            live_world.rooms.get(room, {}).pop(account_id, None)
    print(f"PASS: {faction_id} citizen -> direct voice interview -> leader decision -> rank 1")


assert FACTIONS == {"police", "ems", "army", "republican_guard"}
for faction in sorted(FACTIONS):
    run_faction_lifecycle(faction)

print("PASS: all four faction recruitment lifecycles")
