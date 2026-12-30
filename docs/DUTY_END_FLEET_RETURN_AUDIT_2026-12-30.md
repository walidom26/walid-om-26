# Duty-end fleet return audit integration
Date: 2026-12-30

Ending a faction shift already revoked active vehicle leases and closed the legacy
checkout row, but it did not create the V57 fleet-return ledger record. As a result,
a vehicle automatically returned at shift end could disappear from the active fleet
without appearing in the player's fleet return history.

The duty-end workflow now writes one V57 return record per active lease it closes. It
uses the latest saved V57 inspection values when present; otherwise it records a safe
default return snapshot (100% fuel, good condition, no damage note). The operation
remains inside the same database transaction as duty termination and lease revocation.

The Army operations regression test now asserts that the duty-end vehicle return is
present in the V57 ledger. This change does not create a second return for an already
closed lease. Tests have not been executed in this environment; CI validation remains
required.
