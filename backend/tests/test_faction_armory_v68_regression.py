"""V68 faction armory regression tests: cumulative unlocks and per-item cooldowns."""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

_test_db = tempfile.TemporaryDirectory(prefix="wise-armory-v68-")
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_db.name) / "armory.db")
os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET"] = "test-only-armory-v68-secret-000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, SessionLocal, Profile, FactionMembership, Account, _v100_civic

CivicLicense = _v100_civic["CivicLicense"]
client = TestClient(app)
headers = lambda token: {"Authorization": "Bearer " + token}


def member(faction: str = "police", rank: int = 8, on_duty: bool = True):
    response = client.post("/auth/register", json={
        "email": f"armory-{faction}-{time.time_ns()}@test.invalid",
        "password": "ArmoryTest!123",
        "display_name": "ArmoryTester",
    })
    assert response.status_code == 200, response.text
    token, account_id = response.json()["access_token"], int(response.json()["account_id"])
    with SessionLocal() as db:
        profile = db.get(Profile, account_id)
        assert profile is not None
        profile.faction = faction
        db.add(FactionMembership(
            account_id=account_id, faction_id=faction, rank=rank,
            on_duty=on_duty, last_salary=0,
        ))
        # V100 gates the armory with the permanent weapon permit.
        db.add(CivicLicense(
            account_id=account_id, license_type="weapon",
            issued_at=int(time.time()), training_session_id=0,
        ))
        db.commit()
    return token, account_id


def test_collect_all_grants_every_cumulative_unlock_once_and_preserves_item_cooldowns():
    token, account_id = member(rank=8)
    response = client.post("/factions/armory/collect-all", headers=headers(token))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["success"] is True
    assert set(payload["granted_weapons"]) == {
        "taser", "pistol_standard", "smg_advanced", "m4", "akm"
    }
    granted = {row["item_id"]: row for row in payload["granted_supplies"]}
    assert set(granted) == {
        "taser_cartridges", "pistol_ammo", "armor_light_20", "smg_ammo",
        "m4_ammo", "armor_medium_50", "armor_heavy_100", "akm_ammo",
    }
    assert granted["taser_cartridges"]["quantity_added"] == 6
    assert granted["pistol_ammo"]["quantity_added"] == 45
    assert granted["armor_light_20"]["quantity_added"] == 1
    assert granted["akm_ammo"]["quantity_added"] == 90

    # A repeated request may not re-issue owned weapons or bypass any supply cooldown.
    replay = client.post("/factions/armory/collect-all", headers=headers(token))
    assert replay.status_code == 200, replay.text
    replay_payload = replay.json()
    assert replay_payload["granted_weapons"] == []
    assert replay_payload["granted_supplies"] == []
    assert len(replay_payload["cooling_down"]) == 8
    assert {row["item_id"] for row in replay_payload["cooling_down"]} == set(granted)

    assets_table = Account.metadata.tables["faction_armory_assets"]
    cooldown_table = Account.metadata.tables["faction_armory_cooldowns"]
    with SessionLocal() as db:
        assets = db.execute(select(assets_table).where(
            assets_table.c.account_id == account_id,
            assets_table.c.faction_id == "police",
        )).mappings().all()
        cooldowns = db.execute(select(cooldown_table).where(
            cooldown_table.c.account_id == account_id,
            cooldown_table.c.faction_id == "police",
        )).mappings().all()
        assert len(assets) == 13  # five weapons plus eight supply assets
        assert len(cooldowns) == 8
        assert sum(int(row["quantity"]) for row in assets if row["asset_kind"] == "ammunition") == 321


def test_ready_supply_is_issued_even_when_another_supply_is_still_cooling_down():
    token, account_id = member(rank=2)
    first = client.post("/factions/armory/collect-all", headers=headers(token))
    assert first.status_code == 200, first.text
    cooldown_table = Account.metadata.tables["faction_armory_cooldowns"]
    now = int(time.time())
    with SessionLocal() as db:
        row = db.execute(select(cooldown_table).where(
            cooldown_table.c.account_id == account_id,
            cooldown_table.c.item_id == "pistol_ammo",
        )).mappings().one()
        db.execute(cooldown_table.update().where(
            cooldown_table.c.id == row["id"]
        ).values(ready_at=now + 300))
        db.execute(cooldown_table.update().where(
            cooldown_table.c.account_id == account_id,
            cooldown_table.c.item_id == "taser_cartridges",
        ).values(ready_at=now - 1))
        db.commit()

    second = client.post("/factions/armory/collect-all", headers=headers(token))
    assert second.status_code == 200, second.text
    result = second.json()
    assert result["granted_weapons"] == []
    assert [row["item_id"] for row in result["granted_supplies"]] == ["taser_cartridges"]
    assert result["granted_supplies"][0]["quantity_added"] == 6
    assert [row["item_id"] for row in result["cooling_down"]] == ["pistol_ammo"]

    assets_table = Account.metadata.tables["faction_armory_assets"]
    with SessionLocal() as db:
        ammo = db.execute(select(assets_table).where(
            assets_table.c.account_id == account_id,
            assets_table.c.item_id == "taser_cartridges",
        )).mappings().one()
        assert ammo["quantity"] == 12


def test_armory_rejects_off_duty_members_without_creating_assets():
    token, account_id = member(rank=8, on_duty=False)
    response = client.post("/factions/armory/collect-all", headers=headers(token))
    assert response.status_code == 403
    assets_table = Account.metadata.tables["faction_armory_assets"]
    with SessionLocal() as db:
        assert db.execute(select(assets_table).where(
            assets_table.c.account_id == account_id
        )).first() is None
