from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Custom user so we can attach a `role` and OAuth provider metadata
    without a separate profile table. Password is unused (OAuth-only
    login) but we keep AbstractUser for admin/compat convenience.
    """

    class Role(models.TextChoices):
        USER = "user", "User"
        CREATOR = "creator", "Creator"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.USER)

    # OAuth identity. provider + provider_id is unique so the same Google
    # or GitHub account always maps back to the same local user.
    class Provider(models.TextChoices):
        GOOGLE = "google", "Google"
        GITHUB = "github", "GitHub"

    oauth_provider = models.CharField(max_length=10, choices=Provider.choices, null=True, blank=True)
    oauth_provider_id = models.CharField(max_length=255, null=True, blank=True)
    avatar_url = models.URLField(blank=True, default="")
    bio = models.TextField(blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["oauth_provider", "oauth_provider_id"],
                name="unique_oauth_identity",
                condition=models.Q(oauth_provider_id__isnull=False),
            )
        ]

    def __str__(self):
        return f"{self.username} ({self.role})"

    @property
    def is_creator(self):
        return self.role == self.Role.CREATOR
