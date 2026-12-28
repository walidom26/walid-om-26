# V83 — Shared gang vehicle driving leases

## What is now integrated
V83 extends the existing owned-vehicle lease rather than creating a parallel client-only driving API. An owner-issued V82 access key and owner-confirmed handover are prerequisites. The delegated member then calls the same production routes as the legal owner:
- POST /vehicles/{vehicle_id}/spawn
- POST /vehicles/{vehicle_id}/state
- POST /vehicles/{vehicle_id}/damage
- POST /vehicles/{vehicle_id}/store
- PATCH /vehicles/{vehicle_id}/lock (with the current lease token for a delegated driver)

## Server-side authorization
- Legal title remains with the contributor; owner_account_id is never rewritten.
- Spawn requires an active V82 handover-confirmed booking, active owner key, active gang membership, available V81 fleet status, stored vehicle, no active owner lease, no impound and no auction.
- The existing random vehicle lease token is returned to the delegated driver. Only its SHA-256 hash is stored in the V83 authorization table.
- Every state, collision, store and lock operation revalidates the exact token, driver, active lease, booking, owner, key, fleet availability and gang membership.
- Existing movement/speed/fuel/damage validation remains in force. Distance progression is credited to the actual driver account.
- Driver leases renew for 90 seconds on accepted state/damage updates. A dropped client loses authority when the lease expires.
- Owner can revoke immediately; driver can return/store the vehicle. Revocation, return or loss of membership closes the delegated lease and clears the vehicle token.
- `/vehicles/mine` now includes only vehicles with an active owner-confirmed dispatch for that driver, allowing the existing garage screen to show and spawn the shared fleet vehicle. The garage UI labels delegated vehicles and blocks owner-only finance/title actions.
- Sale/title transfer and maintenance changes fail closed on the next delegated operation.

## Concurrency and recovery
- Vehicle state, damage, delegated revoke and active-driver expiry cleanup serialize against the vehicle row before changing the delegated lease.
- The active-driver expiry lookup locks the lease and vehicle rows on PostgreSQL before it can close an expired booking.
- Fleet release follows the same vehicle → driver lease → booking lock order used by accepted driving heartbeats, reducing deadlock risk.
- SQLite write paths use the serialized write transaction. PostgreSQL paths use targeted row locks; a missing or changed lease fails closed and secures the vehicle.
- A successful return clears the driving token, resets the lease deadline and stores/locks the vehicle in the same transaction as closing the dispatch.

## Scope boundaries
Vehicle customization, sale, insurance, servicing, impound release and ownership management remain owner-only. V83 does not grant access to those financial/title operations. It does not make a driver the vehicle owner.

## Regression tests
The V83 suite exercises the real spawn/state/damage/store endpoints, owner revoke, membership removal, competing owner spawn, legal-title preservation and rejection without an owner-confirmed handover.

A delegated driving lease is valid only while the owner, driver and gang owner belong to the same selected server. If the driver moves servers or loses active membership, vehicle state updates are rejected and the legal owner can still revoke the lease.


Owner insurance claims remain owner-only and revoke any active delegated driver lease and booking before securing the vehicle. The claim is idempotent by request ID to prevent duplicate deductibles.
