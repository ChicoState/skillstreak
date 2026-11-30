"""Transactional wager creation, outcome evaluation, and settlement."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from coins.models import CoinReason
from coins.services import award_coins, spend_coins
from tracking.models import DailyCompletion, UserSkill, UserSkillSchedule

from .models import Wager


class WagerError(ValueError):
    """Raised when a wager cannot safely be created or changed."""


@dataclass(frozen=True)
class GoalWindow:
    period: str
    start: date
    end: date
    required_completions: int


def goal_window_for(user_skill: UserSkill, on_date: date) -> GoalWindow:
    """Snapshot the supported schedule goal that contains ``on_date``."""
    schedule = (
        user_skill.userskillschedule_set.filter(
            effective_from__lte=on_date,
        )
        .filter(Q(effective_through__isnull=True) | Q(effective_through__gte=on_date))
        .order_by("-effective_from", "-pk")
        .first()
    )
    if schedule is None or schedule.rule_type == UserSkillSchedule.RuleType.DAILY:
        return GoalWindow(Wager.Period.DAILY, on_date, on_date, 1)
    if schedule.rule_type == UserSkillSchedule.RuleType.DAYS_PER_WEEK:
        start = on_date - timedelta(days=on_date.weekday())
        return GoalWindow(
            Wager.Period.WEEKLY, start, start + timedelta(days=6), schedule.target_days_per_week
        )
    if schedule.rule_type == UserSkillSchedule.RuleType.DAYS_PER_MONTH:
        start = on_date.replace(day=1)
        end = on_date.replace(day=monthrange(on_date.year, on_date.month)[1])
        return GoalWindow(Wager.Period.MONTHLY, start, end, schedule.target_days_per_month)
    raise WagerError("This skill's schedule cannot be wagered on yet.")


def completion_count(wager: Wager) -> int:
    return DailyCompletion.objects.filter(
        user_skill=wager.user_skill,
        completed_on__range=(wager.window_start, wager.window_end),
    ).count()


@transaction.atomic
def create_wager(
    user, user_skill: UserSkill, stake_amount: int, *, on_date: date | None = None
) -> Wager:
    """Debit a stake once and create an active wager for the current goal window."""
    if not user_skill.is_active or user_skill.user_id != user.pk:
        raise WagerError("Choose one of your active skills.")
    if not settings.WAGER_MIN_STAKE <= stake_amount <= settings.WAGER_MAX_STAKE:
        raise WagerError(
            "Choose a stake between "
            f"{settings.WAGER_MIN_STAKE} and {settings.WAGER_MAX_STAKE} coins."
        )

    locked_user = get_user_model().objects.select_for_update().get(pk=user.pk)
    locked_skill = UserSkill.objects.select_for_update().get(pk=user_skill.pk, user=locked_user)
    window = goal_window_for(locked_skill, on_date or timezone.localdate())
    completed = DailyCompletion.objects.filter(
        user_skill=locked_skill, completed_on__range=(window.start, window.end)
    ).count()
    if completed >= window.required_completions:
        raise WagerError("This goal is already complete for the current window.")
    if Wager.objects.filter(
        user_skill=locked_skill,
        window_start=window.start,
        window_end=window.end,
        status=Wager.Status.ACTIVE,
    ).exists():
        raise WagerError("You already have a wager for this goal window.")

    try:
        wager = Wager.objects.create(
            user=locked_user,
            user_skill=locked_skill,
            period=window.period,
            window_start=window.start,
            window_end=window.end,
            required_completions=window.required_completions,
            stake_amount=stake_amount,
            timezone_name="UTC",
        )
    except IntegrityError as error:
        raise WagerError("You already have a wager for this goal window.") from error
    try:
        spend_coins(
            locked_user,
            stake_amount,
            reason=CoinReason.WAGER_STAKE,
            event_key=f"wager:{wager.pk}:stake",
            user_skill=locked_skill,
        )
    except ValueError as error:
        raise WagerError(str(error)) from error
    return wager


@transaction.atomic
def settle_wager(wager_id: int, *, on_date: date | None = None) -> Wager:
    """Settle one wager at most once; wins may settle as soon as the goal is met."""
    wager = Wager.objects.select_for_update().select_related("user", "user_skill").get(pk=wager_id)
    if wager.status != Wager.Status.ACTIVE:
        return wager
    today = on_date or timezone.localdate()
    if completion_count(wager) >= wager.required_completions:
        award_coins(
            wager.user,
            wager.stake_amount * 2,
            reason=CoinReason.WAGER_WIN,
            event_key=f"wager:{wager.pk}:win",
            user_skill=wager.user_skill,
        )
        wager.status = Wager.Status.WON
        wager.settled_at = timezone.now()
        wager.save(update_fields=["status", "settled_at"])
    elif today > wager.window_end:
        wager.status = Wager.Status.LOST
        wager.settled_at = timezone.now()
        wager.save(update_fields=["status", "settled_at"])
    return wager


def settle_user_wagers(user, *, on_date: date | None = None) -> list[Wager]:
    """Reconcile all active wagers for a member when they next use the app."""
    active_ids = list(
        Wager.objects.filter(user=user, status=Wager.Status.ACTIVE).values_list("pk", flat=True)
    )
    return [settle_wager(wager_id, on_date=on_date) for wager_id in active_ids]


@transaction.atomic
def cancel_wager(wager_id: int, user) -> Wager:
    """Refund an uncompleted, active wager before its deadline."""
    wager = (
        Wager.objects.select_for_update().select_related("user_skill").get(pk=wager_id, user=user)
    )
    if wager.status != Wager.Status.ACTIVE:
        raise WagerError("Only an active wager can be cancelled.")
    if completion_count(wager):
        raise WagerError("A wager can only be cancelled before its first check-in.")
    award_coins(
        user,
        wager.stake_amount,
        reason=CoinReason.WAGER_REFUND,
        event_key=f"wager:{wager.pk}:refund",
        user_skill=wager.user_skill,
    )
    wager.status = Wager.Status.CANCELLED
    wager.settled_at = timezone.now()
    wager.save(update_fields=["status", "settled_at"])
    return wager


def completion_can_be_undone(user_skill: UserSkill, completed_on: date) -> bool:
    """Keep a settled win true by preventing an undo that would invalidate it."""
    won_wagers = Wager.objects.filter(
        user_skill=user_skill,
        status=Wager.Status.WON,
        window_start__lte=completed_on,
        window_end__gte=completed_on,
    )
    for wager in won_wagers:
        if completion_count(wager) <= wager.required_completions:
            return False
    return True
