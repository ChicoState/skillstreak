from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings

from coins.models import CoinLedgerEntry, CoinReason
from coins.services import award_coins, coin_balance
from tracking.models import DailyCompletion, Skill, UserSkill, UserSkillSchedule
from wagers.models import Wager
from wagers.services import (
    WagerError,
    completion_can_be_undone,
    create_wager,
    settle_user_wagers,
    settle_wager,
)


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(
        email="wagers@csuchico.edu", password="Secure skillstreak password 2026!"
    )


@pytest.fixture
def user_skill(user):
    skill = Skill.objects.create(slug="wager-walk", name="Walk", visibility=Skill.Visibility.SYSTEM)
    selection = UserSkill.objects.create(user=user, skill=skill, started_on=date(2026, 11, 30))
    UserSkillSchedule.objects.create(
        user_skill=selection,
        rule_type=UserSkillSchedule.RuleType.DAILY,
        effective_from=selection.started_on,
    )
    return selection


def fund(user, amount=40):
    award_coins(user, amount, reason=CoinReason.DEMO_GRANT, event_key=f"fund:{user.pk}:{amount}")


@pytest.mark.django_db
def test_wager_debits_once_and_winning_returns_double_stake(user, user_skill):
    fund(user)
    wager = create_wager(user, user_skill, 10, on_date=date(2026, 11, 30))

    assert wager.status == Wager.Status.ACTIVE
    assert coin_balance(user) == 30
    assert CoinLedgerEntry.objects.get(reason=CoinReason.WAGER_STAKE).amount == -10

    DailyCompletion.objects.create(user_skill=user_skill, completed_on=date(2026, 11, 30))
    settled = settle_user_wagers(user, on_date=date(2026, 11, 30))[0]
    repeated = settle_wager(wager.pk, on_date=date(2026, 11, 30))

    assert settled.status == Wager.Status.WON
    assert repeated.status == Wager.Status.WON
    assert coin_balance(user) == 50
    assert CoinLedgerEntry.objects.filter(reason=CoinReason.WAGER_WIN).count() == 1


@pytest.mark.django_db
def test_wager_loses_after_deadline_and_keeps_original_debit(user, user_skill):
    fund(user)
    wager = create_wager(user, user_skill, 10, on_date=date(2026, 11, 30))

    settled = settle_user_wagers(user, on_date=date(2026, 12, 1))[0]

    assert settled.pk == wager.pk
    assert settled.status == Wager.Status.LOST
    assert coin_balance(user) == 30
    assert not CoinLedgerEntry.objects.filter(reason=CoinReason.WAGER_WIN).exists()


@pytest.mark.django_db
def test_wager_rejects_insufficient_funds_and_duplicate_goal_window(user, user_skill):
    with pytest.raises(WagerError, match="enough"):
        create_wager(user, user_skill, 5, on_date=date(2026, 11, 30))

    fund(user)
    create_wager(user, user_skill, 5, on_date=date(2026, 11, 30))
    with pytest.raises(WagerError, match="already have"):
        create_wager(user, user_skill, 5, on_date=date(2026, 11, 30))


@pytest.mark.django_db
@override_settings(WAGER_MIN_STAKE=5, WAGER_MAX_STAKE=10)
def test_wager_validates_configured_stake_limits(user, user_skill):
    fund(user)
    with pytest.raises(WagerError, match="between 5 and 10"):
        create_wager(user, user_skill, 11, on_date=date(2026, 11, 30))


@pytest.mark.django_db
def test_winning_completion_cannot_be_undone_but_non_winning_one_can(user, user_skill):
    fund(user)
    create_wager(user, user_skill, 10, on_date=date(2026, 11, 30))
    DailyCompletion.objects.create(user_skill=user_skill, completed_on=date(2026, 11, 30))
    settle_user_wagers(user, on_date=date(2026, 11, 30))

    assert completion_can_be_undone(user_skill, date(2026, 11, 30)) is False

    next_skill = UserSkill.objects.create(
        user=user,
        skill=Skill.objects.create(
            slug="wager-run", name="Run", visibility=Skill.Visibility.SYSTEM
        ),
        started_on=date(2026, 11, 30),
    )
    DailyCompletion.objects.create(user_skill=next_skill, completed_on=date(2026, 11, 30))
    assert completion_can_be_undone(next_skill, date(2026, 11, 30)) is True


@pytest.mark.django_db
def test_weekly_wager_snapshots_goal_and_settles_when_target_is_met(user):
    fund(user)
    skill = Skill.objects.create(slug="wager-swim", name="Swim", visibility=Skill.Visibility.SYSTEM)
    selection = UserSkill.objects.create(user=user, skill=skill, started_on=date(2026, 11, 30))
    UserSkillSchedule.objects.create(
        user_skill=selection,
        rule_type=UserSkillSchedule.RuleType.DAYS_PER_WEEK,
        target_days_per_week=2,
        week_starts_on=1,
        effective_from=selection.started_on,
    )
    wager = create_wager(user, selection, 10, on_date=date(2026, 12, 2))
    DailyCompletion.objects.bulk_create(
        [
            DailyCompletion(user_skill=selection, completed_on=date(2026, 12, 2)),
            DailyCompletion(user_skill=selection, completed_on=date(2026, 12, 3)),
        ]
    )

    settle_user_wagers(user, on_date=date(2026, 12, 3))
    wager.refresh_from_db()

    assert (wager.period, wager.window_start, wager.window_end, wager.required_completions) == (
        Wager.Period.WEEKLY,
        date(2026, 11, 30),
        date(2026, 12, 6),
        2,
    )
    assert wager.status == Wager.Status.WON


@pytest.mark.django_db
def test_active_wager_prevents_removing_its_selected_skill(client, user, user_skill):
    fund(user)
    create_wager(user, user_skill, 5, on_date=date(2026, 11, 30))
    client.force_login(user)

    response = client.post(f"/skills/{user_skill.skill_id}/selection")

    user_skill.refresh_from_db()
    assert response.status_code == 302
    assert user_skill.is_active is True


@pytest.mark.django_db
def test_selected_skill_detail_shows_wager_form_and_creates_wager(client, user, user_skill):
    fund(user)
    client.force_login(user)

    detail = client.get(f"/?skill={user_skill.pk}")
    created = client.post(f"/user-skills/{user_skill.pk}/wagers", {"stake_amount": 5})

    assert detail.status_code == 200
    assert "Double or nothing" in detail.content.decode()
    assert created.status_code == 302
    assert Wager.objects.filter(user=user, user_skill=user_skill, stake_amount=5).exists()
