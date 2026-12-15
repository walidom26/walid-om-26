# V57 — Used vehicle auctions in the personal garage

## Seller flow
- The player selects a vehicle already owned and stored in the personal garage.
- The player enters a starting price in USD and may optionally enter a buy-now price.
- The UI validates a positive starting price and requires buy-now to be greater than or equal to the starting price.
- The existing auction endpoint creates a 24-hour vehicle listing. The backend removes the vehicle from normal garage availability and locks it while listed.

## Buyer flow
- The garage loads active auction listings and filters vehicle listings.
- Each listing shows title, seller account, starting price, current highest bid and expiry.
- A buyer can submit a bid; the UI displays the current minimum bid (max(start price, highest bid + 1)).
- When configured, buy-now is available.
- The existing backend debits bids into escrow, refunds the previous leading bidder when outbid, and transfers the vehicle to the buyer on buy-now. Vehicle ownership, bank balance, and auction state are validated by the server.

## Existing backend caveat
- The reviewed backend exposes create/list/bid/buy-now routes. This client addition does not add an auction settlement worker for listings that reach their end time; do not assume timed-out auctions automatically settle until that server workflow is verified or implemented.

## Files
- scripts/systems/personal_garage_dashboard.gd

## Verification limits
- Static source inspection only. No Godot runtime, Android build, or live backend transaction test was run.
