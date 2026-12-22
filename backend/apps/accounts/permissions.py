from rest_framework.permissions import BasePermission

from .models import UserRole


class IsSystemAdministrator(BasePermission):
    message = "Only a system administrator may perform this action."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and (user.is_superuser or user.role == UserRole.SYSTEM_ADMIN)
        )
