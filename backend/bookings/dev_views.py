"""
DEV-ONLY endpoint used exclusively by scripts/race_condition_repro.py.

Not part of the product API surface: it exists so the standalone HTTP
reproduction script can set up a session + a pool of already-authenticated
racer tokens without needing to script a full OAuth flow just to get JWTs
for load-testing purposes. Gated behind DEBUG so it can never be reachable
in a real deployment (docker-compose's production-like settings should run
with DJANGO_DEBUG=false).
"""
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from sessions_app.models import Session

User = get_user_model()


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def seed_race_demo(request):
    if not settings.DEBUG:
        return Response({"error": {"detail": "Not available"}}, status=status.HTTP_404_NOT_FOUND)

    racer_count = int(request.data.get("racer_count", 20))
    capacity = int(request.data.get("capacity", 1))
    suffix = uuid.uuid4().hex[:8]

    creator = User.objects.create_user(username=f"race_creator_{suffix}", role=User.Role.CREATOR)
    session = Session.objects.create(
        creator=creator,
        title=f"Race demo session {suffix}",
        start_time=timezone.now() + timedelta(hours=1),
        capacity=capacity,
    )

    tokens = []
    for i in range(racer_count):
        u = User.objects.create_user(username=f"racer_{suffix}_{i}")
        tokens.append(str(RefreshToken.for_user(u).access_token))

    return Response(
        {"session_id": session.id, "capacity": capacity, "racer_tokens": tokens},
        status=status.HTTP_201_CREATED,
    )
