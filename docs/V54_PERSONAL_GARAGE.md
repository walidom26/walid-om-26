# V54 — Personal Vehicle Garage

## Scope
V54 adds an Arabic-first personal garage dashboard to the Godot client. It reuses the existing authenticated vehicle endpoints and does not create duplicate backend vehicle rules.

## Client integration
- `scripts/systems/personal_garage_dashboard.gd` loads `GET /vehicles/mine`.
- `scripts/main.gd` creates the dashboard at startup.
- The garage displays each owned vehicle's model, plate, stored/outside state, lock state, health, fuel, upgrade levels and insurance expiry state.
- The player can request refuelling only at a real pump, repair only at a premium-station repair bay, and tune/paint only inside a premium tuning garage. Insurance, claims, storage and lock controls remain in the garage; the server validates ownership, location and driving lease for each physical service.
- The dashboard serializes its own requests and refreshes the vehicle list after successful actions. The world controller owns the active lease token and passes it to the store action; the dashboard must never fabricate or clear a lease.

## Existing server rules reused
- Repair/refuel: `POST /vehicles/{vehicle_id}/service` requires `action`, `station_id` and the active owner `lease_token`. The server verifies a live same-shard world session, the player's trusted position at the relevant station, vehicle telemetry, ownership and lease, then calculates the cost and debits cash atomically. Refuelling is available at all 9 stations; repair is available only at the 4 premium repair bays.
- Store: `POST /vehicles/{vehicle_id}/store` with the exact server-issued `lease_token` returned by `POST /vehicles/{vehicle_id}/spawn`. The legacy `PATCH /vehicles/{vehicle_id}/garage` route is intentionally disabled and returns HTTP 409; it cannot mint or revoke a driving lease.
- Lock: `PATCH /vehicles/{vehicle_id}/lock`.
- Upgrade: `POST /vehicles/{vehicle_id}/upgrade` requires a live player session at one of the 4 premium tuning bays and a stored owned vehicle; the server enforces maximum level 5, price, bank balance and auction state.
- Insurance: `POST /vehicles/{vehicle_id}/insurance`; server enforces renewal price, stored state, active policy and claim deductible.
- Paint/customization: `PATCH /vehicles/{vehicle_id}/customize` requires a premium tuning-bay `station_id`; the server validates ownership, stored state, auction state, material options and bank charge.

## Limitations / verification
- The station network and separate pump/repair/tuning interaction points are created in the city world; this change binds those existing 3D facilities to server-authoritative services rather than treating the garage panel as a remote repair shop.
- The UI does not fabricate vehicle models or claim that a vehicle has been spawned into the 3D world. Existing spawn/lease and driving systems remain responsible for that flow.
- The garage panel does not yet expose every customization field (wheel style, plate, accessories), player-to-player vehicle sales, or auction controls.
- No Godot editor/runtime, Android device, or live backend test was available during this change. The commit is saved, but runtime interaction and visual layout still require device verification.
