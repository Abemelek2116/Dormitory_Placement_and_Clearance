from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class DormitoryUserAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "role", "is_active")
    list_filter = (*UserAdmin.list_filter, "role")
    fieldsets = (*UserAdmin.fieldsets, ("Dormitory access", {"fields": ("role",)}))
    add_fieldsets = (*UserAdmin.add_fieldsets, ("Dormitory access", {"fields": ("role",)}))

    # User creation and lifecycle changes must pass through the audited application
    # workflows. The first superuser is created with `createsuperuser`.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
