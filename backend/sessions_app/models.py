from django.conf import settings
from django.db import models


class Session(models.Model):
    """A bookable session hosted by a Creator."""

    creator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sessions"
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    start_time = models.DateTimeField()
    duration_minutes = models.PositiveIntegerField(default=60)
    capacity = models.PositiveIntegerField(default=1)
    price_cents = models.PositiveIntegerField(default=0)
    location = models.CharField(max_length=255, blank=True, default="Online")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start_time", "id"]
        constraints = [
            models.CheckConstraint(check=models.Q(capacity__gte=1), name="capacity_at_least_1"),
        ]

    def __str__(self):
        return f"{self.title} @ {self.start_time:%Y-%m-%d %H:%M}"

    @property
    def has_started(self):
        from django.utils import timezone
        return self.start_time <= timezone.now()
