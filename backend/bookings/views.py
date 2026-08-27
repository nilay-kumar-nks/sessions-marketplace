from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Booking
from .serializers import BookingCreateSerializer, BookingSerializer
from .services import create_booking, cancel_booking


class BookingViewSet(viewsets.ModelViewSet):
    """
    /api/bookings/            GET (my bookings), POST (book a session)
    /api/bookings/{id}/cancel/  POST (cancel my booking)
    """
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Booking.objects.select_related("session", "session__creator").filter(user=self.request.user)
        status_param = self.request.query_params.get("when")
        now = timezone.now()
        if status_param == "active":
            qs = qs.filter(status=Booking.Status.ACTIVE, session__start_time__gte=now)
        elif status_param == "past":
            qs = qs.filter(session__start_time__lt=now)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = BookingCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = serializer.validated_data["session"]

        booking = create_booking(user=request.user, session_id=session.id)
        return Response(BookingSerializer(booking).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = cancel_booking(user=request.user, booking_id=pk)
        return Response(BookingSerializer(booking).data)
