from rest_framework import serializers

from .models import Session


class SessionSerializer(serializers.ModelSerializer):
    creator_username = serializers.CharField(source="creator.username", read_only=True)
    # These are informational only — the authoritative capacity check
    # happens server-side inside the booking transaction, never here.
    # See DECISIONS.md: "why a frontend remainingSeats check is insufficient".
    confirmed_bookings_count = serializers.IntegerField(read_only=True, default=0)
    remaining_seats = serializers.SerializerMethodField()
    has_started = serializers.BooleanField(read_only=True)

    class Meta:
        model = Session
        fields = [
            "id", "creator", "creator_username", "title", "description",
            "start_time", "duration_minutes", "capacity", "price_cents",
            "location", "created_at", "updated_at",
            "confirmed_bookings_count", "remaining_seats", "has_started",
        ]
        read_only_fields = ["id", "creator", "created_at", "updated_at"]

    def get_remaining_seats(self, obj):
        confirmed = getattr(obj, "confirmed_bookings_count", None)
        if confirmed is None:
            confirmed = obj.bookings.filter(status="active").count()
        return max(obj.capacity - confirmed, 0)

    def validate_capacity(self, value):
        if value < 1:
            raise serializers.ValidationError("Capacity must be at least 1.")
        return value
