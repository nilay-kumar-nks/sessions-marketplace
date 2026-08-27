from rest_framework import serializers

from sessions_app.serializers import SessionSerializer
from .models import Booking


class BookingSerializer(serializers.ModelSerializer):
    session_detail = SessionSerializer(source="session", read_only=True)

    class Meta:
        model = Booking
        fields = ["id", "session", "session_detail", "status", "created_at", "cancelled_at"]
        read_only_fields = ["id", "status", "created_at", "cancelled_at"]


class BookingCreateSerializer(serializers.Serializer):
    def get_fields(self):
        # Built lazily (rather than as a class attribute) to avoid a
        # circular import between sessions_app and bookings at module
        # load time, and because PrimaryKeyRelatedField requires a
        # concrete queryset up front — see DEBUGGING.md.
        from sessions_app.models import Session
        return {"session": serializers.PrimaryKeyRelatedField(queryset=Session.objects.all())}
