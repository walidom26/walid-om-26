extends Node
## V24 client bridge. The server remains authoritative for money, crime, combat and court state.
signal v24_result(operation: String, success: bool, payload: Dictionary)
func gang_create(name: String, tag: String, headquarters := "safehouse_1") -> Error:
    return ApiClient._send("v24_gang_create", "/v24/gangs", HTTPClient.METHOD_POST, {"name":name,"tag":tag,"headquarters_key":headquarters}, true)
func gang_invite(account_id: int) -> Error:
    return ApiClient._send("v80_invite", "/v80/gangs/invites", HTTPClient.METHOD_POST, {"account_id":account_id}, true)
func gang_accept(invite_id: int) -> Error:
    return ApiClient._send("v80_invite_accept", "/v80/gangs/invites/accept", HTTPClient.METHOD_POST, {"invite_id":invite_id}, true)
func gang_invites() -> Error:
    return ApiClient._send("v80_invites", "/v80/gangs/invites", HTTPClient.METHOD_GET, {}, true)
func gang_decline(invite_id: int) -> Error:
    if invite_id <= 0: return ERR_INVALID_PARAMETER
    return ApiClient._send("v80_invite_decline", "/v80/gangs/invites/decline", HTTPClient.METHOD_POST, {"invite_id":invite_id}, true)
func gang_mission(mission_key: String, risk := 2) -> Error:
    return ApiClient._send("v24_gang_mission", "/v24/gangs/missions", HTTPClient.METHOD_POST, {"mission_key":mission_key,"risk":risk}, true)
func crime(activity_key: String, risk := 2) -> Error:
    return ApiClient._send("v24_crime", "/v24/crime/activities", HTTPClient.METHOD_POST, {"activity_key":activity_key,"risk":risk}, true)
func wanted() -> Error:
    return ApiClient._send("v24_wanted", "/v24/crime/wanted", HTTPClient.METHOD_GET, {}, true)
func combat_equip_faction_weapon(weapon_id: String) -> Error:
    return ApiClient._send("v24_loadout", "/v24/combat/loadout", HTTPClient.METHOD_PUT, {"weapon_id":weapon_id}, true)

func combat_equip_armor(item_id: String) -> Error:
    return ApiClient._send("v24_armor_equip", "/v24/combat/armor/equip", HTTPClient.METHOD_POST, {"item_id":item_id}, true)

func combat_armor_status() -> Error:
    return ApiClient._send("v24_armor_status", "/v24/combat/armor", HTTPClient.METHOD_GET, {}, true)

func combat_unequip_armor() -> Error:
    return ApiClient._send("v24_armor_unequip", "/v24/combat/armor", HTTPClient.METHOD_DELETE, {}, true)

func combat_aim(target_id: int, weapon_id := "sidearm") -> Error:
    if target_id <= 0 or weapon_id.strip_edges().is_empty():
        return ERR_INVALID_PARAMETER
    return ApiClient._send("v24_aim", "/v24/combat/aim", HTTPClient.METHOD_POST, {"target_id":target_id,"action":"aim","weapon_id":weapon_id}, true)

func combat_fire_faction(target_id: int, weapon_id: String) -> Error:
    var aim_error := combat_aim(target_id, weapon_id)
    if aim_error != OK:
        return aim_error
    return ApiClient._send("v24_fire", "/v24/combat/fire", HTTPClient.METHOD_POST, {"target_id":target_id,"weapon_id":weapon_id,"amount":1}, true)

func combat_loadout(weapon_id: String, ammo := 12, reserve_ammo := 48) -> Error:
    return ApiClient._send("v24_loadout", "/v24/combat/loadout", HTTPClient.METHOD_PUT, {"weapon_id":weapon_id,"ammo":ammo,"reserve_ammo":reserve_ammo}, true)
func combat_fire(target_id: int, weapon_id := "sidearm", amount := 20) -> Error:
    var aim_error := combat_aim(target_id, weapon_id)
    if aim_error != OK:
        return aim_error
    return ApiClient._send("v24_fire", "/v24/combat/fire", HTTPClient.METHOD_POST, {"target_id":target_id,"weapon_id":weapon_id,"amount":amount}, true)
func combat_reload() -> Error:
    return ApiClient._send("v24_reload", "/v24/combat/reload", HTTPClient.METHOD_POST, {}, true)
func court_records() -> Error:
    return ApiClient._send("v24_court_records", "/v24/court/records", HTTPClient.METHOD_GET, {}, true)
func v24_audit() -> Error:
    return ApiClient._send("v24_audit", "/v24/audit", HTTPClient.METHOD_GET, {}, true)
