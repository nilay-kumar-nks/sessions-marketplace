from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from sessions_app.models import Session

User = get_user_model()


def auth_header(user):
    token = RefreshToken.for_user(user).access_token
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


class SessionAuthorizationTests(APITestCase):
    def setUp(self):
        self.plain_user = User.objects.create_user(username="alice", role=User.Role.USER)
        self.creator_a = User.objects.create_user(username="creator_a", role=User.Role.CREATOR)
        self.creator_b = User.objects.create_user(username="creator_b", role=User.Role.CREATOR)
        self.session_a = Session.objects.create(
            creator=self.creator_a,
            title="Creator A's session",
            start_time=timezone.now() + timedelta(days=2),
            capacity=5,
        )

    def test_plain_user_cannot_create_session(self):
        """A User (non-creator) must be rejected by the backend, not just hidden in the UI."""
        payload = {
            "title": "Sneaky session",
            "start_time": (timezone.now() + timedelta(days=1)).isoformat(),
            "capacity": 2,
        }
        resp = self.client.post(reverse("session-list"), payload, **auth_header(self.plain_user))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.data["error"]["code"], "permission_denied")
        self.assertFalse(Session.objects.filter(title="Sneaky session").exists())

    def test_creator_cannot_edit_another_creators_session(self):
        resp = self.client.patch(
            reverse("session-detail", args=[self.session_a.id]),
            {"title": "Hijacked title"},
            **auth_header(self.creator_b),
        )
        self.assertEqual(resp.status_code, 403)
        self.session_a.refresh_from_db()
        self.assertEqual(self.session_a.title, "Creator A's session")

    def test_creator_can_edit_own_session(self):
        resp = self.client.patch(
            reverse("session-detail", args=[self.session_a.id]),
            {"title": "Updated title"},
            **auth_header(self.creator_a),
        )
        self.assertEqual(resp.status_code, 200)
        self.session_a.refresh_from_db()
        self.assertEqual(self.session_a.title, "Updated title")

    def test_invalid_token_returns_clean_401(self):
        resp = self.client.get(
            reverse("session-list") + "mine/",
            HTTP_AUTHORIZATION="Bearer not-a-real-token",
        )
        self.assertEqual(resp.status_code, 401)
        self.assertIn("error", resp.data)

    def test_public_catalog_requires_no_auth(self):
        resp = self.client.get(reverse("session-list"))
        self.assertEqual(resp.status_code, 200)
