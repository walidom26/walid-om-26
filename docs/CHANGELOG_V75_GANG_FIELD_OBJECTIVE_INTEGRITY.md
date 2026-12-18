# WISE CITY RP — V75 Gang Field Objective Integrity

## Implemented
- Enforce a 15-second maximum age for server-stored player position snapshots used to confirm gang field objectives.
- Reject non-finite player coordinates.
- Enforce ordered objective completion with a minimum wait derived from the server-observed player position at the previous objective completion, a 9 m/s player-travel allowance, and interaction time.
- Persist each accepted objective completion position in a dedicated V75 snapshot table; existing active missions without snapshots safely fall back to the configured prior objective marker.
- Require an initial minimum wait before the first objective can be confirmed.
- Publish the active integrity policy in the gang catalog and objective completion responses.
- Extend the V73 gang integration tests for stale positions, rapid objective confirmation, and policy metadata.

## Explicit limitations
- Position freshness and objective pacing are not a complete movement anti-cheat. The existing world gateway already advances player positions from bounded server-side input. This objective limiter adds mission pacing, but it is not a complete detector for every manipulated-input or compromised-session pattern.
- Weapon-hit events, target scoring, guard AI, and controllable CCTV are not implemented by this change.
- This branch has not been runtime-tested in Godot/Android; CI results must be checked on the pull request.

## Compatibility
- Create the additive V75 objective snapshot table; no ALTER migration or destructive schema change is required.
- Existing six-HQ / 36-private-room allocation and the V74 attendance-only training reward remain unchanged.
