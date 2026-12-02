"""Dashboard landing, skill detail, and library views for authenticated members."""

from calendar import monthrange
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q, prefetch_related_objects
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from coins.services import coin_balance
from coins.streaks import next_overall_reward, next_skill_reward
from cosmetics.models import UserCosmeticSelection
from cosmetics.services import active_theme_for_user
from skills.forms import SkillForm, TimezoneForm
from skills.models import Skill as OwnedSkill
from skills.progression import (
    TimezoneNotConfigured,
    local_date_for_user,
    progression_for_selected_skill,
    progression_for_user,
)
from tracking.library import (
    archived_private_skills,
    available_library_skills,
    normalize_library_query,
)
from tracking.models import (
    DailyCompletion,
    MissedSkillEpisode,
    SkillTag,
    Tag,
    UserPreference,
    UserSkill,
    UserSkillSchedule,
)
from tracking.progress import current_goal_progress
from tracking.reminders import reconcile_missed_skills
from wagers.forms import WagerForm
from wagers.models import Wager
from wagers.services import settle_user_wagers

DATE_RANGE_DAYS = 7


def _owned_skill_card(skill: OwnedSkill, dates: list[date]) -> dict:
    scheduled_weekdays = {schedule.weekday for schedule in skill.schedules.all()}
    completed_dates = {completion.completed_on for completion in skill.completions.all()}
    return {
        "skill": skill,
        "scheduled_weekdays": scheduled_weekdays,
        "completed_dates": completed_dates,
        "days": [
            {
                "date": current_date,
                "label": current_date.strftime("%a"),
                "day_number": current_date.day,
                "scheduled": current_date.weekday() in scheduled_weekdays,
                "completed": current_date in completed_dates,
                "today": current_date == dates[-1],
            }
            for current_date in dates
        ],
    }


def progression_context(request: HttpRequest, extra: dict | None = None) -> dict:
    """Build the account-owned skill and progression context."""
    user = request.user
    context = {
        "progression": progression_for_user(user),
        "coin_balance": coin_balance(user),
        "skill_form": SkillForm(),
        "timezone_form": TimezoneForm(),
        "completion_form": None,
        "timezone_configured": False,
        "date_labels": [],
        "skill_cards": [],
        "cosmetic_selection": UserCosmeticSelection.objects.filter(user=user)
        .select_related("selected_title", "selected_theme")
        .first(),
    }
    try:
        local_today = local_date_for_user(user)
    except TimezoneNotConfigured:
        local_today = None

    skills = OwnedSkill.objects.filter(owner=user).prefetch_related("schedules", "completions")
    if local_today:
        dates = [local_today - timedelta(days=offset) for offset in range(DATE_RANGE_DAYS, -1, -1)]
        context["timezone_configured"] = True
        context["date_labels"] = [
            {
                "date": current_date,
                "label": current_date.strftime("%a"),
                "today": current_date == local_today,
            }
            for current_date in dates
        ]
        context["skill_cards"] = [_owned_skill_card(skill, dates) for skill in skills]
    else:
        context["skill_cards"] = [
            {"skill": skill, "scheduled_weekdays": set(), "completed_dates": set(), "days": []}
            for skill in skills
        ]
    if extra:
        context.update(extra)
    return context


# Kept as the integration seam used by the account-owned skill mutation views.
dashboard_context = progression_context


def current_schedule(user_skill: UserSkill, today):
    """Return the selected skill's schedule that applies on ``today``."""
    schedules = (
        user_skill.prefetched_schedules
        if hasattr(user_skill, "prefetched_schedules")
        else user_skill.userskillschedule_set.all()
    )
    return next(
        (
            schedule
            for schedule in schedules
            if schedule.effective_from <= today
            and (schedule.effective_through is None or schedule.effective_through >= today)
        ),
        None,
    )


def schedule_details(schedule, today, today_completed: bool, goal_met: bool) -> dict[str, object]:
    """Describe a supported MVP schedule without inventing fixed task times."""
    if schedule is None or schedule.rule_type == UserSkillSchedule.RuleType.DAILY:
        return {
            "frequency": "Daily",
            "deadline_label": "Next check-in" if today_completed else "Due",
            "deadline_date": today + timedelta(days=1) if today_completed else today,
        }
    if schedule.rule_type == UserSkillSchedule.RuleType.DAYS_PER_WEEK:
        week_end = today + timedelta(days=6 - today.weekday())
        return {
            "frequency": f"{schedule.target_days_per_week} days per week",
            "deadline_label": "Next weekly goal begins" if goal_met else "Weekly goal ends",
            "deadline_date": week_end + timedelta(days=1) if goal_met else week_end,
        }
    if schedule.rule_type == UserSkillSchedule.RuleType.DAYS_PER_MONTH:
        month_end = today.replace(day=monthrange(today.year, today.month)[1])
        return {
            "frequency": f"{schedule.target_days_per_month} days per month",
            "deadline_label": "Next monthly goal begins" if goal_met else "Monthly goal ends",
            "deadline_date": month_end + timedelta(days=1) if goal_met else month_end,
        }
    return {"frequency": "Daily", "deadline_label": "Due", "deadline_date": today}


def month_calendar(today, started_on, completed_dates: set) -> list[list[dict[str, object]]]:
    """Build Monday-first calendar weeks for the selected skill's current month."""
    first_weekday, days_in_month = monthrange(today.year, today.month)
    cells: list[dict[str, object]] = [{"date": None} for _ in range(first_weekday)]
    for day_number in range(1, days_in_month + 1):
        day = today.replace(day=day_number)
        cells.append(
            {
                "date": day,
                "complete": day in completed_dates,
                "future": day > today,
                "today": day == today,
                "unavailable": day < started_on,
            }
        )
    while len(cells) % 7:
        cells.append({"date": None})
    return [cells[index : index + 7] for index in range(0, len(cells), 7)]


@login_required
def preview(request: HttpRequest) -> HttpResponse:
    """Render the Dashboard landing, selected detail, or Skill library."""
    active_view = "library" if request.GET.get("view") == "library" else "dashboard"
    today = timezone.localdate()
    settle_user_wagers(request.user, on_date=today)
    week_start = today - timedelta(days=today.weekday())
    active_skills = list(
        UserSkill.objects.filter(user=request.user, is_active=True)
        .select_related("skill")
        .order_by("skill__name", "pk")
    )
    preference = (
        UserPreference.objects.filter(user=request.user)
        .only(
            "theme",
            "reminders_enabled",
            "timezone",
            "reminders_started_on",
            "reminders_checked_through",
        )
        .first()
    )
    if preference and preference.reminders_enabled:
        reconcile_missed_skills(preference)
    theme = active_theme_for_user(request.user)
    active_missed_skill_ids = set()
    if preference and preference.reminders_enabled:
        active_missed_skill_ids = set(
            MissedSkillEpisode.objects.filter(
                user_skill__in=active_skills,
                closed_at__isnull=True,
            ).values_list("user_skill_id", flat=True)
        )

    selected_user_skill = None
    selected_id = request.GET.get("skill", "")
    if selected_id.isdecimal():
        requested_id = int(selected_id)
        selected_user_skill = next(
            (item for item in active_skills if item.id == requested_id), None
        )

    selected_card = None
    landing_cards = []
    if active_view == "dashboard" and selected_user_skill is not None:
        prefetch_related_objects(
            [selected_user_skill],
            Prefetch("userskillschedule_set", to_attr="prefetched_schedules"),
        )
        month_start = today.replace(day=1)
        completion_start = min(week_start, month_start)
        completions = DailyCompletion.objects.filter(
            user_skill=selected_user_skill,
            completed_on__range=(completion_start, today),
        )
        completed = {item.completed_on for item in completions}
        days = [
            {
                "date": week_start + timedelta(days=index),
                "complete": week_start + timedelta(days=index) in completed,
            }
            for index in range(7)
        ]
        goal_progress = current_goal_progress(selected_user_skill, completed, today)
        weekly_count = sum(day["complete"] for day in days)
        selected_card = {
            "user_skill": selected_user_skill,
            "skill_progression": progression_for_selected_skill(selected_user_skill),
            "days": days,
            "today_completed": today in completed,
            "progress_text": (
                goal_progress["text"]
                if goal_progress
                else f"{weekly_count} day{'s' if weekly_count != 1 else ''} completed this week"
            ),
            "goal_met": (
                goal_progress is not None and goal_progress["completed"] >= goal_progress["target"]
            ),
            "calendar_weeks": month_calendar(today, selected_user_skill.started_on, completed),
            "is_missed": selected_user_skill.id in active_missed_skill_ids,
            "next_reward": next_skill_reward(selected_user_skill, as_of=today),
        }
        selected_card.update(
            schedule_details(
                current_schedule(selected_user_skill, today),
                today,
                selected_card["today_completed"],
                selected_card["goal_met"],
            )
        )
        selected_card["active_wager"] = (
            Wager.objects.filter(
                user=request.user,
                user_skill=selected_user_skill,
                status=Wager.Status.ACTIVE,
            )
            .order_by("-created_at")
            .first()
        )
        selected_card["can_cancel_wager"] = bool(
            selected_card["active_wager"]
            and not DailyCompletion.objects.filter(
                user_skill=selected_user_skill,
                completed_on__range=(
                    selected_card["active_wager"].window_start,
                    selected_card["active_wager"].window_end,
                ),
            ).exists()
        )
        selected_card["recent_wagers"] = list(
            Wager.objects.filter(user=request.user, user_skill=selected_user_skill)
            .exclude(status=Wager.Status.ACTIVE)
            .order_by("-created_at")[:3]
        )
    elif active_view == "dashboard":
        completed_today = set(
            DailyCompletion.objects.filter(
                user_skill__in=active_skills,
                completed_on=today,
            ).values_list("user_skill_id", flat=True)
        )
        landing_cards = [
            {
                "user_skill": item,
                "today_completed": item.id in completed_today,
                "is_missed": item.id in active_missed_skill_ids,
                "skill_progression": progression_for_selected_skill(item),
                "next_reward": next_skill_reward(item, as_of=today),
            }
            for item in active_skills
        ]

    library_query = ""
    library_tag = ""
    library_tags = Tag.objects.none()
    library = available_library_skills(request.user).none()
    library_results = library
    archived_skills = archived_private_skills(request.user) if active_view == "library" else []
    archived_skills = archived_private_skills(request.user) if active_view == "library" else []
    if active_view == "library":
        library_query = normalize_library_query(request.GET.get("q", ""))
        library_tag = request.GET.get("tag", "").strip()[:48]
        if not Tag.objects.filter(slug=library_tag).exists():
            library_tag = ""
        tag_links = Prefetch(
            "skilltag_set",
            queryset=SkillTag.objects.select_related("tag").prefetch_related(
                Prefetch("tag__tagalias_set", to_attr="prefetched_aliases")
            ),
            to_attr="prefetched_tag_links",
        )
        library = (
            available_library_skills(request.user)
            .prefetch_related(tag_links)
            .order_by("name", "pk")
        )
        if library_query:
            library_results = library.filter(
                Q(name__icontains=library_query)
                | Q(description__icontains=library_query)
                | Q(tags__name__icontains=library_query)
                | Q(tags__tagalias__term__icontains=library_query)
            )
        else:
            library_results = library
        if library_tag:
            library_results = library_results.filter(tags__slug=library_tag)
        library_results = (
            library_results.distinct().order_by("name")
            if library_query or library_tag
            else library.none()
        )
        library_tags = Tag.objects.all()
    context = {
        **progression_context(request),
        "active_skills": active_skills,
        "active_view": active_view,
        "selected_user_skill": selected_user_skill,
        "selected_card": selected_card,
        "landing_cards": landing_cards,
        "library_query": library_query,
        "library_tag": library_tag,
        "library_tags": library_tags,
        "library": library,
        "library_results": library_results,
        "archived_skills": archived_skills,
        "today": today,
        "theme": theme,
        "active_missed_skill_ids": active_missed_skill_ids,
        "active_skill_ids": {item.skill_id for item in active_skills},
        "overall_reward": next_overall_reward(request.user, as_of=today),
        "wager_form": WagerForm(),
        "wager_min_stake": settings.WAGER_MIN_STAKE,
        "wager_max_stake": settings.WAGER_MAX_STAKE,
    }
    return render(
        request,
        "dashboard/preview.html",
        context,
    )
