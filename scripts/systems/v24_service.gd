extends Node
## V24 client bridge. The server remains authoritative for money, crime, combat and court state.
signal v24_result(operation: String, success: bool, payload: Dictionary)
func gang_create(name: String, tag: String, headquarters := "safehouse_1") -> Error:
    return ApiClient._send("v24_gang_create", "/v24/gangs", HTTPClient.METHOD_POST, {"name":name,"tag":tag,"headquarters_key":headquarters}, true)
func gang_invite(account_id: int) -> Error:
    return ApiClient._send("v24_gang_invite", "/v24/gangs/invites", HTTPClient.METHOD_POST, {"account_id":account_id}, true)
func gang_accept(invite_id: int) -> Error:
    return ApiClient._send("v24_gang_accept", "/v24/gangs/invites/accept", HTTPClient.METHOD_POST, {"invite_id":invite_id}, true)
func gang_mission(mission_key: String, risk := 2) -> Error:
    return ApiClient._send("v24_gang_mission", "/v24/gangs/missions", HTTPClient.METHOD_POST, {"mission_key":mission_key,"risk":risk}, true)
func crime(activity_key: String, risk := 2) -> Error:
    return ApiClient._send("v24_crime", "/v24/crime/activities", HTTPClient.METHOD_POST, {"activity_key":activity_key,"risk":risk}, true)
func wanted() -> Error:
    return ApiClient._send("v24_wanted", "/v24/crime/wanted", HTTPClient.METHOD_GET, {}, true)
func combat_loadout(weapon_id: String, ammo := 12, reserve_ammo := 48) -> Error:
    return ApiClient._send("v24_loadout", "/v24/combat/loadout", HTTPClient.METHOD_PUT, {"weapon_id":weapon_id,"ammo":ammo,"reserve_ammo":reserve_ammo}, true)
func combat_fire(target_id: int, weapon_id := "sidearm", amount := 20) -> Error:
    return ApiClient._send("v24_fire", "/v24/combat/fire", HTTPClient.METHOD_POST, {"target_id":target_id,"weapon_id":weapon_id,"amount":amount}, true)
func combat_reload() -> Error:
    return ApiClient._send("v24_reload", "/v24/combat/reload", HTTPClient.METHOD_POST, {}, true)
func court_records() -> Error:
    return ApiClient._send("v24_court_records", "/v24/court/records", HTTPClient.METHOD_GET, {}, true)
func v24_audit() -> Error:
    return ApiClient._send("v24_audit", "/v24/audit", HTTPClient.METHOD_GET, {}, true)


# V64 gang rooms and shared progression. Client supplies no gang or room identity.
func gang_profile_v64() -> Error:
    return ApiClient.v64_gang_me()
func gang_enter_headquarters_v64() -> Error:
    return ApiClient.v64_gang_enter()
func gang_ranking_v64(limit := 50) -> Error:
    return ApiClient.v64_gang_top(limit)
func gang_boards_v64(limit := 20) -> Error:
    return ApiClient.v64_gang_boards(limit)
func gang_deposit_v64(amount: int, idempotency_reference: String) -> Error:
    return ApiClient.v64_gang_deposit(amount, idempotency_reference)
func gang_rank_change_v64(target_account_id: int, rank: String, reason: String) -> Error:
    return ApiClient.v64_gang_change_rank(target_account_id, rank, reason)
func gang_shop_v64() -> Error:
    return ApiClient.v64_gang_shop()
func gang_purchase_v64(item_key: String, idempotency_reference: String) -> Error:
    return ApiClient.v64_gang_purchase(item_key, idempotency_reference)
func gang_ledger_v64(limit := 50) -> Error:
    return ApiClient.v64_gang_ledger(limit)
func gang_activity_sites_v64() -> Error:
    return ApiClient.v64_gang_activity_sites()

func gang_training_start_v64() -> Error:
    return ApiClient.v64_gang_training_start()
func gang_training_finish_v64(session_id: String) -> Error:
    return ApiClient.v64_gang_training_finish(session_id)
func gang_training_profile_v64() -> Error:
    return ApiClient.v64_gang_training_me()

func gang_activity_complete_server_v65(gang_id: int, actor_account_id: int, site_key: String, event_id: String, duration_seconds: int = 0) -> Error:
    if duration_seconds < 0 or duration_seconds > 3600:
        return ERR_INVALID_PARAMETER
    return ApiClient.v65_server_activity_complete(gang_id, actor_account_id, site_key, "success", event_id, duration_seconds)

func gang_invite_v64(account_id: int) -> Error:
    return ApiClient.v64_gang_invite(account_id)
func gang_remove_member_v64(account_id: int, reason: String) -> Error:
    return ApiClient.v64_gang_remove_member(account_id, reason)
func gang_transfer_leadership_v64(account_id: int, reason: String) -> Error:
    return ApiClient.v64_gang_transfer_leadership(account_id, reason)
func gang_stock_v64() -> Error:
    return ApiClient.v64_gang_stock()
func gang_stock_withdraw_v64(item_key: String, quantity: int, reference: String) -> Error:
    return ApiClient.v64_gang_stock_withdraw(item_key, quantity, reference)
func gang_sell_raw_diamonds_v64(reference: String) -> Error:
    return ApiClient.v64_gang_sell_raw_diamonds(reference)
