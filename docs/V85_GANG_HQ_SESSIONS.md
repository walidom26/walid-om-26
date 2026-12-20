# V85 — Gang HQ entry sessions and security audit

## Relationship to V73 and V76
- V73 remains the source of truth for six headquarters, six private rooms per headquarters, stable gang-to-room assignment and the single main entrance.
- V76 remains the source of truth for HQ lockdown and security state.
- V85 does not allocate a second room catalogue or replace V73's private-room routing.

## Session lifecycle
- Every successful V73 main-door entry now issues a cryptographically random session token.
- Only a SHA-256 token hash is persisted; the raw token is returned once to the authenticated client.
- One active HQ session per account. Re-entry replaces the previous session without changing the gang's assigned room.
- The session expires after ten minutes unless a heartbeat renews it.
- Heartbeats re-check active V24 membership, same gang identity and V76 lockdown state.
- Membership removal or lockdown revokes the session; expiry fails closed.
- Explicit exit invalidates the token and appends an audit event.
- Tokens are account-bound and cannot be used by another account.

## Audit
The append-only `v85_gang_hq_access_log` records entry grants, session replacement, exit, expiry and revocation. Captain rank or higher can inspect the latest 100 events for their own gang only.

## API
- Existing `POST /v73/gangs/hq/enter` returns the V73 destination plus `session_token` and `session_expires_at`.
- `POST /v85/gangs/hq/heartbeat` renews a valid session.
- `POST /v85/gangs/hq/exit` closes the caller's session.
- `GET /v85/gangs/hq/audit` returns the latest 100 events to captain/deputy/leader.

## Boundaries
This is a server-side authorization lease for the existing client-side room routing. It does not claim to add authoritative server-side physics replication, remote player instance isolation or a dedicated multiplayer scene server. Those require the world-session/scene transport layer to be connected separately.
