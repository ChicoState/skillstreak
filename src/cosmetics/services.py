"""Transactional shop operations."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from coins.models import CoinReason, CoinSpend
from coins.services import coin_balance

from .models import ShopItem, SkillFreezeUse, UserCosmeticSelection, UserShopItem

CURATED_THEME_KEYS = frozenset({"slate", "sunrise", "obsidian"})


class PurchaseError(ValueError):
    """Raised when a member cannot complete a shop purchase."""


class SelectionError(ValueError):
    """Raised when a member cannot equip a shop item."""


class FreezeError(ValueError):
    """Raised when a member cannot apply a skill freeze."""


@transaction.atomic
def purchase_item(user, identifier: str, *, idempotency_key: str | None = None) -> UserShopItem:
    """Spend coins and grant one catalog item as one atomic operation."""
    locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
    item = ShopItem.objects.select_for_update().get(identifier=identifier)

    if idempotency_key:
        previous_spend = CoinSpend.objects.filter(idempotency_key=idempotency_key).first()
        if previous_spend:
            if previous_spend.user_id != locked_user.pk or previous_spend.shop_item_id != item.pk:
                raise PurchaseError("This purchase request was already used.")
            return UserShopItem.objects.get(user=locked_user, item=item)

    if not item.is_available:
        raise PurchaseError("This item is unavailable.")
    ownership = UserShopItem.objects.select_for_update().filter(user=locked_user, item=item).first()
    if item.is_unique and ownership:
        raise PurchaseError("You already own this item.")
    if coin_balance(locked_user) < item.price:
        raise PurchaseError("You do not have enough coins.")

    CoinSpend.objects.create(
        user=locked_user,
        amount=item.price,
        reason=CoinReason.SHOP_PURCHASE,
        shop_item=item,
        idempotency_key=idempotency_key,
    )
    if ownership:
        ownership.quantity += 1
        ownership.save(update_fields=["quantity"])
    else:
        ownership = UserShopItem.objects.create(user=locked_user, item=item)
    return ownership


@transaction.atomic
def select_cosmetic(user, item_id: int, *, kind: str | None = None) -> UserCosmeticSelection:
    """Equip an owned title or theme for the signed-in member."""
    locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
    ownership = (
        UserShopItem.objects.select_related("item")
        .filter(user=locked_user, item_id=item_id)
        .first()
    )
    if ownership is None:
        raise SelectionError("You must own this item before equipping it.")
    if ownership.item.kind == ShopItem.Kind.SKILL_FREEZE:
        raise SelectionError("Skill freezes cannot be equipped.")
    if kind is not None and ownership.item.kind != kind:
        slot_name = "title" if kind == ShopItem.Kind.TITLE else "theme"
        raise SelectionError(f"This item cannot be equipped in the {slot_name} slot.")

    selection, _ = UserCosmeticSelection.objects.select_for_update().get_or_create(user=locked_user)
    if ownership.item.kind == ShopItem.Kind.TITLE:
        selection.selected_title = ownership.item
        update_fields = ["selected_title"]
    else:
        selection.selected_theme = ownership.item
        update_fields = ["selected_theme"]
    selection.save(update_fields=update_fields)
    return selection


@transaction.atomic
def unequip_cosmetic(user, kind: str) -> UserCosmeticSelection:
    """Clear the signed-in member's selected title or theme."""
    locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
    if kind not in {ShopItem.Kind.TITLE, ShopItem.Kind.THEME}:
        raise SelectionError("This cosmetic cannot be unequipped.")
    selection = UserCosmeticSelection.objects.select_for_update().filter(user=locked_user).first()
    if selection is None:
        raise SelectionError("You do not have an equipped cosmetic.")
    field_name = "selected_title" if kind == ShopItem.Kind.TITLE else "selected_theme"
    if getattr(selection, field_name + "_id") is None:
        raise SelectionError("You do not have an equipped cosmetic.")
    setattr(selection, field_name, None)
    selection.save(update_fields=[field_name])
    return selection


def active_theme_for_user(user) -> str:
    """Return the curated shop theme or the member's profile palette fallback."""
    from tracking.models import UserPreference

    selection = (
        UserCosmeticSelection.objects.filter(user=user).select_related("selected_theme").first()
    )
    if (
        selection
        and selection.selected_theme
        and selection.selected_theme.presentation_key in CURATED_THEME_KEYS
    ):
        return selection.selected_theme.presentation_key
    preference = UserPreference.objects.filter(user=user).only("theme").first()
    return preference.theme if preference else UserPreference.Theme.GREEN


def _date_is_scheduled(user_skill, on_date) -> bool:
    schedule = (
        user_skill.userskillschedule_set.filter(
            effective_from__lte=on_date,
        )
        .filter(effective_through__isnull=True)
        .first()
    )
    if schedule is None:
        schedule = user_skill.userskillschedule_set.filter(
            effective_from__lte=on_date, effective_through__gte=on_date
        ).first()
    if schedule is None:
        return False
    if schedule.rule_type == schedule.RuleType.DAILY:
        return True
    if schedule.rule_type == schedule.RuleType.EVERY_N_DAYS:
        return (on_date - schedule.effective_from).days % schedule.interval_days == 0
    if schedule.rule_type == schedule.RuleType.DAYS_OF_WEEK:
        return schedule.scheduleweekday_set.filter(weekday=on_date.isoweekday()).exists()
    if schedule.rule_type == schedule.RuleType.DAYS_OF_MONTH:
        return schedule.schedulemonthday_set.filter(day_of_month=on_date.day).exists()
    return False


@transaction.atomic
def freeze_skill(user, user_skill_id: int) -> SkillFreezeUse:
    """Consume one freeze to protect the current single-date missed episode."""
    from tracking.models import DailyCompletion, MissedSkillEpisode, UserSkill

    locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
    user_skill = (
        UserSkill.objects.select_for_update()
        .filter(pk=user_skill_id, user=locked_user, is_active=True)
        .first()
    )
    if user_skill is None:
        raise FreezeError("Skill not found for this member.")
    episode = (
        MissedSkillEpisode.objects.select_for_update()
        .filter(user_skill=user_skill, closed_at__isnull=True)
        .first()
    )
    if episode is None or episode.first_missed_on != episode.last_missed_on:
        raise FreezeError("A single missed scheduled date is required.")
    protected_on = episode.last_missed_on
    if not _date_is_scheduled(user_skill, protected_on):
        raise FreezeError("The missed date is no longer scheduled.")
    if DailyCompletion.objects.filter(user_skill=user_skill, completed_on=protected_on).exists():
        raise FreezeError("The missed date is already completed.")
    if SkillFreezeUse.objects.filter(user_skill=user_skill, protected_on=protected_on).exists():
        raise FreezeError("This missed date is already protected.")
    freeze_item = ShopItem.objects.select_for_update().get(identifier="skill-freeze")
    ownership = (
        UserShopItem.objects.select_for_update()
        .filter(user=locked_user, item=freeze_item, quantity__gt=0)
        .first()
    )
    if ownership is None:
        raise FreezeError("You do not have a skill freeze charge.")
    use = SkillFreezeUse.objects.create(user_skill=user_skill, protected_on=protected_on)
    if ownership.quantity == 1:
        ownership.delete()
    else:
        ownership.quantity -= 1
        ownership.save(update_fields=["quantity"])
    episode.closed_at = timezone.now()
    episode.save(update_fields=["closed_at", "updated_at"])
    return use
