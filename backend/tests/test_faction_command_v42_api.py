"""V42 API integration coverage for rank permissions, reprimands and server-scoped audit."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_test_db = tempfile.TemporaryDirectory(prefix="wise-v42-api-")
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_db.name) / "faction_v42.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-faction-v42-api-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Account, Profile, FactionMembership, FactionActionLog, FactionPayrollProgress, _v100_civic

client = TestClient(app)
_REGISTER_CLIENT_IP = 2


def _register(email: str, name: str) -> tuple[str, int]:
    global _REGISTER_CLIENT_IP
    registration_client = TestClient(app, client=(f"127.0.0.{_REGISTER_CLIENT_IP}", 50000))
    _REGISTER_CLIENT_IP += 1
    response = registration_client.post("/auth/register", json={
        "email": email,
        "password": "FactionV42!123",
        "display_name": name,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload["access_token"], int(payload["account_id"])


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


def _seed_member(account_id: int, public_rank: int, faction_id: str = "republican_guard") -> None:
    with SessionLocal() as db:
        profile = db.scalar(select(Profile).where(Profile.account_id == account_id))
        assert profile is not None
        profile.faction = faction_id
        db.add(FactionMembership(
            account_id=account_id,
            faction_id=faction_id,
            rank=public_rank + 1,
            on_duty=True,
        ))
        # Seed exact eligibility only for the two promotion-path fixtures.
        rank_requirements = {
            11: (503000, 10),  # public rank 11 -> 12
            9: (321000, 8),    # public rank 9 -> 10
        }
        if public_rank in rank_requirements:
            required_xp, required_tasks = rank_requirements[public_rank]
            db.add(FactionPayrollProgress(
                account_id=account_id, faction_id=faction_id,
                xp=required_xp, updated_at=1,
            ))
            ledger = Account.metadata.tables["v41_faction_service_point_ledger"]
            db.execute(ledger.insert(), [
                {"task_id": account_id * 1000 + index + 1,
                 "account_id": account_id, "faction_id": faction_id,
                 "points": 10, "source": f"V103:test_unique_task_{index + 1}",
                 "created_at": index + 1, "rank_number": public_rank}
                for index in range(required_tasks)
            ])
        db.commit()


def test_faction_command_v42_api_enforces_hierarchy_reprimands_and_audit():
    commander, commander_id = _register("v42-commander@test.invalid", "Commander13")
    deputy12, deputy12_id = _register("v42-deputy12@test.invalid", "Deputy12")
    deputy11, deputy11_id = _register("v42-deputy11@test.invalid", "Deputy11")
    manager10, manager10_id = _register("v42-manager10@test.invalid", "Manager10")
    manager9, manager9_id = _register("v42-manager9@test.invalid", "Manager9")

    target12, target12_id = _register("v42-target12@test.invalid", "Target12")
    target11, target11_id = _register("v42-target11@test.invalid", "Target11")
    target10, target10_id = _register("v42-target10@test.invalid", "Target10")
    target9, target9_id = _register("v42-target9@test.invalid", "Target9")
    target0, target0_id = _register("v42-target0@test.invalid", "Target0")
    civilian, civilian_id = _register("v42-civilian@test.invalid", "Civilian0")
    unqualified, unqualified_id = _register("v42-unqualified@test.invalid", "Unqualified0")
    foreign, foreign_id = _register("v42-foreign@test.invalid", "Foreign0")

    # The administrative add command still exists for leadership, but it may not bypass
    # the same level and document requirements as ordinary recruitment.
    with SessionLocal() as db:
        civilian_profile = db.get(Profile, civilian_id)
        assert civilian_profile is not None
        civilian_profile.level = 10
        card_model = _v100_civic["CivicIdentityCard"]
        license_model = _v100_civic["CivicLicense"]
        db.add(card_model(account_id=civilian_id, card_number=f"WC-V42-{civilian_id:08d}",
            display_name="Civilian0", signature="Civilian0", issued_at=1_800_000_000))
        for kind in ("driving", "weapon"):
            db.add(license_model(account_id=civilian_id, license_type=kind,
                issued_at=1_800_000_000, training_session_id=0))
        db.commit()

    for account_id, rank in (
        (commander_id, 13),
        (deputy12_id, 12),
        (deputy11_id, 11),
        (manager10_id, 10),
        (manager9_id, 9),
        (target12_id, 12),
        (target11_id, 11),
        (target10_id, 10),
        (target9_id, 9),
        (target0_id, 0),
    ):
        _seed_member(account_id, rank)

    # A second configured shard must never be managed through the main-shard roster.
    with SessionLocal() as db:
        db.get(Account, foreign_id).server_id = "elite"
        db.commit()

    add = client.post(
        "/v42/factions/members/add",
        headers=_headers(manager10),
        json={"target_account_id": civilian_id, "reason": "Civilian recruitment approval"},
    )
    assert add.status_code == 200, add.text
    assert add.json()["rank_number"] == 0

    denied_add = client.post(
        "/v42/factions/members/add",
        headers=_headers(manager10),
        json={"target_account_id": unqualified_id, "reason": "Missing required civic documents"},
    )
    assert denied_add.status_code == 403, denied_add.text

    with SessionLocal() as db:
        added = db.get(FactionMembership, civilian_id)
        profile = db.scalar(select(Profile).where(Profile.account_id == civilian_id))
        assert added is not None and added.rank == 1
        assert profile is not None and profile.faction == "republican_guard"

    cross_server = client.post(
        "/v42/factions/members/add",
        headers=_headers(manager10),
        json={"target_account_id": foreign_id, "reason": "Cross server isolation check"},
    )
    assert cross_server.status_code == 404, cross_server.text
    assert client.post(
        "/v42/factions/members/add",
        headers=_headers(manager9),
        json={"target_account_id": target0_id, "reason": "Rank nine cannot add"},
    ).status_code == 403

    progression = client.get("/v41/factions/progression", headers=_headers(target11))
    assert progression.status_code == 200, progression.text
    assert progression.json()["faction_xp"] == 503000
    assert progression.json()["unique_tasks_completed"] == 10
    assert progression.json()["promotion_eligible"] is True

    # Rank 13 can promote rank 11 to 12, but cannot promote rank 12 to 13.
    # A commander still cannot bypass XP and unique verified task requirements.
    rank_zero_progress = client.get("/v41/factions/progression", headers=_headers(target0))
    assert rank_zero_progress.status_code == 200, rank_zero_progress.text
    assert rank_zero_progress.json()["next_rank_required_tasks"] == 3
    assert rank_zero_progress.json()["tasks_remaining"] == 3
    blocked = client.post(
        "/v42/factions/members/promote",
        headers=_headers(commander),
        json={"target_account_id": target0_id, "reason": "Must meet progression requirements"},
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["detail"]["code"] == "faction_promotion_requirements_not_met"
    assert blocked.json()["detail"]["xp_remaining"] > 0
    assert blocked.json()["detail"]["tasks_remaining"] > 0

    promoted = client.post(
        "/v42/factions/members/promote",
        headers=_headers(commander),
        json={"target_account_id": target11_id, "reason": "Promotion after review"},
    )
    assert promoted.status_code == 200 and promoted.json()["rank_number"] == 12, promoted.text
    after_promotion = client.get("/v41/factions/progression", headers=_headers(target11))
    assert after_promotion.status_code == 200, after_promotion.text
    assert after_promotion.json()["faction_xp"] == 503000
    assert after_promotion.json()["unique_tasks_completed"] == 0
    assert after_promotion.json()["next_rank_required_xp"] == 620000
    assert client.post(
        "/v42/factions/members/promote",
        headers=_headers(commander),
        json={"target_account_id": target12_id, "reason": "Cannot appoint rank thirteen"},
    ).status_code == 403

    # Deputies can manage rank 10 and below, but not equal or higher ranks.
    assert client.post(
        "/v42/factions/members/promote",
        headers=_headers(deputy11),
        json={"target_account_id": target10_id, "reason": "Rank ten promotion is reserved"},
    ).status_code == 403
    lower_promotion = client.post(
        "/v42/factions/members/promote",
        headers=_headers(deputy11),
        json={"target_account_id": target9_id, "reason": "Promote eligible lower rank"},
    )
    assert lower_promotion.status_code == 200 and lower_promotion.json()["rank_number"] == 10, lower_promotion.text
    demoted = client.post(
        "/v42/factions/members/demote",
        headers=_headers(deputy12),
        json={"target_account_id": target10_id, "reason": "Demotion after review"},
    )
    assert demoted.status_code == 200 and demoted.json()["rank_number"] == 9, demoted.text
    assert client.post(
        "/v42/factions/members/reprimand",
        headers=_headers(deputy11),
        json={"target_account_id": deputy11_id, "reason": "Self-management is forbidden"},
    ).status_code == 403

    # Rank 10 can discipline and expel, but cannot promote or demote.
    assert client.post(
        "/v42/factions/members/promote",
        headers=_headers(manager10),
        json={"target_account_id": target9_id, "reason": "Rank ten cannot promote"},
    ).status_code == 403
    assert client.post(
        "/v42/factions/members/demote",
        headers=_headers(manager10),
        json={"target_account_id": target9_id, "reason": "Rank ten cannot demote"},
    ).status_code == 403
    manual_expel = client.post(
        "/v42/factions/members/expel",
        headers=_headers(manager10),
        json={"target_account_id": target10_id, "reason": "Expel a lower ranked member"},
    )
    assert manual_expel.status_code == 200 and manual_expel.json()["expelled"] is True, manual_expel.text
    with SessionLocal() as db:
        assert db.get(FactionMembership, target10_id) is None

    # Rank 9 may reprimand a lower rank, but cannot expel.
    reprimand9 = client.post(
        "/v42/factions/members/reprimand",
        headers=_headers(manager9),
        json={"target_account_id": target0_id, "reason": "First lower rank reprimand"},
    )
    assert reprimand9.status_code == 200 and reprimand9.json()["reprimands"] == 1
    assert client.post(
        "/v42/factions/members/expel",
        headers=_headers(manager9),
        json={"target_account_id": target0_id, "reason": "Rank nine cannot expel"},
    ).status_code == 403

    # Rank 10's two warnings appear on the live roster; the third removes membership.
    for expected_count in (1, 2):
        result = client.post(
            "/v42/factions/members/reprimand",
            headers=_headers(manager10),
            json={"target_account_id": civilian_id, "reason": f"Documented reprimand number {expected_count}"},
        )
        assert result.status_code == 200 and result.json()["reprimands"] == expected_count, result.text
        assert result.json()["expelled"] is False

    roster = client.get("/v41/factions/members", headers=_headers(manager10))
    assert roster.status_code == 200, roster.text
    civilian_row = next(row for row in roster.json()["members"] if row["character_name"] == "Civilian0")
    assert civilian_row["reprimands"] == 2

    third = client.post(
        "/v42/factions/members/reprimand",
        headers=_headers(manager10),
        json={"target_account_id": civilian_id, "reason": "Third reprimand triggers automatic expulsion"},
    )
    assert third.status_code == 200 and third.json()["reprimands"] == 3
    assert third.json()["expelled"] is True
    with SessionLocal() as db:
        assert db.get(FactionMembership, civilian_id) is None
        profile = db.scalar(select(Profile).where(Profile.account_id == civilian_id))
        assert profile is not None and profile.faction == "Civilian"

    # Only ranks 11, 12 and 13 can read leadership audit; other shards stay invisible.
    assert client.get("/v42/factions/audit", headers=_headers(manager10)).status_code == 403
    audit = client.get("/v42/factions/audit", headers=_headers(deputy11))
    assert audit.status_code == 200, audit.text
    details = [entry["details"] for entry in audit.json()["entries"]]
    assert any("actor_name=Manager10" in item and "target_name=Civilian0" in item for item in details)
    assert any("server=main" in item for item in details)
    assert not any("foreign_server_marker" in item for item in details)
    with SessionLocal() as db:
        db.add(FactionActionLog(
            account_id=foreign_id,
            faction_id="republican_guard",
            action_key="test.foreign_server",
            target_account_id=None,
            details="foreign_server_marker",
        ))
        db.commit()
    audit_after_foreign = client.get("/v42/factions/audit", headers=_headers(deputy12))
    assert audit_after_foreign.status_code == 200
    assert not any("foreign_server_marker" in entry["details"] for entry in audit_after_foreign.json()["entries"])
