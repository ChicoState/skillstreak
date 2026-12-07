"""Search for teammates, manage friendships, and view account levels."""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from skills.progression import progression_for_users
from tracking.models import UserPreference

from .forms import UsernameSearchForm
from .models import Friendship

SEARCH_LIMIT = 20


def _visible_friendships(user_id: int):
    return Friendship.objects.filter(
        Q(lower_user_id=user_id) | Q(upper_user_id=user_id),
        lower_user__is_active=True,
        upper_user__is_active=True,
        lower_user__social_username__isnull=False,
        upper_user__social_username__isnull=False,
    )


def _other_member(friendship: Friendship, user_id: int):
    return friendship.upper_user if friendship.lower_user_id == user_id else friendship.lower_user


def _leaderboard(user, friendships: list[Friendship]) -> list[dict]:
    members = [(user, None)]
    members.extend(
        (_other_member(friendship, user.pk), friendship.pk)
        for friendship in friendships
        if friendship.status == Friendship.Status.ACCEPTED
    )
    progressions = progression_for_users({member.pk for member, _ in members})
    rows = [
        {
            "username": member.social_username,
            "level": progressions[member.pk].level,
            "is_viewer": member.pk == user.pk,
            "friendship_id": friendship_id,
        }
        for member, friendship_id in members
    ]
    rows.sort(key=lambda row: (-row["level"], row["username"]))
    rank = 0
    previous_level = None
    for position, row in enumerate(rows, start=1):
        if row["level"] != previous_level:
            rank = position
            previous_level = row["level"]
        row["rank"] = rank
    return rows


def _search_results(prefix: str, viewer_id: int, friendships: list[Friendship]) -> list[dict]:
    matches = (
        get_user_model()
        .objects.filter(is_active=True, social_username__startswith=prefix)
        .exclude(pk=viewer_id)
        .order_by("social_username")
        .values_list("pk", "social_username")[:SEARCH_LIMIT]
    )
    states = {}
    for friendship in friendships:
        other = _other_member(friendship, viewer_id)
        if friendship.status == Friendship.Status.ACCEPTED:
            states[other.pk] = "friends"
        elif friendship.sender_id == viewer_id:
            states[other.pk] = "sent"
        else:
            states[other.pk] = "incoming"
    return [
        {"id": user_id, "username": name, "state": states.get(user_id)} for user_id, name in matches
    ]


@login_required
@require_safe
def index(request: HttpRequest) -> HttpResponse:
    user = request.user
    theme = (
        UserPreference.objects.filter(user=user).values_list("theme", flat=True).first()
        or UserPreference.Theme.GREEN
    )
    context = {"active_view": "social", "theme": theme}
    if user.social_username:
        friendships = list(
            _visible_friendships(user.pk)
            .select_related("lower_user", "upper_user")
            .only("lower_user__social_username", "upper_user__social_username", "sender", "status")
            .order_by("-created_at", "-pk")
        )
        incoming = [
            friendship
            for friendship in friendships
            if friendship.status == Friendship.Status.PENDING and friendship.sender_id != user.pk
        ]
        # For incoming requests the other participant is always the sender.
        for friendship in incoming:
            friendship.sender_username = _other_member(friendship, user.pk).social_username

        search_form = UsernameSearchForm(request.GET if "q" in request.GET else None)
        prefix = search_form.cleaned_data["q"] if search_form.is_valid() else ""
        context.update(
            incoming=incoming,
            leaderboard=_leaderboard(user, friendships),
            search_form=search_form,
            prefix=prefix,
            results=_search_results(prefix, user.pk, friendships) if prefix else [],
        )
    return render(request, "social/index.html", context)


@login_required
@require_POST
def send(request: HttpRequest, target_id: int) -> HttpResponse:
    viewer_id = request.user.pk
    search_form = UsernameSearchForm(request.POST)
    prefix = search_form.cleaned_data["q"] if search_form.is_valid() else ""
    destination = reverse("social:index", query={"q": prefix} if prefix else None)
    with transaction.atomic():
        # Lock in the same order for both directions and keep eligibility stable until creation.
        participants = list(
            get_user_model()
            .objects.filter(
                pk__in=(viewer_id, target_id), is_active=True, social_username__isnull=False
            )
            .order_by("pk")
            .select_for_update(no_key=True)
            .values_list("pk", flat=True)
        )
        if len(participants) != 2:
            messages.error(request, "That member is unavailable for friend requests.")
            return redirect(destination)
        lower_id, upper_id = participants
        friendship, created = Friendship.objects.get_or_create(
            lower_user_id=lower_id, upper_user_id=upper_id, defaults={"sender_id": viewer_id}
        )
    if created:
        messages.success(request, "Friend request sent.")
    elif friendship.status == Friendship.Status.ACCEPTED:
        messages.success(request, "You are already friends.")
    elif friendship.sender_id == viewer_id:
        messages.success(request, "Your friend request is already pending.")
    else:
        messages.success(request, "This member has already sent you a friend request.")
    return redirect(destination)


@login_required
@require_POST
def accept(request: HttpRequest, friendship_id: int) -> HttpResponse:
    requests = (
        _visible_friendships(request.user.pk)
        .filter(pk=friendship_id)
        .exclude(sender_id=request.user.pk)
    )
    with transaction.atomic():
        friendship = requests.select_for_update(of=("self",)).first()
        if friendship and friendship.status == Friendship.Status.PENDING:
            friendship.status = Friendship.Status.ACCEPTED
            friendship.accepted_at = timezone.now()
            friendship.save(update_fields=["status", "accepted_at"])
    if friendship:
        messages.success(request, "Friend request accepted.")
    else:
        messages.error(request, "That friend request is unavailable.")
    return redirect("social:index")


def _remove_friendship(friendships) -> bool:
    # Hold the row lock so a decline and an acceptance cannot both succeed.
    with transaction.atomic():
        friendship = friendships.select_for_update(of=("self",)).first()
        if friendship is None:
            return False
        friendship.delete()
    return True


@login_required
@require_POST
def decline(request: HttpRequest, friendship_id: int) -> HttpResponse:
    requests = (
        _visible_friendships(request.user.pk)
        .filter(pk=friendship_id, status=Friendship.Status.PENDING)
        .exclude(sender_id=request.user.pk)
    )
    if _remove_friendship(requests):
        messages.success(request, "Friend request declined.")
    else:
        messages.error(request, "That friend request is unavailable.")
    return redirect("social:index")


@login_required
@require_POST
def unfriend(request: HttpRequest, friendship_id: int) -> HttpResponse:
    friendships = _visible_friendships(request.user.pk).filter(
        pk=friendship_id, status=Friendship.Status.ACCEPTED
    )
    if _remove_friendship(friendships):
        messages.success(request, "Friend removed.")
    else:
        messages.error(request, "That friendship is unavailable.")
    return redirect("social:index")
