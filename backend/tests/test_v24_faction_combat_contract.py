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
    assert "'m': data.ammo" not in loadout
    assert '"m":data.ammo' not in loadout


def test_faction_fire_uses_fixed_damage_and_consumes_one_server_magazine_round():
    fire = SOURCE.split('@router.post("/combat/fire")', 1)[1].split('@router.post("/combat/reload")', 1)[0]
    assert "amount = FACTION_WEAPON_AMMO[data.weapon_id][2]" in fire
    assert "UPDATE v24_faction_loadouts SET ammo=ammo-1" in fire
    assert "AND ammo>0" in fire
    assert "faction_weapon_access(db, account.id, data.weapon_id)" in fire


def test_faction_reload_debits_the_issued_ammo_asset():
    reload = SOURCE.split('@router.post("/combat/reload")', 1)[1].split('@router.post("/combat/revive")', 1)[0]
    assert 'faction_weapon_access(db, account.id, faction_loadout["weapon_id"])' in reload
    assert "SET quantity=quantity-:q" in reload
    assert "remaining = available - moved" in reload
    assert "UPDATE v24_faction_loadouts SET ammo=ammo+:m,reserve_ammo=:r" in reload

def test_faction_asset_revocation_clears_loaded_faction_weapon():
    armory = (Path(__file__).resolve().parents[1] / "app" / "faction_armory_v68.py").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS v24_faction_loadouts" in SOURCE
    assert 'inspect(bind).has_table("v24_faction_loadouts")' in armory
    assert "DELETE FROM v24_faction_loadouts WHERE account_id=:a AND faction_id=:f" in armory
    assert "personal/store loadouts are untouched" in armory

def test_combat_damage_updates_target_health_and_down_state():
    assert "def apply_combat_damage(db, actor, target_id, amount):" in SOURCE
    assert "UPDATE medical_states SET health=:h,is_down=:d" in SOURCE
    assert "INSERT INTO medical_states(account_id,health,is_down,updated_at)" in SOURCE
    assert '"target_health":target_state["health"]' in SOURCE
    assert '"target_is_down":target_state["is_down"]' in SOURCE


def test_godot_service_exposes_faction_weapon_actions_without_client_ammo():
    service = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert "func combat_equip_faction_weapon(weapon_id: String)" in service
    assert '"weapon_id":weapon_id' in service
    assert "func combat_fire_faction(target_id: int, weapon_id: String)" in service

def test_fire_requires_recent_server_recorded_aim_for_same_target():
    assert "CREATE TABLE IF NOT EXISTS v24_combat_aims" in SOURCE
    assert "INSERT INTO v24_combat_aims(actor_id,target_id,action,weapon_id,aimed_at)" in SOURCE
    assert "recent_aim = one(db, \"SELECT target_id,action,weapon_id,aimed_at FROM v24_combat_aims WHERE actor_id=:a\"" in SOURCE
    assert 'int(recent_aim["target_id"]) != data.target_id' in SOURCE
    assert 'str(recent_aim["action"]) != "aim"' in SOURCE
    assert 'str(recent_aim["weapon_id"]) != data.weapon_id' in SOURCE
    assert 'now() - int(recent_aim["aimed_at"]) > 5' in SOURCE
    assert "DELETE FROM v24_combat_aims WHERE actor_id=:a" in SOURCE


def test_godot_fire_helpers_send_aim_before_damage_request():
    service = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert service.count("var aim_error := combat_aim(target_id, weapon_id)") == 2
    assert service.count('"/v24/combat/fire"') == 2

def test_armor_equipment_consumes_owned_inventory_and_absorbs_damage():
    assert "CREATE TABLE IF NOT EXISTS v24_armor_state" in SOURCE
    assert '"/combat/armor/equip"' in SOURCE
    assert "SELECT id,quantity FROM player_inventory WHERE account_id=:a AND item_id=:i AND quantity>0" in SOURCE
    assert "SELECT id,quantity,armor_percent FROM faction_armory_assets" in SOURCE
    assert "requested_absorption = int(math.ceil(incoming *" in SOURCE
    assert "UPDATE v24_armor_state SET durability=:d" in SOURCE
    assert '"armor_absorbed":target_state["armor_absorbed"]' in SOURCE


def test_faction_revocation_removes_equipped_faction_armor_only():
    armory = (Path(__file__).resolve().parents[1] / "app" / "faction_armory_v68.py").read_text(encoding="utf-8")
    assert "DELETE FROM v24_armor_state WHERE account_id=:a AND source_kind='faction' AND source_faction_id=:f" in armory
    assert "source_kind='personal'" not in armory


def test_aim_and_armor_schema_migrations_exist():
    root = Path(__file__).resolve().parents[1]
    for relative in ("sql/v24_tables.sql", "migrations/V24_SQLITE_FROM_V23.sql", "migrations/V24_POSTGRES_FROM_V23.sql"):
        schema = (root / relative).read_text(encoding="utf-8")
        assert "v24_combat_aims" in schema
        assert "v24_armor_state" in schema
        assert "v24_personal_loadouts" in schema

def test_godot_service_exposes_armor_equip_and_status():
    service = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert 'func combat_equip_armor(item_id: String)' in service
    assert '"/v24/combat/armor/equip"' in service
    assert 'func combat_armor_status()' in service
    assert '"/v24/combat/armor"' in service

def test_armor_unequip_returns_item_to_its_origin_inventory():
    assert '@router.delete("/combat/armor")' in SOURCE
    assert 'UPDATE player_inventory SET quantity=quantity+1' in SOURCE
    assert 'UPDATE faction_armory_assets SET quantity=quantity+1' in SOURCE
    assert '"returned_to_inventory":returned_to_inventory' in SOURCE

def test_combat_requires_fresh_authoritative_positions_and_weapon_range():
    assert "SELECT account_id,x,y,z,updated_at FROM player_states" in SOURCE
    assert "_position_age_seconds(actor_pos[\"updated_at\"]) > 8.0" in SOURCE
    assert "distance > limit" in SOURCE
    assert '"m4": 95.0' in SOURCE
    assert '"taser": 18.0' in SOURCE


def test_combat_fire_rate_is_server_enforced_atomically():
    assert "CREATE TABLE IF NOT EXISTS v24_combat_fire_limits" in SOURCE
    assert "def enforce_combat_fire_rate(db, actor_id, weapon_id):" in SOURCE
    assert "WHERE v24_combat_fire_limits.next_fire_at<=:current" in SOURCE
    assert 'HTTPException(429, "Weapon fire rate limit reached")' in SOURCE


def test_godot_aim_passes_the_selected_weapon_to_server():
    service = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert 'func combat_aim(target_id: int, weapon_id := "sidearm")' in service
    assert '"weapon_id":weapon_id' in service
    assert 'combat_aim(target_id, weapon_id)' in service

def test_client_keeps_authoritative_position_fresh_for_combat():
    main_script = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert "else 20.0" in main_script
    assert "if _position_save_elapsed >= 20.0 and not ApiClient.access_token.is_empty():" in main_script


def test_personal_weapon_fire_aims_with_the_selected_weapon():
    service = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert "var aim_error := combat_aim(target_id, weapon_id)" in service

def test_mobile_combat_button_targets_only_visible_network_players():
    main_script = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert '"combat_fire"' in main_script
    assert 'func _find_combat_target() -> int:' in main_script
    assert 'for account_key in remote_players.keys()' in main_script
    assert 'PhysicsRayQueryParameters3D.create(origin, target_point)' in main_script
    assert 'func _request_combat_fire() -> void:' in main_script
    assert 'V24Service.combat_fire(target_id, combat_selected_weapon_id, 20)' in main_script
    assert 'event.keycode == KEY_F' in main_script


def test_combat_fire_button_respects_restrained_and_vehicle_states():
    main_script = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert 'in_vehicle or is_handcuffed' in main_script
    assert 'combat_fire_cooldown > 0.0' in main_script
    assert 'combat_fire_cooldown = maxf(0.0, combat_fire_cooldown - delta)' in main_script

def test_personal_weapon_damage_is_server_authoritative_and_allowlisted():
    source = (Path(__file__).resolve().parents[1] / "app" / "v24_systems.py").read_text(encoding="utf-8")
    assert 'PERSONAL_WEAPON_DAMAGE = {' in source
    assert 'amount = PERSONAL_WEAPON_DAMAGE.get(data.weapon_id)' in source
    assert 'raise HTTPException(400, "Unknown or unsupported personal weapon")' in source
    assert 'amount=min(data.amount,50)' not in source
    assert 'AND weapon_id=:w AND is_active=1 AND ammo>0' in source


def test_personal_reload_uses_weapon_magazine_capacity():
    source = (Path(__file__).resolve().parents[1] / "app" / "v24_systems.py").read_text(encoding="utf-8")
    assert 'cap=30 if l["weapon_id"] in ("smg", "uzi") else 12' in source
    assert 'reserve_ammo=reserve_ammo-:m' in source

def test_mobile_combat_reload_control_uses_server_endpoint_and_reports_result():
    main_script = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    service_script = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert '"combat_reload"' in main_script
    assert 'event.keycode == KEY_R' in main_script
    assert 'func _request_combat_reload() -> void:' in main_script
    assert 'V24Service.combat_reload()' in main_script
    assert '"v24_reload":' in main_script
    assert '"/v24/combat/reload"' in service_script

def test_mobile_armor_controls_use_authoritative_inventory_endpoints():
    main_script = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    service_script = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert '"armor_light"' in main_script and '"armor_medium"' in main_script
    assert '"armor_status"' in main_script and '"armor_unequip"' in main_script
    assert 'V24Service.combat_equip_armor(item_id)' in main_script
    assert 'V24Service.combat_armor_status()' in main_script
    assert 'V24Service.combat_unequip_armor()' in main_script
    assert '"/v24/combat/armor/equip"' in service_script
    assert '"/v24/combat/armor"' in service_script


def test_armor_ui_displays_server_owned_protection_durability_and_source():
    main_script = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    assert 'armor_state.get("protection_percent", 0)' in main_script
    assert 'armor_state.get("durability", 0)' in main_script
    assert 'armor_state.get("source_kind", "")' in main_script
    assert 'payload.get("returned_to_inventory", false)' in main_script

def test_personal_starter_loadout_ignores_client_ammo_and_cannot_refill():
    source = (Path(__file__).resolve().parents[1] / "app" / "v24_systems.py").read_text(encoding="utf-8")
    assert 'if data.weapon_id == "sidearm":' in source
    assert 'starter_ammo, starter_reserve = 12, 48' in source
    assert 'v24_personal_loadouts' in source
    assert 'player_inventory' in source
    assert 'Personal weapon must be acquired through the verified weapon inventory' in source
    assert "'m': data.ammo" not in source and '"m":data.ammo' not in source

def test_v24_revive_requires_on_duty_ems_same_server_and_downed_patient():
    source = (Path(__file__).resolve().parents[1] / "app" / "v24_systems.py").read_text(encoding="utf-8")
    start = source.index('@router.post("/combat/revive")')
    end = source.index('@router.post("/court/roles")', start)
    revive = source[start:end]
    assert 'medic["faction_id"] != "ems"' in revive
    assert 'not bool(medic["on_duty"])' in revive
    assert 'int(medic["rank"] or 1) < 6' in revive
    assert "blood_bag" in revive
    assert "quantity=quantity-1" in revive
    assert 'getattr(target, "server_id", None) != getattr(account, "server_id", None)' in revive
    assert 'if not medical or not bool(medical["is_down"]):' in revive
    assert 'SELECT account_id,x,y,z,updated_at FROM player_states WHERE account_id IN (:a,:t)' in revive
    assert '_position_age_seconds(medic_pos["updated_at"]) > 8.0' in revive
    assert 'math.sqrt(dx * dx + dy * dy + dz * dz) > 5.0' in revive
    assert 'UPDATE medical_states SET health=50,is_down=0' in revive
    assert 'is_staff(db,account.id,"judge")' not in revive
    assert 'gang_for(db,account.id)' not in revive

def test_mobile_weapon_picker_equips_only_after_server_confirmation():
    main_script = (Path(__file__).resolve().parents[2] / "scripts" / "main.gd").read_text(encoding="utf-8")
    service_script = (Path(__file__).resolve().parents[2] / "scripts" / "systems" / "v24_service.gd").read_text(encoding="utf-8")
    assert '"🔫 اختيار السلاح"' in main_script
    assert 'combat_weapon_menu.add_item("M4 — شخصي / عهدة", 9)' in main_script
    assert 'combat_weapon_menu.add_item("AKM — شخصي / عهدة", 10)' in main_script
    assert 'V24Service.combat_loadout(weapon_id)' in main_script
    assert 'combat_selected_weapon_id = pending_combat_weapon_id' in main_script
    assert 'func combat_loadout(weapon_id: String' in service_script


def test_store_weapons_use_persistent_per_weapon_loadouts_and_owned_ammo_packs():
    assert "PERSONAL_WEAPON_AMMO = {" in SOURCE
    assert "UPDATE v24_personal_loadouts SET is_active=0 WHERE account_id=:a" in SOURCE
    assert "WHERE account_id=:a AND weapon_id=:w AND is_active=1" in SOURCE
    assert "SELECT id,quantity FROM player_inventory" in SOURCE
    assert "ammo_pistol_60" in SOURCE and "ammo_smg_120" in SOURCE and "ammo_heavy_120" in SOURCE
    assert "SET quantity=quantity-1" in SOURCE
    assert "No compatible personal ammunition is available" in SOURCE
