# V29 — Luxury Document Wallet

## Documents
1. Identity card: character name, player/identity IDs, occupation class and violation counters.
2. Driving licence: issued licence records and status.
3. Vehicle specifications: VIN-style server ID, model, plate, owner, insurance, inspection placeholder, upgrades and condition.
4. Work record: permanent career archive for every character, including civilians and gang members. It preserves each separate service period, including repeated re-entry to the same faction, join time, entry rank, every promotion/demotion, highest rank, penalties, exit time/type/reason and permanent-exclusion state.
5. Property ownership card: counts and itemized owned vehicles, properties, businesses and land categories. Counts come from server-owned rows, never client input.

## Request and presentation
- Player may present their own document; server returns a verified snapshot with a 30-second display window and 2 m intended view radius.
- Only on-duty Police, Army and Republican Guard members at rank 1+ can request another player's document.
- A player can resign through the server-audited resignation route; resignation, expulsion and permanent expulsion are kept in the career archive. Permanent expulsion is enforced against both command-based enrollment and the faction application/review workflow.
- Target player explicitly approves or rejects each request. The UI lists nearby players within 2 m; the server independently checks the persisted player positions and rejects requests outside that range.
- Requests are stored server-side and decisions are single-use.
- Vehicle specification requests must identify a vehicle currently owned by the target.

## Integration limits
- Property ownership card is an inventory statement, not a valuation certificate: estimated total value and rental state remain unset until the economy/lease ledger supplies authoritative fields.
- Technical inspection is reported as not recorded until a dedicated inspection ledger is connected; no false inspection history is fabricated.
- Age and fine categories remain unavailable where the existing server has no authoritative source. Historical entries are populated from authoritative faction action logs; older periods without logs are explicitly unknown rather than assigned invented dates.
- Two-metre request authorization is checked against server-persisted positions. The actual animated hand-held document prop and remote-player presentation event still require multiplayer scene integration and device testing.
- Existing V28 driver-license application and V28 vehicle registration workflows remain intact.

## Verification
Run python tests/test_documents_v29.py. This is a static integration check, not a substitute for Godot parser/runtime, backend integration, multiplayer, or physical Android testing.
