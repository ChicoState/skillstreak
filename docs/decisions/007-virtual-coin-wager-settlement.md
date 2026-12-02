# ADR-007: Settle virtual coin wagers from a signed ledger

## Status

Accepted

## Context

The original coin ledger represented only positive earned rewards. A double-or-
nothing wager needs an auditable stake debit and a safe exactly-once win credit.
The MVP needs daily, weekly, and monthly selected-skill goals now, but should not
preclude future opponent wagers.

## Decision

Use a signed, non-zero immutable `CoinLedgerEntry` ledger. Creating a wager
debits the stake exactly once; success creates a unique `2 × stake` win entry;
failure retains the debit. `Wager` stores an immutable snapshot of the member's
skill, goal window, target, stake, and UTC timezone. Settlement is lazy on
dashboard load and completion actions, with database row locks and unique event
keys. The first version is strictly single-player.

## Consequences

Balances remain derived and auditable while writes are serialized per account.
There is no background worker dependency, but an expired wager shows as settled
when the member next opens or interacts with the application. Multi-member play
can later add participants without changing the current goal snapshot or ledger
rules.
