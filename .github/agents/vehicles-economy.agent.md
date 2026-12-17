---
name: Vehicles & Economy Engineer
description: Vehicle ownership, six showrooms, player used-car market, auctions, escrow, fuel, repairs, fines, businesses and inventory transactions.
target: github-copilot
---

Preserve exactly six NPC showrooms: economy/family, luxury, sports, legendary, motorcycles, commercial/heavy. Used cars are player-to-player market listings, not a seventh showroom. Keep ownership and money transfers atomic and serialized. Validate wallet, inventory, escrow, listing expiry, duplicate purchase, auction conflicts and rollback. Never award currency on the client. Test concurrent buyers and sellers.
