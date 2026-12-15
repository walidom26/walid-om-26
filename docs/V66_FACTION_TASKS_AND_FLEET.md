# V66 — Faction Task and Fleet UI Consistency

## Scope
Completes the existing V27 faction task and fleet workflows in the client. It does not add new gameplay systems.

## Task board
- Uses the same task dashboard for Police, Army, EMS, Republican Guard, Mechanic, Taxi, Media, Government, and Gang memberships where the backend already provides tasks.
- Displays the faction name, duty state, task description, required unit, and minimum rank.
- Task claiming refreshes the task list from the server.
- Task reports show the relevant faction name.
- Backend task availability now marks a claimed task as actionable only for the account to which it is assigned. Other members no longer see an actionable report button for another player's task.
- Existing backend rules still require membership, active duty, sufficient rank, correct unit, and assignment ownership before completion.

## Faction fleet
- Uses a faction-aware fleet title instead of always showing Police.
- Displays model ID, unit, minimum rank, and training requirement from the server payload.
- Checkout and return continue using the existing authenticated V27 lease endpoints and server-issued lease token.
- Existing backend checks for faction membership, duty, rank, unit, training, capabilities, and permits remain authoritative.

## Validation
- Static source checks: 12/12 passed for generic task/fleet routing, duty state, task context, report flow, refresh behavior, lease-token return, assigned-task ownership, and fleet training/capability checks.
- No Godot parser/runtime, live API/database, or Android device test was run. These changes are not yet device-verified.
