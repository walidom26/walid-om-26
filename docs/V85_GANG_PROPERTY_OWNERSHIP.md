# V85 — Gang-owned property titles and shared treasury acquisition

## Ownership model
V85 extends the existing `owned_properties` records with `owner_type` and `owner_gang_id`. Personal records retain `owner_type='player'`; group acquisitions set `owner_type='gang'` and bind the property to a gang ID. The existing `owner_account_id` remains the account that initiated the acquisition for provenance only; it is not the legal title owner of a gang property.

The `v85_gang_property_titles` table is the authoritative group title record. It records the gang, initiating officer, purchase price, access policy, active status and timestamps. V85 creates additive schema migrations and preserves all existing personal properties as player-owned.

## Acquisition
- Only the gang leader or deputy may acquire a catalog property.
- The key must exist in the existing `PROPERTY_CATALOG`; V85 does not invent a parallel catalog or price.
- The full price is deducted from the existing V73 gang economy cash balance with a conditional atomic update.
- Insufficient balance fails without creating a property or title.
- A shared catalog-claim table is backfilled from existing owned-property rows and atomically claims each catalog key, preventing concurrent personal-vs-gang or gang-vs-gang duplicate purchases. A property already owned by a player or another gang cannot be acquired again.
- An acquisition event is appended to the V85 title ledger.

Endpoint: `POST /v85/gangs/properties/acquire` with `property_key`.

## Access and governance
- Default property access is `member`, and is checked against current active V24 membership plus V73 rank assignment.
- Supported policies: `member`, `coordinator`, `captain`, `leadership`.
- Leader/deputy manage furniture, guest access and door configuration. Deputies may tighten the property access policy; only the leader may loosen it.
- Explicit `PropertyAccess` guest entries can grant a non-member use access; they cannot grant management privileges.
- Removing a member or revoking guest access takes effect on the next property request; an inactive former member cannot retain access through a stale guest record.
- Guest access grants/revocations and policy changes are included in the title audit.

## Existing property API safety
The existing property list, furniture, guest-access and door routes now use gang title membership/policy checks. Personal rent, sale and auction routes reject gang-owned property, so the account that initiated the purchase cannot privately sell or rent a group asset. The ordinary personal purchase flow remains unchanged.

## Endpoints
- `GET /v85/gangs/properties`: list current gang titles and effective entry access.
- `POST /v85/gangs/properties/policy`: update a property's rank policy.
- `GET /v85/gangs/properties/{property_id}/audit?limit=50`: leadership-only title, policy and guest-access event history.

## Boundary
This is actual database-backed gang title ownership and shared treasury purchase. It does not yet add multi-gang sale/transfer acceptance, recurring property taxes, or property-specific business income. Those require separate economic workflows rather than silently changing legal title.
