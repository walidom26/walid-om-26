# V52 — Street Racing and Gold Wallet

## Scope

This additive implementation is on the `racing-championship-v52` branch. It does not modify `main` or merge into the release branch.

- Race capacity is capped at 100 entrants.
- Entrants must choose an owned, non-stored, non-destroyed vehicle.
- Entrants need an active, unexpired car driving licence from the V28 civic system.
- A race is defined by 2–50 ordered world-space checkpoints. Each checkpoint has a key, x/y/z coordinates, and a 3–40 metre radius.
- The server checks the latest saved player position, its freshness (5 seconds), checkpoint order, and a minimum 2-second checkpoint interval.
- The server records finish order and settles only the top three.
- Settlement is idempotent per race/account through a unique prize row.
- Cash prizes are posted to the existing cash wallet and transaction history. Gold is stored in a separate wallet with a before/after ledger.

## Agreed prizes

| Place | Cash | Gold |
|---|---:|---:|
| 1 | $1,000,000 | 15 |
| 2 | $700,000 | 10 |
| 3 | $400,000 | 5 |

No entry fee is charged in this version.

## API

- `GET /v52/races` — list races, route checkpoints, and the authenticated player's entry progress.
- `POST /v52/races` — admin-only race creation.
- `POST /v52/races/{id}/join` — join with an owned `vehicle_id`.
- `POST /v52/races/{id}/start` — admin-only start and timer reset.
- `POST /v52/races/{id}/checkpoint` — submit the next checkpoint key; server validates the latest saved position.
- `GET /v52/races/{id}/leaderboard` — finish order.
- `POST /v52/races/{id}/settle` — admin-only settlement. Unfinished entries become DNF only after the 15-minute timeout.
- `GET /v52/wallet/gold` — Gold balance.
- `GET /v52/wallet/gold/ledger` — Gold transaction history.

## Admin route payload example

```json
{
  "title": "Downtown Sprint",
  "max_players": 100,
  "checkpoints": [
    {"key": "start", "x": 12.0, "y": 0.5, "z": 8.0, "radius": 12.0},
    {"key": "bridge", "x": 90.0, "y": 0.5, "z": -20.0, "radius": 14.0},
    {"key": "finish", "x": 180.0, "y": 0.5, "z": 35.0, "radius": 12.0}
  ]
}
```

Coordinates must be measured from the actual WISE CITY map; the example values are illustrative and are not a prebuilt route.

## Client integration

The Arabic racing dashboard is instantiated by `scripts/main.gd`. It exposes race listing, join, leaderboard, admin create/start/settle controls, loads the player's owned vehicles from `/vehicles/mine`, and offers only healthy vehicles that are outside the garage. It submits a checkpoint when the local player/vehicle enters the checkpoint radius. While a player is registered in a race, the client attempts to save player position every 1.5 seconds so the server's 5-second freshness check can be met. Because the HTTP client allows one request at a time, race list, Gold balance, and garage requests are sequenced through request-completion callbacks.

## Important verification limits

This branch has been committed to GitHub, but it has not yet been run in Godot or against a live backend. A static review found and fixed the finish-checkpoint length reference, the Arabic dashboard's garage selection now uses the actual owned-vehicle API, and its single-request HTTP calls are sequenced. No CI workflow run was found for these commits. The player-position endpoint currently accepts client-reported coordinates; the checkpoint proximity check is therefore a useful consistency gate, not a complete anti-teleport/anti-cheat solution. Production release still requires authoritative vehicle movement validation, server integration tests, Android testing, and real checkpoint placement on the map.

## Manual acceptance checklist

1. Start backend against a fresh test database and verify V52 tables are created.
2. Create a test citizen, buy a car, obtain an active V28 car licence, and log in.
3. As admin, create a route using measured map coordinates.
4. Confirm the 101st entrant is rejected and duplicate joins do not create extra entries.
5. Confirm unlicensed players and players using another account's car are rejected.
6. Confirm out-of-order and out-of-radius checkpoints are rejected.
7. Confirm checkpoint submissions require fresh position and obey the cooldown.
8. Finish at least three entrants and verify exact cash/Gold awards.
9. Retry settlement and verify no duplicate prizes are created.
10. Test disconnect/reconnect, low network quality, Arabic RTL layout, and Android touch targets.
