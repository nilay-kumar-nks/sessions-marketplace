from django.contrib.auth import get_user_model
from rest_framework import serializers

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name",
            "role", "avatar_url", "bio", "oauth_provider",
        ]
        read_only_fields = ["id", "email", "role", "oauth_provider"]


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """
    Users can update basic profile fields. Role is intentionally NOT
    editable here — becoming a Creator is a separate explicit action
    (see UserViewSet.become_creator) so it can't be smuggled in via a
    generic profile PATCH.
    """

    class Meta:
        model = User
        fields = ["first_name", "last_name", "bio"]
