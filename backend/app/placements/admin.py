from django.contrib import admin

from apps.placements.models import (
    AcademicYear,
    BedAssignment,
    PlacementResult,
    PlacementRule,
    PlacementRun,
    TransferRequest,
)


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(PlacementRule)
class PlacementRuleAdmin(admin.ModelAdmin):
    list_display = ("academic_year", "batch_matching_enabled", "department_matching_enabled", "updated_at")
    list_filter = ("batch_matching_enabled", "department_matching_enabled")


@admin.register(BedAssignment)
class BedAssignmentAdmin(admin.ModelAdmin):
    list_display = ("student", "bed", "academic_year", "status", "assigned_at", "released_at")
    list_filter = ("status", "academic_year")
    search_fields = ("student__official_record__student_id", "student__official_record__full_name")


@admin.register(PlacementRun)
class PlacementRunAdmin(admin.ModelAdmin):
    list_display = ("id", "academic_year", "status", "suggested_count", "assigned_count", "created_at")
    list_filter = ("status", "academic_year")
    readonly_fields = ("rules_snapshot",)


@admin.register(PlacementResult)
class PlacementResultAdmin(admin.ModelAdmin):
    list_display = ("run", "student", "outcome", "reason_code", "suggested_bed")
    list_filter = ("outcome",)
    search_fields = ("student__official_record__student_id", "student__official_record__full_name")


@admin.register(TransferRequest)
class TransferRequestAdmin(admin.ModelAdmin):
    list_display = ("student", "academic_year", "status", "submitted_at", "decided_at")
    list_filter = ("status", "academic_year")
    search_fields = ("student__official_record__student_id", "student__official_record__full_name")
    readonly_fields = ("submitted_at", "decided_at", "resulting_assignment")
