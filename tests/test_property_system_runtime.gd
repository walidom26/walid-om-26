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
    var lease_accounts := {"owner":{"cash":0,"bank":0},"tenant":{"cash":5000,"bank":0}}
    var lease := SYSTEM.create_lease(lease_property, "owner", "tenant", 1000, 60, lease_accounts)
    _expect(bool(lease.get("ok", false)), "valid lease should succeed")
    _expect(int(lease_accounts.tenant.cash) == 4000, "rent should be charged")
    _expect(int(lease_accounts.owner.cash) == 1000, "landlord should receive rent")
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

    var landlord_tenant_property := {"id":"RENT-TRANSFER","owned":true,"owner_id":"landlord","keys":["landlord"]}
    var rent_accounts := {"landlord":{"cash":200,"bank":0},"tenant":{"cash":5000,"bank":0}}
    var paid_lease := SYSTEM.create_lease(landlord_tenant_property, "landlord", "tenant", 1200, 120, rent_accounts, "CASH")
    _expect(bool(paid_lease.get("ok", false)), "lease should transfer initial rent")
    _expect(int(rent_accounts.tenant.cash) == 3800, "tenant should pay rent")
    _expect(int(rent_accounts.landlord.cash) == 1400, "landlord should receive rent")
    var duplicate_period := SYSTEM.create_lease(landlord_tenant_property, "landlord", "tenant", 1200, 120, rent_accounts, "CASH")
    _expect(not bool(duplicate_period.get("ok", false)), "second active lease must be rejected")

    var bill_property := {"id":"BILL-TEST","owned":true,"owner_id":"owner","tenant_id":"resident","lease_end_unix":Time.get_unix_time_from_system()+3600}
    var bill := SYSTEM.create_utility_bill(bill_property, "owner", "2026-12", 450, 180, 70)
    _expect(bool(bill.get("ok", false)), "owner should create monthly utility bill")
    _expect(int(bill.get("total", 0)) == 700, "utility bill total should add all charges")
    var invalid_bill := SYSTEM.create_utility_bill(bill_property, "owner", "2026-11", -5, 100, 0)
    _expect(str(invalid_bill.get("reason", "")) == "invalid_bill", "negative utility charges must be rejected")
    var invalid_period := SYSTEM.create_utility_bill(bill_property, "owner", "2026-13", 100, 0, 0)
    _expect(str(invalid_period.get("reason", "")) == "invalid_bill_period", "utility period must use a real YYYY-MM month")
    var malformed_period := SYSTEM.create_utility_bill(bill_property, "owner", "26-12", 100, 0, 0)
    _expect(str(malformed_period.get("reason", "")) == "invalid_bill_period", "short utility periods must be rejected")
    var duplicate_bill := SYSTEM.create_utility_bill(bill_property, "owner", "2026-12", 450, 180, 70)
    _expect(not bool(duplicate_bill.get("ok", false)), "duplicate utility period must be rejected")
    var utility_accounts := {"resident":{"cash":100,"bank":1000}}
    var bill_payment := SYSTEM.pay_utility_bill(bill_property, "resident", "2026-12", utility_accounts)
    _expect(bool(bill_payment.get("ok", false)), "tenant should pay utility bill")
    _expect(int(utility_accounts.resident.cash) == 0 and int(utility_accounts.resident.bank) == 400, "utility bill should use cash first and debit only the remaining bank amount")
    _expect(int(bill_payment.get("cash_used", 0)) == 100 and int(bill_payment.get("bank_used", 0)) == 600, "split payment should report both debits")
    _expect(int(bill_payment.get("cash_paid", 0)) == 100 and int(bill_payment.get("bank_paid", 0)) == 600, "split payment compatibility fields should report both debits")
    _expect(int(bill_property.utility_bills[0].payment_breakdown.cash) == 100 and int(bill_property.utility_bills[0].payment_breakdown.bank) == 600, "bill history should persist the split payment")
    var duplicate_payment := SYSTEM.pay_utility_bill(bill_property, "resident", "2026-12", utility_accounts)
    _expect(not bool(duplicate_payment.get("ok", false)), "utility bill must not be paid twice")
    var insufficient_bill := SYSTEM.create_utility_bill(bill_property, "owner", "2026-10", 200, 100, 0)
    _expect(bool(insufficient_bill.get("ok", false)), "owner should create a second utility bill for a valid distinct month")
    _expect(bill_property.get("utility_bills", []).size() == 2, "two valid distinct utility bills should be stored")
    var insufficient_accounts := {"resident":{"cash":100,"bank":100}}
    var insufficient_payment := SYSTEM.pay_utility_bill(bill_property, "resident", "2026-10", insufficient_accounts)
    _expect(not bool(insufficient_payment.get("ok", false)), "utility payment must reject insufficient combined funds")
    _expect(int(insufficient_accounts.resident.cash) == 100 and int(insufficient_accounts.resident.bank) == 100, "failed utility payment must preserve both balances")
    _expect(not bool(bill_property.utility_bills[1].get("paid", false)), "failed utility payment must leave the bill unpaid")

    var full_bill_property := {"id":"BILL-HISTORY-LIMIT","owned":true,"owner_id":"owner","utility_bills":[]}
    for month_index in range(SYSTEM.MAX_UTILITY_BILLS):
        full_bill_property.utility_bills.append({"period_id":"ARCHIVE-%03d" % month_index,"total":100,"paid":false})
    var preserve_history := SYSTEM.create_utility_bill(full_bill_property, "owner", "2026-11", 100, 0, 0)
    _expect(str(preserve_history.get("reason", "")) == "bill_limit", "bill history must enforce a safe cap instead of deleting old unpaid records")
    _expect(full_bill_property.utility_bills.size() == SYSTEM.MAX_UTILITY_BILLS, "bill cap must preserve every existing unpaid record")
    _expect(str(full_bill_property.utility_bills[0].get("period_id", "")) == "ARCHIVE-000", "oldest unpaid utility bill must not be silently discarded")

    var listing_property := {"id":"LISTING-TEST","owned":true,"owner_id":"owner","occupants":[]}
    var listing := SYSTEM.set_sale_listing(listing_property, "owner", 25000)
    _expect(bool(listing.get("ok", false)), "owner should list empty property for sale")
    _expect(bool(SYSTEM.get_property_finance_summary(listing_property).get("active_sale_listing", false)), "finance summary should expose active listing")
    listing_property["tenant_id"] = "tenant"
    var blocked_listing := SYSTEM.set_sale_listing(listing_property, "owner", 30000)
    _expect(not bool(blocked_listing.get("ok", false)), "rented property must not be listed")
    _expect(bool(SYSTEM.cancel_sale_listing(listing_property, "owner").get("ok", false)), "owner should cancel a listing")

    var invalid_method := SYSTEM.transfer_sale(sale_property, "buyer", "seller", 1000, sale_accounts, "CHEQUE")
    _expect(str(invalid_method.get("reason", "")) == "invalid_payment_method", "unsupported sale payment method should be rejected clearly")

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
