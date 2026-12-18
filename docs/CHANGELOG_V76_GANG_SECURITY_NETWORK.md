# WISE CITY RP V76 — Gang HQ Security Network

## Server-side features
- Four independently configurable CCTV channels per assigned HQ: west gate, east gate, north perimeter, garage.
- Authenticated live-view endpoint; each view is recorded in the gang security event log.
- Server-authorized camera enable/disable, pan, tilt and field-of-view settings (captain/deputy/leader).
- Server-owned gate/perimeter patrol route assignments and pause/resume state. Assignments are keyed by physical HQ, so all six private gang rooms in one building share the same two patrol agents and cannot issue conflicting visual routes.
- Leader/deputy lockdown control enforced by the V73 HQ entry endpoint.
- Intrusion alerts derived from server-accepted WebSocket positions near the HQ entrance, excluding active members of that HQ's gang and rate-limited to one alert per player/HQ every 30 seconds.
- Gang-scoped event history and permission metadata.

## Godot features
- 24 actual Camera3D viewpoints (four per each of six HQs), with camera switching and restoration to the player's FollowCamera.
- Twelve lightweight visible patrol agents (gate and perimeter per HQ) that apply server-saved route/status assignments.
- Gang dashboard controls for CCTV selection, pan/tilt/zoom, camera enable state, patrol routes, lockdown and event refresh.
- Runtime contracts for six HQs, 24 cameras, 12 patrol agents and camera restoration.

## Explicit limits
- CCTV is a live local Godot viewport, not a separate streamed camera service; there is no video recording or replay.
- Patrol agents follow fixed world-space waypoints. They do not yet perform navmesh pathfinding, pursuit, arrests, combat, or weapon-hit verification.
- Intrusion alerts are server-derived and stored; all gang rooms assigned to the same physical HQ share its outer-gate authorization and receive the event. The detected player receives a warning, and active members of each affected gang connected to the same world gateway receive a real-time alert. Cross-worker fanout still depends on the deployment's shared messaging layer.
- Training remains attendance-only until engine-verified hit events are wired.
- Android runtime/build validation must be reported separately from backend CI.

## Compatibility
- Additive V76 tables only; no destructive migrations.
- The six-HQ / 36-private-room allocation and V74/V75 progression protections remain unchanged.
