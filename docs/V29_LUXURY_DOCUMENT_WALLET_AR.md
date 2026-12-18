# V29 — Luxury Document Wallet

## Documents
1. Identity card: character name, player/identity IDs, occupation class and violation counters.
2. Driving licence: issued licence records and status.
3. Vehicle specifications: VIN-style server ID, model, plate, owner, insurance, inspection placeholder, upgrades and condition.
4. Work record: faction members only; current faction/rank, promotion-related faction action entries, discipline-related entries and leave status. Civilian and gang profiles receive no work record.
5. Property ownership card: counts and itemized owned vehicles, properties, businesses and land categories. Counts come from server-owned rows, never client input.

## Request and presentation
- Player may present their own document; server returns a verified snapshot with a 30-second display window and 2 m intended view radius.
- Only on-duty Police, Army and Republican Guard members at rank 1+ can request another player's document.
- Target player explicitly approves or rejects each request.
- Requests are stored server-side and decisions are single-use.
- Vehicle specification requests must identify a vehicle currently owned by the target.

## Integration limits
- Property ownership card is an inventory statement, not a valuation certificate: estimated total value and rental state remain unset until the economy/lease ledger supplies authoritative fields.
- Technical inspection is shown as a neutral valid placeholder until a dedicated inspection ledger is connected; no false inspection history is fabricated.
- Age, fine categories and historical faction promotion snapshots remain empty where the existing server has no authoritative source.
- Two-metre presentation is a client display contract; true nearby-player rendering requires the multiplayer presentation event to be wired and device-tested.
- Existing V28 driver-license application and V28 vehicle registration workflows remain intact.

## Verification
Run python tests/test_documents_v29.py. This is a static integration check, not a substitute for Godot parser/runtime, backend integration, multiplayer, or physical Android testing.
