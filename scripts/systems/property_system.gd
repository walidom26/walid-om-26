extends RefCounted
class_name WisePropertySystem

# Deterministic property-domain rules. In multiplayer, call only from the trusted
# authority and persist the resulting account + property changes atomically.
const MAX_PRICE := 2000000000
const MAX_KEYS := 20
const MAX_FURNITURE := 100
const PROPERTY_FURNITURE_CATALOG = preload("res://scripts/systems/property_furniture_catalog.gd")
const FURNITURE_ROOM_IDS := ["living_room", "bedroom", "kitchen", "dining_room", "office", "bathroom", "balcony"]
const DEFAULT_ROOM_DIMENSIONS := {
    "living_room": Vector2(8.0, 7.0),
    "bedroom": Vector2(6.0, 6.0),
    "kitchen": Vector2(5.0, 4.5),
    "dining_room": Vector2(5.5, 4.5),
    "office": Vector2(4.5, 4.0),
    "bathroom": Vector2(3.2, 3.0),
    "balcony": Vector2(4.5, 3.0)
}
const FURNITURE_FOOTPRINTS := {
    "sofas": Vector2(2.4, 1.1),
    "chairs": Vector2(0.9, 0.9),
    "tables": Vector2(1.3, 0.9),
    "desks": Vector2(1.6, 0.8),
    "storage": Vector2(1.2, 0.65),
    "lighting": Vector2(0.55, 0.55),
    "decoration": Vector2(0.7, 0.7),
    "electronics": Vector2(1.5, 0.45),
    "beds": Vector2(2.2, 2.1)
}
const MAX_LEASE_MINUTES := 43200
const MAX_RENT := 100000000
const MAX_UTILITY_BILLS := 120
const ALLOWED_WARRANT_FACTIONS := ["Police", "Republican Guard", "POLICE", "REPUBLICAN_GUARD"]
const PROPERTY_CATALOG := {
    "APT_DOWNTOWN_01": {"id":"APT_DOWNTOWN_01","name":"شقة رويال — وسط المدينة","area":"وسط المدينة","kind":"شقة فاخرة","price":850000,"size":"145 م²","rooms":"3 غرف"},
    "APT_BUSINESS_02": {"id":"APT_BUSINESS_02","name":"شقة بريميوم — الحي التجاري","area":"الحي التجاري","kind":"شقة تنفيذية","price":1120000,"size":"180 م²","rooms":"4 غرف"},
    "VILLA_ROYAL_01": {"id":"VILLA_ROYAL_01","name":"فيلا رويال — الحي الراقي","area":"الحي الراقي","kind":"فيلا مستقلة","price":2500000,"size":"420 م²","rooms":"6 غرف"},
    "SHOP_COMMERCIAL_01": {"id":"SHOP_COMMERCIAL_01","name":"محل تجاري — الشارع الرئيسي","area":"المنطقة التجارية","kind":"محل تجاري","price":1200000,"size":"95 م²","rooms":"واجهة + مخزن"},
    "OFFICE_EXEC_01": {"id":"OFFICE_EXEC_01","name":"مكتب تنفيذي — أبراج الأعمال","area":"حي الأعمال","kind":"مكتب فاخر","price":950000,"size":"120 م²","rooms":"3 مكاتب"}
}

static func get_catalog() -> Array[Dictionary]:
    var result: Array[Dictionary] = []
    for item in PROPERTY_CATALOG.values():
        result.append(item.duplicate(true))
    return result

static func get_catalog_entry(property_id: String) -> Dictionary:
    if not PROPERTY_CATALOG.has(property_id):
        return {}
    return PROPERTY_CATALOG[property_id].duplicate(true)


static func _valid_property(property: Dictionary) -> bool:
    return not property.is_empty() and not str(property.get("id", "")).strip_edges().is_empty()

static func _owner_id(property: Dictionary) -> String:
    return str(property.get("owner_id", ""))

static func _is_owned(property: Dictionary) -> bool:
    return bool(property.get("owned", not _owner_id(property).is_empty())) and not _owner_id(property).is_empty()

static func _ensure_schema(property: Dictionary) -> void:
    if not property.has("keys") or not property.get("keys", []) is Array:
        property["keys"] = []
    if not property.has("furniture") or not property.get("furniture", []) is Array:
        property["furniture"] = []
    if not property.has("furniture_inventory") or not property.get("furniture_inventory", []) is Array:
        property["furniture_inventory"] = []
    if not property.has("sales_history") or not property.get("sales_history", []) is Array:
        property["sales_history"] = []
    if not property.has("lease_history") or not property.get("lease_history", []) is Array:
        property["lease_history"] = []
    if not property.has("tenant_id"):
        property["tenant_id"] = ""
    if not property.has("lease_end_unix"):
        property["lease_end_unix"] = 0
    if not property.has("locked"):
        property["locked"] = true
    if not property.has("warrant_active"):
        property["warrant_active"] = false
    if not property.has("version"):
        property["version"] = 1

static func purchase(property: Dictionary, buyer_id: String, cash: int) -> Dictionary:
    # Backward-compatible cash-only entry point used by GameCore V48.
    if not _valid_property(property) or buyer_id.strip_edges().is_empty():
        return {"ok": false, "reason": "invalid_property_or_buyer"}
    _ensure_schema(property)
    if _is_owned(property):
        return {"ok": false, "reason": "unavailable"}
    var price := int(property.get("price", 0))
    if price <= 0 or price > MAX_PRICE:
        return {"ok": false, "reason": "invalid_price"}
    if cash < price:
        return {"ok": false, "reason": "insufficient_funds"}
    _complete_purchase(property, buyer_id, "CASH", price)
    return {"ok": true, "price": price, "cash_after": cash - price, "owner_id": buyer_id}

static func purchase_with_accounts(property: Dictionary, buyer_id: String, accounts: Dictionary, method: String = "CASH") -> Dictionary:
    if not _valid_property(property) or buyer_id.strip_edges().is_empty():
        return {"ok": false, "reason": "invalid_property_or_buyer"}
    _ensure_schema(property)
    if _is_owned(property):
        return {"ok": false, "reason": "unavailable"}
    if method not in ["CASH", "BANK"]:
        return {"ok": false, "reason": "invalid_payment_method"}
    if not accounts.has(buyer_id) or not accounts[buyer_id] is Dictionary:
        return {"ok": false, "reason": "account_not_found"}
    var price := int(property.get("price", 0))
    if price <= 0 or price > MAX_PRICE:
        return {"ok": false, "reason": "invalid_price"}
    var account: Dictionary = accounts[buyer_id]
    var field := "cash" if method == "CASH" else "bank"
    var balance := int(account.get(field, 0))
    if balance < price:
        return {"ok": false, "reason": "insufficient_funds"}
    # Validate all conditions before mutating either object.
    account[field] = balance - price
    accounts[buyer_id] = account
    _complete_purchase(property, buyer_id, method, price)
    return {"ok": true, "price": price, "remaining": balance - price, "payment_method": method}

static func _complete_purchase(property: Dictionary, buyer_id: String, method: String, price: int) -> void:
    property["owned"] = true
    property["owner_id"] = buyer_id
    property["keys"] = [buyer_id]
    property["tenant_id"] = ""
    property["lease_end_unix"] = 0
    property["locked"] = true
    property["is_open"] = false
    property["version"] = int(property.get("version", 0)) + 1
    var contract := {
        "property_id": str(property.get("id", "")),
        "buyer_id": buyer_id,
        "price": price,
        "payment_method": method,
        "created_at": int(Time.get_unix_time_from_system())
    }
    var history: Array = property.get("sales_history", [])
    history.append(contract)
    property["sales_history"] = history

static func can_enter(property: Dictionary, player_id: String) -> bool:
    if not _valid_property(property):
        return false
    _ensure_schema(property)
    if not _is_owned(property):
        return bool(property.get("public_access", false))
    expire_lease(property)
    if player_id == _owner_id(property) or player_id == str(property.get("tenant_id", "")):
        return true
    if player_id in property.get("keys", []):
        return true
    return not bool(property.get("locked", true)) and bool(property.get("is_open", false))

static func set_door(property: Dictionary, actor_id: String, open_door: bool) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property):
        return {"ok": false, "reason": "property_not_found"}
    _ensure_schema(property)
    if actor_id != _owner_id(property) and actor_id != str(property.get("tenant_id", "")):
        return {"ok": false, "reason": "permission_denied"}
    if not open_door and not property.get("occupants", []).is_empty():
        return {"ok": false, "reason": "occupants_inside"}
    property["is_open"] = open_door
    property["locked"] = not open_door
    property["version"] = int(property.version) + 1
    return {"ok": true, "is_open": open_door}

static func grant_key(property: Dictionary, owner_id: String, target_id: String) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property) or owner_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    if target_id.strip_edges().is_empty() or target_id == owner_id:
        return {"ok": false, "reason": "invalid_target"}
    _ensure_schema(property)
    var keys: Array = property["keys"]
    if target_id in keys:
        return {"ok": true, "unchanged": true}
    if keys.size() >= MAX_KEYS:
        return {"ok": false, "reason": "key_limit"}
    keys.append(target_id)
    property["keys"] = keys
    property["version"] = int(property.version) + 1
    return {"ok": true}

static func revoke_key(property: Dictionary, owner_id: String, target_id: String) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property) or owner_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    _ensure_schema(property)
    if target_id == owner_id:
        return {"ok": false, "reason": "cannot_revoke_owner"}
    var keys: Array = property["keys"]
    keys.erase(target_id)
    property["keys"] = keys
    property["version"] = int(property.version) + 1
    return {"ok": true}

static func create_lease(property: Dictionary, owner_id: String, tenant_id: String, rent: int, duration_minutes: int, accounts: Dictionary, method: String = "CASH") -> Dictionary:
    if not _valid_property(property) or not _is_owned(property) or owner_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    _ensure_schema(property)
    expire_lease(property)
    if not str(property.get("tenant_id", "")).is_empty():
        return {"ok": false, "reason": "already_rented"}
    if tenant_id.strip_edges().is_empty() or tenant_id == owner_id:
        return {"ok": false, "reason": "invalid_tenant"}
    if rent <= 0 or rent > MAX_RENT or duration_minutes < 1 or duration_minutes > MAX_LEASE_MINUTES:
        return {"ok": false, "reason": "invalid_lease_terms"}
    if method not in ["CASH", "BANK"]:
        return {"ok": false, "reason": "invalid_payment_method"}
    if not accounts.has(tenant_id) or not accounts.has(owner_id):
        return {"ok": false, "reason": "account_not_found"}
    if not accounts[tenant_id] is Dictionary or not accounts[owner_id] is Dictionary:
        return {"ok": false, "reason": "invalid_account"}
    var tenant: Dictionary = accounts[tenant_id]
    var owner: Dictionary = accounts[owner_id]
    var field := "cash" if method == "CASH" else "bank"
    var balance := int(tenant.get(field, 0))
    if balance < rent:
        return {"ok": false, "reason": "insufficient_funds"}
    tenant[field] = balance - rent
    owner[field] = int(owner.get(field, 0)) + rent
    accounts[tenant_id] = tenant
    accounts[owner_id] = owner
    var end_at := int(Time.get_unix_time_from_system()) + duration_minutes * 60
    property["tenant_id"] = tenant_id
    property["lease_end_unix"] = end_at
    property["rent_price"] = rent
    property["locked"] = true
    property["is_open"] = false
    property["version"] = int(property.version) + 1
    var history: Array = property["lease_history"]
    history.append({"tenant_id": tenant_id, "rent": rent, "method": method, "ends_at": end_at})
    property["lease_history"] = history
    return {"ok": true, "lease_end_unix": end_at, "remaining": balance - rent}

static func expire_lease(property: Dictionary, now_unix: int = -1) -> bool:
    if not _valid_property(property):
        return false
    _ensure_schema(property)
    var end_at := int(property.get("lease_end_unix", 0))
    if end_at <= 0:
        return false
    var now := now_unix if now_unix >= 0 else int(Time.get_unix_time_from_system())
    if now < end_at:
        return false
    property["tenant_id"] = ""
    property["lease_end_unix"] = 0
    property["rent_price"] = 0
    property["locked"] = true
    property["is_open"] = false
    property["version"] = int(property.version) + 1
    return true

static func cancel_lease(property: Dictionary, owner_id: String) -> Dictionary:
    if not _valid_property(property) or owner_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    _ensure_schema(property)
    if str(property.tenant_id).is_empty():
        return {"ok": false, "reason": "no_active_lease"}
    property["tenant_id"] = ""
    property["lease_end_unix"] = 0
    property["rent_price"] = 0
    property["locked"] = true
    property["is_open"] = false
    property["version"] = int(property.version) + 1
    return {"ok": true}

static func issue_warrant(property: Dictionary, issuer_id: String, faction: String, rank: int, reason: String, duration_minutes: int) -> Dictionary:
    if not _valid_property(property):
        return {"ok": false, "reason": "property_not_found"}
    if faction not in ALLOWED_WARRANT_FACTIONS or rank < 9 or rank > 13:
        return {"ok": false, "reason": "insufficient_authority"}
    if reason.strip_edges().length() < 10 or duration_minutes < 1 or duration_minutes > 120:
        return {"ok": false, "reason": "invalid_warrant"}
    _ensure_schema(property)
    property["warrant_active"] = true
    property["warrant_issuer"] = issuer_id
    property["warrant_reason"] = reason.strip_edges()
    property["warrant_end_unix"] = int(Time.get_unix_time_from_system()) + duration_minutes * 60
    property["version"] = int(property.version) + 1
    return {"ok": true, "expires_at": int(property.warrant_end_unix)}

static func can_search(property: Dictionary, faction: String, now_unix: int = -1) -> bool:
    if not _valid_property(property) or faction not in ALLOWED_WARRANT_FACTIONS:
        return false
    _ensure_schema(property)
    var end_at := int(property.get("warrant_end_unix", 0))
    var now := now_unix if now_unix >= 0 else int(Time.get_unix_time_from_system())
    return bool(property.get("warrant_active", false)) and end_at > now


static func get_furniture_catalog() -> Array[Dictionary]:
    return PROPERTY_FURNITURE_CATALOG.get_catalog()

static func get_furniture_entry(item_id: String) -> Dictionary:
    return PROPERTY_FURNITURE_CATALOG.get_entry(item_id)

static func purchase_furniture(property: Dictionary, actor_id: String, item_id: String, accounts: Dictionary, method: String = "CASH") -> Dictionary:
    if not _valid_property(property) or not _is_owned(property):
        return {"ok": false, "reason": "property_not_found"}
    _ensure_schema(property)
    expire_lease(property)
    if actor_id != _owner_id(property) and actor_id != str(property.get("tenant_id", "")):
        return {"ok": false, "reason": "permission_denied"}
    if not can_enter(property, actor_id):
        return {"ok": false, "reason": "door_locked"}
    var item: Dictionary = PROPERTY_FURNITURE_CATALOG.get_entry(item_id)
    if item.is_empty():
        return {"ok": false, "reason": "unknown_furniture"}
    if method not in ["CASH", "BANK"] or not accounts.has(actor_id) or not accounts[actor_id] is Dictionary:
        return {"ok": false, "reason": "invalid_account_or_method"}
    var account: Dictionary = accounts[actor_id]
    var field := "cash" if method == "CASH" else "bank"
    var price := int(item.get("price", 0))
    var balance := int(account.get(field, 0))
    if price <= 0 or balance < price:
        return {"ok": false, "reason": "insufficient_funds"}
    account[field] = balance - price
    accounts[actor_id] = account
    var inventory: Array = property["furniture_inventory"]
    var found := false
    for index in range(inventory.size()):
        var entry: Dictionary = inventory[index]
        var entry_owner := str(entry.get("owner_id", _owner_id(property)))
        if str(entry.get("item_id", "")) == item_id and entry_owner == actor_id:
            inventory[index]["quantity"] = int(inventory[index].get("quantity", 0)) + 1
            found = true
            break
    if not found:
        inventory.append({"item_id": item_id, "owner_id": actor_id, "quantity": 1})
    property["furniture_inventory"] = inventory
    property["version"] = int(property.get("version", 0)) + 1
    return {"ok": true, "item_id": item_id, "price": price, "balance": balance - price, "method": method}

static func _valid_furniture_transform(room_id: String, position: Vector3, rotation_y: float, scale_value: float) -> bool:
    return room_id in FURNITURE_ROOM_IDS and is_finite(position.x) and is_finite(position.y) and is_finite(position.z) and is_finite(rotation_y) and is_finite(scale_value) and absf(position.x) <= 10.0 and absf(position.z) <= 10.0 and position.y >= 0.0 and position.y <= 4.0 and scale_value >= 0.5 and scale_value <= 1.5

static func _room_dimensions(property: Dictionary, room_id: String) -> Vector2:
    var configured: Variant = property.get("room_dimensions", {})
    if configured is Dictionary and configured.has(room_id):
        var value: Variant = configured[room_id]
        if value is Vector2 and value.x > 0.5 and value.y > 0.5 and is_finite(value.x) and is_finite(value.y):
            return value
        if value is Array and value.size() >= 2:
            var dimensions := Vector2(float(value[0]), float(value[1]))
            if dimensions.x > 0.5 and dimensions.y > 0.5 and is_finite(dimensions.x) and is_finite(dimensions.y):
                return dimensions
    return DEFAULT_ROOM_DIMENSIONS.get(room_id, Vector2.ZERO)

static func _furniture_half_extents(item_id: String, scale_value: float, rotation_y: float) -> Vector2:
    var item: Dictionary = PROPERTY_FURNITURE_CATALOG.get_entry(item_id)
    var category := str(item.get("category", ""))
    var size: Vector2 = item.get("footprint", FURNITURE_FOOTPRINTS.get(category, Vector2(1.0, 1.0)))
    var half := size * (0.5 * scale_value)
    var c := absf(cos(rotation_y))
    var sn := absf(sin(rotation_y))
    return Vector2(half.x * c + half.y * sn, half.x * sn + half.y * c)

static func _has_furniture_overlap(furniture: Array, room_id: String, position: Vector3, ignored_uid: String = "", item_id: String = "", scale_value: float = 1.0, rotation_y: float = 0.0) -> bool:
    var new_half := _furniture_half_extents(item_id, scale_value, rotation_y) if not item_id.is_empty() else Vector2(0.425, 0.425)
    for entry in furniture:
        if str(entry.get("room_id", "living_room")) != room_id or str(entry.get("uid", "")) == ignored_uid:
            continue
        var other_value: Variant = entry.get("position", Vector3.ZERO)
        var other_position := Vector3.ZERO
        if other_value is Vector3:
            other_position = other_value
        elif other_value is Array and other_value.size() >= 3:
            other_position = Vector3(float(other_value[0]), float(other_value[1]), float(other_value[2]))
        var other_half := _furniture_half_extents(str(entry.get("item_id", "")), clampf(float(entry.get("scale", 1.0)), 0.5, 1.5), float(entry.get("rotation_y", 0.0)))
        if absf(position.x - other_position.x) < new_half.x + other_half.x and absf(position.z - other_position.z) < new_half.y + other_half.y:
            return true
    return false

static func validate_furniture_placement(property: Dictionary, item_id: String, room_id: String, position: Vector3, rotation_y: float, scale_value: float = 1.0, ignored_uid: String = "") -> Dictionary:
    if not _valid_furniture_transform(room_id, position, rotation_y, scale_value):
        return {"ok": false, "reason": "invalid_transform"}
    var dimensions := _room_dimensions(property, room_id)
    if dimensions == Vector2.ZERO:
        return {"ok": false, "reason": "invalid_room_dimensions"}
    var half := _furniture_half_extents(item_id, scale_value, rotation_y)
    if absf(position.x) + half.x > dimensions.x * 0.5 or absf(position.z) + half.y > dimensions.y * 0.5:
        return {"ok": false, "reason": "outside_room_bounds"}
    if _has_furniture_overlap(property.get("furniture", []), room_id, position, ignored_uid, item_id, scale_value, rotation_y):
        return {"ok": false, "reason": "placement_overlap"}
    return {"ok": true, "half_extents": half, "room_dimensions": dimensions}

static func place_purchased_furniture(property: Dictionary, actor_id: String, item_id: String, room_id: String, position: Vector3, rotation_y: float, scale_value: float = 1.0) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property):
        return {"ok": false, "reason": "property_not_found"}
    _ensure_schema(property)
    expire_lease(property)
    if actor_id != _owner_id(property) and actor_id != str(property.get("tenant_id", "")):
        return {"ok": false, "reason": "permission_denied"}
    if not can_enter(property, actor_id):
        return {"ok": false, "reason": "door_locked"}
    var item: Dictionary = PROPERTY_FURNITURE_CATALOG.get_entry(item_id)
    if item.is_empty():
        return {"ok": false, "reason": "unknown_furniture"}
    var placement_check := validate_furniture_placement(property, item_id, room_id, position, rotation_y, scale_value)
    if not bool(placement_check.get("ok", false)):
        return placement_check
    if property["furniture"].size() >= MAX_FURNITURE:
        return {"ok": false, "reason": "furniture_limit"}
    var inventory: Array = property["furniture_inventory"]
    var inventory_index := -1
    for index in range(inventory.size()):
        var entry: Dictionary = inventory[index]
        var entry_owner := str(entry.get("owner_id", _owner_id(property)))
        if str(entry.get("item_id", "")) == item_id and entry_owner == actor_id and int(entry.get("quantity", 0)) > 0:
            inventory_index = index
            break
    if inventory_index < 0:
        return {"ok": false, "reason": "furniture_not_owned"}
    inventory[inventory_index]["quantity"] = int(inventory[inventory_index].get("quantity", 0)) - 1
    if int(inventory[inventory_index]["quantity"]) <= 0:
        inventory.remove_at(inventory_index)
    property["furniture_inventory"] = inventory
    var uid := "%s_%d" % [item_id, int(Time.get_ticks_usec())]
    var placed: Array = property["furniture"]
    placed.append({"uid": uid, "item_id": item_id, "scene": str(item.get("scene", "")), "category": str(item.get("category", "")), "room_id": room_id, "position": [position.x, position.y, position.z], "rotation_y": fposmod(rotation_y, TAU), "scale": scale_value, "placed_by": actor_id, "purchased_by": actor_id})
    property["furniture"] = placed
    property["version"] = int(property.get("version", 0)) + 1
    return {"ok": true, "uid": uid}

static func move_furniture(property: Dictionary, actor_id: String, uid: String, room_id: String, position: Vector3, rotation_y: float, scale_value: float = 1.0) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property):
        return {"ok": false, "reason": "property_not_found"}
    _ensure_schema(property)
    if actor_id != _owner_id(property) and actor_id != str(property.get("tenant_id", "")):
        return {"ok": false, "reason": "permission_denied"}
    if not can_enter(property, actor_id):
        return {"ok": false, "reason": "permission_denied"}
    var furniture: Array = property["furniture"]
    for index in range(furniture.size()):
        if str(furniture[index].get("uid", "")) != uid:
            continue
        var furniture_owner := str(furniture[index].get("purchased_by", furniture[index].get("placed_by", _owner_id(property))))
        if actor_id != _owner_id(property) and actor_id != furniture_owner:
            return {"ok": false, "reason": "furniture_owner_mismatch"}
        var placement_check := validate_furniture_placement(property, str(furniture[index].get("item_id", "")), room_id, position, rotation_y, scale_value, uid)
        if not bool(placement_check.get("ok", false)):
            return placement_check
        furniture[index]["room_id"] = room_id
        furniture[index]["position"] = [position.x, position.y, position.z]
        furniture[index]["rotation_y"] = fposmod(rotation_y, TAU)
        furniture[index]["scale"] = scale_value
        property["furniture"] = furniture
        property["version"] = int(property.get("version", 0)) + 1
        return {"ok": true}
    return {"ok": false, "reason": "furniture_not_found"}

static func remove_placed_furniture(property: Dictionary, actor_id: String, uid: String) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property):
        return {"ok": false, "reason": "property_not_found"}
    _ensure_schema(property)
    if actor_id != _owner_id(property) and actor_id != str(property.get("tenant_id", "")):
        return {"ok": false, "reason": "permission_denied"}
    if not can_enter(property, actor_id):
        return {"ok": false, "reason": "permission_denied"}
    var furniture: Array = property["furniture"]
    for index in range(furniture.size() - 1, -1, -1):
        if str(furniture[index].get("uid", "")) != uid:
            continue
        var item_id := str(furniture[index].get("item_id", ""))
        var furniture_owner := str(furniture[index].get("purchased_by", furniture[index].get("placed_by", _owner_id(property))))
        if actor_id != _owner_id(property) and actor_id != furniture_owner:
            return {"ok": false, "reason": "furniture_owner_mismatch"}
        var inventory: Array = property["furniture_inventory"]
        var returned := false
        for inventory_index in range(inventory.size()):
            var entry: Dictionary = inventory[inventory_index]
            var entry_owner := str(entry.get("owner_id", _owner_id(property)))
            if str(entry.get("item_id", "")) == item_id and entry_owner == furniture_owner:
                inventory[inventory_index]["quantity"] = int(inventory[inventory_index].get("quantity", 0)) + 1
                returned = true
                break
        if not returned:
            inventory.append({"item_id": item_id, "owner_id": furniture_owner, "quantity": 1})
        furniture.remove_at(index)
        property["furniture"] = furniture
        property["furniture_inventory"] = inventory
        property["version"] = int(property.get("version", 0)) + 1
        return {"ok": true, "returned_item_id": item_id}
    return {"ok": false, "reason": "furniture_not_found"}

static func add_furniture(property: Dictionary, actor_id: String, item_id: String, local_position: Vector3, rotation_y: float, catalog: Dictionary) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property) or (actor_id != _owner_id(property) and actor_id != str(property.get("tenant_id", ""))) or not can_enter(property, actor_id):
        return {"ok": false, "reason": "permission_denied"}
    _ensure_schema(property)
    if not catalog.has(item_id):
        return {"ok": false, "reason": "unknown_furniture"}
    if property["furniture"].size() >= MAX_FURNITURE:
        return {"ok": false, "reason": "furniture_limit"}
    if not is_finite(local_position.x) or not is_finite(local_position.y) or not is_finite(local_position.z) or not is_finite(rotation_y):
        return {"ok": false, "reason": "invalid_transform"}
    if absf(local_position.x) > 50.0 or absf(local_position.z) > 50.0 or local_position.y < -2.0 or local_position.y > 15.0:
        return {"ok": false, "reason": "outside_property_bounds"}
    var uid := "%s_%d" % [item_id, int(Time.get_ticks_usec())]
    var furniture: Array = property["furniture"]
    furniture.append({"uid": uid, "item_id": item_id, "position": local_position, "rotation_y": fposmod(rotation_y, TAU), "placed_by": actor_id})
    property["furniture"] = furniture
    property["version"] = int(property.version) + 1
    return {"ok": true, "uid": uid}

static func remove_furniture(property: Dictionary, actor_id: String, uid: String) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property) or (actor_id != _owner_id(property) and actor_id != str(property.get("tenant_id", ""))) or not can_enter(property, actor_id):
        return {"ok": false, "reason": "permission_denied"}
    _ensure_schema(property)
    for index in range(property["furniture"].size() - 1, -1, -1):
        if str(property["furniture"][index].get("uid", "")) == uid:
            property["furniture"].remove_at(index)
            property["version"] = int(property.version) + 1
            return {"ok": true}
    return {"ok": false, "reason": "furniture_not_found"}

static func can_sell(property: Dictionary, seller_id: String, buyer_id: String, price: int) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property) or seller_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    _ensure_schema(property)
    expire_lease(property)
    if buyer_id.strip_edges().is_empty() or buyer_id == seller_id or price <= 0 or price > MAX_PRICE:
        return {"ok": false, "reason": "invalid_sale"}
    if not str(property.tenant_id).is_empty():
        return {"ok": false, "reason": "active_lease"}
    if not property.get("occupants", []).is_empty():
        return {"ok": false, "reason": "occupants_inside"}
    return {"ok": true}

static func _transfer_property_furniture_owner(property: Dictionary, seller_id: String, buyer_id: String) -> void:
    var placed: Array = property.get("furniture", [])
    for index in range(placed.size()):
        var piece: Dictionary = placed[index]
        var previous_owner := str(piece.get("purchased_by", piece.get("placed_by", seller_id)))
        if previous_owner == seller_id:
            piece["purchased_by"] = buyer_id
            placed[index] = piece
    property["furniture"] = placed

    var inventory: Array = property.get("furniture_inventory", [])
    var transferred: Array = []
    for entry_value in inventory:
        if not entry_value is Dictionary:
            continue
        var entry: Dictionary = entry_value.duplicate(true)
        var entry_owner := str(entry.get("owner_id", seller_id))
        if entry_owner == seller_id:
            entry["owner_id"] = buyer_id
        var item_id := str(entry.get("item_id", ""))
        var quantity := maxi(0, int(entry.get("quantity", 0)))
        if item_id.is_empty() or quantity <= 0:
            continue
        entry["quantity"] = quantity
        var merged := false
        for target_index in range(transferred.size()):
            if str(transferred[target_index].get("owner_id", "")) == str(entry.get("owner_id", "")) and str(transferred[target_index].get("item_id", "")) == item_id:
                transferred[target_index]["quantity"] = int(transferred[target_index].get("quantity", 0)) + maxi(0, int(entry.get("quantity", 0)))
                merged = true
                break
        if not merged:
            transferred.append(entry)
    property["furniture_inventory"] = transferred

static func transfer_sale(property: Dictionary, seller_id: String, buyer_id: String, price: int, accounts: Dictionary, method: String = "CASH") -> Dictionary:
    var check := can_sell(property, seller_id, buyer_id, price)
    if not bool(check.get("ok", false)):
        return check
    if method not in ["CASH", "BANK"]:
        return {"ok": false, "reason": "invalid_payment_method"}
    if not accounts.has(seller_id) or not accounts.has(buyer_id):
        return {"ok": false, "reason": "account_not_found"}
    if not accounts[seller_id] is Dictionary or not accounts[buyer_id] is Dictionary:
        return {"ok": false, "reason": "invalid_account"}
    var seller: Dictionary = accounts[seller_id]
    var buyer: Dictionary = accounts[buyer_id]
    var field := "cash" if method == "CASH" else "bank"
    var buyer_balance := int(buyer.get(field, 0))
    if buyer_balance < price:
        return {"ok": false, "reason": "insufficient_funds"}
    var seller_balance := int(seller.get(field, 0))
    # Both balances and property are mutated only after all validation passes.
    buyer[field] = buyer_balance - price
    seller[field] = seller_balance + price
    accounts[buyer_id] = buyer
    accounts[seller_id] = seller
    _transfer_property_furniture_owner(property, seller_id, buyer_id)
    property["owner_id"] = buyer_id
    property["keys"] = [buyer_id]
    property["owned"] = true
    property["tenant_id"] = ""
    property["lease_end_unix"] = 0
    property["locked"] = true
    property["is_open"] = false
    property["sale_listing"] = {"active": false, "asking_price": 0, "listed_at": 0}
    property["version"] = int(property.version) + 1
    var history: Array = property["sales_history"]
    history.append({"seller_id": seller_id, "buyer_id": buyer_id, "price": price, "method": method, "at": int(Time.get_unix_time_from_system())})
    property["sales_history"] = history
    return {"ok": true, "price": price, "buyer_balance": buyer_balance - price, "seller_balance": seller_balance + price}


static func _valid_utility_period(period_id: String) -> bool:
    var value := period_id.strip_edges()
    if value.length() != 7 or value.substr(4, 1) != "-":
        return false
    var year_text := value.substr(0, 4)
    var month_text := value.substr(5, 2)
    if year_text.length() != 4 or month_text.length() != 2 or not year_text.is_valid_int() or not month_text.is_valid_int():
        return false
    var year := int(year_text)
    var month := int(month_text)
    return year >= 2000 and year <= 9999 and month >= 1 and month <= 12

static func create_utility_bill(property: Dictionary, actor_id: String, period_id: String, electricity: int, water: int, service_fee: int = 0) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property):
        return {"ok": false, "reason": "property_not_found"}
    _ensure_schema(property)
    if actor_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    if not _valid_utility_period(period_id):
        return {"ok": false, "reason": "invalid_bill_period"}
    var normalized_period := period_id.strip_edges()
    if electricity < 0 or water < 0 or service_fee < 0 or electricity + water + service_fee <= 0:
        return {"ok": false, "reason": "invalid_bill"}
    var total := electricity + water + service_fee
    if total > MAX_RENT:
        return {"ok": false, "reason": "bill_limit"}
    var bills: Array = property.get("utility_bills", [])
    if bills.size() >= MAX_UTILITY_BILLS:
        return {"ok": false, "reason": "bill_limit"}
    for bill in bills:
        if str(bill.get("period_id", "")) == normalized_period:
            return {"ok": false, "reason": "period_already_billed"}
    bills.append({"period_id": normalized_period, "electricity": electricity, "water": water, "service_fee": service_fee, "total": total, "paid": false, "created_at": int(Time.get_unix_time_from_system())})
    property["utility_bills"] = bills
    property["version"] = int(property.get("version", 0)) + 1
    return {"ok": true, "total": total}

static func pay_utility_bill(property: Dictionary, payer_id: String, period_id: String, accounts: Dictionary) -> Dictionary:
    if not _valid_property(property) or not _is_owned(property):
        return {"ok": false, "reason": "property_not_found"}
    _ensure_schema(property)
    expire_lease(property)
    if payer_id != _owner_id(property) and payer_id != str(property.get("tenant_id", "")):
        return {"ok": false, "reason": "permission_denied"}
    if not accounts.has(payer_id) or not accounts[payer_id] is Dictionary:
        return {"ok": false, "reason": "account_not_found"}
    var bills: Array = property.get("utility_bills", [])
    for index in range(bills.size()):
        var bill: Dictionary = bills[index]
        if str(bill.get("period_id", "")) != period_id:
            continue
        if bool(bill.get("paid", false)):
            return {"ok": false, "reason": "already_paid"}
        var total := int(bill.get("total", 0))
        var account: Dictionary = accounts[payer_id]
        var cash := int(account.get("cash", 0))
        var bank := int(account.get("bank", 0))
        if total <= 0:
            return {"ok": false, "reason": "invalid_bill"}
        if cash < 0 or bank < 0:
            return {"ok": false, "reason": "invalid_account_balance"}
        if cash + bank < total:
            return {"ok": false, "reason": "insufficient_funds"}
        # Consume cash first, then only the remaining amount from the bank.
        # The bill flag and both balances are committed together after validation.
        var cash_used := mini(cash, total)
        var bank_used := total - cash_used
        account["cash"] = cash - cash_used
        account["bank"] = bank - bank_used
        accounts[payer_id] = account
        bill["paid"] = true
        bill["paid_by"] = payer_id
        bill["paid_at"] = int(Time.get_unix_time_from_system())
        bill["payment_breakdown"] = {"cash": cash_used, "bank": bank_used}
        bills[index] = bill
        property["utility_bills"] = bills
        property["version"] = int(property.get("version", 0)) + 1
        var method := "CASH" if bank_used == 0 else ("BANK" if cash_used == 0 else "CASH_AND_BANK")
        return {"ok": true, "amount": total, "cash_used": cash_used, "bank_used": bank_used, "cash_paid": cash_used, "bank_paid": bank_used, "payment_method": method}
    return {"ok": false, "reason": "bill_not_found"}

static func set_sale_listing(property: Dictionary, owner_id: String, asking_price: int) -> Dictionary:
    if not _valid_property(property) or owner_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    _ensure_schema(property)
    expire_lease(property)
    if asking_price <= 0 or asking_price > MAX_PRICE:
        return {"ok": false, "reason": "invalid_price"}
    if not str(property.get("tenant_id", "")).is_empty() or not property.get("occupants", []).is_empty():
        return {"ok": false, "reason": "property_in_use"}
    property["sale_listing"] = {"active": true, "asking_price": asking_price, "listed_at": int(Time.get_unix_time_from_system())}
    property["version"] = int(property.get("version", 0)) + 1
    return {"ok": true, "asking_price": asking_price}

static func cancel_sale_listing(property: Dictionary, owner_id: String) -> Dictionary:
    if not _valid_property(property) or owner_id != _owner_id(property):
        return {"ok": false, "reason": "permission_denied"}
    property["sale_listing"] = {"active": false, "asking_price": 0, "listed_at": 0}
    property["version"] = int(property.get("version", 0)) + 1
    return {"ok": true}

static func get_property_finance_summary(property: Dictionary) -> Dictionary:
    if not _valid_property(property):
        return {}
    _ensure_schema(property)
    var bills: Array = property.get("utility_bills", [])
    var unpaid := 0
    var paid := 0
    for bill in bills:
        var amount := int(bill.get("total", 0))
        if bool(bill.get("paid", false)):
            paid += amount
        else:
            unpaid += amount
    var listing: Dictionary = property.get("sale_listing", {})
    return {"owner_id": _owner_id(property), "tenant_id": str(property.get("tenant_id", "")), "rent_price": int(property.get("rent_price", 0)), "lease_end_unix": int(property.get("lease_end_unix", 0)), "unpaid_utilities": unpaid, "paid_utilities": paid, "active_sale_listing": bool(listing.get("active", false)), "asking_price": int(listing.get("asking_price", 0))}
