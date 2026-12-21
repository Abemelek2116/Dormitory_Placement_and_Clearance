"""Read-only Django admin views for dormitory configuration and history.

All business mutations are performed through the audited API services so that
permissions, validation and audit records cannot be bypassed through admin forms.
"""

from django.contrib import admin
from django.core.exceptions import PermissionDenied

from .models import (
    Bed,
    BlockProctorAssignment,
    DormitoryBlock,
    GenderCategory,
    RosterGenderMapping,
    Room,
)


def _all_field_names(model):
    return [field.name for field in model._meta.fields] + [
        field.name for field in model._meta.many_to_many
    ]


class ReadOnlyModelAdmin(admin.ModelAdmin):
    """Allow inspection through view permissions, but never mutate records."""

    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return self.has_view_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return _all_field_names(self.model)

    def save_model(self, request, obj, form, change):
        if form.changed_data:
            raise PermissionDenied("Dormitory records must be changed through the audited application API.")

    def save_related(self, request, form, formsets, change):
        if any(formset.has_changed() for formset in formsets):
            raise PermissionDenied("Dormitory records must be changed through the audited application API.")


@admin.register(GenderCategory)
class GenderCategoryAdmin(ReadOnlyModelAdmin):
    list_display = ("code", "name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(RosterGenderMapping)
class RosterGenderMappingAdmin(ReadOnlyModelAdmin):
    list_display = ("roster_value", "category", "is_active", "created_by", "created_at")
    list_filter = ("is_active", "category")
    search_fields = ("roster_value",)


class RoomInline(admin.TabularInline):
    model = Room
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return self.has_view_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return _all_field_names(self.model)


@admin.register(DormitoryBlock)
class DormitoryBlockAdmin(ReadOnlyModelAdmin):
    list_display = ("code", "name", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name")
    filter_horizontal = ("compatible_gender_categories",)
    inlines = (RoomInline,)


@admin.register(Room)
class RoomAdmin(ReadOnlyModelAdmin):
    list_display = ("block", "room_number", "department_label", "batch_label", "is_active")
    list_filter = ("block", "is_active")
    search_fields = ("block__code", "room_number", "department_label", "batch_label")
    filter_horizontal = ("compatible_gender_categories",)


@admin.register(Bed)
class BedAdmin(ReadOnlyModelAdmin):
    list_display = ("room", "bed_label", "is_active")
    list_filter = ("room__block", "is_active")
    search_fields = ("room__room_number", "room__block__code", "bed_label")


@admin.register(BlockProctorAssignment)
class BlockProctorAssignmentAdmin(ReadOnlyModelAdmin):
    list_display = ("block", "proctor", "assigned_by", "assigned_at", "ended_at", "is_active")
    list_filter = ("is_active", "block")
    search_fields = ("block__code", "proctor__username", "proctor__first_name", "proctor__last_name")
