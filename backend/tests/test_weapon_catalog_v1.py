import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((ROOT / "data/weapons_catalog.json").read_text(encoding="utf-8"))
BACKEND = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")

items = {item["id"]: item for item in CATALOG["store_items"]}
assert len([item for item in items.values() if item["category"] == "pistol"]) == 5
assert set(items) == {
    "pistol_standard", "pistol_heavy", "pistol_compact",
    "pistol_tactical", "pistol_elite", "uzi", "smg_advanced", "akm", "m4"
}
assert [items[key]["price"] for key in ("pistol_standard", "pistol_heavy", "pistol_compact", "pistol_tactical", "pistol_elite")] == [95000, 150000, 185000, 240000, 320000]
assert [items[key]["price"] for key in ("uzi", "smg_advanced", "akm", "m4")] == [550000, 780000, 1100000, 1450000]
assert items["akm"]["price_gold"] == 50
assert items["m4"]["price_gold"] == 80
for item_id in items:
    assert f'"{item_id}"' in BACKEND, f"{item_id} missing from authoritative shop catalog"

ammo = {entry["id"]: entry for entry in CATALOG["ammunition"]}
assert len(ammo) == 9
assert [ammo[f"ammo_pistol_{n}"]["price"] for n in (15, 30, 60)] == [1000, 1900, 3600]
assert [ammo[f"ammo_smg_{n}"]["price"] for n in (30, 60, 120)] == [3000, 5700, 10800]
assert [ammo[f"ammo_heavy_{n}"]["price"] for n in (30, 60, 120)] == [6000, 11400, 21500]
armor = {entry["id"]: entry for entry in CATALOG["armor"]}
assert armor["armor_light"]["protection_percent"] == 50 and armor["armor_light"]["price"] == 10000
assert armor["armor_medium"]["protection_percent"] == 75 and armor["armor_medium"]["price"] == 18000
assert armor["armor_tactical_heavy"]["protection_percent"] == 100
assert armor["armor_tactical_heavy"]["price"] is None
for item_id in (ammo.keys() | armor.keys()) - {"armor_tactical_heavy"}:
    assert f'"{item_id}"' in BACKEND, f"{item_id} missing from authoritative shop catalog"

policy = CATALOG["faction_issue_policy"]
assert set(policy["factions"]) == {"police", "army", "republican_guard"}
assert [(entry["rank"], entry["weapon"]) for entry in policy["rank_unlocks"]] == [
    (1, "taser"), (2, "pistol_standard"), (4, "smg_advanced"),
    (5, "m4"), (8, "akm")
]
assert set(policy["revoke_on"]) == {"faction_exit", "dismissal", "resignation"}
assert policy["never_delete_personal_store_purchases"] is True
assert CATALOG["ownership"]["store_purchase"] == "permanent_personal_property"
assert CATALOG["ownership"]["faction_issue"] == "temporary_service_lease"

armory = policy["armory_refill"]
assert set(armory["factions"]) == {"police", "army", "republican_guard"}
assert set(armory["claim_requires"]) == {"active_faction_membership", "on_duty"}
assert armory["cooldown_starts_on_successful_issue"] is True
supplies = {entry["id"]: entry for entry in armory["equipment"]}
assert [(supplies[k]["quantity"], supplies[k]["cooldown_seconds"], supplies[k]["min_rank"]) for k in
        ("taser_cartridges", "pistol_ammo", "smg_ammo", "m4_ammo", "akm_ammo")] == [
    (6, 180, 1), (45, 300, 2), (90, 480, 4), (90, 600, 5), (90, 720, 8)
]
assert (supplies["armor_light_20"]["armor_percent"], supplies["armor_light_20"]["min_rank"],
        supplies["armor_light_20"]["max_rank"], supplies["armor_light_20"]["cooldown_seconds"]) == (20, 3, 5, 360)
assert (supplies["armor_medium_50"]["armor_percent"], supplies["armor_medium_50"]["min_rank"],
        supplies["armor_medium_50"]["max_rank"], supplies["armor_medium_50"]["cooldown_seconds"]) == (50, 6, 6, 480)
assert (supplies["armor_heavy_100"]["armor_percent"], supplies["armor_heavy_100"]["min_rank"],
        supplies["armor_heavy_100"]["cooldown_seconds"]) == (100, 7, 720)
assert armory["personal_store_inventory"] == "never_revoke_or_delete"
assert armory["audit_required"] is True
print("Weapon and faction armory policy checks passed.")


assert "SHOP_ITEM_METADATA" in BACKEND
assert '"price_gold": 50' in BACKEND and '"price_gold": 80' in BACKEND
assert "weapon_store_purchase" in BACKEND
assert "EconomyLedger" in BACKEND
assert "Insufficient Gold balance" in BACKEND
assert '"armor_tactical_heavy"' not in BACKEND


assert "WEAPON_SHOP_POSITIONS" in BACKEND
assert "WEAPON_SHOP_ALLOWED" in BACKEND
assert "weapon_shop_01" in BACKEND and "weapon_shop_04" in BACKEND
assert "within 8 metres of the selected weapon shop" in BACKEND
assert "state.updated_at" in BACKEND
