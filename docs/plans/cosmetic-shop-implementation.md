# Implementation Plan: Cosmetic shop and streak freeze

## Completed slices

1. Added `cosmetics` catalog, ownership, selection, and freeze-use models with
   migrations and deterministic starter catalog data.
2. Added atomic coin-spend purchases with user-row locking, immutable spend
   records, unique ownership, and idempotency keys.
3. Added authenticated shop, purchase, equip, and freeze routes.
4. Added dashboard title presentation and a freeze action for missed
   single-date episodes.
5. Reworked dog-tag catalog records into themes without losing identifiers,
   ownership, or equipped selections.
6. Added application-wide active-theme resolution with profile-palette fallback.
7. Added application and browser tests for purchase, rollback, duplication,
   selection, authorization, theme precedence, unequipping, freeze fairness,
   and signed-in display.

## Design decisions

- Coin awards remain positive immutable ledger entries. Purchases use a
  separate positive debit ledger, so the balance is awards minus spends.
- The purchase transaction locks the account row; coin awards use the same lock
  protocol so balance checks serialize with rewards.
- Freeze-aware streak display is separate from reward eligibility. Reward
  calculations explicitly exclude protected dates to prevent a freeze from
  awarding progression.
- Existing unavailable items remain selectable by their owners.
- Existing dog-tag records are migrated to themes in place so stable identifiers,
  ownership, and equipped selections survive the product rework.
- The equipped theme is the single source of truth for signed-in colors; the
  existing profile palette is the fallback after unequipping.

## Verification

```bash
docker compose run --rm web pytest -q
docker compose run --rm web ruff format --check .
docker compose run --rm web ruff check .
docker compose run --rm web python manage.py makemigrations --check --dry-run
docker compose run --rm web python manage.py check
```
