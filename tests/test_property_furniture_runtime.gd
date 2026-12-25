extends SceneTree
## Runtime tests for the purchasable and placeable property furniture catalogue.

const SYSTEM = preload("res://scripts/systems/property_system.gd")
const RENDERER = preload("res://scripts/systems/property_furniture_renderer.gd")
const TOUCH_STUDIO = preload("res://scripts/ui/property_furniture_touch_studio.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var property := {"id":"FURNITURE-HOME","owned":true,"owner_id":"owner","keys":["owner"],"locked":true}
    var accounts := {"owner":{"cash":50000,"bank":50000}}
    var out_of_bounds := SYSTEM.validate_furniture_placement(property, "SOFA_TUFTED_LEATHER", "living_room", Vector3(3.5,0,0), 0.0)
    _expect(str(out_of_bounds.get("reason", "")) == "outside_room_bounds", "large furniture must stay inside the actual room footprint")
    var tiny_room := {"id":"TINY-ROOM","owned":true,"owner_id":"owner","keys":["owner"],"locked":true,"room_dimensions":{"living_room":[2.0,2.0]}}
    var tiny_room_check := SYSTEM.validate_furniture_placement(tiny_room, "SOFA_TUFTED_LEATHER", "living_room", Vector3.ZERO, 0.0)
    _expect(str(tiny_room_check.get("reason", "")) == "outside_room_bounds", "room-specific dimensions must override defaults")
    var infinite_room := {"id":"INFINITE-ROOM","owned":true,"owner_id":"owner","keys":["owner"],"locked":true,"room_dimensions":{"living_room":Vector2(INF, 2.0)}}
    var infinite_room_check := SYSTEM.validate_furniture_placement(infinite_room, "SOFA_TUFTED_LEATHER", "living_room", Vector3(3.5,0,0), 0.0)
    _expect(str(infinite_room_check.get("reason", "")) == "outside_room_bounds", "non-finite custom Vector2 dimensions must fall back to safe defaults")
    var laptop_edge_check := SYSTEM.validate_furniture_placement(property, "LAPTOP_CLASSIC", "office", Vector3(2.0,0,0), 0.0)
    _expect(bool(laptop_edge_check.get("ok", false)), "asset-specific laptop footprint should fit near the office wall")
    var catalog: Array[Dictionary] = SYSTEM.get_furniture_catalog()
    _expect(catalog.size() >= 64, "catalog should contain at least 64 verified furniture, electronics and decor items")
    var seen_item_ids := {}
    for item in catalog:
        var item_id := str(item.get("id", ""))
        _expect(not item_id.is_empty() and not seen_item_ids.has(item_id), "catalog item IDs must be non-empty and unique: " + item_id)
        seen_item_ids[item_id] = true
        _expect(str(item.get("room", "")) in SYSTEM.FURNITURE_ROOM_IDS, "catalog item should target a supported room: " + item_id)
        var category := str(item.get("category", ""))
        _expect(SYSTEM.FURNITURE_FOOTPRINTS.has(category), "catalog category needs a placement footprint: " + category)
        if item.has("footprint"):
            var asset_footprint: Vector2 = item.get("footprint")
            _expect(asset_footprint.x > 0.0 and asset_footprint.y > 0.0, "asset footprint dimensions must be positive: " + item_id)
        _expect(int(item.get("price", 0)) > 0, "catalog price must be positive: " + item_id)
        var path := str(item.get("scene", ""))
        _expect(not path.is_empty() and FileAccess.file_exists(path), "catalog model source file should exist: " + path)
        # Android CI already imports and audits every project resource.
        # Loading every GLB synchronously here repeats that work and can stall
        # the headless runner while dozens of large scenes import serially.
        # The renderer below still loads and instantiates a real PackedScene;
        # this loop verifies every catalogue path and its metadata.

    var purchased := SYSTEM.purchase_furniture(property, "owner", "SOFA_TUFTED_LEATHER", accounts, "CASH")
    _expect(bool(purchased.get("ok", false)), "owner should purchase catalog furniture")
    _expect(int(accounts.owner.cash) == 31500, "purchase should debit the exact item price")
    _expect(int(property.furniture_inventory[0].quantity) == 1, "purchased furniture should enter property inventory")

    var placed := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1,0,1), 0.0)
    _expect(bool(placed.get("ok", false)), "owned furniture should be placeable in a valid room")
    var uid := str(placed.get("uid", ""))
    _expect(property.furniture.size() == 1, "placement should persist one furniture record")
    _expect(property.furniture_inventory.is_empty(), "placement should consume one inventory unit")
    var overlap := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(-2.5,0,-2.0), 0.0)
    _expect(str(overlap.get("reason", "")) == "furniture_not_owned", "cannot place a second unowned item")
    var invalid_room := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "roof", Vector3.ZERO, 0.0)
    _expect(str(invalid_room.get("reason", "")) == "invalid_transform", "unknown room IDs must be rejected")
    var repurchase := SYSTEM.purchase_furniture(property, "owner", "SOFA_TUFTED_LEATHER", accounts, "BANK")
    _expect(bool(repurchase.get("ok", false)), "owner should purchase a second furniture unit")
    var overlap_after_buy := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1.2,0,1.2), 0.0)
    _expect(str(overlap_after_buy.get("reason", "")) == "placement_overlap", "nearby furniture placements should be rejected")
    var moved := SYSTEM.move_furniture(property, "owner", uid, "bedroom", Vector3(-2,0,1.5), PI / 2.0)
    _expect(bool(moved.get("ok", false)), "furniture should move and rotate between rooms")
    var placed_again := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(2.5,0,2.5), 0.0)
    _expect(bool(placed_again.get("ok", false)), "second unit should be placeable away from the first")

    var renderer := RENDERER.new()
    root.add_child(renderer)
    renderer.call("configure", property, "owner")
    await process_frame
    _expect(int(renderer.call("get_visual_count")) == 2, "3D renderer should instantiate all placed furniture models")
    var removed := SYSTEM.remove_placed_furniture(property, "owner", uid)
    _expect(bool(removed.get("ok", false)), "removing a placed item should succeed")
    _expect(not property.furniture_inventory.is_empty(), "removed furniture should return to inventory")
    renderer.configure(property, "owner")
    await process_frame
    _expect(renderer.get_visual_count() == 1, "renderer rebuild should reflect removed furniture")

    # Rebuild must preserve interior room anchors and keep room-local transforms.
    var living_room := Node3D.new()
    living_room.name = "Room_living_room"
    renderer.add_child(living_room)
    renderer.configure(property, "owner")
    await process_frame
    _expect(renderer.get_node_or_null("Room_living_room") == living_room, "renderer rebuild must preserve room anchors")
    _expect(renderer.get_visual_count() == 1, "renderer should still instantiate furniture after room rebuild")

    # The real touch studio must build a scrollable control surface so compact
    # Android landscape screens can reach every furniture action.
    var touch_camera := Camera3D.new()
    root.add_child(touch_camera)
    var touch_studio := TOUCH_STUDIO.new()
    root.add_child(touch_studio)
    touch_studio.configure(root, "FURNITURE-HOME", renderer, touch_camera)
    await process_frame
    var touch_panel := touch_studio.get_node_or_null("PropertyTouchStudioPanel") as PanelContainer
    _expect(touch_panel != null, "touch studio should create its premium control panel")
    _expect(touch_panel != null and touch_panel.get_node_or_null("MarginContainer/FurnitureStudioScroll") is ScrollContainer, "touch studio controls must be scrollable on short screens")
    _expect(touch_panel != null and touch_panel.size.x <= 360.0, "touch studio panel width must remain phone-friendly")
    touch_studio.queue_free()
    touch_camera.queue_free()
    await process_frame

    # Ghost placement must not consume inventory until the user confirms.
    var stock_before_preview := int(property.furniture_inventory[0].get("quantity", 0))
    var preview_started := renderer.begin_preview("SOFA_TUFTED_LEATHER", "living_room")
    _expect(bool(preview_started.get("ok", false)), "touch editor should start a furniture ghost preview")
    var preview_transform := renderer.set_preview_transform("living_room", Vector3(-1.5,0,-1.5), PI / 4.0, 1.0)
    _expect(bool(preview_transform.get("ok", false)), "preview should accept a valid room-local transform")
    var room_change := renderer.change_preview_room("bedroom")
    _expect(bool(room_change.get("ok", false)), "preview should move to the selected room")
    var scale_change := renderer.adjust_preview_scale(0.1)
    _expect(bool(scale_change.get("ok", false)), "preview scale should be adjustable within safe limits")
    _expect(is_equal_approx(float(scale_change.get("scale", 0.0)), 1.1), "preview scale should change by the requested step")
    var rotation_change := renderer.rotate_preview(15.0)
    _expect(bool(rotation_change.get("ok", false)), "preview rotation should pass the same room-footprint validation as placement")
    var rotation_after_valid := float(rotation_change.get("rotation_y", -1.0))
    var invalid_rotation := renderer.rotate_preview(INF)
    _expect(str(invalid_rotation.get("reason", "")) == "invalid_rotation", "non-finite rotation increments must be rejected")
    _expect(is_equal_approx(renderer._preview_rotation, rotation_after_valid), "rejected rotation must leave the last valid preview transform unchanged")
    var scale_limit := renderer.set_preview_transform("bedroom", Vector3(-1.5,0,-1.5), PI / 4.0, 1.6)
    _expect(str(scale_limit.get("reason", "")) == "invalid_transform", "preview must reject scale beyond the configured maximum")
    _expect(int(property.furniture_inventory[0].get("quantity", 0)) == stock_before_preview, "preview must not consume inventory")
    var preview_commit := renderer.confirm_preview()
    _expect(bool(preview_commit.get("ok", false)), "confirming preview should place the owned furniture")
    _expect(_inventory_quantity(property, "SOFA_TUFTED_LEATHER", "owner") == stock_before_preview - 1, "confirmed preview should consume exactly one inventory unit, including an empty inventory after the last unit")
    _expect(not renderer.is_preview_active(), "successful confirmation should close preview")
    _expect(bool(renderer.begin_preview("SOFA_TUFTED_LEATHER", "living_room").get("ok", false)), "preview should be reusable after confirmation")
    renderer.cancel_preview()
    _expect(not renderer.is_preview_active(), "cancel should discard the ghost without placement")

    # Tenant furniture is a separate ownership stack from landlord furniture.
    var rental := {"id":"RENTAL-HOME","owned":true,"owner_id":"landlord","tenant_id":"tenant","keys":["landlord","tenant"],"locked":true}
    var rental_accounts := {
        "landlord":{"cash":50000,"bank":50000},
        "tenant":{"cash":50000,"bank":50000}
    }
    var landlord_buy := SYSTEM.purchase_furniture(rental, "landlord", "SOFA_TUFTED_LEATHER", rental_accounts, "CASH")
    _expect(bool(landlord_buy.get("ok", false)), "landlord should buy furniture")
    var landlord_place := SYSTEM.place_purchased_furniture(rental, "landlord", "SOFA_TUFTED_LEATHER", "living_room", Vector3(-2.5,0,0), 0.0)
    _expect(bool(landlord_place.get("ok", false)), "landlord furniture should be placeable")
    var tenant_buy := SYSTEM.purchase_furniture(rental, "tenant", "SOFA_TUFTED_LEATHER", rental_accounts, "CASH")
    _expect(bool(tenant_buy.get("ok", false)), "tenant should be able to buy personal furniture")
    var tenant_place := SYSTEM.place_purchased_furniture(rental, "tenant", "SOFA_TUFTED_LEATHER", "living_room", Vector3(2.5,0,0), 0.0)
    _expect(bool(tenant_place.get("ok", false)), "tenant should place only their purchased furniture")
    var landlord_piece_uid := str(landlord_place.get("uid", ""))
    var tenant_piece_uid := str(tenant_place.get("uid", ""))
    var tenant_steal := SYSTEM.remove_placed_furniture(rental, "tenant", landlord_piece_uid)
    _expect(str(tenant_steal.get("reason", "")) == "furniture_owner_mismatch", "tenant must not remove landlord furniture")
    var landlord_move_tenant_piece := SYSTEM.move_furniture(rental, "landlord", tenant_piece_uid, "bedroom", Vector3(0,0,1.5), 0.0)
    _expect(bool(landlord_move_tenant_piece.get("ok", false)), "landlord may manage room layout without changing tenant item ownership")
    var tenant_remove := SYSTEM.remove_placed_furniture(rental, "tenant", tenant_piece_uid)
    _expect(bool(tenant_remove.get("ok", false)), "tenant should recover their own furniture")
    var owner_cannot_place_tenant_stock := SYSTEM.place_purchased_furniture(rental, "landlord", "SOFA_TUFTED_LEATHER", "bedroom", Vector3(0,0,-1.5), 0.0)
    _expect(str(owner_cannot_place_tenant_stock.get("reason", "")) == "furniture_not_owned", "tenant inventory must not be spendable by landlord")

    # A property sale transfers the attached furniture and stored furniture stock to the new owner.
    var sale_property := {"id":"SALE-HOME","owned":true,"owner_id":"seller","keys":["seller"],"locked":true}
    var sale_accounts := {"seller":{"cash":50000,"bank":0},"buyer":{"cash":10000,"bank":0}}
    _expect(bool(SYSTEM.purchase_furniture(sale_property, "seller", "SOFA_TUFTED_LEATHER", sale_accounts, "CASH").get("ok", false)), "seller should purchase furniture before sale")
    _expect(bool(SYSTEM.purchase_furniture(sale_property, "seller", "SOFA_TUFTED_LEATHER", sale_accounts, "CASH").get("ok", false)), "seller should be able to keep an unplaced furniture item in stock")
    var sale_piece := SYSTEM.place_purchased_furniture(sale_property, "seller", "SOFA_TUFTED_LEATHER", "living_room", Vector3(-2,0,-1), 0.0)
    _expect(bool(sale_piece.get("ok", false)), "seller should place a furniture item before sale")
    var failed_sale_property: Dictionary = sale_property.duplicate(true)
    var failed_sale_accounts: Dictionary = sale_accounts.duplicate(true)
    failed_sale_accounts["buyer"]["cash"] = 0
    var failed_sale := SYSTEM.transfer_sale(failed_sale_property, "seller", "buyer", 2000, failed_sale_accounts, "CASH")
    _expect(str(failed_sale.get("reason", "")) == "insufficient_funds", "sale must reject a buyer without enough funds")
    _expect(str(failed_sale_property.get("owner_id", "")) == "seller", "failed sale must not change property ownership")
    _expect(int(failed_sale_accounts.buyer.cash) == 0 and int(failed_sale_accounts.seller.cash) == int(sale_accounts.seller.cash), "failed sale must not mutate either account")
    var sold := SYSTEM.transfer_sale(sale_property, "seller", "buyer", 2000, sale_accounts, "CASH")
    _expect(bool(sold.get("ok", false)), "sale should transfer the property")
    _expect(str(sale_property.get("owner_id", "")) == "buyer", "buyer should become the property owner")
    _expect(sale_property.get("keys", []) == ["buyer"], "old keys must be revoked and the buyer must receive the only key")
    _expect(str(sale_property.get("tenant_id", "")) == "", "property sale must clear stale tenant identity")
    _expect(not bool(sale_property.get("sale_listing", {}).get("active", true)), "completed sale must close its sale listing")
    _expect(str(sale_property.furniture[0].get("purchased_by", "")) == "buyer", "attached furniture ownership should transfer with the property")
    _expect(str(sale_property.furniture_inventory[0].get("owner_id", "")) == "buyer", "unplaced furniture inventory should transfer with the property")
    var former_owner_remove := SYSTEM.remove_placed_furniture(sale_property, "seller", str(sale_piece.get("uid", "")))
    _expect(str(former_owner_remove.get("reason", "")) == "permission_denied", "former owner must lose access after sale")
    var buyer_remove := SYSTEM.remove_placed_furniture(sale_property, "buyer", str(sale_piece.get("uid", "")))
    _expect(bool(buyer_remove.get("ok", false)), "new owner should manage transferred furniture")
    _expect(str(sale_property.furniture_inventory[0].get("owner_id", "")) == "buyer", "removed furniture should return to the new owner's inventory")

    if _failures == 0:
        print("[PropertyFurnitureTest] PASS")
        quit(0)
    else:
        push_error("[PropertyFurnitureTest] %d assertion(s) failed" % _failures)
        quit(1)

var _failures := 0

func _inventory_quantity(property: Dictionary, item_id: String, owner_id: String) -> int:
    var total := 0
    var inventory: Variant = property.get("furniture_inventory", [])
    if inventory is Array:
        for entry in inventory:
            if entry is Dictionary and str(entry.get("item_id", "")) == item_id and str(entry.get("owner_id", "owner")) == owner_id:
                total += maxi(0, int(entry.get("quantity", 0)))
    return total

func _expect(condition: bool, message: String) -> void:
    if not condition:
        _failures += 1
        push_error("[PropertyFurnitureTest] FAIL: " + message)
