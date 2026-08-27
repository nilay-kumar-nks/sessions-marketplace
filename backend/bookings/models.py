from django.conf import settings
from django.db import models


class Booking(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    session = models.ForeignKey("sessions_app.Session", on_delete=models.CASCADE, related_name="bookings")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # DB-enforced invariant: a user can have at most one ACTIVE
            # booking per session. This is a partial unique index so a
            # user CAN re-book after cancelling (a new active row is fine
            # once the old one is status=cancelled).
            models.UniqueConstraint(
                fields=["user", "session"],
                condition=models.Q(status="active"),
                name="unique_active_booking_per_user_session",
            )
        ]
        indexes = [
            models.Index(fields=["session", "status"]),
        ]

    def __str__(self):
        return f"{self.user} -> {self.session} ({self.status})"
