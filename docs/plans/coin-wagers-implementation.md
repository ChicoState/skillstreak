# Implementation Plan: Virtual Coin Wagers

1. Convert the existing immutable reward ledger into a signed non-zero ledger;
   retain positive award APIs and add a serialized debit operation.
2. Add the `wagers` app with a snapshot of one selected skill's supported goal
   window, stake, status, and settlement time.
3. Create wagers transactionally, settling wins immediately when their completion
   count reaches the snapshot target and losses lazily on the next app action after
   the deadline.
4. Surface wagers in selected-skill detail, with creation, cancellation before a
   first check-in, active status, and recent outcome history.
5. Reconcile wagers after selected-skill completion and prevent an undo that would
   invalidate a settled win.
6. Cover funds, limits, duplicate windows, daily/weekly snapshots, success,
   failure, idempotent settlement, and undo behavior with pytest-django.
