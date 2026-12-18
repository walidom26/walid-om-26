extends SceneTree
## Runtime tests for the purchasable and placeable property furniture catalogue.

const SYSTEM = preload("res://scripts/systems/property_system.gd")
const RENDERER = preload("res://scripts/systems/property_furniture_renderer.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var property := {"id":"FURNITURE-HOME","owned":true,"owner_id":"owner","keys":["owner"],"locked":true}
    var accounts := {"owner":{"cash":50000,"bank":50000}}
    var catalog: Array[Dictionary] = SYSTEM.get_furniture_catalog()
    _expect(catalog.size() >= 25, "catalog should contain at least 25 curated items")
    for item in catalog:
        var path := str(item.get("scene", ""))
        _expect(not path.is_empty() and ResourceLoader.exists(path), "catalog model path should exist: " + path)
        var packed := load(path) as PackedScene
        _expect(packed != null, "catalog model should import as PackedScene: " + path)

    var purchased := SYSTEM.purchase_furniture(property, "owner", "SOFA_TUFTED_LEATHER", accounts, "CASH")
    _expect(bool(purchased.get("ok", false)), "owner should purchase catalog furniture")
    _expect(int(accounts.owner.cash) == 31500, "purchase should debit the exact item price")
    _expect(int(property.furniture_inventory[0].quantity) == 1, "purchased furniture should enter property inventory")

    var placed := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1,0,1), 0.0)
    _expect(bool(placed.get("ok", false)), "owned furniture should be placeable in a valid room")
    var uid := str(placed.get("uid", ""))
    _expect(property.furniture.size() == 1, "placement should persist one furniture record")
    _expect(property.furniture_inventory.is_empty(), "placement should consume one inventory unit")
    var overlap := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1.1,0,1.1), 0.0)
    _expect(str(overlap.get("reason", "")) == "furniture_not_owned", "cannot place a second unowned item")
    var invalid_room := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "roof", Vector3.ZERO, 0.0)
    _expect(str(invalid_room.get("reason", "")) == "invalid_transform", "unknown room IDs must be rejected")
    var repurchase := SYSTEM.purchase_furniture(property, "owner", "SOFA_TUFTED_LEATHER", accounts, "BANK")
    _expect(bool(repurchase.get("ok", false)), "owner should purchase a second furniture unit")
    var overlap_after_buy := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(1.2,0,1.2), 0.0)
    _expect(str(overlap_after_buy.get("reason", "")) == "placement_overlap", "nearby furniture placements should be rejected")
    var moved := SYSTEM.move_furniture(property, "owner", uid, "bedroom", Vector3(-2,0,3), PI / 2.0)
    _expect(bool(moved.get("ok", false)), "furniture should move and rotate between rooms")
    var placed_again := SYSTEM.place_purchased_furniture(property, "owner", "SOFA_TUFTED_LEATHER", "living_room", Vector3(3,0,3), 0.0)
    _expect(bool(placed_again.get("ok", false)), "second unit should be placeable away from the first")

    var renderer := RENDERER.new()
    root.add_child(renderer)
    renderer.call("configure", property)
    await process_frame
    _expect(int(renderer.call("get_visual_count")) == 2, "3D renderer should instantiate all placed furniture models")
    var removed := SYSTEM.remove_placed_furniture(property, "owner", uid)
    _expect(bool(removed.get("ok", false)), "removing a placed item should succeed")
    _expect(not property.furniture_inventory.is_empty(), "removed furniture should return to inventory")
    renderer.configure(property)
    await process_frame
    _expect(renderer.get_visual_count() == 1, "renderer rebuild should reflect removed furniture")

    if _failures == 0:
        print("[PropertyFurnitureTest] PASS")
        quit(0)
    else:
        push_error("[PropertyFurnitureTest] %d assertion(s) failed" % _failures)
        quit(1)

var _failures := 0

func _expect(condition: bool, message: String) -> void:
    if not condition:
        _failures += 1
        push_error("[PropertyFurnitureTest] FAIL: " + message)
