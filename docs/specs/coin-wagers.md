# Spec: Virtual Coin Wagers

## Objective

Let a signed-in member put virtual coins behind one active selected skill goal.
The member stakes coins before completing the current daily, weekly, or monthly
goal; a completed goal returns twice the stake, while an expired incomplete goal
forfeits the stake. Coins are app-only, non-transferable, and have no cash value.

## Success Criteria

- The current supported schedule goal is snapshotted at creation, including its
  window, required completion count, and UTC calendar interpretation.
- Stakes are limited by `WAGER_MIN_STAKE` and `WAGER_MAX_STAKE` and cannot exceed
  the member's ledger-derived balance.
- A stake debit and win credit are immutable ledger records with unique event keys.
- The same wager settles at most once. A win pays `2 × stake`; a loss adds no
  additional ledger entry because the stake was already debited.
- A wager loses only after the UTC date is later than its deadline date.
- Members can view one active wager and recent outcomes on the skill detail page.
- Undo cannot invalidate a settled winning wager. An active wager with no check-in
  can be cancelled and refunded.

## Boundaries

- Always: lock account/wager rows for monetary mutations, check ownership, and
  preserve ledger history.
- Ask first: transferability, cash value, payment integrations, or changes to
  the configured stake limits.
- Never: transfer coins between users or permit a negative balance.

## Out of Scope

Multi-member wagers, invitations, pooled stakes, scheduled background settlement,
cash redemption, and unsupported recurrence rules.
