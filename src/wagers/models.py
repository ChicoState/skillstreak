"""A single-player wager against a snapshot of one scheduled skill goal."""

from django.conf import settings
from django.db import models
from django.db.models import Q


class Wager(models.Model):
    class Period(models.TextChoices):
        DAILY = "DAILY", "Daily"
        WEEKLY = "WEEKLY", "Weekly"
        MONTHLY = "MONTHLY", "Monthly"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        WON = "WON", "Won"
        LOST = "LOST", "Lost"
        CANCELLED = "CANCELLED", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wagers"
    )
    user_skill = models.ForeignKey(
        "tracking.UserSkill", on_delete=models.RESTRICT, related_name="wagers"
    )
    period = models.CharField(max_length=8, choices=Period.choices)
    window_start = models.DateField()
    window_end = models.DateField()
    required_completions = models.PositiveSmallIntegerField()
    stake_amount = models.PositiveIntegerField()
    timezone_name = models.CharField(max_length=63, default="UTC")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    settled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(window_end__gte=models.F("window_start")), name="wagers_window_dates"
            ),
            models.CheckConstraint(
                condition=Q(required_completions__gte=1), name="wagers_required_positive"
            ),
            models.CheckConstraint(condition=Q(stake_amount__gte=1), name="wagers_stake_positive"),
            models.UniqueConstraint(
                fields=["user_skill", "window_start", "window_end"],
                condition=Q(status="ACTIVE"),
                name="wagers_one_active_window",
            ),
        ]
