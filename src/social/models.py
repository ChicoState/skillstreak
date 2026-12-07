"""Friend requests and accepted relationships between members."""

from django.conf import settings
from django.db import models


class Friendship(models.Model):
    """A request or friendship, stored once per unordered member pair."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"

    lower_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friendships_as_lower"
    )
    upper_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="friendships_as_upper"
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_friend_requests"
    )
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["lower_user", "upper_user"], name="social_unique_friendship_pair"
            ),
            models.CheckConstraint(
                condition=models.Q(lower_user__lt=models.F("upper_user")),
                name="social_ordered_friendship_pair",
            ),
            models.CheckConstraint(
                condition=models.Q(sender=models.F("lower_user"))
                | models.Q(sender=models.F("upper_user")),
                name="social_friendship_sender_is_member",
            ),
            models.CheckConstraint(
                condition=models.Q(status="pending", accepted_at__isnull=True)
                | models.Q(status="accepted", accepted_at__isnull=False),
                name="social_friendship_acceptance_state",
            ),
        ]
