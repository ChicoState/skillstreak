from django.urls import path

from .views import equip_item, freeze, purchase, shop, unequip_item

urlpatterns = [
    path("", shop, name="cosmetics-shop"),
    path("items/<slug:identifier>/purchase", purchase, name="cosmetics-purchase"),
    path("items/<int:item_id>/equip/<slug:slot>", equip_item, name="cosmetics-equip"),
    path("items/unequip/<slug:slot>", unequip_item, name="cosmetics-unequip"),
    path("freeze/<int:user_skill_id>", freeze, name="cosmetics-freeze"),
]
