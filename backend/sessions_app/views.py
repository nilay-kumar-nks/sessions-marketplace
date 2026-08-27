from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import IsCreator, IsSessionOwner
from .models import Session
from .serializers import SessionSerializer


class SessionViewSet(viewsets.ModelViewSet):
    """
    /api/sessions/            GET (public catalog), POST (creator only)
    /api/sessions/{id}/       GET (public detail), PATCH/DELETE (owner only)
    /api/sessions/mine/       GET - creator's own sessions with booking counts
    """
    serializer_class = SessionSerializer

    def get_queryset(self):
        qs = Session.objects.select_related("creator").annotate(
            confirmed_bookings_count=Count(
                "bookings", filter=Q(bookings__status="active")
            )
        ).order_by("start_time", "id")
        if self.action == "mine":
            return qs.filter(creator=self.request.user)
        return qs

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            # Public catalog + detail page: no auth required to browse.
            return [permissions.AllowAny()]
        if self.action == "create":
            return [permissions.IsAuthenticated(), IsCreator()]
        if self.action in ("update", "partial_update", "destroy"):
            return [permissions.IsAuthenticated(), IsCreator(), IsSessionOwner()]
        if self.action == "mine":
            return [permissions.IsAuthenticated(), IsCreator()]
        return [permissions.IsAuthenticated()]

    def perform_create(self, serializer):
        serializer.save(creator=self.request.user)

    @action(detail=False, methods=["get"])
    def mine(self, request):
        page = self.paginate_queryset(self.get_queryset())
        serializer = self.get_serializer(page or self.get_queryset(), many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)
