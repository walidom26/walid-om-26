# V56 — Player-to-player vehicle sale offers

## In-game garage marketplace
- The personal garage now includes a player-to-player vehicle offer panel.
- Seller enters the buyer's account ID and the agreed USD price, selects an owned vehicle, and sends an offer.
- Client-side checks require a selected owned vehicle, positive buyer ID/price, and a vehicle stored in the garage.
- The existing authenticated backend endpoints remain the source of truth; no duplicate sale routes were introduced.

## Two-party agreement and protections
- Both seller and named buyer can see their pending offers.
- Each party can confirm or cancel; the backend completes transfer only after both parties confirm.
- Backend validates ownership, stored status, buyer identity and bank balance, and rejects impounded, auction-listed or already-offered vehicles.
- On completion, ownership transfers to the buyer, the vehicle remains stored and locked, buyer bank is debited and seller bank is credited.
- Offers expire after 24 hours according to the existing backend implementation.

## Files
- scripts/systems/personal_garage_dashboard.gd

## Verification limits
- Source-level review only; no Godot 4.7 runtime or Android device test was available.
- UI/API flow is wired to existing methods. Server-side rules were inspected, not exercised against a running backend.
