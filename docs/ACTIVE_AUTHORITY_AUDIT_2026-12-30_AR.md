# Active Authority Contract Audit — 2026-12-30

## Scope

This change adds source-level regression guards around the active backend authority
layers discovered on `main`. It does not replace API-level or runtime verification.

## Confirmed active architecture

- **Faction ranks:** V41 defines the four primary faction ladders (Police, Army,
  Republican Guard and EMS) with 14 ranks each. V27 imports that catalog and
  checks it before legacy fallback data. V40 remains the command/uniform layer.
- **Gang headquarters:** V73 is the active six-headquarters / six-private-rooms
  allocator. Its unique database constraint prevents duplicate room assignment,
  allocation is performed by conflict-safe inserts, and the 37th allocation fails
  with HTTP 409.
- **Gang facility designation:** V84 layers owner-consented designation and
  audited door access over legally owned properties. It does not transfer title.
- **HQ sessions:** V85 wraps V73 entry with expiring, revocable sessions bound to
  the current gang membership generation.

## Regression checks added

`tests/test_active_authority_contracts.py` guards the above source contracts and
checks that the relevant layers remain wired into `backend/app/main.py`.

## Important verification boundary

The source checks do not prove database concurrency behavior, endpoint authorization
under adversarial requests, complete faction payroll/progression behavior, Godot
scene integration, asset import health, multiplayer load, or Android installation.
Those still require the existing backend test suite, SQLite and PostgreSQL runs,
Godot headless/runtime gates, Android export, and a real-device smoke test.

## Deferred findings (not silently changed)

- V23 remains a compatibility dependency in older faction command/document paths.
  Removing it requires a complete migration and route-by-route authority audit;
  deleting it at import time would risk breaking historical records and rank data.
- The six-by-six HQ allocator is verified here, but the separate 25-member gang
  cap and all client-facing room/interior links need dedicated API/runtime tests.
- The existence of configured Redis/LiveKit/PostgreSQL integrations is not proof
  that production services are provisioned or reachable.
