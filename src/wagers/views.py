"""Authenticated wager mutation endpoints."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from tracking.models import UserSkill

from .forms import WagerForm
from .services import WagerError, cancel_wager, create_wager


@login_required
@require_POST
def create(request, user_skill_id):
    user_skill = get_object_or_404(UserSkill, pk=user_skill_id, user=request.user, is_active=True)
    form = WagerForm(request.POST)
    if form.is_valid():
        try:
            create_wager(request.user, user_skill, form.cleaned_data["stake_amount"])
            messages.success(request, "Wager created. Complete this goal to double your stake.")
        except WagerError as error:
            messages.error(request, str(error))
    else:
        messages.error(request, form.errors["stake_amount"][0])
    return redirect(f"{reverse('dashboard-preview')}?skill={user_skill.pk}")


@login_required
@require_POST
def cancel(request, wager_id):
    try:
        wager = cancel_wager(wager_id, request.user)
        messages.success(request, "Wager cancelled and stake returned.")
        return redirect(f"{reverse('dashboard-preview')}?skill={wager.user_skill_id}")
    except WagerError as error:
        messages.error(request, str(error))
    return redirect(reverse("dashboard-preview"))
