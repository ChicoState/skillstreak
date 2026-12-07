"""Authenticated profile settings views."""

from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from tracking.models import MissedSkillEpisode, ProfileReminderDigestDismissal, UserPreference
from tracking.reminders import apply_reminder_preference_change, reconcile_missed_skills

from .forms import ChangePasswordForm, ProfileSettingsForm, SocialUsernameForm


def _return_url(request: HttpRequest) -> str:
    """Return a safe same-site destination after saving settings."""
    next_url = request.POST.get("next") if request.method == "POST" else request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return reverse("dashboard-preview")


def _visible_missed_episodes(user, reminders_enabled: bool) -> list[MissedSkillEpisode]:
    """Return current missed episodes unless the user acknowledged this set."""
    if not reminders_enabled:
        return []
    episodes = list(
        MissedSkillEpisode.objects.filter(
            user_skill__user=user,
            user_skill__is_active=True,
            closed_at__isnull=True,
        )
        .select_related("user_skill__skill")
        .order_by("user_skill__skill__name")
    )
    dismissal = ProfileReminderDigestDismissal.objects.filter(user=user).first()
    if dismissal and not any(episode.created_at > dismissal.dismissed_at for episode in episodes):
        return []
    return episodes


@login_required
@require_http_methods(["GET", "POST"])
def settings(request: HttpRequest) -> HttpResponse:
    """Display and update the signed-in user's settings."""
    preference, _ = UserPreference.objects.get_or_create(
        user=request.user,
        defaults={"timezone": "UTC", "reminders_enabled": False},
    )
    return_url = _return_url(request)
    previously_enabled = preference.reminders_enabled
    form = ProfileSettingsForm(request.POST or None, instance=preference)
    if request.method == "POST" and form.is_valid():
        preference = form.save(commit=False)
        apply_reminder_preference_change(preference, previously_enabled=previously_enabled)
        preference.save()
        return redirect(return_url)
    if preference.reminders_enabled:
        reconcile_missed_skills(preference)
    return _render_settings(
        request,
        form,
        SocialUsernameForm(initial={"social_username": request.user.social_username}),
    )


def _render_settings(
    request: HttpRequest, form: ProfileSettingsForm, username_form: SocialUsernameForm
) -> HttpResponse:
    return render(
        request,
        "profiles/settings.html",
        {
            "form": form,
            "username_form": username_form,
            "return_url": _return_url(request),
            "missed_episodes": _visible_missed_episodes(
                request.user,
                form.instance.reminders_enabled,
            ),
        },
    )


@login_required
@require_POST
def save_social_username(request: HttpRequest) -> HttpResponse:
    """Set the signed-in member's social username independently of preferences."""
    form = SocialUsernameForm(request.POST)
    if form.is_valid():
        try:
            with transaction.atomic():
                get_user_model().objects.filter(pk=request.user.pk).update(
                    social_username=form.cleaned_data["social_username"],
                )
        except IntegrityError as error:
            diagnostics = getattr(error.__cause__, "diag", None)
            if getattr(diagnostics, "constraint_name", None) != "accounts_unique_social_username":
                raise
            form.add_error("social_username", "That username is already taken.")
        else:
            messages.success(request, "Social username saved.")
            return redirect(_return_url(request))
    preference = UserPreference.objects.filter(user=request.user).first()
    return _render_settings(request, ProfileSettingsForm(instance=preference), form)


@login_required
@require_http_methods(["GET", "POST"])
def change_password(request: HttpRequest) -> HttpResponse:
    """Allow the signed-in user to replace their password securely."""
    form = ChangePasswordForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        user.save(update_fields=["password"])
        update_session_auth_hash(request, user)
        return redirect("dashboard-preview")
    return render(request, "profiles/change_password.html", {"form": form})


@login_required
@require_POST
def dismiss_reminder_digest(request: HttpRequest) -> HttpResponse:
    """Acknowledge the current user's digest without resolving missed skills."""
    preference = UserPreference.objects.filter(user=request.user).first()
    if preference and _visible_missed_episodes(request.user, preference.reminders_enabled):
        ProfileReminderDigestDismissal.objects.update_or_create(
            user=request.user,
            defaults={"dismissed_at": timezone.now()},
        )
    return redirect("profile-settings")
