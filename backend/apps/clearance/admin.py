from django.contrib import admin

from .models import (
    ClearanceEvent, ClearanceInspection, ClearancePolicy, ClearanceRequest,
    PaymentVerificationRecord,
)


class ReadOnlyHistoryAdmin(admin.ModelAdmin):
    """Expose operational history for inspection without bypassing services."""

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields) + tuple(
            field.name for field in self.model._meta.many_to_many
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ClearancePolicy)
class ClearancePolicyAdmin(ReadOnlyHistoryAdmin):
    list_display = (
        "academic_year", "require_returnable_property_returned",
        "payment_verification_required_for_damage_or_missing",
        "release_bed_on_approval", "updated_at",
    )


@admin.register(ClearanceRequest)
class ClearanceRequestAdmin(ReadOnlyHistoryAdmin):
    list_display = ("public_reference", "assignment", "status", "submitted_at", "decided_at")
    list_filter = ("status", "submitted_at")
    search_fields = (
        "assignment__student__official_record__student_id",
        "assignment__student__official_record__full_name",
    )


@admin.register(ClearanceInspection)
class ClearanceInspectionAdmin(ReadOnlyHistoryAdmin):
    list_display = ("clearance", "inspector", "inspection_complete", "inspected_at")


@admin.register(PaymentVerificationRecord)
class PaymentVerificationRecordAdmin(ReadOnlyHistoryAdmin):
    list_display = ("receipt_reference", "clearance", "outcome", "verifier", "verified_at")
    list_filter = ("outcome", "verified_at")


@admin.register(ClearanceEvent)
class ClearanceEventAdmin(ReadOnlyHistoryAdmin):
    list_display = ("clearance", "event_type", "actor", "created_at")
    list_filter = ("event_type", "created_at")
