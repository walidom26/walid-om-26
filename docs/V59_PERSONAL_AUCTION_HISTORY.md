# V59 — Personal auction history and seller-safe auction UI

## Backend
- Added authenticated `GET /auction/mine`.
- Returns the latest 50 listings where the signed-in account is the seller or current highest bidder, including item type, status, seller/bidder role, current bid and end time.
- Expired listings in the returned history are settled through the V58 settlement routine before the history response is returned.
- Active auction listing responses now include `is_owner`, calculated from the authenticated account.

## Android client
- Added `ApiClient.fetch_my_auctions()`.
- Auction listing requests now require authentication to support per-player ownership flags.
- The garage displays a personal auction history with Arabic status labels for active, sold, expired without bids, and manual review.
- The live auction UI no longer displays bid or buy-now controls on the player's own listing; it displays a clear seller notice instead.

## Verification and limitations
- Source-level checks only; no Godot executable was available to parse/run the GDScript and no live backend/database tests were executed.
- History is limited to the latest 50 listings involving the account.
- The V58 request-driven settlement limitation remains: expired listings are finalized when auction lists or personal history are requested, not by a continuously running worker.
