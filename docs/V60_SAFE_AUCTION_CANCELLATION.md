# V60 — Safe seller cancellation for vehicle auctions

## Delivered
- Added authenticated `POST /auction/listings/{listing_id}/cancel`.
- Only the original seller can cancel an open listing.
- Cancellation is rejected once any bid exists; bidder escrow is never touched.
- For vehicle listings, the server verifies that the seller still owns the listed vehicle and that it is not leased or otherwise in an inconsistent state.
- A valid cancellation returns the vehicle to the seller's garage, locked and stored, clears stale lease fields, and marks the listing `cancelled`.
- Inconsistent vehicle references/states are moved to `review` instead of transferring or releasing anything.
- Added the authenticated Godot API client method and a seller-only UI action, shown only while the listing has no bids.
- The garage refreshes after cancellation so the returned vehicle is visible again.

## Verification
- Static source checks only: route ownership guard, no-bid guard, vehicle-state guard, garage return, API path, and UI visibility/refresh.
- Godot runtime, live backend, database concurrency, and Android device tests were not run.
- Listings with bids remain non-cancellable. Their escrow is preserved for normal auction settlement.
