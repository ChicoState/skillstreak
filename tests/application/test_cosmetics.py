"""Tests for the in-app cosmetic shop domain."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from coins.models import CoinReason, CoinSpend
from coins.services import award_coins, coin_balance
from coins.streaks import skill_streak
from cosmetics.models import ShopItem, SkillFreezeUse, UserCosmeticSelection, UserShopItem
from cosmetics.services import (
    FreezeError,
    PurchaseError,
    SelectionError,
    freeze_skill,
    purchase_item,
    select_cosmetic,
    unequip_cosmetic,
)
from tracking.models import DailyCompletion, MissedSkillEpisode, Skill, UserSkill, UserSkillSchedule


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(
        email="shop-user@csuchico.edu", password="Secure skillstreak password 2026!"
    )


@pytest.fixture
def title(db):
    return ShopItem.objects.get(identifier="title-night-owl")


@pytest.mark.django_db
def test_purchase_deducts_coins_and_grants_ownership_atomically(user, title):
    award_coins(user, 30, reason=CoinReason.DEMO_GRANT, event_key="shop:grant")

    ownership = purchase_item(user, title.identifier, idempotency_key="purchase-1")

    assert ownership.user == user
    assert ownership.item == title
    assert ownership.quantity == 1
    assert coin_balance(user) == 10
    assert CoinSpend.objects.get(user=user).amount == 20


@pytest.mark.django_db
def test_purchase_rejects_insufficient_funds_without_side_effects(user, title):
    award_coins(user, 19, reason=CoinReason.DEMO_GRANT, event_key="shop:insufficient")

    with pytest.raises(PurchaseError, match="enough coins"):
        purchase_item(user, title.identifier)

    assert coin_balance(user) == 19
    assert not UserShopItem.objects.filter(user=user, item=title).exists()
    assert not CoinSpend.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_unique_item_cannot_be_purchased_twice(user, title):
    award_coins(user, 50, reason=CoinReason.DEMO_GRANT, event_key="shop:duplicate")
    purchase_item(user, title.identifier)

    with pytest.raises(PurchaseError, match="already own"):
        purchase_item(user, title.identifier)

    assert coin_balance(user) == 30
    assert UserShopItem.objects.get(user=user, item=title).quantity == 1
    assert CoinSpend.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_repeating_a_purchase_request_with_same_key_is_idempotent(user, title):
    award_coins(user, 30, reason=CoinReason.DEMO_GRANT, event_key="shop:retry")

    first = purchase_item(user, title.identifier, idempotency_key="retry-key")
    second = purchase_item(user, title.identifier, idempotency_key="retry-key")

    assert second.pk == first.pk
    assert coin_balance(user) == 10
    assert CoinSpend.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_unavailable_item_cannot_be_purchased(user, title):
    title.is_available = False
    title.save(update_fields=["is_available"])
    award_coins(user, 30, reason=CoinReason.DEMO_GRANT, event_key="shop:unavailable")

    with pytest.raises(PurchaseError, match="unavailable"):
        purchase_item(user, title.identifier)

    assert coin_balance(user) == 30


@pytest.mark.django_db
def test_member_can_equip_owned_title(user, title):
    award_coins(user, 30, reason=CoinReason.DEMO_GRANT, event_key="shop:equip-title")
    purchase_item(user, title.identifier)

    selection = select_cosmetic(user, title.pk)

    assert selection.selected_title == title
    assert selection.selected_theme is None


@pytest.mark.django_db
def test_member_cannot_equip_unowned_item(user, title):
    with pytest.raises(SelectionError, match="own"):
        select_cosmetic(user, title.pk)

    assert not UserCosmeticSelection.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_member_cannot_equip_item_as_the_wrong_kind(user, title):
    award_coins(user, 30, reason=CoinReason.DEMO_GRANT, event_key="shop:wrong-kind")
    purchase_item(user, title.identifier)

    with pytest.raises(SelectionError, match="theme"):
        select_cosmetic(user, title.pk, kind=ShopItem.Kind.THEME)


@pytest.mark.django_db
def test_member_can_unequip_owned_theme(user):
    theme = ShopItem.objects.get(identifier="dog-tag-slate")
    award_coins(user, 20, reason=CoinReason.DEMO_GRANT, event_key="shop:unequip")
    purchase_item(user, theme.identifier)
    select_cosmetic(user, theme.pk)

    selection = unequip_cosmetic(user, ShopItem.Kind.THEME)

    assert selection.selected_theme is None


@pytest.mark.django_db
def test_anonymous_member_is_redirected_from_shop(client):
    response = client.get(reverse("cosmetics-shop"))

    assert response.status_code == 302
    assert response.url.startswith("/sign-in?next=/shop/")


@pytest.mark.django_db
def test_authenticated_member_can_purchase_from_shop(client, user, title):
    client.force_login(user)
    award_coins(user, 30, reason=CoinReason.DEMO_GRANT, event_key="shop:view")

    response = client.post(
        reverse("cosmetics-purchase", args=[title.identifier]),
        {"purchase_key": "view-purchase"},
    )

    assert response.status_code == 302
    assert response.url == reverse("cosmetics-shop")
    assert UserShopItem.objects.filter(user=user, item=title).exists()


@pytest.mark.django_db
def test_member_cannot_equip_another_members_item(client, user, title):
    owner = get_user_model().objects.create_user(
        email="shop-owner@csuchico.edu", password="Secure skillstreak password 2026!"
    )
    award_coins(owner, 30, reason=CoinReason.DEMO_GRANT, event_key="shop:owner")
    purchase_item(owner, title.identifier)
    client.force_login(user)

    response = client.post(
        reverse("cosmetics-equip", args=[title.pk, "title"]),
    )

    assert response.status_code == 302
    assert not UserCosmeticSelection.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_freeze_protects_one_missed_date_without_completion_or_progression(user):
    today = timezone.localdate()
    skill = Skill.objects.create(
        slug="freeze-skill", name="Freeze skill", visibility=Skill.Visibility.SYSTEM
    )
    user_skill = UserSkill.objects.create(
        user=user, skill=skill, started_on=today - timedelta(days=1)
    )
    UserSkillSchedule.objects.create(
        user_skill=user_skill,
        rule_type=UserSkillSchedule.RuleType.DAILY,
        effective_from=user_skill.started_on,
    )
    DailyCompletion.objects.create(user_skill=user_skill, completed_on=today - timedelta(days=1))
    MissedSkillEpisode.objects.create(
        user_skill=user_skill,
        first_missed_on=today,
        last_missed_on=today,
    )
    award_coins(user, 20, reason=CoinReason.DEMO_GRANT, event_key="shop:freeze-grant")
    purchase_item(user, "skill-freeze")
    balance_before_use = coin_balance(user)

    freeze_skill(user, user_skill.pk)

    assert SkillFreezeUse.objects.get(user_skill=user_skill).protected_on == today
    assert not DailyCompletion.objects.filter(user_skill=user_skill, completed_on=today).exists()
    assert coin_balance(user) == balance_before_use
    assert skill_streak(user_skill, as_of=today).current_occurrences == 2
    assert skill_streak(user_skill, as_of=today, include_freezes=False).current_occurrences == 0
    assert not MissedSkillEpisode.objects.filter(
        user_skill=user_skill, closed_at__isnull=True
    ).exists()


@pytest.mark.django_db
def test_freeze_requires_a_real_missed_scheduled_date(user):
    today = timezone.localdate()
    skill = Skill.objects.create(
        slug="freeze-no-miss", name="Freeze no miss", visibility=Skill.Visibility.SYSTEM
    )
    user_skill = UserSkill.objects.create(user=user, skill=skill, started_on=today)
    award_coins(user, 20, reason=CoinReason.DEMO_GRANT, event_key="shop:freeze-no-miss")
    purchase_item(user, "skill-freeze")

    with pytest.raises(FreezeError, match="missed"):
        freeze_skill(user, user_skill.pk)


@pytest.mark.django_db
def test_member_cannot_freeze_another_members_skill(user):
    owner = get_user_model().objects.create_user(
        email="freeze-owner@csuchico.edu", password="Secure skillstreak password 2026!"
    )
    skill = Skill.objects.create(
        slug="private-freeze-skill", name="Private freeze", visibility=Skill.Visibility.PRIVATE
    )
    user_skill = UserSkill.objects.create(user=owner, skill=skill, started_on=timezone.localdate())
    client_user = user

    with pytest.raises(FreezeError, match="not found"):
        freeze_skill(client_user, user_skill.pk)


@pytest.mark.django_db
def test_member_can_apply_a_freeze_from_the_dashboard(client, user):
    today = timezone.localdate()
    skill = Skill.objects.create(
        slug="freeze-route-skill", name="Freeze route", visibility=Skill.Visibility.SYSTEM
    )
    user_skill = UserSkill.objects.create(user=user, skill=skill, started_on=today)
    UserSkillSchedule.objects.create(
        user_skill=user_skill,
        rule_type=UserSkillSchedule.RuleType.DAILY,
        effective_from=today,
    )
    MissedSkillEpisode.objects.create(
        user_skill=user_skill, first_missed_on=today, last_missed_on=today
    )
    award_coins(user, 20, reason=CoinReason.DEMO_GRANT, event_key="shop:freeze-route")
    purchase_item(user, "skill-freeze")
    client.force_login(user)

    response = client.post(reverse("cosmetics-freeze", args=[user_skill.pk]))

    assert response.status_code == 302
    assert response.url == reverse("dashboard-preview")
    assert SkillFreezeUse.objects.filter(user_skill=user_skill, protected_on=today).exists()


@pytest.mark.django_db
def test_equipped_title_and_theme_are_visible_on_dashboard(client, user):
    title = ShopItem.objects.get(identifier="title-night-owl")
    theme = ShopItem.objects.get(identifier="dog-tag-slate")
    award_coins(user, 40, reason=CoinReason.DEMO_GRANT, event_key="shop:dashboard")
    purchase_item(user, title.identifier)
    purchase_item(user, theme.identifier)
    select_cosmetic(user, title.pk)
    select_cosmetic(user, theme.pk)
    client.force_login(user)

    response = client.get(reverse("dashboard-preview"))

    content = response.content.decode()
    assert "Night Owl" in content
    assert 'class="equipped-title"' in content
    assert 'data-dog-tag="slate"' not in content


@pytest.mark.django_db
def test_equipped_theme_overrides_profile_palette(client, user):
    theme = ShopItem.objects.get(identifier="dog-tag-slate")
    award_coins(user, 20, reason=CoinReason.DEMO_GRANT, event_key="shop:theme")
    purchase_item(user, theme.identifier)
    select_cosmetic(user, theme.pk)
    from tracking.models import UserPreference

    UserPreference.objects.create(user=user, theme=UserPreference.Theme.PURPLE)
    client.force_login(user)

    response = client.get(reverse("dashboard-preview"))

    assert response.context["theme"] == "slate"
    assert 'data-theme="slate"' in response.content.decode()


@pytest.mark.django_db
def test_obsidian_replaces_neon_without_changing_catalog_identifier():
    theme = ShopItem.objects.get(identifier="dog-tag-neon")

    assert theme.display_name == "Obsidian Theme"
    assert theme.presentation_key == "obsidian"
