# V84 — Gang facility designation, access governance and audit

## What this version delivers
V84 adds a server-authoritative facility layer on top of the existing `owned_properties`, `property_access` and `v22_property_doors` records.

A legally owning gang member may nominate their property as a gang facility. The gang leader or deputy must approve the request before it becomes active. This is explicit owner consent plus leadership approval.

## Legal ownership boundary
- V84 does **not** transfer property title to the gang or any other player.
- The existing `owned_properties.owner_account_id` remains the legal title record.
- Property sale and title transfer continue through the existing property system.
- If the contributor loses active membership or legal ownership, the facility is suspended at the next V84 facility list/access check.
- The legal owner may retire the designation; gang leader/deputy may also retire it.

## Access and rank policy
- Active gang membership is required for entry to an active gang facility.
- A legacy guest/resident `property_access` row cannot bypass the active-facility membership check on the existing V22 door-list route.
- Captain, deputy and leader may operate facility door locks.
- Leader and deputy approve facility nominations and may retire a facility.
- A member removed from the gang loses entry authorization immediately.
- The `exit` action remains allowed to avoid trapping a player who is already inside.
- The existing V22 door read/write routes are gated when the property is an active V84 facility.

## Audit trail
Every V84 access decision (allowed or denied), door lock/unlock operation and retirement action is appended to `v84_facility_access_log`. Leadership with captain rank or higher can inspect the latest 100 events for a facility.

## API
- `GET /v84/gangs/property-facilities`
- `POST /v84/gangs/property-facilities/register`
- `POST /v84/gangs/property-facilities/approve`
- `POST /v84/gangs/property-facilities/retire`
- `POST /v84/gangs/property-facilities/access`
- `POST /v84/gangs/property-facilities/door`
- `GET /v84/gangs/property-facilities/logs?property_id={id}`

## Godot integration
The gang HQ dashboard includes controls for facility list/registration/approval/retirement, door access checks, door lock/unlock and audit retrieval. The API client calls the V84 server routes; the server remains authoritative for membership and rank.

## Validation
The V84 regression suite covers owner consent, leader/deputy approval, non-owner rejection, non-leader approval denial, member/outsider access, door lock enforcement, captain door authority, removal revocation, owner-membership suspension, audit records and title preservation.

## Explicit remaining work
V84 is a property designation and access-control registry, not a legal gang-owned property asset system. It does not add property purchase, title transfer into a gang legal entity, property treasury purchase, rental management, interior construction, or physical door collision/animation. Those require a dedicated property-economy and world-interaction integration stage.
