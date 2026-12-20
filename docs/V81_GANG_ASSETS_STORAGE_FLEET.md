# V81 — Gang Asset Custody, Storage and Contributed Fleet

## Purpose

V81 extends the existing V73 gang store instead of creating a second, disconnected inventory. It adds location-based stock, member custody, auditable movements and a contributed-vehicle register.

## Storage model

- The existing V73 store catalogue and V73 treasury are the source of purchase prices and balances.
- Existing V73 inventory is imported once into the V81 central `vault` when the V81 tables are initialized.
- Locations are `vault`, `armory`, `garage` and `field_depot`.
- Every purchase debits cash, diamonds and influence with a conditional balance update, adds stock to the vault, updates the V73 inventory aggregate and writes both the V73 currency ledger and V81 asset movement.
- Transfers move stock atomically between locations. A source balance cannot go below zero.
- Issue operations move stock into an account-scoped custody record. Members return their own issued quantities; the leader or deputy can reclaim outstanding custody when a member leaves or is removed.
- Every purchase, transfer, issue, return and reclaim creates an append-only movement record with actor, optional target, quantity, source, destination, reason and timestamp.
- The old V73 store-purchase endpoint returns HTTP 410; the existing Godot purchase method now routes to V81, preventing an untracked purchase path.

## Rank permissions

- Leader and deputy: purchase, transfer, issue and reclaim stock.
- Captain: no treasury purchases or stock transfers in this release; leadership controls stock issuance.
- Active members: return only the stock recorded in their own custody.
- All permissions are checked server-side against V80 effective rank assignments, not client UI state.

## Contributed gang fleet

- A player may register only a vehicle they legally own, while an active member of the gang.
- Registration requires the vehicle to be stored and not under an active lease.
- A vehicle can be marked available or maintenance by leader, deputy or captain.
- It cannot be made available or withdrawn while out of storage or under an active lease.
- Only the legal contributor can withdraw their own vehicle. Leadership cannot confiscate another member's vehicle through this endpoint.
- A contributed vehicle remains legally owned by its contributor. V81 does not silently rewrite `owned_vehicles.owner_account_id`.
- The current vehicle authorization/spawn flow remains account-owner based. Shared driving or key transfer is intentionally not claimed as complete in V81; it requires a separate server-authoritative vehicle lease/driver authorization integration and runtime validation.

## API

- `GET /v81/gangs/assets`
- `GET /v81/gangs/assets/movements?limit=50`
- `POST /v81/gangs/store/purchase`
- `POST /v81/gangs/storage/transfer`
- `POST /v81/gangs/storage/issue`
- `POST /v81/gangs/storage/return`
- `POST /v81/gangs/storage/reclaim`
- `POST /v81/gangs/fleet/register`
- `POST /v81/gangs/fleet/status`
- `POST /v81/gangs/fleet/withdraw`

## Validation

The V81 regression suite covers treasury debit and inventory credit, location transfer, member issue/return, leadership reclaim, aggregate synchronization with V73, stock underflow, rank authorization, old-route shutdown, owner consent, duplicate fleet registration, maintenance state, storage/lease safety and non-member denial.

CI also runs the preceding V73, V76, V77, V78, V79 and V80 suites. A green targeted test does not by itself prove a complete backend-suite pass, Godot runtime compatibility, multiplayer fleet spawning, production database migration or Android-device behavior.

Every asset operation is scoped to the actor's selected server. Members, custody entries and fleet vehicles belonging to another server are not listed or manageable from this server.
