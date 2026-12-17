extends Resource
class_name PlayerData

const FACTION_DATA := preload("res://scripts/factions/faction_data.gd")
## Client profile cache. Sensitive balances and permissions must be reconciled with the backend.

@export var account_id: int = 0
@export var display_name: String = "Citizen"
@export var faction_id: String = "civilian"
@export_range(0, 13, 1) var rank: int = 0
@export_range(0, 2147483647, 1) var cash: int = 1000
@export var inventory: Dictionary = {}
@export var owned_vehicles: Array[Dictionary] = []
@export var debug_profile_enabled: bool = false

func set_faction_rank(next_faction: String, next_rank: int) -> void:
    faction_id = next_faction if FACTION_DATA.FACTIONS.has(next_faction) else "civilian"
    rank = clampi(next_rank, 0, FACTION_DATA.MAX_RANK)

func apply_server_snapshot(snapshot: Dictionary) -> void:
    account_id = int(snapshot.get("account_id", account_id))
    display_name = str(snapshot.get("display_name", display_name))
    set_faction_rank(str(snapshot.get("faction_id", faction_id)), int(snapshot.get("rank", rank)))
    cash = maxi(0, int(snapshot.get("cash", cash)))
    var server_inventory: Variant = snapshot.get("inventory", inventory)
    if server_inventory is Dictionary:
        inventory = server_inventory.duplicate(true)
    var server_vehicles: Variant = snapshot.get("vehicles", owned_vehicles)
    if server_vehicles is Array:
        owned_vehicles.assign(server_vehicles)
