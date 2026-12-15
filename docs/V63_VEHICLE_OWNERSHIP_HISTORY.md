# V63 — Vehicle Ownership History

## Changes
- Added append-only `vehicle_ownership_events` ledger with vehicle/plate snapshots, prior and new owner IDs and display-name snapshots, event type, USD amount, source reference, and timestamp.
- New vehicle purchases create an initial showroom purchase event.
- Direct player sales, timed auction settlements, and auction buy-now transfers append ownership events in the same database transaction as the ownership and money transfer.
- Added authenticated `GET /vehicles/{vehicle_id}/ownership-history`. Access is limited to the current owner or a recorded previous owner; unrelated players cannot inspect the history.
- Added an Arabic garage action to load and display the vehicle's ownership timeline.

## Existing records
Historical transfers from before this ledger existed cannot be reconstructed reliably and are not fabricated. The history starts recording events from this release onward.

## Verification limits
Static source checks only. No Python runtime/import, live database migration, API integration, Godot parser/runtime, or Android device test was run. Database schema creation relies on the existing SQLAlchemy metadata initialization; production migration management and concurrent transaction tests remain required.
