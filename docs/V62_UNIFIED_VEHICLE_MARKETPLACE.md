# V62 — Unified Vehicle Marketplace Consistency

## Changes
- `GET /vehicles/mine` now reports each owned vehicle's market status: garage, in use, pending direct-sale offer, auction-listed, or impounded.
- Garage cards display that status in Arabic alongside condition and insurance.
- Auction creation rejects impounded vehicles and active driving leases.
- Final direct-sale confirmation revalidates ownership, garage storage, driving lease, active auction, and impound state before moving money or ownership.
- Successful sale and auction transfers continue to return vehicles stored and locked for the new owner.

## Verification limits
Static source checks only. No Godot parser/runtime, backend integration, database concurrency, or Android device test was run. Production PostgreSQL concurrency tests remain required; SQLite row locks are not sufficient for launch.
