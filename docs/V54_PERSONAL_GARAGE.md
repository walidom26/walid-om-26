# V54 — Personal Vehicle Garage

## Scope
V54 adds an Arabic-first personal garage dashboard to the Godot client. It reuses the existing authenticated vehicle endpoints and does not create duplicate backend vehicle rules.

## Client integration
- `scripts/systems/personal_garage_dashboard.gd` loads `GET /vehicles/mine`.
- `scripts/main.gd` creates the dashboard at startup.
- The garage displays each owned vehicle's model, plate, stored/outside state, lock state, health, fuel, upgrade levels and insurance expiry state.
- The player can request repair or refuelling when the vehicle is already outside the garage, renew insurance, submit an insurance claim, store an outside vehicle, toggle its lock, purchase a selected upgrade, and change its paint colour.
- The dashboard serializes its own requests and refreshes the vehicle list after successful actions. The world controller owns the active lease token and passes it to the store action; the dashboard must never fabricate or clear a lease.

## Existing server rules reused
- Repair/refuel: `POST /vehicles/{vehicle_id}/service`; vehicle must be outside the garage; repair/refuel costs are calculated by the server and debited from cash. The server rejects corrupt health values outside 0–1000, locks the vehicle and wallet before pricing, and records each idempotent service payment once.
- Store: `POST /vehicles/{vehicle_id}/store` with the exact server-issued `lease_token` returned by `POST /vehicles/{vehicle_id}/spawn`. The legacy `PATCH /vehicles/{vehicle_id}/garage` route is intentionally disabled and returns HTTP 409; it cannot mint or revoke a driving lease.
- Lock: `PATCH /vehicles/{vehicle_id}/lock`.
- Upgrade: `POST /vehicles/{vehicle_id}/upgrade`; server enforces stored state, maximum level 5, price and bank balance. Requests carry a retry-stable request ID so network retries cannot buy the same level twice.
- Insurance: `POST /vehicles/{vehicle_id}/insurance`; server enforces renewal price, stored state, active policy and claim deductible. Requests carry a retry-stable request ID; duplicate renewals/claims return the original result without charging twice. An owner claim revokes any active delegated driver lease before the vehicle is secured.
- Paint: `PATCH /vehicles/{vehicle_id}/customize`; server validates the HEX colour and charges the bank. Customization also carries a retry-stable request ID so duplicate submissions do not charge twice.

## Limitations / verification
- This is a client dashboard connected to existing API actions; it is not a new 3D garage building or a physical vehicle workshop.
- The UI does not fabricate vehicle models or claim that a vehicle has been spawned into the 3D world. Existing spawn/lease and driving systems remain responsible for that flow.
- The garage panel does not yet expose every customization field (wheel style, plate, accessories), player-to-player vehicle sales, or auction controls.
- No Godot editor/runtime, Android device, or live backend test was available during this change. The commit is saved, but runtime interaction and visual layout still require device verification.


## Used vehicle marketplace and private sale
- Public used-car market: `POST/GET /vehicles/market-listings`, `POST /vehicles/market-listings/{id}/buy`, and `POST /vehicles/market-listings/{id}/cancel`. Listings are visible only to players on the same server and expose vehicle condition, model and seller display name without account identifiers.
- A vehicle must be stored, owned by the seller, free of an active driving lease, impound, auction and pending private sale before it can be listed. While a public listing or pending private offer is active, spawn is blocked for both the owner and delegated drivers; cancelling the listing/offer restores normal dispatch.
- Purchase locks the listing, vehicle and both wallets in stable account order; ownership, bank transfers, ledger entries and sold state commit together. The winning buyer can safely retry a completed purchase without a second charge.
- Repeating the same seller listing request returns the existing active listing rather than creating a duplicate. Sellers alone can cancel their open listing.
- Private two-party sale confirmation now returns the completed result to either participant on a retry, rechecks impound and competing listings at settlement, and locks both wallets in a stable order.
- Vehicle auctions also reject impounded vehicles and vehicles with an active driving lease.

## Maintenance reservation safety — V100

Vehicle customization, performance upgrades and insurance renewal/claims now share a server-side availability guard. They reject vehicles that are impounded, listed in an active auction, reserved by an active public used-car listing, or held by an unexpired private-sale offer. Upgrade/customization/renewal also reject an active driving lease; an insurance claim may intentionally revoke a delegated driver lease, but cannot bypass a sale or impound reservation. These checks run after locking the owned vehicle and before charging the wallet or mutating vehicle state. Regression coverage exercises both public and private sale reservations.
