# V68 faction armory — cumulative inventory regression
Date: 2026-12-30

Adds isolated API integration coverage for the existing faction armory implementation.

- Rank 8 collects every cumulative weapon unlock and every supply unlocked through rank 8.
- Replaying collection cannot re-issue owned weapons or bypass each supply's independent cooldown.
- A ready supply is still issued when a different supply remains on cooldown.
- Inventory quantities and cooldown rows are checked in persisted database state.
- Off-duty accounts are denied without creating armory assets.

This pass does not change weapon balance, supply quantities, cooldown durations, faction eligibility, or live player inventory. The tests are committed but have not been run in this environment; CI execution is still required before merge. PostgreSQL concurrent first-claim behavior remains a separate validation item.
