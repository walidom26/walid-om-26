# Duty-end fleet return audit integration
Date: 2026-12-30

Ending a faction shift revoked active vehicle leases and closed the legacy checkout
row, but did not create the V57 fleet-return ledger record. The duty-end workflow now
writes one V57 return row for each active lease it closes, in the same database
transaction as duty termination and lease revocation.

Automatic duty-end returns are explicitly distinguished from physical return
inspections. The V57 inspection row is a checkout baseline and must not be copied
into the return record as if it were a fresh reading. Automatic returns therefore
record a clearly labelled default snapshot (100% fuel, good condition) and a note
that no return inspection was submitted.

The Army operations regression test verifies the ledger row, ownership, faction,
vehicle model and automatic-return marker. Tests have not been executed in this
environment; CI validation remains required.
