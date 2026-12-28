from pathlib import Path


SOURCE = (Path(__file__).resolve().parents[1] / "app" / "v24_systems.py").read_text(encoding="utf-8")


def test_faction_weapon_ids_map_to_server_ammo_and_fixed_damage():
    assert '"taser": ("taser_cartridges", 6, 5)' in SOURCE
    assert '"pistol_standard": ("pistol_ammo", 12, 20)' in SOURCE
    assert '"smg_advanced": ("smg_ammo", 30, 12)' in SOURCE
    assert '"m4": ("m4_ammo", 30, 18)' in SOURCE
    assert '"akm": ("akm_ammo", 30, 20)' in SOURCE


def test_faction_weapon_requires_active_membership_and_issued_weapon_asset():
    assert 'SELECT faction_id,on_duty FROM faction_memberships WHERE account_id=:a' in SOURCE
    assert 'member["faction_id"] not in FACTION_ARMORY_GROUPS' in SOURCE
    assert 'not bool(member["on_duty"])' in SOURCE
    assert "asset_kind='weapon' AND quantity>0" in SOURCE
    assert "This faction weapon has not been issued" in SOURCE


def test_faction_loadout_ignores_client_ammo_and_debits_server_pool():
    loadout = SOURCE.split('@router.put("/combat/loadout")', 1)[1].split('@router.post("/combat/aim")', 1)[0]
    assert "faction_weapon_access(db, account.id, data.weapon_id)" in loadout
    assert "min(capacity, available)" in loadout
    assert "SET quantity=quantity-:q" in loadout
    assert '"m":loaded' in loadout
    assert "'m': data.ammo" in loadout  # Legacy civilian branch remains explicitly separate.


def test_faction_fire_uses_fixed_damage_and_consumes_one_server_magazine_round():
    fire = SOURCE.split('@router.post("/combat/fire")', 1)[1].split('@router.post("/combat/reload")', 1)[0]
    assert "amount = FACTION_WEAPON_AMMO[data.weapon_id][2]" in fire
    assert "UPDATE v24_faction_loadouts SET ammo=ammo-1" in fire
    assert "AND ammo>0" in fire
    assert "faction_weapon_access(db, account.id, data.weapon_id)" in fire


def test_faction_reload_debits_the_issued_ammo_asset():
    reload = SOURCE.split('@router.post("/combat/reload")', 1)[1].split('@router.post("/combat/revive")', 1)[0]
    assert "faction_weapon_access(db, account.id, l[\"weapon_id\"])" in reload
    assert "SET quantity=quantity-:q" in reload
    assert "remaining = available - moved" in reload
    assert "UPDATE v24_faction_loadouts SET ammo=ammo+:m,reserve_ammo=:r" in reload

def test_faction_asset_revocation_clears_loaded_faction_weapon():
    armory = (Path(__file__).resolve().parents[1] / "app" / "faction_armory_v68.py").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS v24_faction_loadouts" in SOURCE
    assert 'inspect(bind).has_table("v24_faction_loadouts")' in armory
    assert "DELETE FROM v24_faction_loadouts WHERE account_id=:a AND faction_id=:f" in armory
    assert "personal/store loadouts are untouched" in armory
