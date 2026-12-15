# V57 — Twice-Weekly Six-Round Championship

## Schedule
- The event runs every Tuesday and Friday at 20:00 in the Africa/Algiers timezone.
- Registration opens at 19:45 and closes at 20:00.
- Game clock and event schedule use the IANA timezone `Africa/Algiers`, not a hard-coded UTC offset.
- Entry fee: $30,000, charged once per registered account. The current schedule/rules configuration advertises this fee; the live V52 join endpoint still needs the atomic debit integration before this fee is actually collected.

## Player experience
- Capacity is 100 eligible unique players.
- Six rounds progress 100→80→50→30→20→10→3.
- Each round closes when the required number of server-validated finishers is reached.
- Rounds 1–5 have a three-minute intermission with qualified/eliminated roster and next-route preview.
- The first three valid final finishers form the podium.

## Rewards
| Standing | Base award | Podium bonus | Total |
|---|---:|---:|---:|
| 1st | $100,000 | $800,000 + 30 Gold | $900,000 + 30 Gold |
| 2nd | $100,000 | $500,000 + 20 Gold | $600,000 + 20 Gold |
| 3rd | $100,000 | $300,000 + 10 Gold | $400,000 + 10 Gold |
| 4th–10th | $100,000 | — | $100,000 |

Only the top three receive Gold. The top ten receive the $100,000 base cash award. The $30,000 entry fee is separate from the prize settlement.

## Rules engine
`backend/app/v57_friday_championship.py` contains pure helpers for registration timing, round thresholds, break timing and reward calculation. It filters duplicate finish events and non-entrants. Finish order must originate from server-validated checkpoint completion.

## Integration status
The rules engine and schedule configuration are not a live multi-round tournament service. The V52 endpoints currently model a single race and still require persistent tournament/round/entry records, fee debit/refund policy, automatic transitions, and one-time tournament settlement. Arabic live dashboard, standings, countdown, route previews, podium, and end-to-end tests are also still required.

## Fair engagement
Use optional reminders, clear rules, visible progress, skill-based rewards and fair matchmaking. Avoid coercive pressure mechanics or paid random rewards.
