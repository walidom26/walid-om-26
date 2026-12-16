# V54 — Six vehicle showrooms and player-to-player used market

## Scope

This update defines exactly six Arabic-first civilian dealerships:

- `regular`: economy and family vehicles, including ordinary SUV, off-road, pickup and electric models
- `luxury`: luxury sedans and limousine
- `motorcycles`: motorcycle catalog
- `sports`: sports and track-oriented models
- `legendary`: hypercar / rare high-performance models
- `commercial`: delivery vans, buses, trucks and heavy/commercial vehicles

Used vehicles are not a seventh showroom and are not sold by the NPC catalog. They belong in the player-to-player used market, using server-authoritative ownership and payment. The current bilateral sale-offer flow is a foundation, not yet a public browseable listing board; do not describe the public marketplace as complete until listing/search/reservation/expiry and anti-fraud tests are implemented.

The catalog endpoint `GET /vehicles/catalog` keeps the existing vehicle identifiers, specifications, prices and `available_to_players` field. It adds `dealership_id`, `dealership_name`, `dealership_description`, and Arabic `category_ar`. Faction-only vehicles remain in the response under `fleet` and retain `available_to_players=false`; the civilian showroom UI does not list them.

## Godot integration

- New `scripts/systems/vehicle_dealership_dashboard.gd` creates a mobile-sized Arabic showroom browser.
- Six tabs filter the actual server catalog; economy and family vehicles share the `regular` showroom, while commercial/heavy vehicles have their own tab.
- Vehicle cards show category, seats, max-speed stat, acceleration stat and server-listed USD price.
- Purchase calls the existing `ApiClient.buy_vehicle(model_id)` / `POST /vehicles/buy` flow.
- Purchase remains server-authoritative: only catalog models with a positive price are sold, and the current backend charges the player's bank balance in dollars.
- Public used-market endpoints: `POST /vehicles/market-listings`, `GET /vehicles/market-listings`, `POST /vehicles/market-listings/{id}/buy`, and `POST /vehicles/market-listings/{id}/cancel`. Listing durations are limited to 1–168 hours and prices to 1–10,000,000 dollars.
- Market purchases lock the listing and vehicle, validate current ownership/storage/impound status, same-server membership and buyer funds, then transfer ownership and settle both wallet transactions in one database commit. Public cards show the seller's display name rather than exposing the account ID.
- The UI reports the server-issued vehicle ID, plate and remaining bank balance.

## Boundaries / not yet completed

- A server-backed public used-car board is now implemented with listing publication, authenticated browsing, model/price filters, expiry, seller cancellation, immediate purchase and atomic wallet/ownership settlement. Listings block vehicle spawning and cannot overlap direct sale offers or auctions. Focused backend regression coverage is added; CI and runtime results are still pending. Existing direct buyer offers remain available as a separate bilateral-confirmation flow.

- Six dealership venue records, exterior building placements and the commercial/heavy generated showroom interior are now connected to the world catalog. The current showroom interior builder is shared/generated rather than six individually art-directed interiors; dedicated display assets, test-drive lanes, vehicle inspection, salesperson-free interaction UX and per-showroom visual polish still need validation.
- Vehicle catalog specs are game balance values, not measured real-world performance.
- Existing vehicle purchase endpoint and pricing are retained; this update does not convert bank charges to cash or alter the economy.
- No Godot editor/runtime, backend integration or Android device tests have been run for this update. Validate the script in Godot 4.7 and test catalog/purchase against a staging database before release.
