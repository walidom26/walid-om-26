# V55 — Purchased Vehicle Retrieval and Lease-Safe Garage Return

## Player flow
- A player must purchase and register a vehicle first; there is no free pre-purchase test drive.
- The personal garage lists server-owned vehicles and their stored/outside state.
- **إخراج للقيادة** calls the existing authenticated `POST /vehicles/{vehicle_id}/spawn` endpoint. The server validates ownership, impound/auction state and issues the driving lease.
- The existing world controller receives the server response, configures the vehicle visual/model and positions the vehicle at the server-provided spawn position.
- The player approaches the spawned vehicle and uses the normal enter/drive interaction.
- **إرجاع للمرآب** is connected to the active vehicle lease held by the world controller. It calls `POST /vehicles/{vehicle_id}/store` with the lease token; it does not use the older garage-state shortcut.
- On successful storage, the world controller ends driving mode, restores the player/camera and clears the active lease. The garage refreshes the owned-vehicle list.

## Safety and consistency
- The garage dashboard serializes spawn/store requests and reports synchronous request failures.
- The UI refuses to request a store for a vehicle that is not the active server-leased vehicle.
- Server-side ownership and lease validation remain authoritative; client UI checks are convenience only.
- V293 binds fuel, repair, upgrade and customization to physical station locations. Fuel requires a live pump and vehicle lease; repair requires a premium repair bay; upgrade and paint require a premium tuning bay. Insurance and lock remain separate owner controls.

## Files
- `scripts/systems/personal_garage_dashboard.gd`
- `scripts/main.gd`

## Verification limits
- Static source review only. No Godot 4.7 runtime, Android device build, multiplayer server or in-game interaction test was available in this environment.
