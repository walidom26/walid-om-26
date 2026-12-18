extends SceneTree
## Runtime tests for the purchasable and placeable property furniture catalogue.

const SYSTEM = preload("res://scripts/systems/property_system.gd")
const RENDERER = preload("res://scripts/systems/property_furniture_renderer.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var failures := 0
    var property := {"id":"FURNITURE-HOME","owned":true,"owner_id":"owner","keys":["owner"],"locked":true}
    var accounts := {"owner":{"cash":50000,"bank":50000}}
    var catalog: Array[Dictionary] = SYSTEM.get_furniture_catalog()
    _expect(catalog.size() >= 25, "catalog should contain at least 25 curated items", failures)
    for item in catalog:
        var path := str(item.get("scene", ""))
        _expect(not path.is_empty() and ResourceLoader.exists(path), "catalog model path should exist: " + path, failures)
        var packed := load(path) as PackedScene
        _expect(packed != null, "catalog model should import as PackedScene: " + path, failures)

    var purchased := SYSTEM.purchase_furniture(property, "owner", "SOFA_TUFTED_LEATHER", accounts, "CASH")
    _expect(bool(purchased.get("ok", false)), "owner should purchase catalog furniture", failures)
    _expect(int(accounts.owner.cash) == 31500, "purchase should debit the exact item price", failures)
    _expect(int(property.furniture_inventory[0].quantity) == 1, "purchased furniture should enter property inventory", failures)

    var placed := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1,0,1), 0.0)
    _expect(bool(placed.get("ok", false)), "owned furniture should be placeable in a valid room", failures)
    var uid := str(placed.get("uid", ""))
    _expect(property.furniture.size() == 1, "placement should persist one furniture record", failures)
    _expect(property.furniture_inventory.is_empty(), "placement should consume one inventory unit", failures)
    var overlap := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1.1,0,1.1), 0.0)
    _expect(str(overlap.get("reason", "")) == "furniture_not_owned", "cannot place a second unowned item", failures)
    var invalid_room := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "roof", Vector3.ZERO, 0.0)
    _expect(str(invalid_room.get("reason", "")) == "invalid_transform", "unknown room IDs must be rejected", failures)
    var repurchase := SYSTEM.purchase_furniture(property, "owner", "SOFA_TUFTED_LEATHER", accounts, "BANK")
    _expect(bool(repurchase.get("ok", false)), "owner should purchase a second furniture unit", failures)
    var overlap_after_buy := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1.2,0,1.2), 0.0)
    _expect(str(overlap_after_buy.get("reason", "")) == "placement_overlap", "nearby furniture placements should be rejected", failures)
    var moved := SYSTEM.move_furniture(property, "owner", uid, "bedroom", Vector3(-2,0,3), PI / 2.0)
    _expect(bool(moved.get("ok", false)), "furniture should move and rotate between rooms", failures)
    var placed_again := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(3,0,3), 0.0)
    _expect(bool(placed_again.get("ok", false)), "second unit should be placeable away from the first", failures)

    var renderer := RENDERER.new()
    root.add_child(renderer)
    renderer.configure(property)
    await process_frame
    _expect(renderer.get_visual_count() == 2, "3D renderer should instantiate all placed furniture models", failures)
    var removed := SYSTEM.remove_placed_furniture(property, "owner", uid)
    _expect(bool(removed.get("ok", false)), "removing a placed item should succeed", failures)
    _expect(not property.furniture_inventory.is_empty(), "removed furniture should return to inventory", failures)
    renderer.configure(property)
    await process_frame
    _expect(renderer.get_visual_count() == 1, "renderer rebuild should reflect removed furniture", failures)

    if failures == 0:
        print("[PropertyFurnitureTest] PASS")
        quit(0)
    else:
        push_error("[PropertyFurnitureTest] %d assertion(s) failed" % failures)
        quit(1)

func _expect(condition: bool, message: String, failures: int) -> void:
    if not condition:
        push_error("[PropertyFurnitureTest] " + message)
