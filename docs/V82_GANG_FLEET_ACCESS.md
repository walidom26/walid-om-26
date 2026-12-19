# V82 — Gang fleet access grants and dispatch reservations

## Purpose
V82 adds owner-consented access records for contributed gang vehicles, a single live reservation per vehicle, owner-confirmed authorization handover, expiry, release and revocation. It does not transfer vehicle title.

## Security rules
- Only the legal contributor/owner may issue or revoke access.
- A recipient must be an active member of the same gang at grant and booking time.
- Vehicle must remain in the contributor's ownership, be registered in the active V81 fleet, marked available, stored and free of an unexpired owner driving lease.
- A partial unique index permits only one live dispatch reservation per vehicle.
- Reservations expire after 15 minutes; stale reservations are expired on access and booking requests.
- Revoking a key also revokes its outstanding reservations.
- Only the owner can confirm authorization handover; only the owner or assigned driver can release a live reservation.
- Membership is revalidated at booking and owner confirmation, so removed members cannot use old access records.

## Critical integration boundary
V82 is an access-grant and dispatch-reservation ledger only. It does not issue the owned vehicle lease token, change vehicle ownership, spawn a vehicle, enable ignition, unlock doors, or authorize vehicle state, damage, or store routes. Those existing endpoints remain account-owner-only. API responses explicitly return vehicle_operation_enabled=false. Do not expose this as shared driving until the vehicle spawn/state/lock routes are migrated to accept a verified V82 driver lease and pass end-to-end runtime tests.

## API
- GET /v82/gangs/fleet/access
- POST /v82/gangs/fleet/access/grant
- POST /v82/gangs/fleet/access/revoke
- POST /v82/gangs/fleet/book
- POST /v82/gangs/fleet/handover-confirm
- POST /v82/gangs/fleet/release

## Regression coverage
Owner consent, active-member restriction, outsider rejection, one-live-booking collision, owner-only handover, release, revocation cascade, unstored/actively leased vehicle rejection and membership-removal denial.

Every key, booking and fleet operation is scoped to the selected server. Owners retain visibility to revoke a stale grant if the grantee moves servers; the moved grantee cannot book or drive the vehicle.
