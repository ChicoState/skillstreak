"""Authenticated catalog, purchase, and cosmetic selection views."""

from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from coins.services import coin_balance

from .models import ShopItem, UserCosmeticSelection, UserShopItem
from .services import (
    FreezeError,
    PurchaseError,
    SelectionError,
    freeze_skill,
    purchase_item,
    select_cosmetic,
    unequip_cosmetic,
)


@login_required
def shop(request: HttpRequest) -> HttpResponse:
    """Show the available catalog and the member's owned cosmetics."""
    selection = UserCosmeticSelection.objects.filter(user=request.user).first()
    owned = {
        ownership.item_id: ownership
        for ownership in UserShopItem.objects.filter(user=request.user).select_related("item")
    }
    categories = {
        ShopItem.Kind.TITLE: {"title": "Titles", "description": "Wear your progress."},
        ShopItem.Kind.THEME: {
            "title": "Themes",
            "description": "Change the colors of your signed-in experience.",
        },
        ShopItem.Kind.SKILL_FREEZE: {
            "title": "Abilities",
            "description": "Spend coins on a little streak insurance.",
        },
    }
    for item in ShopItem.objects.all():
        ownership = owned.get(item.pk)
        categories[item.kind].setdefault("items", []).append(
            {
                "item": item,
                "slot": "title" if item.kind == ShopItem.Kind.TITLE else "theme",
                "ownership": ownership,
                "owned": ownership is not None,
                "selected": bool(
                    selection
                    and item.pk in {selection.selected_title_id, selection.selected_theme_id}
                ),
                "purchase_token": uuid4().hex,
            }
        )
    return render(
        request,
        "cosmetics/shop.html",
        {
            "categories": categories.values(),
            "coin_balance": coin_balance(request.user),
        },
    )


@login_required
@require_POST
def purchase(request: HttpRequest, identifier: str) -> HttpResponse:
    """Purchase one available catalog item for the signed-in member."""
    idempotency_key = request.POST.get("purchase_key", "").strip()[:64] or None
    try:
        purchase_item(request.user, identifier, idempotency_key=idempotency_key)
    except ShopItem.DoesNotExist as error:
        raise Http404 from error
    except PurchaseError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Item added to your collection.")
    return redirect("cosmetics-shop")


@login_required
@require_POST
def equip_item(request: HttpRequest, item_id: int, slot: str) -> HttpResponse:
    """Equip an owned title or theme in its matching slot."""
    kind_by_slot = {"title": ShopItem.Kind.TITLE, "theme": ShopItem.Kind.THEME}
    kind = kind_by_slot.get(slot)
    if kind is None:
        raise Http404
    try:
        select_cosmetic(request.user, item_id, kind=kind)
    except SelectionError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Cosmetic equipped.")
    return redirect("cosmetics-shop")


@login_required
@require_POST
def unequip_item(request: HttpRequest, slot: str) -> HttpResponse:
    """Unequip the signed-in member's selected title or theme."""
    kind = {"title": ShopItem.Kind.TITLE, "theme": ShopItem.Kind.THEME}.get(slot)
    if kind is None:
        raise Http404
    try:
        unequip_cosmetic(request.user, kind)
    except SelectionError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Cosmetic unequipped.")
    return redirect("cosmetics-shop")


@login_required
@require_POST
def freeze(request: HttpRequest, user_skill_id: int) -> HttpResponse:
    """Apply one owned freeze to the member's current missed skill."""
    try:
        freeze_skill(request.user, user_skill_id)
    except FreezeError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Your missed date is protected.")
    return redirect("dashboard-preview")
