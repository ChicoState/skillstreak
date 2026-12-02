# ADR-008: Rework dog-tag cosmetics into application themes

## Status

Accepted

## Context

The original cosmetic shop treated dog-tags as a small identity-badge style.
The desired experience is more valuable when a purchased cosmetic changes the
colors of the signed-in application. Existing users may already own or equip
the seeded dog-tag records.

## Decision

Treat the existing dog-tag catalog records as app themes. Preserve their stable
identifiers, ownership rows, and equipped selections while migrating their
kind and display names. Store the selected item in a `selected_theme` slot.

An equipped theme overrides the profile color palette on every signed-in page.
Users can unequip it, which restores the profile palette. The first catalog is
fixed and curated; only the three approved presentation keys—Slate, Sunrise,
and Obsidian—may select CSS theme tokens.

## Alternatives considered

- Delete dog-tag records and recreate themes: rejected because it could discard
  existing ownership and equipped selections.
- Remove profile palettes: rejected because users need a fallback after
  unequipping and existing settings remain useful.
- Let database values become CSS selectors: rejected because only curated theme
  keys should control application styling.

## Consequences

- The migration must preserve existing cosmetic state.
- Signed-in templates use one resolved active theme.
- The shop now has Titles, Themes, and Abilities categories.
- Skill Freeze remains a progression-protection ability, not a theme.
