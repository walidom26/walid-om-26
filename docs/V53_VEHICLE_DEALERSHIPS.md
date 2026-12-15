# V53 — Five vehicle showrooms

## Scope

This additive update organizes the existing vehicle catalog into five Arabic-first civilian dealerships:

- `regular`: economy, family, SUV, off-road, pickup, electric, taxi, delivery, bus and truck categories
- `luxury`: luxury sedans and limousine
- `motorcycles`: motorcycle catalog
- `sports`: sports and track-oriented models
- `legendary`: hypercar / rare high-performance models

The catalog endpoint `GET /vehicles/catalog` keeps the existing vehicle identifiers, specifications, prices and `available_to_players` field. It adds `dealership_id`, `dealership_name`, `dealership_description`, and Arabic `category_ar`. Faction-only vehicles remain in the response under `fleet` and retain `available_to_players=false`; the civilian showroom UI does not list them.

## Godot integration

- New `scripts/systems/vehicle_dealership_dashboard.gd` creates a mobile-sized Arabic showroom browser.
- Five tabs filter the actual server catalog.
- Vehicle cards show category, seats, max-speed stat, acceleration stat and server-listed USD price.
- Purchase calls the existing `ApiClient.buy_vehicle(model_id)` / `POST /vehicles/buy` flow.
- Purchase remains server-authoritative: only catalog models with a positive price are sold, and the current backend charges the player's bank balance in dollars.
- The UI reports the server-issued vehicle ID, plate and remaining bank balance.

## Boundaries / not yet completed

- This is a working UI integration scaffold, not a completed physical 3D dealership interior. Building shells, showroom display stands, test-drive lanes, salesperson NPCs and world interaction triggers still need to be connected to actual city coordinates and approved 3D assets.
- Vehicle catalog specs are game balance values, not measured real-world performance.
- Existing vehicle purchase endpoint and pricing are retained; this update does not convert bank charges to cash or alter the economy.
- No Godot editor/runtime, backend integration or Android device tests have been run for this update. Validate the script in Godot 4.7 and test catalog/purchase against a staging database before release.
