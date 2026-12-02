# Spec: Cosmetic shop and streak freeze

## Objective

Give earned in-app coins a non-pay-to-win purpose by allowing signed-in
members to buy predefined titles, app themes, and repeatable skill-freeze
charges. Existing completion, XP, and coin-reward rules remain unchanged.

## Domain rules

- Every catalog item has a stable identifier, display name, price, kind, and
  availability state.
- Titles and themes are unique purchases. A member cannot buy either
  item twice.
- Skill Freeze is repeatable and grants one charge per purchase.
- Purchases lock the member balance and atomically record the coin spend and
  ownership. Failed purchases have no side effects.
- A member may equip one owned title and one owned theme, or unequip either
  cosmetic to restore the profile palette.
- An equipped theme overrides the profile palette across every signed-in page.
  When no theme is equipped, the profile palette remains active.
- Unavailable items cannot be newly purchased; existing owners retain access.
- Themes are a small fixed catalog of predefined visual palettes. The initial
  catalog is Slate, Sunrise, and Obsidian. There is no user-entered text or
  uploaded artwork.
- A freeze is manually applied to one already-missed date-based scheduled
  occurrence that is still scheduled. Flexible weekly/monthly target episodes
  without a single occurrence are rejected rather than guessing. It consumes
  one charge, creates no completion, and grants no XP, coins, milestone
  progress, leaderboard progress, or other reward.
- Freeze use closes a single-date missed episode. Ambiguous multi-date episodes
  are rejected until a specific date can be selected.

## Success criteria

- Authenticated members can browse the seeded catalog at `/shop/`.
- Purchase, insufficient-funds, unavailable-item, duplicate-ownership,
  idempotent-retry, selection, authorization, and freeze behavior are covered
  by application tests.
- A Playwright flow buys and equips a title and theme, verifies the three shop
  categories, and proves the active theme changes the signed-in experience.
- A Playwright or application flow applies a freeze and proves no completion,
  XP, or coin reward is created.

## Boundaries

- Always: use CSRF-protected POSTs, object-level ownership checks, database
  constraints, transactions, positive immutable ledgers, and regression tests.
- Ask first: real-money purchases, refunds, trading, user-generated cosmetics,
  or competitive rankings.
- Never: deduct coins without granting ownership, expose another member's
  inventory, or make a freeze award progression.
