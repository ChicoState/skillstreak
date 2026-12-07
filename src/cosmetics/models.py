"""Catalog, ownership, selection, and freeze-use records."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class ShopItem(models.Model):
    class Kind(models.TextChoices):
        TITLE = "TITLE", "Title"
        THEME = "THEME", "Theme"
        SKILL_FREEZE = "SKILL_FREEZE", "Skill freeze"

    identifier = models.SlugField(max_length=64, unique=True)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    display_name = models.CharField(max_length=100)
    price = models.PositiveIntegerField()
    is_available = models.BooleanField(default=True)
    is_unique = models.BooleanField(default=True)
    presentation_key = models.CharField(max_length=32, blank=True)

    class Meta:
        ordering = ["kind", "price", "display_name", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(kind="SKILL_FREEZE", is_unique=False)
                | Q(kind__in=["TITLE", "THEME"], is_unique=True),
                name="shop_item_freeze_repeatable",
            ),
            models.CheckConstraint(
                condition=~Q(display_name=""), name="shop_item_display_name_nonempty"
            ),
        ]

    def clean(self) -> None:
        super().clean()
        if self.kind == self.Kind.SKILL_FREEZE and self.is_unique:
            raise ValidationError("Skill freezes must be repeatable.")
        if self.kind != self.Kind.SKILL_FREEZE and not self.is_unique:
            raise ValidationError("Cosmetic items must be unique.")

    def __str__(self) -> str:
        return self.display_name


class UserShopItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    item = models.ForeignKey(ShopItem, on_delete=models.PROTECT, related_name="ownerships")
    quantity = models.PositiveIntegerField(default=1)
    acquired_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "item"], name="user_shop_item_unique"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="user_shop_item_positive"),
        ]


class UserCosmeticSelection(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    selected_title = models.ForeignKey(
        ShopItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="selected_as_title",
    )
    selected_theme = models.ForeignKey(
        ShopItem,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="selected_as_theme",
    )


class SkillFreezeUse(models.Model):
    user_skill = models.ForeignKey("tracking.UserSkill", on_delete=models.CASCADE)
    protected_on = models.DateField()
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user_skill", "protected_on"], name="skill_freeze_use_unique_date"
            )
        ]
