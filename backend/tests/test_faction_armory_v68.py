from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARMORY = (ROOT / "backend/app/faction_armory_v68.py").read_text(encoding="utf-8")
MAIN = (ROOT / "backend/app/main.py").read_text(encoding="utf-8")
COMMAND = (ROOT / "backend/app/faction_command_v42.py").read_text(encoding="utf-8")
LEGACY = (ROOT / "backend/app/factions_v27.py").read_text(encoding="utf-8")
CATALOG = (ROOT / "data/weapons_catalog.json").read_text(encoding="utf-8")
API_CLIENT = (ROOT / "scripts/systems/api_client.gd").read_text(encoding="utf-8")
ARMORY_UI = (ROOT / "scripts/ui/faction_recruitment_panel.gd").read_text(encoding="utf-8")
MEDICAL = (ROOT / "backend/app/medical_stockroom_v1.py").read_text(encoding="utf-8")
GUARD_HQ = (ROOT / "scripts/republican_guard_facilities.gd").read_text(encoding="utf-8")
POLICE_HQ = (ROOT / "scripts/police_headquarters.gd").read_text(encoding="utf-8")
ARMY_HQ = (ROOT / "scripts/army_headquarters.gd").read_text(encoding="utf-8")
HOSPITAL_WORLD = (ROOT / "scripts/main.gd").read_text(encoding="utf-8")

# One collect-all endpoint; every weapon unlock is cumulative and issued once.
assert '@app.get("/factions/armory")' in ARMORY
assert '@app.post("/factions/armory/collect-all")' in ARMORY
assert 'func fetch_faction_armory()' in API_CLIENT
assert 'func collect_all_faction_armory()' in API_CLIENT
assert 'func collect_one_faction_armory_item(item_id: String)' in API_CLIENT
assert '@app.post("/factions/armory/collect/{item_id}")' in ARMORY
assert '_render_armory_countdowns()' in ARMORY_UI
assert 'Time.get_unix_time_from_system()' in ARMORY_UI
assert 'claim.text = "جمع" if remaining == 0' in ARMORY_UI
assert 'cooldown.ready_at = now + supply["seconds"]' in ARMORY
assert 'asset.quantity += supply["qty"]' in ARMORY
for weapon_id in ("taser", "pistol_standard", "smg_advanced", "m4", "akm"):
    assert f'"id": "{weapon_id}"' in ARMORY
assert "existing is None" in ARMORY
assert "asset.quantity += supply[\"qty\"]" in ARMORY

# Independent persistent cooldowns; successful grants alone advance each timer.
assert "uq_faction_armory_cooldown" in ARMORY
assert "cooldown.ready_at > now" in ARMORY
assert "cooldown.ready_at = now + supply[\"seconds\"]" in ARMORY
assert "cooldown_remaining" in ARMORY

# Service assets are separate from personal shop inventory and revoked on resignation.
assert "faction_armory_assets" in ARMORY
assert "revoke_faction_armory_assets(db, account.id, old_faction)" in MAIN
assert 'ns.get("revoke_faction_armory_assets")' in COMMAND
assert 'ns.get("revoke_faction_armory_assets")' in LEGACY
assert "never_remove_personal_store_purchases" in CATALOG
assert "accumulate_without_cap" in CATALOG
assert "claim_once_per_membership" in CATALOG
print("Cumulative faction armory runtime contract checks passed.")

assert '"/factions/armory/collect-all"' in API_CLIENT

# Medical stockroom opens from its spatial action and loads the server snapshot.
assert 'func fetch_medical_stockroom()' in API_CLIENT
assert 'func collect_medical_stockroom_item(item_id: String)' in API_CLIENT
assert '@app.get("/medical/stockroom")' in MEDICAL
assert '@app.post("/medical/stockroom/collect/{item_id}")' in MEDICAL
assert 'var stockroom_error := ApiClient.fetch_medical_stockroom()' in ARMORY_UI
assert 'func open_world_medical_stockroom()' in ARMORY_UI
assert '"blood_bag"' in MEDICAL and '"treatment_bag"' in MEDICAL

# Medical collection uses the serialized writer and locks membership before cooldown/stock updates.
assert "write_db_dep = serialized_write_db_dep or db_dep" in MEDICAL
assert "db=Depends(write_db_dep)" in MEDICAL
assert "eligible(db, account.id, lock=True)" in MEDICAL
assert "FactionActionLog, serialized_write_db_dep)" in MAIN

# Hospital has a separated staff pharmacy and a second rapid-supply point by the ambulance bays.
assert 'Hospital_StaffStoreBackWall' in HOSPITAL_WORLD
assert 'Hospital_PharmacyBackWall' in HOSPITAL_WORLD
assert '"action":"medical_dispatch","floor":0' in HOSPITAL_WORLD
assert 'if action in ["ambulance_bay", "medical_store", "medical_dispatch", "pharmacy"]:' in HOSPITAL_WORLD
assert '"medical_store", "pharmacy", "medical_dispatch"' in HOSPITAL_WORLD
assert 'medical_stockroom_pending[item_id] = true' in ARMORY_UI
assert 'claim.text = "جارٍ الصرف..."' in ARMORY_UI

# Army armory is a collision-backed ground-floor room with a matching interaction marker.
assert "ArmyArmoryBackWall" in ARMY_HQ
assert "ArmyArmoryFrontLeft" in ARMY_HQ and "ArmyArmoryFrontRight" in ARMY_HQ
assert 'offset+Vector3(10,0.08,-3.2),"مستودع المعدات","armory"' in ARMY_HQ
assert 'offset+Vector3(10,FLOOR_HEIGHT+0.08,7.0),"مستودع المعدات","armory"' not in ARMY_HQ

# Faction armory collection serializes against membership changes by locking the member row.
assert "def membership_or_403(db, account_id, lock=False):" in ARMORY
assert "statement = statement.with_for_update()" in ARMORY
assert "membership_or_403(db, account.id, lock=True)" in ARMORY
assert ARMORY.count("membership_or_403(db, account.id, lock=True)") == 2
assert "_armory_collect_pending.size() > 0" in ARMORY_UI
# Faction armory UI shows server-owned quantities and armor state from the snapshot.
assert "var assets: Dictionary = {}" in ARMORY_UI
assert "في عهدتك: %d" in ARMORY_UI
assert "الدرع: %d%%" in ARMORY_UI
assert "weapon_quantity" in ARMORY_UI
# Faction armory UI blocks repeated all-at-once and per-item requests while pending.
assert "_armory_collect_all_pending" in ARMORY_UI
assert "_armory_collect_pending" in ARMORY_UI
assert "جارٍ الجمع..." in ARMORY_UI
assert "request_error := ApiClient.collect_all_faction_armory()" in ARMORY_UI
assert "_armory_collect_pending.erase(completed_item)" in ARMORY_UI
# Police armory is a collision-backed ground-floor room with a clear framed entrance.
assert "PoliceArmoryBackWall" in POLICE_HQ
assert "PoliceArmoryFrontLeft" in POLICE_HQ and "PoliceArmoryFrontRight" in POLICE_HQ
assert 'offset + Vector3(-10.5, 0.05, 4.8), "استلام الذخيرة والتجهيزات", "armory"' in POLICE_HQ

# Police armory remains on ground floor; Guard armory is now a protected ground-floor room.
assert '"armory", "weapon_shop"' in POLICE_HQ
assert 'GuardArmoryRearWall' in GUARD_HQ
assert 'Vector3(10.4,0.08,4.3),"مستودع عتاد الحرس الجمهوري","armory"' in GUARD_HQ
assert 'Vector3(-10,FLOOR_HEIGHT+0.08,7),"مستودع عتاد الحرس الجمهوري"' not in GUARD_HQ
# The Guard motorpool marker must not overlap the ground-floor armory entrance.
assert 'Vector3(10,0.08,-1.5),"مرآب المواكب","vehicles"' in GUARD_HQ
assert 'Vector3(10,0.08,4.6),"مرآب المواكب","vehicles"' not in GUARD_HQ
assert 'GuardArmoryFrontLeftWall' in GUARD_HQ and 'GuardArmoryFrontRightWall' in GUARD_HQ

# Army stockroom is located inside its dedicated military headquarters.
assert '"مستودع المعدات والأسلحة"' in ARMY_HQ
