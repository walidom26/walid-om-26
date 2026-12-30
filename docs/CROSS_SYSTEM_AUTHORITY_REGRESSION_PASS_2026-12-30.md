# WISE CITY RP — Cross-system authority regression pass
Date: 2026-12-30

## Purpose

This pass adds a consolidated regression layer over the existing server-authoritative
systems. It does not replace their dedicated endpoint tests and does not change live
gameplay rules or database records.

## Contracts guarded

### Gang membership and governance
- Hard maximum of 25 active members is checked at invitation and acceptance.
- PostgreSQL admission uses a gang-row lock to serialize concurrent acceptances.
- Pending invitations are unique per gang and invitee, expire, and are scoped to
  the owner's server.
- Rank changes cannot self-promote, bypass leadership transfer, or let deputies
  appoint another deputy.
- Removal, departure and three-warning removal invalidate membership generations
  and revoke HQ sessions.

### Gang economy, storage and fleet
- Treasury approvals are restricted to leadership and cannot be self-approved.
- Conditional pending-to-processing claims protect against duplicate payouts.
- Treasury changes are represented in both gang and personal wallet ledgers.
- Storage uses location-aware stock, movement history and individual custody.
- Fleet registration remains owner-consented and respects stored/leased vehicle
  state; gang membership does not transfer legal vehicle ownership.

### HQ and activities
- Six HQ buildings provide six private rooms each; no 37th room is allocated.
- Activity completion depends on fresh position, ordered objectives and server
  timing; rewards are single-claim.
- HQ sessions are hashed, expiring, revocable and bound to the current membership
  generation.
- Property facilities require owner consent and retain access logs.

### Core factions
- Four core faction catalogs retain 14 ranks each.
- Roster data is isolated by selected server and paginated.
- Service points are read from the idempotent task ledger rather than mutable
  client balances.

## Additional implementation hardening

The V41 service-point award path now uses a single conflict-safe SQL insert with
`ON CONFLICT(task_id) DO NOTHING RETURNING id`. This closes the read-then-insert
race in which two workers could both observe a missing task and the losing worker
could raise a uniqueness error instead of returning a clean zero award. A focused
regression test also verifies that replaying one task ID for a different account
cannot redirect or duplicate its reward.

## Verification boundary

The new file contains source-level contract tests. Dedicated integration suites
already exist for the individual V73, V79, V80, V81, V84, V85 and V41 modules.
This pass has not executed pytest, PostgreSQL concurrency tests, Godot headless
tests, Android export, or real-device networking. No green test status is claimed.
