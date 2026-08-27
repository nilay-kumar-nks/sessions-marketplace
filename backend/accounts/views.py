from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework import status, generics, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .oauth import exchange_code, OAuthError
from .serializers import UserSerializer, ProfileUpdateSerializer

User = get_user_model()


def _tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def _unique_username(base: str) -> str:
    base = base.split("@")[0] or "user"
    candidate = base
    n = 1
    while User.objects.filter(username=candidate).exists():
        n += 1
        candidate = f"{base}{n}"
    return candidate


class OAuthCallbackView(APIView):
    """
    POST /api/auth/<provider>/callback/  { "code": "..." }

    Exchanges the OAuth `code` for the provider's profile, gets-or-creates
    the local User (matched on provider + provider_id, falling back to
    email so a user who first signs in with Google and later with GitHub
    using the same email is not silently duplicated), and returns JWTs.

    OAuth cancellation/failure: if the frontend never gets a `code` (user
    cancelled at the provider) it never calls this endpoint at all — the
    UI handles that locally. If the code is invalid/expired/already used,
    this view returns a clean 400 with a stable error code so the frontend
    can show a "sign-in failed, please try again" message instead of a
    stack trace.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request, provider):
        code = request.data.get("code")
        if not code:
            return Response(
                {"error": {"code": "missing_code", "detail": "OAuth 'code' is required."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            profile = exchange_code(provider, code)
        except OAuthError as exc:
            return Response(
                {"error": {"code": "oauth_exchange_failed", "detail": str(exc)}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                user = User.objects.filter(
                    oauth_provider=profile["provider"], oauth_provider_id=profile["provider_id"]
                ).first()
                created = False
                if user is None:
                    user = User.objects.filter(email=profile["email"]).first() if profile["email"] else None
                    if user is None:
                        user = User(
                            username=_unique_username(profile["email"] or profile["name"]),
                            email=profile["email"],
                        )
                        first, _, last = profile["name"].partition(" ")
                        user.first_name = first
                        user.last_name = last
                        created = True
                    user.oauth_provider = profile["provider"]
                    user.oauth_provider_id = profile["provider_id"]
                    user.avatar_url = profile.get("avatar_url", "") or user.avatar_url
                    user.set_unusable_password()
                    user.save()
        except IntegrityError:
            return Response(
                {"error": {"code": "oauth_conflict", "detail": "This provider account is already linked to another user."}},
                status=status.HTTP_409_CONFLICT,
            )

        tokens = _tokens_for_user(user)
        return Response(
            {**tokens, "user": UserSerializer(user).data, "created": created},
            status=status.HTTP_200_OK,
        )


class MeView(generics.RetrieveUpdateAPIView):
    """GET current user / PATCH basic profile fields."""
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method in ("PATCH", "PUT"):
            return ProfileUpdateSerializer
        return UserSerializer

    def update(self, request, *args, **kwargs):
        super().update(request, *args, **kwargs)
        # Return the full profile (including read-only fields) after update.
        return Response(UserSerializer(request.user).data)


@api_view(["POST"])
@permission_classes([permissions.IsAuthenticated])
def become_creator(request):
    """
    Explicit, separate action for a User to upgrade to Creator.
    Kept out of the generic profile PATCH deliberately (see
    ProfileUpdateSerializer docstring) so role escalation is an audit-able,
    intentional call rather than a field that happens to be writable.
    """
    user = request.user
    if user.is_creator:
        return Response(UserSerializer(user).data)
    user.role = User.Role.CREATOR
    user.save(update_fields=["role"])
    return Response(UserSerializer(user).data)
