# WISE CITY RP — Official faction payroll regression pass
Date: 2026-12-30

## Coverage added

A dedicated isolated-database integration suite exercises the existing server-authoritative
30-minute payroll route across Police, Army, Republican Guard and EMS.

- Verifies all 56 combinations: 14 public ranks across Police, Army, Republican Guard and EMS, using the configured salary table and shared rank-XP schedule.
- Includes the top public rank (13 / legacy stored rank 14) and confirms its final configured values.
- Replays the salary request immediately and verifies the cooldown prevents a second
  wallet credit or XP award.
- Verifies an off-duty member cannot collect either money or faction XP.
- Checks persisted faction progress and wallet transaction records, not only response JSON.

## Scope

This pass does not change economy values, rank thresholds, duty semantics, or payout timing.
It adds runtime integration coverage around the live payroll behavior and guards against
regressions that could silently pay the wrong rank, double-pay a member, or reward off-duty
accounts.

## Verification boundary

The test file is committed but has not been executed in this environment. CI or a local
backend test run must confirm dependency and runtime compatibility before this PR is marked
ready or merged. PostgreSQL concurrency and Android/Godot behavior are outside this suite.
