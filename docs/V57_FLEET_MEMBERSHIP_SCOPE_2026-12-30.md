# V57 active fleet membership scope
Date: 2026-12-30

The active fleet snapshot is now scoped to the player's current faction membership as
well as the lease owner, active flag, and expiry timestamp. If membership changes while
an older faction lease remains marked active, the old vehicle is no longer presented as
a currently issued vehicle under the new faction.

A regression test changes the member's faction after seeding a valid police lease and
asserts that the active snapshot returns no vehicle. The old lease is not deleted or
silently reassigned; existing return and audit workflows remain authoritative.

The test is committed but has not been executed in this environment. CI validation is
required before merge.
