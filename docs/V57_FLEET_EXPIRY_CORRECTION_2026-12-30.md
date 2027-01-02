# V57 fleet lease expiry correction
Date: 2026-12-30

The active fleet snapshot previously selected rows marked active without checking their
expiry timestamp. An expired lease could therefore continue to appear as an active
vehicle in the player's fleet screen until another workflow reclaimed the stale row.

The active snapshot now requires both the active flag and an expiry time later than the
current server time. A regression test seeds an expired-but-still-active row and verifies
the endpoint reports no active vehicle.

This does not change lease duration, checkout permissions, vehicle return behavior, or
the authoritative expiry cleanup performed by the checkout workflow. The test has been
committed but not executed in this environment; CI must validate it before merge.
