# V58 — Expired auction settlement

## What changed
- Added a shared backend settlement routine for expired auction listings.
- An expired listing with a highest bidder transfers the vehicle/property to that bidder and credits the seller with the escrowed winning amount.
- The winner is not charged twice: the bid amount was already deducted when the bid was placed.
- A vehicle awarded by auction is transferred into the winner's garage as stored and locked, with any stale lease cleared.
- An expired listing with no bids is closed as `expired`; a listed vehicle is returned to the seller's garage as stored and locked.
- Added authenticated `POST /auction/listings/{listing_id}/settle` for explicit settlement requests.
- `GET /auction/listings` now settles up to 100 expired open listings before returning currently active listings. The existing garage auction refresh therefore also triggers settlement.

## Integrity and duplicate protection
- Settlement locks the listing row and, for vehicle/property listings, the item row where supported by the database.
- A listing is changed away from `open` in the same database transaction as ownership and wallet changes, preventing repeat payouts on subsequent calls.
- If the item ownership/state or required financial profiles do not match the expected auction state, the listing is marked `review` and no ownership transfer or seller payout is performed. The escrow remains untouched for manual reconciliation rather than risking a wrong transfer.

## Important limitation
- This is request-driven settlement, not a continuously running background worker. Expired auctions settle when the auction list is refreshed or the authenticated settle endpoint is called. If nobody requests either action, settlement waits.
- Listings marked `review` need an administrator reconciliation workflow; no automatic refund or forced transfer is performed for inconsistent records.
- Multi-process production deployment still requires database-level transaction/locking validation on the chosen PostgreSQL configuration.

## Verification
- Source-level inspection only. No live database transaction test, concurrency test, Godot runtime test, or Android build was run.
