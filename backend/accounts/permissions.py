from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsCreator(BasePermission):
    """
    Gate for creator-only endpoints (create/update/delete a session).
    This is enforced here in the permission class — not just hidden in the
    frontend — so a User role token can never reach the view logic.
    """
    message = "Only users with the Creator role can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_creator
        )


class IsSessionOwner(BasePermission):
    """
    Object-level check: a Creator may only mutate their OWN sessions.
    Read (SAFE_METHODS) is allowed to any authenticated user via the
    view's queryset/permission_classes composition; this class only
    guards the write path.
    """
    message = "You do not own this session."

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return obj.creator_id == request.user.id
