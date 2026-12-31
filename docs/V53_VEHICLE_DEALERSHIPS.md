# V54 — Six vehicle showrooms and player-to-player used market

## Scope

This update defines six Arabic-first dealership locations; five have active civilian stock and the elite-royal location stays empty until approved 3D models are added:

- `regular`: economy and family vehicles, including ordinary SUV, off-road, pickup and electric models
- `luxury`: luxury sedans and limousine
- `motorcycles`: motorcycle catalog
- `sports`: sports and track-oriented models
- `legendary`: hypercar / rare high-performance models
- `elite_royal`: future royal-elite vehicles, gold-only (no model is listed until a real asset is added)

Used vehicles are not a seventh showroom and are not sold by the NPC catalog. They belong in the player-to-player used market, using server-authoritative ownership and payment. The current bilateral sale-offer flow is a foundation, not yet a public browseable listing board; do not describe the public marketplace as complete until listing/search/reservation/expiry and anti-fraud tests are implemented.

The catalog endpoint `GET /vehicles/catalog` retains service and faction models for internal fleet use, but marks them unavailable to players. Taxi, commercial vans, buses, freight trucks and faction fleets are not displayed in any civilian showroom and cannot be bought through the cash or Gold purchase routes.

## Godot integration

- New `scripts/systems/vehicle_dealership_dashboard.gd` creates a mobile-sized Arabic showroom browser.
- Six tabs filter the actual server catalog; economy and family vehicles share the `regular` showroom, while the elite royal tab remains empty until approved 3D vehicle assets exist.
- Vehicle cards show category, seats, max speed, acceleration, powertrain, drivetrain and the correct WSC or Gold price.
- Cash purchases use `ApiClient.buy_vehicle(model_id)` / `POST /vehicles/buy`; Gold-only purchases use `ApiClient.buy_vehicle_with_gold(model_id)` / `POST /vehicles/buy-gold`.
- Purchase remains server-authoritative: cash-only models use bank balance; rare legendary and elite-royal models use the server-authoritative Gold ledger, and the backend debits bank balance or Gold according to the model catalogue.
- The UI reports the server-issued vehicle ID, plate and the remaining balance in the currency used.

## Boundaries / not yet completed

- The player-to-player used-car market is not yet a public searchable listing board. Existing direct buyer offers require a buyer account ID and bilateral confirmation; a full public market still needs listing publication, browse/search/filter, offer acceptance, expiry/cancellation and concurrency-safe ownership/payment tests.

- Six dealership venue records and exterior building placements are connected to the world catalog. The sixth location is an elite-royal palace showroom shell; it displays no stock until approved 3D models are available. The showroom interior builder is shared/generated rather than individually art-directed interiors; dedicated display assets, test-drive lanes, vehicle inspection, salesperson-free interaction UX and per-showroom visual polish still need validation.
- Vehicle catalog specs are game balance values, not measured real-world performance.
- Cash prices follow the revised WSC bands. Rare legendary vehicles and future elite-royal models use the Gold ledger; all purchases are server-authoritative.
- No Godot editor/runtime, backend integration or Android device tests have been run for this update. Validate the script in Godot 4.7 and test catalog/purchase against a staging database before release.
