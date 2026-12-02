# ADR-007: Use a separate spend ledger and non-rewarding streak freezes

## Status

Accepted

## Context

The first coin slice records only positive earned awards. A cosmetic shop needs
atomic debits, durable ownership, retry safety, and a streak-protection item
without changing completion records or creating pay-to-win progression.

## Decision

Use a separate immutable positive `CoinSpend` ledger and calculate balance as
positive awards minus spends. Purchase and ownership writes happen in one
transaction while locking the account row. A Skill Freeze records a protected
date separately from `DailyCompletion`; dashboard streak display may include it,
but reward calculations exclude it.

## Alternatives considered

- Signed entries in the existing award ledger: rejected because it would change
  the established positive-award invariant and blur reward/audit semantics.
- Creating a completion for a freeze: rejected because it would award XP and
  could trigger streak coins or milestones.
- Automatic freeze consumption: rejected because members should explicitly
  choose when to spend a limited charge.

## Consequences

- Balance queries read two immutable ledgers.
- Purchase and award services must retain the shared account-row lock order.
- Freeze logic must remain explicit about the difference between streak display
  and progression rewards.
