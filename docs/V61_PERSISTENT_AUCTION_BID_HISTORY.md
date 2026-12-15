# V61 — Persistent auction bid history

## Delivered
- Added the `auction_bids` database model to persist every accepted bid, not just the current highest bidder.
- Each accepted bid is retained with its amount, account, listing, timestamp, and state.
- When a player is outbid, the previous leading bid is marked `outbid`; the existing bank refund and wallet ledger entry remain in place.
- When a timed auction settles, the winning bid is marked `won`.
- When buy-now closes an auction with a current bidder, that bidder is refunded, their leading bid is marked `refunded`, and a wallet refund transaction is recorded.
- Added authenticated `GET /auction/bids/mine`, returning up to 100 of the player's bid records, including historical bids after they have been outbid.
- Added API client integration and an Arabic garage panel showing current leading bids, outbid/refunded status, and wins.

## Data compatibility
- The new table is created by the project's existing SQLAlchemy metadata initialization on startup. Existing auction listings and wallet transactions are not rewritten.
- Bids made before V61 cannot be reconstructed if their history was not previously stored.

## Verification
- Static source checks only. Live database migration/startup, API integration, Godot parsing/runtime, and Android device tests were not run.
