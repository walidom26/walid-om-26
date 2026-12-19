# V84 — Gang facility access governance

## Scope
V84 adds a server-side access registry for each gang's already-assigned V73 private HQ room. On first V84 request, six logical facilities are provisioned against the exact `v73_gang_hq_slots` row: main entry, briefing room, garage, armory, vault and command room.

This is an authorization and audit layer, not a real-estate title transfer, building-placement system, 3D door/collider implementation, or asset import. The actual V73 HQ teleport endpoint now calls the V84 authorization primitive for `door_hq_entry`, so a changed HQ-entry policy cannot be bypassed by calling the teleport API directly. Each generated private room also receives five partitioned secured bays and five physical door leaves (briefing, garage, armory, vault and command room); interaction markers request V84 authorization and the Godot scene animates the door only on an allowed response. The main HQ entry remains a separate server-gated teleport/entry endpoint. The V73 HQ remains the source of the assigned HQ/room number. The Godot client must call the authorization endpoint and only animate/open the corresponding door after `allowed=true`; collision and server-side world-door enforcement still require integration with the world interaction runtime.

## Default rank policy
- `member`: all active gang members.
- `coordinator`: coordinator, captain, deputy and leader.
- `captain`: captain, deputy and leader.
- `leadership`: deputy and leader.

Defaults:
| Facility | Default access |
|---|---|
| Main HQ entry | member |
| Briefing room | member |
| Gang garage | coordinator |
| Armory | captain |
| Vault | leadership |
| Command room | leadership |

The rank is resolved from active V24 membership plus the V73 rank assignment, so removal or a rank change takes effect on the next authorization request. No cached client-side membership is trusted.

## Operations
- `GET /v84/gangs/facilities`: provisions (idempotently) and lists the six facilities for the member's assigned V73 room, including their effective access.
- `POST /v84/gangs/facilities/authorize-door`: checks membership, current rank policy and any live temporary grant; records every allowed/denied decision. Canonical door IDs are bound to facility keys.\n- `POST /v73/gangs/hq/enter`: now invokes the same V84 authorization primitive for the main HQ entry before returning the teleport destination.
- `POST /v84/gangs/facilities/policy`: leader/deputy policy update. A deputy can only tighten policy; only the leader can loosen it.
- `POST /v84/gangs/facilities/grant`: leadership grants one active gang member access to one facility for 1–720 hours.
- `POST /v84/gangs/facilities/revoke`: revokes an active temporary grant. Deputies may revoke only grants they issued.
- `GET /v84/gangs/facilities/audit?limit=50`: leader/deputy access to the most recent door and governance events (1–100).

## Security properties
- Every request resolves the caller's active gang membership from the database.
- A removed member cannot use a prior grant.
- Grants are scoped to one gang, one facility and one member; expiry and current membership join time are checked on every door request, so a leave/rejoin cannot revive an old grant. A partial unique index allows only one active grant per member/facility.\n- Door identifiers are bound to their facility (`door_vault` can only authorize `vault`); a low-security facility request cannot be replayed against a protected door.
- Cross-gang grants are rejected.
- Unknown or inactive facilities fail closed.
- Policy changes and grant/revoke events are included in the same audit stream as door attempts.
- V84 does not alter V73 property records, vehicle title, gang treasury or property ownership.

## Deployment
The V84 schema is created idempotently at app registration. The gang must have entered its V73 HQ at least once so that its private HQ slot exists. CI runs the focused V84 regression file and the complete isolated backend suite.
