# WISE CITY RP V77 — Weekly Gang Seasons

- Weekly season windows begin Monday at 00:00 game time (UTC+01:00) and end seven days later.
- Ranking is computed server-side from V73 activities completed inside the season window. The current week remains live; claims are calculated only from the previous fully closed week so standings cannot shift during prize collection.
- Score = 100 points per completed activity + the influence actually awarded by those activities.
- Deterministic tie-breaks: score, completed activity count, then gang ID.
- Top-three rewards: 1st 10,000 cash / 20 diamonds / 500 influence; 2nd 6,000 / 12 / 300; 3rd 3,000 / 6 / 150.
- Only gang leaders and deputies can claim. A unique season_key + gang_id claim row prevents duplicate or concurrent claims.
- Rewards update gang economy balances and write one ledger entry per currency.
- The HQ dashboard shows season standings and claim state.

No training attendance or unverified target hits are counted as season points. No destructive migration.
