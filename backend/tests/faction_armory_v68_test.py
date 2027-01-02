"""V68 faction armory lifecycle and rank-gated equipment tests.

Run from the repository root:
    python backend/tests/faction_armory_v68_test.py
"""
import os
import tempfile
import uuid
from pathlib import Path

_tmp = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "v68-armory.db")
os.environ["JWT_SECRET"] = "test-only-v68-armory-secret-000000000000000000"

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, Account, FactionMembership, SessionLocal

client = TestClient(app)


def register(label: str) -> tuple[int, dict]:
    email = f"{label.lower()}-{uuid.uuid4().hex[:8]}@armory.test"
    response = client.post("/auth/register", json={
        "email": email,
        "password": "StrongArmoryTest123!",
        "display_name": label,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    return int(payload["account_id"]), {"Authorization": "Bearer " + payload["access_token"]}


def set_member(account_id: int, faction_id: str, rank: int, on_duty: bool = True) -> None:
    with SessionLocal() as db:
        db.add(FactionMembership(
            account_id=account_id, faction_id=faction_id,
            rank=rank, on_duty=on_duty,
        ))
        db.commit()


def main() -> None:
    police_id, police_headers = register("ArmoryPolice")
    junior_id, junior_headers = register("ArmoryJunior")
    guard_id, guard_headers = register("ArmoryGuard")
    ems_id, ems_headers = register("ArmoryEMS")
    set_member(police_id, "police", 5, True)
    set_member(junior_id, "police", 1, True)
    set_member(guard_id, "republican_guard", 1, True)
    set_member(ems_id, "ems", 13, True)

    inventory = client.get("/factions/armory", headers=police_headers)
    assert inventory.status_code == 200, inventory.text
    assert inventory.json()["faction"] == "police"
    assert inventory.json()["rank"] == 5
    unlocked = {item["item_id"] for item in inventory.json()["weapon_unlocks"] if item["unlocked"]}
    assert unlocked == {"taser", "pistol_standard", "smg_advanced", "m4"}
    assert "akm" not in unlocked

    collected = client.post("/factions/armory/collect-all", headers=police_headers)
    assert collected.status_code == 200, collected.text
    granted_weapons = set(collected.json()["granted_weapons"])
    assert granted_weapons == {"taser", "pistol_standard", "smg_advanced", "m4"}
    granted_supplies = {item["item_id"]: item for item in collected.json()["granted_supplies"]}
    assert set(granted_supplies) == {
        "taser_cartridges", "pistol_ammo", "armor_light_20",
        "smg_ammo", "m4_ammo",
    }
    assert granted_supplies["pistol_ammo"]["quantity_added"] == 45
    assert granted_supplies["smg_ammo"]["quantity_added"] == 90
    assert granted_supplies["m4_ammo"]["quantity_added"] == 90

    # The same button is safe to press repeatedly: weapon unlocks are one-time,
    # supplies obey their own cooldowns, and inventory stock is not duplicated.
    repeated = client.post("/factions/armory/collect-all", headers=police_headers)
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["granted_weapons"] == []
    assert repeated.json()["granted_supplies"] == []
    assert {item["item_id"] for item in repeated.json()["cooling_down"]} == set(granted_supplies)
    assets = {item["item_id"]: item for item in repeated.json()["inventory"]["assets"]}
    assert assets["pistol_ammo"]["quantity"] == 45
    assert assets["smg_ammo"]["quantity"] == 90
    assert assets["m4_ammo"]["quantity"] == 90

    # Rank 1 receives only the first unlocked weapon/supply; higher-tier items
    # remain locked until the member's actual faction rank qualifies.
    junior = client.post("/factions/armory/collect-all", headers=junior_headers)
    assert junior.status_code == 200, junior.text
    assert junior.json()["granted_weapons"] == ["taser"]
    assert {item["item_id"] for item in junior.json()["granted_supplies"]} == {"taser_cartridges"}
    junior_assets = {item["item_id"] for item in junior.json()["inventory"]["assets"]}
    assert "pistol_standard" not in junior_assets
    assert "pistol_ammo" not in junior_assets

    # Republican Guard has a separate faction inventory, not a shared Police stash.
    guard = client.post("/factions/armory/collect-all", headers=guard_headers)
    assert guard.status_code == 200, guard.text
    assert guard.json()["granted_weapons"] == ["taser"]
    assert guard.json()["inventory"]["faction"] == "republican_guard"

    # EMS and off-duty faction members cannot use the armed-faction armory.
    assert client.get("/factions/armory", headers=ems_headers).status_code == 403
    with SessionLocal() as db:
        db.get(FactionMembership, police_id).on_duty = False
        db.commit()
    assert client.get("/factions/armory", headers=police_headers).status_code == 403
    assert client.post("/factions/armory/collect-all", headers=police_headers).status_code == 403

    print("PASS V68: rank unlocks, cumulative collect-all, independent cooldowns, faction separation and on-duty access")


if __name__ == "__main__":
    main()
