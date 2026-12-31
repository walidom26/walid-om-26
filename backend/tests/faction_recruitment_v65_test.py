"""Server-authoritative staged recruitment lifecycle for all four factions."""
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
from sqlalchemy import select
from app.main import app, SessionLocal, Account, FactionMembership, FactionActionLog, FactionApplication, Profile, live_world, hash_password, make_token, _v100_civic
from app.faction_recruitment_v65 import FACTIONS, TOURS, AUTHORITY_RANKS

client = TestClient(app)


def register(label: str, level: int = 11):
    email = f"{label}-{uuid.uuid4().hex[:10]}@test.invalid"
    with SessionLocal() as db:
        account = Account(email=email, password_hash=hash_password("RecruitmentTest!123"))
        db.add(account)
        db.flush()
        db.add(Profile(account_id=account.id, display_name=label[:24], level=level))
        db.flush()
        account_id = int(account.id)
        identity_model = _v100_civic["CivicIdentityCard"]
        license_model = _v100_civic["CivicLicense"]
        now = 1_800_000_000
        db.add(identity_model(account_id=account_id, card_number=f"WC-TEST-{account_id:08d}",
            display_name=label[:24], signature=label[:24], issued_at=now))
        db.add(license_model(account_id=account_id, license_type="driving", issued_at=now, training_session_id=0))
        db.add(license_model(account_id=account_id, license_type="weapon", issued_at=now, training_session_id=0))
        db.commit()
        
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
    waiting_id, waiting_token = register("Waiting")
    low_level_id, low_level_token = register("LowLevel", level=9)
    level_ten_id, level_ten_token = register("LevelTen", level=10)
    leader_id, leader_token = register("Leader")
    outsider_id, outsider_token = register("Junior")
    high_rank_id, high_rank_token = register("TooSenior")
    deputy_id, deputy_token = register("Deputy")

    with SessionLocal() as db:
        # Database ranks are one-based: public ranks 10–13 are stored as 11–14.
        db.add(FactionMembership(account_id=leader_id, faction_id=faction_id, rank=14, on_duty=True))
        db.add(FactionMembership(account_id=outsider_id, faction_id=faction_id, rank=2, on_duty=True))
        db.add(FactionMembership(account_id=high_rank_id, faction_id=faction_id, rank=15, on_duty=True))
        db.add(FactionMembership(account_id=deputy_id, faction_id=faction_id, rank=11, on_duty=True))
        db.commit()

    reception_id = "reception" if faction_id in ("police", "ems") else "gate"
    entrance = TOURS[faction_id][reception_id]
    set_position(candidate_id, entrance)
    set_position(waiting_id, entrance)
    set_position(low_level_id, entrance)
    blocked_level = client.post("/factions/recruitment/sign", headers=auth(low_level_token),
        json={"faction_id": faction_id, "contract_accepted": True})
    assert blocked_level.status_code == 403, "level 9 must not apply; required level is at least 10"
    set_position(level_ten_id, entrance)
    level_ten_signed = client.post("/factions/recruitment/sign", headers=auth(level_ten_token),
        json={"faction_id": faction_id, "contract_accepted": True})
    assert level_ten_signed.status_code == 200, f"level 10 must be accepted with all civic documents: {level_ten_signed.text}"
    level_eleven_id, level_eleven_token = register("LevelEleven", level=11)
    set_position(level_eleven_id, entrance)
    level_eleven_signed = client.post("/factions/recruitment/sign", headers=auth(level_eleven_token),
        json={"faction_id": faction_id, "contract_accepted": True})
    assert level_eleven_signed.status_code == 200, f"level 11 must be eligible for {faction_id}: {level_eleven_signed.text}"
    assert level_eleven_signed.json()["status"] == "trainee"

    missing_contract = client.post("/factions/recruitment/sign", headers=auth(candidate_token),
        json={"faction_id": faction_id})
    assert missing_contract.status_code == 422, "the applicant must explicitly accept the contract"

    other_faction = next(item for item in sorted(FACTIONS) if item != faction_id)
    wrong_hq = client.post("/factions/recruitment/sign", headers=auth(candidate_token),
        json={"faction_id": other_faction, "contract_accepted": True})
    assert wrong_hq.status_code == 409, "a player cannot sign another faction's application from this HQ"

    signed = client.post("/factions/recruitment/sign", headers=auth(candidate_token),
        json={"faction_id": faction_id, "contract_accepted": True})
    assert signed.status_code == 200, signed.text
    recruitment_id = int(signed.json()["id"])
    assert signed.json()["status"] == "trainee"
    assert signed.json()["uniform"]["rank"] == 0
    waiting_signed = client.post("/factions/recruitment/sign", headers=auth(waiting_token),
        json={"faction_id": faction_id, "contract_accepted": True})
    assert waiting_signed.status_code == 200, waiting_signed.text
    waiting_recruitment_id = int(waiting_signed.json()["id"])
    with SessionLocal() as db:
        assert db.get(FactionMembership, candidate_id) is None, "a trainee is not yet a faction member"

    orientation = client.post("/factions/recruitment/training/complete", headers=auth(candidate_token),
        json={"task_id": "hq_orientation"})
    assert orientation.status_code == 200, orientation.text
    assert orientation.json()["training_points"] == 50
    duplicate = client.post("/factions/recruitment/training/complete", headers=auth(candidate_token),
        json={"task_id": "hq_orientation"})
    assert duplicate.status_code == 409, "training points cannot be farmed by repeating a task"
    waiting_orientation = client.post("/factions/recruitment/training/complete", headers=auth(waiting_token),
        json={"task_id": "hq_orientation"})
    assert waiting_orientation.status_code == 200, waiting_orientation.text

    interview_point = TOURS[faction_id].get("interview",
        TOURS[faction_id].get("operations", entrance))
    set_position(candidate_id, interview_point)
    set_position(waiting_id, interview_point)
    set_position(leader_id, interview_point)
    set_position(deputy_id, interview_point)
    basic_training = client.post("/factions/recruitment/training/complete", headers=auth(candidate_token),
        json={"task_id": "basic_training"})
    assert basic_training.status_code == 200, basic_training.text
    assert basic_training.json()["status"] == "trainee_ready"
    assert basic_training.json()["training_points"] == 100
    assert basic_training.json()["uniform"]["name"].endswith("متدرب جاهز")
    waiting_basic = client.post("/factions/recruitment/training/complete", headers=auth(waiting_token),
        json={"task_id": "basic_training"})
    assert waiting_basic.status_code == 200 and waiting_basic.json()["status"] == "trainee_ready"
    waiting_before_turn = client.post("/factions/recruitment/interview/start",
        headers=auth(deputy_token), json={"recruitment_id": waiting_recruitment_id})
    assert waiting_before_turn.status_code == 409, "an online earlier applicant must receive the first interview turn"

    started = client.post("/factions/recruitment/interview/start",
        headers=auth(leader_token), json={"recruitment_id": recruitment_id})
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "interviewing"
    waiting_turn = client.post("/factions/recruitment/interview/start",
        headers=auth(deputy_token), json={"recruitment_id": waiting_recruitment_id})
    assert waiting_turn.status_code == 409, "only one faction interview can run at a time"

    denied_interview = client.post("/factions/recruitment/interview/start",
        headers=auth(outsider_token), json={"recruitment_id": recruitment_id})
    assert denied_interview.status_code == 403, "ordinary members cannot conduct faction interviews"
    denied_senior = client.post("/factions/recruitment/interview/start",
        headers=auth(high_rank_token), json={"recruitment_id": recruitment_id})
    assert denied_senior.status_code == 403, "public rank 14 is outside leadership authority"

    passed = client.post("/factions/recruitment/interview/result",
        headers=auth(leader_token), json={"recruitment_id": recruitment_id, "passed": True})
    assert passed.status_code == 200, passed.text
    assert passed.json()["status"] == "invite_pending"
    assert passed.json()["invite_sent"] is True
    invite_id = int(passed.json()["invite"]["id"])
    stolen_invite = client.post("/factions/recruitment/invite/respond", headers=auth(waiting_token),
        json={"invite_id": invite_id, "accepted": True})
    assert stolen_invite.status_code == 404, "only the invited applicant may accept the invite"
    next_turn = client.post("/factions/recruitment/interview/start",
        headers=auth(deputy_token), json={"recruitment_id": waiting_recruitment_id})
    assert next_turn.status_code == 200, "the next trainee may interview after the active interview ends"
    with SessionLocal() as db:
        assert db.get(FactionMembership, candidate_id) is None, "passing the interview sends an invite but does not auto-join"

    applicant_status = client.get("/factions/recruitment/me", headers=auth(candidate_token))
    assert applicant_status.status_code == 200
    assert applicant_status.json()["application"]["status"] == "invite_pending"

    accepted = client.post("/factions/recruitment/invite/respond", headers=auth(candidate_token),
        json={"invite_id": invite_id, "accepted": True})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "joined"
    assert accepted.json()["rank"] == 0
    assert accepted.json()["uniform"]["rank"] == 0
    assert "faction.radio" in accepted.json()["permissions"]
    access = client.get("/factions/my-access", headers=auth(candidate_token))
    assert access.status_code == 200 and access.json()["rank"] == 0
    capabilities = client.get("/factions/capabilities", headers=auth(candidate_token))
    assert capabilities.status_code == 200 and capabilities.json()["rank"] == 0

    with SessionLocal() as db:
        membership = db.get(FactionMembership, candidate_id)
        profile = db.scalar(select(Profile).where(Profile.account_id == candidate_id))
        assert membership and membership.faction_id == faction_id and membership.rank == 1
        assert profile and profile.faction == faction_id
        action = db.scalar(select(FactionActionLog).where(
            FactionActionLog.account_id == candidate_id,
            FactionActionLog.action_key == "faction.member.add"
        ))
        assert action and "to=0" in action.details

    for account_id in (candidate_id, waiting_id, low_level_id, level_ten_id, level_eleven_id, leader_id, outsider_id, high_rank_id, deputy_id):
        session = live_world.by_account.pop(account_id, None)
        if session:
            room, _ws = session
            live_world.rooms.get(room, {}).pop(account_id, None)
    print(f"PASS: {faction_id} level gate -> contract -> trainee tasks -> interview -> invite -> public rank 0")


assert FACTIONS == {"police", "ems", "army", "republican_guard"}
assert AUTHORITY_RANKS == frozenset({11, 12, 13, 14})
for faction in sorted(FACTIONS):
    run_faction_lifecycle(faction)

print("PASS: all four staged faction recruitment lifecycles")


def test_legacy_direct_application_and_approval_cannot_bypass_v65():
    applicant_id, applicant_token = register("LegacyApplicant", level=11)
    admin_id, admin_token = register("LegacyAdmin", level=11)
    with SessionLocal() as db:
        admin = db.get(Account, admin_id)
        admin.role = "administrator"
        legacy = FactionApplication(
            account_id=applicant_id,
            faction_id="police",
            note="historical pending request",
            status="pending",
        )
        db.add(legacy)
        db.commit()
        legacy_id = legacy.id

    legacy_apply = client.post("/factions/apply", headers=auth(applicant_token), json={
        "faction_id": "police",
        "note": "must use the staged lifecycle",
    })
    assert legacy_apply.status_code == 410, legacy_apply.text

    direct_approval = client.patch(
        f"/admin/faction-applications/{legacy_id}",
        headers=auth(admin_token),
        json={"status": "approved"},
    )
    assert direct_approval.status_code == 410, direct_approval.text

    with SessionLocal() as db:
        assert db.get(FactionMembership, applicant_id) is None
        preserved = db.get(FactionApplication, legacy_id)
        assert preserved is not None and preserved.status == "pending"
