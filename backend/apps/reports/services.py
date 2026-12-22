"""Database-derived role dashboards and read-only reporting queries."""

import uuid

from django.db.models import Count, OuterRef, Subquery, Sum, Value, IntegerField, F, ExpressionWrapper
from django.db.models.functions import Coalesce

from apps.accounts.models import User, UserRole
from apps.audit.models import AuditLog
from apps.clearance.models import ClearanceRequest, ClearanceStatus, ClearanceEvent
from apps.dormitories.models import DormitoryBlock, Room
from apps.dormitories.services.access import (
    annotate_block_occupancy,
    annotate_room_occupancy,
    visible_blocks_for,
)
from apps.inventory.models import DamageRecord, DamageType, IssuedItem, ItemReturn
from apps.notifications.models import Notification
from apps.placements.models import (
    AcademicYear,
    AssignmentStatus,
    BedAssignment,
    PlacementRun,
    PlacementRunStatus,
    TransferRequest,
    TransferStatus,
)
from apps.students.models import RegistrationRequest, RegistrationStatus, RosterImportBatch, StudentProfile


def selected_academic_year(academic_year_id=None):
    if academic_year_id:
        try:
            parsed_id = uuid.UUID(str(academic_year_id))
            return AcademicYear.objects.get(pk=parsed_id)
        except (AcademicYear.DoesNotExist, ValueError, TypeError):
            return None
    return AcademicYear.objects.filter(is_active=True).order_by("-created_at").first()


def _occupancy_blocks(queryset):
    rows = []
    for row in annotate_block_occupancy(queryset).values(
        "id", "code", "name", "active_room_count", "active_bed_count", "occupied_bed_count"
    ):
        active_beds = row["active_bed_count"] or 0
        occupied = row["occupied_bed_count"] or 0
        rows.append({
            "id": str(row["id"]),
            "code": row["code"],
            "name": row["name"],
            "rooms": row["active_room_count"] or 0,
            "beds": active_beds,
            "occupied": occupied,
            "available": max(0, active_beds - occupied),
            "occupancy_percent": round((occupied / active_beds) * 100, 1) if active_beds else 0.0,
        })
    return rows


def _clearance_counts(queryset):
    values = {row["status"]: row["total"] for row in queryset.values("status").annotate(total=Count("id"))}
    return {
        "submitted": values.get(ClearanceStatus.SUBMITTED, 0),
        "on_hold": values.get(ClearanceStatus.ON_HOLD, 0),
        "approved": values.get(ClearanceStatus.APPROVED, 0),
    }


def _outstanding_issue_queryset(assignment_queryset):
    returned = ItemReturn.objects.filter(issued_item_id=OuterRef("pk")).values("issued_item_id").annotate(
        total=Sum("quantity")
    ).values("total")[:1]
    missing = DamageRecord.objects.filter(
        issued_item_id=OuterRef("pk"), damage_type=DamageType.MISSING
    ).values("issued_item_id").annotate(total=Sum("quantity")).values("total")[:1]
    return IssuedItem.objects.filter(assignment__in=assignment_queryset, must_return_at_issue=True).annotate(
        returned_units=Coalesce(Subquery(returned, output_field=IntegerField()), Value(0)),
        missing_units=Coalesce(Subquery(missing, output_field=IntegerField()), Value(0)),
    ).annotate(
        unaccounted_units=ExpressionWrapper(
            F("quantity") - F("returned_units") - F("missing_units"),
            output_field=IntegerField(),
        )
    ).filter(unaccounted_units__gt=0)


def _student_dashboard(user, academic_year):
    try:
        student = StudentProfile.objects.select_related("official_record", "user").get(user=user)
    except StudentProfile.DoesNotExist:
        return {"role": UserRole.STUDENT, "has_student_profile": False, "message": "No verified student profile is linked to this account."}

    assignment = None
    if academic_year:
        assignment = BedAssignment.objects.filter(
            student=student, academic_year=academic_year, status=AssignmentStatus.ACTIVE
        ).select_related("academic_year", "bed__room__block").first()
    if assignment is None:
        assignment = BedAssignment.objects.filter(
            student=student, status=AssignmentStatus.ACTIVE, academic_year__is_active=True
        ).select_related("academic_year", "bed__room__block").first()

    placement = None
    clearance = None
    issued_summary = {"issued_item_types": 0, "issued_units": 0, "returned_units": 0, "outstanding_units": 0}
    if assignment:
        placement = {
            "assignment_id": str(assignment.id),
            "academic_year": assignment.academic_year.name,
            "block_code": assignment.bed.room.block.code,
            "block_name": assignment.bed.room.block.name,
            "room_number": assignment.bed.room.room_number,
            "bed_label": assignment.bed.bed_label,
        }
        clearance = ClearanceRequest.objects.filter(assignment=assignment).values(
            "id", "public_reference", "status", "hold_reason", "submitted_at", "approved_at"
        ).first()
        if clearance is None:
            clearance = {"status": "NOT_REQUESTED", "hold_reason": ""}
        issues = IssuedItem.objects.filter(assignment=assignment).annotate(
            returned_units=Coalesce(
                Subquery(
                    ItemReturn.objects.filter(issued_item_id=OuterRef("pk"))
                    .values("issued_item_id").annotate(total=Sum("quantity")).values("total")[:1],
                    output_field=IntegerField(),
                ),
                Value(0),
            )
        ).values("quantity", "returned_units")
        issue_rows = list(issues)
        issued_summary = {
            "issued_item_types": len(issue_rows),
            "issued_units": sum(row["quantity"] for row in issue_rows),
            "returned_units": sum(row["returned_units"] for row in issue_rows),
            "outstanding_units": _outstanding_issue_queryset(
                BedAssignment.objects.filter(pk=assignment.pk)
            ).aggregate(total=Sum("unaccounted_units"))["total"] or 0,
        }

    if clearance is None:
        clearance = {"status": "NOT_REQUESTED", "hold_reason": ""}

    return {
        "role": UserRole.STUDENT,
        "has_student_profile": True,
        "student": {
            "student_id": student.official_record.student_id,
            "full_name": student.official_record.full_name,
            "department": student.official_record.department_value,
            "batch": student.official_record.batch_value,
        },
        "placement": placement,
        "inventory": issued_summary,
        "clearance": clearance,
        "unread_notifications": Notification.objects.filter(user=user, read_at__isnull=True).count(),
    }


def dashboard_for_user(user, academic_year=None):
    """Return a different set of real database aggregates for each application role."""
    role = user.role
    year = academic_year
    if role == UserRole.STUDENT:
        return _student_dashboard(user, year)

    if role == UserRole.SYSTEM_ADMIN or user.is_superuser:
        blocks = DormitoryBlock.objects.filter(is_active=True)
        block_rows = _occupancy_blocks(blocks)
        active_beds = sum(item["beds"] for item in block_rows)
        occupied_beds = sum(item["occupied"] for item in block_rows)
        clearances = ClearanceRequest.objects.all()
        return {
            "role": UserRole.SYSTEM_ADMIN,
            "academic_year": {"id": str(year.id), "name": year.name} if year else None,
            "totals": {
                "students": StudentProfile.objects.filter(user__is_active=True, user__role=UserRole.STUDENT).count(),
                "blocks": blocks.count(),
                "rooms": Room.objects.filter(is_active=True, block__is_active=True).count(),
                "beds": active_beds,
                "occupied_beds": occupied_beds,
                "available_beds": max(0, active_beds - occupied_beds),
                "active_staff": User.objects.filter(is_active=True).exclude(role=UserRole.STUDENT).count(),
                "active_proctors": User.objects.filter(is_active=True, role=UserRole.PROCTOR).count(),
                "pending_registrations": RegistrationRequest.objects.filter(
                    status__in=[RegistrationStatus.PENDING_ACTIVATION, RegistrationStatus.NEEDS_REVIEW]
                ).count(),
            },
            "clearance": _clearance_counts(clearances),
            "blocks": block_rows,
            "recent_activity": list(AuditLog.objects.select_related("actor").values(
                "id", "action", "entity_type", "object_id", "created_at", "actor__username"
            )[:8]),
            "recent_imports": list(RosterImportBatch.objects.values(
                "id", "original_filename", "status", "total_rows", "imported_rows", "created_at"
            )[:5]),
        }

    if role == UserRole.COORDINATOR:
        if year is None:
            return {
                "role": role,
                "academic_year": None,
                "message": "Create or activate an academic year to view placement progress.",
                "totals": {"students": StudentProfile.objects.filter(user__is_active=True, user__role=UserRole.STUDENT).count(), "placed": 0, "awaiting_placement": 0, "available_beds": sum(item["available"] for item in _occupancy_blocks(DormitoryBlock.objects.filter(is_active=True)))},
                "blocks": _occupancy_blocks(DormitoryBlock.objects.filter(is_active=True)),
                "gender_distribution": [],
                "pending_transfers": 0,
            }
        active_students = StudentProfile.objects.filter(user__is_active=True, user__role=UserRole.STUDENT)
        active_assignments = BedAssignment.objects.filter(academic_year=year, status=AssignmentStatus.ACTIVE)
        placed_count = active_assignments.count()
        student_count = active_students.count()
        awaiting_placement_count = active_students.exclude(
            pk__in=active_assignments.values("student_id")
        ).count()
        block_rows = _occupancy_blocks(DormitoryBlock.objects.filter(is_active=True))
        gender_distribution = list(active_assignments.values(
            "student__official_record__gender_value"
        ).annotate(total=Count("student_id", distinct=True)).order_by("student__official_record__gender_value"))
        return {
            "role": role,
            "academic_year": {"id": str(year.id), "name": year.name},
            "totals": {
                "students": student_count,
                "placed": placed_count,
                "awaiting_placement": awaiting_placement_count,
                "unplaced_last_run": (year.placement_runs.filter(status=PlacementRunStatus.COMMITTED).order_by("-committed_at").values_list("unplaced_count", flat=True).first() or 0),
                "available_beds": sum(item["available"] for item in block_rows),
            },
            "blocks": block_rows,
            "gender_distribution": [
                {"value": row["student__official_record__gender_value"], "count": row["total"]}
                for row in gender_distribution
            ],
            "pending_transfers": TransferRequest.objects.filter(academic_year=year, status=TransferStatus.PENDING).count(),
            "recent_runs": list(PlacementRun.objects.filter(academic_year=year).values(
                "id", "status", "total_students", "assigned_count", "unplaced_count", "skipped_count", "created_at", "committed_at"
            )[:5]),
        }

    if role == UserRole.PROCTOR:
        blocks = visible_blocks_for(user).filter(is_active=True)
        block_ids = blocks.values_list("id", flat=True)
        assignments = BedAssignment.objects.filter(
            status=AssignmentStatus.ACTIVE,
            bed__room__block_id__in=block_ids,
            bed__room__is_active=True,
            bed__is_active=True,
        )
        if year:
            assignments = assignments.filter(academic_year=year)
        clearances = ClearanceRequest.objects.filter(assignment__bed__room__block_id__in=block_ids)
        if year:
            clearances = clearances.filter(assignment__academic_year=year)
        outstanding = _outstanding_issue_queryset(assignments)
        return {
            "role": role,
            "academic_year": {"id": str(year.id), "name": year.name} if year else None,
            "totals": {
                "assigned_blocks": blocks.count(),
                "students": assignments.values("student_id").distinct().count(),
                "occupied_beds": assignments.values("bed_id").distinct().count(),
                "pending_clearances": clearances.filter(status=ClearanceStatus.SUBMITTED).count(),
                "held_clearances": clearances.filter(status=ClearanceStatus.ON_HOLD).count(),
                "approved_clearances": clearances.filter(status=ClearanceStatus.APPROVED).count(),
                "items_awaiting_return": outstanding.count(),
                "units_awaiting_return": sum(row["unaccounted_units"] for row in outstanding.values("unaccounted_units")),
                "damage_or_missing_records": DamageRecord.objects.filter(issued_item__assignment__bed__room__block_id__in=block_ids).count(),
            },
            "blocks": _occupancy_blocks(blocks),
            "recent_clearance_activity": list(ClearanceEvent.objects.filter(
                clearance__assignment__bed__room__block_id__in=block_ids
            ).select_related("actor", "clearance__assignment__student__official_record").values(
                "id", "event_type", "created_at", "actor__username",
                "clearance__assignment__student__official_record__student_id",
            )[:6]),
        }

    return {"role": role, "message": "No dashboard is configured for this role."}
