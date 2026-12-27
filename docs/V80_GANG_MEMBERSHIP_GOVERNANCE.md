# V80 — Gang membership governance and discipline

## Scope
V80 adds a server-authoritative lifecycle for gang invitations, membership, rank changes, removals, warnings and audit history. It builds on V24 membership rows and V73 rank assignments without replacing either data model.

## Membership lifecycle
- Leader/deputy can invite a registered account that is not an active member.
- Duplicate pending invitations are rejected; invitations expire after 24 hours.
- Only the invited account can accept or decline. Acceptance conditionally claims the pending invitation and activates one membership row.
- The active member list reports effective V73 rank and active warning count.
- The leader can transfer leadership to another active same-server member through an audited atomic transfer. The new leader becomes the canonical `v24_gangs.owner_account_id`; the former leader becomes deputy. The transfer updates both V24 and V73 rank records in one transaction.
- Gang treasury, stock, custody and fleet registry remain attached to the gang ID during leadership transfer; they are not copied to either player's personal account. Pending treasury requests remain auditable and can be approved by the new leadership, subject to the existing requester-not-approver and membership-generation checks. Vehicle legal ownership remains with its registered contributor.
- Existing vehicle access grants remain tied to the legal contributor, not the gang leader. A leadership transfer does not silently grant the new leader vehicle-owner powers or revoke the contributor's consent; only the legal contributor can revoke their grant. Revocation still ends active bookings/leases and secures the vehicle without changing legal ownership.
- A leader cannot leave without transferring leadership first. Other active members can leave through the audited leave endpoint.
- Invitation creation/acceptance/decline, rank changes, warning clearance and membership departures/removals use the serialized write dependency to protect roster and warning transitions from concurrent writes.
- Leave, direct removal and three-warning removal revoke HQ sessions, invalidate all active fleet grants and pending/confirmed/active-driving bookings, secure delegated vehicles, and delete the member's V73 rank assignment before the transaction commits.
- Rejoining starts with the default recruit/member rank; former custom rank assignments and fleet grants are not restored.
- Legacy active-driving bookings are also secured when their lease row is missing, preventing an orphaned vehicle from remaining unlocked after membership ends.

## Authority
- Leader can manage deputy, captain, coordinator, warrior and recruit records, but cannot modify or remove themselves.
- Deputy can manage captain/coordinator/warrior/recruit only and cannot appoint another deputy.
- Captain/coordinator/warrior/recruit cannot administer membership.
- Rank changes update both V24 legacy rank and V73 effective rank assignment.
- The canonical rank ladder is leader, deputy, captain, coordinator, warrior and recruit. The API rejects self-rank changes and direct leader assignment; the older V73 rank route is disabled so all changes are audited through V80.

## Discipline
- Leader/deputy may issue a reasoned warning to a lower-rank member.
- Three active warnings automatically deactivate membership and remove its V73 rank assignment.
- Only the leader can clear an active warning from the member's exact current membership generation; attempts to clear a warning from a departed or replaced membership are rejected. The clear operation records a reason and timestamp.
- Warning history is paginated and retained across membership generations. A warning from a prior membership is presented as archived and cannot be cleared or counted toward a later membership's three-warning threshold.
- Removals, rank changes, invites, declines, warnings and departures are recorded in V80 action history.

## Endpoints
GET /v80/gangs/members; POST /v80/gangs/leadership/transfer; POST /v80/gangs/invites; GET /v80/gangs/invites; POST /v80/gangs/invites/accept; POST /v80/gangs/invites/decline; POST /v80/gangs/members/rank; POST /v80/gangs/members/remove; POST /v80/gangs/leave; POST /v80/gangs/members/warnings; POST /v80/gangs/members/warnings/clear; GET /v80/gangs/audit?limit=50.

## Validation boundary
Automated API regression tests run in GitHub Actions. Godot editor/runtime, multiplayer concurrency under load, PostgreSQL production migration and physical Android validation remain separate release gates.

The client exposes a global invitation inbox so a player can accept or decline an invitation without entering the gang headquarters.
