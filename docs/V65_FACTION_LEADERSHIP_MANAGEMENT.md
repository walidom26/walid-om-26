# V65 — Faction Leadership Member Management

## Scope
Completes the in-game leadership-room workflow for the faction systems already present in WISE CITY RP. This is not a new faction feature or a replacement membership system.

## Player workflow
1. The player enters the faction leadership room through the existing V27 room-access check.
2. After the server authorizes access, the client requests the authenticated faction roster.
3. The management window displays each member account ID, current rank, unit, and duty state.
4. The leader enters a target account ID, chooses a lower rank and an approved unit, and records a reason.
5. The client submits the decision through the existing V40 appointment endpoint.
6. The server response is authoritative. On success, the roster is fetched again; on failure, the server denial is shown.

## Server-side rules reused
- Faction leader rank and active duty are required.
- The target must belong to the same faction and cannot be the acting leader.
- The target's current rank and requested rank must both be below the acting leader's rank.
- Unit IDs must be approved for the faction.
- Faction rank ceiling is checked against the authoritative faction rank catalogue.
- Police specialist bands match V27 exactly: FTO ranks 5–6, SWAT ranks 7–8, UFS rank 9; other units also pass V40 minimum-rank validation.
- The appointment is recorded in the V40 appointment table, V23 faction records, and faction action log.

## UI details
- Arabic interface.
- Supports Police, Army, EMS, and Republican Guard unit catalogues.
- Rank selector is capped client-side below the current leader rank; the backend remains the final authority.
- Requires a target account ID and a reason of at least five characters.
- Refreshes the roster after a successful appointment.

## Validation status
- Static source checks: 14/14 passed for leadership access flow, roster loading, appointment API wiring, error handling, backend permission checks, SWAT profile gate, and preservation of V56–V63 marketplace UI/API markers.
- Not yet tested in the Godot editor/runtime, against a live backend/database, or on Android. Do not treat this as device-verified until those tests are run.
- Roster currently exposes account IDs rather than display names; the UI does not fabricate player names.
