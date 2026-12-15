# V57 — Friday Six-Round Elimination Championship

## Player experience
- Every Friday, registration opens at 19:45 (Africa/Algiers game clock); event starts at 20:00.
- Registration closes at 20:00; capacity is 100 eligible unique players.
- Six rounds progress 100→80→50→30→20→10→3.
- Each round closes immediately when the required number of server-validated finishers is reached; no fixed duration.
- Rounds 1–5 have a three-minute intermission with qualified/eliminated roster, next-route preview, countdown and grid assignment.
- The first three valid final finishers form the podium. All ten final entrants receive the finalist reward.

## Rewards
| Standing | Podium bonus | Finalist reward | Total |
|---|---:|---:|---:|
| 1st | $1,000,000 + 50 Gold | $100,000 + 2 Gold | $1,100,000 + 52 Gold |
| 2nd | $800,000 + 30 Gold | $100,000 + 2 Gold | $900,000 + 32 Gold |
| 3rd | $500,000 + 10 Gold | $100,000 + 2 Gold | $600,000 + 12 Gold |
| 4th–10th | — | $100,000 + 2 Gold | $100,000 + 2 Gold |

No entry fee. Settlement must be idempotent and recorded in cash transactions and Gold ledger.

## Rules engine
backend/app/v57_friday_championship.py contains pure helpers for registration timing, round thresholds, break timing and reward calculation. It filters duplicate finish events and non-entrants. Finish order must originate from server-validated checkpoint completion.

## Integration status
This rules engine is not yet a live tournament service. Existing V52 endpoints model one race and still require persistent tournament/round/entry records and routes. Required work: atomic 100-player registration; persisted weekly tournament; six rounds; authoritative finish ordering; 3-minute transitions; automatic one-time prize settlement; Arabic live dashboard, standings, countdown, route previews and podium; end-to-end API and Android tests.

## Fair engagement
Use optional reminders, clear rules, visible progress, skill-based rewards and fair matchmaking. No paid entry, randomized paid rewards, artificial loss-aversion timers or pressure mechanics.
