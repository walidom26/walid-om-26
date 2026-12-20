# V57 — Twice-Weekly Six-Round Championship

## Schedule
- Every Tuesday and Friday at 20:00 بتوقيت اللعبة.
- Registration opens at 19:45 and closes at 20:00.
- The game clock is internally aligned with Algeria's current civil time; player-facing labels must say only **توقيت اللعبة**.
- Entry fee: $30,000 per registered player. The schedule advertises the fee; the live V52 join endpoint still requires atomic debit/refund integration before collection is active.

## Competition
- Capacity: 100 eligible unique players.
- Six rounds progress 100→80→50→30→20→10→3.
- Each round closes when the required number of server-validated finishers is reached.
- Rounds 1–5 have a three-minute intermission.
- The first three valid final finishers form the podium.

## Exact prizes — no stacking
| Final place | Total cash | Gold |
|---|---:|---:|
| 1st | $800,000 | 30 |
| 2nd | $500,000 | 20 |
| 3rd | $300,000 | 10 |
| 4th–10th | $100,000 each | 0 |

The podium amounts are the complete prizes for those places. Do **not** add the $100,000 award to first, second, or third. Only places 4–10 receive $100,000. The $30,000 entry fee is separate from prizes. Listed prizes are paid only after administrative verification.

## Rules engine
`backend/app/v57_friday_championship.py` calculates round progression and exact non-stacking payouts. Finish order must originate from server-validated checkpoint completion.

## Integration status
The rules engine and schedule configuration are not yet a live multi-round tournament service. V52 currently models a single race; persistent tournament/round/entry records, atomic fee debit/refund policy, automatic transitions, idempotent one-time settlement, and the in-game dashboard remain to be integrated. The canonical clock helper is registered as an autoload and is now used by the main HUD date/time display and world day/night lighting. Other independent date/time consumers should be migrated to the same helper as they are touched.

## Fair engagement
Use optional reminders, clear rules, visible progress, skill-based rewards and fair matchmaking. Avoid coercive pressure mechanics or paid random rewards.
