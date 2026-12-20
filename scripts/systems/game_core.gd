extends Node

# Local prototype state only. This is NOT a secure multiplayer/server economy.
const SAVE_PATH := "user://wise_city_save.json"
const PROPERTY_SYSTEM = preload("res://scripts/systems/property_system.gd")
const PROPERTY_FURNITURE_RENDERER = preload("res://scripts/systems/property_furniture_renderer.gd")
const INVENTORY_SYSTEM = preload("res://scripts/systems/inventory_system.gd")
const DISPATCH_SYSTEM = preload("res://scripts/systems/dispatch_system.gd")
var profile := {"name":"Citizen", "cash":2500, "bank":10000, "job":"Unemployed", "faction":"Civilian", "rank":0, "police_rank":0, "police_unit":"", "police_on_duty":false, "leadership_role":"", "irc_badge":"", "police_on_leave":false, "leave_ends_at":0, "level":1, "xp":0, "last_spawn":[0.0,0.15,8.0], "owned_vehicles":[], "properties":[], "inventory":[], "wanted":0, "jail_seconds":0, "first_deposit_done":false}
var audit_log: Array[Dictionary] = []
var settings := {"look_sensitivity":1.0,"weapon_sensitivity":1.0,"taser_sensitivity":1.0,"graphics":"Balanced","language":"ar"}
var auction := {"active":false,"vehicle_id":"","seller":"","current_bid":0,"highest_bidder":"","ends_at":0,"bids":[]}
var dispatch_calls: Array[Dictionary] = []
var chat_history: Array[Dictionary] = []
var property_furniture_renderers: Dictionary = {}

func _ready() -> void:
    load_local()
    _migrate_property_identity()

func load_local() -> void:
    if not FileAccess.file_exists(SAVE_PATH):
        return
    var file := FileAccess.open(SAVE_PATH, FileAccess.READ)
    if file == null:
        return
    var parsed: Variant = JSON.parse_string(file.get_as_text())
    if parsed is Dictionary:
        if parsed.has("profile") and parsed.profile is Dictionary:
            for key in parsed.profile:
                profile[key] = parsed.profile[key]
        if parsed.has("settings") and parsed.settings is Dictionary:
            for key in parsed.settings:
                settings[key] = parsed.settings[key]
        if parsed.has("dispatch_calls") and parsed.dispatch_calls is Array:
            dispatch_calls = parsed.dispatch_calls
        if parsed.has("audit_log") and parsed.audit_log is Array:
            audit_log.assign(parsed.audit_log)
        if parsed.has("auction") and parsed.auction is Dictionary:
            auction = parsed.auction.duplicate(true)
            var auction_defaults := {"active":false,"vehicle_id":"","seller":"","current_bid":0,"highest_bidder":"","ends_at":0,"bids":[]}
            for key in auction_defaults:
                if not auction.has(key):
                    auction[key] = auction_defaults[key]
            var auction_bids: Variant = auction.get("bids", [])
            if not (auction_bids is Array):
                auction["bids"] = []
        if parsed.has("chat_history") and parsed.chat_history is Array:
            chat_history.clear()
            var first_chat_index := maxi(0, parsed.chat_history.size() - 300)
            for index in range(first_chat_index, parsed.chat_history.size()):
                var chat_item: Variant = parsed.chat_history[index]
                if chat_item is Dictionary:
                    chat_history.append(chat_item.duplicate(true))

func _migrate_property_identity() -> void:
    var legacy_id := str(profile.get("name", "Citizen")).strip_edges()
    var stable_id := str(profile.get("account_id", "")).strip_edges()
    if stable_id.is_empty():
        stable_id = str(profile.get("character_id", "")).strip_edges()
    if legacy_id.is_empty() or stable_id.is_empty() or legacy_id == stable_id:
        return
    var properties_value: Variant = profile.get("properties", [])
    if not properties_value is Array:
        return
    var changed := false
    var properties: Array = properties_value
    for property in properties:
        if not property is Dictionary:
            continue
        var property_changed := false
        if str(property.get("owner_id", "")) == legacy_id:
            property["owner_id"] = stable_id
            property_changed = true
        if str(property.get("tenant_id", "")) == legacy_id:
            property["tenant_id"] = stable_id
            property_changed = true
        var keys_value: Variant = property.get("keys", [])
        var keys: Array = keys_value if keys_value is Array else []
        if not keys_value is Array:
            property_changed = true
        for index in range(keys.size()):
            if str(keys[index]) == legacy_id:
                keys[index] = stable_id
                property_changed = true
        property["keys"] = keys
        var inventory_value: Variant = property.get("furniture_inventory", [])
        var inventory: Array = inventory_value if inventory_value is Array else []
        if not inventory_value is Array:
            property_changed = true
        for index in range(inventory.size()):
            if inventory[index] is Dictionary and str(inventory[index].get("owner_id", "")) == legacy_id:
                inventory[index]["owner_id"] = stable_id
                property_changed = true
        property["furniture_inventory"] = inventory
        var furniture_value: Variant = property.get("furniture", [])
        var furniture: Array = furniture_value if furniture_value is Array else []
        if not furniture_value is Array:
            property_changed = true
        for index in range(furniture.size()):
            if not furniture[index] is Dictionary:
                continue
            for owner_field in ["purchased_by", "placed_by"]:
                if str(furniture[index].get(owner_field, "")) == legacy_id:
                    furniture[index][owner_field] = stable_id
                    property_changed = true
        property["furniture"] = furniture
        if property_changed:
            property["version"] = int(property.get("version", 0)) + 1
            changed = true
    profile["properties"] = properties
    if changed:
        save_local()

func get_property_actor_id() -> String:
    return _property_actor_id()

func _property_actor_id() -> String:
    _migrate_property_identity()
    # Prefer immutable identity claims when the authenticated account flow supplies them.
    # Character name is retained only for legacy local saves without an account identifier.
    var account_id := str(profile.get("account_id", "")).strip_edges()
    if not account_id.is_empty():
        return account_id
    var character_id := str(profile.get("character_id", "")).strip_edges()
    if not character_id.is_empty():
        return character_id
    var legacy_name := str(profile.get("name", "Citizen")).strip_edges()
    return legacy_name if not legacy_name.is_empty() else "local_player"

func save_local() -> bool:
    var file := FileAccess.open(SAVE_PATH, FileAccess.WRITE)
    if file == null:
        return false
    file.store_string(JSON.stringify({"profile":profile,"settings":settings,"dispatch_calls":dispatch_calls,"audit_log":audit_log,"auction":auction,"chat_history":chat_history}, "\t"))
    return true

func add_audit(action: String, target: String = "local_player", reason: String = "") -> void:
    audit_log.append({"time":Time.get_datetime_string_from_system(),"actor":str(profile.get("name","Citizen")),"target":target,"action":action,"reason":reason})
    if audit_log.size() > 500:
        audit_log.pop_front()

func earn_cash(amount: int, reason: String) -> bool:
    if amount <= 0 or amount > 1000000:
        return false
    profile.cash = int(profile.get("cash",0)) + amount
    add_audit("cash +" + str(amount), str(profile.name), reason)
    save_local()
    return true

func spend_cash(amount: int, reason: String) -> bool:
    if amount <= 0 or int(profile.get("cash",0)) < amount:
        return false
    profile.cash = int(profile.cash) - amount
    add_audit("cash -" + str(amount), str(profile.name), reason)
    save_local()
    return true

func deposit(amount: int) -> bool:
    if amount <= 0 or int(profile.cash) < amount:
        return false
    profile.cash = int(profile.cash) - amount
    profile.bank = int(profile.bank) + amount
    add_audit("deposit " + str(amount))
    save_local()
    return true

func withdraw(amount: int) -> bool:
    if amount <= 0 or int(profile.bank) < amount:
        return false
    profile.bank = int(profile.bank) - amount
    profile.cash = int(profile.cash) + amount
    add_audit("withdraw " + str(amount))
    save_local()
    return true

func set_job(job_name: String) -> void:
    profile.job = job_name
    add_audit("job changed", str(profile.name), job_name)
    save_local()

func purchase_property(property_id: String, property_name: String, price: int, payment_method: String = "CASH") -> Dictionary:
    if property_id.strip_edges().is_empty() or price <= 0 or price > 2000000000:
        return {"ok":false,"reason":"invalid_property_or_price"}
    if payment_method not in ["CASH", "BANK"]:
        return {"ok":false,"reason":"invalid_payment_method"}
    var buyer_id := _property_actor_id()
    var properties: Array = profile.get("properties", []).duplicate(true)
    var target: Dictionary = {}
    for property in properties:
        if str(property.get("id", "")) == property_id:
            target = property
            break
    if target.is_empty():
        # New purchases must match the canonical property catalogue. The UI
        # cannot create arbitrary properties or submit a forged price.
        var catalogue_entry: Dictionary = PROPERTY_SYSTEM.get_catalog_entry(property_id)
        if catalogue_entry.is_empty():
            return {"ok":false,"reason":"property_not_in_catalogue"}
        if int(catalogue_entry.get("price", 0)) != price or str(catalogue_entry.get("name", "")) != property_name:
            return {"ok":false,"reason":"price_mismatch"}
        target = catalogue_entry.duplicate(true)
        target["owned"] = false
        target["public_access"] = false
        properties.append(target)
    else:
        # Existing save records must still match the canonical price.
        var catalogue_entry: Dictionary = PROPERTY_SYSTEM.get_catalog_entry(property_id)
        if catalogue_entry.is_empty():
            return {"ok":false,"reason":"property_not_in_catalogue"}
        if int(target.get("price", 0)) != price or price != int(catalogue_entry.get("price", 0)):
            return {"ok":false,"reason":"price_mismatch"}
        if bool(target.get("owned", false)):
            return {"ok":false,"reason":"owned"}
    var result: Dictionary
    if payment_method == "CASH":
        result = PROPERTY_SYSTEM.purchase(target, buyer_id, int(profile.get("cash", 0)))
        if bool(result.get("ok", false)):
            profile["cash"] = int(result.get("cash_after", profile.cash))
    else:
        var accounts := {buyer_id:{"cash":int(profile.get("cash", 0)),"bank":int(profile.get("bank", 0))}}
        result = PROPERTY_SYSTEM.purchase_with_accounts(target, buyer_id, accounts, "BANK")
        if bool(result.get("ok", false)):
            profile["bank"] = int(accounts[buyer_id].get("bank", profile.bank))
    if bool(result.get("ok", false)):
        profile["properties"] = properties
        add_audit("property purchased", property_id, property_name + " / " + payment_method)
    save_local()
    return result

func property_can_enter(property_id: String) -> bool:
    var player_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) == property_id:
            return PROPERTY_SYSTEM.can_enter(property, player_id)
    return false

func grant_property_key(property_id: String, target_player_id: String) -> Dictionary:
    var owner_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) == property_id:
            var result: Dictionary = PROPERTY_SYSTEM.grant_key(property, owner_id, target_player_id)
            if bool(result.get("ok", false)):
                add_audit("property key granted", property_id, target_player_id)
                save_local()
            return result
    return {"ok":false,"reason":"property_not_found"}

func revoke_property_key(property_id: String, target_player_id: String) -> Dictionary:
    var owner_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) == property_id:
            var result: Dictionary = PROPERTY_SYSTEM.revoke_key(property, owner_id, target_player_id)
            if bool(result.get("ok", false)):
                add_audit("property key revoked", property_id, target_player_id)
                save_local()
            return result
    return {"ok":false,"reason":"property_not_found"}

func get_property_finance(property_id: String) -> Dictionary:
    for property in profile.get("properties", []):
        if str(property.get("id", "")) == property_id:
            return PROPERTY_SYSTEM.get_property_finance_summary(property)
    return {}

func create_property_utility_bill(property_id: String, period_id: String, electricity: int, water: int, service_fee: int = 0) -> Dictionary:
    var owner_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.create_utility_bill(property, owner_id, period_id, electricity, water, service_fee)
        if bool(result.get("ok", false)):
            add_audit("property utility bill created", property_id, period_id)
            save_local()
        return result
    return {"ok": false, "reason": "property_not_found"}

func pay_property_utility_bill(property_id: String, period_id: String) -> Dictionary:
    var payer_id := _property_actor_id()
    var accounts := {payer_id: {"cash": int(profile.get("cash", 0)), "bank": int(profile.get("bank", 0))}}
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.pay_utility_bill(property, payer_id, period_id, accounts)
        if bool(result.get("ok", false)):
            profile["cash"] = int(accounts[payer_id].get("cash", profile.cash))
            profile["bank"] = int(accounts[payer_id].get("bank", profile.bank))
            add_audit("property utility paid", property_id, period_id)
            save_local()
        return result
    return {"ok": false, "reason": "property_not_found"}

func list_property_for_sale(property_id: String, asking_price: int) -> Dictionary:
    var owner_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.set_sale_listing(property, owner_id, asking_price)
        if bool(result.get("ok", false)):
            add_audit("property listed for sale", property_id, str(asking_price))
            save_local()
        return result
    return {"ok": false, "reason": "property_not_found"}

func unlist_property(property_id: String) -> Dictionary:
    var owner_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.cancel_sale_listing(property, owner_id)
        if bool(result.get("ok", false)):
            add_audit("property sale listing cancelled", property_id, "")
            save_local()
        return result
    return {"ok": false, "reason": "property_not_found"}


func attach_property_furniture_renderer(interior_root: Node3D, property_id: String) -> Node3D:
    if not is_instance_valid(interior_root):
        return null
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var previous := interior_root.get_node_or_null("PropertyFurnitureRenderer")
        if previous != null:
            interior_root.remove_child(previous)
            previous.queue_free()
        var renderer := PROPERTY_FURNITURE_RENDERER.new() as Node3D
        renderer.name = "PropertyFurnitureRenderer"
        interior_root.add_child(renderer)
        renderer.call("configure", property, _property_actor_id())
        renderer.property_changed.connect(save_local)
        property_furniture_renderers[property_id] = renderer
        return renderer
    return null

func begin_property_furniture_preview(property_id: String, item_id: String, room_id: String) -> Dictionary:
    var renderer: Variant = property_furniture_renderers.get(property_id)
    if not is_instance_valid(renderer):
        return {"ok": false, "reason": "editor_not_ready"}
    return renderer.begin_preview(item_id, room_id)

func rotate_property_furniture_preview(property_id: String, degrees: float = 15.0) -> bool:
    var renderer: Variant = property_furniture_renderers.get(property_id)
    if not is_instance_valid(renderer) or not renderer.is_preview_active():
        return false
    var result: Dictionary = renderer.rotate_preview(degrees)
    return bool(result.get("ok", false))

func change_property_furniture_preview_room(property_id: String, room_id: String) -> Dictionary:
    var renderer: Variant = property_furniture_renderers.get(property_id)
    if not is_instance_valid(renderer):
        return {"ok": false, "reason": "editor_not_ready"}
    return renderer.change_preview_room(room_id)

func scale_property_furniture_preview(property_id: String, delta: float = 0.1) -> Dictionary:
    var renderer: Variant = property_furniture_renderers.get(property_id)
    if not is_instance_valid(renderer):
        return {"ok": false, "reason": "editor_not_ready"}
    return renderer.adjust_preview_scale(delta)
func confirm_property_furniture_preview(property_id: String) -> Dictionary:
    var renderer: Variant = property_furniture_renderers.get(property_id)
    if not is_instance_valid(renderer):
        return {"ok": false, "reason": "editor_not_ready"}
    return renderer.confirm_preview()

func cancel_property_furniture_preview(property_id: String) -> void:
    var renderer: Variant = property_furniture_renderers.get(property_id)
    if is_instance_valid(renderer):
        renderer.cancel_preview()
func _refresh_property_furniture_renderer(property_id: String) -> void:
    var renderer: Variant = property_furniture_renderers.get(property_id)
    if is_instance_valid(renderer):
        renderer.rebuild()

func purchase_property_furniture(property_id: String, item_id: String, payment_method: String = "CASH") -> Dictionary:
    var actor_id := _property_actor_id()
    var accounts := {actor_id: {"cash": int(profile.get("cash", 0)), "bank": int(profile.get("bank", 0))}}
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.purchase_furniture(property, actor_id, item_id, accounts, payment_method)
        if bool(result.get("ok", false)):
            profile["cash"] = int(accounts[actor_id].get("cash", profile.cash))
            profile["bank"] = int(accounts[actor_id].get("bank", profile.bank))
            add_audit("property furniture purchased", property_id, item_id)
            save_local()
        return result
    return {"ok": false, "reason": "property_not_found"}

func place_property_furniture(property_id: String, item_id: String, room_id: String, local_position: Vector3, rotation_y: float, scale_value: float = 1.0) -> Dictionary:
    var actor_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.place_purchased_furniture(property, actor_id, item_id, room_id, local_position, rotation_y, scale_value)
        if bool(result.get("ok", false)):
            add_audit("property furniture placed", property_id, item_id + " / " + room_id)
            save_local()
            _refresh_property_furniture_renderer(property_id)
        return result
    return {"ok": false, "reason": "property_not_found"}

func move_property_furniture(property_id: String, furniture_uid: String, room_id: String, local_position: Vector3, rotation_y: float, scale_value: float = 1.0) -> Dictionary:
    var actor_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.move_furniture(property, actor_id, furniture_uid, room_id, local_position, rotation_y, scale_value)
        if bool(result.get("ok", false)):
            add_audit("property furniture moved", property_id, furniture_uid)
            save_local()
            _refresh_property_furniture_renderer(property_id)
        return result
    return {"ok": false, "reason": "property_not_found"}

func remove_property_furniture(property_id: String, furniture_uid: String) -> Dictionary:
    var actor_id := _property_actor_id()
    for property in profile.get("properties", []):
        if str(property.get("id", "")) != property_id:
            continue
        var result: Dictionary = PROPERTY_SYSTEM.remove_placed_furniture(property, actor_id, furniture_uid)
        if bool(result.get("ok", false)):
            add_audit("property furniture removed", property_id, furniture_uid)
            save_local()
            _refresh_property_furniture_renderer(property_id)
        return result
    return {"ok": false, "reason": "property_not_found"}

func add_inventory_item(item_id: String, quantity: int = 1) -> bool:
    var inventory: Array = profile.get("inventory", [])
    var added := INVENTORY_SYSTEM.add_item(inventory, item_id, quantity)
    if added:
        profile.inventory = inventory
        add_audit("inventory add", item_id, str(quantity))
        save_local()
    return added

func use_inventory_item(item_id: String, quantity: int = 1) -> bool:
    var inventory: Array = profile.get("inventory", [])
    var used := INVENTORY_SYSTEM.remove_item(inventory, item_id, quantity)
    if used:
        profile.inventory = inventory
        add_audit("inventory use", item_id, str(quantity))
        save_local()
    return used

func apply_faction(faction_name: String) -> void:
    # SWAT is a Police unit, not an independent faction. Civil Protection is intentionally omitted.
    var allowed := ["Civilian", "Police", "Army", "Republican Guard", "EMS", "Mechanic", "Taxi", "Media", "Government", "Gang"]
    if faction_name not in allowed:
        return
    profile.faction = faction_name
    add_audit("faction selected", str(profile.name), faction_name)
    save_local()

func create_dispatch(kind: String, location: Vector3, details: String) -> int:
    var call_id: int = DISPATCH_SYSTEM.create_call(dispatch_calls, kind, location, str(profile.get("name", "Citizen")), details)
    if call_id < 0:
        return -1
    add_audit("dispatch created", str(call_id), kind)
    save_local()
    return call_id

func accept_dispatch(call_id: int, unit_name: String) -> bool:
    var accepted := DISPATCH_SYSTEM.accept_call(dispatch_calls, call_id, unit_name, ["مساعدة مدنية", "medical", "repair", "taxi"])
    if accepted:
        add_audit("dispatch accepted", str(call_id), unit_name)
        save_local()
    return accepted

func close_dispatch(call_id: int, unit_name: String) -> bool:
    var closed := DISPATCH_SYSTEM.close_call(dispatch_calls, call_id, unit_name)
    if closed:
        add_audit("dispatch closed", str(call_id), unit_name)
        save_local()
    return closed

func add_chat(channel: String, sender: String, message: String) -> void:
    if message.strip_edges().is_empty() or message.length() > 350:
        return
    chat_history.append({"channel":channel,"sender":sender,"message":message,"time":Time.get_datetime_string_from_system()})
    if chat_history.size() > 300:
        chat_history.pop_front()
    save_local()

func start_auction(vehicle_id: String, seller: String, starting_bid: int, duration_seconds: int) -> bool:
    if bool(auction.active) or vehicle_id.is_empty() or starting_bid < 1 or duration_seconds < 60:
        return false
    auction = {"active":true,"vehicle_id":vehicle_id,"seller":seller,"current_bid":starting_bid,"highest_bidder":"","ends_at":Time.get_unix_time_from_system()+duration_seconds,"bids":[]}
    add_audit("auction started", vehicle_id, seller)
    save_local()
    return true

func place_auction_bid(bidder: String, amount: int, minimum_increment: int = 100) -> bool:
    if not bool(auction.active) or bidder == str(auction.seller) or Time.get_unix_time_from_system() >= int(auction.ends_at):
        return false
    var minimum := int(auction.current_bid) if str(auction.highest_bidder).is_empty() else int(auction.current_bid) + minimum_increment
    if amount < minimum:
        return false
    auction.current_bid = amount
    auction.highest_bidder = bidder
    auction.bids.append({"bidder":bidder,"amount":amount,"time":Time.get_datetime_string_from_system()})
    add_audit("auction bid", str(auction.vehicle_id), bidder + ":" + str(amount))
    save_local()
    return true

func finish_auction() -> Dictionary:
    if not bool(auction.active) or Time.get_unix_time_from_system() < int(auction.ends_at):
        return {}
    auction.active = false
    var result := {"vehicle_id":auction.vehicle_id,"seller":auction.seller,"winner":auction.highest_bidder,"price":auction.current_bid}
    add_audit("auction finished", str(auction.vehicle_id), JSON.stringify(result))
    save_local()
    return result

func admin_action(actor: String, target: String, action: String, reason: String) -> bool:
    # Local demo permission only. Production admin authority MUST be verified by a trusted server.
    if actor != "walid om" or reason.strip_edges().is_empty():
        return false
    add_audit("ADMIN " + action, target, reason)
    save_local()
    return true
