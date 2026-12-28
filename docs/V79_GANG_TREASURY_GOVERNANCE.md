# WISE CITY RP — V79 Gang Treasury Governance

## Purpose
Replace unilateral gang-vault payouts with an auditable request-and-approval flow.

## Player flow
1. Any active gang member submits a withdrawal request with a bounded amount and a reason.
2. The request is visible to active members of that same gang.
3. Only the gang leader or deputy can approve it.
4. The requester cannot approve their own request.
5. Approval atomically reserves the pending request, debits the gang cash balance, credits the requesting player's profile, records both accounting events, and marks the request approved.
6. The requester may cancel only their own pending request.

## Security and accounting
- The legacy V73 direct withdrawal endpoint now returns HTTP 410 and directs clients to V79.
- Request IDs are scoped to the caller's gang; another gang cannot read or approve them.
- A conditional pending-to-processing update prevents two concurrent approvals from paying twice.
- Treasury write operations lock the current membership, gang leadership and assigned-rank rows on PostgreSQL; SQLite uses the serialized write transaction.
- The treasury debit is conditional on sufficient balance.
- A failed balance or profile update raises an error and rolls back the transaction.
- The V73 gang ledger records the payout and the approver action.
- Requests are bounded to 1–1,000,000 cash and require a reason of 8–180 characters.
- The list endpoint returns at most the latest 50 requests.

## API
- POST /v79/gangs/treasury/requests
- GET /v79/gangs/treasury/requests
- POST /v79/gangs/treasury/approve
- POST /v79/gangs/treasury/cancel
- POST /v79/gangs/treasury/reject

## Client
The gang HQ dashboard replaces the direct withdraw action with a request form, shows the request ID, and provides refresh, approve, reject and cancel controls. The request list exposes recent IDs, amounts, reasons and statuses. Server permissions remain authoritative; hiding a control in the UI is not treated as security.

## Validation
The isolated regression suite covers one-time payment, self-approval denial, repeat approval denial, insufficient funds, cancellation, listing, and request validation. The prior V73 vault test is updated to verify the legacy direct withdrawal route is disabled. GitHub Actions and Godot/Android runtime checks must pass before merge or release.
