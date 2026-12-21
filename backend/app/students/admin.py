from django.contrib import admin

from .models import (
    OfficialStudentRecord,
    RegistrationRequest,
    RosterImportBatch,
    RosterImportRow,
    StudentProfile,
)


@admin.register(OfficialStudentRecord)
class OfficialStudentRecordAdmin(admin.ModelAdmin):
    list_display = ("student_id", "full_name", "department_value", "batch_value", "gender_value")
    search_fields = ("student_id", "full_name", "department_value")
    list_filter = ("gender_value", "department_value", "batch_value")
    readonly_fields = ("created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("official_record", "user", "created_at")
    search_fields = ("official_record__student_id", "official_record__full_name", "user__username")
    readonly_fields = ("created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class RosterImportRowInline(admin.TabularInline):
    model = RosterImportRow
    extra = 0
    can_delete = False
    readonly_fields = ("row_number", "student_id", "normalized_data", "errors", "status")


@admin.register(RosterImportBatch)
class RosterImportBatchAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "uploaded_by", "status", "total_rows", "imported_rows", "created_at")
    list_filter = ("status", "file_format")
    readonly_fields = (
        "uploaded_by", "original_filename", "file_sha256", "file_format", "column_mapping",
        "status", "total_rows", "valid_rows", "rejected_rows", "imported_rows", "created_at", "committed_at",
    )
    inlines = (RosterImportRowInline,)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RegistrationRequest)
class RegistrationRequestAdmin(admin.ModelAdmin):
    list_display = ("student_id_submitted", "full_name_submitted", "status", "submitted_at", "reviewed_by")
    list_filter = ("status",)
    search_fields = ("student_id_submitted", "full_name_submitted")
    readonly_fields = (
        "public_reference", "student_id_submitted", "full_name_submitted", "gender_submitted",
        "department_submitted", "batch_submitted", "official_record", "user", "status",
        "internal_reason", "reviewed_by", "submitted_at", "reviewed_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
