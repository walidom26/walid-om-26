extends SceneTree
## Runtime regression tests for the integrated property-domain rules.

const SYSTEM = preload("res://scripts/systems/property_system.gd")

func _initialize() -> void:
    call_deferred("_run")

func _run() -> void:
    var property := {"id":"APT-TEST","name":"Test Apartment","price":5000,"owned":false,"public_access":false}
    var result := SYSTEM.purchase(property, "player_1", 6000)
    _expect(bool(result.get("ok", false)), "cash purchase should succeed")
    _expect(int(result.get("cash_after", -1)) == 1000, "cash balance should be reduced")
    _expect(str(property.get("owner_id", "")) == "player_1", "owner should be assigned")
    _expect(SYSTEM.can_enter(property, "player_1"), "owner should enter")
    _expect(not SYSTEM.can_enter(property, "player_2"), "stranger must not enter locked property")

    var denied := SYSTEM.grant_key(property, "player_2", "player_3")
    _expect(not bool(denied.get("ok", false)), "non-owner must not grant keys")
    var granted := SYSTEM.grant_key(property, "player_1", "player_2")
    _expect(bool(granted.get("ok", false)), "owner should grant key")
    _expect(SYSTEM.can_enter(property, "player_2"), "key holder should enter")
    _expect(bool(SYSTEM.revoke_key(property, "player_1", "player_2").get("ok", false)), "owner should revoke key")
    _expect(not SYSTEM.can_enter(property, "player_2"), "revoked key must stop working")

    var accounts := {
        "player_3":{"cash":10000,"bank":20000},
        "player_1":{"cash":1000,"bank":0}
    }
    var bank_property := {"id":"VILLA-TEST","price":12000,"owned":false}
    var bank_buy := SYSTEM.purchase_with_accounts(bank_property, "player_3", accounts, "BANK")
    _expect(bool(bank_buy.get("ok", false)), "bank purchase should succeed")
    _expect(int(accounts.player_3.bank) == 8000, "bank purchase should debit bank")

    var poor_property := {"id":"POOR-TEST","price":999999,"owned":false}
    var poor_buy := SYSTEM.purchase_with_accounts(poor_property, "player_3", accounts, "CASH")
    _expect(not bool(poor_buy.get("ok", false)), "insufficient funds must fail")
    _expect(not bool(poor_property.get("owned", false)), "failed purchase must not transfer ownership")

    var lease_property := {"id":"LEASE-TEST","price":3000,"owned":true,"owner_id":"owner"}
    var lease_accounts := {"tenant":{"cash":5000,"bank":0}}
    var lease := SYSTEM.create_lease(lease_property, "owner", "tenant", 1000, 60, lease_accounts)
    _expect(bool(lease.get("ok", false)), "valid lease should succeed")
    _expect(int(lease_accounts.tenant.cash) == 4000, "rent should be charged")
    _expect(str(lease_property.tenant_id) == "tenant", "tenant should be assigned")
    _expect(SYSTEM.can_enter(lease_property, "tenant"), "tenant should enter")
    _expect(SYSTEM.expire_lease(lease_property, int(lease.lease_end_unix)), "expired lease should clean up")
    _expect(str(lease_property.tenant_id).is_empty(), "expired tenant should be removed")

    var warrant_property := {"id":"WARRANT-TEST","owned":true,"owner_id":"owner"}
    var warrant := SYSTEM.issue_warrant(warrant_property, "officer", "Police", 9, "Court approved search warrant", 30)
    _expect(bool(warrant.get("ok", false)), "authorized officer should issue warrant")
    _expect(SYSTEM.can_search(warrant_property, "Police"), "active warrant should authorize search")
    var denied_warrant := SYSTEM.issue_warrant(warrant_property, "junior", "Police", 2, "Court approved search warrant", 30)
    _expect(not bool(denied_warrant.get("ok", false)), "low rank must not issue warrant")

    var catalog := {"SOFA":{"scene":"res://assets/models/user_pack/vinish_interior_furniture/sofas/two-seat-sofa.glb"}}
    var furniture := SYSTEM.add_furniture(warrant_property, "owner", "SOFA", Vector3(1, 0, 2), 0.5, catalog)
    _expect(bool(furniture.get("ok", false)), "owner should place catalog furniture")
    _expect(bool(SYSTEM.remove_furniture(warrant_property, "owner", str(furniture.get("uid", ""))).get("ok", false)), "owner should remove furniture")

    var sale_property := {"id":"SALE-TEST","owned":true,"owner_id":"seller","keys":["seller"],"occupants":[]}
    var sale_accounts := {"seller":{"cash":0,"bank":0},"buyer":{"cash":9000,"bank":0}}
    var sale := SYSTEM.transfer_sale(sale_property, "seller", "buyer", 7000, sale_accounts)
    _expect(bool(sale.get("ok", false)), "valid sale should succeed")
    _expect(str(sale_property.owner_id) == "buyer", "sale should transfer ownership")
    _expect(int(sale_accounts.buyer.cash) == 2000, "buyer should be debited")
    _expect(int(sale_accounts.seller.cash) == 7000, "seller should be credited")

    if _failures == 0:
        print("[PropertySystemTest] PASS")
        quit(0)
    else:
        push_error("[PropertySystemTest] %d assertion(s) failed" % _failures)
        quit(1)

var _failures := 0

func _expect(condition: bool, message: String) -> void:
    if not condition:
        _failures += 1
        push_error("[PropertySystemTest] " + message)
